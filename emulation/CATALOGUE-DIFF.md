# NavCore catalogue — cross-device diff

This is the first **port** of the NB1 teardown to other NavCore devices: the same
extractor (`dump_catalogue.sh`, `analyze_ttn.py`) and a new `diff_catalogue.py`,
pointed at two sibling images and compared against the NB1 `ttn` (10.814). It
answers the question the single-device teardown could not: *how much of the
recovered catalogue is NB1-specific, and how much is the shared NavCore engine?*

## Images compared

| Device | NavCore | Role | `ttn`? | Source |
|---|---|---|---|---|
| Mazda **NB1** "Fuji" | **10.814** | in-dash box, feeds video to the head unit over USB | yes (15.4 MB) | (owner's device) |
| Fiat **Blue&Me TomTom** | **9.016** | integrated Fiat unit, own screen | yes (8.2 MB, ARM) | TomTom CDN |
| Renault **Carminat TomTom** | **8.840** | in-dash, nav app on the map **SD card** | no — boot wrapper only | TomTom CDN |

The firmware images themselves are **TomTom's copyright** and are **not** in this
repo (git-ignored under `emulation/firmware/` and `emulation/build/`). Only the
tooling and this write-up are published. SHA-256 of the two fetched CABs, for
provenance:

```
0498535e67b52c46b51706bc10b53cc213d0cce469cd58acc40ff2c028d07d7a  9.016.go750_blue_me_v1 (Blue&Me)
40b55a6bc24caf235750118b4a65547586539538d7206221f200a7e44e6c3753  navcore_8840.380186.Carminat_TomTom
```

## Interface presence (NB1 10.814 vs Blue&Me 9.016)

```
interface               NB1-10.814    BlueMe-9.016
--------------------------------------------------
Authentication          ✓             ✓
CallControl3            ✓             ✓
ChargeStation           ✓             ·
Feature                 ✓             ✓
Focus                   ✓             ✓
HidReport               ✓             ✓
ImageFlow               ✓             ·
ImageFlow2              ✓             ·
Location                ✓             ✓
LocationCategory        ✓             ✓
LocationStorage         ✓             ✓
NavTerminate            ✓             ·
PositioningSensor       ✓             ✓
ResourceStatus          ✓             ·
Route                   ✓             ✓
RouteConstructor        ✓             ✓
RouteInstruction        ✓             ✓
Setting                 ✓             ✓
Settings                ·             ✓
SpeechDialog            ✓             ·
```

**Shared by both (13):** Authentication, CallControl3, Feature, Focus, HidReport,
Location, LocationCategory, LocationStorage, PositioningSensor, Route,
RouteConstructor, RouteInstruction, Setting.

**Only in NB1 10.814 (6):** ChargeStation, **ImageFlow**, **ImageFlow2**,
NavTerminate, ResourceStatus, SpeechDialog.

**Only in Blue&Me 9.016 (1):** Settings (a plural variant alongside `Setting`).

## What this proves

1. **A stable NavCore core generalizes across the family.** The 13 shared
   interfaces — authentication, focus/source control, HID (touch/knob),
   positioning, routing, locations, settings, call control — are the nav/HMI
   engine, present identically in a 2010 Fiat handheld-class unit and the 2013+
   Mazda box. The catalogue recovered from NB1 is *mostly* the NavCore engine, not
   Mazda-specific glue.

2. **ImageFlow is the CarPlay enabler, and it is NB1-generation.** The two
   video-buffer interfaces (`ImageFlow`, `ImageFlow2`) — the ones this project
   exploits to push a CarPlay picture onto the Mazda screen — are **absent** in
   Blue&Me 9.016, which renders nav on its own display and never streams video to
   a host. Along with `ResourceStatus`, `NavTerminate` and `ChargeStation`, they
   appear in the NB1 line precisely because NB1's job is to *be* a remote display
   source over USB. This is the architectural reason the retrofit is possible.

3. **The CMarshalLib wire model is confirmed by a second, unrelated binary.**
   Carminat 8.840 has no nav app in its ttsystem (its `bin/ttn` is just
   `cd /bin; ./ttdiag -swl; reboot`; the app loads from the map SD card), but its
   `vehicledaemon` exposes the full `CMarshalLib` RTTI surface:
   `AddParam`/`GetParam` typed scalar overloads (`a`=int8 `h`=uint8 `s`=int16
   `t`=uint16 `i`=int32 `j`=uint32 `x`=int64 `y`=uint64, **plus `f`=float
   `d`=double**), `GetInterfaceIdEPhjRt` (u16 interface id), `IsBigEndian` /
   `iEndianBig` (negotiated byte order), `txdr_bool`. This independently validates
   the wire encoding documented in `FINDINGS.md`, and adds float/double to the
   param-type table. CMarshalLib therefore spans at least 8.x → 10.x; it is simply
   not RTTI-exposed in the Blue&Me 9.016 `ttn`.

4. **Map DRM is family-wide.** Blue&Me 9.016 carries the same Trip scheme
   (`CTripEncryptionBlowFish`, `…BlowFishRSA`, `…Strategy`) as NB1 — Blowfish bulk
   cipher + RSA-wrapped key. The map-encryption design is shared, not NB1-specific.

## Methodology notes (what each build gives up statically)

| | interfaces | per-method catalogue | CMarshalLib RTTI |
|---|---|---|---|
| NB1 10.814 `ttn` | 19 | **113 methods** (`…Proxy<n>OnUnmarshall<Method>`) | yes |
| Blue&Me 9.016 `ttn` | 14 | none emitted | no |
| Carminat 8.840 (helper) | 0 (no nav app) | — | yes (in `vehicledaemon`) |

- The **interface list** is recoverable from every build (the proxy RTTI names
  `Ci<Iface><Male|Female>Proxy` are always present).
- The **per-method** catalogue is only statically recoverable from the 10.x build,
  which emits one mangled `OnUnmarshall<Method>` symbol per RPC call. 9.x and
  earlier expose the interface classes but not the individual handlers.
- `dump_catalogue.sh` was made robust to empty sections during this port (a grep
  with no matches used to abort it under `set -e`).

## Reproduce

Firmware is not shipped; fetch your own device's image, then:

```bash
cd emulation
./fetch_firmware.sh 9.016.go750_blue_me_v1.CAB-navcore-GO_Blue_Me.cab
python3 -I unpack.py firmware/<name>/<name>.cab build/<name>
# cpio rootfs is carved under build/<name>/carved/...extracted/<off>/decompressed.bin
#   extract it (bsdtar -xf <that cpio>) -> bin/ttn is the NavCore app
bash dump_catalogue.sh build/<name>/rootfs/bin/ttn
python3 -I diff_catalogue.py \
  NB1-10.814=build/10.814/content/rootfs/bin/ttn \
  BlueMe-9.016=build/<name>/rootfs/bin/ttn
```
