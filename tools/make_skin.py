#!/usr/bin/env python3
"""Bitbratz skin: writes Plugin Skins (TUI.json, Q-Links.json, every PNG) from code, plus screen previews.

Skin 0.1.1 (reskin 2026-12-08). The PEDAL page is drawn after the real pedal's face (reference photo in
briefs/Bitbratz-ref, never shipped): a gloss black die-cast box seen from above, six black knobs with a spun-aluminium
top (the two outer ones of the top row large), a white triangle pointer, printed white tick rings and stop legends in a
thin condensed letter, a chunky white block name with a small script flourish and a line of little glyphs under it,
an amber lamp on each side, two chrome footswitches. No maker name, logo, product name or copied artwork: the name
block is our own drawn BITBRATZ (the Z is a pixel staircase), the flourish is our pixel crate, the glyph line is a row
of 8-bit icons (pacifier, record, skull, heart, bolt) and the mark between the footswitches is our Greasy.wtf logo.

Everything solid is rendered, not drawn flat: height maps and analytic shapes, supersampled, one top-left light, a
studio environment for chrome, contact shadows on the paint. The knob body and its spun top are baked into the page
background (the reflection of a spun top does not turn with the knob); the knob film strips hold only the white
pointer, which keeps them tiny and lets the knobs have the real size.

The ALT layer (the six step values, HIDDEN function key) and our own controls (OURS) live on a second, slimmer
gloss-black box bolted to the pedal's side, with the same knobs at a smaller size.

Three tabs (function keys):
  PEDAL   the face as three vertical strips (Q-Link banks A, B, C) and, on the side box, OURS (bank D).
  HIDDEN  the same screen; the Q-Links now drive the side box's STEPS columns (Step 1+4, 2+5, 3+6) and OURS.
  BENT    the circuit-bent converter board (tools/bent_board.py, tools/bent_spec.py): untouched by the reskin.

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
sys.path.insert(0, os.path.join(os.environ.get("MPC_SDK") or os.path.join(HERE, "..", "..", ".."), "tools"))
from gen_ui import (Obj, obj, dump_json, entry, component_definition, action, knob_filmstrip_data,  # noqa: E402
                    button_data, knob_overlay_data, menu_overlay_data, overlay_component)
import bent_board  # noqa: E402  the BENT page, shared look across the GreasyCratez family
import bent_spec   # noqa: E402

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
# Palette (sampled from the photo): gloss black with a blue cast, white print, amber lamps
# ------------------------------------------------------------------------------------------------------------------
PAINT_TOP = (7, 8, 13)        # the face above its reflection line
PAINT_LOW = (19, 20, 27)        # below it (the gloss picks up the room)
PRINT = (244, 244, 246)
PRINT_SOFT = (172, 175, 188)
AMBER = (255, 176, 64)
VALUE = (255, 200, 120)         # live values: a tiny amber display under each knob
DESK_HI, DESK_LO = (52, 52, 57), (24, 24, 28)
W, HT = 1280, 628
SS = 4                          # hardware supersampling
PS = 3                          # print supersampling

# Geometry. The face keeps the real pedal's proportions (0.913 : 1) and its knob positions.
FX, FY, FW, FH = 8, 4, 566, 620
ROW1_X = (118, 291, 464)             # SAMPLE RATE, FILTER, BITS
ROW2_X = (122, 291, 453)             # STUTTER, SEQUENCER, SEQUENCER MULT (the outer two sit a little inward)
ROW1_Y = 94
ROW2_Y = (276, 268, 276)             # the middle knob of the second row sits higher, as on the pedal
CAP_BIG, CAP_SMALL = 92, 64          # spun-top diameters (the black body is 1.135 x wider)
VAL_H, VAL_W = 22, 100
LAMP_Y, LAMP_L, LAMP_R = 434, 113, 455
FS_Y, FS_L, FS_R, FS = 534, 124, 457, 100
B2X, B2Y, B2W, B2H = 590, 18, 682, 592   # the side box
STEP_X = (677, 823, 969)
STEP_Y = (110, 286)
CAP_SIDE = 56
DIV_X = 1054
OURS_X = 1163
OURS_Y = (110, 260, 410)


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


# ------------------------------------------------------------------------------------------------------------------
# The knob: black body, spun-aluminium top
# ------------------------------------------------------------------------------------------------------------------
# How a circularly brushed top lit by the studio looks, by clock angle (0 = 12 o'clock, clockwise, one value per 6
# degrees): a bow-tie of sharp blue streaks, broad grey fans beside them, darkest across 3 and 9 o'clock. Luminance
# and blue cast were measured on the reference photo's top-left knob (numbers only).
_SPUN = [(39, 41, 56), (36, 37, 50), (43, 46, 62), (56, 58, 71), (97, 97, 100), (116, 116, 117), (98, 98, 101),
         (77, 77, 83), (55, 57, 72), (40, 43, 60), (34, 36, 50), (36, 38, 52), (30, 32, 45), (23, 24, 34), (11, 12, 17),
         (12, 13, 18), (20, 21, 27), (19, 20, 25), (21, 22, 28), (23, 23, 29), (27, 29, 40), (81, 87, 123), (55, 59, 82),
         (43, 43, 47), (63, 63, 66), (88, 88, 90), (103, 103, 104), (124, 126, 134), (126, 134, 159), (87, 94, 125),
         (63, 70, 97), (65, 70, 98), (55, 59, 82), (45, 48, 67), (54, 59, 82), (63, 67, 87), (108, 111, 122),
         (120, 121, 127), (95, 96, 101), (71, 73, 82), (51, 54, 71), (45, 49, 66), (35, 37, 51), (34, 37, 50),
         (27, 28, 40), (16, 17, 24), (12, 13, 19), (20, 20, 27), (21, 22, 28), (22, 23, 29), (25, 25, 32), (71, 77, 108),
         (55, 59, 80), (54, 53, 57), (82, 82, 82), (107, 106, 103), (122, 122, 120), (112, 114, 120), (62, 65, 80),
         (42, 44, 60)]
BODY_K = 1.135          # body diameter / spun-top diameter
BODY_DROP = 0.07        # the body shows more below the top than above it (we look down the shaft), in cap radii


def spun_knob(cap_d, seed=7):
    """The knob without its pointer, with its shadow on the paint. Returns (RGBA, side); the spun top's centre is the
    image centre."""
    side = int(cap_d * 1.7) // 2 * 2
    big = side * SS
    c = big / 2.0
    rc = cap_d * SS / 2.0
    xx, yy = grid(big, big)
    dx, dy = xx - c, yy - c
    r = np.hypot(dx, dy)
    ang = np.degrees(np.arctan2(dx, -dy)) % 360.0
    off = BODY_DROP * rc
    rbody = BODY_K * rc
    rb = np.hypot(dx, dy - off)
    # --- the spun top ---------------------------------------------------------------------------------------------
    prof = np.array(_SPUN + _SPUN[:1], np.float32)
    idx = ang / 6.0
    i0 = np.floor(idx).astype(int) % 60
    fr = (idx - np.floor(idx))[..., None]
    fr = smooth(0.22, 0.78, fr)                           # keep the fans' edges crisp
    light = prof[i0] * (1.0 - fr) + prof[i0 + 1] * fr
    grey = light.mean(-1, keepdims=True)
    light = grey + (light - grey) * 0.62                  # the streaks stay blue, the fans go neutral
    light = 255.0 * (light / 255.0) ** 1.30 * 1.50        # more snap than the photo: the screen is small
    rings = max(9, int(round(cap_d / 2.0 / 2.4)))          # about one groove every 2.4 screen pixels
    pitch = rc / (rings + 0.35)
    ridge = 0.5 + 0.5 * np.cos(2.0 * math.pi * r / pitch)
    rng = np.random.default_rng(seed)
    jitter = rng.uniform(0.90, 1.10, rings + 3).astype(np.float32)[np.clip((r / pitch + 0.5).astype(int), 0, rings + 2)]
    cap = light * (0.76 + 0.40 * ridge ** 1.2)[..., None] * jitter[..., None]
    cap += (5.0 * ridge)[..., None] * np.array([1.0, 1.0, 1.12], np.float32)
    cap *= (1.06 - 0.10 * (r / rc))[..., None]             # a touch brighter toward the centre
    cap *= (1.0 - 0.75 * smooth(0.06 * rc, 0.0, r))[..., None]          # the lathe's centre dimple
    cap *= (1.0 - 0.55 * smooth(rc * 0.955, rc, r))[..., None]          # the top's edge rolls off
    # --- the black body -------------------------------------------------------------------------------------------
    edge = 0.085 * rc
    t = np.clip((rbody - rb) / edge, 0.0, 1.0)
    hm = edge * 1.5 * np.sqrt(1.0 - (1.0 - t) ** 2)
    e = env(hm)
    body = np.empty((big, big, 3), np.float32)
    gloss = np.clip(e - 150.0, 0, None) * 0.50 * (t < 1.0) + 3.0
    for i, k in enumerate((1.0, 1.02, 1.18)):
        body[..., i] = 9.0 * k + gloss * k
    # a thin dark gap between top and body, then composite
    a_cap = np.clip((rc - r) + 0.5, 0.0, 1.0)[..., None]
    gap = smooth(rc + 0.035 * rc, rc, r)[..., None]
    body *= (1.0 - 0.6 * gap)
    col = body * (1.0 - a_cap) + cap * a_cap
    a_body = np.clip((rbody - rb) + 0.5, 0.0, 1.0)
    im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    im.alpha_composite(soft_blob(big, c + 0.10 * rc, c + off + 0.20 * rc, rbody * 1.02, rbody * 1.02, 185, 0.13 * rc))
    im.alpha_composite(soft_blob(big, c, c + off + 0.03 * rc, rbody * 1.04, rbody * 1.04, 170, 0.045 * rc))
    im.alpha_composite(to_img(col, a_body))
    return down(im, side, side), side


def pointer_strip(cap_d, frames=127, sweep=300.0):
    """The film strip: only the white triangle near the rim of the spun top (the knob itself is in the page)."""
    size = cap_d
    big = size * SS
    c = big / 2.0
    rc = big / 2.0
    strip = Image.new("RGBA", (size, size * frames), (255, 255, 255, 0))
    for fi in range(frames):
        t = fi / (frames - 1)
        a = math.radians(-90 - sweep / 2 + sweep * t)
        ux, uy = math.cos(a), math.sin(a)
        px_, py_ = -uy, ux
        im = Image.new("RGBA", (big, big), (250, 250, 250, 0))
        tip = (c + ux * rc * 0.895, c + uy * rc * 0.895)
        b0 = (c + ux * rc * 0.60 + px_ * rc * 0.108, c + uy * rc * 0.60 + py_ * rc * 0.108)
        b1 = (c + ux * rc * 0.60 - px_ * rc * 0.108, c + uy * rc * 0.60 - py_ * rc * 0.108)
        sh = Image.new("RGBA", (big, big), (0, 0, 0, 0))
        ImageDraw.Draw(sh).polygon([(x + SS * 0.6, y + SS * 0.9) for x, y in (tip, b0, b1)], fill=(0, 0, 0, 120))
        im = Image.alpha_composite(sh.filter(ImageFilter.GaussianBlur(SS * 0.7)), Image.new("RGBA", (big, big), (0, 0, 0, 0)))
        d = ImageDraw.Draw(im)
        d.polygon([tip, b0, b1], fill=(250, 250, 250, 255))
        d.line([tip, b0, b1, tip], fill=(250, 250, 250, 255), width=SS // 2, joint="curve")
        strip.paste(down(im, size, size), (0, fi * size))
    return strip


# ------------------------------------------------------------------------------------------------------------------
# Footswitch, lamps, bolts
# ------------------------------------------------------------------------------------------------------------------
def chrome_rgb(lum):
    """Chrome: cool in the lights, a little warm and blue-black in the darks."""
    t = np.clip(lum / 255.0, 0, 1)[..., None]
    lo = np.array([16.0, 17.0, 24.0], np.float32)
    hi = np.array([255.0, 255.0, 255.0], np.float32)
    return lo + (hi - lo) * t ** 0.9


def stomp(size, pressed=False):
    """Footswitch from above: a chrome hex nut with chamfered corners, the round chrome collar standing out of it,
    a dark gap and the domed satin button. The nut's faces are very slightly crowned, so the mirror shows the studio
    (light, dark gap, light) instead of one flat grey."""
    big = size * SS
    c = big / 2.0
    k = big / 100.0                                   # the drawing is laid out on a 100-unit square
    xx, yy = grid(big, big)
    dx, dy = xx - c, yy - c + 1.5 * k
    r = np.hypot(dx, dy)
    apo = 38.5 * k
    dh = sdf_hex(dx, dy, apo, 21.0)
    # nut: a hex prism whose corners are cut by a cone, as on every machined nut
    nut_h = 16.0 * k
    side = np.clip(-dh * 3.4, 0.0, nut_h)
    cone = nut_h - np.clip(r - apo * 0.93, 0.0, None) * 0.55
    crown = -0.115 * (r * r) / apo
    hm = np.minimum(side, cone) + crown
    hm = np.where(dh < 0, hm, 0.0)
    # collar: a turned ring with a rounded lip
    r_col, lip = 32.0 * k, 4.6 * k
    col_h = nut_h + 13.0 * k
    tcol = np.clip((r_col - r) / lip, 0.0, 1.0)
    collar = nut_h + (col_h - nut_h) * np.sqrt(1.0 - (1.0 - tcol) ** 2) - 0.05 * (r * r) / r_col
    hm = np.where(r < r_col, np.maximum(hm, collar), hm)
    # the well round the button, then the button with a rounded edge and a low dome
    r_btn = (25.6 if not pressed else 25.1) * k
    gap_w = 1.3 * k
    well = col_h - 0.05 * r_col - np.clip((r_btn + gap_w + 2.6 * k - r), 0.0, None) * 1.5
    hm = np.where(r < r_btn + gap_w + 2.6 * k, np.minimum(hm, well), hm)
    in_gap = (r < r_btn + gap_w) & (r >= r_btn - 0.3 * k)
    btn_edge = 3.6 * k
    tb = np.clip((r_btn - r) / btn_edge, 0.0, 1.0)
    btn_top = col_h + (5.0 if not pressed else 2.5) * k
    btn = btn_top - btn_edge * (1.0 - np.sqrt(1.0 - (1.0 - tb) ** 2)) + 2.4 * k * (1.0 - (r / r_btn) ** 2)
    hm = np.where(r < r_btn, btn, hm)
    hm = blur_f(hm, SS * 0.4)
    lum = env(hm)
    col = chrome_rgb(lum)
    # the button is satin: its own light grey, softly shaded, with fine scratches and a breath of the chrome's reflection
    rng = np.random.default_rng(11)
    scr = blur_f(rng.random((big, big)).astype(np.float32) - 0.5, 1.1) * 3.0
    scr += np.repeat(blur_f(rng.random((big, 1)).astype(np.float32) - 0.5, 1.5), big, 1) * 0.5
    sh = diffuse(hm * 1.2, 0.60) * (1.0 if not pressed else 0.90)
    satin = np.array([232.0, 231.0, 226.0], np.float32)[None, None, :] * sh[..., None] * (1.0 + 0.09 * scr[..., None])
    satin = satin + 0.10 * (col - ENV_FLAT)
    wb = np.clip((r_btn - r) / (1.0 * k), 0.0, 1.0)[..., None]
    col = col * (1.0 - wb) + satin * wb
    col = np.where(in_gap[..., None], col * 0.10, col)
    # occlusion: where the collar stands on the nut, and the nut's own outline
    col *= (1.0 - 0.60 * smooth(r_col + 3.0 * k, r_col, r) * (r >= r_col))[..., None]
    col *= (1.0 - 0.45 * smooth(-1.6 * k, 0.0, dh) * (r >= r_col))[..., None]
    alpha = np.clip(0.5 - np.where(r < r_col, -1.0, dh), 0.0, 1.0)
    im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    sh_im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    rv = apo / math.cos(math.radians(30))
    hexpts = [(c + rv * math.cos(math.radians(21 + 30 + 60 * j)) + 2.2 * k,
               c - 1.5 * k + rv * math.sin(math.radians(21 + 30 + 60 * j)) + 4.0 * k) for j in range(6)]
    ImageDraw.Draw(sh_im).polygon(hexpts, fill=(0, 0, 0, 225))
    im.alpha_composite(sh_im.filter(ImageFilter.GaussianBlur(2.4 * k)))
    im.alpha_composite(to_img(col, alpha))
    return down(im, size, size)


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


def lamp_strip(size, frames):
    strip = Image.new("RGBA", (size, size * len(frames)), (0, 0, 0, 0))
    for fi, on in enumerate(frames):
        strip.paste(lamp(size, on), (0, fi * size))
    return strip


def lamp_row(w, h, text, on):
    """One of the small lamps with its printed legend (the sequencer type): touch anywhere on the row."""
    im = Image.new("RGBA", (w, h), (255, 255, 255, 0))
    ls = 20
    im.alpha_composite(lamp(ls, on, lens_d=10.5), (-1, (h - ls) // 2))
    big = Image.new("RGBA", (w * PS, h * PS), (255, 255, 255, 0))
    tracked(ImageDraw.Draw(big), (19.5 * PS, h * PS / 2), text, font(FONT_LABEL, 15 * PS), rgba(PRINT), track=0.4 * PS, anchor="lm")
    im.alpha_composite(down(big, w, h))
    return im


def lamp_key(w, h, text, on, note=None):
    """SYNC MPC on the side box: the pedal's big lamp with a printed legend beside it, and a small note under it
    (all in one touch area, so the Q-Link frame can enclose it cleanly)."""
    im = Image.new("RGBA", (w, h), (255, 255, 255, 0))
    ls = 46
    ox = (w - 144) // 2
    im.alpha_composite(lamp(ls, on, lens_d=21.0), (ox, 0))
    big = Image.new("RGBA", (w * PS, h * PS), (255, 255, 255, 0))
    d = ImageDraw.Draw(big)
    tracked(d, ((ox + ls + 4) * PS, ls * PS / 2), text, font(FONT_LABEL, 20 * PS), rgba(PRINT), track=1.2 * PS, anchor="lm")
    if note:
        tracked(d, (w * PS / 2, (ls + 14) * PS), note, font(FONT_LABEL, 15 * PS), rgba(PRINT_SOFT), track=0.5 * PS)
    im.alpha_composite(down(big, w, h))
    return im


def bolt_head(size):
    """A black-oxide socket-head bolt."""
    big = size * SS
    c = big / 2.0
    xx, yy = grid(big, big)
    dx, dy = xx - c, yy - c
    r = np.hypot(dx, dy)
    rh = big * 0.40
    t = np.clip((rh - r) / (rh * 0.32), 0, 1)
    hm = rh * 0.5 * np.sqrt(1.0 - (1.0 - t) ** 2)
    dh = sdf_hex(dx, dy, rh * 0.42, 15.0)
    hm = np.where(dh < 0, hm - rh * 0.5 * np.clip(-dh / (rh * 0.12), 0, 1), hm)
    lum = env(hm)
    col = chrome_rgb(lum * 0.62) * np.array([0.92, 0.94, 1.0], np.float32)
    col = np.where((dh < 0)[..., None], col * 0.45, col)
    im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    im.alpha_composite(soft_blob(big, c + SS * 0.6, c + SS * 1.0, rh * 1.05, rh * 1.05, 200, SS * 0.9))
    im.alpha_composite(to_img(col, np.clip((rh - r) + 0.5, 0, 1)))
    return down(im, size, size)


def bracket(w, h):
    """The joiner plate that bolts the side box to the pedal: blued steel, two socket bolts."""
    s = SS
    bw, bh = w * s, h * s
    xx, yy = grid(bw, bh)
    d = sdf_round_box(xx, yy, 2 * s, 2 * s, bw - 2 * s, bh - 4 * s, 4 * s)
    t = np.clip(-d / (2.2 * s), 0, 1)
    hm = 2.4 * s * np.sqrt(1.0 - (1.0 - t) ** 2)
    lum = env(hm)
    rng = np.random.default_rng(5)
    brush = np.repeat(rng.uniform(0.92, 1.08, (bh, 1)).astype(np.float32), bw, 1)
    col = chrome_rgb(lum * 0.42)[..., :] * brush[..., None] * np.array([0.90, 0.94, 1.08], np.float32)
    im = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    shd = np.clip(0.5 - (d - 1.0 * s), 0, 1)
    sh = to_img(np.zeros((bh, bw, 3), np.float32), shd * 0.8)
    im.alpha_composite(Image.new("RGBA", (bw, bh), (0, 0, 0, 0)))
    shim = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    shim.alpha_composite(sh, (0, 0))
    im.alpha_composite(shim.filter(ImageFilter.GaussianBlur(1.4 * s)).transform((bw, bh), Image.AFFINE, (1, 0, -1.0 * s, 0, 1, -2.0 * s)))
    im.alpha_composite(to_img(col, np.clip(0.5 - d, 0, 1)))
    im = down(im, w, h)
    b = bolt_head(14)
    im.alpha_composite(b, (5, (h - 2) // 2 - 7))
    im.alpha_composite(b, (w - 19, (h - 2) // 2 - 7))
    return im


def value_slot(w, h):
    """The window a live value sits in: a small recessed display let into the paint."""
    s = SS
    bw, bh = w * s, h * s
    xx, yy = grid(bw, bh)
    d = sdf_round_box(xx, yy, 0, 0, bw, bh, 5 * s)
    inside = np.clip(0.5 - d, 0, 1)
    depth = np.clip(-d / (3.0 * s), 0, 1)
    col = np.zeros((bh, bw, 3), np.float32)
    col += np.array([3.0, 3.0, 5.0], np.float32)
    v = yy / bh
    col += (10.0 * smooth(0.55, 1.0, v) * depth)[..., None] * np.array([1.0, 0.8, 0.55], np.float32)   # a faint amber floor glow
    # the cut edge: dark on the top and left (in shadow), a thin light line on the bottom and right
    hm = -3.0 * s * np.sqrt(1.0 - (1.0 - np.clip(-d / (1.6 * s), 0, 1)) ** 2)
    e = env(hm) - ENV_FLAT
    col += np.clip(e, 0, None)[..., None] * 0.36 * (depth < 0.6)[..., None]
    return down(to_img(col, inside), w, h)


# ------------------------------------------------------------------------------------------------------------------
# Print: everything silk-screened on the paint, drawn at 3x and reduced
# ------------------------------------------------------------------------------------------------------------------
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


def polar(cx, cy, r, a):
    """a: degrees clockwise from 12 o'clock."""
    t = math.radians(a)
    return cx + math.sin(t) * r, cy - math.cos(t) * r


def ang_of(cc):                  # knob angle for a CC value, clockwise from 12 o'clock
    return -150.0 + 300.0 * cc / 127.0


def tick(p, cx, cy, a, r0, r1, width=1.5, fill=PRINT):
    p.line([polar(cx, cy, r0, a), polar(cx, cy, r1, a)], width=width, fill=fill)


def play(p, x, y, s=4.6, fill=PRINT):
    """The little 'play' triangle of the stop legends, centred on (x, y)."""
    p.poly([(x - s * 0.9, y - s), (x + s * 0.95, y), (x - s * 0.9, y + s)], fill=fill)


def knob_axis(cy, cap_d):
    """The ticks are printed round the shaft, which sits a little below the centre of the top as we see it."""
    return cy + BODY_DROP * cap_d / 2.0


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


def wordmark_mask(cap, text="BITBRATZ"):
    """Our own chunky block letters, drawn from rounded slabs on a unit grid (cap height 1): square shoulders, small
    square counters, and a Z whose diagonal is a pixel staircase. Returns an 'L' mask at print scale and its width
    in screen pixels."""
    u = cap * PS * 2                    # drawn at twice print scale, reduced once
    s, wd, gap = 0.225, 0.78, 0.125      # stroke, letter width, letter gap (units of cap height)
    ro, ri = 0.13, 0.03
    adv = {"I": s * 1.08}
    total = sum(adv.get(ch, wd) for ch in text) + gap * (len(text) - 1)
    m = Image.new("L", (int(total * u) + 8, int(u) + 8), 0)
    d = ImageDraw.Draw(m)

    def rr(x0, y0, x1, y1, r, fill=255):
        d.rounded_rectangle([4 + x0 * u, 4 + y0 * u, 4 + x1 * u, 4 + y1 * u], radius=r * u, fill=fill)

    def pg(pts, fill=255):
        d.polygon([(4 + x * u, 4 + y * u) for x, y in pts], fill=fill)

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
            pg([(x + wd * 0.36, 0.60 - s * 0.6), (x + wd * 0.36 + s * 1.32, 0.60 - s * 0.6), (x + wd + 0.02, 1), (x + wd + 0.02 - s * 1.32, 1)])
        elif ch == "A":
            rr(x, 0, x + wd, 1.3, 0.22)
            d.rectangle([4 + (x - 0.05) * u, 4 + 1.0 * u, 4 + (x + wd + 0.05) * u, 8 + 1.4 * u], fill=0)
            rr(x + s, s, x + wd - s, 0.585 - s * 0.45, ri, 0)
            rr(x + s, 0.585 + s * 0.45, x + wd - s, 1.2, ri, 0)
        elif ch == "Z":
            rr(x, 0, x + wd, s, 0.035)
            rr(x, 1 - s, x + wd, 1, 0.035)
            hz = (1 - 2 * s) / 3.0
            bw = 0.36
            for k_, xr in enumerate((x + wd, x + wd / 2 + bw / 2, x + bw)):
                d.rectangle([4 + (xr - bw) * u, 4 + (s + k_ * hz) * u - 1, 4 + xr * u, 4 + (s + (k_ + 1) * hz) * u + 1], fill=255)
        x += adv.get(ch, wd) + gap
    m = m.resize((m.width // 2, m.height // 2), Image.LANCZOS)
    return m, total * cap


_GREASY = None


def greasy_alpha(w=None, h=None):
    """The Greasy.wtf logo (dripping Greasy script and the .wtf crate) as an L mask, w pixels wide or h tall. It comes
    from greasy_wtf.png beside this file, so the panel shows through the crate's lattice."""
    global _GREASY
    if _GREASY is None:
        _GREASY = Image.open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "greasy_wtf.png")).convert("L")
    if h is None:
        h = w * _GREASY.height / _GREASY.width
    h = max(1, int(round(h)))
    w = max(1, int(round(_GREASY.width * h / _GREASY.height)))
    return _GREASY.resize((w, h), Image.LANCZOS)


def greasy_mark(im, x, y, h, col, a=255, anchor="lt"):
    """Our mark, the Greasy.wtf logo, h pixels tall in one ink col, laid on im (RGB or RGBA). anchor is two letters,
    l/m/r then t/m/b, for the point x, y. Returns the box it took (x0, y0, w, h)."""
    m = greasy_alpha(h=h)
    w, h = m.size
    if a < 255:
        m = m.point(lambda v: v * a // 255)
    x0 = int(round(x - {"l": 0, "m": w / 2, "r": w}[anchor[0]]))
    y0 = int(round(y - {"t": 0, "m": h / 2, "b": h}[anchor[1]]))
    if im.mode == "RGBA":
        lay = Image.new("RGBA", (w, h), tuple(col[:3]) + (0,))
        lay.putalpha(m)
        im.alpha_composite(lay, (x0, y0))
    else:
        im.paste(tuple(col[:3]), (x0, y0, x0 + w, y0 + h), m)
    return x0, y0, w, h


def greasy_print(p, x, y, h, fill=PRINT, anchor="mm"):
    """Our Greasy.wtf logo printed on the face, h pixels tall, placed by anchor at x, y (print units)."""
    m = greasy_alpha(h=h * PS)
    x0 = x - {"l": 0, "m": m.width / 2, "r": m.width}[anchor[0]] / PS
    y0 = y - {"t": 0, "m": m.height / 2, "b": m.height}[anchor[1]] / PS
    p.paste_mask(m, (x0, y0), fill)


# ------------------------------------------------------------------------------------------------------------------
# The two printed faces
# ------------------------------------------------------------------------------------------------------------------
def face_print(p):
    name_sz, leg_sz = 18, 15
    # --- top row: a ring of eleven ticks, 12 o'clock a little longer and 3 o'clock longest, as printed on the pedal ---
    for cx, cap in ((ROW1_X[0], CAP_BIG), (ROW1_X[1], CAP_SMALL), (ROW1_X[2], CAP_BIG)):
        ay = knob_axis(ROW1_Y, cap)
        rb = cap / 2.0 * BODY_K
        for a in range(-150, 151, 30):
            r0, r1 = rb + 0.11 * cap / 2, rb + 0.34 * cap / 2
            if a == 0:
                r0, r1 = rb + 0.02 * cap / 2, rb + 0.30 * cap / 2
            elif a == 90:
                r0, r1 = rb + 0.03 * cap / 2, rb + 0.40 * cap / 2
            elif a == -90:
                r0, r1 = rb + 0.08 * cap / 2, rb + 0.30 * cap / 2
            tick(p, cx, ay, a, r0, r1)
    p.text((ROW1_X[0], NAME_Y["Sample Rate"]), "SAMPLE RATE", name_sz, track=1.6)
    p.text((ROW1_X[1], NAME_Y["Filter"]), "FILTER", name_sz, track=1.6)
    p.text((ROW1_X[2], NAME_Y["Bits"]), "BITS", name_sz, track=1.6)
    # --- STUTTER: off, three speed ranges (play, double, half), random --------------------------------------------------
    cap = CAP_SMALL
    rb = cap / 2.0 * BODY_K
    r0, r1, rt = rb + 4, rb + 12, rb + 17
    cx, cy = ROW2_X[0], knob_axis(ROW2_Y[0], cap)
    for a in (-150, -120, ang_of(45.5), ang_of(86.5), 120, 150):
        tick(p, cx, cy, a, r0, r1)
    x, y = polar(cx, cy, rt + 4, ang_of(23))
    play(p, x, y)
    x, y = polar(cx, cy, rt + 5, ang_of(66))
    play(p, x - 4.4, y)
    play(p, x + 4.4, y)
    x, y = polar(cx, cy, rt + 3, ang_of(106))
    p.text((x, y - 8), "1", 15, anchor="mm")
    p.line([(x - 5, y), (x + 5, y)], width=1.4)
    p.text((x, y + 9), "2", 15, anchor="mm")
    play(p, x + 13, y)
    x, y = polar(cx, cy, r1, -150)
    p.text((x - 5, y + 3), "OFF", leg_sz, track=0.6, anchor="rm")
    x, y = polar(cx, cy, r1, 150)
    p.text((x + 4, y + 3), "RANDOM", leg_sz, track=0.4, anchor="lm")
    p.text((ROW2_X[0], NAME_Y["Stutter"]), "STUTTER", name_sz, track=1.6)
    # --- SEQUENCER: off, 1, 2, 4, 8 passes, endless ---------------------------------------------------------------------
    cx, cy = ROW2_X[1], knob_axis(ROW2_Y[1], cap)
    for a in (-150, ang_of(3.5), ang_of(32.5), ang_of(59.5), ang_of(87.5), ang_of(115.5), 150):
        tick(p, cx, cy, a, r0, r1)
    for v, t in ((18, "1X"), (46, "2X"), (73.5, "4X"), (101.5, "8X")):
        a = ang_of(v)
        x, y = polar(cx, cy, rt - 3, a)
        tw = sum(p.d.textlength(ch, font=font(FONT_LABEL, leg_sz * PS)) for ch in t) / PS + 0.6
        if abs(a) < 60:
            y -= 5
        if a < 0:
            p.text((x, y), t, leg_sz, track=0.6, anchor="rm")
            play(p, x - tw - 8, y)
        else:
            play(p, x + 5, y)
            p.text((x + 13, y), t, leg_sz, track=0.6, anchor="lm")
    x, y = polar(cx, cy, r1, ang_of(1.5))
    p.text((x - 5, y + 2), "OFF", leg_sz, track=0.6, anchor="rm")
    x, y = polar(cx, cy, r1, ang_of(121.5))
    play(p, x + 9, y + 2)
    p.ring([x + 16, y - 2.5, x + 25, y + 6.5], width=1.7)
    p.ring([x + 23.6, y - 2.5, x + 32.6, y + 6.5], width=1.7)
    p.text((ROW2_X[1], NAME_Y["Sequencer"]), "SEQUENCER", name_sz, track=1.6)
    # --- SEQUENCER MULT: x1 .. x128 round the dial ----------------------------------------------------------------------
    cx, cy = ROW2_X[2], knob_axis(ROW2_Y[2], cap)
    mults = ((0, "1X"), (10, "2X"), (30, "4X"), (50, "8X"), (70, "16X"), (90, "32X"), (110, "64X"), (124, "128X"))
    for v, t in mults:
        a = ang_of(v)
        tick(p, cx, cy, a, r0, r1)
        x, y = polar(cx, cy, r1, a)
        if abs(a) < 35:
            p.text((x + (-8 if a < 0 else 10), y - 11), t, leg_sz, track=0.6, anchor="mm")
        elif a < 0:
            p.text((x - 5, y + (2 if a < -100 else 0)), t, leg_sz, track=0.6, anchor="rm")
        else:
            p.text((x + 5, y + (2 if a > 100 else 0)), t, leg_sz, track=0.6, anchor="lm")
    p.text((ROW2_X[2], NAME_Y["Seq Mult"]), "SEQUENCER MULT", name_sz, track=0.5)
    # --- the name block: chunky block letters, our pixel crate, the glyph line --------------------------------------
    # two stacked lines (BIT / BRATZ) that sit between Q-Link banks A and C with a clear margin
    cap_h = 32
    cx = WORD_CX
    m2, w2 = wordmark_mask(cap_h, "BRATZ")
    m1, w1 = wordmark_mask(cap_h, "BIT")
    xl = cx - w2 / 2
    p.paste_mask(m1, (xl - 4.0 / PS, WORD_Y - 4.0 / PS))
    p.paste_mask(m2, (xl - 4.0 / PS, WORD_Y + cap_h + 9 - 4.0 / PS))
    pixels(p, "crate", xl + w1 + 16, WORD_Y + 3, 2.4)
    icons = ("pacifier", "record", "skull", "heart", "bolt")
    gap = 9
    gx = cx - (len(icons) * 22 + (len(icons) - 1) * gap) / 2
    for n in icons:
        pixels(p, n, gx, WORD_Y + 2 * cap_h + 28, 2.0)
        gx += 22 + gap
    # --- lamp and footswitch captions, our mark ------------------------------------------------------------------------
    p.text((LAMP_L - 37, LAMP_Y), "HOLD", leg_sz + 1, track=0.8, anchor="rm")
    p.line([(LAMP_L - 33, LAMP_Y), (LAMP_L - 27, LAMP_Y)], width=1.6)
    p.arc([LAMP_L - 27, LAMP_Y - 21, LAMP_L + 15, LAMP_Y + 21], 138, 222, width=1.6)
    p.text((FS_L, FS_Y + 58), "TAP", name_sz, track=1.8)
    p.text((FS_R, FS_Y + 58), "BYPASS", name_sz, track=1.8)
    greasy_print(p, WORD_CX, FS_Y + 6, 40)


NAME_Y = {"Sample Rate": 170, "Filter": 153, "Bits": 170, "Stutter": 340, "Sequencer": 334, "Seq Mult": 340}
SLOT_GAP = 12                       # from the centre of a printed name to the top of its value window
WORD_CX, WORD_Y = 293, 384


def side_print(p, hidden):
    """The side box: the ALT layer's six steps (laid out as the face's knob grid) and our own controls."""
    hi = AMBER if hidden else PRINT
    # header
    pixels(p, "crate", B2X + 22, B2Y + 13, 2.0)
    p.text((B2X + 54, B2Y + 24), "ALT LAYER", 20, hi, track=1.6, anchor="lm")
    p.text((B2X + 166, B2Y + 25), "THE SIX STEPS", 15, PRINT_SOFT, track=1.0, anchor="lm")
    p.text((DIV_X - 44, B2Y + 25), "ON THE Q-LINKS" if hidden else "HIDDEN KEY", 15, hi if hidden else PRINT_SOFT, track=1.0, anchor="rm")
    p.line([(B2X + 22, B2Y + 35), (DIV_X - 20, B2Y + 35)], width=1.2, fill=PRINT_SOFT)
    under = (("SMPL RATE", "STUTTER"), ("FILTER", "SEQUENCER"), ("BITS", "SEQ MULT"))
    rb = CAP_SIDE / 2.0 * BODY_K
    for col in range(3):
        for row in range(2):
            cx, cy = STEP_X[col], STEP_Y[row]
            ay = knob_axis(cy, CAP_SIDE)
            for a in (-150, 0, 150):
                tick(p, cx, ay, a, rb + 4, rb + (12 if a else 10), fill=hi)
            p.text((cx, cy + 53), "STEP %d" % (col + 1 + 3 * row), 20, hi, track=1.3)
            p.text((cx, cy + SUB_DY), "UNDER " + under[col][row], 15, PRINT_SOFT, track=0.2)
    # what a step knob means
    x0, y0 = B2X + 24, 432
    p.line([(B2X + 22, y0 - 20), (DIV_X - 20, y0 - 20)], width=1.2, fill=PRINT_SOFT)
    lines = [("Each knob sets one step: 1 to 6, left to right, then down.", PRINT),
             ("Fully left = SKIPPED.   Fully right = MUTED.", PRINT),
             ("PITCH: -12 to +12 semitones, noon = no shift.", PRINT_SOFT),
             ("RATE / FILTER: 0 to 100 % of the face knob.", PRINT_SOFT),
             ("TYPE lamps: Pitch, Filter or Rate.   MULT: the step length.", PRINT_SOFT),
             ("SEQUENCER: 1, 2, 4 or 8 passes (a pick starts it), or loop.", PRINT_SOFT)]
    for i, (t, c) in enumerate(lines):
        p.text((x0, y0 + i * 25), t, 17, c, track=0.3, anchor="lm")
    p.text((x0, B2Y + B2H - 21), "CRATE-DUG FILTH  \u2022  MADE FOR MPC", 15, PRINT_SOFT, track=1.6, anchor="lm")
    gx = DIV_X - 22 - (3 * 22 + 2 * 12)
    for n in ("record", "skull", "heart"):
        pixels(p, n, gx, B2Y + B2H - 32, 2.0, PRINT_SOFT)
        gx += 34
    # OURS
    p.line([(DIV_X, B2Y + 18), (DIV_X, B2Y + B2H - 18)], width=1.2, fill=PRINT_SOFT)
    p.text((OURS_X, B2Y + 24), "OURS", 20, PRINT, track=5.0)
    p.line([(DIV_X + 20, B2Y + 35), (B2X + B2W - 22, B2Y + 35)], width=1.2, fill=PRINT_SOFT)
    for n, sub, cy in (("LEVEL", "WET TRIM", OURS_Y[0]), ("MIX", "100 % = DRY KILLED", OURS_Y[1]), ("TEMPO", "FREE / TAPPED", OURS_Y[2])):
        ay = knob_axis(cy, CAP_SIDE)
        for a in (-150, 0, 150):
            tick(p, OURS_X, ay, a, rb + 4, rb + (12 if a else 10))
        p.text((OURS_X, cy + 53), n, 20, PRINT, track=1.3)
        p.text((OURS_X, cy + SUB_DY), sub, 15, PRINT_SOFT, track=0.5)


SUB_DY = 100                        # side box: from a knob's centre to the small line under its value window


def draw_page(hidden):
    # the desk
    xx, yy = grid(W, HT)
    v = np.clip(np.hypot((xx - W * 0.45) / W, (yy - HT * 0.4) / HT) * 1.25, 0, 1)[..., None]
    desk = np.array(DESK_HI, np.float32) * (1 - v) + np.array(DESK_LO, np.float32) * v
    im = to_img(desk).convert("RGBA")
    # the side box first (the pedal's shadow falls on it), then the pedal, then the joiner plates
    place_box(im, gloss_box(B2W, B2H, 11, seed=23, horizon=0.60), B2X, B2Y, shadow=(4, 7, 7, 170))
    place_box(im, gloss_box(FW, FH, 12, seed=4), FX, FY)
    br = bracket(52, 30)
    for y in (70, 552):
        im.alpha_composite(br, (FX + FW - 18, y - 14))
    # print
    p = Print(W, HT)
    face_print(p)
    side_print(p, hidden)
    im.alpha_composite(p.flat())
    # hardware that never moves: knob bodies with their spun tops, value windows
    knobs = {}
    slot = value_slot(VAL_W, VAL_H)
    for wd in all_widgets():
        if wd["kind"] == "knob":
            cap = wd["size"]
            if cap not in knobs:
                knobs[cap] = spun_knob(cap)
            kim, side = knobs[cap]
            im.alpha_composite(kim, (wd["cx"] - side // 2, wd["cy"] - side // 2))
            im.alpha_composite(slot, (wd["cx"] - VAL_W // 2, wd["cy"] + cap // 2 + wd["pill"]))
    if True:
        # the ALT lamp of the side box: dark on PEDAL, lit on HIDDEN
        im.alpha_composite(lamp(30, hidden, lens_d=11.0), (DIV_X - 44, B2Y + 10))
    return im


# ------------------------------------------------------------------------------------------------------------------
# Layout table: every live control, shared by TUI.json and the previews
# ------------------------------------------------------------------------------------------------------------------
def knob_w(size, pw=VAL_W):
    return max(size, pw) + 24


def face_widgets():
    wg = []

    def knob(p, cx, cy, cap, strip, fl=0, fr=0):
        pill = NAME_Y[p] + SLOT_GAP - (cy + cap // 2)
        tp = int(cap * (BODY_K - 1) / 2 + 0.42 * cap / 2 + 3)
        wg.append(dict(kind="knob", param=p, cx=cx, cy=cy, size=cap, strip=strip, pill=pill, pw=VAL_W, vcol=VALUE,
                       tpad=tp, fl=fl, fr=fr))

    knob("Sample Rate", ROW1_X[0], ROW1_Y, CAP_BIG, "knob_big.png")
    knob("Filter", ROW1_X[1], ROW1_Y, CAP_SMALL, "knob_small.png")
    knob("Bits", ROW1_X[2], ROW1_Y, CAP_BIG, "knob_big.png")
    knob("Stutter", ROW2_X[0], ROW2_Y[0], CAP_SMALL, "knob_row2.png", fr=19)
    knob("Sequencer", ROW2_X[1], ROW2_Y[1], CAP_SMALL, "knob_row2.png", fl=14, fr=17)
    knob("Seq Mult", ROW2_X[2], ROW2_Y[2], CAP_SMALL, "knob_row2.png", fl=7, fr=12)
    # HOLD: the lamp button where the pedal's ALT (HOLD) lamp sits (the pedal's hold gesture is its own latching key here)
    wg.append(dict(kind="button", param="Hold", cx=LAMP_L, cy=LAMP_Y, size=56, on="lamp_on.png", off="lamp_off.png", fl=48))
    # type switch: the small lamps beside the right lamp (PITCH SEQ, FILTER SEQ as printed; RATE SEQ = the pedal's "both off")
    for k, (t, idx) in enumerate((("PITCH SEQ", 0), ("FILTER SEQ", 2), ("RATE SEQ", 1))):
        wg.append(dict(kind="legend", param="Seq Type", idx=idx, n=3, x=LAMP_R + 20, y=LAMP_Y - 39 + k * 26, w=94, h=26,
                       img="lr_%d" % idx, text=t))
    # the big right lamp is the bypass lamp, as on the pedal
    wg.append(dict(kind="led", param="Engage", cx=LAMP_R, cy=LAMP_Y, size=56, strip="led_amber.png", frames=2))
    wg.append(dict(kind="stomp", param="Tap", cx=FS_L, cy=FS_Y, size=FS, momentary=True, fb=18))
    wg.append(dict(kind="stomp", param="Engage", cx=FS_R, cy=FS_Y, size=FS, fb=18))
    return wg


def side_knob(p, cx, cy):
    return dict(kind="knob", param=p, cx=cx, cy=cy, size=CAP_SIDE, strip="knob_step.png" if p.startswith("Step") else "knob_ours.png",
                pill=53 + SLOT_GAP - CAP_SIDE // 2, pw=VAL_W, vcol=VALUE, tpad=18, bpad=24)


def steps_widgets():
    return [side_knob("Step %d" % (col + 1 + 3 * row), STEP_X[col], STEP_Y[row]) for col in range(3) for row in range(2)]


def ours_widgets():
    wg = [side_knob(p, OURS_X, cy) for p, cy in zip(("Level", "Mix", "Tempo"), OURS_Y)]
    wg.append(dict(kind="pill", param="Sync", idx=1, n=1, x=OURS_X - 92, y=522, w=184, h=70, img="pill_sync", text="SYNC MPC", note="FOLLOWS THE MPC TEMPO"))
    return wg


def all_widgets():
    return face_widgets() + steps_widgets() + ours_widgets()


# Q-Link banks per tab: which parameters stand in each column (top to bottom)
FACE_COLS = [["Sample Rate", "Stutter", "Hold", "Tap"], ["Filter", "Sequencer"], ["Bits", "Seq Mult", "Seq Type", "Engage"]]
STEP_COLS = [["Step 1", "Step 4"], ["Step 2", "Step 5"], ["Step 3", "Step 6"]]
OURS_COL = ["Level", "Mix", "Tempo", "Sync"]
QPAD = 4


def widget_box(wd):
    k = wd["kind"]
    if k == "knob":
        cw = knob_w(wd["size"], wd["pw"])
        tp, bp = wd.get("tpad", 0), wd.get("bpad", 0)
        return wd["cx"] - cw // 2, wd["cy"] - wd["size"] // 2 - tp, cw, wd["size"] + wd["pill"] + VAL_H + tp + bp
    if k in ("stomp", "button", "led"):
        s = wd["size"]
        return wd["cx"] - s // 2, wd["cy"] - s // 2, s, s
    return wd["x"], wd["y"], wd["w"], wd["h"]


def column_qrect(params):
    """One tall frame round a column's controls (and the legends printed beside or under them: 'fl' / 'fr' / 'fb' grow
    the frame only, not the touch area)."""
    boxes = []
    for wd in all_widgets():
        if wd["param"] in params and wd["kind"] != "led":
            x, y, w, h = widget_box(wd)
            boxes.append((x - wd.get("fl", 0), y, w + wd.get("fl", 0) + wd.get("fr", 0), h + wd.get("fb", 0)))
    l = min(b[0] for b in boxes) - QPAD
    t = min(b[1] for b in boxes) - QPAD
    if max(wd.get("fb", 0) for wd in all_widgets() if wd["param"] in params):
        t -= 8              # a label hangs under the last control: a little more air above keeps the gaps even
    r = max(b[0] + b[2] for b in boxes) + QPAD
    btm = max(b[1] + b[3] for b in boxes) + QPAD
    l, t, r, btm = max(l, 2), max(t, 2), min(r, W - 2), min(btm, HT - 2)
    return "%d %d %d %d" % (l, t, r - l, btm - t)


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


def knob_cell_def(strip, size, vcol, pill_dy, pw, tpad=0, bpad=0):
    """Knob + value readout. The cell is the knob plus a strip below it (the printed name is in the background)."""
    w = knob_w(size, pw)
    h = tpad + size + pill_dy + VAL_H + bpad
    kx = (w - size) // 2
    children = [focus_child(w, h),
                entry("knob", "Knob", knob_filmstrip_data(strip, 127), "%d %d %d %d" % (kx, tpad, size, size), "No", "Show", "Always"),
                entry("value", "Label", label("Value", argb(vcol), 20.0), "%d %d %d %d" % ((w - pw) // 2, tpad + size + pill_dy - 1, pw, VAL_H),
                      "No", "Show", "Always")]
    return component_definition(acts("knob overlay"), children, "00000000"), w, h


cell_defs_size = {}


def cell_name(wd):
    return "knob_%s_%d_%d_%d_%d_%d" % (wd["strip"].split(".")[0], wd["size"], wd["pill"], wd["pw"], wd.get("tpad", 0), wd.get("bpad", 0))


def build_tui(cell_defs):
    defs = list(cell_defs.items())
    bgc = "ff0c0c10"
    defs.append(("knob overlay", overlay_component("KnobOverlay", knob_overlay_data(False), bgc)))
    defs.append(("menu overlay", overlay_component("MenuOverlay", menu_overlay_data(), bgc)))

    def children_for(widgets):
        ch = []
        for wd in widgets:
            p = wd["param"]
            remap = [("Data", H(p))]
            k = wd["kind"]
            if k == "knob":
                name = cell_name(wd)
                cw, chh = cell_defs_size[name]
                ch.append(entry(p, name, obj(("version", 1), ("handleName", "Data")),
                                "%d %d %d %d" % (wd["cx"] - cw // 2, wd["cy"] - wd["size"] // 2 - wd.get("tpad", 0), cw, chh), "Yes", "Hide", "Always", remap=remap))
            elif k in ("legend", "pill"):
                bid, n = (wd["idx"], wd["n"]) if wd["n"] > 1 else (1, 1)
                ch.append(entry("%s %d" % (p, wd["idx"]), "Button", button_data(wd["img"] + "_on.png", wd["img"] + "_off.png", bid, n),
                                "%d %d %d %d" % (wd["x"], wd["y"], wd["w"], wd["h"]), "No", "Hide", "Always", remap=remap))
            elif k in ("stomp", "button"):
                s = wd["size"]
                if k == "stomp":
                    on, off = ("stomp_off.png", "stomp_off.png") if wd.get("momentary") else ("stomp_on.png", "stomp_off.png")
                else:
                    on, off = wd["on"], wd["off"]
                ch.append(entry(p, "Button", button_data(on, off, 1, 1),
                                "%d %d %d %d" % (wd["cx"] - s // 2, wd["cy"] - s // 2, s, s), "No", "Hide", "Always", remap=remap))
            elif k == "led":
                s = wd["size"]
                strip = obj(("version", 2), ("imageType", "FilmStrip"), ("colour", "0"), ("image", wd["strip"]),
                            ("numFrames", wd["frames"]), ("handleName", "Data"))
                ch.append(entry(p + " led", "Image", strip, "%d %d %d %d" % (wd["cx"] - s // 2, wd["cy"] - s // 2, s, s), "No", "Hide", "Always",
                                remap=remap))
        return ch

    tabs = []
    pedal_rects = [column_qrect(c) for c in FACE_COLS] + [column_qrect(OURS_COL)]
    hidden_rects = [column_qrect(c) for c in STEP_COLS] + [column_qrect(OURS_COL)]
    for name, fk, bg, rects in (("PEDAL", 0, "bg_pedal.png", pedal_rects), ("HIDDEN", 1, "bg_hidden.png", hidden_rects)):
        tabs.append(obj(("version", 1), ("tabName", name), ("fnKeyIndex", fk), ("fnKeySubIndex", 0),
                        ("componentDefinition", component_definition([], children_for(all_widgets()), "ff0c0c10", bg_image=bg)),
                        ("qlinkBoundsData", rects)))
    bdefs, bchildren, brects = bent_board.tui_page(bent_spec.SPEC, H)
    defs.extend(bdefs.items())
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
DEMO_TEXT = {"Level": "+0.0 dB", "Sample Rate": "12.2 kHz", "Stutter": "2x x3", "Filter": "4.2 kHz", "Sequencer": "4 pass", "Bits": "9.2 bit",
             "Seq Mult": "x4", "Step 1": "-5 st", "Step 2": "-8 st", "Step 3": "Skip", "Step 4": "+7 st", "Step 5": "+4 st",
             "Step 6": "Dry", "Mix": "100 %", "Tempo": "146 BPM"}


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


def render_preview(bg, widgets, assets, qrect=None):
    im = bg.copy()
    d = ImageDraw.Draw(im, "RGBA")
    vf = font(FONT_SEMI, 17)
    for wd in widgets:
        p, k = wd["param"], wd["kind"]
        if k == "knob":
            s = wd["size"]
            fi = int(round(norm_of(p) * 126))
            im.alpha_composite(frame(assets[wd["strip"]], fi, 127), (wd["cx"] - s // 2, wd["cy"] - s // 2))
            py_ = wd["cy"] - s // 2 + s + wd["pill"]
            tracked(d, (wd["cx"], py_ + VAL_H / 2), DEMO_TEXT.get(p, str(DEMO.get(p, ""))), vf, rgba(wd["vcol"]), track=0.5)
        elif k in ("legend", "pill"):
            if wd["n"] > 1:
                on = int(round(norm_of(p) * (wd["n"] - 1))) == wd["idx"]
            else:
                on = norm_of(p) >= 0.5
            im.alpha_composite(assets[wd["img"] + ("_on.png" if on else "_off.png")], (wd["x"], wd["y"]))
        elif k in ("stomp", "button"):
            s = wd["size"]
            on = norm_of(p) >= 0.5
            if k == "stomp":
                img = assets["stomp_on.png" if on and not wd.get("momentary") else "stomp_off.png"]
            else:
                img = assets[wd["on"] if on else wd["off"]]
            im.alpha_composite(img, (wd["cx"] - s // 2, wd["cy"] - s // 2))
        elif k == "led":
            s = wd["size"]
            im.alpha_composite(frame(assets[wd["strip"]], int(DEMO.get(p, 0)), wd["frames"]), (wd["cx"] - s // 2, wd["cy"] - s // 2))
    if qrect:
        for q in ([qrect] if isinstance(qrect, str) else qrect):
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

    big_strip, small_strip, side_strip = pointer_strip(CAP_BIG), pointer_strip(CAP_SMALL), pointer_strip(CAP_SIDE)
    save("knob_big.png", big_strip)
    save("knob_small.png", small_strip)
    save("knob_row2.png", small_strip)
    save("knob_step.png", side_strip)
    save("knob_ours.png", side_strip)
    save("stomp_off.png", stomp(FS))
    save("stomp_on.png", stomp(FS, pressed=True))
    save("led_amber.png", lamp_strip(56, [False, True]))
    save("lamp_on.png", lamp(56, True))
    save("lamp_off.png", lamp(56, False))
    for wd in face_widgets():
        if wd["kind"] == "legend":
            save(wd["img"] + "_on.png", lamp_row(wd["w"], wd["h"], wd["text"], True))
            save(wd["img"] + "_off.png", lamp_row(wd["w"], wd["h"], wd["text"], False))
    for wd in ours_widgets():
        if wd["kind"] == "pill":
            save(wd["img"] + "_on.png", lamp_key(wd["w"], wd["h"], wd["text"], True, wd.get("note")))
            save(wd["img"] + "_off.png", lamp_key(wd["w"], wd["h"], wd["text"], False, wd.get("note")))

    # Knob bodies and value windows are printed into the backgrounds (an Image widget under the value label was not
    # drawn on the MPC, and a baked knob may be as big as the real one: only the pointer is a film strip)
    bg_pedal, bg_hidden = draw_page(False), draw_page(True)
    for n, im in (("bg_pedal.png", bg_pedal), ("bg_hidden.png", bg_hidden)):
        im.convert("RGB").save(os.path.join(a.out, n), optimize=True)

    # BENT page: the circuit-bent board (tools/bent_board.py + tools/bent_spec.py)
    bg_bent = bent_board.render_page(bent_spec.SPEC)
    bg_bent.save(os.path.join(a.out, "bg_bent.png"), optimize=True)
    for n, im in bent_board.make_assets(bent_spec.SPEC).items():
        save(n, im)

    cell_defs = {}
    for wd in all_widgets():
        if wd["kind"] == "knob":
            name = cell_name(wd)
            if name not in cell_defs:
                cd, cw, chh = knob_cell_def(wd["strip"], wd["size"], wd["vcol"], wd["pill"], wd["pw"], wd.get("tpad", 0), wd.get("bpad", 0))
                cell_defs[name] = cd
                cell_defs_size[name] = (cw, chh)
    tui = build_tui(cell_defs)
    with open(os.path.join(a.out, "TUI.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(dump_json(tui) + "\n")
    with open(os.path.join(a.out, "Q-Links.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(dump_json(build_qlinks()) + "\n")

    if a.preview:
        os.makedirs(a.preview, exist_ok=True)
        pedal_rects = [column_qrect(c) for c in FACE_COLS] + [column_qrect(OURS_COL)]
        hidden_rects = [column_qrect(c) for c in STEP_COLS] + [column_qrect(OURS_COL)]
        render_preview(bg_pedal, all_widgets(), assets, pedal_rects).convert("RGB").save(os.path.join(a.preview, "Bitbratz - PEDAL.png"))
        render_preview(bg_hidden, all_widgets(), assets, hidden_rects).convert("RGB").save(os.path.join(a.preview, "Bitbratz - HIDDEN.png"))
        render_preview(bg_pedal, all_widgets(), assets, None).convert("RGB").save(os.path.join(a.preview, "Bitbratz - PEDAL (clean).png"))
        render_preview(bg_hidden, all_widgets(), assets, None).convert("RGB").save(os.path.join(a.preview, "Bitbratz - HIDDEN (clean).png"))
        bent_board.page_with_widgets(bg_bent, bent_spec.SPEC, assets, bent_spec.DEMO).convert("RGB").save(
            os.path.join(a.preview, "Bitbratz - BENT.png"))
    total = sum(os.path.getsize(os.path.join(a.out, n)) for n in os.listdir(a.out))
    print("make_skin: %d files, %.1f KB" % (len(os.listdir(a.out)), total / 1024))


if __name__ == "__main__":
    main()
