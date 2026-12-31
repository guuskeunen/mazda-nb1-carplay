#!/usr/bin/env python3
"""
nb1.video — the frame pipeline that turns a CarPlay frame (whatever resolution
the dongle negotiates) into exactly what the Mazda head unit expects on its
480x272 panel, plus the touch coordinate mapping that goes the other way.

This is shared by the emulator (tools/sim) and by the on-Pi runtime, so the
geometry is identical whether you are testing on a laptop or driving the car.

Panel facts (from the service manual / measurement):
    480 x 272, aspect ratio 1.7647, RGB565 on the wire.

Resolution guidance (see docs/ARCHITECTURE.md for the full table):
    * 480x272  native  — crispest IF the phone/dongle accepts it (no scaling).
    * 960x540  16:9    — best in-spec fallback: fills the panel (no bars),
                         only 2x downscale, ~0.7% aspect error.
    * 800x480  CarPlay minimum — pillarboxed (~13px bars) or +5.9% stretch.
"""
from __future__ import annotations

PANEL = (480, 272)
PANEL_AR = PANEL[0] / PANEL[1]


def _pil():
    """Import Pillow lazily. The geometry helpers (fit_geometry, panel_to_carplay)
    are pure math and work without it; only the pixel pipeline below needs PIL."""
    from PIL import Image, ImageFilter
    return Image, ImageFilter


def to_rgb565(img: "Image.Image") -> "Image.Image":
    """Quantize 8:8:8 -> 5:6:5 (what the panel actually shows)."""
    Image, _ = _pil()
    r, g, b = img.convert("RGB").split()
    r = r.point(lambda v: (v & 0xF8) | (v >> 5))
    g = g.point(lambda v: (v & 0xFC) | (v >> 6))
    b = b.point(lambda v: (v & 0xF8) | (v >> 5))
    return Image.merge("RGB", (r, g, b))


def fit_geometry(sw: int, sh: int):
    """Aspect-fit a source size into the panel. Returns the content box + metrics."""
    pw, ph = PANEL
    scale = min(pw / sw, ph / sh)
    cw, ch = max(1, round(sw * scale)), max(1, round(sh * scale))
    ox, oy = (pw - cw) // 2, (ph - ch) // 2
    return {
        "box": (ox, oy, ox + cw, oy + ch),  # live-pixel rectangle on the panel
        "scale": scale,
        "bar_x": ox, "bar_y": oy,
        "downscale": sw / pw,
        "src_ar": sw / sh,
        "stretch_pct": (PANEL_AR / (sw / sh) - 1) * 100.0,
    }


def pipeline(src: "Image.Image", mode: str = "fit", fmt: str = "rgb565",
             aa: bool = True):
    """src (CarPlay frame) -> (panel image 480x272, content_box).

    mode="fit"     : letterbox/pillarbox, never distort (recommended).
    mode="stretch" : fill the panel, accept distortion.
    """
    Image, _ = _pil()
    pw, ph = PANEL
    resample = Image.Resampling.LANCZOS if aa else Image.Resampling.BILINEAR
    if mode == "stretch":
        out = src.resize((pw, ph), resample)
        box = (0, 0, pw, ph)
    else:
        g = fit_geometry(*src.size)
        ox, oy, x1, y1 = g["box"]
        resized = src.resize((x1 - ox, y1 - oy), resample)
        out = Image.new("RGB", (pw, ph), (0, 0, 0))
        out.paste(resized, (ox, oy))
        box = g["box"]
    if fmt == "rgb565":
        out = to_rgb565(out)
    return out, box


def supersample(src: "Image.Image", factor: int = 4) -> "Image.Image":
    """Render-at-NxN then Lanczos down for clean anti-aliased edges."""
    Image, ImageFilter = _pil()
    LANCZOS = Image.Resampling.LANCZOS
    big = src.resize((PANEL[0] * factor, PANEL[1] * factor), LANCZOS)
    small = big.resize(PANEL, LANCZOS)
    return small.filter(ImageFilter.UnsharpMask(radius=1.0, percent=80))


def panel_to_carplay(px: int, py: int, box):
    """Panel pixel -> CarPlay normalized (0..10000), honoring the letterbox.

    Returns None if the tap landed on a black bar (a no-op), which is the bug
    that the naive full-panel mapping gets wrong — see tests and the emulator.
    """
    ox, oy, x1, y1 = box
    if not (ox <= px <= x1 and oy <= py <= y1):
        return None
    cw, ch = x1 - ox, y1 - oy
    return round((px - ox) / cw * 10000), round((py - oy) / ch * 10000)
