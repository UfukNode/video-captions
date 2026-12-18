"""Draws the caption band frame by frame.

Glass style: a dark frosted capsule (rgba(16,16,20,0.6), a 1 px inner edge at 10 % white, a faint top highlight),
white Inter SemiBold, and in karaoke the words not yet said at 45 % until each lights up as it's spoken. The encoder
blurs, dims and desaturates the picture behind the capsule. Classic style: bold white words with a black outline and
a soft shadow, the word being said in yellow, no box.

Motion (the timings of the HTML band this skill replaces): a pill grows in with a run's first line (0.26 s, scale
0.9 to 1, 6 px rise); a new line fades in rising 7 px out of a 5 px blur (0.2 s); between lines on one pill the old
line leaves in 0.08 s, a wider line makes the pill grow before it arrives and a narrower one waits until the old
text has gone, so no letter ever stands outside the pill; at a run's end text and pill fade out in 0.16 s."""
import bisect
import math

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

try:
    import cv2
except ImportError:  # Pillow blur is slower but works
    cv2 = None

DIM = 0.45
FILL, FILL_A, EDGE_A, TOP_A = (16 / 255, 16 / 255, 20 / 255), 0.6, 0.10, 0.08
YELLOW = (1.0, 0.84, 0.04)


def p1out(p):
    return 1 - (1 - p) ** 2


def p2out(p):
    return 1 - (1 - p) ** 3


def p3out(p):
    return 1 - (1 - p) ** 4


def p2in(p):
    return p ** 3


def _blur(a, sigma):
    if sigma < 0.3:
        return a
    if cv2 is not None:
        return cv2.GaussianBlur(a, (0, 0), sigma, borderType=cv2.BORDER_CONSTANT)
    img = Image.fromarray(np.clip(a * 255, 0, 255).astype(np.uint8))
    return np.asarray(img.filter(ImageFilter.GaussianBlur(sigma)), np.float32) / 255


class Track:
    """One animated value: tweens that start at given times, the last started one wins (like a paused GSAP
    timeline whose tweens don't overlap)."""

    def __init__(self, value):
        self.v0, self.tweens = value, []

    def add(self, t0, dur, a, b, ease):
        self.tweens.append((t0, dur, a, b, ease))
        self.tweens.sort(key=lambda x: x[0])

    def at(self, t):
        val = self.v0
        for t0, dur, a, b, ease in self.tweens:
            if t < t0:
                break
            p = 1.0 if dur <= 0 else min(1.0, (t - t0) / dur)
            val = a + (b - a) * ease(p)
        return val


class Run:
    """Cards shown back to back on one pill."""

    def __init__(self, cards, k):
        c0 = cards[0]
        self.cards = cards
        self.t0, self.t1 = c0["in"], cards[-1]["out"]
        self.bottom_anchor = all(c["place"] == "bottom" for c in cards)
        self.anchor = c0["top"] + c0["box_h"]
        self.w, self.h, self.top = Track(c0["box_w"]), Track(c0["box_h"]), Track(c0["top"])
        self.cx = c0["cx"]
        self.alpha, self.scale, self.rise = Track(0.0), Track(0.9), Track(6 * k)
        for tr, a, b in ((self.alpha, 0.0, 1.0), (self.scale, 0.9, 1.0), (self.rise, 6 * k, 0.0)):
            tr.add(c0["in"], 0.26, a, b, p3out)
        for prev, c in zip(cards, cards[1:]):
            for tr, key in ((self.w, "box_w"), (self.h, "box_h")):
                if c[key] > prev[key]:
                    tr.add(c["in"] - 0.2, 0.26, prev[key], c[key], p3out)
                elif c[key] < prev[key]:
                    tr.add(prev["out"] + 0.04, 0.26, prev[key], c[key], p3out)
            if not self.bottom_anchor and c["top"] != prev["top"]:
                self.top.add(prev["out"] + 0.04, 0.18, prev["top"], c["top"], p3out)
        self.alpha.add(self.t1 - 0.16, 0.16, 1.0, 0.0, p2in)

    def state(self, t):
        h = self.h.at(t)
        top = self.anchor - h if self.bottom_anchor else self.top.at(t)
        return (self.cx, top, self.w.at(t), h, self.alpha.at(t), self.scale.at(t), self.rise.at(t))


class Words:
    """Pre-rendered word masks of one card's rows."""

    def __init__(self, card, geo):
        self.geo = geo
        f = geo.font
        asc, desc = f.getmetrics()
        self.m = m = int(math.ceil(geo.fs * (0.25 if geo.style == "glass" else 0.45)))
        self.asc = asc
        self.h = asc + desc + 2 * m
        self.stroke = max(2, round(geo.fs * 0.085)) if geo.style == "classic" else 0
        self.rows = []
        for r in card["rows"]:
            wpx = int(math.ceil(r["w"])) + 2 * m + 2 * self.stroke
            masks = []
            for word, x in zip(r["words"], r["x"]):
                masks.append((int(round(x)), self._mask(word)))
            self.rows.append({"w": wpx, "masks": masks})

    def _mask(self, word):
        f, m, s = self.geo.font, self.m, self.stroke
        size = (int(math.ceil(f.getlength(word))) + 2 * m + 2 * s, self.h)
        fill = Image.new("L", size, 0)
        ImageDraw.Draw(fill).text((m + s, m + self.asc), word, font=f, fill=255, anchor="ls")
        out = {"fill": np.asarray(fill, np.float32) / 255}
        if s:
            outer = Image.new("L", size, 0)
            ImageDraw.Draw(outer).text((m + s, m + self.asc), word, font=f, fill=255, anchor="ls",
                                       stroke_width=s, stroke_fill=255)
            out["outer"] = np.asarray(outer, np.float32) / 255
        return out


class Painter:
    def __init__(self, cards, geo):
        self.geo, self.cards = geo, cards
        k = geo.k
        self.k = k
        runs, cur = [], []
        for c in cards:
            if c["first"] and cur:
                runs.append(cur)
                cur = []
            cur.append(c)
        if cur:
            runs.append(cur)
        self.runs = [Run(r, k) for r in runs]
        self.words = [Words(c, geo) for c in cards]
        margin = round(48 * k)
        lo = min(c["top"] for c in cards) - margin if cards else 0
        hi = max(c["top"] + c["box_h"] for c in cards) + margin if cards else 2
        self.y0 = max(0, int(lo) // 2 * 2)
        self.y1 = min(geo.H, int(math.ceil(hi / 2)) * 2)
        self.bh = max(2, self.y1 - self.y0)
        self.W = geo.W
        self._last_key, self._last_bytes = None, None
        self.blank = bytes(self.W * self.bh * 4)
        self.buf = np.zeros((self.bh, self.W, 4), np.uint8)
        self._dirty = None
        self._pill_key, self._pill_val = None, None
        self.glass = geo.style == "glass"
        self._starts = [c["in"] for c in cards]
        self._run_starts = [r.t0 for r in self.runs]

    # ------------------------------------------------------------ state

    def _text_state(self, c, t):
        tin = c["in"] + (0.06 if c["first"] else 0.03)
        if t < tin:
            return None
        k = self.k
        p = min(1.0, (t - tin) / 0.2)
        a, y, blur = p2out(p), 7 * k * (1 - p2out(p)), 5 * k * (1 - p2out(p))
        if c["joined"]:
            t_out = c["out"] - 0.04
            if t >= t_out + 0.08:
                return None
            if t >= t_out:
                q = p2in((t - t_out) / 0.08)
                a, y, blur = a * (1 - q), y - 5 * k * q, max(blur, 3 * k * q)
        else:
            if t >= c["out"]:
                return None
            if t >= c["out"] - 0.16:
                a *= 1 - p2in((t - (c["out"] - 0.16)) / 0.16)
        if a <= 0.002:
            return None
        lit = []
        starts = [min(max(ts, tin), c["out"] - 0.12) for r in c["rows"] for ts in r["t"]]
        n = 0
        for r in c["rows"]:
            row = []
            for _ in r["t"]:
                tk = starts[n]
                if not c["karaoke"]:
                    row.append(1.0)
                elif self.glass:
                    row.append(DIM if t < tk else (DIM + (1 - DIM) * p1out(min(1.0, (t - tk) / 0.14))))
                else:  # classic: the word being said is yellow (2), the rest white (1); the next word may be on the next row
                    nxt = starts[n + 1] if n + 1 < len(starts) else c["out"]
                    row.append(2.0 if tk <= t < nxt else 1.0)
                n += 1
            lit.append(tuple(round(x, 3) for x in row))
        return (round(a, 3), round(y, 1), round(blur, 2), tuple(lit))

    def state(self, t):
        pill = None
        r = bisect.bisect_right(self._run_starts, t) - 1
        for i in range(max(0, r - 1), min(len(self.runs), r + 1)):
            run = self.runs[i]
            if run.t0 <= t < run.t1:
                cx, top, w, h, a, s, rise = run.state(t)
                if a > 0.002:
                    pill = (i, round(cx, 1), round(top, 1), round(w, 1), round(h, 1), round(a, 3), round(s, 3),
                            round(rise, 1))
                break
        texts = []
        hi = bisect.bisect_right(self._starts, t + 0.1)
        for idx in range(max(0, hi - 4), hi):
            c = self.cards[idx]
            if c["in"] - 0.1 <= t < c["out"] + 0.1:
                st = self._text_state(c, t)
                if st:
                    texts.append((idx, *st))
        return pill, tuple(texts)

    # ------------------------------------------------------------ painting

    def frame(self, t):
        """The band for time t as RGBA bytes. Only the box around what is drawn is computed."""
        key = self.state(t)
        if key == self._last_key:
            return self._last_bytes
        pill, texts = key
        layers = []
        if pill and self.glass:
            layers.append(("pill", self._pill_layer(pill[1:])))
        for item in texts:
            for row in self._text_rows(item):
                layers.append(("text", row))
        if self._dirty:
            y0, y1, x0, x1 = self._dirty
            self.buf[y0:y1, x0:x1] = 0
            self._dirty = None
        if layers:
            boxes = [lay[1]["box"] for lay in layers]
            y0, x0 = max(0, min(b[0] for b in boxes)), max(0, min(b[2] for b in boxes))
            y1, x1 = min(self.bh, max(b[1] for b in boxes)), min(self.W, max(b[3] for b in boxes))
            if y1 > y0 and x1 > x0:
                rgb = np.zeros((y1 - y0, x1 - x0, 3), np.float32)  # premultiplied
                alpha = np.zeros((y1 - y0, x1 - x0), np.float32)
                for kind, lay in layers:
                    if kind == "pill":
                        self._paste_pill(rgb, alpha, lay, y0, x0)
                    else:
                        self._paste_text(rgb, alpha, lay, y0, x0)
                region = self.buf[y0:y1, x0:x1]
                region[..., 3] = np.clip(alpha * 255 + 0.5, 0, 255).astype(np.uint8)
                safe = np.maximum(alpha, 1e-6)[..., None]
                region[..., :3] = np.clip(rgb / safe * 255 + 0.5, 0, 255).astype(np.uint8)
                self._dirty = (y0, y1, x0, x1)
        data = self.buf.tobytes() if self._dirty else self.blank
        self._last_key, self._last_bytes = key, data
        return data

    @staticmethod
    def _over(rgb, alpha, ys, xs, color, a):
        """Paint `color` with coverage `a` over the region (premultiplied 'over')."""
        inv = 1 - a
        for ch in range(3):
            rgb[ys, xs, ch] = color[ch] * a + rgb[ys, xs, ch] * inv
        alpha[ys, xs] = a + alpha[ys, xs] * inv

    def _pill_layer(self, pill):
        """The capsule's premultiplied colour and alpha in its own box; kept while it doesn't change."""
        if pill == self._pill_key:
            return self._pill_val
        cx, top, w, h, a, s, rise = pill
        cy = top - self.y0 + h / 2 + rise
        w, h = w * s, h * s
        r = min(h / 2, self.geo.ph * s / 2)
        x0, x1 = max(0, int(cx - w / 2) - 2), min(self.W, int(math.ceil(cx + w / 2)) + 2)
        y0, y1 = max(0, int(cy - h / 2) - 2), min(self.bh, int(math.ceil(cy + h / 2)) + 3)
        val = {"box": (y0, y1, x0, x1), "rgb": None, "a": None}
        if x1 > x0 and y1 > y0:
            yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
            xx += 0.5
            yy += 0.5

            def sdf(dy=0.0):
                qx = np.abs(xx - cx) - (w / 2 - r)
                qy = np.abs(yy - (cy + dy)) - (h / 2 - r)
                return np.hypot(np.maximum(qx, 0), np.maximum(qy, 0)) + np.minimum(np.maximum(qx, qy), 0) - r

            d = sdf()
            cov = np.clip(0.5 - d, 0, 1)
            ring = np.clip(cov - np.clip(0.5 - (d + 1), 0, 1), 0, 1)
            hi = np.clip(cov - np.clip(0.5 - sdf(1.0), 0, 1) - ring, 0, 1)
            rgb = np.zeros((y1 - y0, x1 - x0, 3), np.float32)
            alpha = np.zeros((y1 - y0, x1 - x0), np.float32)
            full = (slice(None), slice(None))
            self._over(rgb, alpha, *full, FILL, cov * FILL_A * a)
            self._over(rgb, alpha, *full, (1, 1, 1), ring * EDGE_A * a)
            self._over(rgb, alpha, *full, (1, 1, 1), hi * TOP_A * a)
            val["rgb"], val["a"] = rgb, alpha
        self._pill_key, self._pill_val = pill, val
        return val

    def _paste_pill(self, rgb, alpha, lay, ry, rx):
        if lay["rgb"] is None:
            return
        y0, y1, x0, x1 = lay["box"]
        ys, xs = slice(y0 - ry, y1 - ry), slice(x0 - rx, x1 - rx)
        inv = 1 - lay["a"]
        rgb[ys, xs] = lay["rgb"] + rgb[ys, xs] * inv[..., None]
        alpha[ys, xs] = lay["a"] + alpha[ys, xs] * inv

    def _text_rows(self, item):
        """Each row of a shown card as a canvas (letters, and for classic the outline and the yellow word)."""
        idx, a, y_off, blur, lit = item
        c, words, geo = self.cards[idx], self.words[idx], self.geo
        rows = []
        for ri, (row, wrow) in enumerate(zip(c["rows"], words.rows)):
            canvas = np.zeros((words.h, wrow["w"]), np.float32)
            outer = np.zeros_like(canvas) if words.stroke else None
            yellow = np.zeros_like(canvas) if (words.stroke and c["karaoke"]) else None
            for (x, mk), level in zip(wrow["masks"], lit[ri]):
                fw = min(mk["fill"].shape[1], wrow["w"] - x)
                xs = slice(x, x + fw)
                part = mk["fill"][:, :fw]
                if words.stroke:
                    canvas[:, xs] = np.maximum(canvas[:, xs], part)
                    outer[:, xs] = np.maximum(outer[:, xs], mk["outer"][:, :fw])
                    if yellow is not None and level >= 2:
                        yellow[:, xs] = np.maximum(yellow[:, xs], part)
                else:
                    canvas[:, xs] = np.maximum(canvas[:, xs], part * level)
            if blur > 0.3:
                canvas = _blur(canvas, blur)
                outer = _blur(outer, blur) if outer is not None else None
                yellow = _blur(yellow, blur) if yellow is not None else None
            row_cy = c["top"] + geo.ph / 2 + ri * geo.pitch
            base = row_cy + geo.baseline + y_off - self.y0
            ty = int(round(base - (words.m + words.asc)))
            tx = int(round(c["cx"] - row["w"] / 2 - words.m - words.stroke))
            h, w = canvas.shape
            rows.append({"box": (ty, ty + h, tx, tx + w), "canvas": canvas, "outer": outer, "yellow": yellow, "a": a})
        return rows

    def _paste_text(self, rgb, alpha, lay, ry, rx):
        ty, _, tx, _ = lay["box"]
        canvas, outer, yellow, a = lay["canvas"], lay["outer"], lay["yellow"], lay["a"]
        h, w = canvas.shape
        Ry, Rx = alpha.shape
        y0, x0 = max(0, ty - ry), max(0, tx - rx)
        y1, x1 = min(Ry, ty - ry + h), min(Rx, tx - rx + w)
        if y1 <= y0 or x1 <= x0:
            return
        cs = (slice(y0 - (ty - ry), y1 - (ty - ry)), slice(x0 - (tx - rx), x1 - (tx - rx)))
        ys, xs = slice(y0, y1), slice(x0, x1)
        if outer is not None:  # classic: shadow, outline, then the letters
            k = self.k
            sh = _blur(outer, 4 * k)
            dy = max(1, round(3 * k))
            shadow = np.zeros_like(sh)
            shadow[dy:] = sh[:-dy]
            self._over(rgb, alpha, ys, xs, (0, 0, 0), shadow[cs] * 0.55 * a)
            self._over(rgb, alpha, ys, xs, (0, 0, 0), outer[cs] * a)
            self._over(rgb, alpha, ys, xs, (1, 1, 1), canvas[cs] * a)
            if yellow is not None:
                self._over(rgb, alpha, ys, xs, YELLOW, yellow[cs] * a)
        else:
            self._over(rgb, alpha, ys, xs, (1, 1, 1), canvas[cs] * a)
