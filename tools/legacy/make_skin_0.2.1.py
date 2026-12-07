#!/usr/bin/env python3
"""Hidden Messagez skin (0.2.1, gothic Y2K futurism): the Freakshow wave's shared kit (tools/fs_y2k.py) fed this plugin's SPEC.

PEDAL  the pedal upright on the left (black-magenta translucent plastic, blue chrome rim, three lancet strips), the OUTBOARD window
       on the right (the planchette on its CRT). Q-Link columns, top to bottom:
         A  SIZE, CHAOS, SYNC (2-way lever), ENGAGE (footswitch)
         B  MIX, FEEDBACK
         C  TONE, SMEAR, CHAOS MODE (footswitch)
         D  REVERSE, JUMP, LEVEL                  (outboard window)
BENT   the circuit-bent board (tools/bent_board.py + tools/bent_spec.py), unchanged.

The 0.2.0 skin script is kept in tools/legacy/ for reference.
Usage:  make_skin.py <build/params.json> <out skins dir> [--preview <dir>]
"""
import fs_y2k

SPEC = dict(
    product="Hidden Messagez",
    params=["Level", "Size", "Chaos", "Mix", "Feedback", "Tone", "Smear", "Reverse", "Jump", "Chaos Mode", "Sync",
            "Xtal", "Rot", "Addr XOR", "Stick", "Ghosts", "Howl", "RAM", "Bend", "Engage"],
    choices={"RAM": ["16", "12", "8"]},
    bools=["Chaos Mode", "Sync", "Bend", "Engage"],
    paint=(64, 8, 50),                  # black magenta
    accent=(255, 54, 196),              # magenta
    mascot="planchette",
    wordmark="Hidden Messagez",
    word_w=470,
    tagline="PLAYED BACKWARDS",
    rev="GC-36",
    face=[dict(knobs=["Size", "Chaos"], toggle="Sync", foot="Engage"),
          dict(knobs=["Mix", "Feedback"]),
          dict(knobs=["Tone", "Smear"], foot="Chaos Mode")],
    legends={"Sync": ["FREE", "SYNC"]},
    labels={"Engage": "ENGAGE", "Chaos Mode": "CHAOS"},
    outboard=dict(title="SPIRITBOARD.EXE",
                  display=dict(kind="art", caption="> !SDRAWKCAB TI YALP"),
                  columns=[dict(label="SPIRITS", items=["Reverse", "Jump", "Level"])]),
    status_l="GC-36 // CRATE-DUG FILTH",
    demo={"Engage": 1, "Chaos Mode": 0, "Sync": 0},
)

if __name__ == "__main__":
    fs_y2k.run(SPEC)
