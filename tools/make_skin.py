#!/usr/bin/env python3
"""Hidden Messagez skin: writes Plugin Skins (TUI.json, Q-Links.json, every PNG) from code, plus screen previews.

0.4.0: the PEDAL page is a 3D object (handbook references/pedal-3d-process.md, the route of Junkz, Howlz and Hidden Messagez).
tools/chassis/pedal.png is a path-traced colour plate of our own model (tools/render_pedal.py, Blender; the print is
tools/face_paint.py): the freak-lab unit as a putty-grey enamel box under a black and magenta screen print, six tall black
knobs (magenta caps on SIZE / CHAOS / MIX, putty caps on the rest), the SYNC toggle, a picture window with the
planchette, a lamp, the ENGAGE footswitch and the Greasy.wtf mark. The plate and its anchors.json are checked in, so this
script needs only Pillow and numpy. Live on the pedal: the six knob pointers (film strips drawn in the plate's
perspective from the anchors), the SYNC toggle (two rendered positions), the lamp and the footswitch.

The CONTROL DECK on the right holds the Q-Link columns, as before and in the same order (Q-Links.json is byte-identical
to 0.3.1): A Size / Chaos / Sync / Engage, B Mix / Feedback, C Tone / Smear / Chaos Mode, D Reverse / Jump / Level, and a
card saying what each does. BENT (fnKey 1) is the mod bay of tools/fs_bent.py (with fs_lab.py and fs_art.py), untouched.
The old PEDAL page of 0.3.1 is kept as tools/legacy/make_skin_0.3.1.py.

0.4.1: the PEDAL page lies on the butcher-block desk (tools/chassis/desk.png, tools/desk_wood.py) with wood showing
round the deck; the pedal is at 95 %. BENT is untouched.

No maker name, logo, product name or copied artwork anywhere.

Usage:  make_skin.py <build/params.json> <out skins dir> [--preview <dir>] [--screenshot <png>]
"""

import argparse
import json
import math
import os
import shutil
import sys

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.environ.get("MPC_SDK") or os.path.join(HERE, "..", "..", ".."), "tools"))
from gen_ui import (Obj, obj, dump_json, entry, component_definition, action, knob_filmstrip_data,  # noqa: E402
                    button_data, knob_overlay_data, menu_overlay_data, overlay_component)
import gc_mark  # noqa: E402
import fs_lab   # noqa: E402  the shared kit: the BENT page, the Q-Link map, the preview values
import fs_bent  # noqa: E402

FONT_SEMI = os.path.join(HERE, "fonts", "BarlowSemiCondensed-SemiBold.ttf")
FONT_MED = os.path.join(HERE, "fonts", "BarlowSemiCondensed-Medium.ttf")
FONT_ARCHIVO = os.path.join(HERE, "fonts", "ArchivoBlack-Regular.ttf")
FONT_NAME = "Titillium Web"

# ------------------------------------------------------------------------------------------------------------------
# The plugin: a mirror of src/ parameters (checked against build/params.json), and the BENT page's SPEC
# ------------------------------------------------------------------------------------------------------------------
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
    mascot="planchette",
    wordmark="Hidden Messagez",
    tagline="PLAYED BACKWARDS",
    rev="GC-36",
    demo={"Engage": 1, "Chaos Mode": 0, "Sync": 0},
)

PARAMS = SPEC["params"]
P = {n: i for i, n in enumerate(PARAMS)}
CHOICES = dict(SPEC["choices"])
BOOLS = SPEC["bools"]


def H(name):
    return "Parameter %d" % P[name]


def font(path, size):
    return ImageFont.truetype(path, int(round(size)))


# ------------------------------------------------------------------------------------------------------------------
# Palette: the pedal's own (blush enamel, cream and plum print), the deck a plum felt slipmat
# ------------------------------------------------------------------------------------------------------------------
W, HT = 1280, 628
SS = 4
PS = 3
INK = (28, 22, 32)                        # card ink
CREAM = (244, 242, 234)
CREAM_DIM = (176, 168, 182)
PINK = (244, 64, 184)
PLUM_LINE = (150, 28, 112)
SKY = (255, 220, 90)
VALUE = (246, 240, 244)
SLEEVE = (214, 212, 204)                  # the notes card: putty paper
KNOB_BASE, KNOB_LIT = (30, 26, 32), (116, 108, 120)
MAG_BASE, MAG_LIT = (176, 30, 134), (255, 150, 226)
PUTTY_BASE, PUTTY_LIT = (150, 148, 140), (244, 242, 234)
LAMP = {"Engage": (244, 64, 184), "Chaos Mode": (255, 220, 90)}

CHASSIS = os.path.join(HERE, "chassis")
with open(os.path.join(CHASSIS, "anchors.json"), encoding="utf-8") as _f:
    ANCH = json.load(_f)
FACE_S = 76                               # a face knob's film strip cell (pointer only)
FACE_UP = 31                              # the cap's centre is this far below the cell's top

MARGIN = 26                               # wood showing round the deck
GAP = 22                                  # wood between the pedal and the deck


def _pedal_right():
    """The pedal's right-most solid pixel on the screen (its side jack), read off the plate."""
    a = np.asarray(Image.open(os.path.join(CHASSIS, "pedal.png")).convert("RGBA"))[..., 3]
    return int(np.where((a > 200).any(axis=0))[0].max())


# The deck: right of the pedal, on the desk. Four columns of up to four rows (the Q-Link columns of 0.3.2, unchanged).
PX, PY = _pedal_right() + GAP, MARGIN
PW, PH = W - MARGIN - PX, HT - 2 * MARGIN
QPAD = 6
CELL_W = 150
VAL_W, VAL_H = 132, 24
PCOL_X0, PCOL_PITCH = PX + 46, 160
ROWS_Y, CELL_H, DECK_KNOB = tuple(MARGIN + 78 + 118 * i for i in range(4)), 112, 56
NAME_Y, VAL_Y = 72, 86
NOTES = (PX + PW - 194, PY + 36, 184, PH - 52)  # the card right of the columns



def rgba(rgb, a=255):
    return tuple(rgb) + (a,)


def argb(rgb, a=255):
    return "%02x%02x%02x%02x" % (a, rgb[0], rgb[1], rgb[2])


def mix(c1, c2, t):
    return tuple(int(round(c1[i] + (c2[i] - c1[i]) * t)) for i in range(3))


def tracked(d, xy, text, fnt, fill, track=1.5, anchor="mm"):
    """Text with letter spacing. anchor 'mm' = centred on xy."""
    widths = [d.textlength(ch, font=fnt) for ch in text]
    total = sum(widths) + track * (len(text) - 1)
    x = xy[0] - total / 2 if anchor[0] == "m" else (xy[0] - total if anchor[0] == "r" else xy[0])
    asc, desc = fnt.getmetrics()
    y = xy[1] - (asc + desc) / 2 + desc * 0.35 if anchor[1] == "m" else xy[1]
    for ch, w_ in zip(text, widths):
        d.text((x, y), ch, font=fnt, fill=fill)
        x += w_ + track
    return total


def downsample(im, w, h):
    return im.resize((w, h), Image.LANCZOS)


def glaze(im, shape, box_or_pts, fill, width=0):
    """Composite a translucent ellipse / line / polygon over an RGBA image; returns the new image."""
    ov = Image.new("RGBA", im.size, (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    if shape == "ellipse":
        od.ellipse(box_or_pts, fill=fill)
    elif shape == "line":
        od.line(box_or_pts, fill=fill, width=width)
    else:
        od.polygon(box_or_pts, fill=fill)
    return Image.alpha_composite(im, ov)


def hex_points(cx, cy, r, rot=0.0):
    return [(cx + r * math.cos(math.radians(60 * k + rot)), cy + r * math.sin(math.radians(60 * k + rot))) for k in range(6)]


def metal(big, cx, cy, r, base=168, amp=70, lobes=2, rot=-35.0, spin=True, seed=1, tint=(1.0, 1.0, 1.02)):
    """Polished or spun metal disc (RGBA, big x big): brightness swings round the angle (the room reflected in it),
    a lit top-left, fine concentric spin lines."""
    yy, xx = np.mgrid[0:big, 0:big].astype(np.float32)
    dx, dy = xx - cx, yy - cy
    rr = np.sqrt(dx * dx + dy * dy)
    ang = np.arctan2(dy, dx)
    b = base + amp * np.cos(lobes * (ang - math.radians(rot)))
    b += 22 * np.cos(ang - math.radians(-135))                         # top-left light
    if spin:
        rng = np.random.default_rng(seed)
        rings = rng.normal(0, 1, 4096).astype(np.float32)
        idx = np.clip((rr / max(r, 1) * 4000).astype(np.int32), 0, 4095)
        b += 7 * rings[idx]
    b = np.clip(b, 0, 255)
    rgb = np.stack([b * tint[0], b * tint[1], b * tint[2]], -1)
    a = np.clip((r - rr) * 1.5, 0, 1) * 255
    arr = np.concatenate([np.clip(rgb, 0, 255), a[..., None]], -1).astype(np.uint8)
    return Image.fromarray(arr, "RGBA")


def knob_strip(size, base, lit, frames=127, sweep=300.0, pointer=(252, 252, 250)):
    """The pedal's anodised-aluminium knob from above, lit from the top left: a knurled skirt (a fine diamond knurl with
    bright ticks on the lit side), a bevel, a smooth spun top with a concentric sheen and a white line pointer from the
    centre across the rim (the pointer's colour is a parameter: dark on the cream knobs, cream on the dark ones). Height map style: every pixel gets a shade from the light, then a colour from the shade."""
    big = size * SS
    c = big / 2
    R = big * 0.455
    yy, xx = np.mgrid[0:big, 0:big].astype(np.float32)
    dx, dy = xx - c, yy - c
    rr = np.sqrt(dx * dx + dy * dy)
    ang = np.arctan2(dy, dx)
    rn = rr / R
    L = np.cos(ang - math.radians(-135))                       # +1 towards the light (top left)
    # skirt
    n_k = 54
    pat = 0.5 * (np.cos(n_k * ang + 24 * rn) + np.cos(n_k * ang - 24 * rn))
    lit_w = np.clip(L * 0.5 + 0.55, 0, 1.2)
    s_sk = 0.78 + 0.26 * L + 0.17 * pat * (0.55 + 0.45 * lit_w)
    s_sk += 0.34 * np.clip(pat - 0.50, 0, 1) * lit_w                       # bright ticks catch the light
    s_sk -= 0.30 * np.clip((rn - 0.93) / 0.07, 0, 1) * (1.15 - 0.6 * lit_w)    # rolled-off outer edge
    # top face
    t = np.clip(rn / 0.80, 0, 1)
    rng = np.random.default_rng(7)
    rings = rng.normal(0, 1, 2048).astype(np.float32)
    ridx = np.clip((rn * 2000).astype(np.int32), 0, 2047)
    s_top = 1.0 + 0.20 * L * t + 0.11 * np.cos(2 * (ang + math.radians(38))) * t ** 2 + 0.018 * rings[ridx]
    s_top += 0.018 * np.cos(rn * 60)
    bevel = np.clip((rn - 0.725) / 0.075, 0, 1)                           # the chamfer between top and skirt
    s_top += bevel * (0.46 * L - 0.04)
    shade = np.where(rn > 0.80, s_sk, s_top)
    shade = np.where(np.abs(rn - 0.80) < 0.012, 0.50, shade)               # the gap line between top and skirt
    base_a = np.array(base, np.float32)
    lit_a = np.array(lit, np.float32)
    dark_a = base_a * 0.18
    sh = shade[..., None]
    col = np.where(sh < 1.0, dark_a + (base_a - dark_a) * np.clip((sh - 0.2) / 0.8, 0, 1),
                   base_a + (lit_a - base_a) * np.clip((sh - 1.0) / 0.45, 0, 1))
    col += np.clip(sh - 1.45, 0, 1) * 160                                  # specular
    a = np.clip((R - rr) * 1.4, 0, 1) * 255
    body = Image.fromarray(np.concatenate([np.clip(col, 0, 255), a[..., None]], -1).astype(np.uint8), "RGBA")
    shadow = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).ellipse([c - R + big * 0.025, c - R + big * 0.06, c + R + big * 0.045, c + R + big * 0.085],
                                   fill=(30, 24, 16, 120))
    shadow = shadow.filter(ImageFilter.GaussianBlur(big * 0.03))
    ground = Image.alpha_composite(shadow, body)
    d0 = ImageDraw.Draw(ground)
    d0.ellipse([c - R, c - R, c + R, c + R], outline=tuple(int(v * 0.35) for v in base) + (200,), width=max(1, int(SS * 0.8)))
    strip = Image.new("RGBA", (size, size * frames), (0, 0, 0, 0))
    for fi in range(frames):
        v = fi / (frames - 1)
        an = math.radians(-90 - sweep / 2 + sweep * v)
        im = ground.copy()
        ux, uy = math.cos(an), math.sin(an)
        px, py = -uy, ux
        half = big * 0.036

        def quad(r0, r1, hw, ox=0.0, oy=0.0):
            return [(c + ux * r0 + px * hw + ox, c + uy * r0 + py * hw + oy), (c + ux * r1 + px * hw + ox, c + uy * r1 + py * hw + oy),
                    (c + ux * r1 - px * hw + ox, c + uy * r1 - py * hw + oy), (c + ux * r0 - px * hw + ox, c + uy * r0 - py * hw + oy)]
        dd = ImageDraw.Draw(im)
        dd.polygon(quad(R * 0.02, R * 0.90, half + SS * 0.9, SS * 0.7, SS * 0.9), fill=tuple(int(v * 0.30) for v in base) + (150,))   # slot shade
        dd.polygon(quad(R * 0.02, R * 0.90, half), fill=tuple(pointer) + (255,))                                                    # the white pointer
        dd.line([(c + ux * R * 0.04 + px * half * 0.55, c + uy * R * 0.04 + py * half * 0.55),
                 (c + ux * R * 0.88 + px * half * 0.55, c + uy * R * 0.88 + py * half * 0.55)], fill=tuple(min(255, v + 30) for v in pointer) + (255,), width=max(1, SS // 2))
        strip.paste(downsample(im, size, size), (0, fi * size))
    return strip


def stomp(size, pressed=False):
    """A round chrome footswitch from above, as on the pedal: a washer, a knurled collar, a dark gap, a polished bezel and a
    brushed, slightly domed cap. (The real pedal's collar is a hex nut; the brief asks for round.)"""
    big = size * SS
    c = big / 2
    im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    sh = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    ImageDraw.Draw(sh).ellipse([c - big * 0.47 + SS * 2, c - big * 0.47 + SS * 5, c + big * 0.47 + SS * 2, c + big * 0.47 + SS * 5],
                               fill=(40, 32, 20, 130))
    im = Image.alpha_composite(im, sh.filter(ImageFilter.GaussianBlur(big * 0.03)))
    im = Image.alpha_composite(im, metal(big, c, c, big * 0.485, base=160, amp=54, lobes=2, rot=-40, spin=False))   # washer
    d = ImageDraw.Draw(im)
    d.ellipse([c - big * 0.485, c - big * 0.485, c + big * 0.485, c + big * 0.485], outline=(96, 94, 92, 255), width=SS)
    im = Image.alpha_composite(im, metal(big, c, c, big * 0.43, base=196, amp=60, lobes=3, rot=-30, spin=False))     # collar
    d = ImageDraw.Draw(im)
    for k in range(72):                                                                                              # its knurl
        a = 2 * math.pi * k / 72
        lit = math.cos(a + math.radians(135))
        col = (255, 255, 255, int(40 + 90 * max(0.0, lit))) if k % 2 == 0 else (60, 60, 64, int(60 + 60 * max(0.0, -lit)))
        d.line([(c + math.cos(a) * big * 0.395, c + math.sin(a) * big * 0.395), (c + math.cos(a) * big * 0.428, c + math.sin(a) * big * 0.428)],
               fill=col, width=max(1, int(SS * 0.7)))
    d.ellipse([c - big * 0.43, c - big * 0.43, c + big * 0.43, c + big * 0.43], outline=(90, 90, 94, 255), width=SS)
    d.ellipse([c - big * 0.375, c - big * 0.375, c + big * 0.375, c + big * 0.375], fill=(44, 44, 48, 255))          # the gap
    im = Image.alpha_composite(im, metal(big, c, c, big * 0.355, base=158, amp=74, lobes=2, rot=140, spin=False))
    d = ImageDraw.Draw(im)
    d.ellipse([c - big * 0.355, c - big * 0.355, c + big * 0.355, c + big * 0.355], outline=(84, 84, 90, 255), width=SS)
    dy = SS * 2 if pressed else 0
    capr = big * (0.285 if not pressed else 0.27)
    d.ellipse([c - capr - SS * 2, c - capr - SS * 2 + dy, c + capr + SS * 2, c + capr + SS * 2 + dy], fill=(80, 80, 86, 255))
    im = Image.alpha_composite(im, metal(big, c, c + dy, capr, base=216, amp=30, lobes=2, rot=-40, spin=True, seed=3))
    sheen = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(sheen).ellipse([c - capr * 0.62, c - capr * 0.70 + dy, c + capr * 0.05, c - capr * 0.10 + dy], fill=(255, 255, 255, 70))
    im = Image.alpha_composite(im, sheen.filter(ImageFilter.GaussianBlur(capr * 0.12)))
    return downsample(im, size, size)


def toggle_disc(big, c, pos, cy=None, vertical=False):
    """Mini toggle from above: knurled ring nut, hex nut, bushing, chrome bat (pos -1 / 0 / 1; vertical: +1 = up)."""
    cy = c if cy is None else cy
    im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    sh = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    ImageDraw.Draw(sh).ellipse([c - big * 0.44 + SS * 2, cy - big * 0.44 + SS * 4, c + big * 0.44 + SS * 2, cy + big * 0.44 + SS * 4],
                               fill=(30, 24, 16, 110))
    im = Image.alpha_composite(im, sh.filter(ImageFilter.GaussianBlur(SS * 3)))
    ring_r = big * 0.44
    im = Image.alpha_composite(im, metal(big, c, cy, ring_r, base=150, amp=45, lobes=1, rot=-135, spin=False))
    d = ImageDraw.Draw(im)
    for k in range(64):                                   # the knurl
        a = 2 * math.pi * k / 64
        lit = math.cos(a + math.radians(135))
        col = (255, 255, 255, int(50 + 70 * max(0.0, lit))) if k % 2 == 0 else (30, 30, 34, int(80 + 60 * max(0.0, -lit)))
        d.line([(c + math.cos(a) * ring_r * 0.78, cy + math.sin(a) * ring_r * 0.78),
                (c + math.cos(a) * ring_r * 0.99, cy + math.sin(a) * ring_r * 0.99)], fill=col, width=max(1, int(SS * 0.9)))
    d.ellipse([c - ring_r, cy - ring_r, c + ring_r, cy + ring_r], outline=(40, 40, 44, 220), width=SS)
    hx = hex_points(c, cy, big * 0.34, 0)
    m = Image.new("L", (big, big), 0)
    ImageDraw.Draw(m).polygon(hx, fill=255)
    nut = metal(big, c, cy, big * 0.34, base=180, amp=55, lobes=1, rot=-135, spin=False)
    nut.putalpha(ImageChops.multiply(nut.getchannel("A"), m))
    im = Image.alpha_composite(im, nut)
    d = ImageDraw.Draw(im)
    d.polygon(hx, outline=(70, 70, 76, 255))
    im = Image.alpha_composite(im, metal(big, c, cy, big * 0.20, base=170, amp=60, lobes=1, rot=-135, spin=False))
    d = ImageDraw.Draw(im)
    d.ellipse([c - big * 0.12, cy - big * 0.12, c + big * 0.12, cy + big * 0.12], fill=(34, 32, 36, 255))
    tip = (c, cy - pos * big * 0.27) if vertical else (c + pos * big * 0.27, cy)
    if pos:
        for k in range(16, 0, -1):
            t = k / 16
            w_ = big * (0.06 + 0.035 * (1 - t))
            px_ = c + (tip[0] - c) * t
            py_ = cy + (tip[1] - cy) * t
            col = mix((252, 252, 252), (120, 120, 128), 0.2 + 0.55 * (1 - t))
            d.ellipse([px_ - w_, py_ - w_, px_ + w_, py_ + w_], fill=rgba(col))
    ball = metal(big, tip[0], tip[1], big * (0.095 if pos else 0.125), base=200, amp=50, lobes=1, rot=-135, spin=False)
    im = Image.alpha_composite(im, ball)
    return glaze(im, "ellipse", [tip[0] - big * 0.05, tip[1] - big * 0.065, tip[0] + big * 0.0, tip[1] - big * 0.02], (255, 255, 255, 210))


def frame(img, k, frames):
    hh = img.height // frames
    return img.crop((0, k * hh, img.width, (k + 1) * hh))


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


def smooth(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def grid(w, h):
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    return xx + 0.5, yy + 0.5


def to_img(rgb, alpha=None):
    a = np.clip(rgb, 0, 255).astype(np.uint8)
    if alpha is None:
        return Image.fromarray(a, "RGB")
    return Image.fromarray(np.dstack([a, (np.clip(alpha, 0, 1) * 255).astype(np.uint8)]), "RGBA")


def value_noise(w, h, cell, rng, sx=1.0):
    cw = max(1, int(cell * sx))
    small = rng.random((h // cell + 3, w // cw + 3)).astype(np.float32)
    im = Image.fromarray((small * 255).astype(np.uint8), "L").resize((w + 2 * cw, h + 2 * cell), Image.BICUBIC)
    return np.asarray(im.crop((cw, cell, cw + w, cell + h)), np.float32) / 255.0


class Print:
    """Everything printed on the deck, drawn at 3x and reduced."""

    def __init__(self, w, h):
        self.w, self.h = w, h
        self.im = Image.new("RGBA", (w * PS, h * PS), (255, 255, 255, 0))
        self.d = ImageDraw.Draw(self.im)

    def text(self, xy, s, size, fill=CREAM, track=1.0, anchor="mm", path=FONT_SEMI):
        return tracked(self.d, (xy[0] * PS, xy[1] * PS), s, font(path, size * PS), rgba(fill), track * PS, anchor) / PS

    def line(self, pts, width=2.0, fill=CREAM):
        self.d.line([(x * PS, y * PS) for x, y in pts], fill=rgba(fill), width=max(1, int(round(width * PS))))

    def rect(self, box, fill=CREAM, radius=0.0, outline=None, width=1.0):
        b = [v * PS for v in box]
        if outline is not None:
            self.d.rounded_rectangle(b, radius=radius * PS, outline=rgba(outline), width=max(1, int(round(width * PS))))
        else:
            self.d.rounded_rectangle(b, radius=radius * PS, fill=rgba(fill))

    def flat(self):
        return downsample(self.im, self.w, self.h)


def screw(size):
    big = size * SS
    c = big / 2
    im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    im = Image.alpha_composite(im, metal(big, c, c, big * 0.46, base=150, amp=60, lobes=1, rot=-135, spin=False))
    d = ImageDraw.Draw(im)
    d.ellipse([c - big * 0.46, c - big * 0.46, c + big * 0.46, c + big * 0.46], outline=(40, 40, 44, 255), width=SS)
    for a in (35, 125):
        t = math.radians(a)
        d.line([(c - math.cos(t) * big * 0.30, c - math.sin(t) * big * 0.30), (c + math.cos(t) * big * 0.30, c + math.sin(t) * big * 0.30)],
               fill=(36, 36, 40, 255), width=int(big * 0.09))
    return downsample(im, size, size)


def value_slot(w, h):
    """The window a live value sits in: a recessed black slot with a silver lower lip."""
    big = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    d.rounded_rectangle([0, 0, w * SS - 1, h * SS - 1], radius=5 * SS, fill=(6, 6, 7, 255), outline=(90, 92, 98, 255), width=SS)
    d.line([(6 * SS, h * SS - 2 * SS), (w * SS - 6 * SS, h * SS - 2 * SS)], fill=(150, 152, 158, 120), width=SS)
    d.line([(6 * SS, 2 * SS), (w * SS - 6 * SS, 2 * SS)], fill=(0, 0, 0, 200), width=SS * 2)
    return downsample(big, w, h)


def face_pointer_strip(name, frames=127, sweep=300.0):
    """The white line on a rendered knob: along the cap's top, then down its side where that side faces the camera.
    The cap's plane comes from projected points, so the line turns in the plate's own perspective."""
    a_ = ANCH["knobs"][name]
    c = np.array(a_["c"])
    ex, ey, ez = np.array(a_["ex"]) - c, np.array(a_["ey"]) - c, np.array(a_["ez"]) - c
    ox, oy = face_origin(name)
    strip = Image.new("RGBA", (FACE_S, FACE_S * frames), (0, 0, 0, 0))
    white = (250, 250, 246, 255) if name in MAG_KNOBS else (30, 22, 34, 255)
    sidecol = (214, 214, 212) if name in MAG_KNOBS else (70, 62, 74)

    def px(rho, ang, drop=0.0):
        v = c + ex * (rho * math.sin(ang)) + ey * (rho * math.cos(ang)) + ez * drop
        return ((v[0] - ox) * SS, (v[1] - oy) * SS)

    wd = 3.1 * SS
    for fi in range(frames):
        ang = math.radians(-sweep / 2 + sweep * fi / (frames - 1))
        im = Image.new("RGBA", (FACE_S * SS, FACE_S * SS), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        top = [px(0.16, ang), px(0.76, ang)]
        d.line(top, fill=white, width=int(wd))
        for q in top:
            d.ellipse([q[0] - wd / 2, q[1] - wd / 2, q[0] + wd / 2, q[1] + wd / 2], fill=white)
        facing = -math.cos(ang)                                   # > 0: that side of the knob looks at the camera
        if facing > 0.02:
            al = int(255 * min(1.0, facing / 0.30))
            side = [px(0.88, ang, 0.10), px(0.96, ang, 0.34), px(0.98, ang, 1.02)]
            lay = Image.new("RGBA", im.size, (0, 0, 0, 0))
            ImageDraw.Draw(lay).line(side, fill=sidecol + (al,), width=int(wd * 0.9), joint="curve")
            im.alpha_composite(lay)
        strip.paste(downsample(im, FACE_S, FACE_S), (0, fi * FACE_S))
    return strip


def toggle_patch(name, pos):
    """One rendered toggle position, feathered into the plate at its edges."""
    x0, y0, w, h = ANCH["toggles"][name]["patch"]
    im = Image.open(os.path.join(CHASSIS, "tog_%s_%d.png" % (name.lower(), pos))).convert("RGBA")
    if im.size != (w, h):
        raise ValueError("tog_%s_%d.png is %s, anchors.json says %s" % (name.lower(), pos, im.size, (w, h)))
    xx, yy = grid(w, h)
    edge = np.minimum(np.minimum(xx, w - xx), np.minimum(yy, h - yy))
    im.putalpha(Image.fromarray((np.clip((edge - 1.0) / 6.0, 0, 1) * 255).astype(np.uint8), "L"))
    return im


def lamp_box(name):
    """The lamp's cell: its lens, a little room for the glow that led_glow.py adds."""
    L = ANCH["leds"][name]
    r = math.hypot(L["ex"][0] - L["c"][0], L["ex"][1] - L["c"][1])
    n = int(math.ceil(r * 2.0)) + 6
    return int(round(L["c"][0] - n / 2.0)), int(round(L["c"][1] - n / 2.0)), n, n, r


def lamp_strip(name):
    """Two frames: dark (nothing drawn, the plate's own lens shows) and lit (the lens glows)."""
    x, y, n, _, r = lamp_box(name)
    col = LAMP[name]
    big = n * SS
    c = big / 2
    lit = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    d = ImageDraw.Draw(lit)
    rr = r * SS * 1.04
    d.ellipse([c - rr, c - rr, c + rr, c + rr], fill=rgba(mix(col, (255, 255, 255), 0.0)))
    d.ellipse([c - rr * 0.62, c - rr * 0.62, c + rr * 0.62, c + rr * 0.62], fill=rgba(mix(col, (255, 255, 255), 0.55)))
    d.ellipse([c - rr * 0.60, c - rr * 0.78, c - rr * 0.05, c - rr * 0.30], fill=(255, 255, 255, 170))
    strip = Image.new("RGBA", (n, n * 2), (0, 0, 0, 0))
    strip.paste(downsample(lit, n, n), (0, n))
    return strip


def fs_box(name):
    f = ANCH["footswitch"][name]
    x0, x1 = int(f["left"][0]) - 2, int(f["right"][0]) + 3
    y0, y1 = int(f["top"][1]) - 2, int(f["bottom"][1]) + 3
    return x0, y0, x1 - x0, y1 - y0
# ------------------------------------------------------------------------------------------------------------------
# The deck panel and the notes card
# ------------------------------------------------------------------------------------------------------------------
def deck_panel(w, h, seed=9):
    """The deck: a plum felt slipmat with a fine nap, a pink hairline frame and four screws."""
    rng = np.random.default_rng(seed)
    v = np.linspace(0, 1, h, dtype=np.float32)[:, None]
    lum = 1.0 + 0.16 * (value_noise(w, h, 1, rng) - 0.5) + 0.10 * (value_noise(w, h, 70, rng) - 0.5) - 0.20 * v
    top, bot = np.array((66, 32, 74), np.float32), np.array((26, 11, 32), np.float32)
    col = (top[None, None, :] * (1 - v[..., None]) + bot[None, None, :] * v[..., None]) * lum[..., None]
    m = Image.new("L", (w, h), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, w - 1, h - 1], radius=16, fill=255)
    im = to_img(col).convert("RGBA")
    im.putalpha(m)
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([1, 1, w - 2, h - 2], radius=15, outline=(96, 60, 100, 255), width=2)
    d.rounded_rectangle([9, 9, w - 10, h - 10], radius=11, outline=rgba(PLUM_LINE), width=2)
    d.rounded_rectangle([14, 14, w - 15, h - 15], radius=8, outline=rgba(PINK, 70), width=1)
    return im


def sleeve_card(w, h, seed=31):
    """The notes card: blush paper with a fine grain and an ink hairline frame."""
    rng = np.random.default_rng(seed)
    s = value_noise(w, h, 1, rng, sx=3.0) - 0.5
    v = np.linspace(0, 1, h, dtype=np.float32)[:, None]
    lum = 1.0 + 0.05 * s + 0.04 * (value_noise(w, h, 50, rng) - 0.5) - 0.05 * v
    col = np.array(SLEEVE, np.float32)[None, None, :] * lum[..., None]
    m = Image.new("L", (w, h), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, w - 1, h - 1], radius=8, fill=255)
    im = to_img(col).convert("RGBA")
    im.putalpha(m)
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([6, 6, w - 7, h - 7], radius=5, outline=rgba(INK, 200), width=2)
    return im


# ------------------------------------------------------------------------------------------------------------------
# Live parts on the rendered pedal (positions from tools/chassis/anchors.json)
# ------------------------------------------------------------------------------------------------------------------
FACE_KNOBS = ("Size", "Chaos", "Mix", "Feedback", "Tone", "Smear")
MAG_KNOBS = ("Size", "Chaos", "Mix")


def face_origin(name):
    """Top left of a face knob's film strip cell on the screen."""
    c = ANCH["knobs"][name]["c"]
    return int(round(c[0] - FACE_S / 2.0)), int(round(c[1] - FACE_UP))


def sync_strip():
    """The SYNC toggle's two rendered positions as a vertical film strip (frame 0 = FREE, bat toward the player)."""
    x0, y0, w, h = ANCH["toggles"]["Sync"]["patch"]
    strip = Image.new("RGBA", (w, h * 2), (0, 0, 0, 0))
    for pos in range(2):
        strip.paste(toggle_patch("Sync", pos), (0, pos * h))
    return strip


def sync_deck_strip(size=64):
    """The SYNC toggle from above, two positions (FREE down, SYNC up), for the deck."""
    strip = Image.new("RGBA", (size, size * 2), (0, 0, 0, 0))
    for pos, v in enumerate((-1, 1)):
        big = size * SS
        t = downsample(toggle_disc(big, big / 2, v, vertical=True), size, size)
        strip.paste(t, (0, pos * size))
    return strip


# ------------------------------------------------------------------------------------------------------------------
# Deck hardware
# ------------------------------------------------------------------------------------------------------------------
STOMP = 62


def key_img(param, on, texts):
    """A deck cell for a switch: the footswitch from above (pressed when on), its state printed in a value slot."""
    im = Image.new("RGBA", (CELL_W, CELL_H), (0, 0, 0, 0))
    im.alpha_composite(stomp(STOMP, pressed=on), ((CELL_W - STOMP) // 2, 2))
    im.alpha_composite(value_slot(VAL_W, VAL_H), ((CELL_W - VAL_W) // 2, VAL_Y))
    p = Print(CELL_W, CELL_H)
    p.text((CELL_W / 2, VAL_Y + VAL_H / 2), texts[1] if on else texts[0], 17, LAMP[param] if on else CREAM_DIM, track=1.4, path=FONT_SEMI)
    im.alpha_composite(p.flat())
    return im


# ------------------------------------------------------------------------------------------------------------------
# Layout table: every live control, shared by TUI.json and the previews
# ------------------------------------------------------------------------------------------------------------------
DECK_COLS = [["Size", "Chaos", "Sync", "Engage"], ["Mix", "Feedback"], ["Tone", "Smear", "Chaos Mode"], ["Reverse", "Jump", "Level"]]
DECK_TITLES = ("THE REVERSE", "MIX + FEEDBACK", "TONE + SMEAR", "THE SPIRITS")
NAMES = {"Size": "SIZE", "Chaos": "CHAOS", "Sync": "SYNC", "Engage": "ENGAGE", "Mix": "MIX", "Feedback": "FEEDBACK", "Tone": "TONE",
         "Smear": "SMEAR", "Chaos Mode": "CHAOS MODE", "Reverse": "REVERSE", "Jump": "JUMP", "Level": "LEVEL"}


def col_x(c):
    return PCOL_X0 + c * PCOL_PITCH


def face_widgets():
    wg = []
    x0, y0, w, h = ANCH["toggles"]["Sync"]["patch"]            # first: the patch sits under the knob pointers
    wg.append(dict(kind="face3", param="Sync", x=x0, y=y0, cw=w, ch=h, strip="tog_sync.png", frames=2))
    for p in FACE_KNOBS:
        x, y = face_origin(p)
        wg.append(dict(kind="face", param=p, x=x, y=y, cw=FACE_S, ch=FACE_S, strip="face_%s.png" % p.lower()))
    x, y, w, h, _ = lamp_box("Engage")
    wg.append(dict(kind="lamp", param="Engage", x=x, y=y, cw=w, ch=h, strip="led_engage.png", frames=2))
    x, y, w, h = fs_box("Engage")
    wg.append(dict(kind="button", param="Engage", x=x, y=y, cw=w, ch=h, on="stomp_clear.png", off="stomp_clear.png", tag="footswitch"))
    return wg


def deck_strip_of(p):
    return "knob_deck_mag.png" if p in MAG_KNOBS else "knob_deck_putty.png"


def pedal_deck():
    wg = []
    for c, params in enumerate(DECK_COLS):
        for r, p in enumerate(params):
            x, y = col_x(c), ROWS_Y[r]
            if p in ("Engage", "Chaos Mode"):
                wg.append(dict(kind="button", param=p, x=x, y=y, cw=CELL_W, ch=CELL_H, on="deck_%s_on.png" % p.lower().replace(" ", ""), off="deck_%s_off.png" % p.lower().replace(" ", ""),
                               tag="deck", col=c, name_y=NAME_Y))
            elif p == "Sync":
                wg.append(dict(kind="knob", param=p, x=x, y=y, cw=CELL_W, ch=CELL_H, kx=(CELL_W - 64) // 2, ky=2, size=64, strip="deck_sync.png",
                               frames=2, val_y=VAL_Y, name_y=NAME_Y, col=c))
            else:
                wg.append(dict(kind="knob", param=p, x=x, y=y, cw=CELL_W, ch=CELL_H, kx=(CELL_W - DECK_KNOB) // 2, ky=2, size=DECK_KNOB,
                               strip=deck_strip_of(p), frames=127, val_y=VAL_Y, name_y=NAME_Y, col=c))
    return wg


def column_rects(deck):
    rects = []
    for c in sorted({wd["col"] for wd in deck}):
        boxes = [(wd["x"], wd["y"], wd["cw"], wd["ch"]) for wd in deck if wd["col"] == c]
        l = min(b[0] for b in boxes) - QPAD
        t = min(b[1] for b in boxes) - QPAD
        r = max(b[0] + b[2] for b in boxes) + QPAD
        btm = max(b[1] + b[3] for b in boxes) + QPAD
        rects.append("%d %d %d %d" % (l, t, r - l, btm - t))
    return rects


def pedal_qrects():
    return column_rects(pedal_deck())


# ------------------------------------------------------------------------------------------------------------------
# The page
# ------------------------------------------------------------------------------------------------------------------
NOTE_ROWS = [("SIZE", "length of each chunk"), ("CHAOS", "how often a chunk goes odd"), ("SYNC", "chunks follow tempo"),
             ("ENGAGE", "on: reverse, off: bypass"), ("MIX", "dry to wet"), ("FEEDBACK", "the wet back into itself"),
             ("TONE", "low-pass on the wet"), ("SMEAR", "blurs the chunk edges"), ("CHAOS MODE", "every roll on its own"),
             ("REVERSE", "how much is backwards"), ("JUMP", "widest pitch jump"), ("LEVEL", "output level")]


def desk():
    """Behind everything: the butcher-block desk, lit like the pedal (tools/chassis/desk.png, render_pedal.py --desk)."""
    im = Image.open(os.path.join(CHASSIS, "desk.png")).convert("RGBA")
    if im.size != (W, HT):
        raise ValueError("tools/chassis/desk.png must be %dx%d" % (W, HT))
    return im


def lay_panel(im, pan, x, y):
    """Lay the deck on the desk: a tight contact shadow and a wider soft one, thrown right and down like the pedal's."""
    a = pan.getchannel("A")
    for dx, dy, blur, alpha in ((2, 3, 2.5, 150), (7, 10, 13, 115)):
        sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
        sh.paste((18, 10, 4, alpha), (x + dx, y + dy), a)
        im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(blur)))
    im.alpha_composite(pan, (x, y))


def draw_page():
    plate = Image.open(os.path.join(CHASSIS, "pedal.png")).convert("RGBA")
    if plate.size != (W, HT):
        raise ValueError("tools/chassis/pedal.png must be %dx%d" % (W, HT))
    im = desk()
    im.alpha_composite(plate)                    # before the deck: its shadow must not dim the deck's labels
    lay_panel(im, deck_panel(PW, PH), PX, PY)
    sc = screw(14)
    for sx, sy in ((PX + 14, PY + 14), (PX + PW - 14, PY + 14), (PX + 14, PY + PH - 14), (PX + PW - 14, PY + PH - 14)):
        im.alpha_composite(sc, (sx - 7, sy - 7))
    deck = pedal_deck()
    p = Print(W, HT)
    for wd in deck:
        if wd["kind"] == "knob":
            im.alpha_composite(value_slot(VAL_W, VAL_H), (wd["x"] + (CELL_W - VAL_W) // 2, wd["y"] + wd["val_y"]))
        p.text((wd["x"] + CELL_W / 2, wd["y"] + wd["name_y"]), NAMES[wd["param"]], 16, CREAM, track=1.6, path=FONT_ARCHIVO)
    left, right = PCOL_X0 + 6, NOTES[0] - 14
    p.text((left, PY + 32), "THE PEDAL", 26, CREAM, track=2.0, anchor="lm", path=FONT_ARCHIVO)
    p.text((right, PY + 34), "Q-LINK COLUMNS", 15, CREAM_DIM, track=1.8, anchor="rm", path=FONT_SEMI)
    p.line([(left - 6, PY + 47), (right, PY + 47)], width=1.2, fill=PLUM_LINE)
    for c, t in enumerate(DECK_TITLES):
        p.text((col_x(c) + CELL_W / 2, PY + 57), t, 15, PINK, track=1.8, path=FONT_SEMI)
    # the notes card
    x0, y0, cw, ch = NOTES
    shc = Image.new("RGBA", (W, HT), (0, 0, 0, 0))
    ImageDraw.Draw(shc).rounded_rectangle([x0 + 3, y0 + 6, x0 + cw + 3, y0 + ch + 6], radius=10, fill=(0, 0, 0, 150))
    im.alpha_composite(shc.filter(ImageFilter.GaussianBlur(5)))
    im.alpha_composite(sleeve_card(cw, ch), (x0, y0))
    p.text((x0 + 18, y0 + 30), "HOW IT TALKS", 17, INK, track=1.2, anchor="lm", path=FONT_ARCHIVO)
    p.line([(x0 + 18, y0 + 48), (x0 + cw - 18, y0 + 48)], width=1.2, fill=INK)
    for i, (a, b) in enumerate(NOTE_ROWS):
        y = y0 + 69 + int(i * 36.6)
        p.text((x0 + 18, y), a, 13, (150, 28, 112), track=0.8, anchor="lm", path=FONT_ARCHIVO)
        p.text((x0 + 18, y + 16), b, 13.5, INK, track=0.0, anchor="lm", path=FONT_MED)
    # the Greasy.wtf mark and the revision under columns B and C, where those columns have no controls
    mk = gc_mark.mask(136 * PS)
    ink = Image.new("RGBA", mk.size, rgba(CREAM) )
    ink.putalpha(mk.point(lambda v: v * 200 // 255))
    p.im.alpha_composite(ink, (int((col_x(1) + 7) * PS), int((ROWS_Y[2] + 82) * PS)))
    p.text((col_x(1) + CELL_W / 2, ROWS_Y[2] + 142), "GC-36 // CRATE-DUG FILTH", 11.5, CREAM_DIM, track=0.6, path=FONT_SEMI)
    p.text((col_x(1) + CELL_W / 2, ROWS_Y[3] + VAL_Y + 12), "GREASYCRATEZ", 15, CREAM_DIM, track=2.6, path=FONT_SEMI)
    im.alpha_composite(p.flat())
    return im


# ------------------------------------------------------------------------------------------------------------------
# TUI
# ------------------------------------------------------------------------------------------------------------------
def knob_cell_name(wd):
    return "deck_%s_%d_%d" % (wd["strip"].split(".")[0], wd["ch"], wd["val_y"])


def knob_cell_def(wd):
    w, h = wd["cw"], wd["ch"]
    children = [focus_child(w, h),
                entry("knob", "Knob", knob_filmstrip_data(wd["strip"], wd["frames"]), "%d %d %d %d" % (wd["kx"], wd["ky"], wd["size"], wd["size"]),
                      "No", "Show", "Always"),
                entry("value", "Label", label("Value", argb(VALUE), 18.0), "%d %d %d %d" % ((w - VAL_W) // 2, wd["val_y"] - 1, VAL_W, VAL_H),
                      "No", "Show", "Always")]
    overlay = "menu overlay" if wd["param"] in CHOICES else "knob overlay"
    return component_definition(acts(overlay), children, "00000000")


def face_def(wd):
    """A live part on the pedal itself: a film strip only (its value shows on the deck)."""
    w, h = wd["cw"], wd["ch"]
    children = [focus_child(w, h),
                entry("knob", "Knob", knob_filmstrip_data(wd["strip"], wd.get("frames", 127)), "0 0 %d %d" % (w, h), "No", "Show", "Always")]
    overlay = "menu overlay" if wd["param"] in CHOICES else "knob overlay"
    return component_definition(acts(overlay), children, "00000000")


def cell_name(wd):
    return "face_%s" % wd["strip"].split(".")[0] if wd["kind"] in ("face", "face3") else knob_cell_name(wd)


def lamp_def_strip(wd):
    return obj(("version", 2), ("imageType", "FilmStrip"), ("colour", "0"), ("image", wd["strip"]),
               ("numFrames", wd["frames"]), ("handleName", "Data"))


def children_for(widgets, cell_defs):
    ch = []
    for wd in widgets:
        p = wd["param"]
        remap = [("Data", H(p))]
        bounds = "%d %d %d %d" % (wd["x"], wd["y"], wd["cw"], wd["ch"])
        if wd["kind"] == "button":
            ch.append(entry("%s %s" % (p, wd["tag"]), "Button", button_data(wd["on"], wd["off"], 1, 1), bounds, "No", "Hide", "Always",
                            remap=remap))
        elif wd["kind"] == "lamp":
            ch.append(entry("%s lamp" % p, "Image", lamp_def_strip(wd), bounds, "No", "Hide", "Always", remap=remap))
        else:
            name = cell_name(wd)
            if name not in cell_defs:
                cell_defs[name] = knob_cell_def(wd) if wd["kind"] == "knob" else face_def(wd)
            ch.append(entry(p + (" pedal" if wd["kind"] in ("face", "face3") else ""), name, obj(("version", 1), ("handleName", "Data")),
                            bounds, "Yes", "Hide", "Always", remap=remap))
    return ch


def build_tui():
    cell_defs = {}
    bgc = "ff08070a"
    ch = children_for(face_widgets() + pedal_deck(), cell_defs)
    tabs = [obj(("version", 1), ("tabName", "PEDAL"), ("fnKeyIndex", 0), ("fnKeySubIndex", 0),
                ("componentDefinition", component_definition([], ch, "ff5e4330", bg_image="bg_pedal.png")),
                ("qlinkBoundsData", pedal_qrects()))]
    defs = list(cell_defs.items())
    defs.append(("knob overlay", overlay_component("KnobOverlay", knob_overlay_data(False), bgc)))
    defs.append(("menu overlay", overlay_component("MenuOverlay", menu_overlay_data(), bgc)))
    bdefs, bchildren, brects = fs_bent.tui(SPEC, H)
    defs.extend(bdefs)
    tabs.append(obj(("version", 1), ("tabName", "BENT"), ("fnKeyIndex", 1), ("fnKeySubIndex", 0),
                    ("componentDefinition", component_definition([], bchildren, bgc, bg_image="bg_bent.png")),
                    ("qlinkBoundsData", brects)))
    replacements = [obj(("key", H(n)), ("value", list(c))) for n, c in SPEC["choices"].items()]
    replacements += [obj(("key", H(n)), ("value", ["Off", "On"])) for n in SPEC["bools"]]
    page = obj(("version", 1),
               ("componentDefinitions", obj(("version", 2), ("importFiles", []),
                                            ("localComponentDefinitions", [obj(("key", k), ("value", v)) for k, v in defs]))),
               ("replacementStrings", replacements),
               ("info", obj(("version", 1), ("type", "CompleteDescription"))),
               ("tabs", tabs))
    return obj(("pageData", page))


class _Lay:
    """What fs_lab.build_qlinks needs: the parameter index and the Q-Link columns (unchanged since 0.3.2)."""
    P = P
    qcols = DECK_COLS
    spec = SPEC


# ------------------------------------------------------------------------------------------------------------------
# Previews: the defaults the plugin reports
# ------------------------------------------------------------------------------------------------------------------
def render_preview(bg, widgets, assets, demo, qrects=()):
    im = bg.copy()
    d = ImageDraw.Draw(im, "RGBA")
    vf = font(FONT_SEMI, 18)
    for wd in widgets:
        p, k = wd["param"], wd["kind"]
        v = demo[p]
        if k == "face":
            im.alpha_composite(frame(assets[wd["strip"]], int(round(v[0] * 126)), 127), (wd["x"], wd["y"]))
        elif k == "face3":
            im.alpha_composite(frame(assets[wd["strip"]], int(v), wd["frames"]), (wd["x"], wd["y"]))
        elif k == "lamp":
            im.alpha_composite(frame(assets[wd["strip"]], int(v), 2), (wd["x"], wd["y"]))
        elif k == "knob":
            if wd["frames"] in (2, 3):
                im.alpha_composite(frame(assets[wd["strip"]], int(v), wd["frames"]), (wd["x"] + wd["kx"], wd["y"] + wd["ky"]))
                txt = CHOICES[p][int(v)] if p in CHOICES else ["FREE", "SYNC"][int(v)]
            else:
                im.alpha_composite(frame(assets[wd["strip"]], int(round(v[0] * 126)), 127), (wd["x"] + wd["kx"], wd["y"] + wd["ky"]))
                txt = v[1]
            tracked(d, (wd["x"] + wd["cw"] / 2.0, wd["y"] + wd["val_y"] + VAL_H / 2.0), txt, vf, rgba(VALUE), track=0.3)
        else:
            im.alpha_composite(assets[wd["on"] if v else wd["off"]], (wd["x"], wd["y"]))
    for qr in qrects:
        x, y, w, h = map(int, qr.split())
        d.rounded_rectangle([x, y, x + w, y + h], radius=10, outline=(255, 162, 26, 255), width=3)
    return im


def check_params(params_json):
    fs_lab.check_params(SPEC, params_json)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("params")
    ap.add_argument("out")
    ap.add_argument("--preview")
    ap.add_argument("--screenshot", help="1280 x 640 catalog screenshot of the PEDAL page")
    ap.add_argument("--marker-font", default="sedgwick", help="ignored")
    a = ap.parse_args()
    fs_bent.check(SPEC)
    check_params(a.params)
    demo = dict(fs_lab.auto_demo(a.params), **SPEC.get("demo", {}))
    for n in ("Sync", "Engage", "Chaos Mode"):
        if isinstance(demo[n], tuple):
            demo[n] = int(round(demo[n][0] * (len(CHOICES[n]) - 1 if n in CHOICES else 1)))
    SPEC["demo"] = demo
    if os.path.isdir(a.out):
        shutil.rmtree(a.out)
    os.makedirs(a.out)
    assets = {}

    def save(name, im):
        assets[name] = im
        im.save(os.path.join(a.out, name), optimize=True)

    for p in FACE_KNOBS:
        save("face_%s.png" % p.lower(), face_pointer_strip(p))
    save("tog_sync.png", sync_strip())
    save("led_engage.png", lamp_strip("Engage"))
    x, y, w, h = fs_box("Engage")
    save("stomp_clear.png", Image.new("RGBA", (w, h), (0, 0, 0, 0)))
    save("knob_deck_mag.png", knob_strip(DECK_KNOB, MAG_BASE, MAG_LIT))
    save("knob_deck_putty.png", knob_strip(DECK_KNOB, PUTTY_BASE, PUTTY_LIT, pointer=(28, 22, 32)))
    save("deck_sync.png", sync_deck_strip(64))
    save("deck_engage_on.png", key_img("Engage", True, ("BYPASSED", "ENGAGED")))
    save("deck_engage_off.png", key_img("Engage", False, ("BYPASSED", "ENGAGED")))
    save("deck_chaosmode_on.png", key_img("Chaos Mode", True, ("OFF", "ON")))
    save("deck_chaosmode_off.png", key_img("Chaos Mode", False, ("OFF", "ON")))
    bg_pedal = draw_page()
    bg_pedal.convert("RGB").save(os.path.join(a.out, "bg_pedal.png"), optimize=True)
    for n, im in fs_bent.make_assets(SPEC, assets).items():
        save(n, im)
    bg_bent = fs_bent.background(SPEC)
    bg_bent.save(os.path.join(a.out, "bg_bent.png"), optimize=True)
    with open(os.path.join(a.out, "TUI.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(dump_json(build_tui()) + "\n")
    with open(os.path.join(a.out, "Q-Links.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(dump_json(fs_lab.build_qlinks(_Lay)) + "\n")
    product = SPEC["product"]
    fw = face_widgets()
    if a.preview:
        os.makedirs(a.preview, exist_ok=True)
        for n in os.listdir(a.preview):
            if n.lower().endswith(".png"):
                os.remove(os.path.join(a.preview, n))
        render_preview(bg_pedal, fw + pedal_deck(), assets, demo, pedal_qrects()).convert("RGB").save(os.path.join(a.preview, "%s - PEDAL.png" % product))
        render_preview(bg_pedal, fw + pedal_deck(), assets, demo).convert("RGB").save(os.path.join(a.preview, "%s - PEDAL (clean).png" % product))
        fs_bent.preview(bg_bent, SPEC, assets, fs_bent.QRECTS).convert("RGB").save(os.path.join(a.preview, "%s - BENT.png" % product))
        fs_bent.preview(bg_bent, SPEC, assets).convert("RGB").save(os.path.join(a.preview, "%s - BENT (clean).png" % product))
    if a.screenshot:
        page = render_preview(bg_pedal, fw + pedal_deck(), assets, demo).convert("RGB")
        shot = page.resize((1280, 640), Image.LANCZOS)          # the 6 px above and below: wood, not black
        shot.paste(page, (0, 6))
        shot.save(a.screenshot)
    total = sum(os.path.getsize(os.path.join(a.out, n)) for n in os.listdir(a.out))
    print("make_skin: %d files, %.1f KB" % (len(os.listdir(a.out)), total / 1024))


if __name__ == "__main__":
    main()
