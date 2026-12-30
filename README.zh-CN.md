# DoglinkOS-2nd Virtio-GPU 2D 驱动

[English](README.md)

这是 [DoglinkOS-2nd](https://github.com/Doglinkify/DoglinkOS-2nd) x86-64 UEFI 内核的 **Virtio-GPU 2D 客户机驱动移植**，不是独立操作系统，也不是 QEMU 宿主驱动。目标内核版本为 `4925121c2a1c3f0d95de8d8387354fbdc93db8df`。

## 支持范围

- 支持现代 Virtio PCI GPU（`1af4:1050`），协商 `VIRTIO_F_VERSION_1`，可使用 QEMU 无 VGA 的 `virtio-gpu-pci` 或兼容模式 `virtio-vga`。
- 驱动提供原生 DMA framebuffer，支持 2D 资源创建、后备内存绑定、scanout、像素传输与刷新。刷新在内核空闲循环执行，不阻塞 syscall 或定时器中断。
- 独立的控制队列和光标队列，支持可选 EDID、显示变化事件和 PS/2／USB HID 移动驱动的硬件光标。多个启用的输出镜像同一块固定尺寸的 framebuffer。
- 没有支持的 GPU 时沿用 Limine framebuffer；没有 framebuffer 时可使用串口控制台。

**不改 syscall、libc 或应用 ABI。** `sys_info(6–9)` 仍依次返回宽度、高度、CPU 可写地址和以字节计的行距，像素格式依旧是 `0x00RRGGBB`。地址和分辨率由启动时选定的显示路径决定。本版不包含 VirGL／3D、Vulkan、独立多屏或 PCI 热插拔。

## 文件说明

- [驱动主体](overlay/kernel/src/virtio_gpu.rs)、[PCI 传输层](overlay/kernel/src/virtio_gpu/pci.rs)：新增内核源码。
- [内核接入补丁](patches/doglinkos-2nd-integration.patch)：对上游控制台、输入、调度器、builder 等现有文件的改动。
- [应用补丁脚本](scripts/apply-to-doglinkos.sh)、[QEMU 验证脚本](overlay/scripts/validate-virtio-gpu.py) 和 [编译 skill](overlay/.claude/skills/doglinkos-build/SKILL.md)。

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

测试实际进入 DoglinkOS Shell，通过旧 ABI 查询 framebuffer、执行 `fbtest`，并逐像素比对 QMP 截图。Virtio 模式还检查光标更新和移动，`no-display` 模式验证串口回退。日志、截图及 QEMU 轨迹保存在每次测试打印的临时目录里。脚本采用磁盘快照和独立 OVMF VARS 副本，不会污染原镜像或系统固件。

用本机固件手动启动，无需在线下载：

```sh
cargo +nightly-2026-07-23 run --locked -p builder -- --boot --serial-console \
  --virtio-gpu --serial stdio \
  --ovmf-code /usr/share/OVMF/OVMF_CODE_4M.fd \
  --ovmf-vars /usr/share/OVMF/OVMF_VARS_4M.fd
```

对外新增的入口是 builder 的 `--virtio-gpu`、`--virtio-vga`（两者互斥）、`--ovmf-code PATH`、`--ovmf-vars PATH`，以及 Shell 命令 `fbtest`。没有新增系统调用或设备节点。

## 许可证

见 [LICENSE](LICENSE)。内核接入基于上方指定的 DoglinkOS-2nd 版本，设备通信遵循 [Virtio 规范](https://docs.oasis-open.org/virtio/virtio/v1.2/virtio-v1.2.html)。
