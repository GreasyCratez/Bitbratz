#!/usr/bin/env python3
"""Bitbratz skin: writes Plugin Skins (TUI.json, Q-Links.json, every PNG) from code, plus screen previews.

Skin 0.2.0 (3D face, 2026-12-18). The pedal is a path-traced 3D object lying on a butcher-block desk (handbook
pedal-3d-process.md and desk-and-margins.md): tools/chassis/pedal.png and desk.png are baked by tools/render_pedal.py
(Blender, never needed to build) from the flat print of tools/face_paint.py. It is the 0.1.x face made solid: gloss black
die-cast box, six black knobs with spun-aluminium tops and white triangle pointers, printed tick rings and stop legends,
the BIT / BRATZ block name with our pixel crate and glyph row, amber lamps, two chrome footswitches and the Greasy.wtf
mark. Only the pointers and lamps are live images; the footswitches are invisible touch areas over the baked ones.

Beside it lies the control deck, which carries the Q-Link columns, names and live values:
  PEDAL   columns A, B, C (the pedal's controls) and D (ours: Level, Mix, Tempo, Sync).
  HIDDEN  columns A, B, C (the six sequencer steps, the pedal's alt layer) and D (ours).
  BENT    the circuit-bent converter board (tools/bent_board.py, tools/bent_spec.py).

One layout table drives both TUI.json and the preview renders, so the previews show exactly the geometry the MPC gets
(text is approximate: the MPC draws values in Titillium Web).

Usage:  make_skin.py <build/params.json> <out skins dir> [--preview <dir>]
"""
import argparse
import json
import math
import os
import shutil
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
SDK = os.environ.get("MPC_SDK") or os.path.join(HERE, "..", "..", "..")
sys.path.insert(0, os.path.join(SDK, "tools"))
sys.path.insert(0, HERE)
from gen_ui import (Obj, obj, dump_json, entry, component_definition, action, knob_filmstrip_data,  # noqa: E402
                    button_data, knob_overlay_data, menu_overlay_data, overlay_component)
import bent_board  # noqa: E402  the BENT page, shared look across the GreasyCratez family
import bent_spec   # noqa: E402
import face_geom as G  # noqa: E402

CHASSIS = os.path.join(HERE, "chassis")
HIT_AREA = os.path.join(SDK, "ui-kit", "mpc-red", "hit_area.png")
FONT_LABEL = os.path.join(HERE, "fonts", "BarlowSemiCondensed-Medium.ttf")   # OFL (Barlow): the thin condensed print
FONT_SEMI = os.path.join(HERE, "fonts", "BarlowSemiCondensed-SemiBold.ttf")  # OFL (Barlow)

# ------------------------------------------------------------------------------------------------------------------
# Parameters: a mirror of src/bitbratz_params.h (checked against build/params.json)
# ------------------------------------------------------------------------------------------------------------------
PARAMS = ["Level", "Sample Rate", "Stutter", "Tap", "Filter", "Sequencer", "Bits", "Seq Mult", "Seq Type", "Engage",
          "Step 1", "Step 2", "Step 3", "Step 4", "Step 5", "Step 6", "Hold", "Mix", "Tempo", "Sync",
          "Bit Flip", "Addr Skip", "Drift", "Starve", "Leak", "Hum", "RAM", "Bend"]
P = {n: i for i, n in enumerate(PARAMS)}
CHOICES = {"Seq Type": ["Pitch", "Rate", "Filter"], "RAM": ["16 bit", "12 bit", "8 bit"]}
BOOLS = ["Tap", "Engage", "Hold", "Sync", "Bend"]


def H(name):
    return "Parameter %d" % P[name]


# ------------------------------------------------------------------------------------------------------------------
# Palette: gloss black with a blue cast, white print, amber lamps
# ------------------------------------------------------------------------------------------------------------------
PAINT_TOP = (7, 8, 13)
PAINT_LOW = (19, 20, 27)
PRINT = (244, 244, 246)
PRINT_SOFT = (172, 175, 188)
AMBER = (255, 176, 64)
VALUE = (255, 200, 120)         # live values: a tiny amber display
W, HT = 1280, 628
SS = 4                          # hardware supersampling
PS = 3                          # print supersampling

MARGIN = 26                     # wood round the deck (handbook desk-and-margins.md)
GAP = 22                        # wood between the pedal and the deck
ROW0, PITCH, CELL_H = 50, 130, 120                  # deck rows: first cell top below the deck's edge, pitch, height
NAME_DY, VAL_DY, VAL_H, VAL_W = 82, 94, 26, 128     # in a deck cell: name centre, value window top / height / width
KNOB_IMG = 92                   # the deck knob picture (its body is about 0.73 of it)
FS_IMG = 92                     # the deck footswitch picture


def font(path, size):
    return ImageFont.truetype(path, int(round(size)))


def rgba(rgb, a=255):
    return tuple(int(v) for v in rgb) + (int(a),)


def argb(rgb, a=255):
    return "%02x%02x%02x%02x" % (a, rgb[0], rgb[1], rgb[2])


def mix(c1, c2, t):
    return tuple(int(round(c1[i] + (c2[i] - c1[i]) * t)) for i in range(3))


def tracked(d, xy, text, fnt, fill, track=1.5, anchor="mm"):
    """Text with letter spacing. anchor 'mm' = centred on xy, 'lm' = left, 'rm' = right."""
    widths = [d.textlength(ch, font=fnt) for ch in text]
    total = sum(widths) + track * (len(text) - 1)
    x = xy[0] - total / 2 if anchor[0] == "m" else (xy[0] - total if anchor[0] == "r" else xy[0])
    asc, desc = fnt.getmetrics()
    y = xy[1] - (asc + desc) / 2 + desc * 0.35
    for ch, w_ in zip(text, widths):
        d.text((x, y), ch, font=fnt, fill=fill)
        x += w_ + track
    return total


def down(im, w, h):
    return im.resize((w, h), Image.LANCZOS)


def smooth(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def grid(w, h):
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    return xx + 0.5, yy + 0.5


def to_img(rgb, alpha=None):
    """float arrays (h, w, 3) [+ alpha 0..1] -> PIL image."""
    a = np.clip(rgb, 0, 255).astype(np.uint8)
    if alpha is None:
        return Image.fromarray(a, "RGB")
    return Image.fromarray(np.dstack([a, (np.clip(alpha, 0, 1) * 255).astype(np.uint8)]), "RGBA")


def soft_blob(size, cx, cy, rx, ry, alpha, blur, colour=(0, 0, 0)):
    """A blurred ellipse on a transparent square: contact shadows and glows."""
    im = Image.new("RGBA", (size, size), rgba(colour, 0))
    ImageDraw.Draw(im).ellipse([cx - rx, cy - ry, cx + rx, cy + ry], fill=rgba(colour, alpha))
    return im.filter(ImageFilter.GaussianBlur(blur))


# ------------------------------------------------------------------------------------------------------------------
# Light: one studio set-up for every piece of hardware (key light top left)
# ------------------------------------------------------------------------------------------------------------------
def normals(hm):
    gy, gx = np.gradient(hm.astype(np.float32))
    inv = 1.0 / np.sqrt(gx * gx + gy * gy + 1.0)
    return -gx * inv, -gy * inv, inv


_ENV_X = [-1.0, -0.72, -0.45, -0.2, 0.0, 0.16, 0.30, 0.42, 0.52, 0.66, 0.82, 1.0]
_ENV_Y = [44.0, 70.0, 52.0, 118.0, 176.0, 232.0, 250.0, 120.0, 58.0, 226.0, 255.0, 150.0]
ENV_FLAT = 176.0


def env(hm):
    """What a mirror with height map hm shows of the studio: a big soft light overhead, a dark gap, a strip light
    low at the top left, a dim floor at the bottom right. Returns luminance 0..255 (a flat mirror gives ENV_FLAT)."""
    nx, ny, nz = normals(hm)
    rx, ry = 2.0 * nz * nx, 2.0 * nz * ny          # the reflected view ray, sideways part
    d = -(0.47 * rx + 0.88 * ry)
    return np.interp(d, _ENV_X, _ENV_Y).astype(np.float32)


def diffuse(hm, amb=0.5):
    nx, ny, nz = normals(hm)
    lx, ly, lz = -0.42, -0.60, 0.68
    dif = np.clip(nx * lx + ny * ly + nz * lz, 0.0, None)
    return (amb + (1.0 - amb) * dif) / (amb + (1.0 - amb) * lz)


def sdf_round_box(xx, yy, x0, y0, x1, y1, r):
    cx, cy, hx, hy = (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2 - r, (y1 - y0) / 2 - r
    qx, qy = np.abs(xx - cx) - hx, np.abs(yy - cy) - hy
    return np.hypot(np.clip(qx, 0, None), np.clip(qy, 0, None)) + np.minimum(np.maximum(qx, qy), 0) - r


def sdf_hex(dx, dy, apothem, rot_deg):
    d = None
    for k in range(3):
        a = math.radians(rot_deg + 60 * k)
        v = np.abs(dx * math.cos(a) + dy * math.sin(a)) - apothem
        d = v if d is None else np.maximum(d, v)
    return d


def blur_f(a, sigma):
    """Gaussian blur of a float array (Pillow's filters do not take float images)."""
    rad = max(1, int(math.ceil(sigma * 3)))
    ker = np.exp(-0.5 * (np.arange(-rad, rad + 1) / sigma) ** 2).astype(np.float32)
    ker /= ker.sum()
    out = a.astype(np.float32)
    for axis in (0, 1):
        pad = [(0, 0), (0, 0)]
        pad[axis] = (rad, rad)
        src = np.pad(out, pad, mode="edge")
        acc = np.zeros_like(out)
        n = out.shape[axis]
        for i, kv in enumerate(ker):
            acc += kv * (src[i:i + n, :] if axis == 0 else src[:, i:i + n])
        out = acc
    return out


def value_noise(w, h, cell, rng):
    """Smooth noise 0..1 (bilinear blow-up of a small random grid, then blurred)."""
    small = rng.random((h // cell + 3, w // cell + 3)).astype(np.float32)
    im = Image.fromarray((small * 255).astype(np.uint8), "L").resize((w + 2 * cell, h + 2 * cell), Image.BICUBIC)
    return np.asarray(im.crop((cell, cell, cell + w, cell + h)), np.float32) / 255.0


# ------------------------------------------------------------------------------------------------------------------
# The gloss black box
# ------------------------------------------------------------------------------------------------------------------
def gloss_box(w, h, radius, seed, horizon=0.535, bevel=6.0):
    """A die-cast box in gloss black enamel, seen from above: the paint is darker above a soft, slightly wavy
    reflection line and lighter below it (the room in the gloss), with faint clouding and a few dust sparkles; the
    edge is a rounded bevel that catches the key light at the top left. Returns RGBA with the box's own alpha."""
    s = 2
    bw, bh = w * s, h * s
    rng = np.random.default_rng(seed)
    xx, yy = grid(bw, bh)
    d = sdf_round_box(xx, yy, 0, 0, bw, bh, radius * s)
    u, v = xx / bw, yy / bh
    cloud = value_noise(bw, bh, 90 * s, rng)
    fine = value_noise(bw, bh, 14 * s, rng)
    wave = (np.sin(u * 9.0 + 0.6) * 0.006 + np.sin(u * 23.0 + 2.0) * 0.0025 + (cloud - 0.5) * 0.03)
    low = smooth(horizon - 0.035, horizon + 0.035, v + wave)
    col = np.empty((bh, bw, 3), np.float32)
    for i in range(3):
        top = PAINT_TOP[i] + (6.0 - 8.0 * smooth(0.0, 0.16, v)) * (0.8, 0.8, 0.6)[i]     # a breath lighter at the very top
        col[..., i] = top + (PAINT_LOW[i] - PAINT_TOP[i]) * low * (0.90 + 0.16 * cloud)
    col += ((fine - 0.5) * 1.6)[..., None]
    col += ((cloud - 0.5) * 2.2)[..., None] * np.array([0.8, 0.9, 1.4], np.float32)
    # dust sparkles in the clear coat
    n = int(bw * bh * 0.00045)
    px_, py_ = rng.integers(0, bw, n), rng.integers(0, bh, n)
    col[py_, px_] += rng.uniform(8, 46, n)[:, None] * np.array([0.9, 0.95, 1.15], np.float32)
    col = np.asarray(Image.fromarray(np.clip(col, 0, 255).astype(np.uint8), "RGB").filter(ImageFilter.GaussianBlur(0.6)),
                     np.float32)
    # the rounded edge
    t = np.clip(-d / (bevel * s), 0.0, 1.0)
    hm = bevel * s * 0.85 * np.sqrt(1.0 - (1.0 - t) ** 2)
    e = env(hm) - ENV_FLAT
    col += np.clip(e, -60, None)[..., None] * np.array([0.40, 0.42, 0.50], np.float32) * (t < 1.0)[..., None]
    alpha = np.clip(0.5 - d, 0.0, 1.0)
    return down(to_img(col, alpha), w, h)


def place_box(im, box, x, y, shadow=(5, 9, 9, 170)):
    dx, dy, blur, a = shadow
    sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
    sh.paste((0, 0, 0, a), (x + dx, y + dy), box.getchannel("A"))
    im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(blur)))
    tight = Image.new("RGBA", im.size, (0, 0, 0, 0))
    tight.paste((0, 0, 0, 150), (x + 1, y + 2), box.getchannel("A"))
    im.alpha_composite(tight.filter(ImageFilter.GaussianBlur(2)))
    im.alpha_composite(box, (x, y))


def chrome_rgb(lum):
    """Chrome: cool in the lights, a little warm and blue-black in the darks."""
    t = np.clip(lum / 255.0, 0, 1)[..., None]
    lo = np.array([16.0, 17.0, 24.0], np.float32)
    hi = np.array([255.0, 255.0, 255.0], np.float32)
    return lo + (hi - lo) * t ** 0.9


def lamp(size, on, lens_d=27.0):
    """A lamp as on the pedal: a translucent cap in a black hole. Lit: white-hot centre, amber rim, a halo spilling
    on the gloss paint. Dark: a deep amber-brown dome with one small highlight."""
    big = size * SS
    c = big / 2.0
    k = SS
    rl = lens_d / 2.0 * k
    xx, yy = grid(big, big)
    r = np.hypot(xx - c, yy - c)
    im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    if on:
        halo = np.clip(1.0 - (r - rl) / (big / 2.0 - rl - k), 0.0, 1.0) ** 2.2 * (r > rl * 0.8)
        hcol = np.zeros((big, big, 3), np.float32) + np.array([255.0, 138.0, 30.0], np.float32)
        im.alpha_composite(to_img(hcol, halo * 0.55))
    # the hole's rim
    rim = np.clip((rl + 2.6 * k - r) + 0.5, 0, 1)
    rimcol = np.zeros((big, big, 3), np.float32) + (np.array([70.0, 26.0, 4.0]) if on else np.array([4.0, 4.0, 6.0])).astype(np.float32)
    im.alpha_composite(to_img(rimcol, rim))
    t = np.clip(r / rl, 0.0, 1.0)
    if on:
        core = np.array([255.0, 252.0, 236.0], np.float32)
        mid = np.array([255.0, 214.0, 132.0], np.float32)
        edge = np.array([255.0, 150.0, 34.0], np.float32)
        w1 = smooth(0.45, 0.86, t)[..., None]
        w2 = smooth(0.80, 1.0, t)[..., None]
        col = (core * (1 - w1) + mid * w1) * (1 - w2) + edge * w2
    else:
        dome = np.sqrt(np.clip(1.0 - t * t, 0.0, 1.0)) * rl * 0.55
        sh = diffuse(dome, 0.45)[..., None]
        col = np.array([66.0, 40.0, 20.0], np.float32) * sh * (1.0 - 0.45 * t[..., None] ** 2)
        hx, hy = c - rl * 0.34, c - rl * 0.40
        spot = np.clip(1.0 - np.hypot(xx - hx, yy - hy) / (rl * 0.30), 0.0, 1.0)[..., None] ** 1.5
        col = col + spot * 120.0
        ring = (smooth(0.78, 0.92, t) * smooth(1.0, 0.94, t))[..., None]
        col = col + ring * np.array([54.0, 30.0, 10.0], np.float32)
    im.alpha_composite(to_img(col, np.clip((rl - r) + 0.5, 0, 1)))
    return down(im, size, size)


def lamp_strip(size, frames, lens_d=27.0):
    strip = Image.new("RGBA", (size, size * len(frames)), (0, 0, 0, 0))
    for fi, on in enumerate(frames):
        strip.paste(lamp(size, on, lens_d), (0, fi * size))
    return strip


# 8-bit glyphs, 11 x 11: the line under the name (ours, in place of the pedal's second-language line)
PIX = {
    "crate": ["..#.#.#.#..",
              "..#.#.#.#..",
              ".#########.",
              ".#.......#.",
              ".#..###..#.",
              ".#.......#.",
              ".#########.",
              ".#.......#.",
              ".#########.",
              ".#.......#.",
              ".#########."],
    "pacifier": ["....###....",
                 "...#...#...",
                 "...#...#...",
                 "....###....",
                 ".#########.",
                 "#.........#",
                 ".#########.",
                 "....#.#....",
                 "...#...#...",
                 "...#...#...",
                 "....###...."],
    "record": ["...#####...",
               "..#.....#..",
               ".#..###..#.",
               "#..#...#..#",
               "#.#..#..#.#",
               "#.#.###.#.#",
               "#.#..#..#.#",
               "#..#...#..#",
               ".#..###..#.",
               "..#.....#..",
               "...#####..."],
    "skull": ["..#######..",
              ".#.......#.",
              "#.........#",
              "#.##...##.#",
              "#.##...##.#",
              "#....#....#",
              ".#..###..#.",
              "..#.....#..",
              "..#.#.#.#..",
              "..#.#.#.#..",
              "...#####..."],
    "heart": ["...........",
              "..##...##..",
              ".#..#.#..#.",
              "#....#....#",
              "#.........#",
              "#.........#",
              ".#.......#.",
              "..#.....#..",
              "...#...#...",
              "....#.#....",
              ".....#....."],
    "bolt": ["......###..",
             ".....#.#...",
             "....#.#....",
             "...#.#.....",
             "..#..####..",
             "..###..#...",
             "....#.#....",
             "...#.#.....",
             "..#.#......",
             ".##........",
             ".#........."],
}


def pixels(p, name, x, y, px=2.0, fill=PRINT):
    """Draw glyph `name` with its top-left corner at (x, y); each cell is px screen pixels."""
    for j, row in enumerate(PIX[name]):
        for i, ch in enumerate(row):
            if ch == "#":
                p.rect([x + i * px, y + j * px, x + (i + 1) * px, y + (j + 1) * px], fill=fill)
    return 11 * px


class Print:
    def __init__(self, w, h):
        self.w, self.h = w, h
        self.im = Image.new("RGBA", (w * PS, h * PS), (255, 255, 255, 0))
        self.d = ImageDraw.Draw(self.im)

    def text(self, xy, s, size, fill=PRINT, track=1.0, anchor="mm", path=FONT_LABEL):
        return tracked(self.d, (xy[0] * PS, xy[1] * PS), s, font(path, size * PS), rgba(fill), track * PS, anchor) / PS

    def line(self, pts, width=2.0, fill=PRINT):
        self.d.line([(x * PS, y * PS) for x, y in pts], fill=rgba(fill), width=max(1, int(round(width * PS))))

    def poly(self, pts, fill=PRINT):
        self.d.polygon([(x * PS, y * PS) for x, y in pts], fill=rgba(fill))

    def rect(self, box, fill=PRINT, radius=0.0):
        b = [v * PS for v in box]
        if radius:
            self.d.rounded_rectangle(b, radius=radius * PS, fill=rgba(fill))
        else:
            self.d.rectangle(b, fill=rgba(fill))

    def ring(self, box, width=2.0, fill=PRINT):
        self.d.ellipse([v * PS for v in box], outline=rgba(fill), width=max(1, int(round(width * PS))))

    def arc(self, box, a0, a1, width=2.0, fill=PRINT):
        self.d.arc([v * PS for v in box], a0, a1, fill=rgba(fill), width=max(1, int(round(width * PS))))

    def paste_mask(self, mask, xy, fill=PRINT):
        """mask: an 'L' image already at print scale."""
        self.im.paste(rgba(fill), (int(round(xy[0] * PS)), int(round(xy[1] * PS))), mask)

    def flat(self):
        return down(self.im, self.w, self.h)



# ------------------------------------------------------------------------------------------------------------------
# The plate: what render_pedal.py baked, and where everything landed on it
# ------------------------------------------------------------------------------------------------------------------
def load(name):
    return Image.open(os.path.join(CHASSIS, name)).convert("RGBA")


with open(os.path.join(CHASSIS, "anchors.json"), encoding="utf-8") as f_:
    ANCH = json.load(f_)
with open(os.path.join(CHASSIS, "parts.json"), encoding="utf-8") as f_:
    PART = json.load(f_)
PEDAL = load("pedal.png")


def _pedal_right():
    a = np.asarray(PEDAL)[:, :, 3]
    return int(np.where((a > 200).sum(0) > 8)[0].max()) + 1


PX = _pedal_right() + GAP
PY = MARGIN
PW, PH = W - MARGIN - PX, HT - 2 * MARGIN
COLW = (PW - 16) // 4
CELL_W = min(COLW - 8, 152)


def colx(i):
    """Centre of deck column i."""
    return PX + 8 + COLW * i + COLW // 2


def rowy(i):
    return PY + ROW0 + PITCH * i


# ------------------------------------------------------------------------------------------------------------------
# Pointers: a white triangle near the rim of the spun top, turned in the knob's own perspective
# ------------------------------------------------------------------------------------------------------------------
def pointer_strip(size, c, ex, ey, frames=127, sweep=300.0):
    """c, ex, ey: screen points of the cap centre and one cap radius along model x and y, relative to the strip's top
    left. Only the pointer is in the strip (the knob itself is baked into the page)."""
    big = size * SS
    ax, ay = (ex[0] - c[0]) * SS, (ex[1] - c[1]) * SS
    bx, by = (ey[0] - c[0]) * SS, (ey[1] - c[1]) * SS
    cx, cy = c[0] * SS, c[1] * SS

    def pt(x, y):                              # model (x right, y back) in cap radii -> strip pixels
        return (cx + x * ax + y * bx, cy + x * ay + y * by)

    strip = Image.new("RGBA", (size, size * frames), (255, 255, 255, 0))
    for fi in range(frames):
        a = math.radians(-sweep / 2 + sweep * fi / (frames - 1))        # clockwise from 12 o'clock
        ux, uy = math.sin(a), math.cos(a)
        px_, py_ = uy, -ux
        tip = pt(ux * 0.93, uy * 0.93)
        b0 = pt(ux * 0.56 + px_ * 0.12, uy * 0.56 + py_ * 0.12)
        b1 = pt(ux * 0.56 - px_ * 0.12, uy * 0.56 - py_ * 0.12)
        sh = Image.new("RGBA", (big, big), (0, 0, 0, 0))
        ImageDraw.Draw(sh).polygon([(x + SS * 0.7, y + SS * 1.0) for x, y in (tip, b0, b1)], fill=(0, 0, 0, 150))
        im = Image.new("RGBA", (big, big), (250, 250, 250, 0))
        im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(SS * 0.8)))
        d = ImageDraw.Draw(im)
        d.polygon([tip, b0, b1], fill=(252, 252, 252, 255))
        d.line([tip, b0, b1, tip], fill=(252, 252, 252, 255), width=SS // 2, joint="curve")
        strip.paste(down(im, size, size), (0, fi * size))
    return strip


def face_geometry(name):
    """A pedal knob's pointer picture: its side and top left on the screen."""
    a = ANCH["knobs"][name]
    size = int(math.ceil(abs(a["ex"][0] - a["c"][0]) * 2.0)) + 6
    return size, (int(round(a["c"][0] - size / 2)), int(round(a["c"][1] - size / 2)))


def face_strip(name):
    a = ANCH["knobs"][name]
    size, (x0, y0) = face_geometry(name)
    rel = {k: (a[k][0] - x0, a[k][1] - y0) for k in ("c", "ex", "ey")}
    return pointer_strip(size, rel["c"], rel["ex"], rel["ey"])


def part_image(name, size):
    return load(name).resize((size, size), Image.LANCZOS)


def deck_knob_strip(size):
    k = size / 384.0
    c, ex, ey = [(PART["knob"][n][0] * k, PART["knob"][n][1] * k) for n in ("c", "ex", "ey")]
    return pointer_strip(size, c, ex, ey)


# ------------------------------------------------------------------------------------------------------------------
# Deck art
# ------------------------------------------------------------------------------------------------------------------
def value_slot(w, h):
    """The window a live value sits in: a small recessed display let into the paint."""
    s = SS
    bw, bh = w * s, h * s
    xx, yy = grid(bw, bh)
    d = sdf_round_box(xx, yy, 0, 0, bw, bh, 6 * s)
    inside = np.clip(0.5 - d, 0, 1)
    depth = np.clip(-d / (3.0 * s), 0, 1)
    col = np.zeros((bh, bw, 3), np.float32) + np.array([3.0, 3.0, 5.0], np.float32)
    v = yy / bh
    col += (10.0 * smooth(0.55, 1.0, v) * depth)[..., None] * np.array([1.0, 0.8, 0.55], np.float32)
    hm = -3.0 * s * np.sqrt(1.0 - (1.0 - np.clip(-d / (1.6 * s), 0, 1)) ** 2)
    e = env(hm) - ENV_FLAT
    col += np.clip(e, 0, None)[..., None] * 0.36 * (depth < 0.6)[..., None]
    edge = np.clip(1.0 - np.abs(d + 1.2 * s) / (0.9 * s), 0, 1)
    col += (edge * 34.0)[..., None] * np.array([0.8, 0.85, 1.0], np.float32)
    return down(to_img(col, inside), w, h)


def key_cap(w, h, on, label_):
    """One of the three Seq Type keys: a black moulded key, a lamp in its top half, the type under it."""
    s = SS
    bw, bh = w * s, h * s
    xx, yy = grid(bw, bh)
    d = sdf_round_box(xx, yy, 1 * s, 1 * s, bw - 1 * s, bh - 3 * s, 8 * s)
    t = np.clip(-d / (5.0 * s), 0, 1)
    hm = 5.0 * s * np.sqrt(1.0 - (1.0 - t) ** 2)
    e = env(hm) - ENV_FLAT
    col = np.zeros((bh, bw, 3), np.float32) + np.array([34.0, 35.0, 46.0] if on else [24.0, 25.0, 33.0], np.float32)
    col += (np.clip(e, -40, 90) * 0.34 * (t < 1.0))[..., None] * np.array([0.9, 0.95, 1.1], np.float32)
    im = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    sh = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([2 * s, 4 * s, bw - 1 * s, bh - 1], radius=8 * s, fill=(0, 0, 0, 200))
    im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(1.2 * s)))
    im.alpha_composite(to_img(col, np.clip(0.5 - d, 0, 1)))
    im = down(im, w, h)
    ls = 30
    im.alpha_composite(lamp(ls, on, lens_d=13.0), ((w - ls) // 2, 7))
    p = Image.new("RGBA", (w * PS, h * PS), (255, 255, 255, 0))
    tracked(ImageDraw.Draw(p), (w * PS / 2, 49 * PS), label_, font(FONT_SEMI, 15 * PS),
            rgba(PRINT if on else PRINT_SOFT), track=0.2 * PS)
    im.alpha_composite(down(p, w, h))
    return im


def lamp_key(size, on):
    """HOLD and SYNC MPC: a round black bezel with a big lamp."""
    s = SS
    big = size * s
    c = big / 2.0
    xx, yy = grid(big, big)
    r = np.hypot(xx - c, yy - c)
    rr = size * 0.36 * s
    t = np.clip((rr - r) / (6.0 * s), 0, 1)
    hm = 6.0 * s * np.sqrt(1.0 - (1.0 - t) ** 2)
    col = chrome_rgb(env(hm) * 0.40) * np.array([0.92, 0.94, 1.02], np.float32)
    im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    im.alpha_composite(soft_blob(big, c + 2 * s, c + 4 * s, rr, rr, 190, 3 * s))
    im.alpha_composite(to_img(col, np.clip(rr - r + 0.5, 0, 1)))
    im = down(im, size, size)
    im.alpha_composite(lamp(size, on, lens_d=size * 0.40))
    return im


def lay_panel(im, sheet, x, y):
    """A sheet lying on the desk: a tight contact shadow and a wide soft one, both thrown right and down."""
    for dx, dy, blur, a in ((2, 3, 2.5, 160), (7, 10, 13, 125)):
        sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
        sh.paste((18, 10, 4, a), (x + dx, y + dy), sheet.getchannel("A"))
        im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(blur)))
    im.alpha_composite(sheet, (x, y))
    d = ImageDraw.Draw(im, "RGBA")
    d.rounded_rectangle([x + 3, y + 3, x + sheet.width - 4, y + sheet.height - 4], radius=10, outline=(255, 255, 255, 34),
                        width=1)


def deck_print(p, hidden):
    hi = AMBER if hidden else PRINT
    x0, x1 = PX + 14, PX + PW - 14
    ty = PY + 24
    div = colx(3) - COLW // 2
    pixels(p, "crate", x0, ty - 11, 2.0)
    if hidden:
        w_ = p.text((x0 + 30, ty), "ALT LAYER", 22, hi, track=1.6, anchor="lm", path=FONT_SEMI)
        p.text((x0 + 42 + w_, ty + 1), "THE SIX STEPS", 17, PRINT_SOFT, track=1.0, anchor="lm")
        p.text((div - 38, ty + 1), "ON THE Q-LINKS", 17, hi, track=0.6, anchor="rm")
    else:
        p.text((x0 + 30, ty), "CONTROL DECK", 22, PRINT, track=1.6, anchor="lm", path=FONT_SEMI)
        p.text((div - 12, ty + 1), "Q-LINK COLUMNS", 17, PRINT_SOFT, track=0.8, anchor="rm")
    p.text((colx(3), ty), "OURS", 20, PRINT, track=5.0, path=FONT_SEMI)
    p.line([(x0, PY + 42), (div - 8, PY + 42)], width=1.2, fill=PRINT_SOFT)
    p.line([(div + 8, PY + 42), (x1, PY + 42)], width=1.2, fill=PRINT_SOFT)
    p.line([(div, PY + 14), (div, PY + PH - 14)], width=1.2, fill=(90, 92, 104))
    for wd in (steps_widgets() if hidden else face_deck_widgets()) + ours_widgets():
        if wd.get("name"):
            p.text((wd["cx"], wd["top"] + NAME_DY), wd["name"], 19, hi if wd["param"].startswith("Step") else PRINT,
                   track=1.2, path=FONT_SEMI)
    if hidden:
        # what a step knob means, on a card under the three step columns
        cx0, cx1 = colx(0) - COLW // 2 + 4, colx(2) + COLW // 2 - 6
        cy0 = rowy(2) + 6
        p.rect([cx0, cy0, cx1, PY + PH - 14], fill=(30, 31, 40), radius=10)
        lines = [("Each knob sets one step: 1 to 6.", PRINT),
                 ("Fully left = SKIPPED.   Fully right = MUTED.", PRINT),
                 ("PITCH: -12 to +12 semitones, noon = no shift.", PRINT_SOFT),
                 ("RATE / FILTER: 0 to 100 % of the face knob.", PRINT_SOFT),
                 ("TYPE, MULT (step length) and SEQUENCER", PRINT_SOFT),
                 ("(passes; a pick starts them): PEDAL tab.", PRINT_SOFT),
                 ("Steps 1 to 6 stand for the alt layer of SR,", PRINT_SOFT),
                 ("Filter, Bits, Stutter, Sequencer and Mult.", PRINT_SOFT)]
        for i, (t, c) in enumerate(lines):
            p.text((cx0 + 16, cy0 + 24 + i * 29), t, 19, c, track=0.2, anchor="lm")
    else:
        # column B has two controls: the space under them says where the six steps live
        mid = colx(1)
        cx0, cx1 = mid - CELL_W // 2, mid + CELL_W // 2
        cy0 = rowy(2) + 6
        p.rect([cx0, cy0, cx1, PY + PH - 14], fill=(30, 31, 40), radius=10)
        p.text((mid, cy0 + 28), "SIX STEPS", 21, AMBER, track=2.0, path=FONT_SEMI)
        for i, t in enumerate(("Set them on the", "HIDDEN tab. The", "TYPE keys pick", "what they step:", "pitch, filter", "or sample rate.")):
            p.text((mid, cy0 + 60 + i * 24), t, 18, PRINT_SOFT, track=0.3)
        gx = mid - (3 * 22 + 2 * 12) / 2
        for n in ("record", "skull", "heart"):
            pixels(p, n, gx, cy0 + 208, 2.0, PRINT_SOFT)
            gx += 34


# ------------------------------------------------------------------------------------------------------------------
# Layout table: every live control, shared by TUI.json and the previews
# ------------------------------------------------------------------------------------------------------------------
def face_widgets():
    """The live parts on the pedal itself (both tabs). Positions come from the bake."""
    wg = []
    for n in ("Sample Rate", "Filter", "Bits", "Stutter", "Sequencer", "Seq Mult"):
        size, (x0, y0) = face_geometry(n)
        cell = max(size + 8, 80)
        wg.append(dict(kind="knob", id="pedal " + n, param=n, x=x0 + size // 2 - cell // 2, y=y0 + size // 2 - cell // 2,
                       w=cell, h=cell, sx=x0, sy=y0, size=size, strip="ptr_%s.png" % n.lower().replace(" ", "_"), pedal=True))
    hx, hy = ANCH["lamps"]["Hold"]["c"]
    wg.append(dict(kind="button", id="pedal Hold", param="Hold", x=int(round(hx)) - 28, y=int(round(hy)) - 28, w=56, h=56,
                   on="lamp_on.png", off="lamp_off.png", bid=1, n=1))
    ex, ey = ANCH["lamps"]["Engage"]["c"]
    wg.append(dict(kind="led", id="pedal Engage led", param="Engage", x=int(round(ex)) - 28, y=int(round(ey)) - 28, w=56, h=56,
                   strip="led_amber.png", frames=2))
    x0, y0, w, h = seq_box()
    wg.append(dict(kind="led", id="pedal seq lamps", param="Seq Type", x=x0, y=y0, w=w, h=h, strip="seqlamps.png", frames=3))
    for n in ("Tap", "Engage"):
        fx, fy = ANCH["foot"][n]
        wg.append(dict(kind="button", id="pedal " + n, param=n, x=int(round(fx)) - 40, y=int(round(fy)) - 24, w=80, h=62,
                       on="hit_area.png", off="hit_area.png", bid=1, n=1))
    return wg


def seq_box():
    pts = [ANCH["lamps"]["Seq%d" % i]["c"] for i in range(3)]
    x0, y0 = int(min(p[0] for p in pts)) - 14, int(min(p[1] for p in pts)) - 14
    x1, y1 = int(max(p[0] for p in pts)) + 15, int(max(p[1] for p in pts)) + 15
    return x0, y0, x1 - x0, y1 - y0


def seq_strip():
    """The three little sequencer-type lamps on the pedal: frame k lights the row of Seq Type choice k."""
    x0, y0, w, h = seq_box()
    strip = Image.new("RGBA", (w, h * 3), (255, 255, 255, 0))
    for value in range(3):
        fr = Image.new("RGBA", (w, h), (255, 255, 255, 0))
        for i in range(3):
            a = ANCH["lamps"]["Seq%d" % i]
            sz = 28
            fr.alpha_composite(lamp(sz, G.SEQ_PARAM_VALUE[i] == value, lens_d=2.0 * a["r"]),
                               (int(round(a["c"][0])) - x0 - sz // 2, int(round(a["c"][1])) - y0 - sz // 2))
        strip.paste(fr, (0, value * h))
    return strip


def deck_knob(p, col, row, name):
    cx, top = colx(col), rowy(row)
    return dict(kind="knob", id=p, param=p, col=col, x=cx - CELL_W // 2, y=top, w=CELL_W, h=CELL_H, sx=cx - KNOB_IMG // 2,
                sy=top - 8, size=KNOB_IMG, strip="ptr_deck.png", cx=cx, top=top, name=name)


KEY_H = 104                     # a deck key: its picture (80 px) with its name under it, one touch cell


def deck_key(p, col, row, name, on, off, w):
    cx, top = colx(col), rowy(row)
    return dict(kind="button", id=p, param=p, col=col, x=cx - w // 2, y=top - 4, w=w, h=KEY_H, on=on, off=off, bid=1, n=1,
                cx=cx, top=top, label=name)


def named_key(picture, w, name):
    """A key with its name under it. HOLD and SYNC are not named lamp*: led_glow would size its halo from the whole key, name
    and all. Their lit picture carries lamp()'s own halo."""
    im = Image.new("RGBA", (w, KEY_H), (255, 255, 255, 0))
    im.alpha_composite(picture, ((w - picture.width) // 2, 0))
    p = Image.new("RGBA", (w * PS, KEY_H * PS), (255, 255, 255, 0))
    tracked(ImageDraw.Draw(p), (w * PS / 2, (NAME_DY + 8) * PS), name, font(FONT_SEMI, 19 * PS), rgba(PRINT), track=1.0 * PS)
    im.alpha_composite(down(p, w, KEY_H))
    return im


def face_deck_widgets():
    wg = [deck_knob("Sample Rate", 0, 0, "SAMPLE RATE"), deck_knob("Stutter", 0, 1, "STUTTER"),
          deck_key("Hold", 0, 2, "HOLD", "holdkey_on.png", "holdkey_off.png", 112),
          deck_key("Tap", 0, 3, "TAP", "deck_tap.png", "deck_tap.png", 112),
          deck_knob("Filter", 1, 0, "FILTER"), deck_knob("Sequencer", 1, 1, "SEQUENCER"),
          deck_knob("Bits", 2, 0, "BITS"), deck_knob("Seq Mult", 2, 1, "SEQ MULT")]
    cx, top = colx(2), rowy(2)
    for k, (t, idx) in enumerate((("PITCH", 0), ("FILTER", 2), ("RATE", 1))):
        wg.append(dict(kind="button", id="Seq Type %d" % idx, param="Seq Type", col=2, x=cx - 76 + 52 * k, y=top + 2, w=48,
                       h=66, on="key_%d_on.png" % idx, off="key_%d_off.png" % idx, bid=idx, n=3, cx=cx, top=top,
                       name="SEQ TYPE" if k == 1 else None, text=t))
    wg.append(deck_key("Engage", 2, 3, "ENGAGE", "deck_fs_on.png", "deck_fs_off.png", 76))
    cx, top = colx(2), rowy(3)
    wg.append(dict(kind="led", id="Engage led", param="Engage", col=2, x=cx + 36, y=top + 16, w=40, h=40, strip="led_deck.png",
                   frames=2))
    return wg


def steps_widgets():
    return [deck_knob("Step %d" % (col + 1 + 3 * row), col, row, "STEP %d" % (col + 1 + 3 * row))
            for col in range(3) for row in range(2)]


def ours_widgets():
    wg = [deck_knob(p, 3, i, p.upper()) for i, p in enumerate(("Level", "Mix", "Tempo"))]
    wg.append(deck_key("Sync", 3, 3, "SYNC MPC", "synckey_on.png", "synckey_off.png", 112))
    return wg


def page_widgets(hidden):
    return face_widgets() + (steps_widgets() if hidden else face_deck_widgets()) + ours_widgets()


def has_value(wd):
    return wd["kind"] == "knob" and not wd.get("pedal")


# Q-Link banks per tab: which parameters stand in each column (top to bottom)
FACE_COLS = [["Sample Rate", "Stutter", "Hold", "Tap"], ["Filter", "Sequencer"], ["Bits", "Seq Mult", "Seq Type", "Engage"]]
STEP_COLS = [["Step 1", "Step 4"], ["Step 2", "Step 5"], ["Step 3", "Step 6"]]
OURS_COL = ["Level", "Mix", "Tempo", "Sync"]


def column_qrect(hidden, col):
    """One frame round a deck column, the same width for every column, evenly round its controls."""
    mine = [w for w in (steps_widgets() if hidden else face_deck_widgets()) + ours_widgets() if w["col"] == col]
    t = min(w["y"] for w in mine)
    b = max(w["y"] + w["h"] for w in mine)
    half = max(max(colx(col) - w["x"], w["x"] + w["w"] - colx(col)) for w in mine) + 4
    half = max(half, CELL_W // 2 + 4)
    return "%d %d %d %d" % (colx(col) - half, t - 4, 2 * half, b - t + 8)


def qrects(hidden):
    return [column_qrect(hidden, c) for c in range(4)]


# ------------------------------------------------------------------------------------------------------------------
# Pages
# ------------------------------------------------------------------------------------------------------------------
def draw_page(hidden):
    im = load("desk.png")
    lay_panel(im, gloss_box(PW, PH, 12, seed=23, horizon=0.60), PX, PY)
    p = Print(W, HT)
    deck_print(p, hidden)
    im.alpha_composite(p.flat())
    # hardware that never moves: deck knob bodies, value windows
    knob = part_image("deck_knob.png", KNOB_IMG)
    slot = value_slot(VAL_W, VAL_H)
    for wd in (steps_widgets() if hidden else face_deck_widgets()) + ours_widgets():
        if wd["kind"] == "knob":
            im.alpha_composite(knob, (wd["sx"], wd["sy"]))
            im.alpha_composite(slot, (wd["cx"] - VAL_W // 2, wd["top"] + VAL_DY))
    if hidden:
        im.alpha_composite(lamp(30, True, lens_d=12.0), (colx(3) - COLW // 2 - 34, PY + 9))
    im.alpha_composite(PEDAL)          # last: its shadow lies on the desk and across the deck's near edge
    return im


# ------------------------------------------------------------------------------------------------------------------
# TUI
# ------------------------------------------------------------------------------------------------------------------
FONT_NAME = "Titillium Web"


def label(kind, colour, height, just="horizontallyCentred verticallyCentred", style="SemiBold", text=None, handle="Data"):
    pairs = [("version", 1),
             ("textStyle", obj(("version", 1),
                               ("font", obj(("version", 1), ("name", FONT_NAME), ("style", style), ("height", float(height)))),
                               ("colour", colour), ("justification", just), ("case", "Original"))),
             ("type", kind), ("handleName", handle)]
    if text is not None:
        pairs.append(("text", text))
    return Obj(pairs)


def focus_child(w, h, accent=(255, 255, 255)):
    return entry("focus", "Focus", obj(("version", 1), ("backgroundColour", "18ffffff"), ("outlineColour", argb(accent)),
                                       ("backgroundInset", 2.0), ("outlineThickness", 1.0)),
                 "0 0 %d %d" % (w, h), "No", "Show", "WhenFocussed")


def acts(overlay, qlink=True, double_click=True):
    a = []
    if qlink:
        a.append(action("Mouse Down", "Q-Link", "Data", ""))
    if double_click:
        a.append(action("Double Click", "Show Overlay", "Data", overlay))
    a.append(action("Enter Pressed", "Show Overlay", "Data", overlay))
    return a


def cell_name(wd):
    return "cell_%s_%d_%d_%d_%d_%d" % (wd["strip"].split(".")[0], wd["w"], wd["h"], wd["size"],
                                       wd["sx"] - wd["x"] + 100, wd["sy"] - wd["y"] + 100)


def knob_cell_def(wd):
    """Knob pointer (and, on the deck, the value readout; the printed name is in the background). The pointer picture
    may reach a few pixels above the cell: that part of it is empty."""
    w, h = wd["w"], wd["h"]
    kx, ky = wd["sx"] - wd["x"], wd["sy"] - wd["y"]
    children = [focus_child(w, h),
                entry("knob", "Knob", knob_filmstrip_data(wd["strip"], 127), "%d %d %d %d" % (kx, ky, wd["size"], wd["size"]),
                      "No", "Show", "Always")]
    if has_value(wd):
        children.append(entry("value", "Label", label("Value", argb(VALUE), 22.0),
                              "%d %d %d %d" % ((w - VAL_W) // 2, VAL_DY - 1, VAL_W, VAL_H), "No", "Show", "Always"))
    return component_definition(acts("knob overlay"), children, "00000000")


def build_tui(cell_defs):
    defs = list(cell_defs.items())
    bgc = "ff0c0c10"
    defs.append(("knob overlay", overlay_component("KnobOverlay", knob_overlay_data(False), bgc)))
    defs.append(("menu overlay", overlay_component("MenuOverlay", menu_overlay_data(), bgc)))

    def children_for(widgets):
        ch = []
        for wd in widgets:
            remap = [("Data", H(wd["param"]))]
            box = "%d %d %d %d" % (wd["x"], wd["y"], wd["w"], wd["h"])
            if wd["kind"] == "knob":
                ch.append(entry(wd["id"], cell_name(wd), obj(("version", 1), ("handleName", "Data")), box, "Yes", "Hide",
                                "Always", remap=remap))
            elif wd["kind"] == "button":
                ch.append(entry(wd["id"], "Button", button_data(wd["on"], wd["off"], wd["bid"], wd["n"]), box, "No", "Hide",
                                "Always", remap=remap))
            else:
                strip = obj(("version", 2), ("imageType", "FilmStrip"), ("colour", "0"), ("image", wd["strip"]),
                            ("numFrames", wd["frames"]), ("handleName", "Data"))
                ch.append(entry(wd["id"], "Image", strip, box, "No", "Hide", "Always", remap=remap))
        return ch

    tabs = []
    for name, fk, bg, hidden in (("PEDAL", 0, "bg_pedal.png", False), ("HIDDEN", 1, "bg_hidden.png", True)):
        tabs.append(obj(("version", 1), ("tabName", name), ("fnKeyIndex", fk), ("fnKeySubIndex", 0),
                        ("componentDefinition", component_definition([], children_for(page_widgets(hidden)), "ff5e4330",
                                                                     bg_image=bg)),
                        ("qlinkBoundsData", qrects(hidden))))
    bdefs, bchildren, brects = bent_board.tui_page(bent_spec.SPEC, H)
    defs.extend(bdefs.items())
    grow_bent_keys(bchildren)
    tabs.append(obj(("version", 1), ("tabName", "BENT"), ("fnKeyIndex", 2), ("fnKeySubIndex", 0),
                    ("componentDefinition", component_definition([], bchildren, "ff0c0c10", bg_image="bg_bent.png")),
                    ("qlinkBoundsData", brects)))
    replacements = []
    for n, chs in CHOICES.items():
        replacements.append(obj(("key", H(n)), ("value", list(chs))))
    for n in BOOLS:
        replacements.append(obj(("key", H(n)), ("value", ["Off", "On"])))
    page = obj(("version", 1),
               ("componentDefinitions", obj(("version", 2), ("importFiles", []),
                                            ("localComponentDefinitions", [obj(("key", k), ("value", v)) for k, v in defs]))),
               ("replacementStrings", replacements),
               ("info", obj(("version", 1), ("type", "CompleteDescription"))),
               ("tabs", tabs))
    return obj(("pageData", page))


RAM_PAD = 4          # the BENT page's three RAM keys are 40 px high: 48 px of touch, the same picture


def _set(o, key, value):
    for i, (k, v) in enumerate(o):
        if k == key:
            o[i] = (k, value)
            return
    raise KeyError(key)


def grow_bent_keys(children):
    for ch in children:
        d = dict(ch)
        if str(dict(d["componentData"])["name"]).startswith("RAM "):
            b = d["bounds"]
            x, y, w, h = map(int, dict(b)["bounds"].split())
            _set(b, "bounds", "%d %d %d %d" % (x, y - RAM_PAD, w, h + 2 * RAM_PAD))


def padded_ram(im):
    out = Image.new("RGBA", (im.width, im.height + 2 * RAM_PAD), (0, 0, 0, 0))
    out.paste(im.convert("RGBA"), (0, RAM_PAD))
    return out


def build_qlinks():
    def qmap(groups):
        m = {}
        for c, params in enumerate(groups):
            for r, p in enumerate(params):
                m[13 + c - 4 * r] = P[p]
        return Obj(("Q-Link %d" % q, m.get(q, -1)) for q in range(1, 17))

    entries = [obj(("Tab", 1), ("SubTab", 1), ("Bank Direction", "Column"), ("Q-Links", qmap(FACE_COLS + [OURS_COL]))),
               obj(("Tab", 2), ("SubTab", 1), ("Bank Direction", "Column"), ("Q-Links", qmap(STEP_COLS + [OURS_COL]))),
               obj(("Tab", 3), ("SubTab", 1), ("Bank Direction", "Column"),
                   ("Q-Links", qmap(bent_spec.qlink_columns(bent_spec.SPEC))))]
    prog = qmap([["Sample Rate", "Bits", "Filter", "Stutter"], ["Sequencer", "Seq Mult", "Seq Type", "Mix"],
                 ["Step 1", "Step 2", "Step 3", "Level"], ["Step 4", "Step 5", "Step 6", "Tempo"]])
    return obj(("version", 4), ("info", obj(("version", 1), ("type", "CompleteDescription"))),
               ("Screen Mode Q-Links", obj(("version", 4), ("map", entries))),
               ("Program Mode Q-Links", prog))


# ------------------------------------------------------------------------------------------------------------------
# Previews (the knobs stand as on the reference photo, so the two can be laid side by side)
# ------------------------------------------------------------------------------------------------------------------
DEMO = {"Level": 64, "Sample Rate": 64, "Stutter": 76, "Tap": 0, "Filter": 82, "Sequencer": 64, "Bits": 64, "Seq Mult": 44,
        "Seq Type": 0, "Engage": 1, "Step 1": 38, "Step 2": 26, "Step 3": 3, "Step 4": 102, "Step 5": 87, "Step 6": 63,
        "Hold": 1, "Mix": 127, "Tempo": 42, "Sync": 1}
DEMO_TEXT = {"Level": "+0.0 dB", "Sample Rate": "12.2 kHz", "Stutter": "2x x3", "Filter": "4.2 kHz", "Sequencer": "4 pass",
             "Bits": "9.2 bit", "Seq Mult": "x4", "Step 1": "-5 st", "Step 2": "-8 st", "Step 3": "Skip", "Step 4": "+7 st",
             "Step 5": "+4 st", "Step 6": "Dry", "Mix": "100 %", "Tempo": "146 BPM"}


def norm_of(p):
    v = DEMO.get(p, 0)
    if p in CHOICES:
        return v / max(1, len(CHOICES[p]) - 1)
    if p in BOOLS:
        return float(v)
    return v / 127.0


def frame(img, k, frames):
    hh = img.height // frames
    return img.crop((0, k * hh, img.width, (k + 1) * hh))


def render_preview(bg, widgets, assets, rects=None):
    im = bg.copy()
    d = ImageDraw.Draw(im, "RGBA")
    vf = font(FONT_SEMI, 21)
    for wd in widgets:
        p, k = wd["param"], wd["kind"]
        if k == "knob":
            fi = int(round(norm_of(p) * 126))
            im.alpha_composite(frame(assets[wd["strip"]], fi, 127), (wd["sx"], wd["sy"]))
            if has_value(wd):
                tracked(d, (wd["x"] + wd["w"] // 2, wd["y"] + VAL_DY + VAL_H / 2), DEMO_TEXT.get(p, str(DEMO.get(p, ""))), vf,
                        rgba(VALUE), track=0.3)
        elif k == "button":
            on = (int(DEMO.get(p, 0)) == wd["bid"]) if wd["n"] > 1 else norm_of(p) >= 0.5
            im.alpha_composite(assets[wd["on"] if on else wd["off"]], (wd["x"], wd["y"]))
        else:
            im.alpha_composite(frame(assets[wd["strip"]], int(DEMO.get(p, 0)), wd["frames"]), (wd["x"], wd["y"]))
    if rects:
        for q in rects:
            x, y, w, h = map(int, q.split())
            d.rounded_rectangle([x, y, x + w, y + h], radius=10, outline=(255, 162, 26, 255), width=3)
    return im


# ------------------------------------------------------------------------------------------------------------------
def check_params(params_json):
    with open(params_json, encoding="utf-8") as f:
        params = json.load(f)["params"]
    names = [p["name"] for p in params]
    if names != PARAMS:
        for i, (a, b) in enumerate(zip(names, PARAMS)):
            if a != b:
                sys.exit('make_skin: parameter %d is "%s", the skin expects "%s"' % (i, a, b))
        sys.exit("make_skin: the plugin has %d parameters, the skin expects %d" % (len(names), len(PARAMS)))
    for p in params:
        if p["name"] in CHOICES and p.get("choices") and p["choices"] != CHOICES[p["name"]]:
            sys.exit("make_skin: choices of %s differ: %s" % (p["name"], p["choices"]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("params")
    ap.add_argument("out")
    ap.add_argument("--preview")
    ap.add_argument("--marker-font", default="sedgwick", help="sedgwick (ships) or a path to a font for mock-ups only")
    a = ap.parse_args()
    if a.marker_font != "sedgwick":
        bent_board.set_marker_font("slopdogz", a.marker_font)
    check_params(a.params)
    if os.path.isdir(a.out):
        shutil.rmtree(a.out)
    os.makedirs(a.out)
    assets = {}

    def save(name, im):
        assets[name] = im
        im.save(os.path.join(a.out, name), optimize=True)

    for wd in face_widgets():
        if wd["kind"] == "knob":
            save(wd["strip"], face_strip(wd["param"]))
    save("ptr_deck.png", deck_knob_strip(KNOB_IMG))
    shutil.copy(HIT_AREA, os.path.join(a.out, "hit_area.png"))
    assets["hit_area.png"] = Image.new("RGBA", (80, 62), (0, 0, 0, 0))
    hold_d = 2.0 * ANCH["lamps"]["Hold"]["r"]
    save("lamp_on.png", lamp(56, True, lens_d=hold_d))
    save("lamp_off.png", lamp(56, False, lens_d=hold_d))
    save("led_amber.png", lamp_strip(56, [False, True], 2.0 * ANCH["lamps"]["Engage"]["r"]))
    save("seqlamps.png", seq_strip())
    # the deck's keys (80 px: the footswitch and lamp pictures are drawn a little smaller than their render)
    fs, fs_down = part_image("deck_fs.png", 80), part_image("deck_fs_down.png", 80)
    widths = {w_["on"]: w_["w"] for w_ in face_deck_widgets() + ours_widgets() if "label" in w_}
    save("deck_tap.png", named_key(fs, widths["deck_tap.png"], "TAP"))
    save("deck_fs_off.png", named_key(fs, widths["deck_fs_on.png"], "ENGAGE"))
    save("deck_fs_on.png", named_key(fs_down, widths["deck_fs_on.png"], "ENGAGE"))
    save("led_deck.png", lamp_strip(40, [False, True], 15.0))
    for wd in face_deck_widgets():
        if "text" in wd:
            save(wd["on"], key_cap(wd["w"], wd["h"], True, wd["text"]))
            save(wd["off"], key_cap(wd["w"], wd["h"], False, wd["text"]))
    for base, name in (("holdkey", "HOLD"), ("synckey", "SYNC MPC")):
        save(base + "_on.png", named_key(lamp_key(80, True), 112, name))
        save(base + "_off.png", named_key(lamp_key(80, False), 112, name))

    bg_pedal, bg_hidden = draw_page(False), draw_page(True)
    for n, im in (("bg_pedal.png", bg_pedal), ("bg_hidden.png", bg_hidden)):
        im.convert("RGB").save(os.path.join(a.out, n), optimize=True)

    # BENT page: the circuit-bent board (tools/bent_board.py + tools/bent_spec.py)
    bg_bent = bent_board.render_page(bent_spec.SPEC)
    bg_bent.save(os.path.join(a.out, "bg_bent.png"), optimize=True)
    bent_assets = bent_board.make_assets(bent_spec.SPEC)
    for n, im in bent_assets.items():
        save(n, padded_ram(im) if n.startswith("bend_seg_ram_") else im)
    preview_assets = dict(assets)
    preview_assets.update(bent_assets)

    cell_defs = {}
    for wd in page_widgets(False) + page_widgets(True):
        if wd["kind"] == "knob" and cell_name(wd) not in cell_defs:
            cell_defs[cell_name(wd)] = knob_cell_def(wd)
    tui = build_tui(cell_defs)
    with open(os.path.join(a.out, "TUI.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(dump_json(tui) + "\n")
    with open(os.path.join(a.out, "Q-Links.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(dump_json(build_qlinks()) + "\n")

    if a.preview:
        os.makedirs(a.preview, exist_ok=True)
        for tab, bg, hidden in (("PEDAL", bg_pedal, False), ("HIDDEN", bg_hidden, True)):
            render_preview(bg, page_widgets(hidden), assets, qrects(hidden)).convert("RGB").save(
                os.path.join(a.preview, "Bitbratz - %s.png" % tab))
            render_preview(bg, page_widgets(hidden), assets, None).convert("RGB").save(
                os.path.join(a.preview, "Bitbratz - %s (clean).png" % tab))
        bent_board.page_with_widgets(bg_bent, bent_spec.SPEC, preview_assets, bent_spec.DEMO).convert("RGB").save(
            os.path.join(a.preview, "Bitbratz - BENT.png"))
    total = sum(os.path.getsize(os.path.join(a.out, n)) for n in os.listdir(a.out))
    print("make_skin: %d files, %.1f KB" % (len(os.listdir(a.out)), total / 1024))


if __name__ == "__main__":
    main()
