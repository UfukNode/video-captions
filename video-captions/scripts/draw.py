"""Draws the caption band frame by frame, in any style of styles.py.

A card is one caption (one row under the chin, up to two in the bottom placement) shown from its "in" to its "out"
time. Its words are drawn once as masks: the letters, the outline, and blurred copies for the shadow and the glow.
Each frame paints those masks in the colours of that moment (the word being said, key words), scales and places them
by the card's motion, and lays the result over the strip of the picture the captions use. A frame that looks like
the one before is not drawn again, so still stretches cost nothing.

Glass style: a dark frosted capsule (rgba(16,16,20,0.6), a 1 px inner edge at 10 % white, a faint top highlight),
white Inter SemiBold, and in karaoke the words not yet said at 45 % until each lights up as it's spoken. The encoder
blurs, dims and desaturates the picture behind the capsule. Its motion (the timings of the HTML band this skill
replaces): a pill grows in with a run's first line (0.26 s, scale 0.9 to 1, 6 px rise); a new line fades in rising
7 px out of a 5 px blur (0.2 s); between lines on one pill the old line leaves in 0.08 s, a wider line makes the
pill grow before it arrives and a narrower one waits until the old text has gone, so no letter ever stands outside
the pill; at a run's end text and pill fade out in 0.16 s.

The other styles: pop and bounce grow a caption in past full size and let it settle (a bounce also tilts it a
little and straightens it). A caption that the next one follows at once stays until the next one is there, and that
one shows at full strength from its first frame (a pop or bounce is in its size alone), so the chunks of the punchy
styles replace each other without a blank or faint frame. Only the first caption of a run fades in."""
import bisect
import math
from collections import OrderedDict

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

try:
    import cv2
except ImportError:  # Pillow is slower but works
    cv2 = None

from styles import rgb

FILL, FILL_A, EDGE_A, TOP_A = (16 / 255, 16 / 255, 20 / 255), 0.6, 0.10, 0.08
BLACK = (0.0, 0.0, 0.0)


def p1out(p):
    return 1 - (1 - p) ** 2


def p2out(p):
    return 1 - (1 - p) ** 3


def p3out(p):
    return 1 - (1 - p) ** 4


def p2in(p):
    return p ** 3


def back_out(p, s=1.70158):
    q = p - 1
    return 1 + (s + 1) * q ** 3 + s * q ** 2


def spring(p):
    return 1 - math.exp(-5.5 * p) * math.cos(2.6 * math.pi * p)


def _blur(a, sigma):
    if sigma < 0.3:
        return a
    if cv2 is not None:
        return cv2.GaussianBlur(a, (0, 0), sigma, borderType=cv2.BORDER_CONSTANT)
    if a.ndim == 3:
        return np.stack([_blur(a[..., i], sigma) for i in range(a.shape[2])], axis=-1)
    img = Image.fromarray(np.clip(a * 255, 0, 255).astype(np.uint8))
    return np.asarray(img.filter(ImageFilter.GaussianBlur(sigma)), np.float32) / 255


def _dilate(a, r):
    """The mask with its strokes thickened by r pixels: the base of a halo around thin letters."""
    n = 2 * max(1, int(round(r))) + 1
    if cv2 is not None:
        return cv2.dilate(a, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (n, n)))
    img = Image.fromarray(np.clip(a * 255, 0, 255).astype(np.uint8))
    return np.asarray(img.filter(ImageFilter.MaxFilter(n)), np.float32) / 255


def _resize(a, w, h):
    w, h = max(1, int(w)), max(1, int(h))
    if cv2 is not None:
        return cv2.resize(a, (w, h), interpolation=cv2.INTER_LINEAR)
    return np.asarray(Image.fromarray(a.astype(np.float32), mode="F").resize((w, h), Image.BILINEAR), np.float32)


def _warp(a, m, w, h):
    if cv2 is not None:
        return cv2.warpAffine(a, m, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0)
    inv = cv2_free_invert(m)
    chans = [a] if a.ndim == 2 else [a[..., i] for i in range(a.shape[2])]
    out = [np.asarray(Image.fromarray(ch.astype(np.float32), mode="F").transform(
        (w, h), Image.AFFINE, data=tuple(inv.ravel()), resample=Image.BILINEAR), np.float32) for ch in chans]
    return out[0] if a.ndim == 2 else np.stack(out, axis=-1)


def cv2_free_invert(m):
    full = np.vstack([m, [0, 0, 1]])
    return np.linalg.inv(full)[:2]


def rounded(h, w, x0, y0, x1, y1, r):
    """Coverage of a rounded rectangle in an (h, w) canvas, antialiased, computed only around the rectangle.
    Returns (coverage, ys, xs) or None when it is outside."""
    bx0, by0 = max(0, int(math.floor(x0)) - 1), max(0, int(math.floor(y0)) - 1)
    bx1, by1 = min(w, int(math.ceil(x1)) + 1), min(h, int(math.ceil(y1)) + 1)
    if bx1 <= bx0 or by1 <= by0 or x1 - x0 < 0.5 or y1 - y0 < 0.5:
        return None
    yy, xx = np.mgrid[by0:by1, bx0:bx1].astype(np.float32)
    xx += 0.5
    yy += 0.5
    hw, hh = (x1 - x0) / 2, (y1 - y0) / 2
    r = max(0.0, min(r, hw, hh))
    qx = np.abs(xx - (x0 + x1) / 2) - (hw - r)
    qy = np.abs(yy - (y0 + y1) / 2) - (hh - r)
    d = np.hypot(np.maximum(qx, 0), np.maximum(qy, 0)) + np.minimum(np.maximum(qx, qy), 0) - r
    return np.clip(0.5 - d, 0, 1), slice(by0, by1), slice(bx0, bx1)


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
    """Cards shown back to back on one glass pill."""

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
    """One card's words drawn once: letters and outline as masks, blurred copies made when first needed."""

    def __init__(self, card, geo):
        self.geo = geo
        st, fs = geo.st, geo.fs
        metrics = [geo.font.getmetrics(), geo.fallback.getmetrics()]
        self.asc = max(m[0] for m in metrics)
        desc = max(m[1] for m in metrics)
        widest = max((w for r in card["rows"] for w in r["wpx"]), default=0)
        self.M = M = int(math.ceil(geo.margin + widest * max(0.0, st.word_pop - 1) / 2 + 0.06 * fs))
        self.h = self.asc + desc + 2 * M
        self.rows = []
        for r in card["rows"]:
            masks = [self._mask(word, geo.word_font(word)) for word in r["words"]]
            self.rows.append({"w": int(math.ceil(r["w"])) + 2 * M, "x": [int(round(x)) for x in r["x"]],
                              "masks": masks})

    def _mask(self, word, font):
        M, s = self.M, self.geo.stroke_px
        size = (int(math.ceil(font.getlength(word))) + 2 * M, self.h)
        fill = Image.new("L", size, 0)
        ImageDraw.Draw(fill).text((M, M + self.asc), word, font=font, fill=255, anchor="ls")
        out = {"fill": np.asarray(fill, np.float32) / 255}
        if s:
            outer = Image.new("L", size, 0)
            ImageDraw.Draw(outer).text((M, M + self.asc), word, font=font, fill=255, anchor="ls",
                                       stroke_width=s, stroke_fill=255)
            out["outer"] = np.asarray(outer, np.float32) / 255
        return out

    def layer(self, mk, kind):
        """'fill', 'outer', 'shadow' (blurred outline, or letters without one) or 'glow' (blurred letters)."""
        if kind in mk:
            return mk[kind]
        st, fs = self.geo.st, self.geo.fs
        if kind == "shadow":
            base = mk.get("outer", mk["fill"])
            mk[kind] = _blur(base, st.shadow[2] * fs)
        elif kind == "glow":
            mk[kind] = np.clip(_blur(mk["fill"], st.glow[0] * fs) * 1.8, 0, 1)
        elif kind == "halo":
            base = mk.get("outer", mk["fill"])
            if len(st.halo) > 2 and st.halo[2] > 0:
                base = _dilate(base, st.halo[2] * fs)
            mk[kind] = np.clip(_blur(base, st.halo[0] * fs) * 1.6, 0, 1)
        return mk[kind]


class Painter:
    def __init__(self, cards, geo):
        self.geo, self.cards, self.st = geo, cards, geo.st
        st = self.st
        self.k = k = geo.k
        self.glass = st.back == "glass"
        runs, cur = [], []
        for c in cards:
            if c["first"] and cur:
                runs.append(cur)
                cur = []
            cur.append(c)
        if cur:
            runs.append(cur)
        self.runs = [Run(r, k) for r in runs] if self.glass else []
        self._wcache = OrderedDict()
        margin = round(48 * k + (0 if st.legacy else 0.5 * geo.fs + geo.margin))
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
        self._starts = [c["in"] for c in cards]
        self._run_starts = [r.t0 for r in self.runs]
        self.colors = {0: rgb(st.text), 1: rgb(st.accent), 2: rgb(st.emph or st.accent),
                       3: rgb(st.spoken_text or st.text)}
        self.cycle = [rgb(x) for x in st.cycle]
        self.back_rgb = rgb(st.back_color)
        self.stroke_rgb = rgb(st.stroke_color)

    def words(self, idx):
        w = self._wcache.get(idx)
        if w is None:
            w = self._wcache[idx] = Words(self.cards[idx], self.geo)
            if len(self._wcache) > 24:
                self._wcache.popitem(last=False)
        else:
            self._wcache.move_to_end(idx)
        return w

    def _accent(self, idx):
        return self.cycle[idx % len(self.cycle)] if self.cycle else self.colors[1]

    def _tilt(self, idx):
        if not self.st.tilt:
            return 0.0
        return self.st.tilt * (1 if idx % 2 else -1) * (0.6 + 0.4 * ((idx * 7919) % 5) / 4)

    # ------------------------------------------------------------ state

    def _until(self, idx):
        """When a card leaves: the next card's arrival if that follows at once (punchy styles), else its out."""
        c = self.cards[idx]
        if c["joined"] and self.st.enter != "rise" and idx + 1 < len(self.cards):
            return self.cards[idx + 1]["in"]
        return c["out"]

    def _text_state(self, idx, t):
        c, st, k = self.cards[idx], self.st, self.k
        rise = st.enter == "rise"
        tin = c["in"] + ((0.06 if c["first"] else 0.03) if rise else 0.0)
        if t < tin:
            return None
        a, y, blur, sc, rot = 1.0, 0.0, 0.0, 1.0, 0.0
        follow = not c["first"] and not rise  # takes over from a caption that stayed until now: no fade-in
        if rise:
            p = min(1.0, (t - tin) / 0.2)
            a, y, blur = p2out(p), 7 * k * (1 - p2out(p)), 5 * k * (1 - p2out(p))
        elif st.enter == "pop":
            a = 1.0 if follow else p1out(min(1.0, (t - tin) / 0.06))
            sc = st.enter_from + (1 - st.enter_from) * back_out(min(1.0, (t - tin) / 0.16))
        elif st.enter == "bounce":
            p = min(1.0, (t - tin) / 0.34)
            a = 1.0 if follow else p1out(min(1.0, (t - tin) / 0.05))
            sc = st.enter_from + (1 - st.enter_from) * spring(p)
            rot = self._tilt(idx) * (1 - p2out(p))
        elif st.enter == "fade":
            a = 1.0 if follow else p1out(min(1.0, (t - tin) / 0.12))
        if c["joined"] and rise:
            t_out = c["out"] - 0.04
            if t >= t_out + 0.08:
                return None
            if t >= t_out:
                q = p2in((t - t_out) / 0.08)
                a, y, blur = a * (1 - q), y - 5 * k * q, max(blur, 3 * k * q)
        elif c["joined"]:
            if t >= self._until(idx):
                return None
        else:
            if t >= c["out"]:
                return None
            fade = 0.16 if rise else 0.1
            if t >= c["out"] - fade:
                a *= 1 - p2in((t - (c["out"] - fade)) / fade)
        if a <= 0.002:
            return None
        words, chip = self._word_states(idx, c, t, tin)
        return (round(a, 3), round(y, 1), round(blur, 2), round(sc, 3), round(rot, 2), words, chip)

    def _word_states(self, idx, c, t, tin):
        st = self.st
        mode = st.karaoke if c["karaoke"] else "none"
        if c["karaoke"] and mode == "none":
            mode = "dim"
        starts = [min(max(ts, tin), c["out"] - 0.12) for r in c["rows"] for ts in r["t"]]
        if mode == "reveal" and not c["first"] and st.enter != "rise":
            starts[0] = tin - 1.0  # the first word replaces the caption before it at once
        flags = [e for r in c["rows"] for e in r["em"]]
        ends = starts[1:] + [c["out"]]
        cur = None
        if mode in ("color", "chip", "marker"):
            for n, (a, b) in enumerate(zip(starts, ends)):
                if a <= t < b:
                    cur = n
        fs = self.geo.fs
        rows, n = [], 0
        for r in c["rows"]:
            row = []
            for _ in r["t"]:
                tk = starts[n]
                em = flags[n] and bool(st.emph)
                role, wa, ws, wdy = (2 if em else 0), 1.0, 1.0, 0.0
                if mode == "dim":
                    wa = st.dim if t < tk else st.dim + (1 - st.dim) * p1out(min(1.0, (t - tk) / 0.14))
                elif mode == "reveal":
                    if t < tk:
                        wa = 0.0
                    else:
                        p = p2out(min(1.0, (t - tk) / 0.14))
                        wa, wdy, ws = p, 0.07 * fs * (1 - p), 1 + 0.05 * (1 - p)
                elif mode in ("color", "chip", "marker"):
                    if n == cur:
                        role = 2 if em else {"color": 1, "chip": 0, "marker": 3}[mode]
                        if mode == "marker" and t - tk < 0.06:  # the letters darken once the stroke is under them
                            role = 0
                    if st.word_pop != 1.0:
                        ws = self._pop(starts[n], ends[n], t)
                row.append((role, round(wa, 3), round(ws, 3), round(wdy, 1)))
                n += 1
            rows.append(tuple(row))
        chip = self._chip_state(c, starts, cur, t) if mode in ("chip", "marker") and cur is not None else None
        return tuple(rows), chip

    def _pop(self, tk, te, t):
        wp = self.st.word_pop
        if t < tk:
            return 1.0
        if t < te:
            return 1 + (wp - 1) * p2out(min(1.0, (t - tk) / 0.08))
        reached = 1 + (wp - 1) * p2out(min(1.0, (te - tk) / 0.08))
        return reached - (reached - 1) * p2out(min(1.0, (t - te) / 0.1))

    def _chip_state(self, c, starts, cur, t):
        """(row, left, right, alpha) of the chip or marker, in the row's own coordinates."""
        geo, st = self.geo, self.st
        spans, n = [], 0
        for ri, r in enumerate(c["rows"]):
            for x, w in zip(r["x"], r["wpx"]):
                spans.append((ri, x, x + w))
                n += 1
        ri, x0, x1 = spans[cur]
        pad = st.chip[0] * geo.fs
        x0, x1 = x0 - pad, x1 + pad
        tk = starts[cur]
        if st.karaoke == "marker":
            sweep = p2out(min(1.0, (t - tk) / 0.12))
            return (ri, round(x0, 1), round(x0 + (x1 - x0) * sweep, 1), 1.0)
        p = p2out(min(1.0, (t - tk) / 0.1))
        if cur > 0 and spans[cur - 1][0] == ri:
            px0, px1 = spans[cur - 1][1] - pad, spans[cur - 1][2] + pad
            return (ri, round(px0 + (x0 - px0) * p, 1), round(px1 + (x1 - px1) * p, 1), 1.0)
        mid, half = (x0 + x1) / 2, (x1 - x0) / 2 * (0.75 + 0.25 * p)
        return (ri, round(mid - half, 1), round(mid + half, 1), round(p1out(min(1.0, (t - tk) / 0.08)), 3))

    def state(self, t):
        pill = None
        if self.glass:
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
            if c["in"] - 0.1 <= t < max(c["out"], self._until(idx)) + 0.1:
                st = self._text_state(idx, t)
                if st:
                    texts.append((idx, *st))
        return pill, tuple(texts)

    # ------------------------------------------------------------ painting

    def frame(self, t):
        """The band for time t as RGBA bytes. Only the box around what is drawn is computed."""
        key = self.state(t)
        if key == self._last_key:
            return self._last_bytes
        data = self.paint(key)
        self._last_key, self._last_bytes = key, data
        return data

    def paint(self, key):
        pill, texts = key
        layers = []
        if pill:
            layers.append(self._pill_layer(pill[1:]))
        for item in texts:
            layers.extend(self._row_layer(item, ri) for ri in range(len(self.cards[item[0]]["rows"])))
        layers = [lay for lay in layers if lay and lay["a"] is not None]
        if self._dirty:
            y0, y1, x0, x1 = self._dirty
            self.buf[y0:y1, x0:x1] = 0
            self._dirty = None
        if layers:
            boxes = [lay["box"] for lay in layers]
            y0, x0 = max(0, min(b[0] for b in boxes)), max(0, min(b[2] for b in boxes))
            y1, x1 = min(self.bh, max(b[1] for b in boxes)), min(self.W, max(b[3] for b in boxes))
            if y1 > y0 and x1 > x0:
                rgbc = np.zeros((y1 - y0, x1 - x0, 3), np.float32)  # premultiplied
                alpha = np.zeros((y1 - y0, x1 - x0), np.float32)
                for lay in layers:
                    self._paste(rgbc, alpha, lay, y0, x0)
                region = self.buf[y0:y1, x0:x1]
                region[..., 3] = np.clip(alpha * 255 + 0.5, 0, 255).astype(np.uint8)
                safe = np.maximum(alpha, 1e-6)[..., None]
                region[..., :3] = np.clip(rgbc / safe * 255 + 0.5, 0, 255).astype(np.uint8)
                self._dirty = (y0, y1, x0, x1)
        return self.buf.tobytes() if self._dirty else self.blank

    @staticmethod
    def _over(rgbc, alpha, ys, xs, color, a):
        """Paint `color` with coverage `a` over the region (premultiplied 'over')."""
        inv = 1 - a
        for ch in range(3):
            rgbc[ys, xs, ch] = color[ch] * a + rgbc[ys, xs, ch] * inv
        alpha[ys, xs] = a + alpha[ys, xs] * inv

    @staticmethod
    def _paste(rgbc, alpha, lay, ry, rx):
        y0, y1, x0, x1 = lay["box"]
        Ry, Rx = alpha.shape
        cy0, cx0 = max(0, y0 - ry), max(0, x0 - rx)
        cy1, cx1 = min(Ry, y1 - ry), min(Rx, x1 - rx)
        if cy1 <= cy0 or cx1 <= cx0:
            return
        src = (slice(cy0 - (y0 - ry), cy1 - (y0 - ry)), slice(cx0 - (x0 - rx), cx1 - (x0 - rx)))
        ys, xs = slice(cy0, cy1), slice(cx0, cx1)
        a = lay["a"][src]
        inv = 1 - a
        rgbc[ys, xs] = lay["rgb"][src] + rgbc[ys, xs] * inv[..., None]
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
            rgbc = np.zeros((y1 - y0, x1 - x0, 3), np.float32)
            alpha = np.zeros((y1 - y0, x1 - x0), np.float32)
            full = (slice(None), slice(None))
            self._over(rgbc, alpha, *full, FILL, cov * FILL_A * a)
            self._over(rgbc, alpha, *full, (1, 1, 1), ring * EDGE_A * a)
            self._over(rgbc, alpha, *full, (1, 1, 1), hi * TOP_A * a)
            val["rgb"], val["a"] = rgbc, alpha
        self._pill_key, self._pill_val = pill, val
        return val

    def _put(self, rgbc, alpha, mask, x, y, color, strength):
        """Paint a mask whose top left is at (x, y) of the canvas, clipped to it."""
        if strength <= 0.002:
            return
        h, w = mask.shape
        H, W = alpha.shape
        x0, y0 = max(0, x), max(0, y)
        x1, y1 = min(W, x + w), min(H, y + h)
        if x1 <= x0 or y1 <= y0:
            return
        part = mask[y0 - y:y1 - y, x0 - x:x1 - x]
        self._over(rgbc, alpha, slice(y0, y1), slice(x0, x1), color, part * strength)

    def _row_layer(self, item, ri):
        """One row of a shown card as a premultiplied layer placed in the band."""
        idx, a, y_off, blur, sc, rot, wstates, chip = item
        c, geo, st = self.cards[idx], self.geo, self.st
        W = self.words(idx)
        row, wrow = c["rows"][ri], W.rows[ri]
        H, Wd, M = W.h, wrow["w"], W.M
        rgbc = np.zeros((H, Wd, 3), np.float32)
        alpha = np.zeros((H, Wd), np.float32)
        base_y = M + W.asc
        fs = geo.fs
        accent = self._accent(idx)
        if st.back in ("label", "bar"):
            box = rounded(H, Wd, M - geo.pad, base_y + geo.ink_top - geo.pad_y, M + row["w"] + geo.pad,
                          base_y + geo.ink_bot + geo.pad_y, st.radius * fs)
            if box:
                self._over(rgbc, alpha, box[1], box[2], self.back_rgb, box[0] * st.back_alpha * a)
        if chip and chip[0] == ri:
            _, cx0, cx1, ca = chip
            if st.karaoke == "marker":
                y0, y1 = base_y - 1.02 * geo.cap_h - 0.05 * fs, base_y + 0.17 * fs
            else:
                y0, y1 = base_y + geo.ink_top - st.chip[1] * fs, base_y + geo.ink_bot + st.chip[1] * fs
            box = rounded(H, Wd, M + cx0, y0, M + cx1, y1, st.chip[2] * fs)
            if box:
                self._over(rgbc, alpha, box[1], box[2], accent, box[0] * ca * a)
        shadow = st.shadow
        sdx, sdy = (int(round(shadow[0] * fs)), int(round(shadow[1] * fs))) if shadow else (0, 0)
        room = 1.5 * (st.word_pop - 1) * fs  # per side, of the 2 * (word_pop - 1) * fs the spacing keeps free
        for (x, mk, wpx), (role, wa, ws, wdy) in zip(zip(wrow["x"], wrow["masks"], row["wpx"]), wstates[ri]):
            if wa <= 0.002:
                continue
            if ws > 1.0 and st.word_pop > 1.0:  # a long word grows by its own width: keep it out of the gaps
                ws = min(ws, 1 + 2 * room / max(1.0, wpx))
            color = accent if role == 1 else self.colors[role]
            if st.glow and role == 1:  # a lighter core keeps the letters crisp inside their own glow
                color = tuple(0.45 * c + 0.55 for c in accent)
            layers = {}
            for kind in ("fill", "outer"):
                if kind in mk:
                    layers[kind] = mk[kind]
            if shadow:
                layers["shadow"] = W.layer(mk, "shadow")
            if st.glow:
                layers["glow"] = W.layer(mk, "glow")
            if st.halo:
                layers["halo"] = W.layer(mk, "halo")
            h0, w0 = mk["fill"].shape
            px, py = x, 0
            if ws != 1.0:
                w1, h1 = max(1, int(round(w0 * ws))), max(1, int(round(h0 * ws)))
                layers = {kd: _resize(v, w1, h1) for kd, v in layers.items()}
                px, py = int(round(x + (w0 - w1) / 2)), int(round((h0 - h1) / 2))
            py += int(round(wdy))
            k = a * wa
            ks = a if st.karaoke == "dim" else k  # a word not yet said is faint but keeps its shadow, so it reads
            if shadow and role != 3:  # no shadow muddying a highlighter stroke
                self._put(rgbc, alpha, layers["shadow"], px + sdx, py + sdy, BLACK, shadow[3] * ks)
            if st.halo and role != 3:
                self._put(rgbc, alpha, layers["halo"], px, py, BLACK, st.halo[1] * ks)
            if st.glow:
                self._put(rgbc, alpha, layers["glow"], px, py, accent, st.glow[1] * k * (1.0 if role else 0.6))
            if "outer" in layers and role != 3:
                self._put(rgbc, alpha, layers["outer"], px, py, self.stroke_rgb, k)
            if st.legacy and role:  # classic paints the lit word over its white letters, which lightens its edges
                self._put(rgbc, alpha, layers["fill"], px, py, self.colors[0], k)
            self._put(rgbc, alpha, layers["fill"], px, py, color, k)
        if blur > 0.3:
            rgbc, alpha = _blur(rgbc, blur), _blur(alpha, blur)
        ox, oy = 0, 0
        if sc != 1.0 or rot:
            th = math.radians(rot)
            grow = max(1.0, sc)
            ow = int(math.ceil(Wd * grow * abs(math.cos(th)) + H * grow * abs(math.sin(th)))) + 4
            oh = int(math.ceil(H * grow * abs(math.cos(th)) + Wd * grow * abs(math.sin(th)))) + 4
            m = cv2.getRotationMatrix2D((Wd / 2, H / 2), rot, sc) if cv2 is not None else _rot_matrix(Wd, H, rot, sc)
            m[0, 2] += (ow - Wd) / 2
            m[1, 2] += (oh - H) / 2
            rgbc, alpha = _warp(rgbc, m, ow, oh), _warp(alpha, m, ow, oh)
            ox, oy = (ow - Wd) // 2, (oh - H) // 2
        row_cy = c["top"] + geo.ph / 2 + ri * geo.pitch
        base = row_cy + geo.baseline + y_off - self.y0
        ty = int(round(base - base_y)) - oy
        tx = int(round(c["cx"] - row["w"] / 2 - M)) - ox
        h, w = alpha.shape
        return {"box": (ty, ty + h, tx, tx + w), "rgb": rgbc, "a": alpha}


def _rot_matrix(w, h, deg, scale):
    """cv2.getRotationMatrix2D without OpenCV."""
    a = math.radians(deg)
    al, be = scale * math.cos(a), scale * math.sin(a)
    cx, cy = w / 2, h / 2
    return np.array([[al, be, (1 - al) * cx - be * cy], [-be, al, be * cx + (1 - al) * cy]], np.float64)


class Stack:
    """Two painters drawn into one band (the original and its translation in bilingual subtitles)."""

    def __init__(self, painters):
        self.painters = painters
        self.y0 = min(p.y0 for p in painters)
        self.y1 = max(p.y1 for p in painters)
        self.bh = self.y1 - self.y0
        self.W = painters[0].W
        self.k = painters[0].k
        self.cards = [c for p in painters for c in p.cards]
        self.blank = bytes(self.W * self.bh * 4)
        self._last = None

    def frame(self, t):
        parts = [p.frame(t) for p in self.painters]
        key = tuple(id(x) for x in parts)
        if all(x is p.blank for x, p in zip(parts, self.painters)):
            return self.blank
        if self._last and self._last[0] == key and all(a is b for a, b in zip(parts, self._last[2])):
            return self._last[1]
        out = np.zeros((self.bh, self.W, 4), np.float32)
        for data, p in zip(parts, self.painters):
            if data is p.blank:
                continue
            band = np.frombuffer(data, np.uint8).reshape(p.bh, p.W, 4).astype(np.float32) / 255
            ys = slice(p.y0 - self.y0, p.y0 - self.y0 + p.bh)
            a = band[..., 3:4]
            out[ys, :, :3] = band[..., :3] * a + out[ys, :, :3] * (1 - a)
            out[ys, :, 3:4] = a + out[ys, :, 3:4] * (1 - a)
        safe = np.maximum(out[..., 3:4], 1e-6)
        rgba = np.concatenate([np.clip(out[..., :3] / safe, 0, 1), out[..., 3:4]], axis=-1)
        data = (rgba * 255 + 0.5).astype(np.uint8).tobytes()
        self._last = (key, data, parts)
        return data
