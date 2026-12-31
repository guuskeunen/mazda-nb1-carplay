# The NavCore platform family — other cars that run the same TomTom engine

The Mazda **NB1 "Fuji"** is not a one-off. It is one member of a family of OEM
in-dash units all built on TomTom's **NavCore** engine (embedded Linux + a stripped
C++ application, `/bin/ttn`). That matters for this project because the extractor in
[`emulation/`](../emulation/) targets the **shared NavCore core** — so the
reverse-engineering of NB1's firmware generalises to the whole family. What stays
per-vehicle is the *car-side interface* (how the box talks to the head unit).

**This is now confirmed, not assumed.** Fiat Blue&Me 9.016 and Renault Carminat
8.840 were torn down with the same tooling and diffed against NB1 10.814: they share
a 13-interface NavCore core, the CMarshalLib wire model holds (it even appears in
Carminat's 8.x `vehicledaemon`), and the Trip map-DRM is family-wide. The one big
difference is telling — the CarPlay video interfaces (`ImageFlow`/`ImageFlow2`) are
**NB1-generation only**, absent in the older integrated units, because streaming
video to a host head unit is exactly what the NB1 box adds. Full comparison in
**[../emulation/CATALOGUE-DIFF.md](../emulation/CATALOGUE-DIFF.md)**.

## Members (NavCore builds are community-reported — verify per device)

| OEM unit | Cars (reported) | NavCore build | Relationship to this project |
|---|---|---|---|
| **Mazda NB1 / NB1 Live** | Mazda 2 / 3 / 6 / CX‑5 / CX‑9, ~2012–2016 | 10.817 | **Primary target.** Car-side USB-composite protocol + HMAC auth already reversed in this repo. |
| Mazda NVA‑SD8110 | Older Mazda | 9.865 | Same engine, earlier build. |
| **Renault Carminat TomTom / LIVE** | Clio, Mégane III, Scénic III, Laguna III, Espace IV, Fluence, Latitude, Koleos (2009–2014); codename *beaumont* | 8.842 / 9.846 / 9.884 | **Closest cousin.** Already being reversed ([carminat-tomtom-live-re](https://github.com/andronedev/carminat-tomtom-live-re)) incl. QEMU + Ghidra. **Teardown note:** the 8.840 firmware CAB has *no* nav app — its `bin/ttn` is a boot wrapper; NavCore loads from the map **SD card**. |
| Fiat **Blue&Me TomTom** | Fiat / Lancia / Alfa | 9.016 | Same NavCore, a dockable (GO-derived) unit. **Torn down (9.016):** 14 interfaces, the shared core, no `ImageFlow` — see [CATALOGUE-DIFF](../emulation/CATALOGUE-DIFF.md). |
| Toyota (Eclipse-based TomTom) | Some Toyota models | 7.827 / 7.833 | Older NavCore. |
| TomTom GO / ONE / Rider (consumer) | — (standalone) | various | Pure NavCore, no car interface — the simplest emulation case. |

Sources: TomTom's own Carminat launch material and the carminat RE project; OEM→NavCore
build mapping and Renault model list are from enthusiast forums (navitotal / gpsurl), so
treat the exact model/build pairings as leads to confirm per device, not gospel.

## What transfers across the family, and what doesn't

**Transfers (one harness serves all) — the NavCore software layer:**
- firmware unpack (`ttsystem` → kernel + rootfs) and QEMU boot
- the map + POI formats (POI is standard **OV2**; the routing map is encrypted — TomTom's
  own patents say map data is encrypted specifically so the format can't be reversed → a
  real crack)
- the LIVE online-services protocol and HOME/MyDrive update path (undocumented publicly →
  an unserved RE target)
- the SD-CID DRM / bootloader signature scheme

**Per-vehicle (needs its own RE each) — the car-side interface:**
- Mazda NB1 talks to the head unit over **USB composite** (UVC video + HID touch/knob +
  UAC audio + CDC-ACM serial) with the HMAC challenge/response this repo already cracked.
- Carminat, Blue&Me, Toyota each wire to their car differently; the NavCore side is the
  same, the glue is not.

So: **NB1 is the best first target** (we already own the car-side), Carminat is the
natural second (built-in, same LIVE era, prior art to build on), and the consumer GO/ONE
units are the easiest pure-NavCore boot if we just want the engine up.

## Beyond the NavCore family (adjacent realms, for later)

- **More TomTom surface to add:** a modern `ttsystem` unpacker/patcher (the old `yDGpatch`
  is ~15 years stale), OV2/map-format tooling, and the **LIVE / HOME / MyDrive protocol**
  (genuinely undocumented). Existing lineage to lean on: [opentom](https://github.com/george-hopkins/opentom)
  and its forks.
- **Other OEM nav (Audi RNS‑E, VW RNS, Porsche PCM, Mercedes COMAND, Subaru):** a *different*
  ecosystem — mostly **Harman/Becker on QNX**, not TomTom/Linux — so NB1 knowledge does **not**
  transfer; it's a fresh target family. Real but smaller RE scene exists (e.g. a Porsche
  PCM 3.1 toolkit recovered an activation-code algorithm from QNX firmware; Subaru/Harman
  work from the 2015 Miller–Valasek research). Interesting as a separate project, not a
  cheap extension of this one.
- **Windows Embedded Automotive (WinCE)** _(backlog)_: Ford **SYNC 1/2**, **Fiat Blue&Me**
  (also paired with TomTom as *Blue&Me TomTom*), early Kia/Hyundai **UVO**. A *different OS
  world* — Windows CE, not Android/Linux — so nothing here transfers. But firmware is
  downloadable, and the **WinCE-era SYNC/Blue&Me** end is far less picked over than the
  active SYNC 3 (QNX) modding scene. Worth picking up later; emulation would hit the same
  vendor-HAL wall as the S3C6410.
