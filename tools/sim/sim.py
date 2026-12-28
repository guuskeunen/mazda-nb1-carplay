#!/usr/bin/env python3
"""
Generic (non-branded) CarPlay-style screen renderers at any resolution, used by
the emulator and the resolution/anti-alias studies. These draw a home grid, a
maps view and a keyboard — enough to judge legibility and touch targets on the
Mazda's 480x272 panel. Nothing here is Apple artwork; it's a neutral stand-in.
"""
import os
from PIL import Image, ImageDraw, ImageFont

OUT = os.path.join(os.path.dirname(__file__), "out")
os.makedirs(OUT, exist_ok=True)

# Cross-platform font loading: try common faces, then fall back gracefully.
_FONT_CANDIDATES = [
    "/System/Library/Fonts/Supplemental/Arial.ttf",            # macOS
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",         # Debian/Ubuntu/Pi
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    "C:/Windows/Fonts/arial.ttf",                              # Windows
]
_BOLD_CANDIDATES = [
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
]
AR = next((p for p in _FONT_CANDIDATES if os.path.exists(p)), None)
ARB = next((p for p in _BOLD_CANDIDATES if os.path.exists(p)), None)


def F(sz, bold=False):
    path = ARB if bold else AR
    try:
        return ImageFont.truetype(path, max(6, int(sz)))
    except Exception:
        return ImageFont.load_default()


BILINEAR = Image.Resampling.BILINEAR
NEAREST = Image.Resampling.NEAREST
BG = (14, 16, 20)


def ctext(d, xy, s, font, fill, anchor="mm"):
    d.text(xy, s, font=font, fill=fill, anchor=anchor)


def draw_home(W, H):
    s = W / 480.0
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    rail = int(66 * s)
    d.rectangle([0, 0, rail, H], fill=(22, 25, 31))
    ctext(d, (rail / 2, 22 * s), "9:41", F(15 * s, True), (255, 255, 255))
    for i in range(4):
        bh = (5 + i * 4) * s
        d.rectangle([rail / 2 - 14 * s + i * 7 * s, H - 24 * s - bh,
                     rail / 2 - 14 * s + i * 7 * s + 4 * s, H - 24 * s], fill=(120, 200, 120))
    tiles = [("Phone", (76, 175, 80)), ("Music", (233, 78, 110)), ("Maps", (66, 133, 244)),
             ("Messages", (76, 175, 80)), ("Podcasts", (156, 102, 231)),
             ("Now Playing", (233, 120, 60)), ("Settings", (120, 128, 140)),
             ("Calendar", (220, 70, 70))]
    gx0 = rail + 18 * s
    area_w = W - gx0 - 18 * s
    cols, rows = 4, 2
    cw = area_w / cols
    ch = (H - 24 * s) / rows
    icon = min(cw, ch) * 0.52
    for i, (name, col) in enumerate(tiles):
        r, c = divmod(i, cols)
        cx = gx0 + c * cw + cw / 2
        cy = 14 * s + r * ch + ch / 2 - 6 * s
        d.rounded_rectangle([cx - icon / 2, cy - icon / 2, cx + icon / 2, cy + icon / 2],
                            radius=icon * 0.26, fill=col)
        ctext(d, (cx, cy - icon * 0.02), name[0], F(icon * 0.6, True), (255, 255, 255))
        ctext(d, (cx, cy + icon / 2 + 10 * s), name, F(11 * s), (210, 214, 220))
    return img


def draw_maps(W, H):
    s = W / 480.0
    img = Image.new("RGB", (W, H), (30, 34, 30))
    d = ImageDraw.Draw(img)
    d.line([(0, H * 0.75), (W, H * 0.55)], fill=(70, 78, 70), width=int(26 * s))
    d.line([(W * 0.4, H), (W * 0.55, 0)], fill=(70, 78, 70), width=int(20 * s))
    d.line([(W * 0.55, H * 0.63), (W, H * 0.63)], fill=(70, 78, 70), width=int(14 * s))
    d.line([(W * 0.5, H), (W * 0.5, H * 0.62), (W, H * 0.58)], fill=(66, 133, 244), width=int(12 * s))
    bh = 86 * s
    d.rounded_rectangle([8 * s, 8 * s, W - 8 * s, 8 * s + bh], radius=12 * s, fill=(21, 110, 60))
    ax, ay = 48 * s, 8 * s + bh / 2
    d.polygon([(ax - 18 * s, ay + 16 * s), (ax - 18 * s, ay - 16 * s), (ax + 16 * s, ay)], fill=(255, 255, 255))
    d.line([(ax - 6 * s, ay), (ax - 6 * s, ay + 22 * s)], fill=(255, 255, 255), width=int(7 * s))
    ctext(d, (86 * s, 8 * s + bh * 0.34), "400 m", F(30 * s, True), (255, 255, 255), anchor="lm")
    ctext(d, (86 * s, 8 * s + bh * 0.72), "Turn right onto Main Street", F(16 * s), (225, 240, 228), anchor="lm")
    pw, ph = 230 * s, 40 * s
    d.rounded_rectangle([12 * s, H - 12 * s - ph, 12 * s + pw, H - 12 * s], radius=ph / 2, fill=(18, 20, 24))
    ctext(d, (12 * s + pw / 2, H - 12 * s - ph / 2), "12 min   5.2 km   9:53", F(15 * s, True), (255, 255, 255))
    return img


def draw_keyboard(W, H):
    s = W / 480.0
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([10 * s, 8 * s, W - 10 * s, 8 * s + 30 * s], radius=8 * s, fill=(40, 44, 52))
    ctext(d, (20 * s, 8 * s + 15 * s), "restaur|", F(16 * s), (235, 235, 240), anchor="lm")
    rows = ["QWERTYUIOP", "ASDFGHJKL", "ZXCVBNM"]
    ky0 = 46 * s
    kh = (H - ky0 - 8 * s) / 3
    for ri, row in enumerate(rows):
        n = len(row)
        kw = (W - 8 * s) / 10.0
        off = (W - (n * kw)) / 2
        for ci, ch_ in enumerate(row):
            x0 = off + ci * kw + 2 * s
            y0 = ky0 + ri * kh + 2 * s
            x1 = x0 + kw - 4 * s
            y1 = y0 + kh - 4 * s
            d.rounded_rectangle([x0, y0, x1, y1], radius=6 * s, fill=(55, 60, 70))
            ctext(d, ((x0 + x1) / 2, (y0 + y1) / 2), ch_, F(kh * 0.42, True), (240, 240, 245))
    return img


SCREENS = {"home": draw_home, "maps": draw_maps, "keyboard": draw_keyboard}
