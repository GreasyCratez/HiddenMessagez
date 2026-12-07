#!/usr/bin/env python3
"""fs_lab.py - the Freakshow wave's shared skin kit: "freak lab hardware" (GreasyCratez, 2026-12-06).

The same file (with fs_art.py) is copied into the tools/ folder of every Freakshow tribute plugin (Skullcrushz,
Night Terrorz, Weepz, Riftz, Tapewormz, Hidden Messagez, Tire Firez). Keep the copies identical. Each plugin's
make_skin.py is only a SPEC (parameters, columns, the side module, a colour theme, a mascot) handed to run().

The layout is still the family's two-part PEDAL page: the main unit on the left, the hidden / outboard controls in a
side module on the right of the same screen, Q-Links in vertical columns (one per strip of the main unit, then one for
the module; at most four columns, at most four controls each).

The look is a tribute to the lowbrow lab-equipment style of the plugins these effects honour, drawn from scratch:
  * the main unit is a moulded plastic box in a dark rubber frame, shaded as a 3D render (fs_art.lit): a coloured top
    panel with chunky skirted knobs, a hero dial ringed with little mood icons, value counters in black windows;
    below it slide switches with lamp legends, tape-deck keys, and a window holding a cartoon illustration;
  * the side module bolts on at the right: a hooded mini monitor showing the mascot, the nameplate with a wonky
    wordmark, a caption display, label-maker notes, and the outboard parameters as LCD bar faders;
  * something alive hangs out of the module (tentacle, worm, drips, bones), and the page behind is dark with neon
    light streaks, like a product photo;
  * every illustration and creature is original and drawn by code (fs_art.py). No brand names, logos or copied art.

Fonts (tools/fonts, all SIL Open Font License 1.1): Barlow Condensed Bold Italic and Barlow Semi Condensed (panel
print), Archivo Black (wordmark), Bangers (comic lettering), Silkscreen (LCD text).
The MPC draws live values itself in Titillium Web; they sit in the counter windows and on the LCD.

The BENT page of this wave is "the mod bay" (fs_bent.py, also shared): the same hardware with its lid off, a patch
module and a specimen tank. It reads SPEC["bent"].

Entry point: run(SPEC) parses the usual make_skin.py arguments (params.json, out dir, --preview, --screenshot)
and writes TUI.json, Q-Links.json, every PNG and the offline previews (PEDAL + BENT).
"""
import argparse
import json
import math
import os
import random
import re
import shutil
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps
from scipy import ndimage

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.environ.get("MPC_SDK") or os.path.join(HERE, "..", "..", ".."), "tools"))
from gen_ui import (Obj, obj, dump_json, entry, component_definition, action, knob_filmstrip_data,  # noqa: E402
                    button_data, knob_overlay_data, overlay_component)
import fs_art      # noqa: E402
from fs_art import bump, lit, shade  # noqa: E402

FONTS = os.path.join(HERE, "fonts")
F_LAB = os.path.join(FONTS, "BarlowCondensed-BoldItalic.ttf")
F_TXT = os.path.join(FONTS, "BarlowSemiCondensed-SemiBold.ttf")
F_WORD = os.path.join(FONTS, "ArchivoBlack-Regular.ttf")
F_PIX = os.path.join(FONTS, "Silkscreen-Regular.ttf")
F_PIXB = os.path.join(FONTS, "Silkscreen-Bold.ttf")
FONT_NAME = "Titillium Web"

W, HT = 1280, 628
S = 2                                   # supersampling of the page artwork

# ---- geometry (page pixels) -----------------------------------------------------------------------------------------
UNIT = (14, 10, 606, 608)               # main unit x, y, w, h
BEZ = 13                                # rubber frame
COLW = 190
COL_X = [UNIT[0] + BEZ + 5 + COLW // 2 + COLW * c for c in range(3)]      # 127, 317, 507
PANEL = (35, 31, 564, 292)              # coloured top panel
CELL_W = 172
KNOB, HERO = 76, 88                     # one film-strip frame stays under 32 KB (PNG's window), so strips stay small
HERO_DY = 66 - HERO // 2                # the hero dial's centre is 66 px below its cell top
CELL_H, HERO_H = 120, 158               # knob + label + counter
ROWS = [45, 187]                        # cell tops, columns B and C
A_ROWS = [37, 199]                      # cell tops, column A (hero dial, then a knob)
CNT_W, CNT_H = 86, 22                   # value counter window
SLOT = [333, 467]                       # the two lower slots (switches, keys, the picture window)
LEV_W, LEV_H = 104, 38
KEY_W, KEY_H = 128, 66
ART_BOTTOM = 595

MOD_X, MOD_Y, MOD_W = 652, 10, 614      # side module
HOOD = (MOD_X + 18, MOD_Y + 16, 262, 214)
WELL = (HOOD[0] + 24, HOOD[1] + 18, 214, 168)
SCREEN = (WELL[0] + 8, WELL[1] + 8, 198, 152)
PLATE = (MOD_X + 294, MOD_Y + 18, 302, 216)
CAPBOX = (PLATE[0], PLATE[1] + 126, PLATE[2], 28)
BARS_X, BARS_Y, BARS_W = MOD_X + 18, MOD_Y + 244, MOD_W - 36
BAR_ROW = 44
BAR_DX, BAR_W, BAR_H = 122, 272, 30     # the bar inside its row (272 x 30 x 4 bytes < 32 KB a frame)
VAL_DX, VAL_W = 404, 150

INK = (22, 18, 20)
PAPER = (238, 232, 214)


# ---------------------------------------------------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------------------------------------------------
def font(path, size):
    return ImageFont.truetype(path, int(round(size)))


def rgba(rgb, a=255):
    return tuple(int(v) for v in rgb[:3]) + (int(a),)


def argb(rgb, a=255):
    return "%02x%02x%02x%02x" % (a, rgb[0], rgb[1], rgb[2])


def mix(c1, c2, t):
    return tuple(int(round(c1[i] + (c2[i] - c1[i]) * t)) for i in range(3))


def lum(c):
    return 0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2]


def ink_on(c):
    return INK if lum(c) > 118 else PAPER


def layer(size):
    return Image.new("RGBA", size, (0, 0, 0, 0))


def down(im, w, h):
    return im.resize((w, h), Image.LANCZOS)


def strip_of(images):
    w, h = images[0].size
    s = Image.new("RGBA", (w, h * len(images)), (0, 0, 0, 0))
    for k, im in enumerate(images):
        s.paste(im, (0, k * h))
    return s


def frame(img, k, frames):
    hh = img.height // frames
    return img.crop((0, k * hh, img.width, (k + 1) * hh))


def slug(name):
    return name.lower().replace(" ", "_")


def ptext(d, x, y, txt, path, size, fill, anchor="mm", track=0.0, k=S):
    """Printed text at page position (x, y) on a canvas scaled by k; `track` adds letter spacing in page pixels."""
    f = font(path, size * k)
    if not track:
        d.text((x * k, y * k), txt, font=f, fill=fill, anchor=anchor)
        return
    ws = [f.getlength(c) for c in txt]
    total = sum(ws) + track * k * (len(txt) - 1)
    cx = x * k - (total / 2 if anchor[0] == "m" else total if anchor[0] == "r" else 0)
    for c, wd in zip(txt, ws):
        d.text((cx, y * k), c, font=f, fill=fill, anchor="l" + anchor[1])
        cx += wd + track * k


def to_img(rgb, alpha):
    return Image.fromarray(np.dstack([np.clip(rgb, 0, 255), alpha]).astype(np.uint8), "RGBA")


THEME = dict(body=(230, 224, 206), bezel=(40, 38, 40), panel=(124, 214, 188), module=(150, 158, 140), hood=(34, 34, 36),
             lcd=(255, 92, 150), lcd_bg=(16, 16, 18), page=(10, 9, 14), streaks=[(255, 70, 150), (70, 190, 255)],
             knobs=[((44, 40, 42), (232, 226, 208)), ((44, 40, 42), (214, 70, 60)), ((44, 40, 42), (240, 196, 70))],
             hero=((236, 230, 212), (214, 70, 60)), key=(232, 226, 208), lamp=(255, 60, 50), lamps={}, icons="faces",
             creature=("tentacle", [(110, 196, 160), (250, 214, 200)]), crt=(210, 228, 208))


def theme_of(spec):
    th = dict(THEME, **spec.get("theme", {}))
    th.setdefault("ink_panel", ink_on(th["panel"]))
    th.setdefault("ink_body", ink_on(th["body"]))
    th.setdefault("ink_module", ink_on(th["module"]))
    return th


# ---------------------------------------------------------------------------------------------------------------------
# Slab: one piece of moulded hardware (height map + colour map, local coordinates in page pixels)
# ---------------------------------------------------------------------------------------------------------------------
class Slab:
    def __init__(self, w, h, k=S):
        self.w, self.h, self.k = w, h, k
        self.H = np.zeros((h * k, w * k), np.float32)
        self.A = np.zeros((h * k, w * k, 3), np.float32)

    def m(self, fn):
        im = Image.new("L", (self.w * self.k, self.h * self.k), 0)
        fn(ImageDraw.Draw(im))
        return np.asarray(im) > 127

    def rr(self, box, r):
        x, y, w, h = box
        k = self.k
        return self.m(lambda d: d.rounded_rectangle([x * k, y * k, (x + w) * k - 1, (y + h) * k - 1], radius=int(r * k), fill=255))

    def circ(self, cx, cy, r):
        k = self.k
        return self.m(lambda d: d.ellipse([(cx - r) * k, (cy - r) * k, (cx + r) * k, (cy + r) * k], fill=255))

    def up(self, m, hgt, bev, col=None):
        self.H += bump(m, hgt * self.k, bev * self.k)
        if col is not None:
            self.A[m] = col

    def dn(self, m, depth, bev, col=None):
        self.H -= bump(m, depth * self.k, bev * self.k)
        if col is not None:
            self.A[m] = col

    def render(self, body, amb=0.56, gloss=0.10, shin=14, ao=0.2, grain=2.0, seed=1):
        rgb = lit(self.A, self.H, amb, gloss, shin, ao, ao_r=4.0 * self.k)
        if grain:
            n = ndimage.gaussian_filter(np.random.default_rng(seed).normal(0, grain, self.H.shape).astype(np.float32), 0.7) * 1.6
            rgb = rgb + n[..., None]
        return to_img(rgb, body.astype(np.uint8) * 255)


# ---------------------------------------------------------------------------------------------------------------------
# Control sprites
# ---------------------------------------------------------------------------------------------------------------------
def knob_strip(size, cap, skirt, frames=101, sweep=135.0):
    """A chunky knob seen from above: flared coloured skirt, domed cap, painted pointer. Light stays put."""
    k = 4
    n = size * k
    c = (n - 1) / 2.0
    yy, xx = np.mgrid[0:n, 0:n].astype(np.float32)
    r = np.hypot(xx - c, yy - c) / (n / 2.0)
    Rs, Rc = 0.95, 0.67
    capm = r < Rc
    sk = np.clip((Rs - r) / (Rs - Rc), 0, 1)
    H = np.where(capm, 0.075 * n + bump(capm, 0.15 * n, 0.045 * n) + 0.03 * n * np.sqrt(np.clip(1 - (r / Rc) ** 2, 0, 1)),
                 0.075 * n * np.sqrt(sk))
    A = np.where(capm[..., None], np.array(cap, np.float32), np.array(skirt, np.float32))
    A = np.where(((r > Rc) & (r < Rc + 0.035))[..., None], A * 0.55, A)             # seam under the cap
    sh, sp = shade(H, amb=0.5, gloss=0.42, shin=26)
    off = int(0.035 * n)                                                           # the cap's shadow on the skirt
    cast = np.zeros_like(r, bool)
    cast[off:, off:] = capm[:-off, :-off]
    sh = sh * np.where(cast & ~capm, 0.72, 1.0)
    alpha = (r < Rs).astype(np.uint8) * 255
    pcol = np.array((246, 242, 232) if lum(cap) < 120 else (26, 22, 24), np.float32)
    out = []
    for fi in range(frames):
        a = math.radians(-sweep + 2 * sweep * fi / max(frames - 1, 1) - 90)
        pm = Image.new("L", (n, n), 0)
        r0, r1 = 0.2 * Rc * n / 2, 0.9 * Rc * n / 2
        ImageDraw.Draw(pm).line([(c + r0 * math.cos(a), c + r0 * math.sin(a)), (c + r1 * math.cos(a), c + r1 * math.sin(a))],
                                fill=255, width=int(0.062 * n))
        Af = np.where((np.asarray(pm) > 127)[..., None], pcol, A)
        out.append(down(to_img(Af * sh[..., None] + sp[..., None], alpha), size, size))
    return strip_of(out)


def lever_strip(n, cap):
    """Slide switch cap at n positions (the slot is part of the background)."""
    k, cw, ch = 3, 40, 30
    out = []
    for i in range(n):
        x = 3 + int(round(i * (LEV_W - cw - 6) / (n - 1)))
        sl = Slab(LEV_W, LEV_H, k)
        body = sl.rr((x, 4, cw, ch), 5)
        sl.up(body, 6, 4, cap)
        for g in range(4):
            sl.dn(sl.rr((x + 9 + g * 6.4, 8, 2.4, ch - 8), 1), 1.6, 1.0, mix(cap, (0, 0, 0), 0.25))
        img = sl.render(body, gloss=0.2, shin=20, ao=0.1, grain=0)
        shd = layer(img.size)
        ImageDraw.Draw(shd).rounded_rectangle([(x + 3) * k, 9 * k, (x + cw + 4) * k, (4 + ch + 4) * k], radius=5 * k, fill=(0, 0, 0, 150))
        shd = shd.filter(ImageFilter.GaussianBlur(2.2 * k))
        shd.alpha_composite(img)
        out.append(down(shd, LEV_W, LEV_H))
    return strip_of(out)


def key_img(w, h, cap, lamp, label, on, small=False):
    """A tape-deck key with a lamp window; pressed and lit when on."""
    k = 3
    sl = Slab(w, h, k)
    dy = 2 if on else 0
    body = sl.rr((2, 2 + dy, w - 4, h - 7), 6 if small else 8)
    sl.up(body, 3 if on else 7, 4 if small else 5, mix(cap, (0, 0, 0), 0.07) if on else cap)
    lcol = lamp if on else mix(lamp, (20, 14, 16), 0.72)
    if small:
        lbox = None
        if on:
            sl.A[body] = mix(cap, lamp, 0.78)
    else:
        lbox = (w / 2 - 24, 10 + dy, 48, 9)
        sl.dn(sl.rr(lbox, 3), 1.4, 1.2, lcol)
    img = sl.render(body, gloss=0.22, shin=18, ao=0.1, grain=0)
    shd = layer(img.size)
    ImageDraw.Draw(shd).rounded_rectangle([4 * k, 6 * k, (w - 1) * k, (h - 1) * k], radius=8 * k, fill=(0, 0, 0, 90 if on else 150))
    shd = shd.filter(ImageFilter.GaussianBlur(1.6 * k))
    shd.alpha_composite(img)
    d = ImageDraw.Draw(shd)
    if on and lbox:
        g = layer(img.size)
        ImageDraw.Draw(g).rounded_rectangle([(lbox[0] - 4) * k, (lbox[1] - 4) * k, (lbox[0] + lbox[2] + 4) * k, (lbox[1] + lbox[3] + 4) * k],
                                            radius=6 * k, fill=rgba(lamp, 170))
        shd.alpha_composite(g.filter(ImageFilter.GaussianBlur(3.5 * k)))
        d = ImageDraw.Draw(shd)
        d.rounded_rectangle([(lbox[0] + 3) * k, (lbox[1] + 2) * k, (lbox[0] + lbox[2] - 3) * k, (lbox[1] + lbox[3] - 2) * k],
                            radius=2 * k, fill=rgba(mix(lamp, (255, 255, 255), 0.6)))
    tcol = ink_on(mix(cap, lamp, 0.78) if (small and on) else cap)
    if small:
        ptext(d, w / 2, h / 2 - 2 + dy, label, F_LAB, 20, rgba(tcol), k=k)
    else:
        ptext(d, w / 2, h / 2 + 8 + dy, label, F_LAB, 19, rgba(tcol), track=0.8, k=k)
    return down(shd, w, h)


def legend_img(text, on, w, h, ink, lamp):
    """A little lamp over a printed legend; the lamp of the chosen position is lit."""
    k = 3
    im = layer((w * k, h * k))
    cx, cy = w / 2, 8
    if on:
        g = layer(im.size)
        ImageDraw.Draw(g).ellipse([(cx - 9) * k, (cy - 9) * k, (cx + 9) * k, (cy + 9) * k], fill=rgba(lamp, 190))
        im.alpha_composite(g.filter(ImageFilter.GaussianBlur(3 * k)))
    d = ImageDraw.Draw(im)
    d.ellipse([(cx - 5.5) * k, (cy - 5.5) * k, (cx + 5.5) * k, (cy + 5.5) * k], fill=(24, 22, 24, 255))
    d.ellipse([(cx - 4) * k, (cy - 4) * k, (cx + 4) * k, (cy + 4) * k], fill=rgba(lamp if on else mix(lamp, (26, 18, 20), 0.74)))
    d.ellipse([(cx - 2.6) * k, (cy - 3) * k, (cx - 0.4) * k, (cy - 0.8) * k], fill=(255, 255, 255, 200 if on else 60))
    ptext(d, cx, 24, text, F_LAB, 16, rgba(ink, 255 if on else 150), track=0.3, k=k)
    return down(im, w, h)


def bar_strip(lcd, frames=101, seg=34):
    """LCD bar fader: lit segments up to the value, a bright head."""
    k = 2
    out = []
    dim = mix(lcd, (0, 0, 0), 0.82)
    for fi in range(frames):
        nlit = int(round(fi / (frames - 1) * seg))
        im = layer((BAR_W * k, BAR_H * k))
        glow = layer(im.size)
        d, dg = ImageDraw.Draw(im), ImageDraw.Draw(glow)
        for i in range(seg):
            x0 = (3 + i * (BAR_W - 6) / seg) * k
            x1 = (3 + (i + 1) * (BAR_W - 6) / seg - 2.2) * k
            if i < nlit:
                col = mix(lcd, (255, 255, 255), 0.55) if i == nlit - 1 else lcd
                d.rectangle([x0, 7 * k, x1, (BAR_H - 7) * k], fill=rgba(col))
                dg.rectangle([x0, 6 * k, x1, (BAR_H - 6) * k], fill=rgba(lcd, 150))
            else:
                d.rectangle([x0, 11 * k, x1, (BAR_H - 11) * k], fill=rgba(dim))
        g = glow.filter(ImageFilter.GaussianBlur(3 * k))
        g.alpha_composite(im)
        out.append(down(g, BAR_W, BAR_H))
    return strip_of(out)


def pill_img(text, on, lcd):
    """A two-state LCD field for a switch in the bar display: OFF | <text>."""
    k = 2
    im = layer((BAR_W * k, BAR_H * k))
    d = ImageDraw.Draw(im)
    dim = mix(lcd, (0, 0, 0), 0.62)
    half = BAR_W / 2
    for i, txt in enumerate(("OFF", text)):
        act = (i == 1) == bool(on)
        box = [(3 + i * half) * k, 3 * k, (half - 5 + i * half) * k, (BAR_H - 3) * k]
        if act:
            d.rectangle(box, fill=rgba(lcd))
        else:
            d.rectangle(box, outline=rgba(dim), width=k)
        f = font(F_PIXB, 16 * k)
        d.text(((3 + i * half + (half - 8) / 2) * k, BAR_H / 2 * k - k), txt, font=f, fill=rgba((12, 10, 12) if act else dim), anchor="mm")
    return down(im, BAR_W, BAR_H)


METER_FRAMES = 33
NEEDLE_LEN, NEEDLE_SWEEP = 104, 50
NEEDLE_W = 2 * int(NEEDLE_LEN * math.sin(math.radians(NEEDLE_SWEEP))) + 20
NEEDLE_H = NEEDLE_LEN + 18


def needle_strip(col):
    sc = 3
    px, py = NEEDLE_W // 2, NEEDLE_LEN + 6
    out = []
    for fi in range(METER_FRAMES):
        a = math.radians(-NEEDLE_SWEEP + 2 * NEEDLE_SWEEP * fi / (METER_FRAMES - 1))
        im = layer((NEEDLE_W * sc, NEEDLE_H * sc))
        tip = ((px + math.sin(a) * NEEDLE_LEN) * sc, (py - math.cos(a) * NEEDLE_LEN) * sc)
        tail = ((px - math.sin(a) * 10) * sc, (py + math.cos(a) * 10) * sc)
        g = layer(im.size)
        ImageDraw.Draw(g).line([tail, tip], fill=rgba(col, 190), width=int(7 * sc))
        im = Image.alpha_composite(im, g.filter(ImageFilter.GaussianBlur(3 * sc)))
        d = ImageDraw.Draw(im)
        d.line([tail, tip], fill=rgba(mix(col, (255, 255, 255), 0.5)), width=int(2.4 * sc))
        d.ellipse([(px - 7) * sc, (py - 7) * sc, (px + 7) * sc, (py + 7) * sc], fill=(10, 10, 12, 255), outline=rgba(col), width=sc)
        out.append(down(im, NEEDLE_W, NEEDLE_H))
    return strip_of(out)


# ---------------------------------------------------------------------------------------------------------------------
# Layout: where every control goes (page pixels) and which Q-Link column it belongs to
# ---------------------------------------------------------------------------------------------------------------------
class Layout:
    def __init__(self, spec):
        self.spec = spec
        self.P = {n: i for i, n in enumerate(spec["params"])}
        self.w = []          # widget dicts
        self.qcols = []      # Q-Link columns: lists of params, top to bottom
        self.titles = []     # (text, cx, y) printed names of switches and button rows
        self.used = []       # lower slots taken in each column of the main unit
        self._face()
        self._art()
        self._module()

    def add(self, **wd):
        self.w.append(wd)
        return wd

    def name(self, p):
        return self.spec.get("labels", {}).get(p, p.upper())

    def _face(self):
        sp = self.spec
        for ci, col in enumerate(sp["face"]):
            cx, q = COL_X[ci], []
            for ri, p in enumerate(col.get("knobs", [])):
                hero = ci == 0 and ri == 0
                self.add(kind="step" if p in sp.get("stepped", {}) else "knob", param=p, cx=cx, top=(A_ROWS if ci == 0 else ROWS)[ri],
                         hero=hero, var="hero" if hero else "k%d" % ci)
                q.append(p)
            slot = 0
            b = col.get("buttons")
            if b:
                legs = sp["legends"][b]
                bw, gap = 38, 5
                total = bw * len(legs) + gap * (len(legs) - 1)
                top = SLOT[slot] + 28
                for k, txt in enumerate(legs):
                    self.add(kind="legend", param=b, idx=k, n=len(legs), x=cx - total // 2 + k * (bw + gap), y=top + 22, w=bw, h=42,
                             img="leg_%s_%d" % (slug(b), k), text=txt, row=True)
                self.titles.append((self.name(b), cx, top + 8))
                q.append(b)
                slot += 1
            t = col.get("toggle")
            if t:
                legs = sp["legends"][t]
                top = SLOT[slot] + 10
                self.add(kind="lever", param=t, x=cx - LEV_W // 2, y=top + 20, w=LEV_W, h=LEV_H, n=len(legs))
                lw = CELL_W // len(legs)
                for k, txt in enumerate(legs):
                    self.add(kind="legend", param=t, idx=k, n=len(legs), x=cx - CELL_W // 2 + k * lw, y=top + 62, w=lw, h=34,
                             img="leg_%s_%d" % (slug(t), k), text=txt)
                self.titles.append((self.name(t), cx, top + 8))
                q.append(t)
                slot += 1
            f = col.get("foot")
            if f:
                self.add(kind="key", param=f, x=cx - KEY_W // 2, y=SLOT[slot] + 29, w=KEY_W, h=KEY_H, img="key_%s" % slug(f),
                         text=self.name(f))
                q.append(f)
                slot += 1
            self.used.append(slot)
            self.qcols.append(q)

    def _art(self):
        """The picture window takes the biggest free block of lower slots; other free slots get a vent."""
        best = None
        for (c0, c1) in ((0, 2), (1, 2), (0, 1)):
            start = max(self.used[c0:c1 + 1])
            area = (c1 - c0 + 1) * (2 - start)
            if area > 0 and (best is None or area > best[0]):
                best = (area, c0, c1, start)
        self.art, self.vents = None, []
        cover = set()
        if best:
            _, c0, c1, start = best
            x0, x1 = COL_X[c0] - COLW // 2 + 10, COL_X[c1] + COLW // 2 - 10
            self.art = (x0, SLOT[start] + 2, x1 - x0, ART_BOTTOM - SLOT[start] - 2)
            cover = {(c, s) for c in range(c0, c1 + 1) for s in range(start, 2)}
        for c in range(3):
            for s in range(self.used[c], 2):
                if (c, s) not in cover:
                    self.vents.append((COL_X[c], SLOT[s]))

    def _module(self):
        ob = self.spec["outboard"]
        items = [p for col in ob["columns"] for p in col["items"]]
        self.bars = (BARS_X, BARS_Y, BARS_W, len(items) * BAR_ROW + 24)
        self.mod_h = (BARS_Y - MOD_Y) + self.bars[3] + 16
        q = []
        for i, p in enumerate(items):
            y = BARS_Y + 12 + i * BAR_ROW + 2
            if p in self.spec.get("pills", {}):
                self.add(kind="pill", param=p, x=BARS_X + 7 + BAR_DX, y=y + 5, w=BAR_W, h=BAR_H, img="pill_%s" % slug(p),
                         text=self.spec["pills"][p], row_y=y)
            else:
                self.add(kind="bar", param=p, x=BARS_X + 7, y=y, w=BARS_W - 14, h=40, row_y=y)
            q.append(p)
        self.qcols.append(q)
        disp = ob.get("display")
        if disp and disp.get("kind") == "meter":
            self.add(kind="meter", param=disp["param"], x=SCREEN[0] + SCREEN[2] // 2 - NEEDLE_W // 2,
                     y=SCREEN[1] + SCREEN[3] - NEEDLE_H - 4, w=NEEDLE_W, h=NEEDLE_H)

    def box(self, wd):
        if wd["kind"] in ("knob", "step"):
            return (wd["cx"] - CELL_W // 2, wd["top"], CELL_W, HERO_H if wd["hero"] else CELL_H)
        return (wd["x"], wd["y"], wd["w"], wd["h"])

    def knob_geo(self, wd):
        """(knob x, knob y, knob size, counter x, counter y) of a knob cell, in page pixels."""
        size = HERO if wd["hero"] else KNOB
        ky = wd["top"] + (HERO_DY if wd["hero"] else 0)
        return (wd["cx"] - size // 2, ky, size, wd["cx"] - CNT_W // 2, wd["top"] + (135 if wd["hero"] else 98))

    def qrects(self):
        out = []
        for names in self.qcols:
            bx = [self.box(w) for w in self.w if w["param"] in names and w["kind"] not in ("meter",)]
            x0 = min(b[0] for b in bx) - 8
            y0 = min(b[1] for b in bx) - 8
            x1 = max(b[0] + b[2] for b in bx) + 8
            y1 = max(b[1] + b[3] for b in bx) + 8
            out.append("%d %d %d %d" % (x0, y0, x1 - x0, y1 - y0))
        return out


# ---------------------------------------------------------------------------------------------------------------------
# Printed details
# ---------------------------------------------------------------------------------------------------------------------
def mood_icon(d, kind, i, n, x, y, r, col, bg):
    """One of the little icons round the hero dial (canvas pixels): they escalate from i = 0 to n - 1."""
    t = i / max(n - 1, 1)
    wd = max(2, int(r * 0.2))
    if kind == "faces":
        d.ellipse([x - r, y - r, x + r, y + r], outline=col, width=wd)
        for sx in (-1, 1):
            ex, ey, e = x + sx * 0.36 * r, y - 0.22 * r, 0.16 * r
            if i >= n - 2:
                d.line([ex - e, ey - e, ex + e, ey + e], fill=col, width=wd)
                d.line([ex - e, ey + e, ex + e, ey - e], fill=col, width=wd)
            else:
                d.ellipse([ex - e, ey - e, ex + e, ey + e], fill=col)
        cv = 1.0 - 2.0 * min(1.0, i / max(n - 3, 1))
        if abs(cv) < 0.15:
            d.line([x - 0.42 * r, y + 0.36 * r, x + 0.42 * r, y + 0.36 * r], fill=col, width=wd)
        elif cv > 0:
            d.arc([x - 0.5 * r, y + 0.36 * r - cv * 0.7 * r, x + 0.5 * r, y + 0.36 * r + cv * 0.3 * r], 15, 165, fill=col, width=wd)
        else:
            d.arc([x - 0.5 * r, y + 0.22 * r, x + 0.5 * r, y + 0.22 * r - cv * 0.8 * r], 195, 345, fill=col, width=wd)
    elif kind == "moons":
        d.ellipse([x - r, y - r, x + r, y + r], fill=col)
        off = 2.1 * r * t
        d.ellipse([x - r + off + wd, y - r, x + r + off + wd, y + r], fill=bg)
        d.ellipse([x - r, y - r, x + r, y + r], outline=col, width=wd)
    elif kind == "eyes":
        ry = r * (0.14 + 0.7 * t)
        d.ellipse([x - r, y - ry, x + r, y + ry], outline=col, width=wd)
        pr = min(ry * 0.6, 0.34 * r)
        d.ellipse([x - pr, y - pr, x + pr, y + pr], fill=col)
    else:
        s = r * (0.42 + 0.62 * t)
        if kind == "drops":
            pts = [(0, -1), (0.34, -0.2), (0.52, 0.35), (0.3, 0.8), (0, 0.95), (-0.3, 0.8), (-0.52, 0.35), (-0.34, -0.2)]
        elif kind == "flames":
            pts = [(0.05, -1.0), (0.2, -0.45), (0.5, -0.1), (0.5, 0.4), (0.25, 0.8), (-0.25, 0.8), (-0.5, 0.4), (-0.36, -0.1), (-0.28, -0.5),
                   (-0.1, -0.25)]
        elif kind == "bolts":
            pts = [(0.1, -1), (0.55, -1), (0.2, -0.15), (0.6, -0.15), (-0.35, 1), (-0.05, 0.1), (-0.5, 0.1)]
        else:                                        # dots
            d.ellipse([x - s * 0.8, y - s * 0.8, x + s * 0.8, y + s * 0.8], fill=col)
            return
        d.polygon([(x + px * s, y + py * s) for px, py in fs_art.catmull(pts, True, 6)] if kind != "bolts" else
                  [(x + px * s, y + py * s) for px, py in pts], fill=col)


def wordmark_img(text, maxw, maxh, ink, seed=1):
    """The product name in fat, slightly drunk type; the final Z is always back to front."""
    lines = text.upper().split(" ") if " " in text else [text.upper()]
    rng = random.Random(seed)
    lh = 0.9
    size = 14
    for size in range(88, 14, -2):
        f = font(F_WORD, size * S)
        if max(sum(f.getlength(c) for c in ln) for ln in lines) <= maxw * S - 10 and size * lh * len(lines) <= maxh:
            break
    f = font(F_WORD, size * S)
    M = int(size * S * 0.7)                      # working margin: glyph boxes hang over the left and top edges
    img = layer((maxw * S + 2 * M, maxh * S + 2 * M))
    y = M + (maxh * S - size * S * lh * len(lines)) / 2 + size * S * 0.8
    for li, ln in enumerate(lines):
        x = M + 2.0
        for ci, ch in enumerate(ln):
            adv = f.getlength(ch)
            pad = size * S * 0.25
            g = layer((int(adv + 2 * pad), int(size * S * 1.4)))
            ImageDraw.Draw(g).text((pad, size * S * 1.05), ch, font=f, fill=rgba(ink), anchor="ls")
            if li == len(lines) - 1 and ci == len(ln) - 1:
                g = g.transpose(Image.FLIP_LEFT_RIGHT)
            g = g.rotate(rng.uniform(-2.6, 2.6), resample=Image.BICUBIC)
            img.alpha_composite(g, (int(x - pad), int(y - size * S * 1.05 + rng.uniform(-1.2, 1.2) * S)))
            x += adv
        y += size * S * lh
    return img.crop((M, M, M + maxw * S, M + maxh * S))


def dymo(text, tape=(26, 24, 26), ink=(244, 242, 236), seed=1):
    """A strip of embossed label-maker tape (page scale S)."""
    f = font(F_TXT, 13 * S)
    ws = [f.getlength(c) for c in text]
    w = int(sum(ws) + 1.6 * S * (len(text) - 1) + 20 * S)
    h = 20 * S
    im = layer((w, h))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([0, 0, w - 1, h - 1], radius=2 * S, fill=rgba(tape))
    d.line([0, 2 * S, w, 2 * S], fill=rgba(mix(tape, (255, 255, 255), 0.16)), width=S)
    x = 10 * S
    for c, wd in zip(text, ws):
        d.text((x + S * 0.6, h / 2 + S * 0.6), c, font=f, fill=(0, 0, 0, 160), anchor="lm")
        d.text((x, h / 2), c, font=f, fill=rgba(ink), anchor="lm")
        x += wd + 1.6 * S
    return im.rotate(random.Random(seed).uniform(-1.6, 1.6), expand=True, resample=Image.BICUBIC)


# ---------------------------------------------------------------------------------------------------------------------
# The monitor
# ---------------------------------------------------------------------------------------------------------------------
def crt_picture(spec, th):
    """What the little monitor shows, at page scale S: the mascot in one colour, a list, or the meter scale."""
    w, h = SCREEN[2], SCREEN[3]
    tint = th["crt"]
    disp = spec["outboard"].get("display", {"kind": "art"})
    if disp.get("kind") == "list":
        im = Image.new("RGB", (w * S, h * S), (8, 12, 10))
        d = ImageDraw.Draw(im)
        ptext(d, 10, 14, disp["title"].upper(), F_PIXB, 16, tint, anchor="lm")
        d.line([10 * S, 26 * S, (w - 10) * S, 26 * S], fill=tint, width=S)
        for i, ln in enumerate(disp["lines"]):
            ptext(d, 10, 40 + i * 19, ln, F_PIX, 16, tint, anchor="lm")
    elif disp.get("kind") == "meter":
        im = Image.new("RGB", (w * S, h * S), (10, 9, 8))
        d = ImageDraw.Draw(im)
        px, py = w / 2, h - 4 - NEEDLE_H + NEEDLE_LEN + 6
        for i in range(21):
            a = math.radians(-NEEDLE_SWEEP + 2 * NEEDLE_SWEEP * i / 20)
            r0, r1 = NEEDLE_LEN - (14 if i % 5 == 0 else 8), NEEDLE_LEN
            col = (255, 60, 40) if i >= 15 else tint
            d.line([(px + math.sin(a) * r0) * S, (py - math.cos(a) * r0) * S, (px + math.sin(a) * r1) * S, (py - math.cos(a) * r1) * S],
                   fill=col, width=int((2.4 if i % 5 == 0 else 1.4) * S))
        ptext(d, w / 2, h - 44, disp.get("label", "LEVEL").upper(), F_PIXB, 16, tint)
        ptext(d, 22, h - 16, "0", F_PIX, 16, tint)
        ptext(d, w - 26, h - 16, "MAX", F_PIX, 16, (255, 60, 40))
    else:
        g = ImageOps.autocontrast(fs_art.scene(spec["mascot"], w, h, scale=S).convert("L"), cutoff=2)
        im = ImageOps.colorize(g, (8, 12, 10), tint)
    A = np.asarray(im).astype(np.float32)
    hh, ww = A.shape[:2]
    yy, xx = np.mgrid[0:hh, 0:ww].astype(np.float32)
    A *= np.where((yy // S) % 2 == 1, 0.66, 1.0)[..., None]                       # scanlines
    A *= (1.0 - 0.5 * np.clip(np.hypot((xx - ww / 2) / (ww * 0.62), (yy - hh / 2) / (hh * 0.62)) - 0.5, 0, 1))[..., None]
    if disp.get("kind", "art") == "art":                                           # one band of bad tracking
        y0 = int(hh * 0.63)
        A[y0:y0 + 7 * S] = np.roll(A[y0:y0 + 7 * S], 9 * S, axis=1)
    A += np.random.default_rng(4).normal(0, 5, A.shape[:2])[..., None]
    im = Image.fromarray(np.clip(A, 0, 255).astype(np.uint8), "RGB").convert("RGBA")
    gl = layer(im.size)
    ImageDraw.Draw(gl).ellipse([-0.2 * ww, -0.75 * hh, 0.9 * ww, 0.32 * hh], fill=(255, 255, 255, 34))
    im.alpha_composite(gl.filter(ImageFilter.GaussianBlur(6 * S)))
    m = Image.new("L", im.size, 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, ww - 1, hh - 1], radius=18 * S, fill=255)
    im.putalpha(m)
    return im


# ---------------------------------------------------------------------------------------------------------------------
# Background art (everything that does not move)
# ---------------------------------------------------------------------------------------------------------------------
def page_bg(th):
    w, h = W * S, HT * S
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    A = np.array(th["page"], np.float32)[None, None, :] * (0.7 + 0.9 * (1 - yy / h))[..., None]
    for i, (col, y0, wd) in enumerate([(th["streaks"][0], 0.92, 5.0), (th["streaks"][1], 1.34, 7.0), (th["streaks"][0], 1.72, 3.0),
                                      (th["streaks"][1], 0.5, 2.5)]):
        dist = np.abs((yy - y0 * h) + 0.52 * xx) / math.hypot(1, 0.52)             # distance to a rising diagonal line
        A += np.array(col, np.float32)[None, None, :] * (0.9 * np.exp(-(dist / (wd * S)) ** 2) + 0.22 * np.exp(-dist / (46.0 * S)))[..., None]
    A += np.random.default_rng(2).normal(0, 2.2, (h, w))[..., None]
    return to_img(A, np.full((h, w), 255, np.uint8))


def shadow(page, alpha, at, dx=10, dy=16, blur=14, strength=0.62):
    """Soft cast shadow of an S-scale alpha mask placed at page position `at`."""
    pad = int((blur * 3 + max(dx, dy)) * S)
    m = Image.new("L", (alpha.width + 2 * pad, alpha.height + 2 * pad), 0)
    m.paste(alpha, (pad + int(dx * S), pad + int(dy * S)))
    m = m.filter(ImageFilter.GaussianBlur(blur * S)).point(lambda v: int(v * strength))
    blk = Image.new("RGBA", m.size, (0, 0, 0, 255))
    blk.putalpha(m)
    page.alpha_composite(blk, (at[0] * S - pad, at[1] * S - pad)) if at[0] * S >= pad and at[1] * S >= pad else \
        page.paste(blk, (at[0] * S - pad, at[1] * S - pad), blk)


def unit_art(spec, lay, th):
    ux, uy, w, h = UNIT

    def L(box):
        return (box[0] - ux, box[1] - uy) + tuple(box[2:])
    sl = Slab(w, h)
    body = sl.rr((0, 0, w, h), 30)
    sl.up(body, 9, 8, th["bezel"])
    sl.up(sl.rr((BEZ, BEZ, w - 2 * BEZ, h - 2 * BEZ), 19), 2.5, 2.5, th["body"])
    sl.dn(sl.rr(L(PANEL), 12), 1.6, 1.6, th["panel"])
    dark = (16, 15, 17)
    for wd in lay.w:
        k = wd["kind"]
        if k in ("knob", "step"):
            kx, ky, size, cx_, cy_ = lay.knob_geo(wd)
            sl.dn(sl.rr(L((cx_, cy_, CNT_W, CNT_H)), 4), 2.4, 2.0, dark)
        elif k == "lever":
            sl.dn(sl.rr(L((wd["x"] + 1, wd["y"] + 7, wd["w"] - 2, wd["h"] - 14)), 9), 4, 3, (30, 28, 30))
        elif k == "key":
            sl.dn(sl.rr(L((wd["x"] - 3, wd["y"] - 2, wd["w"] + 6, wd["h"] + 3)), 10), 3.5, 3, (40, 38, 40))
        elif k == "legend" and wd.get("row"):
            sl.dn(sl.rr(L((wd["x"] - 2, wd["y"] - 1, wd["w"] + 4, wd["h"] + 1)), 7), 3, 2.5, (40, 38, 40))
    if lay.art:
        sl.dn(sl.rr(L(lay.art), 10), 5, 4, dark)
    for (cx, top) in lay.vents:
        for i in range(6):
            sl.dn(sl.rr(L((cx - 58, top + 26 + i * 13, 116, 6)), 3), 3, 2.2, (30, 28, 30))
    for sx in (ux + 31, ux + w - 31):
        sl.up(sl.circ(sx - ux, 31, 5), 1.4, 1.6, (176, 172, 164))
        sl.dn(sl.rr((sx - ux - 4, 30.2, 8, 1.6), 0.5), 1.0, 0.6, (60, 58, 56))
    img = sl.render(body)
    d = ImageDraw.Draw(img)
    ip, ib = th["ink_panel"], th["ink_body"]
    for wd in lay.w:
        k, p = wd["kind"], wd["param"]
        if k in ("knob", "step"):
            kx, ky, size, cx_, cy_ = lay.knob_geo(wd)
            cx, cy = wd["cx"] - ux, ky + size / 2 - uy
            ptext(d, cx, cy + size / 2 + (10 if wd["hero"] else 11), lay.name(p), F_LAB, 18, rgba(ip), track=0.7)
            if wd["hero"]:
                for i in range(7):
                    a = math.radians(-225 + 270 * i / 6)
                    mood_icon(d, th["icons"], i, 7, (cx + 62 * math.cos(a)) * S, (cy + 62 * math.sin(a)) * S, 8.5 * S, rgba(ip), rgba(th["panel"]))
            elif k == "step":
                marks = spec["stepped"][p]
                for i, mk in enumerate(marks):
                    a = math.radians(-225 + 270 * i / (len(marks) - 1))
                    ptext(d, cx + 49 * math.cos(a), cy + 49 * math.sin(a), mk, F_LAB, 16, rgba(ip))
            else:
                for i in range(11):
                    a = math.radians(-225 + 27 * i)
                    r = 2.2 if i in (0, 10) else 1.4
                    x, y = (cx + 45 * math.cos(a)) * S, (cy + 45 * math.sin(a)) * S
                    d.ellipse([x - r * S, y - r * S, x + r * S, y + r * S], fill=rgba(ip, 220))
    for (txt, cx, y) in lay.titles:
        ptext(d, cx - ux, y - uy, txt, F_LAB, 17, rgba(ib), track=1.0)
    for (cx, top) in lay.vents:
        ptext(d, cx - ux, top + 112 - uy, "%s  //  NO USER PARTS" % spec["rev"], F_TXT, 11, rgba(ib, 150), track=0.8)
    # knob shadows
    sh = Image.new("L", img.size, 0)
    ds = ImageDraw.Draw(sh)
    for wd in lay.w:
        if wd["kind"] in ("knob", "step"):
            kx, ky, size, _, _ = lay.knob_geo(wd)
            r = size * 0.47
            cx, cy = kx + size / 2 - ux + 5, ky + size / 2 - uy + 8
            ds.ellipse([(cx - r) * S, (cy - r) * S, (cx + r) * S, (cy + r) * S], fill=150)
    blk = Image.new("RGBA", img.size, (0, 0, 0, 255))
    blk.putalpha(sh.filter(ImageFilter.GaussianBlur(4.5 * S)))
    img.alpha_composite(blk)
    if lay.art:
        ax, ay, aw, ah = L(lay.art)
        art = fs_art.scene(spec["mascot"], aw - 10, ah - 10, scale=S).convert("RGBA")
        m = Image.new("L", art.size, 0)
        ImageDraw.Draw(m).rounded_rectangle([0, 0, art.width - 1, art.height - 1], radius=6 * S, fill=255)
        gl = layer(art.size)
        dg = ImageDraw.Draw(gl)
        dg.polygon([(art.width * 0.56, 0), (art.width * 0.7, 0), (art.width * 0.52, art.height), (art.width * 0.38, art.height)], fill=(255, 255, 255, 24))
        dg.polygon([(art.width * 0.74, 0), (art.width * 0.78, 0), (art.width * 0.6, art.height), (art.width * 0.56, art.height)], fill=(255, 255, 255, 18))
        dg.rectangle([0, 0, art.width, 5 * S], fill=(0, 0, 0, 90))
        dg.rectangle([0, 0, 5 * S, art.height], fill=(0, 0, 0, 70))
        art.alpha_composite(gl.filter(ImageFilter.GaussianBlur(1.5 * S)))
        img.paste(art, (int((ax + 5) * S), int((ay + 5) * S)), m)
    return img


def module_art(spec, lay, th):
    mx, my, w, h = MOD_X, MOD_Y, MOD_W, lay.mod_h

    def L(box):
        return (box[0] - mx, box[1] - my) + tuple(box[2:])
    sl = Slab(w, h)
    body = sl.rr((0, 0, w, h), 24)
    sl.up(body, 9, 8, th["module"])
    sl.up(sl.rr(L(HOOD), 20), 9, 7, th["hood"])
    sl.dn(sl.rr(L(WELL), 22), 12, 9, (10, 10, 12))
    sl.dn(sl.rr(L(CAPBOX), 4), 2.4, 2.0, th["lcd_bg"])
    sl.dn(sl.rr(L(lay.bars), 8), 4, 3, th["lcd_bg"])
    for i in range(5):                                                             # vent slots in the hood's chin
        sl.dn(sl.rr((HOOD[0] - mx + 150 + i * 14, HOOD[1] - my + 194, 7, 12), 2), 2.5, 2, (12, 12, 14))
    for (sx, sy) in ((16, 16), (w - 16, 16), (16, h - 16), (w - 16, h - 16)):
        sl.up(sl.circ(sx, sy, 5), 1.4, 1.6, mix(th["module"], (255, 255, 255), 0.3))
        sl.dn(sl.rr((sx - 4, sy - 0.8, 8, 1.6), 0.5), 1.0, 0.6, mix(th["module"], (0, 0, 0), 0.6))
    img = sl.render(body, seed=2)
    d = ImageDraw.Draw(img)
    im_, lcd = th["ink_module"], th["lcd"]
    # the monitor
    pic = crt_picture(spec, th)
    img.alpha_composite(pic, ((SCREEN[0] - mx) * S, (SCREEN[1] - my) * S))
    d = ImageDraw.Draw(img)
    hx, hy = HOOD[0] - mx, HOOD[1] - my
    d.ellipse([(hx + 30) * S, (hy + 196) * S, (hx + 38) * S, (hy + 204) * S], fill=rgba(th["lamp"]))
    ptext(d, hx + 46, hy + 200, "PWR", F_TXT, 11, rgba(ink_on(th["hood"]), 170), anchor="lm", track=0.8)
    # nameplate
    px, py = PLATE[0] - mx, PLATE[1] - my
    img.alpha_composite(wordmark_img(spec["wordmark"], PLATE[2], 92, im_, seed=len(spec["wordmark"])), (px * S, py * S))
    d = ImageDraw.Draw(img)
    ptext(d, px + 2, py + 104, spec["tagline"], F_LAB, 17, rgba(im_), anchor="lm", track=1.1)
    d.line([(px + 2) * S, (py + 116) * S, (px + PLATE[2] - 2) * S, (py + 116) * S], fill=rgba(im_, 200), width=int(1.5 * S))
    cap = spec["outboard"].get("display", {}).get("caption") or "> %s READY" % spec["wordmark"].upper()
    ptext(d, CAPBOX[0] - mx + 8, CAPBOX[1] - my + CAPBOX[3] / 2 - 1, cap, F_PIX, 16, rgba(lcd), anchor="lm")
    notes = spec["outboard"].get("notes", [])
    y = py + 164
    for i, note in enumerate(notes[:1]):
        tape = dymo(note, tape=th.get("tape", (26, 24, 26)), seed=3 + i)
        img.alpha_composite(tape, ((px) * S, int(y * S)))
    d = ImageDraw.Draw(img)
    ptext(d, px + 2, py + 204, spec.get("status_l", "GREASYCRATEZ"), F_TXT, 12, rgba(im_, 190), anchor="lm", track=1.0)
    ptext(d, px + PLATE[2] - 2, py + 204, "GREASYCRATEZ", F_TXT, 12, rgba(im_, 190), anchor="rm", track=1.0)
    if not notes:
        for i in range(3):
            y0 = (py + 166 + i * 9) * S
            d.rounded_rectangle([(px + 2) * S, y0, (px + PLATE[2] - 2) * S, y0 + 4 * S], radius=2 * S, fill=rgba(mix(th["module"], (0, 0, 0), 0.55)))
    # bar display legends
    for wd in lay.w:
        if wd["kind"] in ("bar", "pill"):
            ptext(d, BARS_X - mx + 20, wd["row_y"] - my + 19, lay.name(wd["param"])[:9], F_PIX, 16, rgba(lcd), anchor="lm")
    return img


def wires(page, th, lay):
    """A few loose leads between the main unit and the side module."""
    rng = random.Random(7)
    d = ImageDraw.Draw(page)
    cols = [(196, 40, 36), (30, 28, 30), (236, 200, 60), (60, 120, 200), (30, 28, 30)]
    for i, col in enumerate(cols):
        y0, y1 = 70 + i * 42 + rng.uniform(-8, 8), 96 + i * 46 + rng.uniform(-8, 8)
        sag = rng.uniform(26, 60)
        pts = [((UNIT[0] + UNIT[2] - 24 + (MOD_X + 40 - UNIT[0] - UNIT[2]) * t) * S + 0.0,
                (y0 + (y1 - y0) * t + sag * 4 * t * (1 - t)) * S) for t in np.linspace(0, 1, 30)]
        d.line(pts, fill=(0, 0, 0, 255), width=int(5.6 * S), joint="curve")
        d.line(pts, fill=rgba(col), width=int(3.6 * S), joint="curve")
        d.line([(x - 0.8 * S, y - 0.9 * S) for x, y in pts], fill=rgba(mix(col, (255, 255, 255), 0.45)), width=int(1.0 * S), joint="curve")


def draw_background(spec, lay):
    th = theme_of(spec)
    page = page_bg(th)
    mod_bottom = MOD_Y + lay.mod_h
    kind, pal = th["creature"]
    zy = mod_bottom - 30
    zh = HT - zy
    if kind == "fire":
        cre = fs_art.appendage("drips", MOD_W, zh, pal, seed=spec.get("seed", 3), scale=S)
        fl = fs_art.flames(MOD_W, zh, scale=S)
        fl.alpha_composite(cre)
        cre = fl
    else:
        cre = fs_art.appendage(kind, MOD_W, zh, pal, seed=spec.get("seed", 3), scale=S)
    shadow(page, cre.split()[3], (MOD_X, zy), dx=8, dy=10, blur=8, strength=0.5)
    page.alpha_composite(cre, (MOD_X * S, zy * S))
    wires(page, th, lay)
    unit, mod = unit_art(spec, lay, th), module_art(spec, lay, th)
    shadow(page, unit.split()[3], (UNIT[0], UNIT[1]))
    shadow(page, mod.split()[3], (MOD_X, MOD_Y))
    page.alpha_composite(unit, (UNIT[0] * S, UNIT[1] * S))
    page.alpha_composite(mod, (MOD_X * S, MOD_Y * S))
    return down(page, W, HT).convert("RGB")


# ---------------------------------------------------------------------------------------------------------------------
# TUI.json / Q-Links.json
# ---------------------------------------------------------------------------------------------------------------------
def value_label(colour, height):
    return Obj([("version", 1),
                ("textStyle", obj(("version", 1),
                                  ("font", obj(("version", 1), ("name", FONT_NAME), ("style", "SemiBold"), ("height", float(height)))),
                                  ("colour", colour), ("justification", "horizontallyCentred verticallyCentred"),
                                  ("case", "Original"))),
                ("type", "Value"), ("handleName", "Data")])


def focus_child(w, h):
    return entry("focus", "Focus", obj(("version", 1), ("backgroundColour", "18ffffff"), ("outlineColour", "ffffffff"),
                                       ("backgroundInset", 2.0), ("outlineThickness", 1.0)),
                 "0 0 %d %d" % (w, h), "No", "Show", "WhenFocussed")


def knob_acts():
    return [action("Mouse Down", "Q-Link", "Data", ""), action("Double Click", "Show Overlay", "Data", "knob overlay"),
            action("Enter Pressed", "Show Overlay", "Data", "knob overlay")]


def cell_def(strip, frames, vcol, hero=False):
    w, h = CELL_W, HERO_H if hero else CELL_H
    size = HERO if hero else KNOB
    children = [focus_child(w, h),
                entry("knob", "Knob", knob_filmstrip_data(strip, frames), "%d %d %d %d" % ((w - size) // 2, HERO_DY if hero else 0, size, size),
                      "No", "Show", "Always"),
                entry("value", "Label", value_label(vcol, 19.0), "%d %d %d %d" % ((w - CNT_W) // 2, 135 if hero else 98, CNT_W, CNT_H),
                      "No", "Show", "Always")]
    return component_definition(knob_acts(), children, "00000000")


def bar_def(vcol):
    w = BARS_W - 14
    children = [focus_child(w, 40),
                entry("bar", "Knob", knob_filmstrip_data("bar.png", 101, drag="Horizontal"), "%d 5 %d %d" % (BAR_DX, BAR_W, BAR_H), "No", "Show", "Always"),
                entry("value", "Label", value_label(vcol, 19.0), "%d 8 %d 24" % (VAL_DX, VAL_W), "No", "Show", "Always")]
    return component_definition(knob_acts(), children, "00000000")


def lever_def(img, n):
    children = [focus_child(LEV_W, LEV_H),
                entry("lever", "Knob", knob_filmstrip_data(img, n, drag="Horizontal"), "0 0 %d %d" % (LEV_W, LEV_H), "No", "Show", "Always")]
    return component_definition(knob_acts(), children, "00000000")


def build_tui(spec, lay):
    P = lay.P
    th = theme_of(spec)

    def H(name):
        return "Parameter %d" % P[name]

    vcol, lcol = argb((240, 234, 216)), argb(mix(th["lcd"], (255, 255, 255), 0.35))
    bgc = "ff08070a"
    defs = [("bar_fs", bar_def(lcol)), ("knob overlay", overlay_component("KnobOverlay", knob_overlay_data(False), bgc))]
    names = [d_[0] for d_ in defs]
    for wd in lay.w:
        k = wd["kind"]
        if k == "knob" and "knob_%s" % wd["var"] not in names:
            defs.append(("knob_%s" % wd["var"], cell_def("knob_%s.png" % wd["var"], 101, vcol, wd["hero"])))
        elif k == "step" and "step_%s" % slug(wd["param"]) not in names:
            n = len(spec["stepped"][wd["param"]])
            defs.append(("step_%s" % slug(wd["param"]), cell_def("step_%s.png" % slug(wd["param"]), n, vcol, wd["hero"])))
        elif k == "lever" and "lever_%d" % wd["n"] not in names:
            defs.append(("lever_%d" % wd["n"], lever_def("lever%d.png" % wd["n"], wd["n"])))
        names = [d_[0] for d_ in defs]
    ch = []
    for wd in lay.w:
        p, k = wd["param"], wd["kind"]
        remap = [("Data", H(p))]
        rect = "%d %d %d %d" % lay.box(wd)
        hd = obj(("version", 1), ("handleName", "Data"))
        if k == "knob":
            ch.append(entry(p, "knob_%s" % wd["var"], hd, rect, "Yes", "Hide", "Always", remap=remap))
        elif k == "step":
            ch.append(entry(p, "step_%s" % slug(p), hd, rect, "Yes", "Hide", "Always", remap=remap))
        elif k == "bar":
            ch.append(entry(p, "bar_fs", hd, rect, "Yes", "Hide", "Always", remap=remap))
        elif k == "lever":
            ch.append(entry(p + " lever", "lever_%d" % wd["n"], hd, rect, "Yes", "Hide", "Always", remap=remap))
        elif k == "legend":
            ch.append(entry("%s %d" % (p, wd["idx"]), "Button", button_data(wd["img"] + "_on.png", wd["img"] + "_off.png", wd["idx"], wd["n"]),
                            rect, "No", "Hide", "Always", remap=remap))
        elif k in ("pill", "key"):
            ch.append(entry(p, "Button", button_data(wd["img"] + "_on.png", wd["img"] + "_off.png", 1, 1), rect, "Yes", "Hide", "Always",
                            remap=remap))
        elif k == "meter":
            strip = obj(("version", 2), ("imageType", "FilmStrip"), ("colour", "0"), ("image", "needle.png"),
                        ("numFrames", METER_FRAMES), ("handleName", "Data"))
            ch.append(entry(p + " needle", "Image", strip, rect, "No", "Hide", "Always", remap=remap))
    face = obj(("version", 1), ("tabName", "PEDAL"), ("fnKeyIndex", 0), ("fnKeySubIndex", 0),
               ("componentDefinition", component_definition([], ch, bgc, bg_image="bg_pedal.png")),
               ("qlinkBoundsData", lay.qrects()))
    import fs_bent                      # the BENT page ("the mod bay") lives in its own file
    bdefs, bchildren, brects = fs_bent.tui(spec, H)
    defs.extend(bdefs)
    bent = obj(("version", 1), ("tabName", "BENT"), ("fnKeyIndex", 1), ("fnKeySubIndex", 0),
               ("componentDefinition", component_definition([], bchildren, bgc, bg_image="bg_bent.png")),
               ("qlinkBoundsData", brects))
    replacements = [obj(("key", H(n)), ("value", list(c))) for n, c in spec.get("choices", {}).items()]
    replacements += [obj(("key", H(n)), ("value", ["Off", "On"])) for n in spec.get("bools", [])]
    page = obj(("version", 1),
               ("componentDefinitions", obj(("version", 2), ("importFiles", []),
                                            ("localComponentDefinitions", [obj(("key", k), ("value", v)) for k, v in defs]))),
               ("replacementStrings", replacements),
               ("info", obj(("version", 1), ("type", "CompleteDescription"))),
               ("tabs", [face, bent]))
    return obj(("pageData", page))


def qmap_cols(P, cols):
    """Column c, top to bottom, is Q-Links 13+c, 9+c, 5+c, 1+c (the Key 61's four knobs per bank)."""
    m = {}
    for c, params in enumerate(cols):
        for r, p in enumerate(params):
            m[13 + c - 4 * r] = P[p]
    return Obj(("Q-Link %d" % q, m.get(q, -1)) for q in range(1, 17))


def build_qlinks(lay):
    entries = [obj(("Tab", 1), ("SubTab", 1), ("Bank Direction", "Column"), ("Q-Links", qmap_cols(lay.P, lay.qcols))),
               obj(("Tab", 2), ("SubTab", 1), ("Bank Direction", "Column"),
                   ("Q-Links", qmap_cols(lay.P, __import__("fs_bent").qcols(lay.spec))))]
    return obj(("version", 4), ("info", obj(("version", 1), ("type", "CompleteDescription"))),
               ("Screen Mode Q-Links", obj(("version", 4), ("map", entries))),
               ("Program Mode Q-Links", qmap_cols(lay.P, lay.qcols)))


# ---------------------------------------------------------------------------------------------------------------------
# Checks and previews
# ---------------------------------------------------------------------------------------------------------------------
def check_layout(lay):
    errors = []
    if len(lay.qcols) > 4:
        errors.append("%d Q-Link columns (the MPC has four)" % len(lay.qcols))
    for q in lay.qcols:
        if len(q) > 4:
            errors.append("Q-Link column %s has more than four controls" % q)
    seen = [p for q in lay.qcols for p in q]
    if len(seen) != len(set(seen)):
        errors.append("a parameter is in two Q-Link columns")
    if MOD_Y + lay.mod_h > HT - 60:
        errors.append("the side module is too tall")
    bx = [(w["param"], w["kind"]) + lay.box(w) for w in lay.w]
    for (p, k, x, y, w, h) in bx:
        if x < 0 or y < 0 or x + w > W or y + h > HT:
            errors.append("%s (%s) is off the page" % (p, k))
    for i in range(len(bx)):
        for j in range(i + 1, len(bx)):
            a, b = bx[i], bx[j]
            if "meter" in (a[1], b[1]):
                continue
            if a[2] < b[2] + b[4] and b[2] < a[2] + a[4] and a[3] < b[3] + b[5] and b[3] < a[3] + a[5]:
                errors.append("%s (%s) overlaps %s (%s)" % (a[0], a[1], b[0], b[1]))
    for rect, names in zip(lay.qrects(), lay.qcols):
        rx, ry, rw, rh = map(int, rect.split())
        for (p, k, x, y, w, h) in bx:
            inside = rx <= x and x + w <= rx + rw and ry <= y and y + h <= ry + rh
            touches = x < rx + rw and rx < x + w and y < ry + rh and ry < y + h
            if p in names and k != "meter" and not inside:
                errors.append("%s (%s) is not inside its Q-Link frame" % (p, k))
            if p not in names and touches and k != "meter":
                errors.append("the Q-Link frame of %s cuts %s (%s)" % (names[0], p, k))
    if errors:
        sys.exit("make_skin: layout check failed:\n  " + "\n  ".join(errors))


def check_params(spec, params_json):
    with open(params_json, encoding="utf-8") as f:
        params = json.load(f)["params"]
    names = [p["name"] for p in params]
    want = spec["params"]
    if names != want:
        for i, (a, b) in enumerate(zip(names, want)):
            if a != b:
                sys.exit('make_skin: parameter %d is "%s", the skin expects "%s"' % (i, a, b))
        sys.exit("make_skin: the plugin has %d parameters, the skin expects %d" % (len(names), len(want)))
    for p in params:
        c = spec.get("choices", {}).get(p["name"])
        if c and p.get("choices") and p["choices"] != c:
            sys.exit("make_skin: choices of %s differ: %s" % (p["name"], p["choices"]))


def auto_demo(params_json):
    """Preview values from the plugin's own defaults: (norm, text) for knobs, an index for switches."""
    with open(params_json, encoding="utf-8") as f:
        params = json.load(f)["params"]
    out = {}
    for p in params:
        v = float(p.get("default", 0.0))
        if p["kind"] in ("bool", "choice") and p.get("choices"):
            out[p["name"]] = int(round(v * (len(p["choices"]) - 1)))
            if p["kind"] == "choice" and len(p["choices"]) > 6:
                out[p["name"]] = (v, p.get("display", ""))
            continue
        text = p.get("display", "")
        lab = p.get("label", "")
        if lab.strip() and re.fullmatch(r"[-+]?[\d.]+", text.strip()):
            text = text + (lab if lab.startswith(" ") else " " + lab)
        out[p["name"]] = (v, text)
    return out


def render_preview(spec, lay, bg, assets, rects):
    im = bg.copy().convert("RGBA")
    demo = spec["demo"]
    th = theme_of(spec)
    ov = layer((W, HT))
    d = ImageDraw.Draw(ov)
    vf = ImageFont.truetype(F_TXT, 18)
    for wd in lay.w:
        p, k = wd["param"], wd["kind"]
        if k in ("knob", "step"):
            norm, text = demo[p]
            kx, ky, size, cx_, cy_ = lay.knob_geo(wd)
            if k == "knob":
                fr = frame(assets["knob_%s.png" % wd["var"]], int(round(norm * 100)), 101)
            else:
                n = len(spec["stepped"][p])
                fr = frame(assets["step_%s.png" % slug(p)], int(round(norm * (n - 1))), n)
            im.alpha_composite(fr, (kx, ky))
            d.text((cx_ + CNT_W / 2, cy_ + CNT_H / 2), text, font=vf, fill=(240, 234, 216, 255), anchor="mm")
        elif k == "bar":
            norm, text = demo[p]
            im.alpha_composite(frame(assets["bar.png"], int(round(norm * 100)), 101), (wd["x"] + BAR_DX, wd["y"] + 5))
            d.text((wd["x"] + VAL_DX + VAL_W / 2, wd["y"] + 20), text, font=vf, fill=rgba(mix(th["lcd"], (255, 255, 255), 0.35)), anchor="mm")
        elif k == "lever":
            im.alpha_composite(frame(assets["lever%d.png" % wd["n"]], demo[p], wd["n"]), (wd["x"], wd["y"]))
        elif k == "legend":
            im.alpha_composite(assets[wd["img"] + ("_on.png" if demo[p] == wd["idx"] else "_off.png")], (wd["x"], wd["y"]))
        elif k in ("pill", "key"):
            im.alpha_composite(assets[wd["img"] + ("_on.png" if demo[p] else "_off.png")], (wd["x"], wd["y"]))
        elif k == "meter":
            im.alpha_composite(frame(assets["needle.png"], int(round(demo[p] * (METER_FRAMES - 1))), METER_FRAMES), (wd["x"], wd["y"]))
    im.alpha_composite(ov)
    if rects:
        ov = layer((W, HT))
        d = ImageDraw.Draw(ov)
        for qr in rects:
            x, y, w, h = map(int, qr.split())
            d.rounded_rectangle([x, y, x + w, y + h], radius=10, outline=(255, 162, 26, 255), width=3)
        im.alpha_composite(ov)
    return im


def run(spec):
    ap = argparse.ArgumentParser()
    ap.add_argument("params")
    ap.add_argument("out")
    ap.add_argument("--preview")
    ap.add_argument("--screenshot", help="1280 x 640 catalog screenshot of the PEDAL page")
    ap.add_argument("--marker-font", default="sedgwick", help="ignored: this wave's BENT page has no marker notes")
    a = ap.parse_args()
    import fs_bent
    fs_bent.check(spec)
    check_params(spec, a.params)
    spec["demo"] = dict(auto_demo(a.params), **spec.get("demo", {}))
    lay = Layout(spec)
    for wd in lay.w:                                   # switches preview as an index
        if wd["kind"] in ("lever", "legend", "key", "pill") and isinstance(spec["demo"].get(wd["param"]), tuple):
            spec["demo"][wd["param"]] = int(round(spec["demo"][wd["param"]][0] * (wd.get("n", 2) - 1)))
    check_layout(lay)
    if os.path.isdir(a.out):
        shutil.rmtree(a.out)
    os.makedirs(a.out)
    assets = {}
    th = theme_of(spec)

    def save(name, im):
        assets[name] = im
        im.save(os.path.join(a.out, name), optimize=True)

    for wd in lay.w:
        k, p = wd["kind"], wd["param"]
        if k in ("knob", "step"):
            cap, skirt = th["hero"] if wd["hero"] else th["knobs"][int(wd["var"][1])]
            size = HERO if wd["hero"] else KNOB
            if k == "knob" and "knob_%s.png" % wd["var"] not in assets:
                save("knob_%s.png" % wd["var"], knob_strip(size, cap, skirt))
            elif k == "step":
                save("step_%s.png" % slug(p), knob_strip(size, cap, skirt, frames=len(spec["stepped"][p])))
        elif k == "lever" and "lever%d.png" % wd["n"] not in assets:
            save("lever%d.png" % wd["n"], lever_strip(wd["n"], th["key"]))
        elif k == "legend":
            lamp = th["lamps"].get(p, th["lamp"])
            for on in (0, 1):
                im = key_img(wd["w"], wd["h"], th["key"], lamp, wd["text"], on, small=True) if wd.get("row") else \
                    legend_img(wd["text"], on, wd["w"], wd["h"], th["ink_body"], lamp)
                save(wd["img"] + ("_on.png" if on else "_off.png"), im)
        elif k == "key":
            for on in (0, 1):
                save(wd["img"] + ("_on.png" if on else "_off.png"), key_img(wd["w"], wd["h"], th["key"], th["lamps"].get(p, th["lamp"]), wd["text"], on))
        elif k == "pill":
            for on in (0, 1):
                save(wd["img"] + ("_on.png" if on else "_off.png"), pill_img(wd["text"], on, th["lcd"]))
        elif k == "bar" and "bar.png" not in assets:
            save("bar.png", bar_strip(th["lcd"]))
        elif k == "meter" and "needle.png" not in assets:
            save("needle.png", needle_strip(th["crt"]))
    bg = draw_background(spec, lay)
    bg.save(os.path.join(a.out, "bg_pedal.png"), optimize=True)
    for n, im in fs_bent.make_assets(spec, assets).items():
        save(n, im)
    bg_bent = fs_bent.background(spec)
    bg_bent.save(os.path.join(a.out, "bg_bent.png"), optimize=True)
    with open(os.path.join(a.out, "TUI.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(dump_json(build_tui(spec, lay)) + "\n")
    with open(os.path.join(a.out, "Q-Links.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(dump_json(build_qlinks(lay)) + "\n")
    product = spec["product"]
    if a.preview:
        os.makedirs(a.preview, exist_ok=True)
        for n in os.listdir(a.preview):
            if n.lower().endswith(".png"):
                os.remove(os.path.join(a.preview, n))
        render_preview(spec, lay, bg, assets, lay.qrects()).convert("RGB").save(os.path.join(a.preview, "%s - PEDAL.png" % product))
        render_preview(spec, lay, bg, assets, None).convert("RGB").save(os.path.join(a.preview, "%s - PEDAL (clean).png" % product))
        fs_bent.preview(bg_bent, spec, assets, fs_bent.QRECTS).convert("RGB").save(os.path.join(a.preview, "%s - BENT.png" % product))
        fs_bent.preview(bg_bent, spec, assets).convert("RGB").save(os.path.join(a.preview, "%s - BENT (clean).png" % product))
    if a.screenshot:
        shot = Image.new("RGB", (1280, 640), (8, 7, 10))
        shot.paste(render_preview(spec, lay, bg, assets, None).convert("RGB"), (0, 6))
        shot.save(a.screenshot)
    total = sum(os.path.getsize(os.path.join(a.out, n)) for n in os.listdir(a.out))
    print("make_skin: %d files, %.1f KB" % (len(os.listdir(a.out)), total / 1024))
