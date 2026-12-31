#!/usr/bin/env python3
# Unpack a NavCore CAB -> ttsystem -> (bootloader | kernel | root filesystem).
#
# Run isolated, because the input is untrusted firmware:
#     python3 -I unpack.py <firmware.cab> <output-dir>
#
# This script only READS the firmware bytes and shells out to extraction tools
# (cabextract, binwalk) with explicit paths. It never imports from, chdir's into,
# or executes code from the firmware directory.
#
# Stage 1 of the roadmap: get a kernel image and a mountable rootfs on disk.
# Later stages (identify SoC/machine, boot) live in run_qemu.sh and the notes it writes.
import os
import shutil
import subprocess
import sys
from pathlib import Path

MSCF = b"MSCF"  # Microsoft Cabinet magic


def need(tool: str) -> str:
    path = shutil.which(tool)
    if not path:
        sys.exit(f"missing tool: {tool!r} (try: brew install cabextract binwalk)")
    return path


def main() -> int:
    if len(sys.argv) != 3:
        sys.exit("usage: python3 -I unpack.py <firmware.cab> <output-dir>")
    cab = Path(sys.argv[1]).resolve()
    out = Path(sys.argv[2]).resolve()
    if not cab.is_file():
        sys.exit(f"not a file: {cab}")

    head = cab.read_bytes()[:4]
    if head != MSCF:
        print(f"warning: {cab.name} does not start with MSCF (got {head!r}); "
              "trying extraction anyway", file=sys.stderr)

    out.mkdir(parents=True, exist_ok=True)
    cabextract = need("cabextract")

    # 1) CAB -> ttsystem + TomTom-Cfg
    print(f">> extracting CAB into {out}")
    subprocess.run([cabextract, "-d", str(out), str(cab)], check=True)

    ttsystem = None
    for p in out.rglob("*"):
        if p.is_file() and p.name.lower() == "ttsystem":
            ttsystem = p
            break
    if not ttsystem:
        print(">> no 'ttsystem' found in CAB. Contents:")
        for p in sorted(out.rglob("*")):
            if p.is_file():
                print("   ", p.relative_to(out), p.stat().st_size)
        return 1

    print(f">> ttsystem: {ttsystem} ({ttsystem.stat().st_size} bytes)")

    # 2) Carve ttsystem (bootloader + kernel + squashfs/initrd) with binwalk.
    #    binwalk identifies the embedded components and their offsets; the exact
    #    layout is what the next roadmap step reverses.
    binwalk = shutil.which("binwalk")
    carved = out / "carved"
    carved.mkdir(exist_ok=True)
    if binwalk:
        print(">> binwalk scan of ttsystem:")
        subprocess.run([binwalk, str(ttsystem)], check=False)
        print(">> binwalk extract -> ", carved)
        subprocess.run(
            [binwalk, "-e", "--directory", str(carved), str(ttsystem)], check=False
        )
    else:
        print(">> binwalk not installed; skipping carve. "
              "Install it (brew install binwalk) and re-run, or carve ttsystem by hand.")

    print()
    print(">> stage 1 output in:", out)
    print(">> next: inspect carved kernel + filesystem, then ./run_qemu.sh", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
