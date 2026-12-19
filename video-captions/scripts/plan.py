"""Sizes, timings and positions of the captions.

Sizes follow the frame: 52 px text in a 1080 px wide portrait frame, scaled by the short side.
Chin placement: the pill's base sits a gap under the speaker's usual jaw line, and each caption drops by whole
steps where the jaw comes lower during it (checked from MARGIN_T before to MARGIN_T after). On one pill it holds
still until the next lines want at least HOLD px less, and rises only as far as the lines of the next UP_MIN
seconds allow, so the pill moves a few calm times instead of following every nod. If a caption can't fit under the
chin inside the safe area, it goes above the head, or at the bottom of the safe area as a last resort (reported).
Bottom and top placement: rule-based subtitle cues (two rows at most, or one) whose bottom edge stays on the safe
line, or whose top edge stays on the top safe line. Middle: the short lines of the chin placement at a fixed height,
centred on the frame's middle. --place moves the captions of chosen stretches to the top, the middle or the bottom
(on-screen text at the bottom, a lower third). --shift moves the captions down (+) or up (-); under the chin it
widens (+) or narrows (-) the gap to the jaw instead, never below 4 px, so "a little higher" can't put the text on
the face."""
import math
import re
from dataclasses import replace

import numpy as np

import fonts
import styles
from text import LEAN_NEXT, LEAN_PREV, bare, build_cues, chunks, recase

LEAD, LINGER, MIN_ON = 0.08, 0.6, 0.3
MARGIN_T, UP_MIN = 0.5, 3.0
INK_REF = {"upper": "ÂĞİÖÜÇŞ0", "lower": "bdfhklâğöügjpqyşç", "keep": "ÂĞİÖÜbdfhklÇŞgjpqyşç"}


PLACES = ("top", "middle", "bottom", "chin")


def safe_area(w, h, safe="post"):
    """(top, bottom, widest) of the area the apps leave free in a w x h frame: y of the top and bottom safe lines and
    the widest a caption may be."""
    if h > w * 1.2:  # portrait: Reels/TikTok/Shorts cover the bottom 21 % of a post, 35 % of an ad
        low = 0.35 if safe == "ads" else 0.21
        return round(h * (0.14 if safe == "ads" else 0.10)), round(h * (1 - low)), round(0.76 * w)
    if w > h * 1.5:  # wide: the title-safe area
        return round(h * 0.075), round(h * (1 - 0.075)), round(0.70 * w)
    return round(h * 0.08), round(h * (1 - 0.10)), round(0.80 * w)


class Geometry:
    """Sizes and fonts of one style in one frame. Rows are centred on top + ph/2 (+ pitch per extra row); the
    baseline sits `baseline` px under a row's centre. Glass and classic keep the original pill-sized rows; the other
    styles size their rows from the font's real ink (accented capitals, descenders), outline and box padding.
    cpl sets the characters per row of subtitle cues; a longer row than the safe width holds may use up to 90 % of the
    frame, and `fits` says whether it does at this size."""

    def __init__(self, video, style="glass", size=1.0, shift=0, safe="post", lang=None, mode="chin", font=None,
                 cpl=None):
        st = style if isinstance(style, styles.Style) else styles.get(style)
        if font:
            st = replace(st, font=font, fallback=st.fallback)
        self.st, self.style, self.lang = st, st.name, lang
        W, H = video.w, video.h
        self.W, self.H = W, H
        self.portrait, self.wide = video.portrait, video.wide
        fk = min(W, H) / 1080
        grow = st.size if mode in ("chin", "middle") else min(st.size, st.bottom_size)
        self.fs = max(16, round(52 * fk * grow * size))
        k = self.fs / 52
        self.k = k
        self.font_path = fonts.font_path(st.font)
        self.fallback_path = fonts.font_path(st.fallback)
        self.font = fonts.load(self.font_path, self.fs)
        self.fallback = fonts.load(self.fallback_path, self.fs)
        self.stroke_px = max(1, round(st.stroke * self.fs)) if st.stroke else 0
        self.space = self.font.getlength(" ") * st.spacing
        if not st.legacy:  # an outline, a growing word or a chip must not close the gap between two words
            self.space += 2 * self.stroke_px + max(0.0, st.word_pop - 1) * 2.0 * self.fs
            if st.karaoke in ("chip", "marker"):
                self.space = max(self.space, (2 * st.chip[0] + 0.12) * self.fs)
        ref = INK_REF[st.case]
        box = self.font.getbbox(recase(ref, st.case, "tr"), anchor="ls")
        self.ink_top, self.ink_bot = float(box[1]), float(box[3])
        cap = self.font.getbbox("H", anchor="ls")
        self.cap_h = float(-cap[1])
        spread = 0.0
        if st.shadow:
            spread = max(spread, (abs(st.shadow[0]) + abs(st.shadow[1]) + 2.5 * st.shadow[2]) * self.fs)
        if st.glow:
            spread = max(spread, 2.5 * st.glow[0] * self.fs)
        if st.halo:
            spread = max(spread, (2.5 * st.halo[0] + (st.halo[2] if len(st.halo) > 2 else 0)) * self.fs)
        if st.legacy:
            self.pad = round(34 * k)
            self.ph = round(80 * k)
            self.pitch = round(64 * k)  # height added by a second row
            self.baseline = 0.325 * self.fs  # a row's baseline under the row's centre
            self.pad_y = 0
            base_margin = self.fs * (0.25 if st.back == "glass" else 0.45)
        else:
            ink = self.ink_bot - self.ink_top
            if st.back in ("label", "bar"):
                self.pad, self.pad_y = round(st.pad_x * self.fs), round(st.pad_y * self.fs)
                self.ph = round(ink + 2 * self.pad_y)
                self.pitch = round(self.ph + st.line_gap * self.fs)
            else:
                edge = self.stroke_px + max(2, round(0.04 * self.fs))
                if st.karaoke in ("chip", "marker"):
                    edge = max(edge, round(st.chip[0] * self.fs))
                self.pad, self.pad_y = edge, edge
                self.ph = round(ink + 2 * edge)
                self.pitch = round(ink + st.line_gap * self.fs + 2 * self.stroke_px)
            self.baseline = -(self.ink_top + self.ink_bot) / 2
            base_margin = 0.2 * self.fs
        chip_room = st.chip[0] * self.fs + 2 if st.karaoke in ("chip", "marker") else 0
        box_room = self.pad + 2 if st.back in ("label", "bar") else 0
        self.margin = math.ceil(max(base_margin, self.stroke_px + spread, box_room, chip_room) + 2)
        self.gap = max(6, round(16 * fk))
        self.step = max(4, round(20 * fk))
        self.hold = round(60 * fk)
        self.shift = int(shift)
        self.safe_top, self.safe_bottom, self.max_w = safe_area(W, H, safe)
        self.max_text = self.max_w - 2 * self.pad
        sample = self.display("bir iki üç dört beş altı yedi sekiz dokuz on")
        avg = self.width(sample) / 44
        self.fits = True
        if cpl:  # asked for: a longer row may widen the caption up to 90 % of the frame
            self.cpl = int(cpl)
            need = math.ceil(avg * self.cpl) + 2 * self.pad
            if need > self.max_w:
                self.max_w = min(round(0.9 * W), need)
                self.max_text = self.max_w - 2 * self.pad
                self.fits = need <= self.max_w
            self.room = self.max_text / (avg * self.cpl)  # size factor at which the rows fit
        else:
            self.cpl = max(12, min(42, int(self.max_text / avg)))  # characters per row of subtitle cues
        self.chin_chars = max(10, min(26, self.cpl))  # target length of one short chin line

    def display(self, text):
        return recase(text, self.st.case, self.lang)

    def word_font(self, word):
        return self.font if fonts.covers(self.font_path, word) else self.fallback

    def wlen(self, word):
        return self.word_font(word).getlength(word)

    def width(self, text):
        ws = text.split()
        return sum(self.wlen(w) for w in ws) + self.space * max(0, len(ws) - 1)

    def row(self, words, starts, em=None):
        wpx = [self.wlen(w) for w in words]
        xs, x = [], 0.0
        for w in wpx:
            xs.append(x)
            x += w + self.space
        return {"words": words, "x": xs, "wpx": wpx, "t": list(starts), "em": list(em or [False] * len(words)),
                "w": sum(wpx) + self.space * max(0, len(words) - 1)}

    def describe(self):
        return (f"style {self.st.name}: {self.font_path.name} {self.fs} px, rows {self.ph} px high, max width "
                f"{self.max_w} px, safe area y {self.safe_top}-{self.safe_bottom}, {self.cpl} characters per row "
                f"in bottom cues")


def _split_wide(g, geo):
    """A line wider than the pill allows becomes two cards, broken where the halves are most even."""
    if geo.width(g["t"]) <= geo.max_text or len(g["words"]) < 2:
        return [g]
    ws = g["words"]
    best, best_score = 1, None
    for k in range(1, len(ws)):
        a, b = geo.width(" ".join(ws[:k])), geo.width(" ".join(ws[k:]))
        score = abs(a - b) + (400 if bare(ws[k - 1]) in LEAN_NEXT or bare(ws[k]) in LEAN_PREV else 0)
        if best_score is None or score < best_score:
            best, best_score = k, score
    parts = []
    em = g.get("em") or [False] * len(ws)
    for sl in (slice(0, best), slice(best, None)):
        sub = {**g, "words": ws[sl], "s": g["s"][sl], "ends": g["ends"][sl], "em": em[sl]}
        sub["t"] = " ".join(sub["words"])
        parts.extend(_split_wide(sub, geo))
    return parts


def _shown(g, geo):
    """A caption line in the style's letter case, cut into the style's short pieces when it has a chunk size."""
    words = [geo.display(w) for w in g["words"]]
    em = g.get("em") or [False] * len(words)
    g = {**g, "words": words, "t": " ".join(words), "em": em}
    max_words, max_chars = geo.st.chunk
    if not max_words or len(words) <= 1:
        return [g]
    out = []
    for i, j in chunks(words, g["s"], g["ends"], max_words, max_chars):
        out.append({**g, "words": words[i:j], "t": " ".join(words[i:j]), "s": g["s"][i:j],
                    "ends": g["ends"][i:j], "em": em[i:j]})
    return out


def chin_cards(groups, geo, duration, karaoke=True):
    """One short line per card, timed from its words."""
    split = []
    for g in groups:
        for piece in _shown(g, geo):
            split.extend(_split_wide(piece, geo))
    min_on = 0.15 if geo.st.chunk[0] == 1 else (0.22 if geo.st.chunk[0] else MIN_ON)
    cards = []
    for g in split:
        if g["s"][0] >= duration - 0.05:
            continue
        r = geo.row(g["words"], g["s"], g.get("em"))
        cards.append({"rows": [r], "s": list(g["s"]), "ends": list(g["ends"]), "sent": g["sent"], "kind": "line",
                      "box_w": r["w"] + 2 * geo.pad, "box_h": geo.ph, "karaoke": karaoke,
                      "in": max(0.0, g["s"][0] - LEAD)})
    for k, c in enumerate(cards):
        nxt = cards[k + 1] if k + 1 < len(cards) else None
        natural = c["ends"][-1] + LINGER
        c["out"] = min(duration, natural if nxt is None else min(natural, nxt["in"] - 0.04))
        if c["out"] - c["in"] < min_on:
            c["out"] = min(duration, c["in"] + min_on)
            if nxt is not None and nxt["in"] < c["out"] + 0.04:
                nxt["in"] = c["out"] + 0.04
        c["joined"] = nxt is not None and nxt["in"] - c["out"] <= 0.05
    return _finish(cards)


def bottom_cards(groups, geo, duration, fps, karaoke=False, rows=2, where="bottom"):
    """Rule-based subtitle cues: `rows` rows at most (a cue that fits in one row is one row), `cpl` characters a
    row, 5/6 s to 7 s, two frames apart; on the bottom safe line, or the top one."""
    cards = []
    for cue in build_cues(groups, geo.cpl, fps, rows):
        if cue["in"] >= duration - 0.05:
            continue
        shown, n = [], 0
        em = cue.get("em") or [False] * len(cue["s"])
        for text in cue["rows"]:
            ws = [geo.display(w) for w in text.split()]
            shown.append(geo.row(ws, cue["s"][n:n + len(ws)], em[n:n + len(ws)]))
            n += len(ws)
        box_w = max(r["w"] for r in shown) + 2 * geo.pad
        cards.append({"rows": shown, "s": cue["s"], "ends": cue["ends"], "box_w": box_w, "kind": "cue",
                      "box_h": geo.ph + (len(shown) - 1) * geo.pitch, "karaoke": karaoke,
                      "in": cue["in"], "out": min(duration, cue["out"])})
    for k, c in enumerate(cards):
        nxt = cards[k + 1] if k + 1 < len(cards) else None
        c["joined"] = nxt is not None and nxt["in"] - c["out"] <= 0.1
    for c in cards:
        put(c, geo, where)
    return _finish(cards)


def put(c, geo, where, shift=None):
    """Place one caption at the bottom safe line (its bottom edge), the top safe line (its top edge) or centred on
    the frame's middle, moved by --shift (+ down), and always inside the frame."""
    shift = geo.shift if shift is None else shift
    if where == "top":
        top = geo.safe_top + shift
    elif where == "middle":
        top = round(geo.H / 2 - c["box_h"] / 2) + shift
    else:
        top = geo.safe_bottom - c["box_h"] + shift
    c["cx"] = geo.W / 2
    c["top"] = int(max(0, min(geo.H - c["box_h"], top)))
    c["place"] = where


def place_fixed(cards, geo, where):
    for c in cards:
        put(c, geo, where)
    return f"{where} placement: captions centred on y {round(geo.H / 2) + geo.shift}" if where == "middle" else \
        f"{where} placement: cue {'tops' if where == 'top' else 'bottoms'} at y " \
        f"{(geo.safe_top if where == 'top' else geo.safe_bottom) + geo.shift} of {geo.H}"


def parse_places(text):
    """'0:10-0:25=top, 1:02-end=bottom' as [(10.0, 25.0, 'top'), (62.0, inf, 'bottom')]. Raises ValueError."""
    from common import parse_time
    out = []
    for item in re.split(r"[,;\n]+", text or ""):
        item = re.sub(r"\s+", "", item).lower().replace("–", "-").replace("—", "-")
        if not item:
            continue
        m = re.fullmatch(r"([\d:.]+)-([\d:.]*|end|son)=?([a-z]+)", item)
        if not m or m.group(3) not in PLACES:
            raise ValueError(f"not a placement: {item!r} (write START-END=top|middle|bottom, e.g. 0:10-0:25=top)")
        start = parse_time(m.group(1))
        end = math.inf if m.group(2) in ("end", "son", "") else parse_time(m.group(2))
        if end <= start:
            raise ValueError(f"{item!r} ends before it starts")
        out.append((start, end, m.group(3)))
    return out


def apply_places(cards, places, geo, mode):
    """Moves the captions whose middle falls in a chosen stretch to that place. Captions keep their kind (short lines
    stay lines, subtitle cues stay cues); `chin` is only the chin placement's own place. A caption that changes place
    starts a new run, so a pill never slides across the frame. Returns a note."""
    if mode != "chin" and any(where == "chin" for _, _, where in places):
        raise ValueError("chin can only be chosen in the chin placement: render with --mode chin and send the "
                         "other stretches to the bottom or the top with --place")
    moved = {}
    for c in cards:
        mid = (c["in"] + c["out"]) / 2
        for a, b, where in places:
            if a <= mid < b:
                if where == "chin":
                    break
                put(c, geo, where, shift=0)
                moved[where] = moved.get(where, 0) + 1
                break
    for c, nxt in zip(cards, cards[1:]):
        if nxt["place"] != c["place"]:
            c["joined"] = False
    _finish(cards)
    return ", ".join(f"{n} to the {w}" for w, n in moved.items()) or "no caption in the chosen stretches"


def _finish(cards):
    for k, c in enumerate(cards):
        c["first"] = k == 0 or not cards[k - 1]["joined"]
    return cards


def _track_arrays(track):
    def arr(key):
        return np.array([np.nan if x is None else x for x in track[key]], float)
    return arr("chin"), arr("top"), arr("x0"), arr("x1")


def place_under_chin(cards, track, geo):
    """Positions for chin cards. Returns a note, or None when there is no face to place under."""
    chin, top, x0, x1 = _track_arrays(track)
    rate = track["rate"]
    n = len(chin)
    found = np.isfinite(chin)
    if not found.any():
        return None
    shown = np.zeros(n, bool)
    for c in cards:
        shown[max(0, int(c["in"] * rate)):min(n, int(math.ceil(c["out"] * rate)) + 1)] = True
    pool = chin[shown & found] if (shown & found).any() else chin[found]
    gap = max(4, geo.gap + geo.shift)
    base_top = int(math.ceil((np.percentile(pool, 75) + gap) / 4) * 4)
    base_top = max(geo.safe_top, min(base_top, geo.safe_bottom - geo.ph))

    def window(c):
        return slice(max(0, int((c["in"] - MARGIN_T) * rate)), min(n, int(math.ceil((c["out"] + MARGIN_T) * rate)) + 1))

    # x: centred in portrait; in a wide frame the pill sits under an off-centre face, one x per run
    runs, cur = [], []
    for c in cards:
        if c["first"] and cur:
            runs.append(cur)
            cur = []
        cur.append(c)
    if cur:
        runs.append(cur)
    for run in runs:
        cx = geo.W / 2
        if not geo.portrait:
            sl = slice(window(run[0]).start, window(run[-1]).stop)
            mid = (x0[sl] + x1[sl]) / 2
            mid = mid[np.isfinite(mid)]
            if len(mid) and abs(np.median(mid) - geo.W / 2) > 0.1 * geo.W:
                half = max(c["box_w"] for c in run) / 2 + 0.03 * geo.W
                cx = float(min(max(np.median(mid), half), geo.W - half))
        for c in run:
            c["cx"] = cx

    wants = []
    for c in cards:
        sl = window(c)
        px0, px1 = c["cx"] - c["box_w"] / 2, c["cx"] + c["box_w"] / 2
        ok = np.isfinite(chin[sl]) & (x1[sl] > px0) & (x0[sl] < px1)
        if ok.any():
            need = float(np.max(chin[sl][ok])) + gap
            wants.append(max(0, int(math.ceil((need - base_top) / geo.step)) * geo.step))
        else:
            wants.append(0)
    cur = None
    for i, c in enumerate(cards):
        want = wants[i]
        if c["first"] or cur is None or want > cur:
            cur = want
        elif want < cur - geo.hold:
            soon = want
            for j in range(i + 1, len(cards)):
                if cards[j]["first"] or cards[j]["in"] >= c["in"] + UP_MIN:
                    break
                soon = max(soon, wants[j])
            if soon < cur - geo.hold:
                cur = soon
        c["dy"] = cur
        c["top"] = base_top + cur
        c["place"] = "chin"
    moved = 0
    for c in cards:
        if c["top"] + c["box_h"] <= geo.safe_bottom:
            continue
        sl = window(c)
        px0, px1 = c["cx"] - c["box_w"] / 2, c["cx"] + c["box_w"] / 2
        ok = np.isfinite(top[sl]) & (x1[sl] > px0) & (x0[sl] < px1)
        head = float(np.min(top[sl][ok] - 0.25 * (chin[sl][ok] - top[sl][ok]))) if ok.any() else None
        if head is not None and head - gap - c["box_h"] >= geo.safe_top:
            c["top"], c["place"] = int(head - gap - c["box_h"]), "above"
        else:
            c["top"], c["place"] = geo.safe_bottom - c["box_h"], "tight"
        moved += 1
    moves = sum(1 for a, b in zip(cards, cards[1:]) if a["joined"] and a["top"] != b["top"])
    note = (f"chin placement: pill base top y {base_top} (jaw p75 {np.percentile(pool, 75):.0f} + {gap} px gap), "
            f"drops {sorted(set(wants))[:8]} px, {moves} moves on a shown pill")
    if moved:
        note += f"; {moved} captions had no room under the chin (placed above the head or at the safe bottom)"
    return note


def face_hits(cards, track, geo):
    """Chin-track samples where a caption that is not under the chin (moved to the top, the middle or the bottom)
    overlaps the face box (forehead to jaw), as [(time, caption)]."""
    chin, top, x0, x1 = _track_arrays(track)
    rate = track["rate"]
    out = []
    for c in cards:
        if c.get("place") not in ("top", "middle", "bottom"):
            continue
        px0, px1 = c["cx"] - c["box_w"] / 2, c["cx"] + c["box_w"] / 2
        for i in range(int(math.ceil(c["in"] * rate)), min(len(chin), int(c["out"] * rate) + 1)):
            if (np.isfinite(chin[i]) and np.isfinite(top[i]) and x1[i] > px0 and x0[i] < px1
                    and c["top"] < chin[i] and c["top"] + c["box_h"] > top[i]):
                out.append((i / rate, c))
    return out


def chin_gaps(cards, track, geo):
    """Gap between each visible caption's top and the jaw, on every chin sample where they overlap sideways."""
    chin, _, x0, x1 = _track_arrays(track)
    rate = track["rate"]
    out = []
    for c in cards:
        if c.get("place") not in ("chin", "tight"):
            continue
        px0, px1 = c["cx"] - c["box_w"] / 2, c["cx"] + c["box_w"] / 2
        for i in range(int(math.ceil(c["in"] * rate)), min(len(chin), int(c["out"] * rate) + 1)):
            if np.isfinite(chin[i]) and x1[i] > px0 and x0[i] < px1:
                out.append((i / rate, c["top"] - chin[i]))
    return out
