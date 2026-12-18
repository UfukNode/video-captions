"""Sizes, timings and positions of the captions.

Sizes follow the frame: 52 px text in a 1080 px wide portrait frame, scaled by the short side.
Chin placement: the pill's base sits a gap under the speaker's usual jaw line, and each caption drops by whole
steps where the jaw comes lower during it (checked from MARGIN_T before to MARGIN_T after). On one pill it holds
still until the next lines want at least HOLD px less, and rises only as far as the lines of the next UP_MIN
seconds allow, so the pill moves a few calm times instead of following every nod. If a caption can't fit under the
chin inside the safe area, it goes above the head, or at the bottom of the safe area as a last resort (reported).
Bottom placement: rule-based subtitle cues (two rows at most) whose bottom edge stays on the safe line.
--shift moves a bottom cue down (+) or up (-); under the chin it widens (+) or narrows (-) the gap to the jaw
instead, never below 4 px, so "a little higher" can't put the text on the face."""
import math

import numpy as np
from PIL import ImageFont

from common import FONTS
from text import LEAN_NEXT, LEAN_PREV, bare, build_cues

LEAD, LINGER, MIN_ON = 0.08, 0.6, 0.3
MARGIN_T, UP_MIN = 0.5, 3.0


class Geometry:
    def __init__(self, video, style="glass", size=1.0, shift=0, safe="post"):
        W, H = video.w, video.h
        self.W, self.H = W, H
        self.portrait, self.wide = video.portrait, video.wide
        fk = min(W, H) / 1080
        self.fs = max(16, round(52 * fk * size))
        k = self.fs / 52
        self.k = k
        self.pad = round(34 * k)
        self.ph = round(80 * k)
        self.pitch = round(64 * k)  # height added by a second row
        self.baseline = 0.325 * self.fs  # a row's baseline under the row's centre
        self.gap = max(6, round(16 * fk))
        self.step = max(4, round(20 * fk))
        self.hold = round(60 * fk)
        self.shift = int(shift)
        self.style = style
        font_file = "Inter-SemiBold.ttf" if style == "glass" else "Inter-Bold.ttf"
        self.font_path = FONTS / font_file
        self.font = ImageFont.truetype(str(self.font_path), self.fs)
        if video.portrait:
            low = 0.35 if safe == "ads" else 0.21  # bottom share the apps cover (Reels/TikTok/Shorts)
            self.safe_bottom = round(H * (1 - low))
            self.safe_top = round(H * (0.14 if safe == "ads" else 0.10))
            self.max_w = round(0.76 * W)
        elif video.wide:
            self.safe_bottom = round(H * (1 - 0.075))
            self.safe_top = round(H * 0.075)
            self.max_w = round(0.70 * W)
        else:
            self.safe_bottom = round(H * (1 - 0.10))
            self.safe_top = round(H * 0.08)
            self.max_w = round(0.80 * W)
        self.max_text = self.max_w - 2 * self.pad
        avg = self.font.getlength("bir iki üç dört beş altı yedi sekiz dokuz on") / 44
        self.cpl = max(12, min(42, int(self.max_text / avg)))  # characters per row for bottom cues
        self.chin_chars = max(10, min(26, self.cpl))  # target length of one short chin line

    def width(self, text):
        return self.font.getlength(text)

    def row(self, words, starts):
        xs = [self.font.getlength(" ".join(words[:i]) + " ") if i else 0.0 for i in range(len(words))]
        return {"words": words, "x": xs, "wpx": [self.font.getlength(w) for w in words], "t": list(starts),
                "w": self.font.getlength(" ".join(words))}

    def describe(self):
        return (f"text {self.fs} px, pill {self.ph} px high, max width {self.max_w} px, safe area y "
                f"{self.safe_top}-{self.safe_bottom}, {self.cpl} characters per row in bottom cues")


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
    for sl in (slice(0, best), slice(best, None)):
        sub = {**g, "words": ws[sl], "s": g["s"][sl], "ends": g["ends"][sl]}
        sub["t"] = " ".join(sub["words"])
        parts.extend(_split_wide(sub, geo))
    return parts


def chin_cards(groups, geo, duration, karaoke=True):
    """One short line per card, timed from its words."""
    split = []
    for g in groups:
        split.extend(_split_wide(g, geo))
    cards = []
    for g in split:
        if g["s"][0] >= duration - 0.05:
            continue
        r = geo.row(g["words"], g["s"])
        cards.append({"rows": [r], "s": list(g["s"]), "ends": list(g["ends"]), "sent": g["sent"],
                      "box_w": r["w"] + 2 * geo.pad, "box_h": geo.ph, "karaoke": karaoke,
                      "in": max(0.0, g["s"][0] - LEAD)})
    for k, c in enumerate(cards):
        nxt = cards[k + 1] if k + 1 < len(cards) else None
        natural = c["ends"][-1] + LINGER
        c["out"] = min(duration, natural if nxt is None else min(natural, nxt["in"] - 0.04))
        if c["out"] - c["in"] < MIN_ON:
            c["out"] = min(duration, c["in"] + MIN_ON)
            if nxt is not None and nxt["in"] < c["out"] + 0.04:
                nxt["in"] = c["out"] + 0.04
        c["joined"] = nxt is not None and nxt["in"] - c["out"] <= 0.05
    return _finish(cards)


def bottom_cards(groups, geo, duration, fps, karaoke=False):
    """Rule-based subtitle cues: two rows at most, `cpl` characters a row, 5/6 s to 7 s, two frames apart."""
    cards = []
    for cue in build_cues(groups, geo.cpl, fps):
        if cue["in"] >= duration - 0.05:
            continue
        rows, n = [], 0
        for text in cue["rows"]:
            ws = text.split()
            rows.append(geo.row(ws, cue["s"][n:n + len(ws)]))
            n += len(ws)
        box_w = max(r["w"] for r in rows) + 2 * geo.pad
        cards.append({"rows": rows, "s": cue["s"], "ends": cue["ends"], "box_w": box_w,
                      "box_h": geo.ph + (len(rows) - 1) * geo.pitch, "karaoke": karaoke,
                      "in": cue["in"], "out": min(duration, cue["out"])})
    for k, c in enumerate(cards):
        nxt = cards[k + 1] if k + 1 < len(cards) else None
        c["joined"] = nxt is not None and nxt["in"] - c["out"] <= 0.1
    for c in cards:
        c["cx"] = geo.W / 2
        c["top"] = geo.safe_bottom - c["box_h"] + geo.shift
        c["place"] = "bottom"
    return _finish(cards)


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
