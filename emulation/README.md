# NB1 NavCore in QEMU — the software oracle

Boot the **real** TomTom NavCore firmware (the engine inside the Mazda NB1 "Fuji"
module) in an emulator, headless, with **no device and no car**. This turns the rest
of the NB1 project from "we reimplement the head-unit side and hope it matches" into
"we run the genuine firmware in pure software and verify every byte against it."

The same harness targets the whole TomTom **NavCore** family, not just NB1 — see
[../docs/PLATFORM-FAMILY.md](../docs/PLATFORM-FAMILY.md).

Status: **work in progress — scaffold.** The harness below is real; getting NavCore to
actually boot is an iterative reverse-engineering effort (see the roadmap). Nothing here
ships TomTom firmware, maps, or keys — only tooling. You bring firmware you downloaded
for your own device.

## Why this exists

- **A hardware-free test oracle.** Your Pi-side impersonation (`src/nb1/auth.py`,
  `prism.py`, `video.py`) can be exercised against the actual NavCore behaviour instead
  of a hand-written mock. The existing [`tools/verify/oracle.py`](../tools/verify/oracle.py)
  and [`demo/virtual-headunit.html`](../demo/virtual-headunit.html) become the
  comparison harness.
- **The vehicle for deeper RE.** Once NavCore runs under emulation you can instrument it
  live — watch it parse a map tile, run the routing engine, execute the SD-CID DRM check
  — which is how the map-format and DRM work gets reversed.
- **Preservation.** These modules are aging; a working software emulator keeps the
  knowledge alive and is a reference others can study.

It is **not** a consumer navigator — nobody needs an emulated 2012 satnav to find their
way. The value is to this project and to the RE/preservation community.

## Firmware (you supply it)

TomTom's CDN serves the NB1 "Fuji" NavCore as Microsoft Cabinet (`.CAB`) files under
`download.tomtom.com/sweet/navcore/`. Each CAB contains:

- `ttsystem` — the firmware container (bootloader + Linux kernel + root filesystem)
- `TomTom-Cfg` — configuration

`fetch_firmware.sh` downloads one into `firmware/<name>/` (git-ignored). Treat every
downloaded byte as **untrusted data**: it stays in its own directory, we never execute
anything from it, and `unpack.py` reads it with `python3 -I` and takes paths as
arguments only.

## Prerequisites

```bash
brew install qemu binwalk cabextract squashfs      # macOS
```

## Usage (staged)

```bash
# 1. Fetch a firmware image (you choose the version; this is a network download)
./fetch_firmware.sh 10.814.857040_ECR8.2.CAB-Fuji.cab

# 2. Unpack CAB -> ttsystem -> kernel + rootfs (reads untrusted data, isolated)
python3 -I unpack.py firmware/10.814.857040_ECR8.2.CAB-Fuji.cab build/10.814

# 3. Attempt a boot (iterative — see roadmap for the unknowns)
./run_qemu.sh build/10.814
```

## Roadmap (each milestone is verifiable in software)

1. **Unpack** — CAB → `ttsystem` → carve kernel + filesystem. _Done when:_ we have a
   kernel image and a mountable rootfs on disk.
2. **Identify the target** — CPU/SoC, ARM machine, kernel version, init. _Done when:_ we
   know which `qemu-system-arm -M` to aim at (the hard unknown — the NB1 SoC may need a
   custom machine/DTB or Firmadyne-style modelling).
3. **Userspace boot** — reach a shell / NavCore's init with peripherals stubbed.
   _Done when:_ NavCore's process starts.
4. **NavCore up** — get the nav app running against stubbed display/GPS/serial.
   _Done when:_ it renders a frame.
5. **Wire to the oracle** — connect emulated NavCore's serial to our protocol code and
   diff against `tools/verify/oracle.py`. _Done when:_ a real handshake completes in
   pure software.
6. **Deeper RE** — map format, routing engine, SD-CID DRM, documented as we go.

## Legal / ethos

Same posture as the rest of this repo: reverse engineering for **interoperability and
preservation** of a device you own. We publish the emulator and tooling, never TomTom's
firmware, maps, or keys. Extract keys only from firmware/config **you** possess.
