# Software architecture & build order

The project is ~90% software. The hard research (protocol + auth) is done; the
rest is integration, much of it reusing existing CarPlay-receiver projects.

## Module map

| Module | Role | Status | Reuses |
|---|---|---|---|
| [`nb1.auth`](../src/nb1/auth.py) | mutual HMAC-SHA1 handshake; key loaded at runtime | ✅ done | — |
| [`nb1.keytool`](../src/nb1/keytool.py) | extract the PSK from firmware/config *you own* | ✅ done | — |
| [`nb1.prism`](../src/nb1/prism.py) | SLIP + PRISM framing / reflection-RPC | 🟡 framing done, RPC catalogue TODO | — |
| [`nb1.video`](../src/nb1/video.py) | CarPlay frame → 480×272 (scale/AA/RGB565) + touch map | ✅ done | Pillow |
| [`setup_usb_gadget.sh`](../src/scripts/setup_usb_gadget.sh) | ConfigFS composite gadget (UVC/HID/UAC/ACM) | 🟡 ACM up, UVC/HID/UAC TODO | Linux gadget |
| CarPlay receiver | talk to the Carlinkit dongle, decode H.264 | ⬜ integrate | **node-carplay / FastCarPlay** |
| orchestrator | boot → auth → publish → stream → input loop | ⬜ to write | all of the above |
| [`tools/verify/oracle.py`](../tools/verify/oracle.py) | firmware HMAC under emulation (golden oracle) | ✅ done | Unicorn |
| [`tools/sim/*`](../tools/sim) + [`demo/`](../demo) | emulators, resolution/AA studies | ✅ done | Pillow / WebCrypto |

✅ works · 🟡 partial · ⬜ not started

## Data path (runtime)

```
iPhone ──wireless──▶ Carlinkit dongle ──USB──▶ Raspberry Pi
      ▲                                           │
      │                        node-carplay decode (H.264)
      │                        nb1.video: scale + AA + RGB565
   (CarPlay)                   USB gadget: UVC/HID/UAC/ACM
      │                                           │
   touch/knob ◀── HID ◀── Mazda head unit ◀──USB──┘ ──▶ 480×272 screen
```

See [`diagrams/architecture.svg`](diagrams/architecture.svg).

## Suggested build order

1. **Auth + control channel (desk).** `nb1.auth` ✅ and `nb1.prism` SLIP/PRISM ✅.
   Run [`tools/sim/emulator.py`](../tools/sim/emulator.py) — two virtual parties
   already complete the handshake and a mock session over real framing.
2. **CarPlay receiver (desk).** Wire up **node-carplay** / **FastCarPlay** with a
   Carlinkit dongle on a laptop/Pi; get decoded frames + inject touch. No car needed.
3. **Video pipeline (desk).** Feed those frames through `nb1.video` at 960×540 →
   480×272, RGB565. Validate look with [`fullsim.py`](../tools/sim/fullsim.py).
4. **USB gadget (Pi).** Finish [`setup_usb_gadget.sh`](../src/scripts/setup_usb_gadget.sh):
   UVC (480×272 + 960×540), HID (touch+knob), UAC. Verify a laptop host sees them.
5. **On-car bring-up.** Connect to the head unit; finish the reflection-RPC
   catalogue and tune UVC/HID descriptors to what the HU accepts. ← the hardware mile.
6. **Polish.** Startup time, NAV long-press to toggle CarPlay/factory, reverse-gear
   behaviour, audio routing.

## Resolution decision

The panel is 480×272 (AR 1.7647). Across candidate dongle resolutions
([`fullsim.py`](../tools/sim/fullsim.py)):

| Source | Aspect fit | Downscale | Verdict |
|---|---|---|---|
| 480×272 | exact | 1.0× | crispest **if** the phone/dongle accepts it |
| **960×540** | ~1px bars | 2.0× | **best in-spec fallback** — fills, ~0.7% error |
| 800×480 | 13px pillarbars | 1.7× | CarPlay minimum; bars or +5.9% stretch |
| 1280×720 | 13px bars | 2.7× | fine, more downscale |
| 1920×720 | 46px letterbox | 4.0× | avoid |

Touch is mapped **through the letterbox** to CarPlay's normalized 0–10000 space;
taps on black bars are ignored (see `nb1.video.panel_to_carplay`).
