# Legal notes & the key

This project is **interoperability** work: it lets a device you own (your car)
keep working with a replacement part you built. That is broadly protected —
notably in the EU, the Software Directive (2009/24/EC, Art. 6) explicitly permits
decompilation for interoperability. This repository ships the **protocol code**
that uses that right.

## Why there is no key in this repo

The nav box and head unit authenticate with a **pre-shared key (PSK)** that is
TomTom's. We do **not** ship it. Not because it is hard to find — it sits in the
clear inside the nav unit's own config blob — but because **redistributing** an
authentication key is the legally risky act, independent of how easy it is to
extract:

- **Circumvention law.** The key is part of an access-control / authentication
  mechanism. Distributing the means to bypass a technological protection measure
  can be unlawful even where you may extract it yourself (EU Copyright Directive
  2001/29/EC Art. 6; US DMCA §1201). Redistributed auth keys have repeatedly
  drawn takedowns (CSS, AACS).
- **Trade secret.** An embedded secret can remain protected; extractability does
  not waive that.
- **Firmware licence.** The firmware image came under terms; redistributing its
  contents can breach them.

A secret being *discoverable* is not the same as it being *published*.

## How you get the key: extract your own

You own your car and its firmware. Extracting the key from a device/firmware you
own, for interoperability, is the defensible path. Use the included tool:

```bash
python -I src/nb1/keytool.py /path/to/your/fuji_config.tlv --write
```

It scans a file **you provide** for the key record and writes `nb1_key.bin`
(git-ignored). At runtime `nb1.auth.load_key()` reads it — or you can set
`NB1_PSK` / `NB1_PSK_FILE`. Nothing in this repo contains or fingerprints the key.

> The emulators and tests use a **random demo key** (`nb1.auth.demo_key()`), not
> the PSK. The handshake is symmetric, so a shared random key proves the protocol
> works with zero real-key material.

## Trademarks

"TomTom", "Mazda", "Apple" and "CarPlay" are trademarks of their respective
owners. This is an independent, unofficial project, not affiliated with or
endorsed by any of them. The USB VID/PID and identity strings exist only so the
head unit recognises the interface; they assert no origin or endorsement. The
emulator renders generic, non-branded UI and ships no Apple artwork.

## No warranty

Modifying your car's wiring and infotainment carries risk. This is provided
as-is, with no warranty; you are responsible for your own vehicle, local laws
and safe installation. See [`../LICENSE`](../LICENSE).

*This document is engineering guidance, not legal advice. If in doubt about your
jurisdiction, consult a lawyer.*
