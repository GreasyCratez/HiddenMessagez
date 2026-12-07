#!/usr/bin/env python3
"""fs_bent.py - the Freakshow wave's BENT page: "the mod bay" (GreasyCratez, 2026-12-06).

The same file is copied into tools/ of every Freakshow tribute plugin, next to fs_lab.py and fs_art.py. Keep the
copies identical. It replaces the family's circuit-board BENT page (bent_board.py) for this wave only: these pedals
are lab hardware, so their bends are a service bay bolted to the same bench, not a bare board.

The page (1280 x 628), three Q-Link columns of three, top to bottom:
  A, B  the MOD BAY on the left: the same moulded box as the PEDAL page with its lid off. A header strip in the
        pedal's panel colour, a hazard band, then a dark service plate with the six bend knobs. Every knob has its
        counter window and a strip of label-maker tape saying what the bend does to the circuit.
  C     the PATCH module on the right, down its right edge:
          the bend's three-way switch  (slide switch + lamp legends),
          PATCH                        the re-patch mod: a cable that moves between three pairs of jacks. The cable
                                       is the pedal's own creature (tentacle, worm, bone chain, eye stalk...),
          BEND                         the master: a mushroom button in a hazard ring. Last control, bottom right.
        Left of them the ROUTING monitor shows the signal path as it is patched now (a film strip bound to Patch),
        and under it the specimen tank holds the thing that does the rewiring.

What a plugin gives (SPEC["bent"] in its make_skin.py):
    rev      "GC-31"
    cols     [[three bend knobs], [three bend knobs]]          columns A and B, top to bottom
    notes    {param: "LABEL TAPE TEXT"}                        one per knob, at most ~16 characters
    switch   dict(param, options [3], note)
    patch    dict(param, options ["NORM", x, y], jacks [(from, to), (from, to)], note,
                  screens [3 x dict(chain [...], arcs [(src, dst, label, style)], text [...])])
             chain: block names top to bottom, at most 6, at most 6 letters; "NAME*" is drawn inverse (the block
             that moved). arcs: a path drawn beside the chain from block src to block dst; style "" (stock), "hot"
             (the reroute), "cut" (disconnected). label: at most 3 letters. text: up to 5 lines of 8 letters.
    bend     "Bend",  bend_note
    tank     label-maker text on the tank lid

Entry points used by fs_lab.run(): check(spec), make_assets(spec, assets), background(spec), tui(spec, H),
qcols(spec), preview(bg, spec, assets, rects).
"""
import math
import random

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageOps

import fs_art
import fs_lab as L
from gen_ui import obj, entry, component_definition, knob_filmstrip_data, button_data

W, HT, S = L.W, L.HT, L.S

# ---- the mod bay (left) --------------------------------------------------------------------------------------
UNIT = L.UNIT                               # the same box as the PEDAL page
BEZ = L.BEZ
HEAD = (35, 31, 564, 78)                    # header strip in the pedal's panel colour
PLATE = (35, 117, 564, 482)                 # dark service plate
CELL_W, CELL_H = 262, 142
CELL_X = [44, 328]                          # columns A and B
CELL_Y = [129, 287, 445]
KNOB = L.KNOB
KNOB_AT = (14, 12)                          # knob in its cell
NAME_AT = (106, 26)
CNT = (104, 44, 108, 26)                    # counter window in its cell
NOTE_AT = (14, 102)
PLATE_COL = (30, 29, 33)

# ---- the patch module (right) --------------------------------------------------------------------------------
MOD = (652, 10, 614, 608)
HOOD = (670, 26, 320, 236)
WELL = (690, 42, 280, 190)
SCREEN = (698, 50, 264, 174)
TANK = (670, 276, 320, 322)
GLASS = (682, 302, 296, 284)
CX = 1128                                   # centre of column C
SW_Y = 64                                   # slide switch
LEG_W, LEG_H = 78, 34
ROW_H = 52
PY = 176                                    # top of the three patch rows
RLEG = (1010, 86, 42)                       # row legend: x, w, h
JA, JB = 1128, 1214                         # the two jacks of a row
CAB = (JA - 22, PY, JB - JA + 44, 3 * ROW_H)   # the cable film strip
BEND_D = 124
BEND_Y = 376
QRECTS = ["36 121 278 474", "320 121 278 474", "1002 56 251 452"]   # 8 px round each column's controls

HAZ_Y, HAZ_K = (244, 200, 44), (24, 22, 24)


def accent_of(th):
    """The pedal's panel colour, unless it is too dark to read on the service plate."""
    return th["panel"] if L.lum(th["panel"]) >= 70 else th["lcd"]


# ---------------------------------------------------------------------------------------------------------------------
# Layout
# ---------------------------------------------------------------------------------------------------------------------
def widgets(spec):
    b = spec["bent"]
    out = []
    for ci, col in enumerate(b["cols"]):
        for ri, p in enumerate(col):
            out.append(dict(kind="knob", param=p, var="ab"[ci], x=CELL_X[ci], y=CELL_Y[ri], w=CELL_W, h=CELL_H))
    sw = b["switch"]
    out.append(dict(kind="lever", param=sw["param"], x=CX - L.LEV_W // 2, y=SW_Y, w=L.LEV_W, h=L.LEV_H, n=3))
    for k, t in enumerate(sw["options"]):
        out.append(dict(kind="legend", param=sw["param"], idx=k, n=3, x=CX - 3 * LEG_W // 2 + k * LEG_W, y=SW_Y + 42, w=LEG_W, h=LEG_H,
                        img="bent_sw_%d" % k, text=t.upper()))
    pt = b["patch"]
    out.append(dict(kind="cable", param=pt["param"], x=CAB[0], y=CAB[1], w=CAB[2], h=CAB[3], n=3))
    for k, t in enumerate(pt["options"]):
        out.append(dict(kind="rowleg", param=pt["param"], idx=k, n=3, x=RLEG[0], y=PY + (2 - k) * ROW_H + 5, w=RLEG[1], h=RLEG[2],
                        img="bent_pt_%d" % k, text=t.upper()))
    out.append(dict(kind="route", param=pt["param"], x=SCREEN[0], y=SCREEN[1], w=SCREEN[2], h=SCREEN[3]))
    out.append(dict(kind="bend", param=b["bend"], x=CX - BEND_D // 2, y=BEND_Y, w=BEND_D, h=BEND_D))
    return out


def qcols(spec):
    b = spec["bent"]
    return [list(b["cols"][0]), list(b["cols"][1]), [b["switch"]["param"], b["patch"]["param"], b["bend"]]]


def jack_y(k):
    """Centre of the jacks of patch position k (0 = NORM, the bottom row)."""
    return PY + (2 - k) * ROW_H + 27


def check(spec):
    b = spec["bent"]
    errors = []
    names = [p for q in qcols(spec) for p in q]
    if len(names) != len(set(names)):
        errors.append("a parameter is on the BENT page twice")
    for p in names:
        if p not in spec["params"]:
            errors.append('BENT control "%s" is not a parameter' % p)
    if [len(c) for c in b["cols"]] != [3, 3]:
        errors.append("BENT columns A and B take three knobs each")
    for scr in b["patch"]["screens"]:
        if len(scr["chain"]) > 6 or any(len(n.rstrip("*")) > 6 for n in scr["chain"]):
            errors.append("a ROUTING chain takes at most 6 blocks of at most 6 letters: %s" % scr["chain"])
        nm = [n.rstrip("*") for n in scr["chain"]]
        for a in scr.get("arcs", []):
            if a[0] not in nm or a[1] not in nm:
                errors.append("ROUTING arc %s names a block that is not in %s" % (a[:2], nm))
    ws = [w for w in widgets(spec) if w["kind"] != "route"]
    for i, a in enumerate(ws):
        if a["x"] < 0 or a["y"] < 0 or a["x"] + a["w"] > W or a["y"] + a["h"] > HT:
            errors.append("%s (%s) is off the page" % (a["param"], a["kind"]))
        for c in ws[i + 1:]:
            if a["x"] < c["x"] + c["w"] and c["x"] < a["x"] + a["w"] and a["y"] < c["y"] + c["h"] and c["y"] < a["y"] + a["h"]:
                errors.append("%s (%s) overlaps %s (%s)" % (a["param"], a["kind"], c["param"], c["kind"]))
    for rect, col in zip(QRECTS, qcols(spec)):
        rx, ry, rw, rh = map(int, rect.split())
        for a in ws:
            inside = rx <= a["x"] and a["x"] + a["w"] <= rx + rw and ry <= a["y"] and a["y"] + a["h"] <= ry + rh
            if (a["param"] in col) != inside:
                errors.append("%s (%s) and its Q-Link frame disagree" % (a["param"], a["kind"]))
    if errors:
        raise SystemExit("make_skin: BENT layout check failed:\n  " + "\n  ".join(errors))


# ---------------------------------------------------------------------------------------------------------------------
# Sprites
# ---------------------------------------------------------------------------------------------------------------------
def rowleg_img(text, on, w, h, ink, lamp):
    """A patch row's tap target: a lamp, then the name of the patch."""
    k = 3
    im = L.layer((w * k, h * k))
    cx, cy = 12, h / 2
    if on:
        g = L.layer(im.size)
        ImageDraw.Draw(g).ellipse([(cx - 10) * k, (cy - 10) * k, (cx + 10) * k, (cy + 10) * k], fill=L.rgba(lamp, 190))
        im.alpha_composite(g.filter(ImageFilter.GaussianBlur(3 * k)))
    d = ImageDraw.Draw(im)
    d.ellipse([(cx - 6) * k, (cy - 6) * k, (cx + 6) * k, (cy + 6) * k], fill=(24, 22, 24, 255))
    d.ellipse([(cx - 4.5) * k, (cy - 4.5) * k, (cx + 4.5) * k, (cy + 4.5) * k], fill=L.rgba(lamp if on else L.mix(lamp, (26, 18, 20), 0.74)))
    d.ellipse([(cx - 3) * k, (cy - 3.4) * k, (cx - 0.6) * k, (cy - 1) * k], fill=(255, 255, 255, 200 if on else 60))
    L.ptext(d, 25, cy - 1, text, L.F_LAB, 20, L.rgba(ink, 255 if on else 160), anchor="lm", track=0.5, k=k)
    return L.down(im, w, h)


def bend_img(on, th):
    """The master: a mushroom button in a hazard ring. Pressed and lit when on."""
    n, k = BEND_D, 3
    c = n / 2.0
    sl = L.Slab(n, n, k)
    base = sl.circ(c, c, 60)
    sl.up(base, 4, 3, HAZ_Y)
    yy, xx = np.mgrid[0:n * k, 0:n * k]
    seg = np.floor((np.arctan2(yy - c * k, xx - c * k) + math.pi) / (2 * math.pi) * 18).astype(int) % 2 == 0
    ring = base & ~sl.circ(c, c, 47)
    sl.A[ring & seg] = HAZ_K
    sl.dn(sl.circ(c, c, 47), 3.5, 3, (20, 18, 20))
    lamp = th["lamp"]
    col = L.mix(lamp, (255, 255, 255), 0.16) if on else L.mix(lamp, (26, 8, 10), 0.5)
    dome = sl.circ(c, c + (1.5 if on else 0), 41)
    sl.up(dome, 8 if on else 13, 30, col)
    img = sl.render(base, amb=0.5, gloss=0.5, shin=22, ao=0.12, grain=0)
    out = L.layer(img.size)
    sh = L.layer(img.size)
    ImageDraw.Draw(sh).ellipse([(c - 56) * k, (c - 52) * k, (c + 62) * k, (c + 66) * k], fill=(0, 0, 0, 130))
    out.alpha_composite(sh.filter(ImageFilter.GaussianBlur(3 * k)))
    out.alpha_composite(img)
    if on:
        g = L.layer(img.size)
        ImageDraw.Draw(g).ellipse([(c - 52) * k, (c - 52) * k, (c + 52) * k, (c + 52) * k], fill=L.rgba(lamp, 120))
        out.alpha_composite(g.filter(ImageFilter.GaussianBlur(7 * k)))
    d = ImageDraw.Draw(out)
    dy = 1.5 if on else 0
    L.ptext(d, c + 0.8, c + dy + 0.8, "BEND", L.F_WORD, 21, (0, 0, 0, 120), k=k)
    L.ptext(d, c, c + dy, "BEND", L.F_WORD, 21, L.rgba((255, 250, 240) if on else (226, 208, 200)), k=k)
    return L.down(out, n, n)


def cable_tubes(th, k):
    """The patch cable in position k, as fs_art.flesh tubes: it is made of whatever lives in this pedal."""
    kind, pal = th["creature"]
    c0, c1 = pal[0], pal[1]
    xa, xb, y = JA - CAB[0], JB - CAB[0], jack_y(k) - CAB[1]
    path = [(xa, y), (xa + 7, y + 9), ((xa + xb) / 2.0, y + 16), (xb - 7, y + 9), (xb, y)]
    cable = dict(path=path, r0=6.5, r1=6.5, col=c0)
    pa = dict(path=[(xa, y - 1), (xa, y)], r0=6, r1=6, col=c0, bulb=1.9)
    pb = dict(path=[(xb, y - 1), (xb, y)], r0=6, r1=6, col=c0, bulb=1.9)
    if kind == "tentacle":
        cable["suck"] = c1
    elif kind == "trunk":
        cable["ring"] = 9
        pa["bulb_eye"] = pb["bulb_eye"] = c1
    elif kind == "worm":
        cable["ring"] = 8
        cable["r0"] = cable["r1"] = 7.5
        pb = dict(path=[(xb - 1, y), (xb, y)], r0=8, r1=8.5, col=c0, mouth=(60, 12, 24))
    elif kind == "spine":
        cable.update(bead=1.2, core=tuple(int(v * 0.8) for v in c0), r0=9, r1=9)
        pa["col"] = pb["col"] = c1
    elif kind == "eyedrips":
        pa["bulb_eye"] = pb["bulb_eye"] = c1
    elif kind == "fire":
        cable["col"] = (250, 118, 30)                  # a red-hot wire with burnt ends
        pa["col"] = pb["col"] = (40, 38, 40)
    return [cable, pa, pb]


def cable_strip(th):
    frames = []
    for k in range(3):
        fl = fs_art.flesh(CAB[2], CAB[3], cable_tubes(th, k), gloss=0.6)
        sh = Image.new("L", fl.size, 0)
        sh.paste(fl.split()[3], (3, 5))
        blk = Image.new("RGBA", fl.size, (0, 0, 0, 255))
        blk.putalpha(sh.filter(ImageFilter.GaussianBlur(3)).point(lambda v: int(v * 0.6)))
        blk.alpha_composite(fl)
        frames.append(blk)
    return L.strip_of(frames)


def route_frame(scr, title, th):
    """One frame of the ROUTING monitor: the signal chain top to bottom, the patched path beside it, a few words."""
    w, h = SCREEN[2], SCREEN[3]
    tint = th["lcd"]
    dim = L.mix(tint, (8, 12, 10), 0.5)
    bg = (8, 12, 10)
    im = Image.new("RGB", (w * S, h * S), bg)
    d = ImageDraw.Draw(im)
    chain = scr["chain"]
    n = len(chain)
    bw, bh, x0 = 84, 21, 10
    pitch = min(28.0, (h - 12.0) / n)
    y0 = (h - pitch * n) / 2.0 + (pitch - bh) / 2.0
    pos = {}
    for i, name in enumerate(chain):
        hot, nm = name.endswith("*"), name.rstrip("*")
        y = y0 + i * pitch
        pos[nm] = y + bh / 2.0
        box = [x0 * S, y * S, (x0 + bw) * S, (y + bh) * S]
        if hot:
            d.rectangle(box, fill=tint)
            L.ptext(d, x0 + bw / 2, y + bh / 2 - 1, nm, L.F_PIXB, 16, bg)
        else:
            d.rectangle(box, outline=tint, width=S)
            L.ptext(d, x0 + bw / 2, y + bh / 2 - 1, nm, L.F_PIX, 16, tint)
        if i < n - 1:
            xm, ya, yb = (x0 + bw / 2) * S, (y + bh) * S, (y + pitch) * S
            d.line([xm, ya, xm, yb], fill=tint, width=S)
            d.polygon([(xm - 4 * S, yb - 4 * S), (xm + 4 * S, yb - 4 * S), (xm, yb)], fill=tint)
    for lane, arc in enumerate(scr.get("arcs", [])):
        src, dst, label = arc[0], arc[1], arc[2]
        style = arc[3] if len(arc) > 3 else ""
        lx = x0 + bw + 11 + lane * 13
        ys, yd = pos[src] + (3 if lane else 0), pos[dst] + (3 if lane else 0)
        col = tint if style == "hot" else dim
        wd = int((3 if style == "hot" else 2) * S)
        xr = (x0 + bw) * S
        if style == "cut":
            step = 6 * S
            ya, yb = min(ys, yd) * S, max(ys, yd) * S
            yy = ya
            while yy < yb:
                d.line([lx * S, yy, lx * S, min(yy + step * 0.5, yb)], fill=col, width=wd)
                yy += step
            ym = (ys + yd) / 2.0 * S
            for sgn in (-1, 1):
                d.line([(lx - 6) * S, ym - sgn * 6 * S, (lx + 6) * S, ym + sgn * 6 * S], fill=tint, width=int(3 * S))
        else:
            d.line([xr, ys * S, lx * S, ys * S, lx * S, yd * S, xr + 6 * S, yd * S], fill=col, width=wd, joint="curve")
            d.polygon([(xr + 8 * S, (yd - 5) * S), (xr + 8 * S, (yd + 5) * S), (xr + 1 * S, yd * S)], fill=col)
        if label:
            L.ptext(d, lx + (13 if style == "cut" else 6), (ys + yd) / 2.0 - 1, label, L.F_PIX, 16,
                    tint if style in ("hot", "cut") else dim, anchor="lm")
    tx = 162
    d.rectangle([tx * S, 8 * S, (w - 8) * S, 30 * S], fill=tint)
    L.ptext(d, (tx + w - 8) / 2.0, 18, title, L.F_PIXB, 16, bg)
    for i, ln in enumerate(scr.get("text", [])):
        L.ptext(d, tx, 46 + i * 20, ln, L.F_PIX, 16, tint, anchor="lm")
    A = np.asarray(im).astype(np.float32)
    hh, ww = A.shape[:2]
    yy, xx = np.mgrid[0:hh, 0:ww].astype(np.float32)
    A *= np.where((yy // S) % 2 == 1, 0.8, 1.0)[..., None]                       # scanlines
    A *= (1.0 - 0.45 * np.clip(np.hypot((xx - ww / 2) / (ww * 0.62), (yy - hh / 2) / (hh * 0.62)) - 0.55, 0, 1))[..., None]
    A += np.random.default_rng(4).normal(0, 4, A.shape[:2])[..., None]
    im = Image.fromarray(np.clip(A, 0, 255).astype(np.uint8), "RGB").convert("RGBA")
    gl = L.layer(im.size)
    ImageDraw.Draw(gl).ellipse([-0.2 * ww, -0.8 * hh, 0.9 * ww, 0.28 * hh], fill=(255, 255, 255, 26))
    im.alpha_composite(gl.filter(ImageFilter.GaussianBlur(6 * S)))
    m = Image.new("L", im.size, 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, ww - 1, hh - 1], radius=16 * S, fill=255)
    im.putalpha(m)
    return L.down(im, w, h)


KNOB_IMG = {}


def make_assets(spec, assets):
    """New PNGs for the BENT page ({name: image}). The bend knobs reuse the PEDAL page's knob strips when it has them."""
    th = L.theme_of(spec)
    b = spec["bent"]
    out = {}
    for var, pedal, pal in (("a", "knob_k1.png", th["knobs"][1]), ("b", "knob_k2.png", th["knobs"][2])):
        if pedal in assets:
            KNOB_IMG[var] = pedal
        else:
            KNOB_IMG[var] = "bent_knob_%s.png" % var
            out[KNOB_IMG[var]] = L.knob_strip(KNOB, pal[0], pal[1])
    out["bent_lever.png"] = L.lever_strip(3, th["key"])
    ink = th["ink_module"]
    for wd in widgets(spec):
        if wd["kind"] == "legend":
            for on in (0, 1):
                out[wd["img"] + ("_on.png" if on else "_off.png")] = L.legend_img(wd["text"], on, wd["w"], wd["h"], ink, th["lamp"])
        elif wd["kind"] == "rowleg":
            for on in (0, 1):
                out[wd["img"] + ("_on.png" if on else "_off.png")] = rowleg_img(wd["text"], on, wd["w"], wd["h"], ink, th["lamp"])
    out["bent_cable.png"] = cable_strip(th)
    pt = b["patch"]
    out["bent_route.png"] = L.strip_of([route_frame(scr, pt["options"][k].upper(), th) for k, scr in enumerate(pt["screens"])])
    out["bent_bend_on.png"], out["bent_bend_off.png"] = bend_img(True, th), bend_img(False, th)
    return out


# ---------------------------------------------------------------------------------------------------------------------
# Background art
# ---------------------------------------------------------------------------------------------------------------------
def _sticker(kind, w, h, seed, rot):
    art = fs_art.scene(kind, w, h, seed=seed, scale=S).convert("RGBA")
    pad = 4 * S
    im = Image.new("RGBA", (art.width + 2 * pad, art.height + 2 * pad), (246, 242, 232, 255))
    im.paste(art, (pad, pad))
    m = Image.new("L", im.size, 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, im.width - 1, im.height - 1], radius=7 * S, fill=255)
    im.putalpha(m)
    return im.rotate(rot, expand=True, resample=Image.BICUBIC)


def _paste_shadowed(img, top, at, blur=2.5, off=(2, 3), strength=0.5):
    sh = Image.new("L", (top.width + 40, top.height + 40), 0)
    sh.paste(top.split()[3], (20 + off[0] * S, 20 + off[1] * S))
    blk = Image.new("RGBA", sh.size, (0, 0, 0, 255))
    blk.putalpha(sh.filter(ImageFilter.GaussianBlur(blur * S)).point(lambda v: int(v * strength)))
    for im, (x, y) in ((blk, (at[0] - 20, at[1] - 20)), (top, at)):
        box = (max(0, -x), max(0, -y), min(im.width, img.width - x), min(im.height, img.height - y))
        if box[2] > box[0] and box[3] > box[1]:
            img.alpha_composite(im.crop(box), (max(0, x), max(0, y)))


def unit_art(spec, th):
    b = spec["bent"]
    ux, uy, w, h = UNIT
    acc = accent_of(th)

    def Lc(box):
        return (box[0] - ux, box[1] - uy) + tuple(box[2:])
    sl = L.Slab(w, h)
    body = sl.rr((0, 0, w, h), 30)
    sl.up(body, 9, 8, th["bezel"])
    sl.up(sl.rr((BEZ, BEZ, w - 2 * BEZ, h - 2 * BEZ), 19), 2.5, 2.5, th["body"])
    sl.dn(sl.rr(Lc(HEAD), 12), 1.6, 1.6, th["panel"])
    band = sl.rr(Lc((HEAD[0] + 8, HEAD[1] + HEAD[3] - 17, HEAD[2] - 16, 10)), 2)
    yy, xx = np.mgrid[0:h * S, 0:w * S]
    st = ((xx + yy) // (9 * S)) % 2 == 0
    sl.A[band & st] = HAZ_Y
    sl.A[band & ~st] = HAZ_K
    sl.dn(sl.rr(Lc(PLATE), 12), 3, 2.5, PLATE_COL)
    for wd in widgets(spec):
        if wd["kind"] == "knob":
            x, y = wd["x"] - ux, wd["y"] - uy
            sl.dn(sl.rr((x + CNT[0], y + CNT[1], CNT[2], CNT[3]), 4), 2.4, 2.0, (8, 8, 9))
            sl.dn(sl.circ(x + KNOB_AT[0] + KNOB / 2, y + KNOB_AT[1] + KNOB / 2, 41), 1.4, 1.8, (22, 21, 24))
    for ry in CELL_Y[1:]:                                                          # a groove between the rows
        sl.dn(sl.rr((PLATE[0] - ux + 16, ry - uy - 9, PLATE[2] - 32, 2.4), 1), 1.4, 1.0, (16, 15, 18))
    for (sx, sy) in ((PLATE[0] + 14, PLATE[1] + 14), (PLATE[0] + PLATE[2] - 14, PLATE[1] + 14),
                     (PLATE[0] + 14, PLATE[1] + PLATE[3] - 14), (PLATE[0] + PLATE[2] - 14, PLATE[1] + PLATE[3] - 14)):
        sl.up(sl.circ(sx - ux, sy - uy, 4.5), 1.3, 1.5, (150, 148, 144))
        sl.dn(sl.rr((sx - ux - 3.6, sy - uy - 0.8, 7.2, 1.6), 0.5), 1.0, 0.6, (50, 48, 48))
    img = sl.render(body)
    d = ImageDraw.Draw(img)
    ip = th["ink_panel"]
    # header: the word, what it is, a sticker
    hx, hy = HEAD[0] - ux, HEAD[1] - uy
    img.alpha_composite(L.wordmark_img("BENT", 176, 58, ip, seed=11), ((hx + 12) * S, (hy + 2) * S))
    d = ImageDraw.Draw(img)
    L.ptext(d, hx + 202, hy + 22, "MOD BAY  //  %s" % b["rev"], L.F_LAB, 21, L.rgba(ip), anchor="lm", track=1.0)
    L.ptext(d, hx + 202, hy + 44, "BEND OFF = THE STOCK PEDAL", L.F_TXT, 13, L.rgba(ip, 210), anchor="lm", track=0.8)
    st_img = _sticker(spec["mascot"], 118, 50, seed=spec.get("seed", 1), rot=-4)
    _paste_shadowed(img, st_img, ((hx + HEAD[2] - 142) * S, (hy + 1) * S))
    d = ImageDraw.Draw(img)
    # the six bends
    for i, wd in enumerate(w_ for w_ in widgets(spec) if w_["kind"] == "knob"):
        x, y = wd["x"] - ux, wd["y"] - uy
        cx, cy = x + KNOB_AT[0] + KNOB / 2, y + KNOB_AT[1] + KNOB / 2
        for t in range(11):
            a = math.radians(-225 + 27 * t)
            r = 2.3 if t in (0, 10) else 1.5
            px, py = (cx + 45 * math.cos(a)) * S, (cy + 45 * math.sin(a)) * S
            d.ellipse([px - r * S, py - r * S, px + r * S, py + r * S], fill=L.rgba(L.PAPER, 215))
        L.ptext(d, x + NAME_AT[0], y + NAME_AT[1], spec.get("labels", {}).get(wd["param"], wd["param"].upper()), L.F_LAB, 23,
                L.rgba(L.PAPER), anchor="lm", track=0.9)
    sh = Image.new("L", img.size, 0)                                               # knob shadows
    ds = ImageDraw.Draw(sh)
    for wd in widgets(spec):
        if wd["kind"] == "knob":
            cx, cy = wd["x"] - ux + KNOB_AT[0] + KNOB / 2 + 5, wd["y"] - uy + KNOB_AT[1] + KNOB / 2 + 8
            r = KNOB * 0.47
            ds.ellipse([(cx - r) * S, (cy - r) * S, (cx + r) * S, (cy + r) * S], fill=150)
    blk = Image.new("RGBA", img.size, (0, 0, 0, 255))
    blk.putalpha(sh.filter(ImageFilter.GaussianBlur(4.5 * S)))
    img.alpha_composite(blk)
    for i, wd in enumerate(w_ for w_ in widgets(spec) if w_["kind"] == "knob"):
        note = b.get("notes", {}).get(wd["param"])
        if note:
            tape = L.dymo(note.upper(), tape=acc, ink=L.ink_on(acc), seed=20 + i)
            _paste_shadowed(img, tape, ((wd["x"] - ux + NOTE_AT[0]) * S, (wd["y"] - uy + NOTE_AT[1]) * S), blur=1.5, off=(1, 2), strength=0.6)
    return img


def tank_picture(spec, th):
    """What is in the specimen tank (page scale S, GLASS size)."""
    w, h = GLASS[2], GLASS[3]
    kind, pal = th["creature"]
    lcd = th["lcd"]
    yy, xx = np.mgrid[0:h * S, 0:w * S].astype(np.float32)
    t = yy / (h * S)
    A = (np.array(L.mix(lcd, (6, 10, 10), 0.72), np.float32)[None, None, :] * (1.0 - 0.55 * t)[..., None]
         + np.array((4, 6, 8), np.float32)[None, None, :])
    A += np.random.default_rng(6).normal(0, 2.0, A.shape[:2])[..., None]
    im = L.to_img(A, np.full((h * S, w * S), 255, np.uint8))
    if kind == "fire":
        cre = fs_art.flames(w, h, scale=S)
        cre.alpha_composite(fs_art.appendage("drips", w, h, pal, seed=spec.get("seed", 3), scale=S))
    else:
        cre = fs_art.appendage(kind, w, h, pal, seed=spec.get("seed", 3), scale=S)
    im.alpha_composite(cre)
    tint = L.layer(im.size)
    ImageDraw.Draw(tint).rectangle([0, 0, im.width, im.height], fill=L.rgba(lcd, 22))
    im.alpha_composite(tint)
    rng = random.Random(spec.get("seed", 3) + 9)
    d = ImageDraw.Draw(im)
    for _ in range(26):                                                            # bubbles
        bx, by, br = rng.uniform(0.04, 0.96) * w, rng.uniform(0.05, 0.97) * h, rng.uniform(1.6, 5.5)
        d.ellipse([(bx - br) * S, (by - br) * S, (bx + br) * S, (by + br) * S], outline=(255, 255, 255, 120), width=max(1, S // 2 + 1))
        d.ellipse([(bx - br * 0.5) * S, (by - br * 0.6) * S, (bx - br * 0.1) * S, (by - br * 0.2) * S], fill=(255, 255, 255, 190))
    gl = L.layer(im.size)
    dg = ImageDraw.Draw(gl)
    dg.polygon([(im.width * 0.16, 0), (im.width * 0.32, 0), (im.width * 0.12, im.height), (-im.width * 0.04, im.height)], fill=(255, 255, 255, 30))
    dg.polygon([(im.width * 0.38, 0), (im.width * 0.43, 0), (im.width * 0.23, im.height), (im.width * 0.18, im.height)], fill=(255, 255, 255, 20))
    dg.rectangle([0, 0, im.width, 7 * S], fill=(0, 0, 0, 110))
    dg.rectangle([0, 0, 6 * S, im.height], fill=(0, 0, 0, 80))
    dg.rectangle([0, im.height - 3 * S, im.width, im.height], fill=(255, 255, 255, 26))
    im.alpha_composite(gl.filter(ImageFilter.GaussianBlur(1.6 * S)))
    m = Image.new("L", im.size, 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, im.width - 1, im.height - 1], radius=8 * S, fill=255)
    im.putalpha(m)
    return im


def module_art(spec, th):
    b = spec["bent"]
    mx, my, w, h = MOD
    dark = (16, 15, 17)

    def Lc(box):
        return (box[0] - mx, box[1] - my) + tuple(box[2:])
    sl = L.Slab(w, h)
    body = sl.rr((0, 0, w, h), 24)
    sl.up(body, 9, 8, th["module"])
    sl.up(sl.rr(Lc(HOOD), 20), 9, 7, th["hood"])
    sl.dn(sl.rr(Lc(WELL), 22), 12, 9, (10, 10, 12))
    for i in range(6):                                                             # vent slots in the hood's chin
        sl.dn(sl.rr((HOOD[0] - mx + 206 + i * 14, HOOD[1] - my + 214, 7, 12), 2), 2.5, 2, (12, 12, 14))
    sl.up(sl.rr(Lc(TANK), 16), 7, 6, th["hood"])
    sl.dn(sl.rr(Lc(GLASS), 10), 6, 5, (10, 12, 12))
    for bx in (TANK[0] + 16, TANK[0] + TANK[2] - 16):                              # lid bolts
        sl.up(sl.circ(bx - mx, TANK[1] - my + 13, 4.5), 1.4, 1.5, (170, 168, 162))
    wl = [w_ for w_ in widgets(spec)]
    for wd in wl:
        if wd["kind"] == "lever":
            sl.dn(sl.rr(Lc((wd["x"] + 1, wd["y"] + 7, wd["w"] - 2, wd["h"] - 14)), 9), 4, 3, (30, 28, 30))
        elif wd["kind"] == "bend":
            sl.dn(sl.circ(wd["x"] - mx + BEND_D / 2, wd["y"] - my + BEND_D / 2, 64), 2.5, 2.5, mix_dark(th["module"]))
    sl.dn(sl.rr(Lc((CAB[0] - 6, PY - 2, CAB[2] + 12, 3 * ROW_H + 4)), 10), 2.6, 2.2, (34, 33, 37))      # the jack field
    for k in range(3):
        for jx in (JA, JB):
            sl.up(sl.circ(jx - mx, jack_y(k) - my, 12.5), 2.6, 2.2, (188, 186, 180))
            sl.dn(sl.circ(jx - mx, jack_y(k) - my, 6.5), 6, 3.5, (8, 8, 9))
    sl.dn(sl.rr((CX - mx - 120, 520 - my, 240, 76), 8), 1.6, 1.6, mix_dark(th["module"], 0.12))        # nameplate
    for (sx, sy) in ((16, 16), (w - 16, 16), (16, h - 16), (w - 16, h - 16)):
        sl.up(sl.circ(sx, sy, 5), 1.4, 1.6, L.mix(th["module"], (255, 255, 255), 0.3))
        sl.dn(sl.rr((sx - 4, sy - 0.8, 8, 1.6), 0.5), 1.0, 0.6, L.mix(th["module"], (0, 0, 0), 0.6))
    img = sl.render(body, seed=2)
    img.alpha_composite(tank_picture(spec, th), ((GLASS[0] - mx) * S, (GLASS[1] - my) * S))
    d = ImageDraw.Draw(img)
    im_, ih = th["ink_module"], L.ink_on(th["hood"])
    hx, hy = HOOD[0] - mx, HOOD[1] - my
    d.ellipse([(hx + 30) * S, (hy + 216) * S, (hx + 38) * S, (hy + 224) * S], fill=L.rgba(th["lamp"]))
    L.ptext(d, hx + 46, hy + 220, "ROUTING", L.F_TXT, 12, L.rgba(ih, 190), anchor="lm", track=1.2)
    # column C
    sw, pt = b["switch"], b["patch"]
    L.ptext(d, CX - 117 - mx, SW_Y - 22 - my, spec.get("labels", {}).get(sw["param"], sw["param"].upper()), L.F_LAB, 20, L.rgba(im_),
            anchor="lm", track=1.0)
    L.ptext(d, CX - 117 - mx, PY - 17 - my, "PATCH", L.F_LAB, 20, L.rgba(im_), anchor="lm", track=1.0)
    jl = [("PARK", "PARK")] + [tuple(j) for j in pt["jacks"]]
    for k in range(3):
        for jx, txt in zip((JA, JB), jl[k]):
            L.ptext(d, jx - mx, jack_y(k) - 20 - my, txt, L.F_TXT, 12, L.rgba((226, 222, 212)), track=0.5)
    # nameplate
    img.alpha_composite(L.wordmark_img(spec["wordmark"], 228, 46, im_, seed=len(spec["wordmark"])), ((CX - mx - 114) * S, (522 - my) * S))
    d = ImageDraw.Draw(img)
    L.ptext(d, CX - mx, 584 - my, "%s  //  GREASYCRATEZ" % b["rev"], L.F_TXT, 12, L.rgba(im_, 200), track=1.0)
    acc = accent_of(th)
    tapes = [(sw.get("note"), CX + 117, SW_Y - 34, 31), (pt.get("note"), CX + 117, PY - 27, 32),
             (b.get("tank"), TANK[0] + TANK[2] - 30, TANK[1] + 3, 33)]
    for (txt, xr, y, seed) in tapes:                                               # label-maker notes, right-aligned
        if txt:
            tape = L.dymo(txt.upper(), tape=acc, ink=L.ink_on(acc), seed=seed)
            _paste_shadowed(img, tape, (int((xr - mx) * S - tape.width), int((y - my) * S)), blur=1.5, off=(1, 2), strength=0.6)
    if b.get("bend_note"):
        tape = L.dymo(b["bend_note"].upper(), tape=(26, 24, 26), ink=(244, 242, 236), seed=34)
        _paste_shadowed(img, tape, (int((CX - 117 - mx) * S), int((BEND_Y - 22 - my) * S)), blur=1.5, off=(1, 2), strength=0.6)
    return img


def mix_dark(c, t=0.3):
    return L.mix(c, (0, 0, 0), t)


def background(spec):
    th = L.theme_of(spec)
    page = ImageOps.mirror(L.page_bg(th))
    L.wires(page, th, None)
    unit, mod = unit_art(spec, th), module_art(spec, th)
    L.shadow(page, unit.split()[3], (UNIT[0], UNIT[1]))
    L.shadow(page, mod.split()[3], (MOD[0], MOD[1]))
    page.alpha_composite(unit, (UNIT[0] * S, UNIT[1] * S))
    page.alpha_composite(mod, (MOD[0] * S, MOD[1] * S))
    return L.down(page, W, HT).convert("RGB")


# ---------------------------------------------------------------------------------------------------------------------
# TUI.json
# ---------------------------------------------------------------------------------------------------------------------
def tui(spec, H):
    """Returns (definitions [(name, def)], page children, Q-Link rectangles). H(param) -> "Parameter N"."""
    vcol = L.argb((240, 234, 216))
    defs = []
    for var in ("a", "b"):
        kids = [L.focus_child(CELL_W, CELL_H),
                entry("knob", "Knob", knob_filmstrip_data(KNOB_IMG[var], 101), "%d %d %d %d" % (KNOB_AT[0], KNOB_AT[1], KNOB, KNOB),
                      "No", "Show", "Always"),
                entry("value", "Label", L.value_label(vcol, 20.0), "%d %d %d %d" % CNT, "No", "Show", "Always")]
        defs.append(("bent_cell_%s" % var, component_definition(L.knob_acts(), kids, "00000000")))
    defs.append(("bent_lever", L.lever_def("bent_lever.png", 3)))
    kids = [L.focus_child(CAB[2], CAB[3]),
            entry("cable", "Knob", knob_filmstrip_data("bent_cable.png", 3, drag="Vertical"), "0 0 %d %d" % (CAB[2], CAB[3]), "No", "Show", "Always")]
    defs.append(("bent_patch", component_definition(L.knob_acts(), kids, "00000000")))
    ch = []
    hd = obj(("version", 1), ("handleName", "Data"))
    for wd in widgets(spec):
        p, k = wd["param"], wd["kind"]
        remap = [("Data", H(p))]
        rect = "%d %d %d %d" % (wd["x"], wd["y"], wd["w"], wd["h"])
        if k == "knob":
            ch.append(entry(p, "bent_cell_%s" % wd["var"], hd, rect, "Yes", "Hide", "Always", remap=remap))
        elif k == "lever":
            ch.append(entry(p + " lever", "bent_lever", hd, rect, "Yes", "Hide", "Always", remap=remap))
        elif k in ("legend", "rowleg"):
            ch.append(entry("%s %d" % (p, wd["idx"]), "Button", button_data(wd["img"] + "_on.png", wd["img"] + "_off.png", wd["idx"], wd["n"]),
                            rect, "No", "Hide", "Always", remap=remap))
        elif k == "cable":
            ch.append(entry(p + " cable", "bent_patch", hd, rect, "Yes", "Hide", "Always", remap=remap))
        elif k == "route":
            strip = obj(("version", 2), ("imageType", "FilmStrip"), ("colour", "0"), ("image", "bent_route.png"),
                        ("numFrames", 3), ("handleName", "Data"))
            ch.append(entry(p + " route", "Image", strip, rect, "No", "Hide", "Always", remap=remap))
        elif k == "bend":
            ch.append(entry(p, "Button", button_data("bent_bend_on.png", "bent_bend_off.png", 1, 1), rect, "Yes", "Hide", "Always",
                            remap=remap))
    return defs, ch, list(QRECTS)


# ---------------------------------------------------------------------------------------------------------------------
# Offline preview
# ---------------------------------------------------------------------------------------------------------------------
def demo_of(spec):
    """Preview values: a few bends turned up, the switch and the patch in their middle position, Bend on."""
    b = spec["bent"]
    vals = [40, 25, 0, 35, 50, 15]
    out = {}
    for i, p in enumerate(b["cols"][0] + b["cols"][1]):
        out[p] = (vals[i] / 100.0, "%d %%" % vals[i])
    out[b["switch"]["param"]] = 1
    out[b["patch"]["param"]] = 1
    out[b["bend"]] = 1
    out.update(b.get("demo", {}))
    return out


def preview(bg, spec, assets, rects=None):
    """The page as the MPC draws it (1280 x 628 RGBA)."""
    from PIL import ImageFont
    im = bg.copy().convert("RGBA")
    demo = demo_of(spec)
    ov = L.layer((W, HT))
    d = ImageDraw.Draw(ov)
    vf = ImageFont.truetype(L.F_TXT, 19)
    for wd in widgets(spec):
        p, k = wd["param"], wd["kind"]
        if k == "knob":
            norm, text = demo[p]
            im.alpha_composite(L.frame(assets[KNOB_IMG[wd["var"]]], int(round(norm * 100)), 101), (wd["x"] + KNOB_AT[0], wd["y"] + KNOB_AT[1]))
            d.text((wd["x"] + CNT[0] + CNT[2] / 2, wd["y"] + CNT[1] + CNT[3] / 2), text, font=vf, fill=(240, 234, 216, 255), anchor="mm")
        elif k == "lever":
            im.alpha_composite(L.frame(assets["bent_lever.png"], demo[p], 3), (wd["x"], wd["y"]))
        elif k in ("legend", "rowleg"):
            im.alpha_composite(assets[wd["img"] + ("_on.png" if demo[p] == wd["idx"] else "_off.png")], (wd["x"], wd["y"]))
        elif k == "cable":
            im.alpha_composite(L.frame(assets["bent_cable.png"], demo[p], 3), (wd["x"], wd["y"]))
        elif k == "route":
            im.alpha_composite(L.frame(assets["bent_route.png"], demo[p], 3), (wd["x"], wd["y"]))
        elif k == "bend":
            im.alpha_composite(assets["bent_bend_on.png" if demo[p] else "bent_bend_off.png"], (wd["x"], wd["y"]))
    im.alpha_composite(ov)
    if rects:
        ov = L.layer((W, HT))
        d = ImageDraw.Draw(ov)
        for qr in rects:
            x, y, w, h = map(int, qr.split())
            d.rounded_rectangle([x, y, x + w, y + h], radius=10, outline=(255, 162, 26, 255), width=3)
        im.alpha_composite(ov)
    return im
