#!/usr/bin/env python3
"""Drive a built DoglinkOS image through QMP and check guest framebuffer pixels."""

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
PROMPT = b"[User@DoglinkOS-2nd /]$ "


def wait_for(check, process, label):
    deadline = time.monotonic() + 45
    while time.monotonic() < deadline and process.poll() is None:
        result = check()
        if result:
            return result
        time.sleep(0.1)
    raise RuntimeError(f"Timed out waiting for {label}")


class Qmp:
    def __init__(self, sock):
        self.stream = sock.makefile("rwb", buffering=0)
        if "QMP" not in json.loads(self.stream.readline()):
            raise RuntimeError("Missing QMP greeting")
        self.command("qmp_capabilities")

    def command(self, name, **kwargs):
        request = json.dumps({"execute": name, "arguments": kwargs})
        self.stream.write(request.encode() + b"\n")
        while line := self.stream.readline():
            response = json.loads(line)
            if "return" in response:
                return response["return"]
            if "error" in response:
                raise RuntimeError(f"QMP {name}: {response['error']}")
        raise RuntimeError("Lost QMP connection")


def ppm(path):
    data = path.read_bytes()
    header = re.match(rb"P6\s+(?:#[^\n]*\n)*([0-9]+)\s+([0-9]+)\s+255[\r\n ]", data)
    if not header:
        raise RuntimeError(f"Unexpected PPM header: {path}")
    width, height = map(int, header.groups())
    pixels = data[header.end():]
    if len(pixels) != width * height * 3:
        raise RuntimeError(f"Incomplete PPM: {path}")
    return width, height, pixels


def run(args, work):
    serial = work / "serial.log"
    trace = work / "virtio.log"
    qmp_path = work / "qmp.sock"
    vars_image = work / "OVMF_VARS.fd"
    shutil.copyfile(args.ovmf_vars, vars_image)
    native = args.mode in ("gpu", "gpu-no-edid")
    video = {
        "gpu": ["-vga", "none", "-device", "virtio-gpu-pci"],
        "gpu-no-edid": ["-vga", "none", "-device", "virtio-gpu-pci,edid=off"],
        "virtio-vga": ["-vga", "virtio"],
        "std": ["-vga", "std"],
        "no-display": ["-vga", "none"],
    }[args.mode]
    with serial.open("wb") as log:
        command = [
            args.qemu, "-machine", "q35", "-m", "256M", "-cpu", "qemu64,+x2apic",
            "-drive", f"if=pflash,unit=0,format=raw,readonly=on,file={args.ovmf}",
            "-drive", f"if=pflash,unit=1,format=raw,file={vars_image}",
            "-device", "ahci,id=dlos",
            "-drive", f"if=none,format=raw,id=boot,file={args.image}",
            "-device", "ide-hd,drive=boot,bus=dlos.0", "-snapshot", "-nic", "none",
            *video, "-display", "none", "-monitor", "none", "-serial", "stdio", "-no-reboot",
            "-qmp", f"unix:{qmp_path},server=on,wait=off",
            "-trace", f"enable=virtio_gpu_*,file={trace}",
        ]
        with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=log, stderr=log) as proc:
            try:
                def serial_has(message):
                    data = serial.read_bytes()
                    if b"panic:" in data or b"virtio-gpu: scanout stopped" in data:
                        time.sleep(0.5)
                        raise RuntimeError(serial.read_bytes()[-4096:].decode(errors="replace"))
                    return message in data

                def send(data):
                    proc.stdin.write(data)
                    proc.stdin.flush()

                wait_for(lambda: serial_has(PROMPT), proc, "DoglinkOS shell")
                send(b"sysinfo\n")
                wait_for(lambda: serial_has(b"Current kernel ticks:"), proc, "sysinfo")
                data = serial.read_bytes()
                matches = re.search(rb"Framebuffer: (\d+) x (\d+), pitch (\d+)", data)
                width, height, pitch = map(int, matches.groups())
                if args.mode == "no-display":
                    assert (width, height, pitch) == (0, 0, 0)
                    return

                virtio = native or args.mode == "virtio-vga"
                if virtio:
                    assert (width, height, pitch) == (1280, 800, 5120)
                    edid = b"0 EDID" if args.mode == "gpu-no-edid" else b"1 EDID"
                    assert b"virtio-gpu: 2D scanout initialized" in data and edid in data
                else:
                    assert width and height and b"virtio-gpu:" not in data

                with socket.socket(socket.AF_UNIX) as sock:
                    sock.settimeout(5)
                    sock.connect(str(qmp_path))
                    qmp = Qmp(sock)
                    shell = work / "shell.ppm"
                    def visible_shell():
                        qmp.command("screendump", filename=str(shell))
                        _, _, pixels = ppm(shell)
                        return min(pixels) != max(pixels)

                    wait_for(visible_shell, proc, "non-blank shell scanout")

                    send(b"fbtest\n")
                    wait_for(lambda: serial_has(b"fbtest: press Enter"), proc, "framebuffer test command")
                    path = work / "fbtest.ppm"
                    expected = b"\xff\0\0" * 32 + b"\0\xff\0" * 32 + b"\0\0\xff" * 32

                    def check_image():
                        serial_has(PROMPT)
                        qmp.command("screendump", filename=str(path))
                        w, h, pixels = ppm(path)
                        return w == width and h == height and all(
                            pixels[y * w * 3:y * w * 3 + len(expected)] == expected
                            for y in (0, 8, 31)
                        )

                    wait_for(check_image, proc, "exact test pattern in GPU scanout")
                    if virtio:
                        def mouse_move(delta):
                            qmp.command("input-send-event", events=[
                                {"type": "rel", "data": {"axis": "x", "value": delta}},
                                {"type": "rel", "data": {"axis": "y", "value": delta}},
                            ])

                        def cursor_command(kind):
                            serial_has(PROMPT)
                            return any(
                                b"virtio_gpu_update_cursor" in line and kind in line
                                for line in trace.read_bytes().splitlines()
                            )

                        mouse_move(15)
                        wait_for(lambda: cursor_command(b", update, res 0x2"), proc, "cursor image update")
                        mouse_move(12)
                        wait_for(lambda: cursor_command(b", move, res 0x2"), proc, "cursor move")
                    prompts = serial.read_bytes().count(PROMPT)
                    send(b"\n")
                    wait_for(lambda: serial_has(PROMPT) and serial.read_bytes().count(PROMPT) > prompts,
                             proc, "return to shell from fbtest")
                    qmp.command("quit")
                    proc.wait(timeout=5)
            finally:
                if proc.poll() is None:
                    proc.terminate()
                    try:
                        proc.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        proc.wait()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--qemu", default=os.environ.get("QEMU", "qemu-system-x86_64"))
    parser.add_argument("--image", type=Path, default=ROOT / "DoglinkOS-2nd.img")
    parser.add_argument("--ovmf", type=Path, default=Path("/usr/share/OVMF/OVMF_CODE_4M.fd"))
    parser.add_argument("--ovmf-vars", type=Path, default=Path("/usr/share/OVMF/OVMF_VARS_4M.fd"),
                        help="matching OVMF VARS template (copied for each run)")
    parser.add_argument("--mode", choices=("gpu", "gpu-no-edid", "virtio-vga", "std", "no-display"), default="gpu")
    args = parser.parse_args()
    work = Path(tempfile.mkdtemp(prefix="dlos-gpu-"))
    print(f"{args.mode}: logs and screenshots: {work}", flush=True)
    run(args, work)
    print(f"{args.mode}: PASS")


if __name__ == "__main__":
    main()
