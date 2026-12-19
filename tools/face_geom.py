"""Bitbratz face geometry, shared by the painter (face_paint.py), the 3D bake (render_pedal.py) and the skin. No
dependencies.

Positions were measured on the straight-on reference photo (briefs/Bitbratz-ref, never shipped) in its own pixels and
are turned into face units here: one face unit = 4 photo pixels, origin at the box's top left corner. The face is
440 x 482 units. Model space (Blender): inches, x to the right, y to the back (top of the pedal), z up, origin under
the box's centre.
"""
FW, FH = 440, 482
PED_W = 5.5                          # inches across (drawn larger than life, at the desk's and lights' scale)
PED_L = PED_W * FH / FW
UNIT = PED_W / FW                    # inches per face unit
PED_H = 1.45                         # the die-cast box's height


def u(x):
    """photo x -> face units"""
    return (x - 8) / 4.0


def v(y):
    """photo y -> face units"""
    return (y - 8) / 4.0


def model_xy(a, b):
    """Face units -> model x, y."""
    return (a - FW / 2.0) * UNIT, (FH / 2.0 - b) * UNIT


# knobs: centre (face units), body radius, spun-cap radius
_BIG, _SMALL = (166 / 4.0, 149 / 4.0), (118 / 4.0, 105 / 4.0)
KNOBS = {
    "Sample Rate": (u(343), v(322)) + _BIG,
    "Filter": (u(890), v(322)) + _SMALL,
    "Bits": (u(1437), v(322)) + _BIG,
    "Stutter": (u(386), v(800)) + _SMALL,
    "Sequencer": (u(887), v(766)) + _SMALL,
    "Seq Mult": (u(1388), v(800)) + _SMALL,
}
KNOB_H = 0.46                        # inches, the knob's height on the face

# lamps: centre, lens radius
HOLD_LAMP = (u(361), v(1332), 46 / 4.0)
ENGAGE_LAMP = (u(1414), v(1337), 46 / 4.0)
SEQ_LAMPS = [(u(1450), v(1234), 21 / 4.0), (u(1500), v(1312), 21 / 4.0), (u(1500), v(1400), 21 / 4.0)]   # Pitch, Filter, Rate
SEQ_PARAM_VALUE = [0, 2, 1]          # lamp row -> Seq Type choice (Pitch, Rate, Filter)

FOOT = {"Tap": (u(362), v(1606)), "Engage": (u(1425), v(1610))}
FOOT_R = 130 / 4.0                   # hex nut, centre to corner
COLLAR_R = 100 / 4.0
BUTTON_R = 72 / 4.0

WORD_C = u(888)                      # centre of the name block
WORD_Y = v(1078)                     # top of BIT
WORD_CAP = 34.0
MARK_C = (u(886), v(1730))           # the Greasy.wtf mark, where the maker's logo sits
MARK_W = 124.0
