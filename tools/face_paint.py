"""The Bitbratz face print (0.2.0): the flat artwork that is laid on the 3D box by tools/render_pedal.py.

    python tools/face_paint.py            writes tools/chassis/face.png (the colour), cap.png (the spun aluminium knob top)
                                          and cap_height.png (its grooves)

After the real bit-crusher pedal's face (reference photo in briefs/Bitbratz-ref, never shipped): gloss black with a soft
reflection line, white printed tick rings and stop legends, the knob names, the chunky name block (our own drawn
BIT / BRATZ, pixel-staircase Z), our pixel crate and row of 8-bit glyphs, the lamp legends, the footswitch captions and
the Greasy.wtf mark. No maker name, logo or product name. Everything is drawn from code with fixed seeds; nothing is
traced or copied. MIT, (c) 2026 GreasyCratez.
"""
import math
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import face_geom as G  # noqa: E402
import gc_mark  # noqa: E402

K = 5                                                # texture pixels per face unit
FONT_LABEL = os.path.join(HERE, "fonts", "BarlowSemiCondensed-Medium.ttf")   # OFL (Barlow): the thin condensed print
FONT_SEMI = os.path.join(HERE, "fonts", "BarlowSemiCondensed-SemiBold.ttf")  # OFL (Barlow)
OUT = os.path.join(HERE, "chassis")

PAINT_TOP = (7, 8, 13)       # the face above its reflection line
PAINT_LOW = (18, 19, 26)     # below it (the gloss picks up the room)
PRINT = (242, 242, 244)


def font(path, size):
    return ImageFont.truetype(path, int(round(size)))


def smooth(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def tracked(d, xy, text, fnt, fill, track=1.5, anchor="mm"):
    """Text with letter spacing (pixels of the image). anchor 'mm' = centred on xy, 'lm' = left, 'rm' = right."""
    widths = [d.textlength(ch, font=fnt) for ch in text]
    total = sum(widths) + track * (len(text) - 1)
    x = xy[0] - total / 2 if anchor[0] == "m" else (xy[0] - total if anchor[0] == "r" else xy[0])
    asc, desc = fnt.getmetrics()
    y = xy[1] - (asc + desc) / 2 + desc * 0.35
    for ch, w_ in zip(text, widths):
        d.text((x, y), ch, font=fnt, fill=fill)
        x += w_ + track
    return total


class Ink:
    """Drawing in face units on a K-times texture."""

    def __init__(self, im):
        self.im = im
        self.d = ImageDraw.Draw(im, "RGBA")

    def text(self, xy, s, size, fill=PRINT, track=0.6, anchor="mm", path=FONT_LABEL):
        return tracked(self.d, (xy[0] * K, xy[1] * K), s, font(path, size * K), fill + (255,), track * K, anchor) / K

    def width(self, s, size, track=0.6, path=FONT_LABEL):
        f = font(path, size * K)
        return sum(self.d.textlength(ch, font=f) for ch in s) / K + track * (len(s) - 1)

    def line(self, pts, w=1.0, fill=PRINT):
        self.d.line([(x * K, y * K) for x, y in pts], fill=fill + (255,), width=max(1, int(round(w * K))))

    def poly(self, pts, fill=PRINT):
        self.d.polygon([(x * K, y * K) for x, y in pts], fill=fill + (255,))

    def rect(self, box, fill=PRINT):
        self.d.rectangle([v * K for v in box], fill=fill + (255,))

    def ring(self, box, w=1.0, fill=PRINT):
        self.d.ellipse([v * K for v in box], outline=fill + (255,), width=max(1, int(round(w * K))))

    def arc(self, box, a0, a1, w=1.0, fill=PRINT):
        self.d.arc([v * K for v in box], a0, a1, fill=fill + (255,), width=max(1, int(round(w * K))))

    def mask(self, m, x, y, fill=PRINT):
        """m: an 'L' image already at texture scale; x, y its top left in face units."""
        self.im.paste(fill + (255,), (int(round(x * K)), int(round(y * K))), m)


def polar(cx, cy, r, a):
    """a: degrees clockwise from 12 o'clock."""
    t = math.radians(a)
    return cx + math.sin(t) * r, cy - math.cos(t) * r


def ang_of(cc):                  # knob angle for a CC value, clockwise from 12 o'clock
    return -150.0 + 300.0 * cc / 127.0


def tick(p, cx, cy, a, r0, r1, w=1.5):
    p.line([polar(cx, cy, r0, a), polar(cx, cy, r1, a)], w=w)


def play(p, x, y, s=4.0):
    """The little 'play' triangle of the stop legends, centred on (x, y)."""
    p.poly([(x - s * 0.9, y - s), (x + s * 0.95, y), (x - s * 0.9, y + s)])


# 8-bit glyphs, 11 x 11: our crate beside BIT, and the line under the name in place of the pedal's second-language line
PIX = {
    "crate": ["..#.#.#.#..", "..#.#.#.#..", ".#########.", ".#.......#.", ".#..###..#.", ".#.......#.",
              ".#########.", ".#.......#.", ".#########.", ".#.......#.", ".#########."],
    "pacifier": ["....###....", "...#...#...", "...#...#...", "....###....", ".#########.", "#.........#",
                 ".#########.", "....#.#....", "...#...#...", "...#...#...", "....###...."],
    "record": ["...#####...", "..#.....#..", ".#..###..#.", "#..#...#..#", "#.#..#..#.#", "#.#.###.#.#",
               "#.#..#..#.#", "#..#...#..#", ".#..###..#.", "..#.....#..", "...#####..."],
    "skull": ["..#######..", ".#.......#.", "#.........#", "#.##...##.#", "#.##...##.#", "#....#....#",
              ".#..###..#.", "..#.....#..", "..#.#.#.#..", "..#.#.#.#..", "...#####..."],
    "heart": ["...........", "..##...##..", ".#..#.#..#.", "#....#....#", "#.........#", "#.........#",
              ".#.......#.", "..#.....#..", "...#...#...", "....#.#....", ".....#....."],
    "bolt": ["......###..", ".....#.#...", "....#.#....", "...#.#.....", "..#..####..", "..###..#...",
             "....#.#....", "...#.#.....", "..#.#......", ".##........", ".#........."],
}


def pixels(p, name, x, y, px=2.0, fill=PRINT):
    """Glyph `name` with its top-left corner at (x, y); each cell is px face units."""
    for j, row in enumerate(PIX[name]):
        for i, ch in enumerate(row):
            if ch == "#":
                p.rect([x + i * px, y + j * px, x + (i + 1) * px - 1.0 / K, y + (j + 1) * px - 1.0 / K], fill)


def wordmark_mask(cap, text, scale=K):
    """Our own chunky block letters, drawn from rounded slabs on a unit grid (cap height 1): square shoulders, small
    square counters, and a Z whose diagonal is a pixel staircase. cap in face units; returns an 'L' mask at `scale`
    pixels per unit (with a 4 px pad at twice that scale) and its width in face units."""
    uu = cap * scale * 2
    s, wd, gap = 0.225, 0.78, 0.125
    ro, ri = 0.13, 0.03
    adv = {"I": s * 1.08}
    total = sum(adv.get(ch, wd) for ch in text) + gap * (len(text) - 1)
    m = Image.new("L", (int(total * uu) + 8, int(uu) + 8), 0)
    d = ImageDraw.Draw(m)

    def rr(x0, y0, x1, y1, r, fill=255):
        d.rounded_rectangle([4 + x0 * uu, 4 + y0 * uu, 4 + x1 * uu, 4 + y1 * uu], radius=r * uu, fill=fill)

    def pg(pts, fill=255):
        d.polygon([(4 + x * uu, 4 + y * uu) for x, y in pts], fill=fill)

    x = 0.0
    for ch in text:
        if ch == "B":
            top_w = wd - 0.055
            rr(x, 0, x + top_w, 0.5 + s / 2, ro)
            rr(x, 0.5 - s / 2, x + wd, 1, ro)
            rr(x, 0, x + 0.3, 1, 0.035)
            rr(x + s, s, x + top_w - s, 0.5 - s / 2, ri, 0)
            rr(x + s, 0.5 + s / 2, x + wd - s, 1 - s, ri, 0)
        elif ch == "I":
            rr(x, 0, x + s * 1.08, 1, 0.035)
        elif ch == "T":
            rr(x, 0, x + wd, s, 0.035)
            rr(x + wd / 2 - s * 0.54, 0, x + wd / 2 + s * 0.54, 1, 0.035)
        elif ch == "R":
            rr(x, 0, x + wd, 0.60, ro)
            rr(x, 0, x + 0.3, 0.60, 0.035)
            rr(x, 0, x + s * 1.08, 1, 0.035)
            rr(x + s, s, x + wd - s, 0.60 - s, ri, 0)
            pg([(x + wd * 0.36, 0.60 - s * 0.6), (x + wd * 0.36 + s * 1.32, 0.60 - s * 0.6), (x + wd + 0.02, 1),
                (x + wd + 0.02 - s * 1.32, 1)])
        elif ch == "A":
            rr(x, 0, x + wd, 1.3, 0.22)
            d.rectangle([4 + (x - 0.05) * uu, 4 + 1.0 * uu, 4 + (x + wd + 0.05) * uu, 8 + 1.4 * uu], fill=0)
            rr(x + s, s, x + wd - s, 0.585 - s * 0.45, ri, 0)
            rr(x + s, 0.585 + s * 0.45, x + wd - s, 1.2, ri, 0)
        elif ch == "Z":
            rr(x, 0, x + wd, s, 0.035)
            rr(x, 1 - s, x + wd, 1, 0.035)
            hz = (1 - 2 * s) / 3.0
            bw = 0.36
            for k_, xr in enumerate((x + wd, x + wd / 2 + bw / 2, x + bw)):
                d.rectangle([4 + (xr - bw) * uu, 4 + (s + k_ * hz) * uu - 1, 4 + xr * uu, 4 + (s + (k_ + 1) * hz) * uu + 1],
                            fill=255)
        x += adv.get(ch, wd) + gap
    m = m.resize((m.width // 2, m.height // 2), Image.LANCZOS)
    return m, total * cap


NAME_Y = {"Sample Rate": G.v(578), "Filter": G.v(524), "Bits": G.v(578), "Stutter": G.v(996), "Sequencer": G.v(972),
          "Seq Mult": G.v(1000)}


def ground():
    """Gloss black enamel: darker above a soft, slightly wavy reflection line, faint clouding, fine metallic flecks."""
    w, h = G.FW * K, G.FH * K
    rng = np.random.default_rng(4)

    def noise(cell):
        small = rng.random((h // cell + 3, w // cell + 3)).astype(np.float32)
        im = Image.fromarray((small * 255).astype(np.uint8), "L").resize((w + 2 * cell, h + 2 * cell), Image.BICUBIC)
        return np.asarray(im.crop((cell, cell, cell + w, cell + h)), np.float32) / 255.0

    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    uu, vv = xx / w, yy / h
    cloud, fine = noise(90 * 4), noise(14 * 4)
    wave = np.sin(uu * 9.0 + 0.6) * 0.006 + np.sin(uu * 23.0 + 2.0) * 0.0025 + (cloud - 0.5) * 0.03
    low = smooth(0.50, 0.57, vv + wave)
    col = np.empty((h, w, 3), np.float32)
    for i in range(3):
        col[..., i] = PAINT_TOP[i] + (PAINT_LOW[i] - PAINT_TOP[i]) * low * (0.90 + 0.16 * cloud)
    col += ((fine - 0.5) * 2.0)[..., None]
    col += ((cloud - 0.5) * 2.2)[..., None] * np.array([0.8, 0.9, 1.4], np.float32)
    im = Image.fromarray(np.clip(col, 0, 255).astype(np.uint8), "RGB").filter(ImageFilter.GaussianBlur(0.8))
    col = np.asarray(im, np.float32).copy()
    # the flecks in the clear coat (they read as metal flake once lit)
    n = int(w * h * 0.00035)
    px, py = rng.integers(1, w - 2, n), rng.integers(1, h - 2, n)
    add = rng.uniform(8, 60, n)[:, None] * np.array([0.9, 0.95, 1.15], np.float32) * (0.55 + 0.45 * rng.random(n))[:, None]
    for dx, dy, k in ((0, 0, 1.0), (1, 0, 0.6), (0, 1, 0.6), (1, 1, 0.35)):
        col[py + dy, px + dx] += add * k
    return Image.fromarray(np.clip(col, 0, 255).astype(np.uint8), "RGB").convert("RGBA")


def paint():
    p = Ink(ground())
    name_sz, leg_sz = 16.6, 12.2
    # --- top row: eleven ticks, 12 o'clock and the horizontal ones longer, as printed ------------------------------
    for n in ("Sample Rate", "Filter", "Bits"):
        cx, cy, rb, _ = G.KNOBS[n]
        for a in range(-150, 151, 30):
            r0, r1 = rb + 4.0, rb + 10.5
            if a == 0:
                r0, r1 = rb + 2.5, rb + 10.5
            elif a in (-90, 90):
                r0, r1 = rb + 1.5, rb + 12.5
            tick(p, cx, cy, a, r0, r1, 1.6)
        p.text((cx, NAME_Y[n]), n.upper(), name_sz, track=1.4)
    # --- STUTTER: off, three speed ranges (play, double, half), random ------------------------------------------------
    cx, cy, rb, _ = G.KNOBS["Stutter"]
    r0, r1, rt = rb + 3, rb + 9, rb + 12
    for a in (-150, -120, ang_of(45.5), ang_of(86.5), 120, 150):
        tick(p, cx, cy, a, r0, r1)
    x, y = polar(cx, cy, rt, ang_of(23))
    play(p, x, y)
    x, y = polar(cx, cy, rt - 1.5, ang_of(66))
    play(p, x - 3.8, y)
    play(p, x + 3.8, y)
    x, y = polar(cx, cy, rt, ang_of(106))
    p.text((x, y - 7), "1", 12)
    p.line([(x - 4.5, y), (x + 4.5, y)], w=1.2)
    p.text((x, y + 7.5), "2", 12)
    play(p, x + 11.5, y)
    x, y = polar(cx, cy, r1, -150)
    p.text((x - 2, y + 2), "OFF", leg_sz, anchor="rm")
    x, y = polar(cx, cy, r1, 150)
    p.text((x + 2, y + 2), "RANDOM", leg_sz - 0.6, track=0.2, anchor="lm")
    p.text((cx, NAME_Y["Stutter"]), "STUTTER", name_sz, track=1.4)
    # --- SEQUENCER: off, 1, 2, 4, 8 passes, endless ---------------------------------------------------------------
    cx, cy, rb, _ = G.KNOBS["Sequencer"]
    r0, r1, rt = rb + 3, rb + 9, rb + 12
    for a in (-150, ang_of(32.5), ang_of(59.5), ang_of(87.5), ang_of(115.5), 150):
        tick(p, cx, cy, a, r0, r1)
    for val, t in ((18, "1X"), (46, "2X"), (73.5, "4X"), (101.5, "8X")):
        a = ang_of(val)
        x, y = polar(cx, cy, rt - 1.0, a)
        tw = p.width(t, leg_sz)
        if abs(a) < 60:
            y -= 2
        if a < 0:
            p.text((x, y), t, leg_sz, anchor="rm")
            play(p, x - tw - 7, y, 3.7)
        else:
            play(p, x + 4, y, 3.7)
            p.text((x + 11, y), t, leg_sz, anchor="lm")
    x, y = polar(cx, cy, r1, -150)
    p.text((x - 3, y + 1), "OFF", leg_sz, anchor="rm")
    x, y = polar(cx, cy, r1, ang_of(121.5))
    play(p, x + 7, y + 2, 3.7)
    p.ring([x + 13, y - 1.8, x + 20.6, y + 5.8], w=1.5)
    p.ring([x + 19.4, y - 1.8, x + 27.0, y + 5.8], w=1.5)
    p.text((cx, NAME_Y["Sequencer"]), "SEQUENCER", name_sz, track=1.4)
    # --- SEQUENCER MULT: x1 .. x128 round the dial ----------------------------------------------------------------
    cx, cy, rb, _ = G.KNOBS["Seq Mult"]
    r0, r1 = rb + 3, rb + 9
    for val, t in ((0, "1X"), (10, "2X"), (30, "4X"), (50, "8X"), (70, "16X"), (90, "32X"), (110, "64X"), (124, "128X")):
        a = ang_of(val)
        tick(p, cx, cy, a, r0, r1)
        x, y = polar(cx, cy, r1, a)
        if abs(a) < 35:
            p.text((x + (-7 if a < 0 else 7), y - 7), t, leg_sz)
        elif a < 0:
            p.text((x - 4, y + (3 if a < -100 else 0)), t, leg_sz, anchor="rm")
        else:
            p.text((x + 4, y + (3 if a > 100 else 0)), t, leg_sz, anchor="lm")
    p.text((cx, NAME_Y["Seq Mult"]), "SEQUENCER MULT", name_sz, track=0.3)
    # --- the name block: our chunky block letters on two lines, our pixel crate, the glyph line --------------------
    cap = G.WORD_CAP
    m2, w2 = wordmark_mask(cap, "BRATZ")
    m1, w1 = wordmark_mask(cap, "BIT")
    xl = G.WORD_C - w2 / 2
    p.mask(m1, xl - 2.0 / K, G.WORD_Y - 2.0 / K)
    p.mask(m2, xl - 2.0 / K, G.WORD_Y + cap + 8 - 2.0 / K)
    pixels(p, "crate", xl + w1 + 14, G.WORD_Y + 1, 2.9)
    icons = ("pacifier", "record", "skull", "heart", "bolt")
    cell, gap = 2.2, 8.0
    gx = G.WORD_C - (len(icons) * 11 * cell + (len(icons) - 1) * gap) / 2
    for n in icons:
        pixels(p, n, gx, G.WORD_Y + 2 * cap + 18, cell)
        gx += 11 * cell + gap
    # --- lamp legends ----------------------------------------------------------------------------------------------
    hx, hy, hr = G.HOLD_LAMP
    p.text((hx - hr - 17, hy), "HOLD", 16.0, anchor="rm")
    p.line([(hx - hr - 15, hy), (hx - hr - 9, hy)], w=1.4)
    p.arc([hx - hr - 9, hy - 20, hx - hr + 31, hy + 20], 140, 220, w=1.4)
    for (lx, ly, lr), t in zip(G.SEQ_LAMPS, ("PITCH SEQ", "FILTER SEQ", "RATE SEQ")):
        p.text((lx + lr + 4, ly), t, 11.4, track=0.0, anchor="lm")
    # --- footswitch captions, our mark -----------------------------------------------------------------------------
    p.text((G.FOOT["Tap"][0], G.v(1808)), "TAP", name_sz, track=1.6)
    p.text((G.FOOT["Engage"][0], G.v(1814)), "BYPASS", name_sz, track=1.6)
    im = p.im
    mw = int(G.MARK_W * K)
    mh = int(round(mw / gc_mark.ASPECT))
    gc_mark.stamp(im, int(G.MARK_C[0] * K - mw / 2), int(G.MARK_C[1] * K - mh / 2), mw, PRINT)
    return im.convert("RGB")


# How a circularly brushed top lit by a studio looks, by clock angle (0 = 12 o'clock, clockwise, one value per 6
# degrees): a bow-tie of sharp blue streaks, broad grey fans beside them, darkest across 3 and 9 o'clock. Luminance and
# blue cast were measured on the reference photo's top-left knob (numbers only).
_SPUN = [(39, 41, 56), (36, 37, 50), (43, 46, 62), (56, 58, 71), (97, 97, 100), (116, 116, 117), (98, 98, 101),
         (77, 77, 83), (55, 57, 72), (40, 43, 60), (34, 36, 50), (36, 38, 52), (30, 32, 45), (23, 24, 34), (11, 12, 17),
         (12, 13, 18), (20, 21, 27), (19, 20, 25), (21, 22, 28), (23, 23, 29), (27, 29, 40), (81, 87, 123), (55, 59, 82),
         (43, 43, 47), (63, 63, 66), (88, 88, 90), (103, 103, 104), (124, 126, 134), (126, 134, 159), (87, 94, 125),
         (63, 70, 97), (65, 70, 98), (55, 59, 82), (45, 48, 67), (54, 59, 82), (63, 67, 87), (108, 111, 122),
         (120, 121, 127), (95, 96, 101), (71, 73, 82), (51, 54, 71), (45, 49, 66), (35, 37, 51), (34, 37, 50),
         (27, 28, 40), (16, 17, 24), (12, 13, 19), (20, 20, 27), (21, 22, 28), (22, 23, 29), (25, 25, 32), (71, 77, 108),
         (55, 59, 80), (54, 53, 57), (82, 82, 82), (107, 106, 103), (122, 122, 120), (112, 114, 120), (62, 65, 80),
         (42, 44, 60)]


def cap_textures(size=640, rings=17):
    """The spun top's colour and groove height (the knob is about 100 px across on screen: a groove every 2.5 px)."""
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32)
    dx, dy = xx + 0.5 - size / 2, yy + 0.5 - size / 2
    rc = size / 2.0
    r = np.hypot(dx, dy)
    ang = np.degrees(np.arctan2(dx, -dy)) % 360.0
    prof = np.array(_SPUN + _SPUN[:1], np.float32)
    idx = ang / 6.0
    i0 = np.floor(idx).astype(int) % 60
    fr = smooth(0.15, 0.85, (idx - np.floor(idx))[..., None])
    light = prof[i0] * (1.0 - fr) + prof[i0 + 1] * fr
    grey = light.mean(-1, keepdims=True)
    light = grey + (light - grey) * 0.62
    light = 255.0 * (light / 255.0) ** 1.22 * 1.45
    pitch = rc / (rings + 0.35)
    ridge = 0.5 + 0.5 * np.cos(2.0 * math.pi * r / pitch)
    rng = np.random.default_rng(7)
    jitter = rng.uniform(0.88, 1.12, rings + 3).astype(np.float32)[np.clip((r / pitch + 0.5).astype(int), 0, rings + 2)]
    fine = rng.uniform(0.93, 1.07, int(rc) + 2).astype(np.float32)[np.clip(r.astype(int), 0, int(rc) + 1)]
    cap = light * (0.74 + 0.44 * ridge ** 1.2)[..., None] * (jitter * fine)[..., None]
    cap *= (1.06 - 0.10 * np.clip(r / rc, 0, 1))[..., None]
    cap *= (1.0 - 0.75 * smooth(0.07 * rc, 0.0, r))[..., None]          # the lathe's centre dimple
    col = Image.fromarray(np.clip(cap, 0, 255).astype(np.uint8), "RGB")
    h = ridge * (1.0 - smooth(0.93 * rc, rc, r)) - 2.0 * smooth(0.07 * rc, 0.0, r)
    hgt = Image.fromarray(np.clip(128 + h * 90, 0, 255).astype(np.uint8), "L").filter(ImageFilter.GaussianBlur(0.8))
    return col, hgt


def main():
    os.makedirs(OUT, exist_ok=True)
    paint().save(os.path.join(OUT, "face.png"), optimize=True)
    col, hgt = cap_textures()
    col.save(os.path.join(OUT, "cap.png"), optimize=True)
    hgt.save(os.path.join(OUT, "cap_height.png"), optimize=True)
    print("face.png, cap.png, cap_height.png -> " + OUT)


if __name__ == "__main__":
    main()
