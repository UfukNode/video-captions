"""Transcripts that already exist, for when the speech model can't run or isn't needed: subtitle files (SRT, WebVTT,
YouTube's json3), a transcript copied from YouTube's "Show transcript" panel, and text with times in it ("[1:23]
text", "1:23 text", or the time on a row of its own). `import` turns one into the work folder's words.json,
transcript.txt and lines.txt, the files transcribe writes, so every other command works on it as on a transcribed
video. A cue's time is shared out over its words by their length; YouTube's automatic captions carry a time for each
word, and those are kept.

`fetch` takes a link: it gets the video's own subtitles with yt-dlp (the uploaded ones first, then the automatic
ones in the video's language) and imports them, or downloads only the sound for transcribe."""
import html
import json
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlsplit

from common import ffmpeg, host, pip_install, safe_stem, say, short_clock, work_dir

_T = r"(?:(\d+):)?(\d{1,2}):(\d{2})(?:[.,](\d{1,3}))?"
CUE_LINE = re.compile(rf"^\s*{_T}\s*-->\s*{_T}")
INLINE = re.compile(r"<(?:(\d+):)?(\d{1,2}):(\d{2})[.,](\d{1,3})>")
TAG = re.compile(r"<[^>]*>")
STAMP = re.compile(r"^[\[(]?((?:\d+:)?\d{1,2}:\d{2}(?:[.,]\d{1,3})?)[\])]?(?:\s*[-–—|:]\s*|\s+|$)(.*)$")
UNITS = r"(?:seconds?|minutes?|hours?|saniye|dakika|saat)"
SPOKEN_TIME = re.compile(rf"^\d+\s+{UNITS}(?:,?\s*\d+\s+{UNITS})*$", re.I)  # screen-reader text in YouTube's panel
NOTE = re.compile(r"^[\[(♪].*[\])♪]$")  # [Music], (applause), ♪ ... ♪


def _secs(h, m, s, frac):
    return int(h or 0) * 3600 + int(m) * 60 + int(s) + (int(frac) / 10 ** len(frac) if frac else 0.0)


def _clock(text):
    m = re.fullmatch(_T, text.strip())
    return _secs(*m.groups()) if m else None


def _clean(text):
    return " ".join(html.unescape(TAG.sub("", text)).replace("\u200b", "").split())


def _spread(text, s, e):
    """The words of one cue, the cue's time shared out over them by their length."""
    toks = text.split()
    if not toks:
        return []
    e = max(e, s + 0.05 * len(toks))
    total = sum(len(t) + 1 for t in toks)
    out, t = [], s
    for tok in toks:
        d = (e - s) * (len(tok) + 1) / total
        out.append({"w": tok, "s": round(t, 3), "e": round(t + d, 3), "p": 1.0})
        t += d
    return out


def _cues(text):
    """(start, end, [text rows]) of every SRT or WebVTT cue."""
    cues, cur = [], None
    for raw in text.splitlines():
        m = CUE_LINE.match(raw)
        if m:
            cur = (_secs(*m.groups()[:4]), _secs(*m.groups()[4:]), [])
            cues.append(cur)
        elif not raw.strip():
            cur = None
        elif cur is not None:
            cur[2].append(raw)
    return cues


def _timed_row(row, s, e):
    """A row with a time before each word (<00:00:01.230>, YouTube's automatic captions)."""
    pieces, pos, t = [], 0, s
    for m in INLINE.finditer(row):
        pieces.append((t, row[pos:m.start()]))
        t, pos = _secs(*m.groups()), m.end()
    pieces.append((t, row[pos:]))
    out = []
    for k, (t0, chunk) in enumerate(pieces):
        t1 = pieces[k + 1][0] if k + 1 < len(pieces) else e
        out += _spread(_clean(chunk), t0, max(t1, t0 + 0.05))
    return out


def words_from_cues(cues):
    """Timed words from subtitle cues. Rows with a time per word are used alone when there are any: captions that
    roll up repeat the row before without times. Otherwise a row repeated from the cue before is dropped."""
    timed = any(INLINE.search(r) for _, _, rows in cues for r in rows)
    words, before, notes = [], set(), 0
    for s, e, rows in cues:
        if timed:
            for r in rows:
                if INLINE.search(r):
                    words += _timed_row(r, s, e)
            continue
        shown = [_clean(r) for r in rows]
        shown = [r for r in shown if r and r not in before]
        before = {_clean(r) for r in rows}
        text = " ".join(shown)
        if NOTE.match(text):
            notes += 1
            continue
        words += _spread(text, s, e)
    return words, timed, notes


def words_from_json3(data):
    """Timed words from YouTube's json3 captions: events with segments, each segment's start given as an offset."""
    words, timed, notes = [], False, 0
    for ev in data.get("events", []):
        segs = [seg for seg in ev.get("segs") or [] if seg.get("utf8", "").strip()]
        if not segs or "tStartMs" not in ev:
            continue
        t0 = ev["tStartMs"] / 1000
        t1 = t0 + ev.get("dDurationMs", 0) / 1000
        if NOTE.match(_clean("".join(seg["utf8"] for seg in segs))):
            notes += 1
            continue
        starts = [t0 + seg.get("tOffsetMs", 0) / 1000 for seg in segs]
        timed |= len(segs) > 1
        for k, seg in enumerate(segs):
            end = starts[k + 1] if k + 1 < len(segs) else t1
            words += _spread(_clean(seg["utf8"]), starts[k], max(end, starts[k] + 0.05))
    return words, timed, notes


def words_from_stamps(text):
    """Timed words from text with times: "[1:23] text", "1:23 text", or the time alone on a row with the text on
    the rows under it (YouTube's "Show transcript" panel, copied). Each piece runs until the next time."""
    pieces, cur = [], None
    for raw in text.splitlines():
        row = raw.strip()
        if not row:
            continue
        m = STAMP.match(row)
        t = _clock(m.group(1)) if m else None
        if t is not None:
            cur = [t, [m.group(2)] if m.group(2) else []]
            pieces.append(cur)
        elif cur is not None and not (SPOKEN_TIME.match(row) and not cur[1]):
            cur[1].append(row)
    words, notes = [], 0
    for k, (t0, rows) in enumerate(pieces):
        text = _clean(" ".join(rows))
        if NOTE.match(text):
            notes += 1
            continue
        t1 = pieces[k + 1][0] if k + 1 < len(pieces) else t0 + max(1.0, 0.07 * len(text))
        words += _spread(text, t0, t1)
    return words, False, notes


def parse(path):
    """(words, kind, per-word times?, sound notes dropped) from a subtitle or transcript file."""
    raw = Path(path).read_text(encoding="utf-8-sig", errors="replace")
    head = raw.lstrip()
    if head.startswith("{"):
        try:
            data = json.loads(raw)
        except ValueError as exc:
            raise ValueError(f"{Path(path).name} looks like JSON but doesn't read as JSON: {exc}")
        words, timed, notes = words_from_json3(data)
        kind = "YouTube json3 captions"
    elif any(CUE_LINE.match(r) for r in raw.splitlines()):
        words, timed, notes = words_from_cues(_cues(raw))
        kind = "WebVTT subtitles" if head.startswith("WEBVTT") else "SRT subtitles"
    else:
        words, timed, notes = words_from_stamps(raw)
        kind = "a transcript with times"
    if not words:
        raise ValueError(f"no timed text found in {Path(path).name}: it needs times (an SRT or VTT file, YouTube's "
                         "transcript copied with its times, or rows like '1:23 text'). A text without times "
                         "can be tidied up as it is, but it can't make subtitles.")
    words.sort(key=lambda w: w["s"])
    for a, b in zip(words, words[1:]):  # rolling captions overlap: a word ends where the next one starts
        a["e"] = round(max(a["s"] + 0.05, min(a["e"], b["s"])), 3)
    return words, kind, timed, notes


def guess_language(words):
    """tr or en from common words and letters, or None: the language matters for capital İ/I and reading speed."""
    text = " " + " ".join(w["w"] for w in words[:600]).lower() + " "
    tr = sum(text.count(ch) for ch in "ğşı") + len(re.findall(r"\s(?:ve|bir|bu|için|çok|ama|gibi|daha)\s", text))
    en = len(re.findall(r"\s(?:the|and|is|you|to|of|that|it|this|for)\s", text))
    if max(tr, en) < 5:
        return None
    return "tr" if tr > en else "en"


def import_file(path, work, lang=None, max_chars=24, force_lines=False, video=None):
    from speech import save_transcript, unstretch
    path = Path(path)
    if not path.is_file():
        raise SystemExit(f"ERROR: {path} not found")
    try:
        words, kind, timed, notes = parse(path)
    except ValueError as exc:
        raise SystemExit(f"ERROR: {exc}")
    stretched = unstretch(words) if timed else 0  # automatic captions time a word up to the next one
    guessed = lang is None
    lang = lang or guess_language(words)
    meta = {"video": str(Path(video).resolve() if video else path.resolve()), "language": lang,
            "model": f"imported from {path.name}", "source": kind, "timing": "words" if timed else "lines",
            "duration": words[-1]["e"]}
    sentences, made = save_transcript(work, words, [], meta, max_chars, force_lines)
    say(f"imported {kind}: {len(words)} words, {len(sentences)} sentences, {short_clock(words[0]['s'])} to "
        f"{short_clock(words[-1]['e'])}" + (f"; {notes} sound notes like [Music] left out" if notes else ""))
    say(f"times: each word has its own ({stretched} timed over a pause, shortened)" if timed else
        "times: per cue, shared out over its words (subtitles and the transcript are exact; word highlighting is "
        "off unless asked for, as it would only be approximate)")
    say(f"language: {lang or 'unknown'}" + (" (guessed from the words; pass --lang if that is wrong)" if guessed
                                             else ""))
    say(f"transcript: {work / 'transcript.txt'}")
    say(f"caption lines to review: {work / 'lines.txt'} ({made})")
    say(f"done: later commands take {video or path} as VIDEO")


# ---------------------------------------------------------------- links

def _yt_dlp():
    import importlib.util
    if importlib.util.find_spec("yt_dlp"):
        return
    say("installing yt-dlp...")
    ok, err = pip_install(["yt-dlp"])
    if not ok:
        raise SystemExit(f"ERROR: yt-dlp could not be installed: {err.strip()[-300:]}")


def _blocked(where, detail):
    say(f"[BLOCKED] this sandbox can't reach {where} ({detail}).")
    if host() == "claude.ai":
        say("  claude.ai's sandbox reaches package registries and GitHub by default, not video sites. Options for the "
            "user: attach the video, or only its sound for a long one (30 MB a file); or copy the video's transcript "
            "(YouTube: under the description, 'Show transcript', select all of it) and paste it into the chat; or "
            "allow all domains under Settings > Capabilities and try again (sites may still refuse cloud servers).")
    elif host() == "chatgpt":
        say("  ChatGPT's sandbox reaches only package registries. Options for the user: attach the video or its "
            "sound, or copy the video's transcript (YouTube: 'Show transcript' under the description) into the chat.")
    else:
        say("  Check the link and the internet connection.")
    raise SystemExit(2)


def _run(args):
    run = subprocess.run([sys.executable, "-m", "yt_dlp", "--no-playlist", "--no-warnings", *args],
                         capture_output=True, text=True, encoding="utf-8", errors="replace")
    return run.returncode, run.stdout, run.stderr.strip()


def _pick(info, lang):
    """(track, automatic?) of the subtitles to take: an uploaded track in the asked or the video's language, then
    the automatic captions of that language, then any uploaded track, then the automatic original."""
    manual = {k: v for k, v in (info.get("subtitles") or {}).items() if k != "live_chat"}
    auto = info.get("automatic_captions") or {}
    want = [x for x in (lang, info.get("language")) if x]
    for code in want:
        for key in manual:
            if key == code or key.split("-")[0] == code:
                return key, False
    for code in want:
        for key in (f"{code}-orig", code):
            if key in auto:
                return key, True
    if manual:
        return next(iter(manual)), False
    orig = [k for k in auto if k.endswith("-orig")]
    return (orig[0], True) if orig else (None, None)


def fetch(url, dest, lang=None, audio=False, max_chars=24):
    """The link's own subtitles, imported (SOURCE line), or with audio=True or when it has none, its sound (AUDIO
    line) for transcribe."""
    from setup_env import reach
    site = urlsplit(url).hostname
    if not site:
        raise SystemExit(f"ERROR: not a link: {url}")
    ok, detail = reach(url)
    if not ok:
        _blocked(site, detail)
    _yt_dlp()
    dest.mkdir(parents=True, exist_ok=True)
    code, out, err = _run(["-J", "--skip-download", url])
    if code:
        say(f"the site answered but yt-dlp couldn't read the video: {err[-400:]}")
        if "confirm you" in err or "Sign in" in err:
            _blocked(site, "it asks to sign in or to prove this is not a bot, which it does for cloud servers")
        raise SystemExit(1)
    info = json.loads(out)
    name = f"{safe_stem(info.get('title') or 'video')[:70]}_{info.get('id', 'x')}"
    say(f"{info.get('title')} ({info.get('uploader') or info.get('channel') or site}, "
        f"{short_clock(float(info.get('duration') or 0))})" + (f"; licence: {info['license']}" if info.get("license")
                                                                else ""))
    if not audio:
        track, automatic = _pick(info, lang)
        if track:
            code, out, err = _run(["--skip-download", "--write-auto-subs" if automatic else "--write-subs",
                                   "--sub-langs", track, "--sub-format", "json3/vtt/srt/best", "-o",
                                   str(dest / f"{name}.%(ext)s"), url])
            got = sorted(p for p in dest.glob(f"{name}.*") if p.suffix.lower() in (".json3", ".vtt", ".srt"))
            if got:
                say(f"subtitles: {'automatic' if automatic else 'uploaded'} track '{track}'")
                import_file(got[0], work_dir(got[0]), lang or track.split("-")[0], max_chars)
                say(f"SOURCE {got[0]}")
                return
            say(f"note: the subtitles could not be downloaded ({err[-200:]}); getting the sound instead")
        else:
            say("the video has no subtitles of its own: getting the sound to transcribe")
    code, out, err = _run(["-f", "bestaudio[ext=m4a]/bestaudio/best", "--ffmpeg-location", ffmpeg(), "-o",
                           str(dest / f"{name}.%(ext)s"), url])
    got = sorted(p for p in dest.glob(f"{name}.*") if p.suffix.lower() not in (".json3", ".vtt", ".srt", ".part"))
    if code or not got:
        raise SystemExit(f"ERROR: the sound could not be downloaded: {err[-400:]}")
    say(f"AUDIO {got[0]} ({got[0].stat().st_size / 1e6:.1f} MB): transcribe it like a video")
