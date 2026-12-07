"""bent_spec.py - Hidden Messagez's BENT page: what goes on the magenta board (drawn by tools/bent_board.py, the family's
shared board; this file only says what is on this plugin's board).

The board is a reverse buffer: U2 is the 2 second sample RAM, U1 the chaos DSP that picks every chunk's fate, U3 the
UP/DOWN address counter (counting down is how the RAM is played backwards), U4 the codec, Y1 the clock. An ouija
planchette sleeps in the copper. The bends:
  XTAL      a pot soldered across the crystal                      -> the play clock sags and wanders off
  ROT       a bodge wire across two data lines of the RAM            -> bit flips in the samples that are read
  ADDR XOR  alligator clips across the RAM address pins              -> the read jumps around in blocks
  STICK     two body contacts on the counter's clock pin             -> the head sticks and replays 40 ms
  GHOSTS    a trimmer on the second tap                              -> a half-speed ghost under every chunk
  HOWL      a bodge wire from the codec output back to its input     -> more feedback than the knob allows
  RAM       how many bits of each word are written (16 / 12 / 8)
  BEND      the toggle that switches all of it in (down = the stock effect, bit for bit)

Magenta solder mask, a planchette in the copper, REV GC-36. The mask and the mascot are registered here, not in
bent_board.py, so that file stays identical in every plugin.

Q-Links in COLUMNS (the house direction): left column (bank 1, spec "top") Xtal, Rot, Addr XOR, Stick; right column
(bank 2, spec "bottom") Ghosts, Howl, RAM, BEND. The two-column layout is registered into the shared board at import.
"""

import math

import bent_board as bb

bb.MASKS.setdefault("magenta", dict(sub=(46, 6, 40), pour=(162, 22, 132), hi=(188, 34, 156), hi2=(224, 68, 190),
                                    hatch=(216, 60, 182), panel=(30, 4, 26), line=(250, 214, 240), dim=(244, 196, 230),
                                    edge=(36, 2, 30), bevel=(196, 50, 164)))

_mascot_mask = bb.mascot_mask


def _planchette_mask(kind, x, y, s=1.0):
    """An ouija planchette: a teardrop with a round lens window and three felt feet."""
    if kind != "planchette":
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

    ell(130, 130, 96, 84)                                                 # the round end
    poly([(130, 4), (52, 98), (208, 98)])                                 # the pointer
    ell(130, 124, 40, 40, 0)                                              # the lens window
    ell(130, 124, 31, 31)                                                 # glass (kept as a disc of hatch)
    ell(130, 124, 18, 18, 0)
    for fx, fy in ((58, 168), (202, 168), (130, 18)):                     # felt feet
        ell(fx, fy, 9, 9, 0)
    ell(130, 124, 6, 6)
    # gold: the lens rim and a ring of dots, like the letters it spells with
    rim = [T(130 + math.cos(math.radians(a)) * 40, 124 + math.sin(math.radians(a)) * 40) for a in range(0, 361, 10)]
    extras.append((rim, 1.8))
    for k in range(9):
        a = math.radians(200 + k * 17.5)
        dots.append((T(130 + math.cos(a) * 128, 124 + math.sin(a) * 118)[0], T(130 + math.cos(a) * 128, 124 + math.sin(a) * 118)[1], 3.0 * s))
    return m, extras, dots


bb.mascot_mask = _planchette_mask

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
bb.SLOT_X = list(COL_X)           # the via stitching along the top and bottom edges skips these x ranges


def qlink_columns(spec):
    """The two Q-Link banks as columns, top to bottom (parameter names)."""
    return [[c["param"] for c in spec["top"]], [c["param"] for c in spec["bottom"]]]


LPAD = bb.SLOT_W + 14             # left column: x = 332
RPAD = -14                        # right column: x = 948


def lpad(k):
    return (COL_X[0] + LPAD, ROW_Y[k] + bb.SLOT_H + 14)


def rpad(k):
    return (COL_X[1] + RPAD, ROW_Y[k] - 14)


# ---- the parts -------------------------------------------------------------------------------------------------
U2 = (566, 104)          # sample RAM
U1 = (822, 104)          # chaos DSP
Y1 = (430, 262)          # crystal
U3 = (560, 392)          # up/down counter
U4 = (850, 322)          # codec
VR1 = (900, 232)         # ghost tap trimmer
HDR = ((650, 384), (696, 384))   # body contacts on the counter's clock pin


def parts(d, lyr):
    _ = lyr
    bb.dip(d, U2[0], U2[1], 28, 196, 56, ["62256", "SAMPLE RAM 2 SEC"], print_size=14)
    bb.silk_text(d, (U2[0] - 98, U2[1] - 72), "U2  D0-D7  A0-A14", 13)
    bb.dip(d, U1[0], U1[1], 40, 236, 62, ["REVERSE DSP", "CHAOS LOGIC"], print_size=15)
    bb.silk_text(d, (U1[0] - 118, U1[1] + 54), "U1  CHUNK  FATE", 13)
    bb.crystal(d, Y1[0], Y1[1], "24.576")
    bb.silk_text(d, (Y1[0] - 24, Y1[1] - 34), "Y1", 14)
    bb.ceramic(d, Y1[0] - 52, Y1[1] + 36, 10, "22p")
    bb.ceramic(d, Y1[0] + 52, Y1[1] + 36, 10, "22p")
    bb.dip(d, U3[0], U3[1], 16, 130, 40, ["UP/DOWN CNT"], print_size=13)
    bb.silk_text(d, (U3[0] - 62, U3[1] + 28), "U3  DOWN = BACKWARDS", 13)
    for x, y in HDR:
        bb.body_contact(d, x, y)
    bb.dip(d, U4[0], U4[1], 16, 130, 46, ["CODEC"], print_size=14)
    bb.silk_text(d, (U4[0] - 66, U4[1] + 34), "U4  IN  OUT", 13)
    bb.trimpot(d, VR1[0], VR1[1], 26, 30)
    bb.silk_text(d, (VR1[0] - 36, VR1[1] - 38), "VR1 TAP 2", 13)
    bb.resistor(d, 380, 470, 440)
    bb.silk_text(d, (400, 452), "R9", 13)
    bb.film_box(d, 700, 236, 46, 20, "100n")


def on_tape(d, lyr):
    _ = lyr
    for x in (426, 456):
        bb.leads(d, (x - 12, 500), (x + 12, 500), 2.4)
        bb.solder_joint(d, x - 12, 500, 4)
        bb.solder_joint(d, x + 12, 500, 4)


PRODUCT = "Hidden Messagez"
DEMO = {"Xtal": (0.3, "30 %"), "Rot": (0.45, "45 %"), "Addr XOR": (0.0, "Off"), "Stick": (0.25, "25 %"),
        "Ghosts": (0.5, "50 %"), "Howl": (0.2, "20 %"), "RAM": (1, ""), "Bend": (1, "")}

SPEC = dict(
    mask="magenta",
    title="HIDDEN MESSAGEZ",
    rev="REV GC-36",
    mascot=("planchette", 640, 410, 0.62),
    seed=36,
    top=[
        dict(kind="knob", param="Xtal", name="Xtal", pad_dx=LPAD, to=(Y1[0] - 32, Y1[1]),
             path=[lpad(0), (400, lpad(0)[1]), (416, lpad(0)[1] + 16), (416, 236)]),
        dict(kind="knob", param="Rot", name="Rot", pad_dx=LPAD, to=(U2[0] - 70, U2[1] + 30),
             path=[lpad(1), (430, lpad(1)[1]), (446, lpad(1)[1] - 16), (446, 170), (U2[0] - 70, U2[1] + 30)]),
        dict(kind="knob", param="Addr XOR", name="Addr XOR", pad_dx=LPAD, to=(U2[0] + 92, U2[1] + 30),
             path=[lpad(2), (372, lpad(2)[1]), (388, lpad(2)[1] - 16), (388, 200), (U2[0] + 92, 200), (U2[0] + 92, U2[1] + 30)]),
        dict(kind="knob", param="Stick", name="Stick", pad_dx=LPAD, to=HDR[0],
             path=[lpad(3), (612, lpad(3)[1]), (628, lpad(3)[1] - 16), (628, 384), HDR[0]]),
    ],
    bottom=[
        dict(kind="knob", param="Ghosts", name="Ghosts", pad_dx=RPAD, to=(VR1[0], VR1[1] - 13),
             path=[rpad(0), (930, rpad(0)[1]), (930, 190), (VR1[0] + 10, 190), (VR1[0], VR1[1] - 13)]),
        dict(kind="knob", param="Howl", name="Howl", pad_dx=RPAD, to=(U4[0] + 60, U4[1] + 22),
             path=[rpad(1), (932, rpad(1)[1]), (932, 300), (U4[0] + 60, 300), (U4[0] + 60, U4[1] + 22)]),
        dict(kind="seg", param="RAM", name="RAM", options=["16", "12", "8"]),
        dict(kind="toggle", param="Bend", name="BEND"),
    ],
    traces=[
        [(U2[0] + 108, U2[1] - 8), (U1[0] - 128, U1[1] - 8)],                  # RAM <-> DSP bus
        [(U2[0] + 108, U2[1] + 6), (U1[0] - 128, U1[1] + 6)],
        [(U2[0] + 108, U2[1] + 20), (U1[0] - 128, U1[1] + 20)],
        [(Y1[0] + 30, Y1[1]), (480, Y1[1]), (500, 240), (500, 150)],            # crystal -> DSP clock
        [(U1[0] + 60, U1[1] + 38), (U1[0] + 60, 250), (U4[0] + 40, 280), (U4[0] + 40, U4[1] - 24)],   # DSP -> codec
        [(U3[0] + 70, U3[1] - 8), (780, U3[1] - 8), (800, 340), (U4[0] - 40, U4[1])],                 # counter -> codec
    ],
    parts=parts,
    tape=[(450, 500, 80, 30, 0.6, 31)],
    on_tape=on_tape,
    wires=[
        ((U2[0] - 40, U2[1] + 36), (U2[0] - 36, 176), (U2[0] - 4, 176), (U2[0] - 4, U2[1] + 36), (240, 200, 40)),   # ROT: D3 -> D4
        ((HDR[1][0], HDR[1][1] - 10), (704, 360), (690, 340), (U3[0] + 40, U3[1] - 24), (236, 236, 236)),            # contacts -> clock
        ((U4[0] + 60, U4[1] - 24), (U4[0] + 100, 270), (U4[0] + 100, 380), (U4[0] - 50, U4[1] + 24), (60, 160, 236)),  # HOWL
    ],
    leads=[((U2[0] - 20, U2[1] + 64), (U2[0] + 60, U2[1] + 64), 90, 90, (220, 40, 40), 50)],     # ADDR XOR clips
    glue=[(Y1[0] + 40, Y1[1] - 28, 16, 11)],
    kapton=[(U3[0] + 20, U3[1] - 50, 36, 14, -10, 21)],
    sticker=(820, 470),
    notes=[
        (350, 296, "lick the crystal", 18, -3),
        (344, 20, "flip a bit", 19, -2),
        (600, 184, "swap the pins", 19, 3),
        (640, 440, "stuck head", 19, -3),
        (790, 202, "ghost tap", 19, 3),
        (862, 396, "howl-round", 19, -4),
        (880, 556, "kill it", 20, -5),
    ],
    arrows=[[(844, 540), (900, 520), (946, 500)]],
    skulls=[(400, 524, 9)],
    stars=[(370, 350), (940, 420)],
    tag=(360, 560),
    legend=(350, 590),
)
