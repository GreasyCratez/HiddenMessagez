#!/usr/bin/env python3
"""Writes the touch-screen skin of Hidden Messagez for standalone MPC, and offline previews of every page.

    python tools/make_skin.py <build/params.json> <skins dir> [--preview <dir>]

Two pages (function keys): PEDAL, the face you play, and BENT, the circuit-bent board. Everything is drawn here with
Pillow (no files to ship but the PNGs this script writes), in the GreasyCratez "true colors" done clean: graphite panel,
bone print, red as the one accent, smooth black knobs with a red arc. No textures. The one motif is a small ouija
planchette in the header.

Q-Links are vertical columns of four, read top to bottom, knobs above switches, the most played column leftmost:
    REVERSE   column 1  Size, Chaos, Mix, Chaos Mode      column 2  Feedback, Tone, Smear, Sync
              column 3  Level, Reverse, Jump
    BENT      column 1  Xtal, Rot, Addr XOR, Stick        column 2  Ghosts, Howl, RAM, BEND

The BENT page is drawn by tools/bent_board.py (the family's shared board, identical in every plugin) from
tools/bent_spec.py. Fonts: tools/fonts (Barlow Semi Condensed, Sedgwick Ave: both OFL).
"""

import argparse
import json
import math
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(HERE)
SDK = os.path.abspath(os.environ.get("MPC_SDK") or os.path.join(PROJ, "..", ".."))
sys.path.insert(0, HERE)
sys.path.insert(1, os.path.join(SDK, "tools"))   # gen_ui (bent_board.tui_page builds its widgets with it)

import bent_board  # noqa: E402
import bent_spec   # noqa: E402

from PIL import Image, ImageDraw, ImageFont  # noqa: E402

FONT = os.path.join(HERE, "fonts", "BarlowSemiCondensed-SemiBold.ttf")
FONT_M = os.path.join(HERE, "fonts", "BarlowSemiCondensed-Medium.ttf")
PRODUCT = "Hidden Messagez"

BG = "ff14161a"                       # behind the panels
FOCUS = "ffffffff"
VALUE = "ffeeece6"                    # bone value text
BONE = (238, 236, 230)
BONE_DIM = (150, 148, 144)
RED = (226, 38, 43)
GRAPHITE = (23, 24, 27)
CARD = (34, 35, 39)
CARD_EDGE = (58, 59, 64)
KNOB_FRAMES = 101
KNOB = 80
MARGIN = 4
SS = 2                                # page art is drawn at 2x and scaled down


# --------------------------------------------------------------------------------------------
# JSON writing (the MPC reads keys in order and some objects carry two "version" keys)
# --------------------------------------------------------------------------------------------

class Pairs(list):
    """An object written from (key, value) pairs, so a key can appear twice."""


def emit(obj, indent=0):
    pad, pad2 = " " * indent, " " * (indent + 1)
    if isinstance(obj, Pairs) or type(obj).__name__ == "Obj":
        items = list(obj)
    elif isinstance(obj, dict):
        items = list(obj.items())
    elif isinstance(obj, (list, tuple)):
        if not obj:
            return "[]"
        return "[\n" + ",\n".join(pad2 + emit(v, indent + 1) for v in obj) + "\n" + pad + "]"
    elif isinstance(obj, bool):
        return "true" if obj else "false"
    elif isinstance(obj, (int, float)):
        return repr(obj)
    else:
        return json.dumps(obj, ensure_ascii=False)
    if not items:
        return "{}"
    return "{\n" + ",\n".join(pad2 + json.dumps(k) + ": " + emit(v, indent + 1) for k, v in items) + "\n" + pad + "}"


def rect_str(r):
    return " ".join("%g" % v for v in r)


def bounds(r, focus="No", invalid="Show", when="Always"):
    return {"version": 1, "acceptsHWFocus": focus, "showWhenDataModelInvalid": invalid,
            "whenVisible": when, "boundsType": "Absolute", "bounds": rect_str(r)}


def entry(name, kind, data, r, remap=(), **kw):
    return {"version": 2,
            "componentData": {"version": 1, "name": name, "type": kind, "data": data},
            "handle remapping": {"version": 1, "map": [{"key": k, "value": v} for k, v in remap]},
            "bounds": bounds(r, **kw)}


def component(actions, children, colour="00000000"):
    side = {"version": 1, "colour": colour, "image": ""}
    return {"version": 2, "actions": actions,
            "backgroundData": {"version": 1, "focussed": dict(side), "unfocussed": dict(side)},
            "ignoreMousePresses": False, "disableCoarseDataWheel": False, "componentsData": children}


def action(on, handler, extra=""):
    return {"version": 1, "onAction": on, "handler": handler, "handleName": "Data", "additionalData": extra}


def focus_ring(w, h):
    return entry("focus", "Focus", {"version": 1, "backgroundColour": "14ffffff", "outlineColour": FOCUS,
                                    "backgroundInset": 2.0, "outlineThickness": 1.5}, (0, 0, w, h), when="WhenFocussed")


def value_label(colour, height):
    return {"version": 1,
            "textStyle": {"version": 1, "font": {"version": 1, "name": "Titillium Web", "style": "SemiBold", "height": float(height)},
                          "colour": colour, "justification": "horizontallyCentred verticallyCentred", "case": "Original"},
            "type": "Value", "handleName": "Data"}


def button(on, off, handle="Data", button_id=1, group=1):
    return {"version": 2, "onImage": on, "offImage": off, "buttonId": button_id, "numButtonsInGroup": group,
            "handleName": handle, "gestureBehaviour": "Instant"}


def overlay(kind, data_pairs, colour=BG):
    lost = {"version": 1, "onAction": "Focus Lost", "handler": "Focus Lost", "handleName": "Focus Lost", "additionalData": ""}
    data = Pairs([("version", data_pairs[0]), ("version", 1), ("actions", [lost])] + data_pairs[1:])
    comp = component([], [entry("overlay", kind, data, (0, 0, 1280, 800))], colour)
    comp["ignoreMousePresses"] = True
    return comp


def touch_actions(overlay_name, double_click=True):
    acts = [action("Mouse Down", "Q-Link")]
    if double_click:
        acts.append(action("Double Click", "Show Overlay", overlay_name))
    acts.append(action("Enter Pressed", "Show Overlay", overlay_name))
    return acts


# --------------------------------------------------------------------------------------------
# Art
# --------------------------------------------------------------------------------------------

def font(size, medium=False):
    return ImageFont.truetype(FONT_M if medium else FONT, int(size))


def knob_frame(v, bipolar):
    """One knob frame (KNOB x KNOB, RGBA): black body, red arc from the start (or from centre) to the value."""
    k = 4
    s = KNOB * k
    im = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    c = s / 2
    ra = 36.5 * k                     # arc radius
    box = [c - ra, c - ra, c + ra, c + ra]
    d.arc(box, 135, 405, fill=(62, 63, 68, 255), width=int(4.5 * k))
    a0 = 135 + 270 * v
    if bipolar:
        lo, hi = (270, a0) if a0 >= 270 else (a0, 270)
        if hi - lo > 0.4:
            d.arc(box, lo, hi, fill=RED + (255,), width=int(4.5 * k))
    elif v > 0.004:
        d.arc(box, 135, a0, fill=RED + (255,), width=int(4.5 * k))
    rb = 29 * k                       # body
    d.ellipse([c - rb, c - rb, c + rb, c + rb], fill=(12, 12, 14, 255), outline=(60, 61, 66, 255), width=int(1.4 * k))
    rf = 24 * k
    d.ellipse([c - rf, c - rf, c + rf, c + rf], fill=(22, 22, 25, 255))
    rh = 21 * k                       # a soft top highlight on the cap
    hl = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    ImageDraw.Draw(hl).ellipse([c - rh, c - rh - 3 * k, c + rh, c + rh - 3 * k], fill=(40, 41, 46, 90))
    im.alpha_composite(hl)
    ang = math.radians(a0)
    d.line([(c + math.cos(ang) * 8 * k, c + math.sin(ang) * 8 * k), (c + math.cos(ang) * 22 * k, c + math.sin(ang) * 22 * k)],
           fill=BONE + (255,), width=int(3.2 * k))
    return im.resize((KNOB, KNOB), Image.LANCZOS)


def knob_strip(bipolar):
    strip = Image.new("RGBA", (KNOB, KNOB * KNOB_FRAMES), (0, 0, 0, 0))
    for i in range(KNOB_FRAMES):
        strip.paste(knob_frame(i / (KNOB_FRAMES - 1), bipolar), (0, i * KNOB))
    return strip


PILL = (150, 42)


def pill_image(text, on):
    k = 4
    w, h = PILL
    im = Image.new("RGBA", (w * k, h * k), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    if on:
        d.rounded_rectangle([0, 0, w * k - 1, h * k - 1], radius=h * k // 2, fill=RED + (255,), outline=(255, 120, 122, 255), width=2 * k // 2)
        col = (255, 250, 244, 255)
    else:
        d.rounded_rectangle([0, 0, w * k - 1, h * k - 1], radius=h * k // 2, fill=(26, 27, 30, 255), outline=(98, 99, 104, 255), width=int(1.5 * k))
        col = BONE_DIM + (255,)
    d.text((w * k / 2, h * k / 2 + k), text, font=font(19 * k), fill=col, anchor="mm")
    return im.resize((w, h), Image.LANCZOS)


FOOT = (80, 66)
LEVER = (56, 66)


def foot_image(on):
    """A stomp switch with its LED above: red and lit when On."""
    k = 4
    w, h = FOOT
    im = Image.new("RGBA", (w * k, h * k), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    cx = w * k / 2
    ly = 8 * k
    if on:
        glow = Image.new("RGBA", im.size, (0, 0, 0, 0))
        ImageDraw.Draw(glow).ellipse([cx - 10 * k, ly - 10 * k, cx + 10 * k, ly + 10 * k], fill=RED + (110,))
        im.alpha_composite(glow)
    d.ellipse([cx - 6 * k, ly - 6 * k, cx + 6 * k, ly + 6 * k], fill=((255, 90, 92, 255) if on else (70, 24, 26, 255)),
              outline=(20, 20, 22, 255), width=k)
    cy = 41 * k
    d.ellipse([cx - 25 * k, cy - 25 * k, cx + 25 * k, cy + 25 * k], fill=(16, 16, 18, 255), outline=(70, 71, 76, 255), width=2 * k)
    d.ellipse([cx - 20 * k, cy - 20 * k, cx + 20 * k, cy + 20 * k], fill=(168, 170, 176, 255), outline=(98, 100, 106, 255), width=k)
    d.ellipse([cx - 15 * k, cy - 15 * k, cx + 15 * k, cy + 15 * k], fill=(190, 192, 198, 255))
    d.arc([cx - 15 * k, cy - 15 * k, cx + 15 * k, cy + 15 * k], 200, 300, fill=(240, 242, 246, 255), width=2 * k)
    return im.resize((w, h), Image.LANCZOS)


def lever_image(on):
    """A mini toggle: nut and a bat, up = On."""
    k = 4
    w, h = LEVER
    im = Image.new("RGBA", (w * k, h * k), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    cx, cy = w * k / 2, h * k / 2
    pts = [(cx + math.cos(math.radians(a)) * 20 * k, cy + math.sin(math.radians(a)) * 20 * k) for a in range(0, 360, 60)]
    d.polygon(pts, fill=(150, 152, 158, 255), outline=(80, 82, 88, 255))
    d.ellipse([cx - 12 * k, cy - 12 * k, cx + 12 * k, cy + 12 * k], fill=(26, 27, 30, 255), outline=(100, 101, 106, 255), width=k)
    ty = cy + (-22 if on else 22) * k
    d.line([(cx, cy), (cx, ty)], fill=(206, 208, 214, 255), width=9 * k)
    d.ellipse([cx - 7 * k, ty - 7 * k, cx + 7 * k, ty + 7 * k], fill=((226, 38, 43, 255) if on else (206, 208, 214, 255)))
    return im.resize((w, h), Image.LANCZOS)


# --------------------------------------------------------------------------------------------
# Skin, page, controls
# --------------------------------------------------------------------------------------------

class Skin:
    def __init__(self, params):
        self.params = params["params"]
        self.index = {p["name"]: p["index"] for p in self.params}
        self.images = {}      # file name -> PIL image
        self.defs = {}        # component name -> definition, in order of first use

    def p(self, name):
        return self.params[self.index[name]]

    def image(self, file, make):
        if file not in self.images:
            self.images[file] = make()
        return file

    def define(self, name, build):
        if name not in self.defs:
            self.defs[name] = build()
        return name

    def definitions(self):
        defs = [{"key": k, "value": v} for k, v in self.defs.items()]
        defs.append({"key": "knob overlay", "value": overlay("KnobOverlay", [
            2, ("overlayType", "Knob With Header"), ("scaleType", "Linear"), ("polarityType", "Unipolar"),
            ("showMinusSign", True), ("handleName", "Data")])})
        defs.append({"key": "knob overlay bipolar", "value": overlay("KnobOverlay", [
            2, ("overlayType", "Knob With Header"), ("scaleType", "Linear"), ("polarityType", "Bipolar"),
            ("showMinusSign", True), ("handleName", "Data")])})
        defs.append({"key": "menu overlay", "value": overlay("MenuOverlay", [1, ("withNumbers", False), ("handleName", "Data")])})
        return defs


class Page:
    """One 1280 x 628 page. Art is drawn at 2x into self.art and scaled down on save."""

    def __init__(self, skin, background):
        self.skin = skin
        self.background = background
        self.entries = [entry("background", "Image", {"version": 2, "imageType": "Regular", "colour": "0", "image": background},
                              (0, 0, 1280, 628))]
        self.art = Image.new("RGB", (1280 * SS, 628 * SS), GRAPHITE)
        self.d = ImageDraw.Draw(self.art)
        self.cells = {}
        self.mock = []

    # -- drawing helpers (1x coordinates)
    def rrect(self, r, radius, fill, outline=None, width=1):
        x, y, w, h = r
        self.d.rounded_rectangle([x * SS, y * SS, (x + w) * SS, (y + h) * SS], radius=radius * SS, fill=fill, outline=outline,
                                 width=int(width * SS))

    def text(self, xy, s, size, fill, anchor="mm", medium=False, tracking=0.0):
        if tracking:
            f = font(size * SS, medium)
            total = sum(self.d.textlength(ch, font=f) for ch in s) + tracking * SS * (len(s) - 1)
            x = xy[0] * SS - (total / 2 if anchor[0] == "m" else 0)
            for ch in s:
                self.d.text((x, xy[1] * SS), ch, font=f, fill=fill, anchor="l" + anchor[1])
                x += self.d.textlength(ch, font=f) + tracking * SS
        else:
            self.d.text((xy[0] * SS, xy[1] * SS), s, font=font(size * SS, medium), fill=fill, anchor=anchor)

    def planchette(self, cx, cy, s):
        """The header motif: a ouija planchette, drawn as a red outline with a lens window."""
        w = 3.0 * SS
        pts = []
        for a in range(-60, 241, 6):          # round end
            pts.append(((cx + math.cos(math.radians(a + 90)) * 30 * s) * SS, (cy + 8 * s + math.sin(math.radians(a + 90)) * 26 * s) * SS))
        pts = [(x, y) for x, y in pts]
        tip = [((cx) * SS, (cy - 34 * s) * SS)]
        shape = [tip[0]] + [((cx + math.cos(math.radians(a)) * 30 * s) * SS, (cy + 8 * s + math.sin(math.radians(a)) * 26 * s) * SS)
                            for a in range(-35, 216, 5)]
        self.d.polygon(shape, outline=RED, fill=GRAPHITE, width=int(w))
        r = 10 * s
        self.d.ellipse([(cx - r) * SS, (cy + 6 * s - r) * SS, (cx + r) * SS, (cy + 6 * s + r) * SS], outline=BONE, width=int(2.2 * SS))

    def header(self):
        self.text((28, 38), "HIDDEN MESSAGEZ", 44, BONE, anchor="lm", tracking=1.5)
        self.text((30, 70), "CRATE-DUG FILTH • MADE FOR MPC", 15, BONE_DIM, anchor="lm", tracking=1.2, medium=True)
        self.planchette(1226, 42, 0.9)
        self.d.line([(28 * SS, 84 * SS), (1252 * SS, 84 * SS)], fill=RED, width=int(1.6 * SS))

    def card(self, x, y, w, h, title):
        self.rrect((x, y, w, h), 14, CARD, CARD_EDGE, 1.2)
        self.text((x + w / 2, y + 20), title, 17, BONE_DIM, tracking=3.0)

    def group_rect(self, names):
        rects = [self.cells[n] for n in names if n]
        x0, y0 = min(r[0] for r in rects), min(r[1] for r in rects)
        x1, y1 = max(r[0] + r[2] for r in rects), max(r[1] + r[3] for r in rects)
        return [x0 - MARGIN, y0 - MARGIN, x1 - x0 + 2 * MARGIN, y1 - y0 + 2 * MARGIN]

    def _place(self, name, comp, cell):
        self.cells[name] = list(cell)
        self.entries.append(entry(name, comp, {"version": 1, "handleName": "Data"}, cell,
                                  [("Data", "Parameter %d" % self.skin.index[name])], focus="Yes", invalid="Hide"))

    def knob(self, name, label, cell, bipolar=False):
        """cell = (x, y, w, h): knob on top, value pill under it, the printed name under that."""
        x, y, w, h = cell
        par = self.skin.p(name)
        strip = self.skin.image("knob_bi.png" if bipolar else "knob.png", lambda: knob_strip(bipolar))
        kx, pill_w, pill_h = (w - KNOB) / 2, 104, 22
        pill = ((w - pill_w) / 2, KNOB + 2, pill_w, pill_h)
        variant = "knob overlay bipolar" if bipolar else "knob overlay"

        def build():
            knob = {"version": 2, "knobType": "FilmStrip", "filmStrip": strip, "numFrames": KNOB_FRAMES, "invert": False, "handleName": "Data"}
            return component(touch_actions(variant),
                             [focus_ring(w, h), entry("knob", "Knob", knob, (kx, 0, KNOB, KNOB)),
                              entry("value", "Label", value_label(VALUE, 20), pill)])

        self._place(name, self.skin.define("knob_%dx%d_%s" % (w, h, "bi" if bipolar else "uni"), build), cell)
        self.rrect((x + pill[0], y + pill[1], pill_w, pill_h), 7, (12, 12, 14), (52, 53, 58), 1)
        self.text((x + w / 2, y + KNOB + 2 + pill_h + 14), label, 19, BONE, tracking=1.4)
        self.mock.append(dict(sprite=strip, frames=KNOB_FRAMES, frame=round(par["default"] * (KNOB_FRAMES - 1)),
                              r=[x + kx, y, KNOB, KNOB]))
        self.mock.append(dict(text=par["display"], r=[x + pill[0], y + pill[1], pill_w, pill_h]))

    def toggle(self, name, label, cell):
        """A latching pill button: outline when Off, red when On (the name is printed on it)."""
        x, y, w, h = cell
        par = self.skin.p(name)
        slug = "".join(ch if ch.isalnum() else "_" for ch in label.lower())
        on = self.skin.image("pill_%s_on.png" % slug, lambda: pill_image(label, True))
        off = self.skin.image("pill_%s_off.png" % slug, lambda: pill_image(label, False))
        bx = (w - PILL[0]) / 2

        def build():
            return component(touch_actions("menu overlay", double_click=False),
                             [focus_ring(w, h), entry("button", "Button", button(on, off), (bx, (h - PILL[1]) / 2) + PILL)])

        self._place(name, self.skin.define("pill_%s_%dx%d" % (slug, w, h), build), cell)
        self.mock.append(dict(sprite=on if par["default"] >= 0.5 else off, r=[x + bx, y + (h - PILL[1]) / 2, PILL[0], PILL[1]]))

    def _image_toggle(self, name, cell, kind, size, mk, on_file, off_file):
        x, y, w, h = cell
        par = self.skin.p(name)
        on = self.skin.image(on_file, lambda: mk(True))
        off = self.skin.image(off_file, lambda: mk(False))
        bx = (w - size[0]) / 2

        def build():
            return component(touch_actions("menu overlay", double_click=False),
                             [focus_ring(w, h), entry("button", "Button", button(on, off), (bx, 0) + size)])

        self._place(name, self.skin.define("%s_%dx%d" % (kind, w, h), build), cell)
        self.mock.append(dict(sprite=on if par["default"] >= 0.5 else off, r=[x + bx, y, size[0], size[1]]))

    def foot(self, name, label, cell):
        self._image_toggle(name, cell, "foot", FOOT, foot_image, "foot_on.png", "foot_off.png")
        x, y, w, h = cell
        self.text((x + w / 2, y + h + 12), label, 17, BONE, tracking=2.0)

    def lever(self, name, label, cell):
        self._image_toggle(name, cell, "lever", LEVER, lever_image, "lever_on.png", "lever_off.png")
        x, y, w, h = cell
        self.text((x + w / 2, y + h + 12), label, 17, BONE, tracking=2.0)

    def jack(self, cx, label):
        self.d.rectangle([(cx - 15) * SS, 4 * SS, (cx + 15) * SS, 24 * SS], fill=(150, 152, 158), outline=(80, 82, 88), width=SS)
        self.d.rectangle([(cx - 9) * SS, 8 * SS, (cx + 9) * SS, 24 * SS], fill=(40, 41, 45))
        self.text((cx, 38), label, 12, BONE_DIM, tracking=1.5, medium=True)

    def screw(self, cx, cy):
        r = 7 * SS
        self.d.ellipse([cx * SS - r, cy * SS - r, cx * SS + r, cy * SS + r], fill=(112, 114, 120), outline=(60, 61, 66), width=SS)
        self.d.line([(cx - 4) * SS, (cy + 1) * SS, (cx + 4) * SS, (cy - 1) * SS], fill=(40, 41, 45), width=2 * SS) if False else             self.d.line([((cx - 4) * SS, (cy + 1) * SS), ((cx + 4) * SS, (cy - 1) * SS)], fill=(40, 41, 45), width=2 * SS)

    def save_background(self, out):
        self.art.resize((1280, 628), Image.LANCZOS).save(out, optimize=True)


def face_page(skin):
    """An upright stompbox (two strips) with an outboard panel beside it. One Q-Link column per strip."""
    pg = Page(skin, "bg_face.png")
    px, pw = 280, 420                       # the pedal
    ox, ow = 740, 260                       # the outboard panel (ours, not on the pedal)
    pg.rrect((px, 14, pw, 606), 26, (33, 34, 38), (84, 85, 91), 2)
    pg.rrect((px + 8, 22, pw - 16, 590), 20, None, (22, 23, 26), 2)
    for sx, sy in ((px + 20, 34), (px + pw - 20, 34), (px + 20, 600), (px + pw - 20, 600)):
        pg.screw(sx, sy)
    pg.jack(px + 70, "IN")
    pg.jack(px + pw / 2, "9V DC")
    pg.jack(px + pw - 70, "OUT")
    pg.planchette(px + pw / 2, 76, 0.62)
    pg.text((px + pw / 2, 106), "HIDDEN MESSAGEZ", 25, BONE, tracking=2.0)
    pg.d.line([((px + 40) * SS, 122 * SS), ((px + pw - 40) * SS, 122 * SS)], fill=RED, width=int(1.6 * SS))
    pg.text((px + pw / 2, 606), "CRATE-DUG FILTH \u2022 MADE FOR MPC", 11, BONE_DIM, tracking=1.2, medium=True)
    pg.rrect((ox, 40, ow, 580), 16, (26, 27, 30), CARD_EDGE, 1.2)
    pg.text((ox + ow / 2, 62), "OUTBOARD", 16, BONE_DIM, tracking=3.0)
    cw, ch = 150, 124
    tops = [132, 256, 380]
    c1, c2, c3 = px + 105, px + pw - 105, ox + ow / 2
    foot_y = 508
    col = []
    for cx, knobs, sw in ((c1, [("Size", "SIZE"), ("Chaos", "CHAOS"), ("Mix", "MIX")], ("foot", "Engage", "ENGAGE")),
                          (c2, [("Feedback", "FEEDBACK"), ("Tone", "TONE"), ("Smear", "SMEAR")], ("foot", "Chaos Mode", "CHAOS MODE")),
                          (c3, [("Level", "LEVEL"), ("Reverse", "REVERSE"), ("Jump", "JUMP")], ("lever", "Sync", "SYNC"))):
        names = []
        for (name, label), top in zip(knobs, tops):
            pg.knob(name, label, (cx - cw / 2, top, cw, ch), bipolar=(name == "Tone"))
            names.append(name)
        if sw[0] == "foot":
            pg.foot(sw[1], sw[2], (cx - 40, foot_y, 80, 66))
        else:
            pg.lever(sw[1], sw[2], (cx - 28, foot_y, 56, 66))
        names.append(sw[1])
        col.append(names)
    pg.q = col
    pg.groups = [pg.group_rect(g) for g in col]
    return pg


# --------------------------------------------------------------------------------------------

def qlink_map(skin, groups, direction="Column"):
    """groups[g][i] is the i-th control of the g-th bank of four."""
    out = {}
    for g in range(4):
        for i in range(4):
            name = groups[g][i] if g < len(groups) and i < len(groups[g]) else None
            q = (13 + g - 4 * i) if direction == "Column" else (13 - 4 * g + i)
            out[q] = skin.index[name] if name else -1
    return {"Q-Link %d" % q: out[q] for q in range(1, 17)}


def build(params_path):
    with open(params_path, encoding="utf-8") as fh:
        skin = Skin(json.load(fh))
    face = face_page(skin)
    tabs = [{"version": 1, "tabName": "PEDAL", "fnKeyIndex": 0, "fnKeySubIndex": 0,
             "componentDefinition": component([], face.entries, BG),
             "qlinkBoundsData": [rect_str(g) for g in face.groups]}]
    replacements = []
    for p in skin.params:
        if p["kind"] == "bool":
            replacements.append({"key": "Parameter %d" % p["index"], "value": ["Off", "On"]})
        elif p["kind"] == "choice":
            replacements.append({"key": "Parameter %d" % p["index"], "value": list(p["choices"])})
    tui = {"pageData": {"version": 1,
                        "componentDefinitions": {"version": 2, "importFiles": [], "localComponentDefinitions": skin.definitions()},
                        "replacementStrings": replacements,
                        "info": {"version": 1, "type": "CompleteDescription"},
                        "tabs": tabs}}
    qlinks = {"version": 4, "info": {"version": 1, "type": "CompleteDescription"},
              "Screen Mode Q-Links": {"version": 4, "map": [
                  {"Tab": 1, "SubTab": 1, "Bank Direction": "Column", "Q-Links": qlink_map(skin, face.q)}]},
              "Program Mode Q-Links": qlink_map(skin, face.q)}
    return skin, tui, qlinks, face


def add_bent(skin, tui, qlinks):
    """The BENT tab (F2): the circuit-bent board, its eight controls, two Q-Link columns."""
    def H(name):
        return "Parameter %d" % skin.index[name]

    defs, children, rects = bent_board.tui_page(bent_spec.SPEC, H)
    for name, d in defs.items():
        skin.defs.setdefault(name, d)
    background = entry("background", "Image", {"version": 2, "imageType": "Regular", "colour": "0", "image": "bg_bent.png"},
                       (0, 0, 1280, 628))
    page = tui["pageData"]
    page["componentDefinitions"]["localComponentDefinitions"] = skin.definitions()
    page["tabs"].append({"version": 1, "tabName": "BENT", "fnKeyIndex": 1, "fnKeySubIndex": 0,
                         "componentDefinition": component([], [background] + children, BG),
                         "qlinkBoundsData": rects})
    qlinks["Screen Mode Q-Links"]["map"].append(
        {"Tab": 2, "SubTab": 1, "Bank Direction": "Column",
         "Q-Links": qlink_map(skin, bent_spec.qlink_columns(bent_spec.SPEC), "Column")})


def bent_images():
    images = {"bg_bent.png": bent_board.render_page(bent_spec.SPEC)}
    images.update(bent_board.make_assets(bent_spec.SPEC))
    return images


def write_skin(skin, tui, face, out, bent):
    if os.path.isdir(out):
        shutil.rmtree(out)
    os.makedirs(out)
    with open(os.path.join(out, "TUI.json"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(emit(tui) + "\n")
    with open(os.path.join(out, "Q-Links.json"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(emit(skin.qlinks) + "\n")
    face.save_background(os.path.join(out, face.background))
    for f, im in sorted(skin.images.items()):
        if f in bent:
            sys.exit("make_skin: image %s clashes with the BENT page" % f)
        im.save(os.path.join(out, f), optimize=True)
    for f, im in sorted(bent.items()):
        im.save(os.path.join(out, f), optimize=True)
    tabs = tui["pageData"]["tabs"]
    controls = sum(len(t["componentDefinition"]["componentsData"]) - 1 for t in tabs)
    print("skin: %d controls on %d tabs, %d images -> %s" % (controls, len(tabs), len(skin.images) + len(bent) + 1, out))


def render(page):
    im = page.art.resize((1280, 628), Image.LANCZOS).convert("RGBA")
    draw = ImageDraw.Draw(im, "RGBA")
    f = ImageFont.truetype(FONT, 17)
    for m in page.mock:
        x, y, w, h = m["r"]
        if "sprite" in m:
            sheet = page.skin.images[m["sprite"]]
            frames = m.get("frames", 1)
            fh = sheet.height // frames
            k = min(max(int(m.get("frame", 0)), 0), frames - 1)
            im.alpha_composite(sheet.crop((0, k * fh, sheet.width, (k + 1) * fh)), (int(round(x)), int(round(y))))
        else:
            draw.text((x + w / 2, y + h / 2), m["text"], font=f, fill=BONE + (255,), anchor="mm")
    for g in page.groups:
        x, y, w, h = g
        draw.rounded_rectangle([x, y, x + w, y + h], radius=8, outline=(255, 162, 26, 255), width=3)
    return im


def render_bent(bent):
    from PIL import ImageDraw as ID
    im = bent_board.page_with_widgets(bent["bg_bent.png"], bent_spec.SPEC, bent, bent_spec.DEMO)
    draw = ID.Draw(im)
    for r in bent_board.qlink_rects():
        x, y, w, h = (float(v) for v in r.split())
        draw.rounded_rectangle([x, y, x + w, y + h], radius=8, outline=(255, 162, 26, 255), width=3)
    return im


def main():
    ap = argparse.ArgumentParser(description="Write the skin of Hidden Messagez.")
    ap.add_argument("params", help="build/params.json (host_sim dump)")
    ap.add_argument("out", help="skins folder to write (TUI.json, Q-Links.json, images)")
    ap.add_argument("--preview", help="folder for the page previews")
    a = ap.parse_args()
    if not os.path.isfile(a.params):
        sys.exit("make_skin: %s is missing (run python tools/build_all.py)" % a.params)
    skin, tui, qlinks, face = build(a.params)
    skin.qlinks = qlinks
    add_bent(skin, tui, qlinks)
    bent = bent_images()
    write_skin(skin, tui, face, a.out, bent)
    if a.preview:
        os.makedirs(a.preview, exist_ok=True)
        render(face).convert("RGB").save(os.path.join(a.preview, "%s - PEDAL.png" % PRODUCT))
        render_bent(bent).convert("RGB").save(os.path.join(a.preview, "%s - BENT.png" % PRODUCT))
        print("previews -> %s" % a.preview)


if __name__ == "__main__":
    main()
