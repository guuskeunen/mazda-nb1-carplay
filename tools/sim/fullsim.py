#!/usr/bin/env python3
"""
End-to-end emulation of the whole box, in software, with no car and no hardware.

Models the real data path the Pi will run:

  [CarPlay source @ dongle resolution]
        -> node-carplay decode (H.264)            (simulated: we render frames)
        -> Pi pipeline: aspect-fit scale + anti-alias   (nb1.video.pipeline)
        -> pixel-format convert to RGB565               (nb1.video.to_rgb565)
        -> feed UVC gadget
  [Mazda head unit @ 480x272 panel]  <- displays it

...across every resolution the dongle might negotiate, so we can pick the one
that looks best and catch aspect-ratio / letterbox / touch-mapping bugs now.
Also traces the boot+auth+video-start handshake (real HMAC primitive, demo key)
and the touch round-trip, including the classic "forgot the letterbox" bug.

Reuses nb1.video (shared with the real runtime) and nb1.auth (demo key only).
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "src"))
from PIL import Image, ImageDraw  # noqa: E402
import sim                        # noqa: E402
from nb1 import auth, video       # noqa: E402

OUT = sim.OUT
NEAREST = Image.Resampling.NEAREST
PANEL = video.PANEL
PANEL_AR = video.PANEL_AR


def F(sz, bold=False):
    return sim.F(sz, bold)


CANDIDATES = [
    (480, 272, "480x272", "native (sub-spec; phone may refuse)"),
    (800, 480, "800x480", "CarPlay minimum"),
    (960, 540, "960x540", "16:9 small"),
    (1280, 720, "1280x720", "16:9 HD"),
    (1920, 720, "1920x720", "ultrawide"),
]


def handshake_trace():
    log = []

    def L(s):
        log.append(s)

    key = auth.demo_key()  # DEMO key: proves the math, ships no real key
    L("1. USB enumerate      HU(host) sees gadget VID=0x1390 PID=0x0006 (UVC/UAC/HID/ACM)")
    L("2. CDC-ACM up         control channel /dev/ttyGS0 @115200, SLIP framing")
    hu_nonce = auth.generate_nonce()
    board_nonce = auth.generate_nonce()
    pb = auth.compute_proof(key, hu_nonce, board_nonce)
    hu_ok = auth.verify_proof(key, hu_nonce, board_nonce, pb)
    ph = auth.compute_proof(key, board_nonce, hu_nonce)
    bd_ok = auth.verify_proof(key, board_nonce, hu_nonce, ph)
    bad = auth.compute_proof(auth.demo_key(), hu_nonce, board_nonce)  # different key
    rej = auth.verify_proof(key, hu_nonce, board_nonce, bad)
    L(f"3. Authentication     HU->nonce {hu_nonce.hex()}  board->nonce {board_nonce.hex()}")
    L(f"                      board proof {pb.hex()}  -> HU {'ACCEPT' if hu_ok else 'REJECT'}")
    L(f"                      HU    proof {ph.hex()}  -> board {'ACCEPT' if bd_ok else 'REJECT'}")
    L(f"                      imposter (wrong key) -> {'ACCEPT!!' if rej else 'REJECTED (good)'}")
    L("4. InterfacePublication  board advertises: video(480x272), HID(touch+knob), audio")
    L("5. SourceControl      HU: SourceAvailable(NAV); user presses NAV -> SelectSource(NAV)")
    L("6. VideoControl.Start HU opens UVC stream -> frames flow -> CarPlay visible")
    return log, (hu_ok and bd_ok and not rej)


def label_panel(img480, title, sub, zoom=2, bars=None):
    big = img480.resize((PANEL[0] * zoom, PANEL[1] * zoom), NEAREST)
    if bars:
        d = ImageDraw.Draw(big)
        ox, oy, x1, y1 = [v * zoom for v in bars]
        d.rectangle([ox, oy, x1 - 1, y1 - 1], outline=(255, 215, 0), width=2)
    pad = 60
    c = Image.new("RGB", (big.width, big.height + pad), (0, 0, 0))
    c.paste(big, (0, pad))
    d = ImageDraw.Draw(c)
    d.text((10, 8), title, font=F(24, True), fill=(255, 255, 255))
    d.text((10, 36), sub, font=F(15), fill=(175, 180, 190))
    return c


def resolution_grid():
    panels = []
    for sw, sh, lab, note in CANDIDATES:
        out, box = video.pipeline(sim.draw_home(sw, sh), mode="fit", fmt="rgb565", aa=True)
        g = video.fit_geometry(sw, sh)
        if g["bar_x"] > 1:
            bars = f"pillarbox {g['bar_x']}px x2"
        elif g["bar_y"] > 1:
            bars = f"letterbox {g['bar_y']}px x2"
        else:
            bars = "no bars (fills)"
        sub = f"AR {g['src_ar']:.3f} -> {bars}  |  {g['downscale']:.2f}x down"
        panels.append(label_panel(out, lab, sub, zoom=2, bars=box))
    gap = 16
    W = sum(p.width for p in panels) + gap * (len(panels) + 1)
    H = panels[0].height + 70
    c = Image.new("RGB", (W, H), (12, 12, 14))
    d = ImageDraw.Draw(c)
    d.text((gap, 20), "CarPlay at each dongle resolution -> Pi aspect-fit+RGB565 -> Mazda 480x272 "
           "(2x; gold box = live pixels)", font=F(22, True), fill=(255, 255, 255))
    x = gap
    for p in panels:
        c.paste(p, (x, 58))
        x += p.width + gap
    out = os.path.join(OUT, "e2e_resolutions.png")
    c.save(out)
    return out


def recommended():
    P = []
    for name, drawer in sim.SCREENS.items():
        out, box = video.pipeline(drawer(960, 540), mode="fit", fmt="rgb565", aa=True)
        P.append(label_panel(out, name, "960x540 -> fit -> RGB565", 3, box))
    gap = 18
    W = sum(p.width for p in P) + gap * (len(P) + 1)
    H = P[0].height + 70
    c = Image.new("RGB", (W, H), (12, 12, 14))
    d = ImageDraw.Draw(c)
    d.text((gap, 20), "RECOMMENDED output: 960x540 source, aspect-fit, RGB565, anti-aliased (3x)",
           font=F(22, True), fill=(255, 255, 255))
    x = gap
    for p in P:
        c.paste(p, (x, 58))
        x += p.width + gap
    out = os.path.join(OUT, "e2e_recommended.png")
    c.save(out)
    return out


def touch_roundtrip():
    sw, sh = 800, 480
    _, box = video.pipeline(sim.draw_home(sw, sh), mode="fit")
    ox, oy, x1, y1 = box
    rows = []
    for px, py, what in [(ox, 136, "left edge of content"),
                         (240, 136, "screen centre"),
                         (x1, 136, "right edge of content"),
                         (5, 136, "inside the black pillarbar")]:
        good = video.panel_to_carplay(px, py, box)
        bug = (round(px / PANEL[0] * 10000), round(py / PANEL[1] * 10000))
        rows.append((what, (px, py), good, bug))
    return box, rows


if __name__ == "__main__":
    print("=" * 78)
    print("BOOT + AUTH + VIDEO-START SEQUENCE")
    print("=" * 78)
    trace, ok = handshake_trace()
    for line in trace:
        print("  " + line)
    print(f"\n  => handshake {'OK: authenticated, video starts, imposter blocked' if ok else 'FAILED'}\n")

    print("=" * 78)
    print("RESOLUTION DECISION  (aspect-fit into 480x272, PANEL_AR=%.4f)" % PANEL_AR)
    print("=" * 78)
    best = None
    for sw, sh, lab, note in CANDIDATES:
        g = video.fit_geometry(sw, sh)
        if g["bar_x"] > 1:
            bars = f"pillar {g['bar_x']}px x2"
        elif g["bar_y"] > 1:
            bars = f"letter {g['bar_y']}px x2"
        else:
            bars = "none"
        waste = (g["bar_x"] * PANEL[1] + g["bar_y"] * PANEL[0]) * 2
        score = (waste, abs(g["stretch_pct"]), g["downscale"])
        if sw >= 800 and (best is None or score < best[0]):
            best = (score, lab)
        print(f"  {lab:<10}{g['src_ar']:>7.3f}{bars:>16}{g['downscale']:>8.2f}x  "
              f"{g['stretch_pct']:>+7.1f}%   {note}")
    print(f"\n  => best in-spec fallback: {best[1]}   (least black bars, least distortion)")
    print("     native 480x272 is crispest IF the phone/dongle accepts it (no scaling).\n")

    print("=" * 78)
    print("TOUCH ROUND-TRIP  (panel pixel -> CarPlay normalized 0..10000)")
    print("=" * 78)
    box, rows = touch_roundtrip()
    print(f"  pillarboxed 800x480: content x in [{box[0]}..{box[2]}] (bars {box[0]}px each side)")
    print(f"  {'tap':<26}{'panel':>12}{'correct':>16}{'naive-bug':>16}")
    for what, panel_xy, good, bug in rows:
        gs = "IGNORED(bar)" if good is None else str(good)
        print(f"  {what:<26}{str(panel_xy):>12}{gs:>16}{str(bug):>16}")
    print("  => taps must be inverse-mapped through the letterbox; the naive map is")
    print("     wrong near the edges and mis-fires inside the black bars.\n")

    print("=" * 78)
    print("RENDERS")
    print("=" * 78)
    for p in [resolution_grid(), recommended()]:
        print("  " + p)
