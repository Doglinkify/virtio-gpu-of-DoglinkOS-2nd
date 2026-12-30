#!/usr/bin/env bash
set -euo pipefail

if (( $# != 1 )); then
    printf 'Usage: bash %s /path/to/clean/DoglinkOS-2nd\n' "$0" >&2
    exit 2
fi

port=$(cd -- "$(dirname -- "$0")/.." && pwd -P)
target=$(cd -- "$1" && pwd -P)
if [[ $(git -C "$target" rev-parse --show-toplevel) != "$target" || ! -f "$target/kernel/Cargo.toml" || ! -f "$target/builder/Cargo.toml" ]]; then
    printf 'Not the root of a DoglinkOS-2nd kernel checkout: %s\n' "$target" >&2
    exit 1
fi
if [[ -n $(git -C "$target" status --porcelain) ]]; then
    printf 'Use a clean DoglinkOS-2nd checkout so existing changes are not overwritten.\n' >&2
    exit 1
fi

files=(
    kernel/src/virtio_gpu.rs
    kernel/src/virtio_gpu/abi.rs
    kernel/src/virtio_gpu/pci.rs
    kernel/src/virtio_gpu/venus.rs
    kernel/src/virtio_gpu/virgl.rs
    kernel/src/virtio_gpu/virgl_user.rs
    app-rt/include/dlos_gl.h
    app-rt/src/opengl.rs
    app-rt/src/opengl/backend.rs
    app-rt/src/virgl.rs
    apps/init/src/opengl_demo.rs
    apps/init/src/virgl_demo.rs
    docs/VIRTIO_GPU.md
    docs/VIRGL.md
    docs/OPENGL.md
    docs/VENUS.md
    scripts/validate-virtio-gpu.py
    .claude/skills/doglinkos-build/SKILL.md
)
for path in "${files[@]}"; do
    if [[ ! -f "$port/overlay/$path" || -e "$target/$path" || -L "$target/$path" ]]; then
        printf 'Missing source or existing destination: %s\n' "$path" >&2
        exit 1
    fi
done

patch=$port/patches/doglinkos-2nd-integration.patch
git -C "$target" apply --check "$patch"
git -C "$target" apply "$patch"
for path in "${files[@]}"; do
    mkdir -p -- "$target/$(dirname -- "$path")"
    cp --no-clobber -- "$port/overlay/$path" "$target/$path"
done
printf 'Applied the Virtio-GPU port (2D, VirGL, OpenGL subset, Venus smoke test) to %s\n' "$target"
