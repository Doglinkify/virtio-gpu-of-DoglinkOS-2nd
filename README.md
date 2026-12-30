# Virtio-GPU 2D and VirGL 3D for DoglinkOS-2nd

[简体中文](README.zh-CN.md)

This repository contains a **guest-side Virtio-GPU driver with 2D display and native VirGL 3D** for the x86-64 UEFI [DoglinkOS-2nd kernel](https://github.com/Doglinkify/DoglinkOS-2nd). It is a port, not a standalone OS or a host-side QEMU driver. The target upstream revision is `4925121c2a1c3f0d95de8d8387354fbdc93db8df`.

## Supported features

- Modern Virtio PCI GPU (`1af4:1050`), negotiated with `VIRTIO_F_VERSION_1`. Supports QEMU's VGA-free `virtio-gpu-pci` and `virtio-vga`.
- A native DMA framebuffer with 2D resource creation, backing, scanout, transfer and flush. Presentation runs from the kernel idle loop rather than from a syscall or timer interrupt.
- Separate control and cursor split queues, optional EDID, display-change handling and a hardware cursor driven by PS/2 or USB HID pointer motion. Enabled outputs mirror the same fixed-size framebuffer.
- Limine framebuffer fallback when no supported GPU is present, and a serial-only fallback when no framebuffer is available.
- On `virtio-gpu-gl-pci`, an in-guest `/dev/virgl` interface supports querying the host capset, managing contexts and off-screen resources, uploading data, submitting VirGL commands and reading back results. It is exposed only after a successful kernel render/readback self-test.

**The existing syscall, libc and framebuffer ABIs are unchanged.** `sys_info(6–9)` still returns width, height, a CPU-writable address, and pitch in bytes, in that order. Pixels are `0x00RRGGBB`; the address and dimensions are selected at boot. The separate VirGL protocol is for trusted guest clients, not a Mesa/OpenGL or Linux DRM interface. It does not implement Venus/Vulkan, blob resources, independent multi-monitor layouts, or PCI hotplug.

## Repository layout

- [Driver](overlay/kernel/src/virtio_gpu.rs) and [PCI transport](overlay/kernel/src/virtio_gpu/pci.rs): new kernel source files.
- [VirGL device](overlay/kernel/src/virtio_gpu/virgl_user.rs), [Rust client](overlay/app-rt/src/virgl.rs), and [guest demo](overlay/apps/init/src/virgl_demo.rs).
- [Integration patch](patches/doglinkos-2nd-integration.patch): changes to existing DoglinkOS-2nd files, including the console, input handling, scheduler, devfs, and builder.
- [Apply script](scripts/apply-to-doglinkos.sh), [QEMU validation script](overlay/scripts/validate-virtio-gpu.py), and [build skill](overlay/.claude/skills/doglinkos-build/SKILL.md).
- [Virtio-GPU interface inventory (Chinese)](overlay/docs/VIRTIO_GPU.md) and [VirGL wire protocol](overlay/docs/VIRGL.md).

## Apply and build

Run from the root of **this port repository**. The apply script rejects a dirty target checkout and checks the patch before writing. It does not create a commit.

```sh
git clone https://github.com/Doglinkify/DoglinkOS-2nd.git ../DoglinkOS-2nd
git -C ../DoglinkOS-2nd switch --detach 4925121c2a1c3f0d95de8d8387354fbdc93db8df
bash scripts/apply-to-doglinkos.sh ../DoglinkOS-2nd
cd ../DoglinkOS-2nd

export PATH="$HOME/.cargo/bin:$PATH"
rustup toolchain install --profile minimal nightly-2026-07-23 --target x86_64-unknown-none
cargo +nightly-2026-07-23 check --locked -p DoglinkOS-2nd --target x86_64-unknown-none
cargo +nightly-2026-07-23 run --locked -p builder -- --serial-console
```

The pinned nightly handles the upstream `x2apic` and `x86_64` dependencies without changing the lockfile. The builder creates `DoglinkOS-2nd.img` and `initrd.img`.

## Run and test

You need QEMU x86_64, Python 3, and matching OVMF CODE and VARS firmware files. The test defaults to `/usr/share/OVMF/OVMF_CODE_4M.fd` and `/usr/share/OVMF/OVMF_VARS_4M.fd` on Debian. Pass `--ovmf /path/to/CODE.fd --ovmf-vars /path/to/VARS.fd` to use another pair.

```sh
for mode in gpu gpu-no-edid virtio-vga std no-display; do
  python3 -I scripts/validate-virtio-gpu.py --mode "$mode" || exit 1
done
```

The 2D tests boot the guest, query the existing framebuffer ABI, exercise `fbtest`, and compare screenshot pixels. Virtio runs also check cursor update and movement; `no-display` checks the serial console. The script uses a disk snapshot and a separate copy of the OVMF VARS file per run.

For 3D, install QEMU's SDL/OpenGL backend and virglrenderer. On a host without a display, use Xvfb, `xauth`, and Mesa software OpenGL:

```sh
LIBGL_ALWAYS_SOFTWARE=1 xvfb-run -a --server-args='-screen 0 1600x1000x24' \
  python3 -I scripts/validate-virtio-gpu.py --mode gpu-gl
```

The GL test runs `virgl-demo` five times by default (`--virgl-runs N` accepts 1–10). It verifies the rendered green triangle against a blue background by GPU readback and checks QEMU traces for submission, readback and context cleanup. Logs, traces and any screenshots go to the temporary directory printed by each run.

For an interactive 3D boot without a firmware download:

```sh
cargo +nightly-2026-07-23 run --locked -p builder -- --boot --serial-console \
  --virtio-gpu-gl --serial stdio \
  --ovmf-code /usr/share/OVMF/OVMF_CODE_4M.fd \
  --ovmf-vars /usr/share/OVMF/OVMF_VARS_4M.fd
```

Enter `virgl-demo` in the guest shell. The demo displays the verified triangle through the existing framebuffer. The builder device flags `--virtio-gpu-gl`, `--virtio-gpu`, and `--virtio-vga` are mutually exclusive; the GL flag is also incompatible with `--headless` and `--vnc`. See [the VirGL protocol](overlay/docs/VIRGL.md) for `/dev/virgl`, the Rust client API, and all eight device operations.

## License

See [LICENSE](LICENSE). Kernel integration is based on the upstream DoglinkOS-2nd revision named above. The transport follows the [Virtio specification](https://docs.oasis-open.org/virtio/virtio/v1.2/virtio-v1.2.html).
