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
# Target is a Samsung S3C6410 (ARM1176 / ARMv6), Android 2.2.1 / Linux 2.6.32 — see FINDINGS.md.
# S3C6410 is NOT a stock qemu-system-arm machine, so this vendor _zImage will NOT boot as-is on
# upstream QEMU. Full boot needs an out-of-tree S3C6410 machine (smdk6410/mini6410) on Linux; to
# run just the userland, use user-mode `qemu-arm -L <rootfs> /bin/ttn` on Linux. Vars below are
# the starting point once you have such a QEMU.
KERNEL="${KERNEL:-$build/content/root/_zImage}"
ROOTFS="${ROOTFS:-$build/content/root/rootfs.img.new}"
MACHINE="${MACHINE:-versatilepb}"     # placeholder — no stock S3C6410 machine exists upstream
CPU="${CPU:-arm1176}"                 # the S3C6410 core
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
