#!/usr/bin/env python3
"""Hidden Messagez skin (0.3.0, freak lab hardware): the Freakshow wave's shared kit (tools/fs_lab.py + tools/fs_art.py)
and its BENT page kit (tools/fs_bent.py), fed this plugin's SPEC.

PEDAL  the main unit on the left (putty-grey box, black panel printed in magenta, the talking board in the picture window),
       the side module on the right (the board on its monitor, bar faders, ectoplasm with eyes dripping out).
       Q-Link columns, top to bottom:
         A  SIZE (hero dial), CHAOS, SYNC (2-way slide switch), ENGAGE (key)
         B  MIX, FEEDBACK
         C  TONE, SMEAR, CHAOS (key)
         D  REVERSE, JUMP, LEVEL (side module, bar faders)
BENT   the mod bay (tools/fs_bent.py): the lid off, six bend knobs with label-maker notes, and the patch module.
       Q-Link columns, top to bottom:
         A  XTAL, ROT, ADDR XOR
         B  STICK, GHOSTS, HOWL
         C  RAM (3-way slide switch), PATCH (the cable: NORM / PING / RING), BEND (the master, bottom right)

Older skin scripts are kept in tools/legacy/ for reference.
Usage:  make_skin.py <build/params.json> <out skins dir> [--preview <dir>] [--screenshot <png>]
"""
import fs_lab

SPEC = dict(
    product="Hidden Messagez",
    params=["Level", "Size", "Chaos", "Mix", "Feedback", "Tone", "Smear", "Reverse", "Jump", "Chaos Mode", "Sync",
            "Xtal", "Rot", "Addr XOR", "Stick", "Ghosts", "Howl", "RAM", "Bend", "Engage", "Patch"],
    choices={"RAM": ["16", "12", "8"], "Patch": ["Norm", "Ping", "Ring"]},
    bools=["Chaos Mode", "Sync", "Bend", "Engage"],
    theme=dict(body=(198, 196, 188), bezel=(26, 22, 30), panel=(28, 22, 32), ink_panel=(244, 64, 184), module=(40, 34, 46),
               hood=(18, 16, 22), lcd=(244, 64, 184), streaks=[(244, 64, 184), (240, 236, 255)], lamp=(244, 64, 184),
               lamps={"Chaos Mode": (255, 220, 90)}, icons="eyes",
               knobs=[((206, 204, 196), (244, 64, 184)), ((206, 204, 196), (244, 64, 184)), ((206, 204, 196), (244, 64, 184))],
               hero=((244, 64, 184), (206, 204, 196)), crt=(255, 170, 230),
               creature=("eyedrips", [(232, 222, 244), (244, 64, 184)])),
    mascot="planchette",
    wordmark="Hidden Messagez",
    tagline="PLAYED BACKWARDS",
    bent=dict(
        rev="GC-36",
        cols=[["Xtal", "Rot", "Addr XOR"], ["Stick", "Ghosts", "Howl"]],
        notes={"Xtal": "LICK THE CRYSTAL", "Rot": "FLIP A BIT", "Addr XOR": "SWAP THE PINS", "Stick": "STUCK HEAD", "Ghosts": "GHOST TAP", "Howl": "HOWL-ROUND"},
        switch=dict(param="RAM", options=["16", "12", "8"], note="FEWER BITS"),
        patch=dict(param="Patch", options=["NORM", "PING", "RING"], jacks=[("L", "R"), ("IN", "VCA")], note="CROSS THE WIRES",
                   screens=[
                       dict(chain=["IN", "RAM", "REV", "TONE", "OUT"], arcs=[("TONE", "RAM", "FB")], text=["STOCK", "WIRING"]),
                       dict(chain=["IN", "RAM", "REV", "TONE", "OUT"], arcs=[("TONE", "RAM", "L/R", "hot")], text=["FEEDBACK", "CROSSES", "L <-> R", "(NEEDS", "FEEDBACK)"]),
                       dict(chain=["IN", "RAM", "REV", "TONE", "VCA*", "OUT"], arcs=[("TONE", "RAM", ""), ("IN", "VCA", "IN", "hot")], text=["YOUR", "PLAYING", "RING-MODS", "THE WET"])]),
        bend="Bend", bend_note="SAY IT BACKWARDS", tank="IT LISTENS"),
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
    fs_lab.run(SPEC)
