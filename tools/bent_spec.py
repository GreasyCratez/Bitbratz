"""bent_spec.py - Bitbratz's BENT page: the converter board after a circuit bender got to it (drawn by
tools/bent_board.py, the family's shared board; this file only says what is on Bitbratz's board).

The board: U1 the codec (ADC / DAC), U2 the stutter RAM, U3 the DSP, Y1 the sample-clock crystal, a supply trimmer and
the 9 V battery. The bends:
  BIT FLIP   a bodge wire tapped onto a data line               -> stray bits: crackle and crunch in the crushed signal
  ADDR SKIP  a jumper across two address pins                   -> the stutter playhead jumps between slices
  DRIFT      brass body contacts on the clock crystal           -> a finger on the crystal: the sample clock wanders
  STARVE     a trimmer in the supply line                       -> starved rails: fewer bits, sag, noise
  LEAK       a lead from the codec's output back to its input   -> each pass re-crushes the one before it
  HUM        two body contacts on the input                     -> mains hum
  RAM        three jumpers on the RAM's word size               -> 16 / 12 / 8 bit stutter memory
  BEND       the toggle that switches all of it in (down = the stock crusher)
Chartreuse solder mask, a pacifier in the copper (it gets chewed on and shaken), REV GC-45.

Q-Links in COLUMNS (the house direction): left column (bank 1) Bit Flip, Addr Skip, Drift, Starve; right column (bank 2)
Leak, Hum, RAM, BEND. The two-column layout is registered here at import (the Lost Hertz way), so bent_board.py stays
identical to MoodRing's master. The chartreuse mask and the pacifier are registered here too.
"""

import math

import bent_board as bb

# ---- Bitbratz's own mask and mascot (added to the shared board's tables at import)
bb.MASKS.setdefault("chartreuse", dict(sub=(48, 66, 10), pour=(148, 188, 38), hi=(168, 208, 58), hi2=(200, 236, 100),
                                        hatch=(196, 232, 96), panel=(22, 32, 6), line=(246, 252, 226),
                                        dim=(222, 238, 170), edge=(28, 40, 6), bevel=(176, 212, 68)))

_mascot_mask = bb.mascot_mask


def _pacifier_mask(kind, x, y, s=1.0):
    """A pacifier lying on its back: round-cornered shield with two vent holes, a ring handle, a bulb on the far side."""
    if kind != "pacifier":
        return _mascot_mask(kind, x, y, s)
    from PIL import Image, ImageDraw
    m = Image.new("L", (bb.W * bb.K, bb.H * bb.K), 0)
    d = ImageDraw.Draw(m)
    extras, dots = [], []

    def T(px, py):
        return (x + px * s, y + py * s)

    def ell(cx, cy, rx, ry, fill=255):
        ax, ay = T(cx, cy)
        bb._ell(d, ax, ay, rx * s, ry * s, fill)

    def poly(points, fill=255):
        d.polygon(bb.pts([T(*q) for q in points]), fill=fill)

    ell(120, 112, 112, 46)                                   # the shield: wide and flat
    ell(120, 112, 0, 0, 0)
    ell(70, 112, 20, 13, 0)                                  # two vent holes
    ell(170, 112, 20, 13, 0)
    poly([(104, 150), (136, 150), (130, 176), (110, 176)])   # the neck
    ell(120, 196, 32, 30)                                    # the nipple
    ell(120, 28, 44, 38)                                     # the ring handle, upright above the shield
    ell(120, 28, 28, 22, 0)
    poly([(100, 60), (140, 60), (132, 82), (108, 82)])       # its stem down into the shield
    extras.append((bb.bezier(T(52, 92), T(90, 80), T(150, 80), T(188, 92), 20), 1.6))   # a shine line on the rim
    return m, extras, dots


bb.mascot_mask = _pacifier_mask

# ---- the two-column layout (registered into the shared board at import) --------------------------------------
COL_X = (40, 962)                 # left / right column of panels
ROW_Y = (44, 186, 328, 470)       # the four panels of a column, top to bottom


def _slot_box(row, col):
    """row 0 = the left column (spec "top"), row 1 = the right column (spec "bottom"); col = place, top to bottom."""
    return COL_X[row], ROW_Y[col], bb.SLOT_W, bb.SLOT_H


def _qlink_rects():
    """One tall rectangle per Q-Link bank (each column of four panels)."""
    return ["%d %d %d %d" % (x - 6, ROW_Y[0] - 6, bb.SLOT_W + 12, ROW_Y[3] + bb.SLOT_H - ROW_Y[0] + 12) for x in COL_X]


bb.slot_box = _slot_box
bb.qlink_rects = _qlink_rects
bb.SLOT_X = list(COL_X)


def qlink_columns(spec):
    """The two Q-Link banks as columns, top to bottom (parameter names)."""
    return [[c["param"] for c in spec["top"]], [c["param"] for c in spec["bottom"]]]


LPAD = bb.SLOT_W + 14             # left column: gold pads at x = 332, 14 px under each panel
RPAD = -14                        # right column: gold pads at x = 948, 14 px over each panel


def lpad(k):
    return (COL_X[0] + LPAD, ROW_Y[k] + bb.SLOT_H + 14)


def rpad(k):
    return (COL_X[1] + RPAD, ROW_Y[k] - 14)


# ---- the parts -------------------------------------------------------------------------------------------------
U1 = (470, 112)          # codec
U2 = (790, 112)          # sample RAM
U3 = (790, 214)          # the DSP
Y1 = (480, 300)          # sample-clock crystal
TRIM = (440, 440)        # the supply trimmer (STARVE)
BATT = (770, 462)        # 9 V battery
CONTACTS = ((868, 330), (916, 330))   # body contacts (HUM)
JMP = (700, 330)         # the word-size jumpers (RAM)
CRYSTAL_CONTACTS = ((560, 292), (560, 330))


def parts(d, lyr):
    _ = lyr
    bb.dip(d, U1[0], U1[1], 8, 112, 58, ["CODEC", "ADC/DAC"], print_size=14)
    bb.silk_text(d, (U1[0] - 90, U1[1] + 20), "U1", 14)
    bb.dip(d, U2[0], U2[1], 16, 150, 58, ["SRAM", "1M x 16"], print_size=14)
    bb.silk_text(d, (U2[0] - 110, U2[1] + 20), "U2", 14)
    bb.dip(d, U3[0], U3[1], 8, 112, 58, ["DSP", "CHOPPER"], print_size=14)
    bb.silk_text(d, (U3[0] - 90, U3[1] + 20), "U3", 14)
    bb.crystal(d, Y1[0], Y1[1], "24.576")
    bb.silk_text(d, (Y1[0] - 10, Y1[1] - 32), "Y1", 13)
    bb.ceramic(d, Y1[0] + 50, Y1[1] - 6, 9, "22p")
    for c in CRYSTAL_CONTACTS:
        bb.body_contact(d, c[0], c[1], 10)
    bb.trimpot(d, TRIM[0], TRIM[1], 28, 60)
    bb.silk_text(d, (TRIM[0] - 12, TRIM[1] + 22), "RV1", 13)
    bb.battery_9v(d, BATT[0], BATT[1], 150, 84)
    bb.silk_text(d, (BATT[0] + 40, BATT[1] - 22), "BT1  9V", 14, bold=True)
    for c in CONTACTS:
        bb.body_contact(d, c[0], c[1])
    for k in range(3):
        bb.silk_rect(d, (JMP[0] - 30 + k * 34 - 12, JMP[1] - 10, JMP[0] - 30 + k * 34 + 12, JMP[1] + 10), r=3)
    bb.silk_text(d, (JMP[0] - 40, JMP[1] + 16), "JP1  16 12 8", 12)
    bb.film_box(d, 560, 520, 34, 18, "100n")
    bb.silk_text(d, (556, 544), "C7", 12)
    bb.resistor(d, 440, 520, 520)
    bb.silk_text(d, (470, 496), "R9", 13)
    bb.resistor(d, 380, 450, 300)


SPEC = dict(
    mask="chartreuse",
    title="BITBRATZ",
    rev="REV GC-45",
    mascot=("pacifier", 560, 236, 0.9),
    seed=45,
    top=[
        dict(kind="knob", param="Bit Flip", name="Bit Flip", pad_dx=LPAD, to=(U2[0] - 40, U2[1] - 40),
             path=bb.route_hv(lpad(0), (U2[0] - 40, U2[1] - 40))),
        dict(kind="knob", param="Addr Skip", name="Addr Skip", pad_dx=LPAD, to=(U2[0] + 40, U2[1] + 36),
             path=bb.route_hv(lpad(1), (U2[0] + 40, U2[1] + 36))),
        dict(kind="knob", param="Drift", name="Drift", pad_dx=LPAD, to=(Y1[0] - 30, Y1[1] + 12),
             path=bb.route_hv(lpad(2), (Y1[0] - 30, Y1[1] + 12))),
        dict(kind="knob", param="Starve", name="Starve", pad_dx=LPAD, to=(TRIM[0] + 14, TRIM[1] + 6),
             path=bb.route_hv(lpad(3), (TRIM[0] + 14, TRIM[1] + 6))),
    ],
    bottom=[
        dict(kind="knob", param="Leak", name="Leak", pad_dx=RPAD, to=(U3[0] + 66, U3[1]),
             path=bb.route_hv(rpad(0), (U3[0] + 66, U3[1]))),
        dict(kind="knob", param="Hum", name="Hum", pad_dx=RPAD, to=(CONTACTS[1][0], CONTACTS[1][1] - 12),
             path=bb.route_hv(rpad(1), (CONTACTS[1][0], CONTACTS[1][1] - 12))),
        dict(kind="seg", param="RAM", name="RAM", options=["16 bit", "12 bit", "8 bit"]),
        dict(kind="toggle", param="Bend", name="BEND"),
    ],
    traces=[
        [(U1[0] + 64, U1[1]), (U2[0] - 80, U2[1])],                              # codec -> RAM
        [(U2[0], U2[1] + 36), (U2[0], U3[1] - 36)],                              # RAM -> DSP
        [(U1[0], U1[1] + 36), (U1[0], 250), (Y1[0] + 30, Y1[1])],                # codec <- clock
        [(Y1[0] + 30, Y1[1] + 6), (U3[0] - 64, U3[1])],                          # clock -> DSP
        [(BATT[0] + 70, BATT[1]), (BATT[0] + 70, 400), (TRIM[0], 400), (TRIM[0], TRIM[1] - 14)],   # supply
    ],
    parts=parts,
    tape=[(520, 360, 70, 20, -8, 41)],
    wires=[
        ((U2[0] - 50, U2[1] - 34), (U2[0] - 70, U2[1] - 80), (U2[0] + 10, U2[1] - 80), (U2[0] + 20, U2[1] - 34), (240, 200, 40)),   # BIT FLIP tap
        ((U2[0] + 46, U2[1] + 30), (U2[0] + 80, U2[1] + 80), (U2[0] + 80, U2[1] + 10), (U2[0] + 56, U2[1] - 30), (60, 160, 236)),    # ADDR SKIP jumper
    ],
    leads=[((U3[0] + 70, U3[1] + 4), (U1[0] - 70, U1[1] - 14), -20, 160, (220, 40, 40), 50)],                 # LEAK: out -> in
    glue=[(TRIM[0] + 18, TRIM[1] + 8, 18, 12)],
    kapton=[(JMP[0] + 6, JMP[1] - 30, 56, 14, 8, 21)],
    sticker=(1190, 396),
    notes=[
        (404, 168, "suck on it", 19, -3),
        (610, 160, "jump a slice", 19, 3),
        (330, 340, "touch the xtal", 19, -4),
        (370, 488, "starve it", 19, 4),
        (860, 290, "lick here", 19, -3),
        (712, 372, "less bits", 19, 4),
        (560, 60, "chew the loop", 19, -3),
        (1130, 548, "flip it", 20, -5),
    ],
    arrows=[[(900, 560), (920, 552), (944, 540)]],
    skulls=[(1150, 120, 10)],
    stars=[(360, 250), (944, 500)],
    tag=(840, 395),
    legend=(360, 560),
)

PRODUCT = "Bitbratz"
TABS = ["PEDAL", "HIDDEN", "BENT"]
ACTIVE = 2
DEMO = {"Bit Flip": (0.4, "40 %"), "Addr Skip": (0.25, "25 %"), "Drift": (0.0, "Off"), "Starve": (0.35, "35 %"),
        "Leak": (0.5, "50 %"), "Hum": (0.15, "15 %"), "RAM": (1, ""), "Bend": (1, "")}
