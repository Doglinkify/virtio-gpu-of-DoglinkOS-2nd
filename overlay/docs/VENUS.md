# Experimental Venus Vulkan transport

This is a boot-time Vulkan smoke test, not a Vulkan loader, an ICD, or a Vulkan presentation API for DoglinkOS programs. It uses a real Venus context on QEMU's `virtio-gpu-gl-pci`. The guest creates one mappable host 3D blob for replies and calls `vkEnumerateInstanceVersion`, `vkCreateInstance`, `vkEnumeratePhysicalDevices`, and `vkDestroyInstance` over Venus. It checks the Vulkan reply opcode and result, a matching instance ID, and a nonzero physical device count before reporting success. No Vulkan commands, shader pipeline, queues, swapchain, or GLSL/SPIR-V application API are exposed to guest programs by this test.

## Host requirements

- QEMU with `virtio-gpu-gl-pci`, `venus=on`, `blob=on`, `hostmem`, and the SDL/OpenGL display backend. The builder selects a 256 MiB PCI host-visible window and a separate shared memfd backend for guest RAM.
- A matching Venus-enabled virglrenderer **and its render server**. Debian provides `virgl_render_server` in `virgl-server` (normally `/usr/libexec/virgl_render_server`). `RENDER_SERVER_EXEC_PATH` can point to a matching executable outside its installed location.
- A Vulkan loader with a working host ICD. A software-only host can use Mesa Lavapipe (Debian package `mesa-vulkan-drivers`); `VK_DRIVER_FILES` can select its ICD manifest. `LIBGL_ALWAYS_SOFTWARE=1` selects software OpenGL for the separate VirGL renderer, not the Vulkan ICD. `vulkaninfo --summary` on the host should list a physical device before testing the guest.

## Run and verify

From the patched kernel checkout:

```sh
cargo +nightly-2026-07-23 run --locked -p builder -- --serial-console
LIBGL_ALWAYS_SOFTWARE=1 xvfb-run -a --server-args='-screen 0 1600x1000x24' \
  python3 -I scripts/validate-virtio-gpu.py --mode gpu-venus
```

For an interactive run, use `--virtio-gpu-venus` in place of `--virtio-gpu-gl` in the [builder boot command](VIRGL.md#run-it). Do not combine them or use `--headless` or `--vnc`; use Xvfb on hosts without a graphical session. The QEMU test requires the guest serial line `Venus Vulkan instance/enumeration passed`, the blob and Venus submission traces, and successful VirGL and OpenGL userspace demos in the same boot. A capset reported by the host or a QEMU device property alone does not pass.

## Transport scope

The driver bounds-checks the 64-bit PCI host-visible shared memory capability and negotiates blob resources and context initialization. It checks capset 4 for Venus wire format 1 and shared reply blob support. The reply page is mapped into the kernel only; a CPU-ring fence orders each reply before the guest reads it. The kernel then destroys the Vulkan instance and Venus context and unmaps/releases the blob. Normal VirGL and framebuffer interfaces are unchanged. Explicit Vulkan/renderer errors in the smoke test are diagnostic; they do not disable the VirGL path if the Virtio transport remains usable.

A Vulkan ICD port still needs general guest blob and memory management, queue synchronization, Vulkan command/object coverage, and any required window-system integration. See the [Mesa Venus driver documentation](https://docs.mesa3d.org/drivers/venus.html) and [QEMU Virtio-GPU documentation](https://www.qemu.org/docs/master/system/devices/virtio/virtio-gpu.html).
