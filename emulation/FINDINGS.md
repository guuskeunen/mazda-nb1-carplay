# NB1 "Fuji" teardown — what the firmware actually is

Result of unpacking **NavCore 10.814.857040** (`CAB-Fuji`, built 2012‑02‑08) with the
tooling in this folder. No firmware bytes are committed — this is the map, not the cargo.

## Image layout (it nests three deep)

```
CAB  (103 MB, MSCF cabinet)
└─ ttsystem                         ext2 "wrapper" fs (105 MB; superblock magic 0x53EF @ 0x438)
   ├─ contentfs.gz  → gunzip →      GNU tar (195 MB), rooted at data/:
   │     ├─ _zImage                 Linux 2.6.32 kernel (ARM zImage; gzip payload @ 0x37D0)
   │     ├─ rootfs.img.new          ext2 root filesystem (168 MB)  ← the real system
   │     ├─ ttn/content             TomTom nav content
   │     ├─ voicebox/               SVOX TTS voices (DE/EN/ES/FR/IT/NL/PT)
   │     ├─ mctx.dat, SpeechDialogControl.dat, system-update-version
   ├─ updatefs.gz                   updater (~0.9 MB)
   └─ usr/lib
   (+ ~532 KB high-entropy tail after the wrapper fs — unverified; possibly a signature/loader)
```

## Platform

| | |
|---|---|
| SoC | Samsung **S3C6410** (ARM1176, **ARMv6**) — `ro.board.platform=s3c6410`; kernel `s3c6410_init_clocks` etc. |
| Kernel | **Linux 2.6.32**-tt833037, TomTom build, gcc 4.3.3, 2012‑01‑12 |
| OS | **Android 2.2.1 (Froyo)**, SDK 8 — `ro.build.display.id=tomtom_fuji-eng 2.2.1 … test-keys` |
| Device / board | `fuji` (`ro.product.model=tomtom_fuji`, brand TomTom) |
| CPU ABI | `armeabi-v6l` (ARMv6) |
| Userland | **Hybrid**: Android framework (`app_process` → `/system/bin/linker`, Bionic) **and** glibc 2.8 (`/lib/ld-linux.so.3`, `libc-2.8.so`) side by side. The nav app is glibc. |

## The NavCore app

- **`/bin/ttn`** — 15.4 MB, ARM EABI5, glibc (interp `/lib/ld-linux.so.3`), stripped. The
  TomTom navigator — the primary reverse-engineering target.
- Supporting: `ASRServer`, `VBTEngine.exe` (voice), `SirfReset` (SiRF GPS).

## Booting / running it — approaches vs. host

Stock `qemu-system-arm` has **no S3C6410 machine**, and Homebrew's qemu on **macOS has no
linux-user** (`qemu-arm`). Consequences:

- **On macOS (this host):**
  - **Static analysis** of `ttn` + libs (Ghidra / radare2) — host-independent.
  - **Unicorn targeted emulation** of specific routines — the same method that cracked the
    NB1 auth ([`tools/verify/oracle.py`](../tools/verify/oracle.py)); runs anywhere.
- **Needs Linux:**
  - **user-mode:** `qemu-arm -L <rootfs> /bin/ttn` in a Linux box/container, stubbing the
    devices `ttn` opens (framebuffer, GPS, the head-unit serial).
  - **full-system:** the real `_zImage` needs an out-of-tree **S3C6410** QEMU machine
    (`smdk6410` / `mini6410` lineage).

## Why this matters

We now hold the genuine NavCore binary, its rootfs, and its kernel, fully characterized —
the basis for running/inspecting NavCore off-device to (a) validate the head-unit
impersonation end-to-end and (b) reverse the map / routing / DRM.
