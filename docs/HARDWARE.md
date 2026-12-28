# Hardware & install

> ⚠️ You work on your own car at your own risk. Disconnect the battery before
> touching wiring. Confirm every pin with a multimeter — do not trust wire colours.

## Bill of materials

| Part | Notes | ~Cost |
|---|---|---|
| **Raspberry Pi 4** (2–4GB) | needs simultaneous USB-C gadget (dwc2) + USB-A host, HW H.264 | €40–60 |
| microSD (high-endurance) or USB SSD | OS + app; endurance matters in a car | €10–20 |
| **Carlinkit CPC200-CCPA** (wireless) or **CCPW** (wired) | holds the Apple MFi chip → genuine CarPlay | €30–50 |
| **12V→5V buck**, automotive, 5V/≥3A (5A better) | wide input + spike protection; USB-C or 5V/GND out | €8–15 |
| Inline fuse / add-a-fuse | on the 12V tap | €5 |
| USB-A female pigtail + heatshrink | for the one clean splice (see below) | €3 |
| Case + small heatsink | car temps; fanless | €10–20 |

Total ≈ **€110–170**, most of it the Pi + dongle.

## The CarPlay source — the Carlinkit dongle is mandatory

Real CarPlay needs Apple's **MFi authentication**, and that handshake requires
Apple's crypto co-processor. The Pi doesn't have one, so **you cannot get CarPlay
by plugging an iPhone straight into the Pi.** The **Carlinkit dongle is the piece
that holds the licensed MFi chip** — it does the iPhone↔CarPlay handshake and hands
the Pi plain H.264 video + audio + a touch channel (over USB, via `node-carplay`).

- **Wired vs wireless describes only the phone↔dongle link, not whether you need
  the dongle:**
  - **Wired** (CCPW / U2W): iPhone connects to the dongle by cable → dongle to the
    Pi by USB. Cheapest, lowest-latency, simplest — recommended for bench testing.
  - **Wireless** (CCPA): iPhone pairs to the dongle over Wi-Fi/BT → dongle to the
    Pi by USB.
- ❌ iPhone cabled **directly to the Pi** (no dongle) → no CarPlay (no MFi auth).
- There is **no pure-software substitute** for the dongle; it's the one required
  piece for *live* CarPlay.

**You can test real CarPlay without the car.** The dongle is a USB stick on your
desk, not vehicle hardware. With just a Carlinkit + your iPhone you can run live
CarPlay through the project's real video/touch pipeline on a laptop or Pi — no
Mazda, no NB1 box:

```
iPhone → Carlinkit dongle → USB → node-carplay (H.264 decode)
   → nb1.video.pipeline()  (downscale to 480×272, RGB565)
   → 480×272 window        → click → nb1.video.panel_to_carplay() → touch back
```

Only the final step — physically bridging this to the head unit over the nav USB —
needs the car. With no dongle at all, the [browser emulator](../demo/virtual-headunit.html)
still proves the pipeline by feeding it a CarPlay screenshot/recording (mock frames,
not a live phone).

## The connection — this is the only real hardware task

The nav link is a clean **4-wire USB** connector on the nav unit
([`diagrams/connector-pinout.svg`](diagrams/connector-pinout.svg)):

| Pin | Signal |
|---|---|
| 2A | USB power (VBUS, +5V) |
| 2B | USB data **+** (D+) |
| 2C | USB GND |
| 2D | USB data **−** (D−) — *manual misprints as "+"* |

### Where to tap: the head unit, not the buried box
The nav video runs **box → head unit** over this USB. Intercept at the **head-unit
end** (center-stack pull — usually far easier than the nav box in the driver-side
lower cubby). **Leave the TomTom box in place and disconnected.** The harness plug
that feeds the HU's nav input only runs to that now-dead box, so you can reuse or
splice it harmlessly as the mating connector.

See [`diagrams/wiring.svg`](diagrams/wiring.svg).

### Least-fiddly connection options (best first)
1. **Mating connector / donor plug** — if you can mate the nav harness plug, breakout
   to USB with no cutting.
2. **One splice → then standard USB** — join the 4 wires once to a USB-A female
   pigtail; everything downstream is plug-in USB thereafter. Keep **D+/D− twisted,
   the untwisted part < ~5 cm**, solder + heatshrink, stagger joints. VBUS/GND are
   uncritical.
3. **Direct splice** onto the Pi cable.

Avoid solderless "quick taps" on the **data** pair (stub capacitance hurts USB);
they're fine for **power**.

### Pi side
Power the Pi from the **console 12V → buck → Pi GPIO 5V/GND**, which frees the Pi's
single USB-C port to be the **gadget data link** to the HU. Dongle goes on a USB-A
port. Prefer an **ACC-switched** 12V so the Pi powers with the car.

> ⚠️ The HU records nav-unit "presence/non-presence" at ACC/ON — don't drive with
> it unplugged; swap box→Pi in one go.

## Fits (same NB1 system)
2012–2016 Mazda **CX-5**, and the **Mazda 2 / 3 / 6 / CX-9** of that era that shipped
with **TomTom NB1 ("Fuji")** nav. **Not** the later MZD Connect system (2016.5+) —
that one has its own CarPlay retrofit and is out of scope here.
