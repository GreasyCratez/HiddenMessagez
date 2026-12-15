"""Hidden Messagez face geometry, shared by the painter (face_paint.py) and the 3D bake (render_pedal.py). No dependencies.

Face units: 360 wide x 620 tall, origin top left. Our own layout (the freak-lab unit of the 0.2 and 0.3 skins, now a 3D
box): the Greasy.wtf mark and the two-line wordmark, a black print panel with six knobs, the SYNC toggle, a vent and a
tag, a picture window with the planchette, a lamp and the ENGAGE footswitch.
Model space (Blender): inches, x to the right, y to the back (top of the pedal), z up, origin under the box's centre.
"""
FW, FH = 360, 620
PED_W = 2.90                         # inches across
PED_L = PED_W * FH / FW              # 4.99 long
PED_H = 1.40                         # box height
UNIT = PED_W / FW                    # inches per face unit

COLS = (70, 180, 290)
ROWS = (182, 274)
KNOB_R = 28                          # face units (the cap's widest radius)
# name -> (u, v); the first three (Size, Chaos, Mix) get magenta caps, the rest putty
KNOBS = {"Size": (COLS[0], ROWS[0]), "Chaos": (COLS[1], ROWS[0]), "Mix": (COLS[2], ROWS[0]),
         "Feedback": (COLS[0], ROWS[1]), "Tone": (COLS[1], ROWS[1]), "Smear": (COLS[2], ROWS[1])}
MAGENTA = ("Size", "Chaos", "Mix")
PANEL = (24, 136, 336, 342)          # the black print panel behind the knobs: x0, y0, x1, y1
TOGGLE = (COLS[0], 376)              # SYNC: up = SYNC, down = FREE
VENT = (COLS[1], 376)                # a printed vent
PLAQUE = (COLS[2], 372)              # a printed tag
WINDOW = (26, 411, 334, 477)         # the picture window: x0, y0, x1, y1
FS = (180, 557)                      # the footswitch
LED = (180, 494)                     # its lamp
LED_R = 6.8
WORD_BASE, WORD_XH = 106, 24          # wordmark baseline and cap height
JACK_V = 340                         # the side jacks, face units from the top


def model_xy(u, v):
    """Face units -> model x, y."""
    return (u - FW / 2.0) * UNIT, (FH / 2.0 - v) * UNIT
