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

## Static recon of `ttn` (10.814)

`ttn` is stripped, but it is **C++**, so RTTI type-name strings survive — enough to recover
the IPC surface **without a device**. Reproduce with [`analyze_ttn.py`](analyze_ttn.py).
From 10.814: **1,539** auth/DRM/reflection type names (123 authentication, 129 DRM/identity,
1,086 reflection).

### Authentication — confirms the mutual-HMAC model
`CAuthenticationMale` / `CAuthenticationFemale` / `CAuthenticationPeer` /
`CAuthenticationBroker`, with methods that match [PROTOCOL.md](../docs/PROTOCOL.md):
`Male::{StartAuthentication,Challenge,Result}`,
`Female::{Request,Proof,HandleRequestSimpleAuthentication}`,
`Peer::{GetChallenge,IsAuthenticated,SetIdentity}`, `CIdentity::GetAuthKey`. The
"Male/Female" pairing is the reflection framework's symmetric-peer model.

### Map DRM — the scheme, straight from the API
`CDRM` + `CDRMManager` expose it: a **Blowfish** content key (`CDRM::DecodeBlowfishKey`,
`GetEncryptionParameters`) gated by **RSA** certificate + revocation checks
(`GetPublicKey`→`TRSAPublicKey`, `LoadCertificate`, `IsCertificateValid`, `VerifyContent`,
`VerifyRevocations`, `CheckV2Content`), bound to device identity (`GetDeviceID`,
`GetMachineID`, `GetMediaID`, `ConstructProtectedFile`). Consistent with the old OpenTom
"Blowfish key" result and TomTom's encrypted-map patents — now at method granularity.

### Reflection RPC interface catalogue (recovered, not guessed)
Every interface is `iXxx` with a **Male** and **Female** generated proxy. Recovered from 10.814:

| Interface | Role |
|---|---|
| Authentication | the mutual auth above |
| Focus | source / NAV focus (PROTOCOL.md guessed "SourceControl") |
| ImageFlow | the video/image stream — **where CarPlay frames go** (guessed "VideoControl") |
| HidReport | touch digitizer + Commander knob (guessed "Input") |
| Feature / Setting | capability + settings negotiation |
| Route / RouteConstructor / RouteInstruction | routing |
| Location / LocationStorage / LocationCategory | places / POIs |
| ChargeStation | EV charging POIs |
| SpeechDialog | voice prompts / ASR |
| PositioningSensor | GPS / dead-reckoning sensors |
| ResourceStatus / NavTerminate | lifecycle |

This **closes most of PROTOCOL.md §5's "needs on-car validation"**: the interface names were
tentative guesses; the real set is above, read straight from the binary. The literal names
`SourceControl/VideoControl/AudioControl/Input` do **not** exist — the real ones are
`Focus/ImageFlow/HidReport` (and there is no standalone audio proxy; audio rides UAC and/or
`SpeechDialog`). Still needing hardware or deeper static work: the **per-method call ids /
argument encodings** and the **UVC/HID/UAC USB descriptors**.
