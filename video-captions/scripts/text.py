"""Caption text: the lines file, automatic line breaks, matching edited lines back to the spoken words, subtitle
cues for the bottom placement, and SRT."""
import difflib
import math
import re
import unicodedata
from pathlib import Path

SENTENCE_END = (".", "?", "!", "…")
SOFT_END = (",", ";", ":")
# a line should not end with these: they belong to the next word ("ve", "bir", "the")
LEAN_NEXT = {
    "ve", "veya", "ya", "yahut", "ama", "fakat", "ancak", "lakin", "çünkü", "ile", "bir", "bu", "şu", "o", "her",
    "çok", "en", "daha", "hiç", "bazı", "tüm", "bütün", "hem", "ne", "eğer", "sanki", "yani",
    "the", "a", "an", "and", "or", "but", "of", "to", "in", "on", "for", "with", "at", "by", "from", "my", "your",
    "his", "her", "our", "their", "this", "that", "these", "those", "is", "are", "was", "were", "be", "not", "no",
}
# a line should not start with these: they lean on the word before ("ben de", "bunun için", "geldin mi")
LEAN_PREV = {
    "de", "da", "ki", "mi", "mı", "mu", "mü", "misin", "mısın", "musun", "müsün", "miyiz", "mıyız", "muyuz",
    "müyüz", "misiniz", "mısınız", "musunuz", "müsünüz", "mi?", "mı?", "mu?", "mü?", "gibi", "için", "kadar",
    "göre", "rağmen", "beri", "değil", "dolayı", "üzere",
}
HEADER = """# video-captions lines file
# One caption per row. A blank row ends a sentence.
# Fix words, names, numbers and punctuation; split or join rows. Keep the spoken order:
# timings come from matching these words back to the speech. Rows starting with # are ignored.
# *Key words* between asterisks get the style's highlight colour (bold, serif, impact...).
"""
_OPEN = re.compile(r"^([\"“‘(«]*)\*{1,2}(?=\w)")
_CLOSE = re.compile(r"(?<=[\w.,;:!?…%'’\"”)\]])\*{1,2}([.,;:!?…\"”’')\]]*)$")
_FOLD = str.maketrans({"ç": "c", "ğ": "g", "ı": "i", "ö": "o", "ş": "s", "ü": "u", "â": "a", "î": "i", "û": "u",
                       "Ç": "c", "Ğ": "g", "I": "i", "İ": "i", "Ö": "o", "Ş": "s", "Ü": "u", "Â": "a", "Î": "i",
                       "Û": "u"})


def norm(text):
    """Comparable form of a word: Turkish letters folded, lowercase, letters and digits only."""
    text = unicodedata.normalize("NFKD", text.translate(_FOLD).lower())
    return "".join(ch for ch in text if ch.isalnum())


def bare(word):
    return word.strip(".,;:!?…\"'“”‘’()[]«»-–—").replace("İ", "i").replace("I", "ı").lower()


def join(words):
    return " ".join(w["w"] for w in words)


def marks(tokens):
    """Words of one line without the *key word* asterisks, and which of them were marked. A mark runs from a
    word starting with * to one ending with *, or to the end of the line. Asterisks that censor a word (s***,
    ***) are kept: they don't start a mark."""
    words, flags, open_ = [], [], False
    for tok in tokens:
        m = _OPEN.match(tok)
        if m and not open_:
            tok = m.group(1) + tok[m.end():]
            open_ = True
        flag = open_
        if open_:
            c = _CLOSE.search(tok)
            if c:
                tok = tok[:c.start()] + c.group(1)
                open_ = False
        words.append(tok)
        flags.append(flag)
    return words, flags


def unmark(line):
    return " ".join(marks(line.split())[0])


def recase(word, case, lang=None):
    """Upper or lower case with the Turkish dotted and dotless i (i/İ, ı/I) where the language needs them."""
    if case == "upper":
        if lang in ("tr", "az"):
            word = word.replace("i", "İ").replace("ı", "I")
        return word.upper()
    if case == "lower":
        if lang in ("tr", "az"):
            word = word.replace("I", "ı").replace("İ", "i")
        return word.lower()
    return word


# ---------------------------------------------------------------- lines file

def read_lines(path):
    """[[line, line, ...], ...]: one list per sentence."""
    sentences, current = [], []
    for raw in Path(path).read_text(encoding="utf-8-sig").splitlines():
        line = " ".join(raw.split())
        if line.startswith("#"):
            continue
        if not line:
            if current:
                sentences.append(current)
                current = []
            continue
        current.append(line)
    if current:
        sentences.append(current)
    return sentences


def write_lines(path, sentences):
    body = "\n\n".join("\n".join(lines) for lines in sentences)
    Path(path).write_text(HEADER + "\n" + body + "\n", encoding="utf-8")


# ---------------------------------------------------------------- automatic lines

def split_sentences(words, max_seconds=12.0):
    """Sentences from the spoken words: at end punctuation, at a pause of 0.9 s, or at the longest pause when a
    sentence runs past max_seconds."""
    sentences, current = [], []
    for i, w in enumerate(words):
        current.append(w)
        nxt = words[i + 1] if i + 1 < len(words) else None
        if nxt is None or w["w"].endswith(SENTENCE_END) or nxt["s"] - w["e"] >= 0.9:
            sentences.append(current)
            current = []
    out = []
    for sent in sentences:
        stack = [sent]
        while stack:
            s = stack.pop(0)
            if s[-1]["e"] - s[0]["s"] <= max_seconds or len(s) < 6:
                out.append(s)
                continue
            k = max(range(2, len(s) - 2), key=lambda j: (s[j]["s"] - s[j - 1]["e"]) + (0.3 if s[j - 1]["w"].endswith(SOFT_END) else 0))
            stack[0:0] = [s[:k], s[k:]]
    return out


NUMBERISH = {"bin", "milyon", "milyar", "trilyon", "yüz", "thousand", "million", "billion", "trillion", "hundred"}
UNITS = NUMBERISH | {
    "dolar", "dolarlık", "euro", "lira", "tl", "yıl", "yıllık", "yılın", "yıldır", "ay", "aylık", "gün", "saat",
    "dakika", "saniye", "kişi", "kat", "puan", "yüzde", "sent", "bitcoin", "btc", "dollars", "years", "percent",
    "people", "times", "days", "months", "hours", "minutes",
}


def _break_cost(left, right):
    """How good it is to end a line between two words (negative is good)."""
    a, b = bare(left["w"]), bare(right["w"])
    cost = 0.0
    if left["w"].endswith(SENTENCE_END + SOFT_END):
        cost -= 4
    pause = right["s"] - left["e"]
    cost -= 3 if pause >= 0.3 else (1.5 if pause >= 0.15 else 0)
    if a in LEAN_NEXT:
        cost += 8
    if b in LEAN_PREV:
        cost += 8
    if (a[:1].isdigit() or a in NUMBERISH) and b in UNITS:
        cost += 8
    return cost


def break_lines(sent, max_chars):
    """Short caption lines for one sentence, chosen together (dynamic programming) instead of greedily: about
    two thirds of max_chars long, breaking at commas and pauses, never ending a line with a word that leans on the
    next ("ve", "bir", "the"), never starting one with a word that leans back ("de", "için", "mi"), not splitting a
    number from its unit, and no one-word scraps."""
    n = len(sent)
    if n == 0:
        return []
    ideal = max(8.0, 0.7 * max_chars)
    best = [0.0] + [float("inf")] * n
    back = [0] * (n + 1)
    for j in range(1, n + 1):
        for i in range(j - 1, -1, -1):
            length = len(join(sent[i:j]))
            if length > max_chars and j - i > 1:
                break
            cost = 6 * ((length - ideal) / ideal) ** 2
            if j - i == 1 and n > 1:
                cost += 6 if len(sent[i]["w"]) <= 9 else 3
            if j < n:
                cost += _break_cost(sent[j - 1], sent[j])
            if best[i] + cost < best[j]:
                best[j], back[j] = best[i] + cost, i
    lines, j = [], n
    while j > 0:
        lines.append(sent[back[j]:j])
        j = back[j]
    return lines[::-1]


def auto_lines(words, max_chars):
    return [[join(ln) for ln in break_lines(sent, max_chars)] for sent in split_sentences(words)]


# ---------------------------------------------------------------- matching edited text to the speech

def _char_time(asr, j, frac):
    w = asr[j]
    return w["s"] + (w["e"] - w["s"]) * min(1.0, max(0.0, frac))


def _spread(disp_norm, asr, asr_norm, i1, i2, j1, j2, start, end):
    """Display words i1:i2 replace spoken words j1:j2: share the spoken span out by characters."""
    a_len = [max(1, len(asr_norm[j])) for j in range(j1, j2)]
    d_len = [max(1, len(disp_norm[i])) for i in range(i1, i2)]
    a_tot, d_tot = sum(a_len), sum(d_len)

    def time_at(pos):  # pos in spoken characters from the span start
        for k, n in enumerate(a_len):
            if pos <= n or k == len(a_len) - 1:
                return _char_time(asr, j1 + k, pos / n)
            pos -= n
        return asr[j2 - 1]["e"]

    before = 0
    for k, i in enumerate(range(i1, i2)):
        start[i] = time_at(before / d_tot * a_tot)
        before += d_len[k]
        end[i] = time_at(before / d_tot * a_tot)


def align(sentences, asr):
    """Groups (one per line) with each display word's start and end on the speech clock.
    Words are matched with difflib; edited stretches get their times from the spoken stretch they replace."""
    disp, marked = [], []
    for si, lines in enumerate(sentences):
        for li, line in enumerate(lines):
            ws, flags = marks(line.split())
            for w, f in zip(ws, flags):
                disp.append((si, li, w))
                marked.append(f)
    if not disp:
        return []
    dn = [norm(x[2]) for x in disp]
    an = [norm(x["w"]) for x in asr]
    start, end = [None] * len(disp), [None] * len(disp)
    sm = difflib.SequenceMatcher(None, dn, an, autojunk=False)
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            for k in range(i2 - i1):
                start[i1 + k], end[i1 + k] = asr[j1 + k]["s"], asr[j1 + k]["e"]
        elif tag == "replace":
            _spread(dn, asr, an, i1, i2, j1, j2, start, end)
    # words added by the editor (no spoken counterpart): spread between their neighbours
    i = 0
    while i < len(disp):
        if start[i] is not None:
            i += 1
            continue
        k = i
        while k < len(disp) and start[k] is None:
            k += 1
        lo = end[i - 1] if i > 0 else (start[k] - 0.3 * (k - i) if k < len(disp) else 0.0)
        hi = start[k] if k < len(disp) else lo + 0.3 * (k - i)
        lo = max(0.0, lo)
        step = max(0.0, hi - lo) / (k - i + 1)
        for n in range(i, k):
            start[n] = lo + step * (n - i + 0.5)
            end[n] = start[n] + max(0.05, step * 0.8)
        i = k
    for n in range(1, len(disp)):  # never backwards
        start[n] = max(start[n], start[n - 1])
    for n in range(len(disp)):
        end[n] = max(end[n], start[n] + 0.05)
    groups, n = [], 0
    for si, lines in enumerate(sentences):
        for li, line in enumerate(lines):
            k = len(line.split())
            ws = [x[2] for x in disp[n:n + k]]
            groups.append({"t": " ".join(ws), "words": ws, "s": start[n:n + k], "ends": end[n:n + k],
                           "em": marked[n:n + k], "sent": si, "line": li})
            n += k
    return groups


def spread_translation(src_groups, translated):
    """Translated sentences shown over the original speech: each translated line of a sentence starts where the
    original speech has said the same share of that sentence's characters. Lines show whole (word order differs
    between languages, so no word-by-word lighting)."""
    by_sent = {}
    for g in src_groups:
        by_sent.setdefault(g["sent"], []).append(g)
    if len(translated) != len(by_sent):
        raise ValueError(f"translation has {len(translated)} sentences, the original has {len(by_sent)}: "
                         "write exactly one translated block per original sentence block")
    out = []
    for si, lines in enumerate(translated):
        src = by_sent[si]
        ws = [(s, e, max(1, len(norm(w)))) for g in src for s, e, w in zip(g["s"], g["ends"], g["words"])]
        cum = [0]
        for _, _, n in ws:
            cum.append(cum[-1] + n)
        t_len = [max(1, len(norm(x))) for x in lines]
        t_cum = [0]
        for n in t_len:
            t_cum.append(t_cum[-1] + n)
        firsts = [0]
        for k in range(1, len(lines)):
            target = t_cum[k] / t_cum[-1] * cum[-1]
            j = min(range(len(ws)), key=lambda q: abs(cum[q] - target))
            firsts.append(min(max(j, firsts[-1] + 1), len(ws) - (len(lines) - k)))
        for k, line in enumerate(lines):
            a = max(0, min(firsts[k], len(ws) - 1))
            b = firsts[k + 1] if k + 1 < len(lines) else len(ws)
            b = max(a + 1, min(b, len(ws)))
            words, flags = marks(line.split())
            out.append({"t": " ".join(words), "words": words, "s": [ws[a][0]] * len(words),
                        "ends": [ws[b - 1][1]] * len(words), "em": flags, "sent": si, "line": k})
    return out


def chunks(words, starts, ends, max_words, max_chars):
    """Where to cut one caption line into the short pieces of the punchy styles (1-3 words): pieces of at most
    max_words words and max_chars characters, cut at pauses and commas, never after a word that leans on the next
    or before one that leans back. With max_words 1, a leaning word may still pair with its neighbour ("bir şey",
    "ben de") when the pair is short. Returns [(i, j), ...] slices."""
    n = len(words)
    if n == 0:
        return []
    items = [{"w": w, "s": s, "e": e} for w, s, e in zip(words, starts, ends)]
    best = [0.0] + [math.inf] * n
    back = [0] * (n + 1)
    for j in range(1, n + 1):
        for i in range(j - 1, max(-1, j - max(2, max_words) - 1), -1):
            k = j - i
            length = len(" ".join(words[i:j]))
            if k > 1 and length > max_chars:
                continue
            if k > max_words:
                a, b = bare(words[i]), bare(words[j - 1])
                if not (max_words == 1 and k == 2 and (a in LEAN_NEXT or b in LEAN_PREV or len(a) <= 2)):
                    continue
            cost = 1.0
            if max_words > 1 and k == 1 and n > 1:
                cost += 0.6
            if j < n:
                cost += max(-3.0, _break_cost(items[j - 1], items[j])) * 0.5
            if best[i] + cost < best[j]:
                best[j], back[j] = best[i] + cost, i
    out, j = [], n
    while j > 0:
        out.append((back[j], j))
        j = back[j]
    return out[::-1]


# ---------------------------------------------------------------- subtitle cues (bottom placement, SRT)

def wrap_rows(words, cpl, rows=2, prefer=(), only_prefer=False):
    """A cue's words as one row of at most cpl characters when they fit, else (with rows=2) as two rows, as even
    as possible, preferring the caption-line boundaries in `prefer` (with only_prefer, nowhere else) and never
    ending the top row with a leaning word. None when they don't fit."""
    text = " ".join(words)
    if len(text) <= cpl:
        return [text]
    if rows < 2:
        return None
    best, best_score = None, None
    for k in range(1, len(words)):
        if only_prefer and k not in prefer:
            continue
        top, bottom = " ".join(words[:k]), " ".join(words[k:])
        if len(top) > cpl or len(bottom) > cpl:
            continue
        score = abs(len(top) - len(bottom))
        if k not in prefer:
            score += 8
        if bare(words[k - 1]) in LEAN_NEXT or bare(words[k]) in LEAN_PREV:
            score += 25
        if words[k - 1].endswith(SOFT_END + SENTENCE_END):
            score -= 10
        if len(words[:k]) == 1 or len(words[k:]) == 1:
            score += 12
        if best_score is None or score < best_score:
            best, best_score = [top, bottom], score
    return best


def _bounds(parts):
    bounds, n = set(), 0
    for x in parts[:-1]:
        n += len(x["words"])
        bounds.add(n)
    return bounds


def _cue_rows(parts, cpl, rows=2):
    words = [w for x in parts for w in x["words"]]
    return wrap_rows(words, cpl, rows, _bounds(parts), only_prefer=len(parts) > 1)


def _fit_line(g, cpl, rows):
    """A caption line too long for one cue, cut into pieces of at most cpl characters by the same rules as the
    automatic lines (break_lines: at commas and pauses, not after "ve" or between a number and its unit); the cues
    then join pieces again where they fit. A single word longer than a row stays whole."""
    ws = g["words"]
    if len(ws) < 2 or wrap_rows(ws, cpl, rows) is not None:
        return [g]
    items = [{"w": w, "s": s, "e": e} for w, s, e in zip(ws, g["s"], g["ends"])]
    em = g.get("em") or [False] * len(ws)
    out, i = [], 0
    for piece in break_lines(items, cpl):
        j = i + len(piece)
        out.append({**g, "words": ws[i:j], "t": " ".join(ws[i:j]), "s": g["s"][i:j], "ends": g["ends"][i:j],
                    "em": em[i:j]})
        i = j
    return out


def _cue_cost(parts, cpl, linger, max_rows=2):
    """Cost of showing these caption lines as one cue, None if they don't fit: every cue costs 1, so fewer cues
    win, but a scrap that flashes by (under 1.2 s or 14 characters) costs more, and so do lopsided rows."""
    rows = _cue_rows(parts, cpl, max_rows)
    if rows is None:
        return None
    cost = 1.0
    if parts[-1]["ends"][-1] - parts[0]["s"][0] + linger < 1.2:
        cost += 2.0
    if sum(len(r) for r in rows) < 14:
        cost += 1.0
    if len(rows) == 2:
        cost += 0.03 * abs(len(rows[0]) - len(rows[1]))
    return cost


def _join(x, y, cpl, rows, max_dur):
    """Cues x and y as one cue, when its rows still break only where caption lines end ("Bu yemek için gerçekten /
    iyi şeyler diyemem. Çok tuzlu."), it lasts at most max_dur, and a sentence that starts in it also ends in it;
    else None."""
    if y["out"] - x["in"] > max_dur or (x["sent"][1] != y["sent"][0] and not y["closes"]):
        return None
    words, n = x["words"] + y["words"], len(x["words"])
    bounds = set(x["bounds"]) | {n} | {n + b for b in y["bounds"]}
    shown = wrap_rows(words, cpl, rows, bounds, only_prefer=True)
    if shown is None:
        return None
    return {"rows": shown, "words": words, "s": x["s"] + y["s"], "ends": x["ends"] + y["ends"],
            "em": x["em"] + y["em"], "in": x["in"], "out": y["out"], "sent": (x["sent"][0], y["sent"][1]),
            "closes": y["closes"], "bounds": sorted(bounds)}


def _join_scraps(cues, cpl, rows, max_dur, min_dur, gap):
    """A cue that the next one would cut short of min_dur ("Çok tuzlu." said quickly between two sentences) joins
    a neighbour when both fit in one cue as they are: the next cue, or first the previous one when it ends a
    sentence. Within a sentence the cue plan has already tried this, so it matters across sentences."""
    k = 0
    while k + 1 < len(cues):
        if cues[k + 1]["in"] - gap - cues[k]["in"] >= min_dur:
            k += 1
            continue
        pairs = [(k, k + 1), (k - 1, k)]
        if cues[k]["closes"]:
            pairs.reverse()
        for a, b in pairs:
            joined = _join(cues[a], cues[b], cpl, rows, max_dur) if a >= 0 else None
            if joined:
                cues[a:b + 1] = [joined]
                k = a
                break
        else:
            k += 1
    return cues


def build_cues(groups, cpl, fps, rows=2, max_dur=7.0, min_dur=5 / 6, linger=0.5, lead=0.05, shift=0.2):
    """Subtitle cues from caption lines. A sentence's lines are shared out over cues (dynamic programming) so
    each cue is at most `rows` rows (2, or 1 for one-row subtitles) of cpl characters, broken only where a caption
    line ends (the lines are phrases, so a row never splits one), lasts at most 7 s, and no scrap is left to flash
    by. A cue whose text fits in one row is one row. Two frames apart, and at least 5/6 s each: a short cue the
    next one follows at once joins a neighbour, or else starts up to `shift` seconds early (out of the pause after
    the cue before) and the next one comes up to `shift` seconds late."""
    gap = 2.0 / fps
    cues = []
    by_sent = {}
    for g in groups:
        for piece in _fit_line(g, cpl, rows):  # a caption line too long for one cue is cut first
            by_sent.setdefault(g["sent"], []).append(piece)
    for si in sorted(by_sent):
        sent = by_sent[si]
        best = [0.0] + [math.inf] * len(sent)
        back = [0] * (len(sent) + 1)
        for j in range(1, len(sent) + 1):
            for i in range(j - 1, -1, -1):
                parts = sent[i:j]
                if j - i > 1 and parts[-1]["ends"][-1] - parts[0]["s"][0] > max_dur - linger:
                    break
                cost = _cue_cost(parts, cpl, linger, rows)
                if cost is None:
                    cost = 50.0 if j - i == 1 else None  # a lone line always gets a cue
                if cost is not None and best[i] + cost < best[j]:
                    best[j], back[j] = best[i] + cost, i
        chosen, j = [], len(sent)
        while j > 0:
            chosen.append(sent[back[j]:j])
            j = back[j]
        chosen.reverse()
        cues.extend((si, parts, n == len(chosen) - 1) for n, parts in enumerate(chosen))
    out = []
    for si, parts, closes in cues:
        words = [w for x in parts for w in x["words"]]
        shown = _cue_rows(parts, cpl, rows) or wrap_rows(words, cpl, rows) or [" ".join(words)]
        starts = [s for x in parts for s in x["s"]]
        ends = [e for x in parts for e in x["ends"]]
        em = [f for x in parts for f in (x.get("em") or [False] * len(x["words"]))]
        out.append({"rows": shown, "words": words, "s": starts, "ends": ends, "em": em,
                    "in": max(0.0, starts[0] - lead), "out": ends[-1] + linger, "sent": (si, si),
                    "closes": closes, "bounds": sorted(_bounds(parts))})
    out = _join_scraps(out, cpl, rows, max_dur, min_dur, gap)
    for k, c in enumerate(out):
        nxt = out[k + 1] if k + 1 < len(out) else None
        c["out"] = min(max(c["out"], c["in"] + min_dur), nxt["in"] - gap if nxt else math.inf)
        short = min_dur - (c["out"] - c["in"])
        if short > 1e-6 and k:
            prev = out[k - 1]
            early = min(short, shift, prev["out"] - max(prev["ends"][-1] + 0.1, prev["in"] + min_dur))
            if early > 0:
                prev["out"] -= early
                c["in"] -= early
                short -= early
        if short > 1e-6 and nxt:
            late = min(short, shift)
            nxt["in"] += late
            c["out"] += late
        c["out"] = max(c["out"], c["in"] + 0.2)
    return out


def srt_text(cues):
    from common import clock
    blocks = []
    for n, c in enumerate(cues, 1):
        rows = [r for r in c["rows"]]
        blocks.append(f"{n}\r\n{clock(c['in'], ',')} --> {clock(c['out'], ',')}\r\n" + "\r\n".join(rows) + "\r\n")
    return "\r\n".join(blocks)


def vtt_text(cues):
    """WebVTT (web players, YouTube, Vimeo, DaVinci Resolve): the same cues as the SRT."""
    from common import clock
    blocks = ["WEBVTT", ""]
    for c in cues:
        blocks += [f"{clock(c['in'])} --> {clock(c['out'])}", *c["rows"], ""]
    return "\n".join(blocks)


def sentences_of(groups):
    """[(start, end, text)], one per sentence of aligned caption lines (original or translated)."""
    out = []
    for g in groups:
        if not g["words"]:
            continue
        if not out or out[-1][3] != g["sent"]:
            out.append([g["s"][0], g["ends"][-1], [], g["sent"]])
        out[-1][1] = max(out[-1][1], g["ends"][-1])
        out[-1][2].extend(g["words"])
    return [(s, e, re.sub(r"\s+([,.;:!?…])", r"\1", " ".join(ws))) for s, e, ws, _ in out]


def paragraphs(sentences, pause=1.2, most=6, chars=700):
    """Sentences gathered into paragraphs for reading: a new paragraph at a pause of `pause` s once the current one
    has three sentences, at a pause of 3 s in any case, and at `most` sentences or about `chars` characters."""
    paras = []
    for s, e, text in sentences:
        if paras:
            p = paras[-1]
            gap, n = s - p["end"], len(p["texts"])
            size = sum(len(x) + 1 for x in p["texts"])
            if not ((gap >= pause and n >= 3) or gap >= 3.0 or n >= most or size + len(text) > chars):
                p["texts"].append(text)
                p["end"] = max(p["end"], e)
                continue
        paras.append({"start": s, "end": e, "texts": [text]})
    return paras


def transcript_text(groups, timed=False):
    """The transcript as paragraphs of whole sentences; with timed=True each paragraph starts with its time
    ([1:23], [1:02:03])."""
    from common import yt_clock
    paras = paragraphs(sentences_of(groups))
    if timed:
        return "\n\n".join(f"[{yt_clock(p['start'])}] {' '.join(p['texts'])}" for p in paras) + "\n"
    return "\n\n".join(" ".join(p["texts"]) for p in paras) + "\n"
