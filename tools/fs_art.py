#!/usr/bin/env python3
"""fs_art.py - drawing core of the Freakshow wave's skin kit (GreasyCratez, 2026-12-06).

Three things live here, all original artwork drawn by code (nothing is traced or copied):
  * relief shading: lit(albedo, height) turns a height map into moulded, top-left-lit plastic (the "3D render" look);
  * Ink: a small lowbrow-cartoon toolkit (fat outlines, flat colour, halftone dots) and the seven window illustrations;
  * flesh(): glossy 3D tubes (tentacles, worms, drips, bone chains) for the creature that hangs under each side module.

The same file is copied into tools/ of every Freakshow tribute plugin, next to fs_lab.py. Keep the copies identical.
"""
import math
import os
import random

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage

HERE = os.path.dirname(os.path.abspath(__file__))
FONTS = os.path.join(HERE, "fonts")
F_COMIC = os.path.join(FONTS, "Bangers-Regular.ttf")
INK = (20, 16, 18)
CREAM = (240, 232, 212)

# ---------------------------------------------------------------------------------------------------------------------
# Relief shading
# ---------------------------------------------------------------------------------------------------------------------
_L = np.array([-0.46, -0.62, 0.64])
_L /= np.linalg.norm(_L)
_HV = _L + np.array([0.0, 0.0, 1.0])
_HV /= np.linalg.norm(_HV)


def bump(mask, height, bevel, rounded=True):
    """Height of a raised shape: 0 at the edge of the mask, `height` once `bevel` pixels inside."""
    d = ndimage.distance_transform_edt(mask)
    t = np.clip(d / max(bevel, 1e-6), 0.0, 1.0)
    return (height * (np.sqrt(1.0 - (1.0 - t) ** 2) if rounded else t)).astype(np.float32)


def shade(H, amb=0.55, gloss=0.12, shin=16, ao=0.0, ao_r=6.0):
    """(diffuse factor, specular add) of height map H under one top-left light; a flat surface gets (1, 0)."""
    gy, gx = np.gradient(H.astype(np.float32))
    inv = 1.0 / np.sqrt(gx * gx + gy * gy + 1.0)
    nx, ny, nz = -gx * inv, -gy * inv, inv
    diff = np.clip(nx * _L[0] + ny * _L[1] + nz * _L[2], 0.0, None)
    sh = (amb + (1.0 - amb) * diff) / (amb + (1.0 - amb) * _L[2])
    if ao:
        sh = sh / (1.0 + ao * np.clip(ndimage.gaussian_filter(H, ao_r) - H, 0.0, None))
    sp = np.clip(nx * _HV[0] + ny * _HV[1] + nz * _HV[2], 0.0, 1.0) ** shin - _HV[2] ** shin
    return sh.astype(np.float32), (255.0 * gloss * np.clip(sp, 0.0, None)).astype(np.float32)


def lit(A, H, amb=0.55, gloss=0.12, shin=16, ao=0.0, ao_r=6.0):
    """Shade albedo A (h, w, 3) by height map H; returns float RGB 0..255."""
    sh, sp = shade(H, amb, gloss, shin, ao, ao_r)
    return np.clip(A * sh[..., None] + sp[..., None], 0, 255)


# ---------------------------------------------------------------------------------------------------------------------
# Geometry helpers
# ---------------------------------------------------------------------------------------------------------------------
def catmull(pts, closed=True, n=10):
    P = [np.array(p, float) for p in pts]
    N = len(P)
    out = []
    last = N if closed else N - 1
    for i in range(last):
        if closed:
            p0, p1, p2, p3 = P[(i - 1) % N], P[i], P[(i + 1) % N], P[(i + 2) % N]
        else:
            p0, p1, p2, p3 = P[max(i - 1, 0)], P[i], P[i + 1], P[min(i + 2, N - 1)]
        for k in range(n):
            t = k / n
            out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t
                              + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3))
    if not closed:
        out.append(P[-1])
    return [(float(p[0]), float(p[1])) for p in out]


def rot_pt(x, y, cx, cy, deg):
    a = math.radians(deg)
    dx, dy = x - cx, y - cy
    return (cx + dx * math.cos(a) - dy * math.sin(a), cy + dx * math.sin(a) + dy * math.cos(a))


def _T(cx, cy, u):
    return lambda pts: [(cx + x * u, cy + y * u) for x, y in pts]


# ---------------------------------------------------------------------------------------------------------------------
# Ink: fat-outline cartoon drawing, supersampled
# ---------------------------------------------------------------------------------------------------------------------
class Ink:
    def __init__(self, w, h, bg=None, ss=3):
        self.w, self.h, self.s = w, h, ss
        self.im = Image.new("RGBA", (w * ss, h * ss), (tuple(bg) + (255,)) if bg else (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.im)

    def _q(self, pts):
        return [(x * self.s, y * self.s) for x, y in pts]

    def fill(self, col):
        self.d.rectangle([0, 0, self.im.width, self.im.height], fill=tuple(col) + (255,))

    def out(self, scale=1):
        return self.im.resize((self.w * scale, self.h * scale), Image.LANCZOS)

    # -- shapes -------------------------------------------------------------------------------------------------------
    def blob(self, pts, fill, ol=2.5, ink=INK, smooth=True):
        q = self._q(catmull(pts, True, 10) if smooth else pts)
        if fill is not None:
            self.d.polygon(q, fill=tuple(fill))
        if ol:
            self.d.line(q + [q[0], q[1]], fill=tuple(ink), width=max(1, int(round(ol * self.s))), joint="curve")

    def poly(self, pts, fill, ol=2.5, ink=INK):
        self.blob(pts, fill, ol, ink, smooth=False)

    def ell(self, cx, cy, rx, ry, fill, ol=2.5, rot=0.0, ink=INK):
        pts = []
        for k in range(40):
            a = 2 * math.pi * k / 40
            pts.append(rot_pt(cx + rx * math.cos(a), cy + ry * math.sin(a), cx, cy, rot))
        self.blob(pts, fill, ol, ink, smooth=False)

    def rrect(self, cx, cy, w, h, r, rot, fill, ol=2.5, ink=INK):
        pts = []
        for (sx, sy, a0) in ((1, -1, -90), (1, 1, 0), (-1, 1, 90), (-1, -1, 180)):
            ox, oy = cx + sx * (w / 2 - r), cy + sy * (h / 2 - r)
            for k in range(7):
                a = math.radians(a0 + 90 * k / 6)
                pts.append(rot_pt(ox + r * math.cos(a), oy + r * math.sin(a), cx, cy, rot))
        self.blob(pts, fill, ol, ink, smooth=False)

    def stroke(self, pts, width, col, smooth=True):
        p = catmull(pts, False, 10) if (smooth and len(pts) > 2) else pts
        q = self._q(p)
        wd = max(1, int(round(width * self.s)))
        self.d.line(q, fill=tuple(col), width=wd, joint="curve")
        for (x, y) in (q[0], q[-1]):
            self.d.ellipse([x - wd / 2, y - wd / 2, x + wd / 2, y + wd / 2], fill=tuple(col))

    def lump(self, circles, fill, ol=2.5, ink=INK):
        """Union of circles with one outline round the lot: clouds, smoke, lumpy bodies."""
        s = self.s
        if ol:
            for (x, y, r) in circles:
                self.d.ellipse([(x - r - ol) * s, (y - r - ol) * s, (x + r + ol) * s, (y + r + ol) * s], fill=tuple(ink))
        for (x, y, r) in circles:
            self.d.ellipse([(x - r) * s, (y - r) * s, (x + r) * s, (y + r) * s], fill=tuple(fill))

    def tube(self, pts, r0, r1, fill, ol=2.5, rings=0, ringcol=None, ink=INK):
        arr, _ = _resample(pts, max(0.6, 0.3 * min(r0, r1)), 20 if len(pts) > 2 else 1)
        p = [(float(x), float(y)) for x, y in arr] + [tuple(pts[-1])]
        n = len(p)
        self.lump([(x, y, r0 + (r1 - r0) * i / (n - 1)) for i, (x, y) in enumerate(p)], fill, ol, ink)
        for k in range(1, rings + 1):
            i = int(k * (n - 1) / (rings + 1))
            (x, y), (xa, ya), (xb, yb) = p[i], p[max(i - 1, 0)], p[min(i + 1, n - 1)]
            dx, dy = xb - xa, yb - ya
            ln = math.hypot(dx, dy) or 1.0
            r = (r0 + (r1 - r0) * i / (n - 1)) * 0.86
            self.stroke([(x - dy / ln * r, y + dx / ln * r), (x + dy / ln * r, y - dx / ln * r)], max(1.2, ol * 0.7),
                        ringcol or ink, smooth=False)

    def star(self, x, y, r, fill, n=5, inner=0.45, ol=2.5, rot=0.0, ink=INK):
        pts = []
        for k in range(2 * n):
            a = math.radians(rot) + math.pi * k / n - math.pi / 2
            rr = r if k % 2 == 0 else r * inner
            pts.append((x + rr * math.cos(a), y + rr * math.sin(a)))
        self.poly(pts, fill, ol, ink)

    def burst(self, cx, cy, n, col):
        R = self.w + self.h
        for i in range(n):
            a0, a1 = 2 * math.pi * i / n, 2 * math.pi * (i + 0.5) / n
            self.d.polygon(self._q([(cx, cy), (cx + R * math.cos(a0), cy + R * math.sin(a0)),
                                    (cx + R * math.cos(a1), cy + R * math.sin(a1))]), fill=tuple(col))

    def teeth(self, x0, x1, y, n, hgt, fill=CREAM, ol=1.5):
        st = (x1 - x0) / n
        for i in range(n):
            self.poly([(x0 + i * st, y), (x0 + (i + 1) * st, y), (x0 + (i + 0.5) * st, y + hgt)], fill, ol)

    def eye(self, cx, cy, r, iris, look=(0.0, 0.0), lid=0.0, lidcol=None, ol=2.5, pupil=0.5):
        self.ell(cx, cy, r, r, (250, 248, 240), ol)
        ix, iy = cx + look[0] * r * 0.38, cy + look[1] * r * 0.38
        self.ell(ix, iy, r * 0.56, r * 0.56, iris, ol * 0.7)
        self.ell(ix, iy, r * 0.56 * pupil, r * 0.56 * pupil, INK, 0)
        self.ell(ix - r * 0.18, iy - r * 0.2, r * 0.12, r * 0.12, (255, 255, 255), 0)
        if lid > 0:
            s, phi = self.s, 38 + 52 * lid
            self.d.chord([(cx - r) * s, (cy - r) * s, (cx + r) * s, (cy + r) * s], 270 - phi, 270 + phi,
                         fill=tuple(lidcol or INK), outline=INK, width=max(1, int(ol * s)))

    def shape(self, norm, x, y, s, fill, ol=2.5, rot=0.0, smooth=True, ink=INK):
        self.blob([rot_pt(x + px * s, y + py * s, x, y, rot) for px, py in norm], fill, ol, ink, smooth)

    def bolt(self, x, y, s, fill, rot=0.0, ol=2.5):
        self.shape([(0.1, -1), (0.55, -1), (0.2, -0.15), (0.6, -0.15), (-0.35, 1), (-0.05, 0.1), (-0.5, 0.1)], x, y, s, fill, ol,
                   rot, smooth=False)

    def flame(self, x, y, s, c1, c2, ol=2.5, rot=0.0):
        f = [(0.05, -1.0), (0.2, -0.5), (0.48, -0.2), (0.5, 0.3), (0.3, 0.62), (0, 0.72), (-0.3, 0.62), (-0.5, 0.3),
             (-0.36, -0.1), (-0.3, -0.55), (-0.12, -0.3)]
        self.shape(f, x, y, s, c1, ol, rot)
        self.shape(f, x + 0.02 * s, y + 0.26 * s, s * 0.55, c2, 0, rot)

    def drop(self, x, y, s, fill, ol=2.5, rot=0.0):
        self.shape([(0, -1), (0.32, -0.2), (0.5, 0.35), (0.3, 0.8), (0, 0.95), (-0.3, 0.8), (-0.5, 0.35), (-0.32, -0.2)],
                   x, y, s, fill, ol, rot)

    def bat(self, x, y, s, fill, ol=0):
        half = [(0, -0.22), (0.1, -0.5), (0.18, -0.2), (0.6, -0.48), (1.0, -0.05), (0.76, -0.06), (0.6, 0.18), (0.42, 0.0),
                (0.24, 0.26), (0, 0.12)]
        self.shape(half + [(-px, py) for px, py in reversed(half[1:-1])], x, y, s, fill, ol, smooth=False)

    def bone(self, x, y, s, rot=0.0, fill=CREAM, ol=2.5):
        a = math.radians(rot)
        dx, dy = math.cos(a) * s, math.sin(a) * s
        c = [(x - dx + k * dx / 5, y - dy + k * dy / 5, 0.16 * s) for k in range(11)]
        for sg in (-1, 1):
            for t in (-1, 1):
                c.append((x + sg * dx - t * dy * 0.2, y + sg * dy + t * dx * 0.2, 0.24 * s))
        self.lump(c, fill, ol)

    def crescent(self, x, y, r, fill, ol=2.5, rot=0.0, d=0.5):
        th = math.radians(52)
        px, py = r * math.cos(th), r * math.sin(th)
        r2 = math.hypot(px - d * r, py)
        ph = math.atan2(py, px - d * r)
        pts = [(r * math.cos(a), r * math.sin(a)) for a in np.linspace(th, 2 * math.pi - th, 26)]
        pts += [(d * r + r2 * math.cos(a), r2 * math.sin(a)) for a in np.linspace(2 * math.pi - ph, ph, 20)[1:-1]]
        self.blob([rot_pt(x + a, y + b, x, y, rot) for a, b in pts], fill, ol, smooth=False)

    def text(self, x, y, txt, size, fill, stroke=0.0, sfill=INK, rot=0.0, mirror=False, font=None):
        f = ImageFont.truetype(font or F_COMIC, max(4, int(size * self.s)))
        sw = int(round(stroke * self.s))
        bb = f.getbbox(txt, stroke_width=sw, anchor="ls")
        L = Image.new("RGBA", (bb[2] - bb[0] + 8, bb[3] - bb[1] + 8), (0, 0, 0, 0))
        ImageDraw.Draw(L).text((4 - bb[0], 4 - bb[1]), txt, font=f, fill=tuple(fill), anchor="ls", stroke_width=sw,
                               stroke_fill=tuple(sfill))
        if mirror:
            L = L.transpose(Image.FLIP_LEFT_RIGHT)
        if rot:
            L = L.rotate(rot, expand=True, resample=Image.BICUBIC)
        self.im.alpha_composite(L, (max(0, int(x * self.s - L.width / 2)), max(0, int(y * self.s - L.height / 2))))
        self.d = ImageDraw.Draw(self.im)

    # -- halftone -----------------------------------------------------------------------------------------------------
    def mask(self, pts, smooth=True):
        m = Image.new("L", self.im.size, 0)
        ImageDraw.Draw(m).polygon(self._q(catmull(pts, True, 10) if smooth else pts), fill=255)
        return m

    def halftone(self, col, cell, tone, mask=None, angle=45.0):
        """Print dots of `col` on a `cell`-pixel screen; tone(X, Y) -> 0..1 coverage, X and Y in canvas pixels."""
        s = self.s
        A = np.array(self.im)
        h, w = A.shape[:2]
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32) / s
        a = math.radians(angle)
        u = (xx * math.cos(a) + yy * math.sin(a)) / cell
        v = (-xx * math.sin(a) + yy * math.cos(a)) / cell
        du, dv = u - np.round(u), v - np.round(v)
        m = (du * du + dv * dv) < 0.5 * np.clip(tone(xx, yy), 0.0, 1.0)
        if mask is not None:
            m &= np.asarray(mask) > 127
        A[m, 0], A[m, 1], A[m, 2], A[m, 3] = col[0], col[1], col[2], 255
        self.im = Image.fromarray(A)
        self.d = ImageDraw.Draw(self.im)


# ---------------------------------------------------------------------------------------------------------------------
# The seven window illustrations. Each fills any (w, h): tall windows, wide strips and the small monitor.
# ---------------------------------------------------------------------------------------------------------------------
def scene_skull(K, w, h, rng):                       # Skullcrushz: a hammer meets a skull, two-colour print
    R, DR, YL, WD = (222, 52, 40), (150, 22, 24), (252, 216, 92), (198, 150, 96)
    K.fill(R)
    wide = w > 2.4 * h
    u, cx, cy = h * 0.43, (w * 0.5 if wide else w * 0.42), h * 0.57
    K.burst(cx, cy, 20, DR)
    K.halftone(INK, 5, lambda X, Y: np.hypot((X - cx) / w, (Y - cy) / h * 0.6) * 1.9 - 0.55)
    t = _T(cx, cy, u)
    if wide or w > 1.7 * h:
        for (fx, fy, rt) in ((0.1, 0.3, 30), (0.2, 0.74, -40), (0.86, 0.72, 25)):
            K.bone(w * fx, h * fy, 0.3 * u, rt)
    K.bolt(cx - 1.1 * u, cy - 0.5 * u, 0.3 * u, YL, -18)
    K.bolt(cx + 1.1 * u, cy + 0.55 * u, 0.26 * u, YL, 160)
    sk = t([(-0.62, -0.22), (-0.5, -0.64), (0, -0.82), (0.5, -0.64), (0.62, -0.22), (0.54, 0.16), (0.36, 0.34),
            (0.36, 0.68), (0, 0.78), (-0.36, 0.68), (-0.36, 0.34), (-0.54, 0.16)])
    K.blob(sk, CREAM, 3)
    K.halftone(DR, 4, lambda X, Y: (X - cx) / u * 0.8 + (Y - cy) / u * 0.3 - 0.12, mask=K.mask(sk))
    K.blob(sk, None, 3)
    for sx in (-1, 1):
        K.ell(cx + sx * 0.27 * u, cy - 0.14 * u, 0.2 * u, 0.22 * u, INK, 0, rot=sx * 12)
        K.ell(cx + sx * 0.25 * u, cy - 0.1 * u, 0.055 * u, 0.055 * u, R, 0)
    K.poly(t([(0, 0.06), (-0.09, 0.28), (0, 0.22), (0.09, 0.28)]), INK, 0)
    K.stroke(t([(-0.3, 0.49), (0.3, 0.49)]), 2.2, INK)
    for i in range(7):
        K.stroke(t([(-0.3 + 0.1 * i, 0.38), (-0.3 + 0.1 * i, 0.61)]), 2.2, INK)
    K.stroke(t([(0.3, -0.76), (0.2, -0.56), (0.34, -0.42), (0.2, -0.26), (0.3, -0.12)]), 2.8, INK, smooth=False)
    K.stroke(t([(0.2, -0.56), (0.04, -0.5)]), 2.2, INK)
    hx, hy = cx + 0.62 * u, cy - 0.86 * u
    K.star(cx + 0.44 * u, cy - 0.66 * u, 0.42 * u, YL, n=10, inner=0.55, rot=8)
    K.tube([(hx + 0.05 * u, hy + 0.02 * u), (hx + 1.7 * u, hy + 0.5 * u)], 0.07 * u, 0.085 * u, WD, 2.5)
    K.rrect(hx, hy, 0.32 * u, 0.68 * u, 0.05 * u, 16, (64, 62, 70), 3)
    K.stroke([rot_pt(hx - 0.07 * u, hy - 0.24 * u, hx, hy, 16), rot_pt(hx - 0.07 * u, hy + 0.2 * u, hx, hy, 16)], 2.4,
             (150, 148, 160), smooth=False)
    for (dx, dy, rt) in ((0.0, -1.02, 20), (-0.34, -0.98, -30), (0.9, -0.35, 60)):
        K.poly([rot_pt(cx + dx * u + a * u, cy + dy * u + b * u, cx + dx * u, cy + dy * u, rt)
                for a, b in ((-0.07, 0.05), (0.08, 0.03), (0.0, -0.08))], CREAM, 2)


def scene_baku(K, w, h, rng):                        # Night Terrorz: the dream-eater at supper
    YL, OR, V, V2, LV, RD = (246, 208, 62), (236, 150, 44), (98, 72, 178), (66, 46, 130), (172, 152, 234), (232, 70, 48)
    K.fill(YL)
    u, cx, cy = h * 0.44, w * 0.57, h * 0.56
    K.halftone(OR, 5, lambda X, Y: (Y / h) * 1.15 - 0.3)
    K.crescent(w * 0.1, h * 0.34, 0.34 * u, CREAM, 2.5, rot=-20)
    for (fx, fy, r) in ((0.22, 0.2, 0.13), (0.04, 0.8, 0.1), (0.9, 0.2, 0.15), (0.82, 0.78, 0.09), (0.3, 0.84, 0.08)):
        K.star(w * fx, h * fy, r * u, CREAM, n=4, inner=0.36, ol=2)
    t = _T(cx, cy, u)
    K.lump([(cx - 1.56 * u + a * u, cy - 0.5 * u + b * u, r * u) for a, b, r in
            ((0, 0, .2), (.22, -.08, .25), (.46, 0, .2), (.22, .1, .2))], (252, 252, 248), 2.5)
    K.text(cx - 1.34 * u, cy - 0.5 * u, "Zz", 0.3 * u, V2)
    K.blob(t([(-0.36, -0.5), (-0.54, -0.98), (-0.12, -0.7)]), V, 3)
    K.blob(t([(0.38, -0.56), (0.62, -0.98), (0.2, -0.72)]), V, 3)
    K.lump([(cx, cy + 0.3 * u, 0.62 * u), (cx + 0.05 * u, cy - 0.22 * u, 0.52 * u), (cx - 0.42 * u, cy + 0.7 * u, 0.2 * u),
            (cx + 0.44 * u, cy + 0.7 * u, 0.2 * u)], V, 3)
    K.ell(cx + 0.04 * u, cy + 0.5 * u, 0.36 * u, 0.3 * u, LV, 0)
    for (a, b, r) in ((0.5, 0.2, 0.07), (0.42, 0.4, 0.045), (-0.5, 0.3, 0.06), (-0.44, 0.05, 0.04)):
        K.ell(cx + a * u, cy + b * u, r * u, r * u, V2, 0)
    K.tube(t([(-0.32, -0.12), (-0.74, 0.0), (-1.04, 0.3), (-1.26, 0.14), (-1.2, -0.2)]), 0.2 * u, 0.1 * u, V, 3, rings=6,
           ringcol=V2)
    K.eye(cx + 0.12 * u, cy - 0.42 * u, 0.23 * u, RD, look=(-0.5, 0.2), lid=0.28, lidcol=V2)
    K.eye(cx + 0.48 * u, cy - 0.58 * u, 0.13 * u, RD, look=(0.3, -0.3), ol=2)
    K.eye(cx - 0.22 * u, cy - 0.64 * u, 0.1 * u, (60, 180, 150), look=(-0.6, 0), ol=2)
    K.blob(t([(-0.1, -0.02), (0.2, -0.1), (0.52, -0.02), (0.38, 0.2), (0.1, 0.22)]), INK, 2.5)
    K.teeth(cx - 0.04 * u, cx + 0.44 * u, cy - 0.05 * u, 5, 0.11 * u)
    for sx in (-1, 1):
        for k in (-1, 0, 1):
            K.poly(t([(sx * 0.43 + k * 0.1 - 0.035, 0.86), (sx * 0.43 + k * 0.1 + 0.035, 0.86), (sx * 0.43 + k * 0.1, 0.97)]),
                   CREAM, 1.5)


def scene_weep(K, w, h, rng):                        # Weepz: three eyes, all of them leaking
    PK, DP, PL, TE, CY, RD = (240, 156, 176), (206, 98, 130), (118, 58, 128), (52, 170, 176), (130, 224, 244), (232, 70, 48)
    K.fill(PK)
    K.halftone(DP, 5, lambda X, Y: (1 - Y / h) * 0.95 - 0.2)
    wide = w > 2.4 * h
    u, cx, cy = h * 0.5, w / 2, h * 0.44
    ex = (1.25 if wide else 0.78) * u
    for sx in (-1, 1):
        x = cx + sx * ex
        K.tube([(x - 0.12 * u, cy + 0.2 * u), (x - 0.2 * u, cy + 0.7 * u), (x - 0.1 * u, h + 12)], 0.1 * u, 0.15 * u, CY, 2.5)
        K.tube([(x + 0.2 * u, cy + 0.15 * u), (x + 0.3 * u, cy + 0.6 * u), (x + 0.24 * u, h + 12)], 0.06 * u, 0.1 * u, CY, 2.5)
        K.stroke([(x - 0.06 * u, cy + 0.5 * u), (x - 0.12 * u, cy + 0.8 * u)], 0.03 * u, (255, 255, 255))
        K.stroke([(x - sx * 0.46 * u, cy - 0.74 * u), (x, cy - 0.66 * u), (x + sx * 0.5 * u, cy - 0.44 * u)], 0.085 * u, INK)
        K.eye(x, cy, 0.42 * u, TE, look=(-sx * 0.3, -0.4), lid=0.34, lidcol=PL, ol=3)
        for k in (-1, 0, 1):
            a = math.radians(90 + k * 28 + sx * 8)
            K.stroke([(x + 0.42 * u * math.cos(a), cy + 0.42 * u * math.sin(a)),
                      (x + 0.56 * u * math.cos(a), cy + 0.56 * u * math.sin(a))], 2.4, INK, smooth=False)
    if not wide:
        K.eye(cx, cy - 0.5 * u, 0.15 * u, RD, look=(0, 0.5), lid=0.2, lidcol=PL, ol=2.2)
        K.drop(cx, cy - 0.2 * u, 0.1 * u, CY, 2)
    my = cy + 0.8 * u
    K.blob([(cx - 0.42 * u, my + 0.14 * u), (cx - 0.22 * u, my - 0.08 * u), (cx, my - 0.14 * u), (cx + 0.22 * u, my - 0.08 * u),
            (cx + 0.42 * u, my + 0.14 * u), (cx + 0.2 * u, my + 0.08 * u), (cx, my + 0.05 * u), (cx - 0.2 * u, my + 0.08 * u)],
           INK, 2.5)
    K.teeth(cx - 0.2 * u, cx + 0.2 * u, my - 0.09 * u, 4, 0.08 * u)
    pud = [(-12, h + 12), (-12, h - 0.1 * u)] + [(w * k / 8, h - (0.12 + 0.07 * (k % 2)) * u) for k in range(9)] + \
          [(w + 12, h - 0.1 * u), (w + 12, h + 12)]
    K.blob(pud, CY, 2.5)
    for (fx, fy, s_) in ((0.07, 0.3, 0.12), (0.93, 0.36, 0.1), (0.5, 0.62 if wide else 2.0, 0.08)):
        if fy < 1:
            K.drop(w * fx, h * fy, s_ * u, CY, 2)


def scene_watch(K, w, h, rng):                       # Riftz: a pocket watch with a hole in time through it
    PA, MI, DM = (236, 230, 214), (120, 222, 190), (36, 140, 116)
    K.fill(PA)
    u, cx, cy = h * 0.45, w * 0.5, h * 0.53

    def spiral(X, Y):
        r = np.hypot(X - cx, Y - cy) + 1.0
        return (0.5 + 0.5 * np.sin(3 * np.arctan2(Y - cy, X - cx) + 7.0 * np.log(r / u))) * 0.9 - 0.08
    K.halftone(INK, 4, spiral)
    if w > 1.9 * h:
        for (fx, fy, r, n, rt) in ((0.1, 0.34, 0.3, 8, 10), (0.9, 0.66, 0.32, 9, 25), (0.24, 0.76, 0.2, 7, 0), (0.77, 0.24, 0.18, 7, 12)):
            K.star(w * fx, h * fy, r * u, PA, n=n, inner=0.72, ol=2.5, rot=rt)
            K.ell(w * fx, h * fy, r * u * 0.3, r * u * 0.3, INK, 0)
        for (fx, fy, tx, rt) in ((0.33, 0.26, "XII", 14), (0.67, 0.78, "VI", -12), (0.17, 0.5, "IX", -20), (0.84, 0.44, "III", 18)):
            K.text(w * fx, h * fy, tx, 0.42 * u, PA, stroke=2.5, rot=rt)
    K.tube([(cx - 0.3 * u, cy + 0.2 * u), (cx - 1.0 * u, cy + 0.72 * u), (cx - 1.6 * u, cy + 0.3 * u), (cx - 1.5 * u, cy - 0.3 * u)],
           0.2 * u, 0.06 * u, MI, 2.5, rings=7, ringcol=DM)
    K.tube([(cx + 0.3 * u, cy - 0.2 * u), (cx + 1.0 * u, cy - 0.72 * u), (cx + 1.62 * u, cy - 0.3 * u), (cx + 1.5 * u, cy + 0.36 * u)],
           0.2 * u, 0.06 * u, MI, 2.5, rings=7, ringcol=DM)
    K.rrect(cx, cy - 1.04 * u, 0.2 * u, 0.2 * u, 0.03 * u, 0, INK, 0)
    K.ell(cx, cy, 0.98 * u, 0.98 * u, INK, 0)
    K.ell(cx, cy, 0.83 * u, 0.83 * u, PA, 0)
    for i in range(12):
        a = math.radians(i * 30)
        K.stroke([(cx + 0.68 * u * math.cos(a), cy + 0.68 * u * math.sin(a)), (cx + 0.78 * u * math.cos(a), cy + 0.78 * u * math.sin(a))],
                 2.6 if i % 3 == 0 else 1.6, INK, smooth=False)
    K.star(cx, cy, 0.5 * u, INK, n=11, inner=0.8, ol=0, rot=7)
    K.eye(cx, cy, 0.27 * u, MI, look=(0.35, 0.1), lid=0.15, lidcol=DM, ol=2.2)
    K.stroke([(cx - 0.36 * u, cy - 0.36 * u), (cx - 0.5 * u, cy - 0.66 * u), (cx - 0.38 * u, cy - 0.7 * u)], 2.8, INK, smooth=False)
    K.stroke([(cx + 0.4 * u, cy + 0.3 * u), (cx + 0.66 * u, cy + 0.34 * u)], 2.8, INK, smooth=False)


def scene_worm(K, w, h, rng):                        # Tapewormz: something lives in the cassette
    MI, TE, PK, DPK, BR, OR = (150, 220, 196), (70, 160, 150), (244, 138, 160), (196, 80, 118), (96, 62, 40), (250, 160, 50)
    K.fill(MI)
    K.halftone(TE, 5, lambda X, Y: (Y / h) * 1.05 - 0.32)
    u, cx, cy = h * 0.44, w * 0.52, h * 0.55
    kx, ky, rt = cx + 0.22 * u, cy + 0.42 * u, -8

    def R(a, b):
        return rot_pt(kx + a * u, ky + b * u, kx, ky, rt)
    for pts in ([(-1.5, 0.2), (-1.0, 0.9), (-0.4, 0.3), (0.1, 1.2)], [(1.2, 0.5), (1.6, -0.2), (1.25, -0.9), (1.7, -1.2)],
                [(-1.7, -0.6), (-1.2, 0.1), (-1.6, 0.8)]):
        K.tube([(cx + a * u, cy + b * u) for a, b in pts], 0.035 * u, 0.035 * u, BR, 2)
    K.rrect(kx, ky, 1.9 * u, 1.16 * u, 0.1 * u, rt, (62, 54, 56), 3)
    lx, ly = R(0, -0.1)
    K.rrect(lx, ly, 1.62 * u, 0.66 * u, 0.05 * u, rt, CREAM, 2.5)
    sx_, sy_ = R(0, -0.34)
    K.rrect(sx_, sy_, 1.62 * u, 0.1 * u, 0.02 * u, rt, OR, 2)
    wx, wy = R(0, 0.02)
    K.rrect(wx, wy, 1.0 * u, 0.34 * u, 0.08 * u, rt, (40, 34, 38), 2.5)
    a, b = R(-0.3, 0.02)
    K.ell(a, b, 0.12 * u, 0.12 * u, CREAM, 2)
    K.star(a, b, 0.07 * u, INK, n=6, inner=0.5, ol=0)
    for (da, db) in ((-0.82, 0.46), (0.82, 0.46), (-0.82, -0.46), (0.82, -0.46)):
        a, b = R(da, db)
        K.ell(a, b, 0.035 * u, 0.035 * u, (150, 146, 140), 1.2)
    hx0, hy0 = R(0.3, 0.02)
    K.star(hx0, hy0, 0.27 * u, INK, n=9, inner=0.62, ol=0, rot=10)
    hx, hy = cx - 1.0 * u, cy - 0.28 * u
    K.tube([(hx0, hy0), (cx + 0.95 * u, cy - 0.45 * u), (cx + 0.3 * u, cy - 0.98 * u), (cx - 0.5 * u, cy - 0.74 * u), (hx, hy)],
           0.16 * u, 0.22 * u, PK, 3, rings=10, ringcol=DPK)
    for (ex, ey, lk) in ((-0.2, -0.42, (-0.5, -0.3)), (0.16, -0.46, (0.2, -0.5))):
        K.tube([(hx + ex * 0.4 * u, hy - 0.12 * u), (hx + ex * u, hy + ey * u)], 0.04 * u, 0.035 * u, PK, 2)
        K.eye(hx + ex * u, hy + ey * u, 0.1 * u, OR, look=lk, ol=2)
    K.ell(hx - 0.02 * u, hy + 0.04 * u, 0.25 * u, 0.25 * u, PK, 3)
    K.ell(hx - 0.04 * u, hy + 0.06 * u, 0.16 * u, 0.16 * u, INK, 0)
    K.star(hx - 0.04 * u, hy + 0.06 * u, 0.16 * u, CREAM, n=9, inner=0.56, ol=0)
    K.ell(hx - 0.04 * u, hy + 0.06 * u, 0.07 * u, 0.07 * u, (120, 20, 40), 0)


def scene_board(K, w, h, rng):                       # Hidden Messagez: the talking board, read in a mirror
    BK, MG, DM, GH = (22, 16, 26), (244, 64, 184), (120, 28, 96), (206, 200, 222)
    K.fill(BK)
    wide = w > 2.4 * h
    u, cx, cy = h * 0.45, w / 2, h * (0.5 if wide else 0.54)
    K.halftone(DM, 5, lambda X, Y: 1.05 - np.hypot((X - cx) / (w * 0.42), (Y - cy) / (h * 0.75)))
    if wide:
        K.text(w * 0.15, cy, "YES", 0.74 * u, CREAM, stroke=2, sfill=MG, rot=8, mirror=True)
        K.text(w * 0.86, cy, "NO", 0.74 * u, CREAM, stroke=2, sfill=MG, rot=-8, mirror=True)
    else:
        K.text(cx, h * 0.1, "ZYXWVUTSRQPON", 0.3 * u, CREAM, stroke=1.5, sfill=MG, mirror=True)
        K.text(cx, h * 0.92, "MLKJIHGFEDCBA", 0.3 * u, CREAM, stroke=1.5, sfill=MG, mirror=True)
        K.text(w * 0.1, cy, "YES", 0.36 * u, MG, rot=90, mirror=True)
        K.text(w * 0.9, cy, "NO", 0.36 * u, MG, rot=-90, mirror=True)
    for k in range(14):
        a = 2 * math.pi * k / 14
        K.stroke([(cx + 0.98 * u * math.cos(a), cy + 0.9 * u * math.sin(a) * 0.9),
                  (cx + 1.16 * u * math.cos(a), cy + 1.06 * u * math.sin(a) * 0.9)], 2.2, MG, smooth=False)
    for sx in (-1, 1):
        px, py = cx + sx * 1.5 * u, cy + 0.34 * u
        K.lump([(px, py, 0.24 * u), (px + sx * 0.34 * u, py + 0.12 * u, 0.17 * u), (px + sx * 0.7 * u, py + 0.22 * u, 0.15 * u)], GH, 2.2)
        for (fy, ln) in ((-0.2, 0.62), (-0.07, 0.74), (0.06, 0.68), (0.18, 0.5)):
            K.tube([(px - sx * 0.1 * u, py + fy * u), (px - sx * ln * u * 0.6, py + fy * u * 0.8 - 0.06 * u),
                    (px - sx * ln * u, py + fy * u * 0.5 - 0.02 * u)], 0.065 * u, 0.04 * u, GH, 2.0)
        K.tube([(px, py - 0.2 * u), (px - sx * 0.1 * u, py - 0.42 * u)], 0.06 * u, 0.045 * u, GH, 2.0)
    t = _T(cx, cy, u * 0.9)
    K.blob(t([(0, 0.95), (-0.5, 0.2), (-0.62, -0.36), (-0.34, -0.76), (0, -0.64), (0.34, -0.76), (0.62, -0.36), (0.5, 0.2)]),
           CREAM, 3, ink=MG)
    K.ell(cx, cy - 0.12 * u, 0.29 * u, 0.29 * u, BK, 2.5)
    K.eye(cx, cy - 0.12 * u, 0.21 * u, MG, look=(0.1, 0.3), ol=2)
    K.star(cx, cy + 0.5 * u, 0.1 * u, MG, n=5, inner=0.45, ol=0)
    for (fx, fy, r) in ((0.3, 0.2, 0.08), (0.7, 0.8, 0.07), (0.28, 0.84, 0.06), (0.72, 0.16, 0.07)):
        K.star(w * fx, h * fy, r * u, CREAM, n=4, inner=0.34, ol=0)


def scene_tyre(K, w, h, rng):                        # Tire Firez: black ink, one colour of fire
    WH, OR, YL, GR, SM = (240, 238, 230), (250, 118, 30), (255, 214, 72), (150, 146, 140), (44, 42, 46)
    K.fill(WH)
    u, cx, cy = h * 0.4, w * 0.5, h * 0.62
    K.halftone(INK, 5, lambda X, Y: (1 - Y / h) * 0.6 - 0.2)
    for (a, b, sc, eyes) in ((-1.5, -0.9, 1.0, True), (1.45, -1.0, 1.1, True), (-0.2, -1.36, 0.8, False)):
        x, y = cx + a * u, cy + b * u
        K.lump([(x + da * u * sc, y + db * u * sc, r * u * sc) for da, db, r in
                ((0, 0, .3), (.3, -.1, .34), (.62, .02, .28), (.3, .16, .3), (-.2, .14, .2))], SM, 2.5)
        if eyes:
            K.eye(x + 0.2 * u * sc, y - 0.02 * u, 0.1 * u, OR, look=(0.3, 0.5), ol=1.5)
            K.eye(x + 0.46 * u * sc, y - 0.02 * u, 0.08 * u, OR, look=(0.3, 0.5), ol=1.5)
    for (dx, sc, rt) in ((-0.98, 0.72, -14), (-0.5, 1.02, -6), (0.04, 1.22, 2), (0.56, 0.98, 8), (1.0, 0.7, 16)):
        K.flame(cx + dx * u, cy - 0.5 * u - sc * 0.4 * u, sc * 0.62 * u, OR, YL, rot=rt)
    K.star(cx, cy, 0.9 * u, INK, n=22, inner=0.9, ol=0)
    K.ell(cx, cy, 0.62 * u, 0.62 * u, SM, 0)
    K.ell(cx, cy, 0.46 * u, 0.46 * u, GR, 2.5)
    for k in range(5):
        a = math.radians(72 * k - 90)
        K.ell(cx + 0.36 * u * math.cos(a), cy + 0.36 * u * math.sin(a), 0.04 * u, 0.04 * u, SM, 0)
    for sx in (-1, 1):
        K.eye(cx + sx * 0.16 * u, cy - 0.08 * u, 0.11 * u, OR, look=(-sx * 0.3, 0.3), ol=2)
        K.stroke([(cx + sx * 0.04 * u, cy - 0.14 * u), (cx + sx * 0.3 * u, cy - 0.26 * u)], 0.05 * u, INK, smooth=False)
    K.rrect(cx, cy + 0.18 * u, 0.36 * u, 0.13 * u, 0.03 * u, 0, CREAM, 2)
    for k in (-1, 0, 1):
        K.stroke([(cx + k * 0.09 * u, cy + 0.12 * u), (cx + k * 0.09 * u, cy + 0.24 * u)], 1.6, INK, smooth=False)
    for (dx, sc) in ((-0.7, 0.34), (0.74, 0.3), (0.2, 0.26)):
        K.flame(cx + dx * u, cy + 0.72 * u, sc * u, OR, YL, ol=2)
    for (fx, fy) in ((0.1, 0.56), (0.9, 0.5), (0.84, 0.86)):
        K.ell(w * fx, h * fy, 0.03 * u, 0.03 * u, INK, 0)
        K.ell(w * fx - 0.04 * u, h * fy - 0.04 * u, 0.04 * u, 0.02 * u, GR, 1, rot=30)
        K.ell(w * fx + 0.04 * u, h * fy - 0.04 * u, 0.04 * u, 0.02 * u, GR, 1, rot=-30)


SCENES = {"skull": scene_skull, "baku": scene_baku, "mask": scene_weep, "watch": scene_watch, "worm": scene_worm,
          "planchette": scene_board, "tyre": scene_tyre}


def scene(kind, w, h, seed=1, scale=1):
    K = Ink(w, h, (0, 0, 0), ss=2 * scale if scale > 1 else 3)
    SCENES[kind](K, w, h, random.Random(seed))
    return K.out(scale).convert("RGB")


# ---------------------------------------------------------------------------------------------------------------------
# flesh(): glossy 3D tubes for the creature under the side module
# ---------------------------------------------------------------------------------------------------------------------
def _resample(path, step, n=30):
    p = np.array(catmull(path, False, n) if n > 1 else path, float)
    seg = np.hypot(np.diff(p[:, 0]), np.diff(p[:, 1]))
    cum = np.concatenate([[0.0], np.cumsum(seg)])
    s = np.arange(0.0, cum[-1], step)
    return np.stack([np.interp(s, cum, p[:, 0]), np.interp(s, cum, p[:, 1])], 1), cum[-1]


def flesh(w, h, tubes, S=3, amb=0.42, gloss=0.6, shin=36, scale=1):
    """tubes: dicts with path, r0, r1, col and optional ring (segment length), suck (colour), eyes [(t, side, r, iris)],
    bulb (end radius factor), bead (spacing factor), mouth (colour of a round mouth at the tip)."""
    Hm = np.zeros((h * S, w * S), np.float32)
    A = np.zeros((h * S, w * S, 3), np.float32)

    def stamp(x, y, r, col, z=0.0, flat=1.0):
        x, y, r = x * S, y * S, r * S
        x0, x1 = int(max(0, x - r - 1)), int(min(w * S, x + r + 2))
        y0, y1 = int(max(0, y - r - 1)), int(min(h * S, y + r + 2))
        if x0 >= x1 or y0 >= y1:
            return
        yy, xx = np.mgrid[y0:y1, x0:x1]
        d2 = (xx - x) ** 2 + (yy - y) ** 2
        hz = z * S + flat * np.sqrt(np.clip(r * r - d2, 0, None))
        sub = Hm[y0:y1, x0:x1]
        m = (d2 < r * r) & (hz > sub)
        sub[m] = hz[m]
        A[y0:y1, x0:x1][m] = col

    for tb in tubes:
        P, length = _resample(tb["path"], 1.0)
        N = len(P)
        r0, r1 = tb["r0"], tb["r1"]
        bead = tb.get("bead")
        extra = []
        for i, (x, y) in enumerate(P):
            t = i / max(N - 1, 1)
            r = r0 + (r1 - r0) * t ** tb.get("ease", 1.0)
            if tb.get("ring"):
                r *= 1.0 + 0.07 * math.sin(2 * math.pi * i / tb["ring"])
            j0, j1 = max(i - 2, 0), min(i + 2, N - 1)
            nx, ny = -(P[j1][1] - P[j0][1]), P[j1][0] - P[j0][0]
            ln = math.hypot(nx, ny) or 1.0
            nx, ny = nx / ln, ny / ln
            if bead:                                 # vertebrae: a wide lobe, a narrow joint, a wide lobe...
                if i % max(3, int(bead * r0)) == 0:
                    stamp(x, y, r * 0.78, tb["col"])
                    for sd in (-1, 1):
                        stamp(x + sd * nx * r * 0.78, y + sd * ny * r * 0.78, r * 0.46, tb["col"])
                else:
                    stamp(x, y, r * 0.36, tb.get("core", tb["col"]))
                continue
            stamp(x, y, r, tb["col"])
            if tb.get("suck") and r > 5 and i % max(3, int(r * 0.62)) == 0:
                for (o, rr_) in ((0.62, 0.3), (0.12, 0.25)) if (i // max(3, int(r * 0.62))) % 2 == 0 else ((0.38, 0.28),):
                    extra.append((x + nx * o * r, y + ny * o * r, rr_ * r, tb["suck"], (1 - o * o) ** 0.5 * r * 0.92, 0.5))
                    extra.append((x + nx * o * r, y + ny * o * r, rr_ * r * 0.36, tuple(v * 0.5 for v in tb["suck"]),
                                  (1 - o * o) ** 0.5 * r * 0.92 + rr_ * r * 0.5, 0.15))
            for (te, side, re, iris) in tb.get("eyes", ()):
                if abs(t - te) < 0.5 / max(N - 1, 1):
                    ex, ey = x + nx * side * r * 0.3, y + ny * side * r * 0.3
                    extra.append((ex, ey, re, (246, 244, 236), 0.62 * r, 1.0))
                    extra.append((ex - re * 0.1, ey - re * 0.1, re * 0.56, iris, 0.62 * r + re * 0.84, 0.2))
                    extra.append((ex - re * 0.1, ey - re * 0.1, re * 0.27, (10, 8, 10), 0.62 * r + re * 0.97, 0.1))
        xe, ye = P[-1]
        if tb.get("bulb"):
            rb = r1 * tb["bulb"]
            stamp(xe, ye, rb, tb["col"])
            if tb.get("bulb_eye"):
                iris = tb["bulb_eye"]
                extra.append((xe, ye, rb * 0.7, (246, 244, 236), rb * 0.5, 1.0))
                extra.append((xe - rb * 0.06, ye - rb * 0.06, rb * 0.4, iris, rb * 1.12, 0.2))
                extra.append((xe - rb * 0.06, ye - rb * 0.06, rb * 0.2, (10, 8, 10), rb * 1.2, 0.1))
        if tb.get("mouth"):
            stamp(xe, ye, r1 * 1.15, tb["col"])
            extra.append((xe, ye, r1 * 0.66, tb["mouth"], r1 * 1.16, 0.1))
            for k in range(9):
                a = 2 * math.pi * k / 9
                extra.append((xe + r1 * 0.56 * math.cos(a), ye + r1 * 0.56 * math.sin(a), r1 * 0.16, (244, 238, 220), r1 * 1.12, 0.9))
        for e in extra:
            stamp(*e)
    rgb = lit(A, Hm, amb=amb, gloss=gloss, shin=shin, ao=0.03, ao_r=3.0 * S)
    out = np.dstack([rgb, np.where(Hm > 0.01, 255, 0)]).astype(np.uint8)
    return Image.fromarray(out, "RGBA").resize((w * scale, h * scale), Image.LANCZOS)


def appendage(kind, w, h, pal, seed=1, scale=1):
    """The thing hanging out of the side module: returns an RGBA layer w x h whose top edge is the module's bottom."""
    rng = random.Random(seed)
    c0, c1 = pal[0], pal[1]
    tubes = []
    if kind in ("tentacle", "trunk"):
        big = dict(path=[(0.64 * w, -40), (0.62 * w, 0.32 * h), (0.69 * w, 0.76 * h), (0.84 * w, 0.84 * h), (0.94 * w, 0.52 * h),
                         (0.86 * w, 0.26 * h), (0.79 * w, 0.44 * h)], r0=48, r1=7, col=c0)
        small = dict(path=[(0.3 * w, -40), (0.28 * w, 0.42 * h), (0.18 * w, 0.8 * h), (0.06 * w, 0.62 * h), (0.1 * w, 0.34 * h)],
                     r0=30, r1=5, col=c0)
        if kind == "tentacle":
            big["suck"], small["suck"] = c1, c1
        else:
            big["ring"], small["ring"] = 16, 12
            big["eyes"] = [(0.2, 1, 21, c1), (0.44, -1, 17, c1), (0.64, 1, 12, c1)]
            small["eyes"] = [(0.36, 1, 13, c1)]
        tubes = [small, big]
    elif kind == "worm":
        tubes = [dict(path=[(0.9 * w, -30), (0.93 * w, 0.4 * h), (0.8 * w, 0.82 * h), (0.6 * w, 0.6 * h)], r0=3, r1=3, col=c1),
                 dict(path=[(0.16 * w, -30), (0.1 * w, 0.5 * h), (0.24 * w, 0.86 * h), (0.36 * w, 0.5 * h)], r0=3, r1=3, col=c1),
                 dict(path=[(0.7 * w, -40), (0.69 * w, 0.36 * h), (0.58 * w, 0.8 * h), (0.42 * w, 0.72 * h), (0.34 * w, 0.4 * h),
                            (0.22 * w, 0.52 * h)], r0=36, r1=30, col=c0, ring=13, mouth=(60, 12, 24),
                      eyes=[(0.9, 1, 8, (250, 160, 50)), (0.9, -1, 8, (250, 160, 50))])]
    elif kind == "spine":
        for (x, ln, r) in ((0.3, 0.86, 15), (0.52, 0.56, 12), (0.74, 0.94, 17)):
            tubes.append(dict(path=[(x * w, -30), ((x + 0.03) * w, ln * h * 0.5), ((x - 0.04) * w, ln * h)], r0=r * 1.25, r1=r * 0.5,
                              col=c0, bead=1.25, core=tuple(int(v * 0.8) for v in c0)))
        for k in range(5):
            x = rng.uniform(0.12, 0.9) * w
            tubes.append(dict(path=[(x, -20), (x + 2, rng.uniform(0.2, 0.55) * h)], r0=6, r1=4, col=c1, bulb=1.8))
    else:                                            # drips
        n = 9
        for k in range(n):
            x = (0.08 + 0.84 * (k + rng.uniform(-0.3, 0.3)) / (n - 1)) * w
            ln = rng.uniform(0.28, 0.95) * h
            r = rng.uniform(9, 19)
            tb = dict(path=[(x, -30), (x + rng.uniform(-7, 7), ln * 0.5), (x + rng.uniform(-12, 12), ln)], r0=r * 1.7, r1=r * 0.5,
                      col=c0, bulb=2.5, ease=0.45)
            if kind == "eyedrips" and r > 12.5:
                tb["bulb_eye"] = c1
            tubes.append(tb)
    return flesh(w, h, tubes, gloss=0.75 if kind in ("drips", "eyedrips") else 0.55, scale=scale)


def flames(w, h, c1=(250, 118, 30), c2=(255, 214, 72), seed=3, scale=1):
    rng = random.Random(seed)
    K = Ink(w, h)
    for k in range(9):
        sc = rng.uniform(0.5, 1.0) * h * 0.5
        K.flame(w * (0.06 + 0.11 * k) + rng.uniform(-8, 8), h - sc * 0.6, sc, c1, c2, rot=rng.uniform(-12, 12))
    return K.out(scale)
