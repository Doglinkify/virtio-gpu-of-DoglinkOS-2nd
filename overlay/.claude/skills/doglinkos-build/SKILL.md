---
name: doglinkos-build
description: Build the DoglinkOS-2nd kernel with the Virtio-GPU 2D and VirGL port and validate it in QEMU with local UEFI firmware.
---

Run from the patched DoglinkOS-2nd checkout root. Use `nightly-2026-07-23`, which is compatible with the pinned `x2apic` and `x86_64` dependencies. Do not change the default toolchain or `Cargo.lock` just to compile.

```sh
export PATH="$HOME/.cargo/bin:$PATH"
rustup toolchain install --profile minimal nightly-2026-07-23 --target x86_64-unknown-none
cargo +nightly-2026-07-23 check --locked -p DoglinkOS-2nd --target x86_64-unknown-none
cargo +nightly-2026-07-23 run --locked -p builder -- --serial-console
```

The builder creates `DoglinkOS-2nd.img` and `initrd.img` in the checkout without launching QEMU. Use QEMU x86_64, Python 3 and matching OVMF CODE/VARS templates. On Debian the default paths are `/usr/share/OVMF/OVMF_CODE_4M.fd` and `/usr/share/OVMF/OVMF_VARS_4M.fd`. The test copies the VARS template and uses a snapshot of the guest disk. For other locations pass `--ovmf /path/to/CODE.fd --ovmf-vars /path/to/VARS.fd`.

```sh
for mode in gpu gpu-no-edid virtio-vga std no-display; do
  python3 -I scripts/validate-virtio-gpu.py --mode "$mode" || exit 1
done
```

Check the printed temporary directory for the serial log, Virtio trace and pixel screenshots. In the 2D display modes, the test enters the shell, verifies `sysinfo`, and compares the RGB pattern drawn by `fbtest` through the old framebuffer ABI against the QMP screenshot. For Virtio it also checks both cursor commands. `no-display` verifies the serial-only fallback. PCI enumeration alone is not sufficient to pass.

For VirGL, QEMU needs its SDL/OpenGL backend and virglrenderer. On a host without a display, use Xvfb (with `xauth`) and Mesa software OpenGL:

```sh
LIBGL_ALWAYS_SOFTWARE=1 xvfb-run -a --server-args='-screen 0 1600x1000x24' \
  python3 -I scripts/validate-virtio-gpu.py --mode gpu-gl
```

This boots QEMU, runs `virgl-demo` in the guest shell five times, verifies rendered pixels by fenced GPU readback, and checks QEMU's command and cleanup traces. The expected guest line is `virgl-demo: triangle readback passed`. The GL mode does not use QMP screenshots. To test interactively, use the builder's `--virtio-gpu-gl` flag rather than `--headless` or `--vnc` and enter `virgl-demo` in the guest. See `docs/VIRGL.md` for the launch command and device protocol.
