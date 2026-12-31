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
`SpeechDialog`).

### Per-method catalogue — every RPC method (static)
Each generated proxy carries an `OnUnmarshall<Method>(CMarshalLib&)` handler per call, so the
**full method list** reads straight out of the binary. 19 interfaces, 10.814:

| Interface | Methods |
|---|---|
| **Authentication** | Request · Challenge · Proof · Result · Abort |
| **Focus** | Init · SetTemplate · SetHostTemplate · SetProperty · SetIndexedProperty · ResetProperties · ResetIndexedProperties · SetClientPriority · AssignFullMode · LostFullMode · RaiseEvent · RaiseIndexedEvent · Reply · UpdateScreen |
| **ImageFlow / ImageFlow2** | RequestBuffers · CurrentBuffer · Dirty · SafeArea |
| **HidReport** | DeviceAvailable · DeviceUnavailable · Report |
| **Feature** | RequestState · CurrentState |
| **Setting** | Get · Set · Report · ReportResetToFactoryDefault |
| **ResourceStatus** | Configuration · Status |
| **NavTerminate** | Terminate · Terminated · ThermalResume |
| **PositioningSensor** | Subscribe · Configuration · SensorData |
| **Route** | RequestActiveRoute · ActiveRoute · GetRouteList · RouteList · GetRouteSummary · RouteSummary · GetLocationHandle · LocationHandle · GetLocationDistance · LocationDistance · ProgressOnRoute · Release |
| **RouteConstructor** | ConstructRoute · DestructRoute · RouteConstruction · Route · PlanningProgress · Invalidate |
| **RouteInstruction** | GetInstructions · Instructions |
| **Location** | GetCurrentLocation · GetLocationsByAddress · GetLocationsByCoordinate · GetAddress · Address · GetWGS84Coordinate · WGS84Coordinate · GetClone · Clone · Locations · Release |
| **LocationStorage** | AddLocation · RemoveLocations · GetLocations · Locations · GetAttributes · Attributes · GetRichText · RichText · Release |
| **LocationCategory** | GetCategoryKeys · CategoryKeys · GetCategoryName · CategoryName · AddUserCategoryKey · RemoveUserCategoryKey · AddedCategories · RemovedCategories |
| **ChargeStation** | requestSearch · searchResult · requestBook · bookResult · requestUnBook · unbookResult · chargeStationInfo · statusInfo |
| **SpeechDialog** | Start · Cancel · State · GrantMicrophone · GrantSpeaker |
| **CallControl3** | CreateCall · Accept · Hold · Delete · SendSignal · Signal · State · CallInstance |

**CarPlay-critical subset:** `Authentication` (handshake) · `Focus` (source/NAV focus + the screen
template/property model) · `ImageFlow`/`ImageFlow2` (the nav video buffers — `RequestBuffers` /
`CurrentBuffer` / `Dirty` / `SafeArea`, i.e. where CarPlay frames go) · `HidReport` (touch + knob) ·
plus `Feature` / `Setting` / `ResourceStatus` / `NavTerminate` for bring-up. The rest are
nav-app functions (routing, locations, EV charging, voice, phone) — not needed for CarPlay, but
useful for the emulation oracle.

### Wire encoding (CMarshalLib)
The marshaller is `CMarshalLib`, and its primitives give the on-the-wire shape of every call:

- **Message framing:** `GetInterfaceId(u8*, u32, u16&)` → each message starts with a **`u16`
  interface id**, then a method selector, then the params.
- **Params:** ordered, typed scalars via `AddParam`/`GetParam` overloads — the mangled suffix is the
  type: `a`=int8 `h`=uint8 `s`=int16 `t`=uint16 `i`=int32 `j`=uint32 `x`=int64 `y`=uint64 (+ bool /
  reference). No self-describing tags; sender and receiver agree by method signature.
- **Byte order:** negotiated, not fixed (`IsBigEndian` / `iEndianBig`).
- This rides the reflection transport — `CConnectionProxy::SendAMessage`/`OnUnmarshall` over
  `CPacketClient/ServerDispatcher` — i.e. the SLIP+PRISM frames in [PROTOCOL.md](../docs/PROTOCOL.md).

**Still unknown:** the per-method **numeric selector** (an ordinal within each interface). Recover it
by disassembling each interface's top `OnUnmarshall(u8*, u32)` switch, or just read it live under
Path B. Everything else — interface ids, method names, param types/order — is now pinned statically.

### Map / content DRM — the scheme
Classes `CTripEncryptionBlowFish` and `CTripEncryptionBlowFishRSA` name it outright: TomTom **"Trip"
encryption** = a **Blowfish** bulk cipher with an **RSA**-wrapped content key + certificate. `CDRM` /
`CDRMManager` wrap it: `DecodeBlowfishKey`, `GetEncryptionParameters`, `GetPublicKey`→`TRSAPublicKey`,
`RsaEncrypt`, `LoadCertificate`, `IsCertificateValid`, `VerifyContent`, `VerifyRevocations`,
`CheckV2Content`, bound to device identity (`GetDeviceID` / `GetMachineID` / `GetMediaID`,
`ConstructProtectedFile`). Crypto comes from **OpenSSL** (`libcrypto.so` + `libssl.so`) plus TomTom's
own `libdrm1.so` (+ `libdrm1_jni.so` for the Android/Java layer; this is *not* the Linux GPU libdrm).

Only **Android's own** trust stores (`etc/security/cacerts.bks`, `otacerts.zip`) ship in the image;
the map-DRM certificates and keys are **device-bound and loaded at runtime**, so there is nothing to
pull from the firmware. Reversing the map format therefore means modelling Blowfish-Trip + the
RSA/certificate gate — a parser we could publish, never keys, same ethos as the PSK.

Still needing hardware or Path B: the per-method numeric selectors and the **UVC/HID/UAC USB
descriptors**.

### Confirmed across the NavCore family
This catalogue was cross-checked by tearing down two sibling devices (Fiat Blue&Me 9.016,
Renault Carminat 8.840) and diffing them against NB1 10.814: a 13-interface core is shared,
the CMarshalLib wire model reappears (even in Carminat's 8.x `vehicledaemon`), and the Trip
DRM is family-wide — while `ImageFlow`/`ImageFlow2` are NB1-generation only. Full comparison
and method in **[CATALOGUE-DIFF.md](CATALOGUE-DIFF.md)**.
