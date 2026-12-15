"""The Hidden Messagez face print (0.4.0): the flat artwork laid on the 3D box by tools/render_pedal.py.

    python tools/face_paint.py            writes tools/chassis/face.png (the texture)

Our own design, not a copy of any product: the freak-lab unit of the earlier skins as a putty-grey enamel box. The
Greasy.wtf mark and a two-line wordmark in black and magenta, a black print panel with six knobs (magenta caps: SIZE, CHAOS,
MIX; putty caps: the rest) with a printed scale and the name under each, the SYNC toggle (FREE / SYNC), a vent, a tag,
a picture window with the planchette (YES / NO, hands on the board), a lamp and the ENGAGE footswitch.
Everything is drawn from code with fixed seeds. Nothing is traced or copied. MIT, (c) 2026 GreasyCratez.
"""
import math
import os
import sys

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import face_geom as G  # noqa: E402
import gc_mark  # noqa: E402

K = 5                                                # texture pixels per face unit
FONT_ARCHIVO = os.path.join(HERE, "fonts", "ArchivoBlack-Regular.ttf")
FONT_SEMI = os.path.join(HERE, "fonts", "BarlowSemiCondensed-SemiBold.ttf")
FONT_MED = os.path.join(HERE, "fonts", "BarlowSemiCondensed-Medium.ttf")

PUTTY = (198, 196, 188)                            # the enamel (the 3D box uses the same colour)
CREAM = (244, 242, 234)
MAG = (244, 64, 184)                                 # the magenta of the print
MAG_D = (150, 28, 112)
BLK = (28, 22, 32)                                   # the print panel
INK = (24, 18, 28)


def value_noise(w, h, cell, rng, sx=1.0):
    cw = max(1, int(cell * sx))
    small = rng.random((h // cell + 3, w // cw + 3)).astype(np.float32)
    im = Image.fromarray((small * 255).astype(np.uint8), "L").resize((w + 2 * cw, h + 2 * cell), Image.BICUBIC)
    return np.asarray(im.crop((cw, cell, cw + w, cell + h)), np.float32) / 255.0


def font(path, size):
    return ImageFont.truetype(path, int(round(size * K)))


def P(pts):
    return [(x * K, y * K) for x, y in pts]


class Canvas:
    def __init__(self, base):
        self.im = Image.fromarray(np.clip(base, 0, 255).astype(np.uint8), "RGB").convert("RGBA")
        self.d = ImageDraw.Draw(self.im, "RGBA")

    def refresh(self):
        self.d = ImageDraw.Draw(self.im, "RGBA")

    def text(self, xy, s, size, fill=CREAM, path=FONT_ARCHIVO, track=0.0, anchor="mm"):
        """Tracked text centred (or left / right anchored) on xy, in face units."""
        f = font(path, size)
        ws = [self.d.textlength(ch, font=f) for ch in s]
        total = sum(ws) + track * K * (len(s) - 1)
        x = xy[0] * K - (total / 2 if anchor[0] == "m" else (total if anchor[0] == "r" else 0))
        for ch, w_ in zip(s, ws):
            self.d.text((x, xy[1] * K), ch, font=f, fill=tuple(fill) + (255,), anchor="l" + anchor[1])
            x += w_ + track * K
        return total / K

    def line(self, pts, w=1.0, fill=CREAM, alpha=255):
        self.d.line(P(pts), fill=tuple(fill) + (alpha,), width=max(1, int(round(w * K))), joint="curve")

    def disc(self, cx, cy, r, fill, alpha=255):
        self.d.ellipse([(cx - r) * K, (cy - r) * K, (cx + r) * K, (cy + r) * K], fill=tuple(fill) + (alpha,))

    def ring(self, cx, cy, r, w, fill, alpha=255):
        self.d.ellipse([(cx - r) * K, (cy - r) * K, (cx + r) * K, (cy + r) * K], outline=tuple(fill) + (alpha,),
                       width=max(1, int(round(w * K))))

    def rrect(self, box, r, fill=None, outline=None, w=1.0, alpha=255):
        self.d.rounded_rectangle([v * K for v in box], radius=r * K, fill=None if fill is None else tuple(fill) + (alpha,),
                                 outline=None if outline is None else tuple(outline) + (alpha,), width=max(1, int(round(w * K))))

    def paste_mask(self, mask, xy, fill, alpha=255):
        layer = Image.new("RGBA", mask.size, tuple(fill) + (255,))
        layer.putalpha(mask.point(lambda v: v * alpha // 255))
        self.im.alpha_composite(layer, (int(round(xy[0])), int(round(xy[1]))))
        self.refresh()


# ----------------------------------------------------------------------------------------------------------------
# The ground: putty enamel with a faint orange peel
# ----------------------------------------------------------------------------------------------------------------
def ground():
    w, h = G.FW * K, G.FH * K
    rng = np.random.default_rng(3)
    peel = (value_noise(w, h, 3, rng) - 0.5) * 0.030 + (value_noise(w, h, 40, rng) - 0.5) * 0.05
    v = np.linspace(0, 1, h, dtype=np.float32)[:, None]
    lum = 1.0 + peel - 0.05 * v
    return np.array(PUTTY, np.float32)[None, None, :] * lum[..., None]


def banner(c):
    mw = 54
    m = gc_mark.mask(int(mw * K))
    c.paste_mask(m, ((G.FW / 2 - mw / 2) * K, (27 - m.height / K / 2) * K), INK)
    for side in (-1, 1):
        x0 = G.FW / 2 + side * 50
        x1 = G.FW / 2 + side * 128
        c.line([(x0, 27), (x1, 27)], w=0.7, fill=INK, alpha=210)
        c.disc(x1, 27, 1.8, MAG)


def pinstripe(c):
    c.rrect([19, 19, G.FW - 19, G.FH - 19], 15, outline=INK, w=0.9, alpha=220)


def wordmark(c):
    """HIDDEN / MESSAGEZ: black letters with a magenta offset shadow, like a misregistered print."""
    f = font(FONT_ARCHIVO, 36)
    for word, base, size in (("HIDDEN", G.WORD_BASE - 30, 33), ("MESSAGEZ", G.WORD_BASE, 33)):
        f = font(FONT_ARCHIVO, size)
        ws = [c.d.textlength(ch, font=f) for ch in word]
        track = 2.2 * K
        total = sum(ws) + track * (len(word) - 1)
        x = G.FW * K / 2 - total / 2
        for dx, dy, col in ((2.6, 2.6, MAG), (0, 0, INK)):
            xx = x
            for ch, w_ in zip(word, ws):
                c.d.text((xx + dx * K, base * K + dy * K), ch, font=f, fill=col + (255,), anchor="ls")
                xx += w_ + track
    c.text((G.FW / 2, G.WORD_BASE + 17), "PLAYED  BACKWARDS", 10.5, INK, track=3.6, path=FONT_SEMI)


def panel(c):
    x0, y0, x1, y1 = G.PANEL
    c.rrect([x0, y0, x1, y1], 12, fill=BLK)
    c.rrect([x0 + 4, y0 + 4, x1 - 4, y1 - 4], 9, outline=MAG, w=0.6, alpha=170)
    for sx, sy in ((x0 + 9, y0 + 9), (x1 - 9, y0 + 9), (x0 + 9, y1 - 9), (x1 - 9, y1 - 9)):
        c.disc(sx, sy, 2.6, (150, 148, 142))
        c.line([(sx - 1.6, sy - 0.7), (sx + 1.6, sy + 0.7)], w=0.6, fill=(50, 48, 50))


def scale_ticks(c, u, v, ink, kind):
    r0 = G.KNOB_R + 6.0
    n = {"dots": 9, "eyes": 7}.get(kind, 11)
    for i in range(n):
        a = math.radians(-150 + 300 * i / (n - 1))
        end = i in (0, n - 1)
        x, y = u + r0 * math.sin(a), v - r0 * math.cos(a)
        if kind == "dots":
            c.disc(x, y, 1.5 if end else 1.15, ink, 235)
        elif kind == "eyes":
            c.d.ellipse([(x - 2.4) * K, (y - 1.4) * K, (x + 2.4) * K, (y + 1.4) * K], outline=tuple(ink) + (235,), width=int(0.6 * K))
            c.disc(x, y, 0.8, ink, 235)
        else:
            rr = r0 + (4.4 if end else 2.6 if i == n // 2 else 1.6)
            c.line([(x, y), (u + rr * math.sin(a), v - rr * math.cos(a))], w=1.05 if end else 0.8, fill=ink, alpha=235)


SCALES = {"Size": ("SIZE", "ticks"), "Chaos": ("CHAOS", "eyes"), "Mix": ("MIX", "ticks"), "Feedback": ("FEEDBACK", "dots"),
          "Tone": ("TONE", "ticks"), "Smear": ("SMEAR", "dots")}


def knob_scales(c):
    for name, (u, v) in G.KNOBS.items():
        label, kind = SCALES[name]
        scale_ticks(c, u, v, MAG, kind)
        c.text((u, v + 42), label, 12.0, CREAM, path=FONT_ARCHIVO, track=1.0)


def sync_labels(c):
    tx, ty = G.TOGGLE
    c.ring(tx, ty, 15.5, 0.9, INK, 200)
    c.text((tx + 32, ty - 12), "SYNC", 9.5, INK, path=FONT_ARCHIVO, track=1.2, anchor="lm")
    c.text((tx + 32, ty + 12), "FREE", 9.5, INK, path=FONT_ARCHIVO, track=1.2, anchor="lm")


def vent(c):
    u, v = G.VENT
    for k in range(5):
        y = v - 16 + k * 8
        c.rrect([u - 34, y - 1.6, u + 34, y + 1.6], 1.6, fill=INK)


def plaque(c):
    u, v = G.PLAQUE
    c.rrect([u - 36, v - 26, u + 36, v + 20], 6, fill=BLK)
    c.rrect([u - 33, v - 23, u + 33, v + 17], 4, outline=MAG, w=0.6, alpha=220)
    c.text((u, v - 11), "GC-36", 13, MAG, track=1.6)
    c.line([(u - 26, v + 1), (u + 26, v + 1)], w=0.5, fill=CREAM, alpha=150)
    c.text((u, v + 9), "CRATE-DUG FILTH", 5.2, CREAM, path=FONT_SEMI, track=0.9)


def planchette(c, cx, cy, s):
    """The talking-board pointer: a heart-shaped slider with a lens window and a star."""
    pts = [(cx, cy + 20 * s), (cx - 14 * s, cy + 2 * s), (cx - 15 * s, cy - 10 * s), (cx - 8 * s, cy - 19 * s), (cx, cy - 16 * s),
           (cx + 8 * s, cy - 19 * s), (cx + 15 * s, cy - 10 * s), (cx + 14 * s, cy + 2 * s)]
    c.d.polygon(P(pts), fill=CREAM + (255,), outline=INK + (255,))
    c.d.line(P(pts + [pts[0]]), fill=INK + (255,), width=int(1.4 * K), joint="curve")
    c.ring(cx, cy - 5 * s, 7.5 * s, 1.2, INK)
    c.disc(cx, cy - 5 * s, 6.2 * s, (255, 255, 255))
    c.disc(cx, cy - 5 * s, 3.4 * s, MAG)
    c.disc(cx, cy - 5 * s, 1.5 * s, INK)
    c.disc(cx, cy + 9 * s, 1.5 * s, MAG)


def hand(c, cx, cy, side):
    """A cartoon glove reaching toward the planchette."""
    for k, dy in enumerate((-6, -2, 2, 6)):
        c.line([(cx, cy + dy), (cx + side * (11 - abs(dy) * 0.4), cy + dy * 1.15)], w=3.0, fill=CREAM)
        c.line([(cx, cy + dy), (cx + side * (11 - abs(dy) * 0.4), cy + dy * 1.15)], w=0.6, fill=INK)
    c.disc(cx - side * 4, cy, 7, CREAM)
    c.ring(cx - side * 4, cy, 7, 0.9, INK)
    c.line([(cx - side * 10, cy), (cx - side * 22, cy)], w=5.5, fill=MAG)


def picture(c):
    x0, y0, x1, y1 = G.WINDOW
    c.rrect([x0, y0, x1, y1], 9, fill=BLK)
    mask = Image.new("L", c.im.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle([x0 * K, y0 * K, x1 * K, y1 * K], radius=9 * K, fill=255)
    dots = Image.new("RGBA", c.im.size, (0, 0, 0, 0))
    dd = ImageDraw.Draw(dots)
    for yy in np.arange(y0 + 3, y1, 5.0):
        for xx in np.arange(x0 + 3 + (int((yy - y0) / 5) % 2) * 2.5, x1, 5.0):
            dd.ellipse([(xx - 0.9) * K, (yy - 0.9) * K, (xx + 0.9) * K, (yy + 0.9) * K], fill=MAG_D + (255,))
    dots.putalpha(ImageChops.multiply(dots.getchannel("A"), mask))
    c.im.alpha_composite(dots)
    c.refresh()
    mid = (x0 + x1) / 2
    cy = (y0 + y1) / 2
    c.text((x0 + 38, cy), "YES", 22, MAG, path=FONT_ARCHIVO, track=1.5)
    c.text((x1 - 38, cy), "NO", 22, MAG, path=FONT_ARCHIVO, track=1.5)
    hand(c, mid - 44, cy + 6, 1)
    hand(c, mid + 44, cy + 6, -1)
    planchette(c, mid, cy, 1.18)
    for dx in (-26, 26):
        c.d.polygon(P([(mid + dx, y0 + 9), (mid + dx + 1.4, y0 + 12.5), (mid + dx + 5, y0 + 13), (mid + dx + 2, y0 + 15.2),
                       (mid + dx + 3, y0 + 19), (mid + dx, y0 + 16.8), (mid + dx - 3, y0 + 19), (mid + dx - 2, y0 + 15.2),
                       (mid + dx - 5, y0 + 13), (mid + dx - 1.4, y0 + 12.5)]), fill=CREAM + (255,))
    c.rrect([x0, y0, x1, y1], 9, outline=INK, w=2.6)
    c.rrect([x0 - 3.5, y0 - 3.5, x1 + 3.5, y1 + 3.5], 12, outline=INK, w=0.7, alpha=200)


def footswitch_marks(c):
    u, v = G.FS
    c.ring(u, v, 40, 0.9, INK, 200)
    lu, lv = G.LED
    c.disc(lu, lv, G.LED_R + 2.6, (24, 10, 28), 255)
    c.ring(lu, lv, G.LED_R + 2.6, 0.7, MAG, 230)
    c.text((lu - 30, lv), "BYPASS", 9.5, INK, track=1.4, anchor="rm", path=FONT_ARCHIVO)
    c.text((lu + 30, lv), "BACKWARDS", 9.5, INK, track=1.4, anchor="lm", path=FONT_ARCHIVO)
    c.text((u - 52, v), "ENGAGE", 11, INK, track=1.8, anchor="rm", path=FONT_ARCHIVO)
    c.text((u + 52, v), "TAP TO", 8, INK, track=1.4, anchor="lm", path=FONT_SEMI)
    c.text((u + 52, v + 10), "REVERSE", 8, INK, track=1.4, anchor="lm", path=FONT_SEMI)


def paint():
    c = Canvas(ground())
    picture(c)
    panel(c)
    wordmark(c)
    knob_scales(c)
    sync_labels(c)
    vent(c)
    plaque(c)
    footswitch_marks(c)
    pinstripe(c)
    c.rrect([108, 15, G.FW - 108, 24], 0, fill=PUTTY)      # the stripe stops for the mark
    banner(c)
    return c.im.convert("RGB")


if __name__ == "__main__":
    out_dir = os.path.join(HERE, "chassis")
    os.makedirs(out_dir, exist_ok=True)
    im = paint()
    im.save(os.path.join(out_dir, "face.png"), optimize=True)
    print("face_paint: %dx%d -> %s" % (im.width, im.height, os.path.join(out_dir, "face.png")))
