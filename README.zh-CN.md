# DoglinkOS-2nd Virtio-GPU 2D 与 VirGL 3D 驱动

[English](README.md)

这是 [DoglinkOS-2nd](https://github.com/Doglinkify/DoglinkOS-2nd) x86-64 UEFI 内核的 **Virtio-GPU 客户机驱动移植**，支持 2D 显示和原生 VirGL 3D。它不是独立操作系统，也不是 QEMU 宿主驱动。目标内核版本为 `4925121c2a1c3f0d95de8d8387354fbdc93db8df`。

## 支持范围

- 支持现代 Virtio PCI GPU（`1af4:1050`），协商 `VIRTIO_F_VERSION_1`，可使用 QEMU 无 VGA 的 `virtio-gpu-pci` 或兼容模式 `virtio-vga`。
- 驱动提供原生 DMA framebuffer，支持 2D 资源创建、后备内存绑定、scanout、像素传输与刷新。刷新在内核空闲循环执行，不阻塞 syscall 或定时器中断。
- 独立的控制队列和光标队列，支持可选 EDID、显示变化事件和 PS/2／USB HID 移动驱动的硬件光标。多个启用的输出镜像同一块固定尺寸的 framebuffer。
- 没有支持的 GPU 时沿用 Limine framebuffer；没有 framebuffer 时可使用串口控制台。
- 在 `virtio-gpu-gl-pci` 上，内核绘制与回读自测通过后开放 `/dev/virgl`。应用可以查询宿主能力集、管理上下文和离屏资源、上传数据、提交 VirGL 命令并回读结果。
- [OpenGL 固定管线子集](overlay/docs/OPENGL.md)通过 VirGL 提供标准 `gl*` 入口，可离屏绘制带插值颜色的三角形并回读 RGBA。
- [实验性 Venus 传输](overlay/docs/VENUS.md)在客户机启动时创建真实的宿主 Vulkan 实例、枚举物理设备，并释放共享响应 blob。

**不改现有 syscall、libc 或 framebuffer ABI。** `sys_info(6–9)` 仍依次返回宽度、高度、CPU 可写地址和以字节计的行距，像素格式依旧是 `0x00RRGGBB`。地址和分辨率由启动时选定的显示路径决定。OpenGL 子集不是完整 OpenGL、Mesa、EGL 或 GLX；Venus 自测没有提供客户机 Vulkan ICD 或绘制与呈现 API。Linux DRM、通用 blob 管理、独立多屏或 PCI 热插拔尚未实现。

## 文件说明

- [驱动主体](overlay/kernel/src/virtio_gpu.rs)、[PCI 传输层](overlay/kernel/src/virtio_gpu/pci.rs)：新增内核源码。
- [VirGL 设备](overlay/kernel/src/virtio_gpu/virgl_user.rs)、[Rust 客户端](overlay/app-rt/src/virgl.rs)和[用户态演示](overlay/apps/init/src/virgl_demo.rs)。
- [OpenGL 入口](overlay/app-rt/src/opengl.rs)、[C 头文件](overlay/app-rt/include/dlos_gl.h)和 [Venus 自测](overlay/kernel/src/virtio_gpu/venus.rs)。
- [内核接入补丁](patches/doglinkos-2nd-integration.patch)：对上游控制台、输入、调度器、devfs、builder 等现有文件的改动。
- [应用补丁脚本](scripts/apply-to-doglinkos.sh)、[QEMU 验证脚本](overlay/scripts/validate-virtio-gpu.py)和[编译 skill](overlay/.claude/skills/doglinkos-build/SKILL.md)。
- [Virtio-GPU 接口总表](overlay/docs/VIRTIO_GPU.md)和 [VirGL 二进制协议](overlay/docs/VIRGL.md)。

## 应用与编译

在**本移植仓库**根目录执行。脚本只接受干净的目标内核工作树，先检查补丁是否能应用，不会自动提交。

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

固定的 nightly 与上游锁定的 `x2apic`、`x86_64` 依赖兼容，无需更新锁文件。builder 会生成 `DoglinkOS-2nd.img` 和 `initrd.img`。

## QEMU 测试

需要 QEMU x86_64、Python 3 和配套的 OVMF CODE／VARS 固件。Debian 默认路径是 `/usr/share/OVMF/OVMF_CODE_4M.fd` 和 `/usr/share/OVMF/OVMF_VARS_4M.fd`；使用其他路径时，为脚本指定 `--ovmf /path/to/CODE.fd --ovmf-vars /path/to/VARS.fd`。

```sh
for mode in gpu gpu-no-edid virtio-vga std no-display; do
  python3 -I scripts/validate-virtio-gpu.py --mode "$mode" || exit 1
done
```

2D 测试实际进入 DoglinkOS Shell，通过旧 ABI 查询 framebuffer、执行 `fbtest`，并逐像素比对 QMP 截图。Virtio 模式还检查光标更新和移动，`no-display` 模式验证串口回退。脚本采用磁盘快照和独立的 OVMF VARS 副本，不会污染原镜像或系统固件。

3D 测试需要 QEMU 的 SDL/OpenGL 后端和 virglrenderer。在没有显示器的宿主机上，使用 Xvfb、`xauth` 和 Mesa 软件 OpenGL：

```sh
LIBGL_ALWAYS_SOFTWARE=1 xvfb-run -a --server-args='-screen 0 1600x1000x24' \
  python3 -I scripts/validate-virtio-gpu.py --mode gpu-gl
```

GL 测试默认运行五次 `virgl-demo`（可用 `--virgl-runs N` 指定 1–10 次）和两次 `opengl-demo`。两项都校验 GPU 回读的像素，并检查 QEMU 的提交、回读和上下文清理轨迹。日志、轨迹和截图（如有）保存在每次测试打印的临时目录。

验证 Venus 时，给宿主准备匹配的 `virgl_render_server` 和可用的 Vulkan ICD（硬件或 Lavapipe），然后用同一条命令运行 `--mode gpu-venus`。这个模式还要求 `vkCreateInstance` 和物理设备枚举实际通过 Venus 完成。详见 [Venus 宿主配置和验证](overlay/docs/VENUS.md)。

用本机固件交互启动 3D，无需在线下载：

```sh
cargo +nightly-2026-07-23 run --locked -p builder -- --boot --serial-console \
  --virtio-gpu-gl --serial stdio \
  --ovmf-code /usr/share/OVMF/OVMF_CODE_4M.fd \
  --ovmf-vars /usr/share/OVMF/OVMF_VARS_4M.fd
```

在客户机 Shell 输入 `opengl-demo` 或 `virgl-demo`，即可通过旧 framebuffer 展示回读并校验后的三角形。如果宿主的 Vulkan 环境已就绪，可把 `--virtio-gpu-gl` 换成 `--virtio-gpu-venus`，执行实验性 Venus 启动自测。builder 的 `--virtio-gpu`、`--virtio-gpu-gl`、`--virtio-gpu-venus` 和 `--virtio-vga` 互斥；两个 3D 模式都不能与 `--headless` 或 `--vnc` 一起使用。底层 `/dev/virgl` 接口见 [VirGL 协议](overlay/docs/VIRGL.md)。

## 许可证

见 [LICENSE](LICENSE)。内核接入基于上方指定的 DoglinkOS-2nd 版本，设备通信遵循 [Virtio 规范](https://docs.oasis-open.org/virtio/virtio/v1.2/virtio-v1.2.html)。
