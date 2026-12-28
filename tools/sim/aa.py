#!/usr/bin/env python3
"""Anti-aliasing study: naive native 480x272 (jaggy) vs supersampled (smooth)."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "src"))
from PIL import Image, ImageDraw  # noqa: E402
import sim                        # noqa: E402
from nb1 import video            # noqa: E402

OUT = sim.OUT
NEAREST = Image.Resampling.NEAREST


def panel(img480, title, sub, zoom=3):
    big = img480.resize((480 * zoom, 272 * zoom), NEAREST)
    c = Image.new("RGB", (big.width, big.height + 70), (0, 0, 0))
    c.paste(big, (0, 70))
    d = ImageDraw.Draw(c)
    d.text((12, 12), title, font=sim.F(30, True), fill=(255, 255, 255))
    d.text((12, 46), sub, font=sim.F(19), fill=(170, 175, 185))
    return c


def aa_compare(name, drawer):
    naive = drawer(480, 272)
    smooth = video.supersample(drawer(960, 540), factor=2)
    panels = [panel(naive, "NAIVE native", "aliased / jaggy edges"),
              panel(smooth, "ANTI-ALIASED", "supersample + Lanczos + unsharp")]
    gap = 20
    W = sum(p.width for p in panels) + gap * (len(panels) + 1)
    H = panels[0].height + 92
    c = Image.new("RGB", (W, H), (12, 12, 14))
    d = ImageDraw.Draw(c)
    d.text((gap, 22), f"Anti-aliasing the native 480x272 '{name}' (3x zoom)",
           font=sim.F(30, True), fill=(255, 255, 255))
    x = gap
    for p in panels:
        c.paste(p, (x, 80))
        x += p.width + gap
    out = os.path.join(OUT, f"aa_{name}.png")
    c.save(out)
    return out


if __name__ == "__main__":
    for p in [aa_compare("maps", sim.draw_maps), aa_compare("home", sim.draw_home)]:
        print(p)
