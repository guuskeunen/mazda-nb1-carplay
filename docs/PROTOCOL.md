# Protocol — how the NB1 box talks to the head unit

Reconstructed from the firmware and verified against the device's own code. The
head unit (HU) is the **USB host**; the nav box is a **composite USB device**.

## 1. USB composite device

The box enumerates as `VID 0x1390 / PID 0x0006` with four functions:

| Function | Class | Carries |
|---|---|---|
| **UVC** | video | the nav picture — 480×272 (this is where CarPlay frames go) |
| **HID** | input | touch digitizer (16-bit X/Y) + Commander rotary knob |
| **UAC** | audio | nav prompts / CarPlay audio |
| **CDC-ACM** | serial | the control channel (`/dev/ttyGS0`, 115200 8N1) |

The panel is **480×272, RGB565**, aspect ratio 1.7647.

## 2. Control stack (over CDC-ACM)

```
CDC-ACM serial
  └── SLIP framing                     (nb1.prism: implemented)
        └── PRISM frames               (channel/seq/length header: implemented)
              └── reflection RPC        (symmetric Male/Female proxy per interface)
                    └── interfaces (recovered from ttn 10.814): Authentication,
                        Focus (source/NAV), ImageFlow (video), HidReport (touch/knob),
                        Feature, Setting, Route/RouteConstructor/RouteInstruction,
                        Location/LocationStorage/LocationCategory, ChargeStation,
                        SpeechDialog, PositioningSensor, ResourceStatus, NavTerminate
```

SLIP uses the standard `END=0xC0 / ESC=0xDB` byte-stuffing. Each PRISM frame
carries `channel, flags, seq(u16), length(u16)` then its payload.

## 3. Authentication (the hard part — solved)

Mutual challenge/response on the pre-shared key:

```
proof = HMAC_SHA1(key = PSK, message = nonce_a ‖ nonce_b)[:10]
```

- `nonce`   — 8 random bytes each side
- `key`     — the PSK, used as **raw bytes**
- `message` — 16 bytes: the nonce that **arrived first**, then the local nonce
- `proof`   — first **10 bytes (80 bits)** of the HMAC-SHA1 digest

Sequence:

```
box → HU : request / identity
HU  → box: challenge(hu_nonce)
box → HU : proof(box_nonce, HMAC(hu_nonce ‖ box_nonce)[:10])
HU  → box: proof(HMAC(box_nonce ‖ hu_nonce)[:10])      ← mutual
```

This primitive was proven **bit-identical** to the HU's own code by running the
firmware's real HMAC routine under a Unicorn ARM CPU
([`tools/verify/oracle.py`](../tools/verify/oracle.py)) and comparing against
[`nb1.auth`](../src/nb1/auth.py) over random inputs
([`tools/sim/validate.py`](../tools/sim/validate.py)).

The key itself is **not** in this repo — see [LEGAL.md](LEGAL.md).

## 4. Session bring-up

After auth, the box publishes its interfaces; the HU exposes a **NAV** source;
pressing **NAV** selects it; `VideoControl.Start` opens the UVC stream and frames
flow. Touch/knob events travel back over HID. See the live walk-through in
[`tools/sim/emulator.py`](../tools/sim/emulator.py) and
[`demo/virtual-headunit.html`](../demo/virtual-headunit.html).

## 5. What is still open

The wire formats above are understood, and the **full reflection catalogue** — 19 interfaces,
every method, each interface's `u16` id, and the typed-scalar parameter encoding — has now been
recovered **statically from the `ttn` binary** (no car needed). See
[`emulation/FINDINGS.md`](../emulation/FINDINGS.md) for the per-method tables and the CarPlay-critical
subset (`Authentication`, `Focus`, `ImageFlow`/`ImageFlow2`, `HidReport`, `Feature`, `Setting`,
`ResourceStatus`, `NavTerminate`).

What still remains is small: the per-method **numeric selector** (an ordinal within each interface —
pull it from each interface's `OnUnmarshall(u8*,u32)` switch, or read it live under the emulation
harness) and the **UVC/HID/UAC descriptors** — the TODOs in [`nb1.prism`](../src/nb1/prism.py) and
[`setup_usb_gadget.sh`](../src/scripts/setup_usb_gadget.sh). The USB descriptors are best confirmed on
a real head unit, which is where community testing helps most.
