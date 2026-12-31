#!/usr/bin/env bash
# Attempt to boot an unpacked NavCore build under qemu-system-arm.
#
# Usage:  ./run_qemu.sh <build-dir>     (the output dir from unpack.py)
#
# This is roadmap steps 2-4 and is INHERENTLY ITERATIVE. The NB1 SoC does not map to a
# ready-made QEMU machine, so the variables below are the reverse-engineering unknowns:
# edit them as you learn the target from the carved kernel/filesystem.
set -euo pipefail

build="${1:?usage: $0 <build-dir>}"
[[ -d "$build" ]] || { echo "no such build dir: $build" >&2; exit 2; }
command -v qemu-system-arm >/dev/null || { echo "install qemu (brew install qemu)" >&2; exit 2; }

# --- Reverse-engineering unknowns (fill these from the carved firmware) -------------
#   KERNEL  : the carved Linux kernel (zImage/uImage) from ttsystem
#   ROOTFS  : the carved root filesystem (squashfs image or extracted dir -> ext image)
#   MACHINE : closest qemu machine; start generic, refine toward the real SoC/DTB
#   CPU     : e.g. arm926, cortex-a8/a9, depending on the NB1 SoC
#   DTB     : device tree, if the kernel needs one (may have to be built)
KERNEL="${KERNEL:-$build/carved/kernel}"
ROOTFS="${ROOTFS:-$build/carved/rootfs.img}"
MACHINE="${MACHINE:-versatilepb}"     # TODO: refine to the real SoC (vexpress-a9, custom, …)
CPU="${CPU:-arm926}"                  # TODO: set from the carved kernel
DTB="${DTB:-}"
APPEND="${APPEND:-console=ttyAMA0 root=/dev/sda rw}"

echo ">> target (edit these as you reverse the firmware):"
echo "   MACHINE=$MACHINE CPU=$CPU KERNEL=$KERNEL ROOTFS=$ROOTFS DTB=${DTB:-<none>}"
[[ -f "$KERNEL" ]] || echo "   !! KERNEL not found yet — inspect $build/carved and set KERNEL="
[[ -f "$ROOTFS" ]] || echo "   !! ROOTFS not found yet — inspect $build/carved and set ROOTFS="

args=(-M "$MACHINE" -cpu "$CPU" -m 256 -nographic
      -kernel "$KERNEL" -append "$APPEND"
      -drive "file=$ROOTFS,format=raw,if=scsi")
[[ -n "$DTB" ]] && args+=(-dtb "$DTB")

echo ">> qemu-system-arm ${args[*]}"
echo ">> (Ctrl-A X to quit.) Peripherals the NB1 kernel wants but this machine lacks"
echo ">>  are the next thing to stub — watch where the boot stalls."
exec qemu-system-arm "${args[@]}"
