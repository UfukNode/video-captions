#!/usr/bin/env python3
"""video-captions: transcribe a video and burn in captions just under the speaker's chin, in the middle, or as
rule-based subtitles at the bottom or the top of the safe area, in one of twelve styles; or write only the
transcript and subtitle files.

  python3 scripts/captions.py setup      [--model large-v3-turbo] [--no-model]
  python3 scripts/captions.py scan       VIDEO                      what kind of video, which mode, how long
  python3 scripts/captions.py styles     [VIDEO] [--lang tr]        sheet of all styles, numbered
  python3 scripts/captions.py transcribe VIDEO [--lang tr] [--prompt "Names, terms"] [--budget SECONDS]
  python3 scripts/captions.py import     FILE [--video VIDEO] [--lang tr]   existing subtitles or transcript
  python3 scripts/captions.py fetch      URL [--lang tr] [--audio]  a link's own subtitles, or its sound
  python3 scripts/captions.py measure    VIDEO
  python3 scripts/captions.py render     VIDEO [--mode auto|chin|middle|bottom|top] [--place 0:10-0:25=top,...]
                                        [--style auto|NAME] [--color C] [--karaoke auto|on|off] [--lines FILE]
                                        [--translation LANG] [--bilingual LANG] [--rows 1|2] [--cpl N]
                                        [--size 1.0] [--shift PX] [--font FILE] [--safe post|ads]
                                        [--max-mb auto|N] [--start T --end T | --preview] [--suffix TEXT]
                                        [--preset auto] [--budget SECONDS]
  python3 scripts/captions.py srt        VIDEO [--translation LANG] [--rows 1|2] [--cpl N]
                                                                    SRT + VTT + transcript, no video
  python3 scripts/captions.py mux        VIDEO                      subtitles as switchable tracks, no re-encode
  python3 scripts/captions.py chapters   VIDEO --file DRAFT         check YouTube chapters and write them out

Everything for one video lives in its work folder (--work, default /home/claude/captions-work/<name> in claude.ai,
./captions-work/<name> elsewhere): words.json, transcript.txt, lines.txt (edit this), lines_<lang>.txt
(translations), chin.json, scan.json, scan.png, plan.json, check.png. Finished files go to /mnt/user-data/outputs
in claude.ai, else next to the video (--out-dir). VIDEO may be a sound file for transcribe, srt and chapters, and
for srt and chapters also the subtitle or transcript file that was imported."""
import argparse
import subprocess
import sys
import time
from dataclasses import replace
from fractions import Fraction
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import (Video, fail, ffmpeg, in_claude_ai, out_dir, parse_time, read_json, safe_stem, say,  # noqa: E402
                    utf8_console, work_dir, work_root, yt_clock)

LONG = 180
ISO3 = {"tr": "tur", "en": "eng", "de": "deu", "fr": "fra", "es": "spa", "it": "ita", "pt": "por", "ru": "rus",
        "ar": "ara", "zh": "zho", "ja": "jpn", "ko": "kor", "nl": "nld", "pl": "pol", "uk": "ukr", "fa": "fas",
        "hi": "hin", "az": "aze", "el": "ell", "sv": "swe", "ro": "ron", "id": "ind"}
BILINGUAL_TEXT = "#FFE7A3"
TEXT_SOURCES = {".srt", ".vtt", ".json3", ".json", ".txt", ".md"}


class Paper:
    """Stands in for the video when there is only an imported transcript (a subtitle or text file): no picture and
    no sound, the transcript's length, and a 1920x1080 frame, which sets 42 characters a row in the subtitles."""

    def __init__(self, path, work):
        self.path = Path(path).resolve()
        words = _words(work)["words"]
        self.duration = max(w["e"] for w in words) + 1.0
        self.fps, self.w, self.h = Fraction(30), 1920, 1080
        self.portrait, self.wide, self.has_video, self.has_audio = False, True, False, False


def _media(path, work):
    """The video or sound file, or for a transcript imported from a subtitle or text file, its stand-in."""
    if Path(path).suffix.lower() in TEXT_SOURCES:
        return Paper(path, work)
    return Video(path, need_video=False)


def _words(work):
    words_file = work / "words.json"
    if not words_file.exists():
        fail(f"no transcript yet for this video ({words_file}); run: captions.py transcribe VIDEO")
    return read_json(words_file)


def _source(work):
    from text import align, read_lines
    src_lines = work / "lines.txt"
    if not src_lines.exists():
        fail(f"{src_lines} is missing; run transcribe again")
    return align(read_lines(src_lines), _words(work)["words"])


def _translated(work, source, lang, lines=None):
    from text import read_lines, spread_translation
    tfile = Path(lines) if lines else work / f"lines_{lang}.txt"
    if not tfile.exists():
        fail(f"translation file {tfile} not found: write one block per sentence block of lines.txt")
    try:
        return spread_translation(source, read_lines(tfile))
    except ValueError as exc:
        fail(str(exc))


def _groups(args, work):
    from text import align, read_lines
    source = _source(work)
    if not args.translation:
        if args.lines and Path(args.lines).resolve() != (work / "lines.txt").resolve():
            return align(read_lines(args.lines), _words(work)["words"]), None
        return source, None
    return _translated(work, source, args.translation, args.lines), args.translation


def cmd_setup(args):
    from setup_env import setup
    sys.exit(0 if setup(args.model, args.no_model) else 1)


def cmd_scan(args):
    from scan import scan
    scan(args.video, work_dir(args.video, args.work))


def cmd_styles(args):
    from preview import gallery
    dest = out_dir(args.video or Path.cwd() / "x", args.out_dir) if (args.video or args.out_dir or in_claude_ai()) \
        else Path.cwd()
    if args.video:
        video = Video(args.video)
        work = work_dir(args.video, args.work)
        lang = args.lang or (read_json(work / "words.json")["language"] if (work / "words.json").exists() else "tr")
        gallery(dest / f"{safe_stem(video.path)}_styles.png", video, work, lang)
    else:
        gallery(dest / "caption-styles.png", lang=args.lang or "tr")


def cmd_transcribe(args):
    from speech import transcribe
    work = work_dir(args.video, args.work)
    transcribe(args.video, work, args.lang, args.model, args.prompt, args.device, args.max_chars, args.force_lines,
               args.budget)


def cmd_import(args):
    from sources import import_file
    work = work_dir(args.video or args.file, args.work)
    import_file(args.file, work, args.lang, args.max_chars, args.force_lines, args.video)


def cmd_fetch(args):
    from sources import fetch
    fetch(args.url, Path(args.out_dir) if args.out_dir else work_root() / "downloads", args.lang, args.audio,
          args.max_chars)


def cmd_measure(args):
    from face import measure
    measure(args.video, work_dir(args.video, args.work), args.finder)


def _cpl(video, args):
    from plan import Geometry
    return args.cpl or Geometry(video).cpl


def _write_subtitles(video, groups, lang, dest, cpl, rows=2):
    """The SRT and WebVTT files (the cues of the bottom placement), the transcript in paragraphs, and the same with
    the time of each paragraph."""
    from text import build_cues, srt_text, transcript_text, vtt_text
    cues = build_cues(groups, cpl, float(video.fps), rows)
    tag = f"_{lang}" if lang else ""
    stem = safe_stem(video.path)
    srt, vtt = dest / f"{stem}_subtitles{tag}.srt", dest / f"{stem}_subtitles{tag}.vtt"
    srt.write_text(srt_text(cues), encoding="utf-8-sig", newline="")
    vtt.write_text(vtt_text(cues), encoding="utf-8", newline="\n")
    txt, timed = dest / f"{stem}_transcript{tag}.txt", dest / f"{stem}_transcript{tag}_timed.txt"
    txt.write_text(transcript_text(groups), encoding="utf-8")
    timed.write_text(transcript_text(groups, timed=True), encoding="utf-8")
    one = sum(len(c["rows"]) == 1 for c in cues)
    shape = f"{'one row' if rows == 1 else f'{rows} rows'} of {cpl} characters"
    say(f"wrote {srt.name} and {vtt.name} ({len(cues)} subtitles, {one} of them one row; up to {shape}), "
        f"{txt.name} and {timed.name}")
    quick = sum(c["out"] - c["in"] < 5 / 6 - 1e-3 for c in cues[:-1])
    if quick:
        fix = "two rows or longer rows" if rows == 1 else "longer rows, or joining that caption line to the next"
        say(f"{quick} subtitles stay on screen under 5/6 s: the speech is too quick for {shape} there; {fix} "
            f"give them their time")
    return srt


def cmd_srt(args):
    work = work_dir(args.video, args.work)
    video = _media(args.video, work)
    groups, lang = _groups(args, work)
    _write_subtitles(video, groups, lang, out_dir(args.video, args.out_dir), _cpl(video, args), args.rows)


def _decide_mode(args, video, work):
    """(mode, why, chin track). auto: bottom for long videos, videos without a face and videos with several
    people most of the time; under the chin otherwise. middle, bottom and top are taken as asked."""
    if args.bilingual:
        if args.mode not in ("auto", "bottom"):
            say(f"two languages at once stay at the bottom (asked: {args.mode})")
        return "bottom", "bilingual", None
    chin_file = work / "chin.json"
    if args.mode in ("middle", "bottom", "top"):  # the chin track, if there is one, only to report a covered face
        return args.mode, None, read_json(chin_file) if chin_file.exists() else None
    if args.mode == "auto" and video.duration > LONG:
        say(f"the video is {video.duration / 60:.1f} minutes long: subtitles at the bottom (ask for chin to change)")
        return "bottom", "long", None
    if not chin_file.exists():
        from face import measure
        say("no chin track yet, measuring it now...")
        measure(args.video, work)
    track = read_json(chin_file)
    if not any(x is not None for x in track["chin"]):
        say("no face in this video: using the bottom placement instead")
        return "bottom", "no face", None
    multi = track.get("multi")
    if args.mode == "auto" and multi is not None and multi > 0.5:
        say(f"two or more people in {multi:.0%} of the video: subtitles at the bottom (ask for chin to change)")
        return "bottom", "several people", None
    return "chin", None, track


def _style(args, why):
    import styles
    name = args.style
    if name == "auto":
        name = "classic" if why in ("long", "no face", "several people", "bilingual") else "glass"
    if args.bilingual and name == "glass":
        say("glass draws one pill, bilingual needs two lines: using classic")
        name = "classic"
    st = styles.get(name)
    if args.color:
        try:
            st = st.with_color(args.color)
        except ValueError as exc:
            fail(str(exc))
    if args.font:
        if not Path(args.font).is_file():
            fail(f"font file not found: {args.font}")
        st = replace(st, font=str(Path(args.font).resolve()))
    return st


def _karaoke(choice, mode, lang, st, timing="words"):
    if choice in ("on", "off"):
        return choice == "on"
    if lang or st.karaoke == "none":  # translated rows have no word timings
        return False
    if timing == "lines":  # imported subtitles: one time per cue, shared out over its words
        say("word highlighting off: the imported subtitles have one time per cue, not per word")
        return False
    if mode in ("chin", "middle"):
        return True
    return st.name not in ("glass", "classic", "subtitle", "serif", "label")


def _geometry(video, st, args, lang, mode, size=None, shift=None):
    """The style's sizes in this frame. Asked-for characters per row (--cpl) apply to subtitle cues; when they don't
    fit across the frame even at 90 % of its width, the text gets smaller until they do."""
    from plan import Geometry
    size = args.size if size is None else size
    shift = args.shift if shift is None else shift
    cpl = args.cpl if mode in ("bottom", "top") else None
    geo = Geometry(video, st, size, shift, args.safe, lang=lang, mode=mode, cpl=cpl)
    if not geo.fits:
        smaller = size * geo.room * 0.98
        say(f"{cpl} characters a row don't fit across the frame at this size: the text is made "
            f"{1 - smaller / size:.0%} smaller")
        geo = Geometry(video, st, smaller, shift, args.safe, lang=lang, mode=mode, cpl=cpl)
    return geo


def cmd_render(args):
    from draw import Painter, Stack
    from encode import duration_of, encode
    from plan import apply_places, bottom_cards, chin_cards, parse_places, place_fixed, place_under_chin
    from qa import check
    from common import write_json
    started = time.time()
    video = Video(args.video)
    say(video.summary())
    work = work_dir(args.video, args.work)
    meta = _words(work)
    src_lang = meta.get("language")
    if args.bilingual:
        args.translation = None
    groups, lang = _groups(args, work)
    if not groups:
        fail("the lines file has no captions")
    try:
        places = parse_places(args.place) if args.place else []
    except ValueError as exc:
        fail(str(exc))
    mode, why, track = _decide_mode(args, video, work)
    st = _style(args, why)
    shown_lang = lang or src_lang
    geo = _geometry(video, st, args, shown_lang, mode)
    say(geo.describe())
    karaoke = _karaoke(args.karaoke, mode, lang, geo.st, meta.get("timing", "words"))
    fps = float(video.fps)
    if mode == "chin":
        cards = chin_cards(groups, geo, video.duration, karaoke)
        note = place_under_chin(cards, track, geo)
    elif mode == "middle":
        cards = chin_cards(groups, geo, video.duration, karaoke)
        note = place_fixed(cards, geo, "middle")
    else:
        cards = bottom_cards(groups, geo, video.duration, fps, karaoke, args.rows)
        note = place_fixed(cards, geo, mode)
    if places and args.bilingual:
        say("--place is left out: two languages at once stay together at the bottom")
    elif places:
        try:
            note += "; chosen stretches: " + apply_places(cards, places, geo, mode)
        except ValueError as exc:
            fail(str(exc))
    painter = None
    if args.bilingual:
        tgroups = _translated(work, groups, args.bilingual)
        st_tr = st if st.back else replace(st, text=BILINGUAL_TEXT)
        geo_tr = _geometry(video, st_tr, args, args.bilingual, "bottom", size=args.size * 0.8, shift=0)
        tcards = bottom_cards(tgroups, geo_tr, video.duration, fps, False, args.rows)
        place_fixed(tcards, geo_tr, "bottom")
        slot = geo_tr.ph + (args.rows - 1) * geo_tr.pitch
        t_top = geo.safe_bottom + geo.shift - slot
        for c in tcards:
            c["top"] = t_top
        for c in cards:
            c["top"] = t_top - round(0.3 * geo.fs) - c["box_h"]
        painter = Stack([Painter(cards, geo), Painter(tcards, geo_tr)])
        note = f"bilingual: {src_lang} on top, {args.bilingual} under it in a lighter colour, bottom at y " \
               f"{geo.safe_bottom + geo.shift}"
    say(note)
    if not cards:
        fail("no captions fall inside the video's duration")
    painter = painter or Painter(cards, geo)
    start, end = 0.0, None
    if args.preview:
        start = max(0.0, cards[0]["in"] - 0.5)
        end = start + 10.0
    if args.start is not None or args.end is not None:
        start = parse_time(args.start) if args.start is not None else 0.0
        end = parse_time(args.end) if args.end is not None else video.duration
    part = start > 0 or (end is not None and end < video.duration)
    max_mb = args.max_mb
    if max_mb == "auto":
        max_mb = 29.0 if in_claude_ai() else 0.0
    max_mb = float(max_mb)
    dest = out_dir(args.video, args.out_dir)
    suffix = args.suffix if args.suffix is not None else (
        "_captioned" + (f"_{mode}" if args.mode in ("middle", "bottom", "top") and mode == args.mode else "") +
        (f"_{lang}" if lang else "") + (f"_bilingual_{args.bilingual}" if args.bilingual else "") +
        (f"_{st.name}" if args.style not in ("auto", "glass") else "") + ("_preview" if part else ""))
    out_path = dest / f"{safe_stem(video.path)}{suffix}.mp4"
    write_json(work / "plan.json", {"mode": mode, "style": st.name, "lang": lang, "band": [painter.y0, painter.bh],
                                    "cards": [{k: v for k, v in c.items() if k not in ("rows",)} |
                                              {"text": " / ".join(" ".join(r["words"]) for r in c["rows"])}
                                              for c in cards]})
    say(f"{len(cards)} captions, style {st.name}, band y {painter.y0}-{painter.y1}; rendering {out_path.name}...")
    glass = st.back == "glass" and not args.bilingual
    seconds = (end if end is not None else video.duration) - start
    preset = args.preset if args.preset != "auto" else ("medium" if seconds <= LONG else "faster")
    parts = not part and seconds > LONG
    size = encode(video, painter, out_path, work, glass=glass, max_mb=max_mb, preset=preset, crf=args.crf,
                  start=start, end=end, parts=parts, budget=args.budget)
    if max_mb and size > max_mb:
        say(f"{size:.1f} MB is over {max_mb:g} MB, encoding again a little smaller...")
        size = encode(video, painter, out_path, work, glass=glass, max_mb=max_mb * 0.85, preset=preset,
                      crf=args.crf, start=start, end=end, parts=parts, budget=args.budget)
    if part:
        say(f"OUTPUT {out_path}")
        say(f"preview of {start:.1f}-{end:.1f} s finished in {time.time() - started:.0f} s")
        return
    got = duration_of(out_path)
    if abs(got - video.duration) > 0.25:
        say(f"WARNING: output lasts {got:.2f} s, the source {video.duration:.2f} s")
    _write_subtitles(video, groups, lang, dest, geo.cpl if mode in ("bottom", "top") else _cpl(video, args), args.rows)
    if args.bilingual:
        _write_subtitles(video, tgroups, args.bilingual, dest, geo_tr.cpl, args.rows)
    report, problems = check(video, cards, track, geo, out_path, work / "check.png",
                             cps_limit=17 if shown_lang == "tr" else 20)
    for line in report:
        say(line)
    for p in problems:
        say(f"PROBLEM: {p}")
    say(f"OUTPUT {out_path}")
    say(f"finished in {time.time() - started:.0f} s" + ("" if not problems else f" with {len(problems)} problems"))


def cmd_mux(args):
    """The original and every translation as subtitle tracks the viewer can switch on and off (MP4 mov_text):
    no re-encode, so it takes seconds and keeps the picture exactly as it was."""
    from text import build_cues, srt_text
    video = Video(args.video)
    work = work_dir(args.video, args.work)
    source = _source(work)
    src_lang = _words(work).get("language") or "und"
    tracks = [(src_lang, source)]
    for f in sorted(work.glob("lines_*.txt")):
        lang = f.stem.split("_", 1)[1]
        if lang != "auto":
            tracks.append((lang, _translated(work, source, lang)))
    cpl = _cpl(video, args)
    inputs, maps, meta = [], [], []
    for i, (lang, groups) in enumerate(tracks):
        srt = work / f"track_{lang}.srt"
        srt.write_text(srt_text(build_cues(groups, cpl, float(video.fps), args.rows)), encoding="utf-8", newline="")
        inputs += ["-i", str(srt)]
        maps += ["-map", f"{i + 1}:0"]
        meta += [f"-metadata:s:s:{i}", f"language={ISO3.get(lang, 'und')}", f"-metadata:s:s:{i}", f"title={lang}"]
    dest = out_dir(args.video, args.out_dir)
    out = dest / f"{safe_stem(video.path)}_subtitled.mp4"
    cmd = [ffmpeg(), "-v", "error", "-y", "-nostdin", "-i", str(video.path), *inputs, "-map", "0:v:0", "-map", "0:a?",
           *maps, "-c", "copy", "-c:s", "mov_text", *meta, "-disposition:s:0", "default", "-movflags", "+faststart",
           str(out)]
    run = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if run.returncode:
        fail(f"ffmpeg could not add the subtitle tracks: {run.stderr.strip()[-400:]}")
    say(f"tracks: {', '.join(lang for lang, _ in tracks)} (switch them on in VLC, QuickTime, phone players)")
    say(f"OUTPUT {out} ({out.stat().st_size / 1e6:.1f} MB)")


def cmd_chapters(args):
    """Checks a chapter list against YouTube's rules and writes <name>_chapters.txt: the first at 0:00, at least
    three, in order, each at least 10 seconds long (the last one too), inside the video."""
    video = _media(args.video, work_dir(args.video, args.work))
    draft = Path(args.file)
    if not draft.exists():
        fail(f"{draft} not found: write one chapter a row, 'M:SS Title'")
    rows, problems = [], []
    for raw in draft.read_text(encoding="utf-8-sig").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        head, _, title = line.partition(" ")
        try:
            t = parse_time(head.strip("[]()"))
        except ValueError:
            problems.append(f"no time at the start of: {line}")
            continue
        rows.append((t, title.strip(" -–—:")))
    if rows and rows[0][0] != 0:
        problems.append(f"the first chapter must start at 0:00 (it starts at {yt_clock(rows[0][0])})")
    if len(rows) < 3:
        problems.append(f"YouTube needs at least 3 chapters ({len(rows)} given)")
    for (a, ta), (b, _) in zip(rows, rows[1:] + [(video.duration, None)]):
        if b - a < 10:
            problems.append(f"'{ta}' at {yt_clock(a)} lasts {b - a:.0f} s: chapters need 10 s at least")
    for t, title in rows:
        if t >= video.duration:
            problems.append(f"'{title}' at {yt_clock(t)} is after the end ({yt_clock(video.duration)})")
        if not title:
            problems.append(f"{yt_clock(t)} has no title")
    if problems:
        for p in problems:
            say(f"PROBLEM: {p}")
        fail(f"{len(problems)} problems: fix the draft and run again")
    out = out_dir(args.video, args.out_dir) / f"{safe_stem(video.path)}_chapters.txt"
    out.write_text("\n".join(f"{yt_clock(t)} {title}" for t, title in rows) + "\n", encoding="utf-8")
    say(f"{len(rows)} chapters ok (YouTube rules: 0:00 first, 3+, 10 s+ each)")
    say(f"OUTPUT {out}")


def main():
    utf8_console()
    import styles
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("setup", help="check and install what is needed, download the speech model")
    p.add_argument("--model", default="large-v3-turbo")
    p.add_argument("--no-model", action="store_true", help="skip the speech model check")
    p.set_defaults(func=cmd_setup)

    p = sub.add_parser("styles", help="a numbered sheet of every caption style")
    p.add_argument("video", nargs="?", help="draw them on this video (with its own words if transcribed)")
    p.add_argument("--lang", help="language of the sample line (tr, en)")
    p.add_argument("--work")
    p.add_argument("--out-dir")
    p.set_defaults(func=cmd_styles)

    def video_cmd(name, func, help_text):
        q = sub.add_parser(name, help=help_text)
        q.add_argument("video")
        q.add_argument("--work", help="work folder (default: captions-work/<video name>)")
        q.set_defaults(func=func)
        return q

    video_cmd("scan", cmd_scan, "what kind of video it is, which placement and style suit it, how long it takes")

    p = video_cmd("transcribe", cmd_transcribe, "speech to timed words, transcript.txt and lines.txt")
    p.add_argument("--lang", help="language code (tr, en, ...); detected when left out")
    p.add_argument("--model", default="large-v3-turbo", help="large-v3-turbo (default), large-v3, medium, small")
    p.add_argument("--prompt", help="names and terms to spell right, e.g. 'Bitcoin, Arkham, Claude'")
    p.add_argument("--device", default="auto", choices=["auto", "cpu", "cuda"])
    p.add_argument("--max-chars", type=int, default=24, help="length of the automatic caption lines")
    p.add_argument("--force-lines", action="store_true", help="overwrite an existing lines.txt")
    p.add_argument("--budget", type=float, default=0, help="stop at about this many seconds and save what is done; "
                   "the same command carries on from there (default: no limit)")

    p = sub.add_parser("import", help="existing subtitles or a transcript with times (SRT, VTT, YouTube's transcript "
                       "copied with its times, json3) as the work folder's transcript: no speech model needed")
    p.add_argument("file", help="the subtitle or transcript file")
    p.add_argument("--video", help="the video it belongs to, to render it later (default: the file stands alone)")
    p.add_argument("--lang", help="language code (tr, en, ...); guessed for Turkish and English when left out")
    p.add_argument("--max-chars", type=int, default=24, help="length of the automatic caption lines")
    p.add_argument("--force-lines", action="store_true", help="overwrite an existing lines.txt")
    p.add_argument("--work")
    p.set_defaults(func=cmd_import)

    p = sub.add_parser("fetch", help="a link's own subtitles (imported), or its sound for transcribe, with yt-dlp; "
                       "only for videos the user owns or may use")
    p.add_argument("url")
    p.add_argument("--lang", help="subtitle language to prefer (default: the video's own)")
    p.add_argument("--audio", action="store_true", help="get the sound even if the video has subtitles")
    p.add_argument("--max-chars", type=int, default=24, help="length of the automatic caption lines")
    p.add_argument("--out-dir", help="where the download goes (default: captions-work/downloads)")
    p.add_argument("--work")
    p.set_defaults(func=cmd_fetch)

    p = video_cmd("measure", cmd_measure, "track the speaker's chin (chin.json)")
    p.add_argument("--finder", default="auto", choices=["auto", "mediapipe", "yunet"])

    for name, func, text in (("render", cmd_render, "burn the captions in, write the SRT and the check sheet"),
                             ("srt", cmd_srt, "write only the SRT, the VTT and the transcript (plain and timed)")):
        p = video_cmd(name, func, text)
        p.add_argument("--lines", help="caption lines file (default: the work folder's lines.txt)")
        p.add_argument("--translation", metavar="LANG",
                       help="show a translation: lines_<LANG>.txt with one block per sentence of lines.txt")
        p.add_argument("--rows", type=int, default=2, choices=[1, 2],
                       help="most rows per subtitle (bottom/top placement and the SRT); a subtitle that fits in "
                       "one row is always one row")
        p.add_argument("--cpl", type=int, help="characters per subtitle row (default: from the frame, 42 in 16:9)")
        p.add_argument("--out-dir", help="where finished files go")
        if name == "render":
            p.add_argument("--mode", default="auto", choices=["auto", "chin", "middle", "bottom", "top"],
                           help="auto: under the chin, or at the bottom for videos over 3 minutes, without a face "
                           "or with several people; middle: the short lines at mid-height; top: subtitles at the "
                           "top of the safe area")
            p.add_argument("--place", help="move chosen stretches: '0:10-0:25=top,1:02-1:10=bottom' (top, middle, "
                           "bottom), e.g. where text on screen sits at the bottom")
            p.add_argument("--style", default="auto", choices=["auto", *styles.ORDER],
                           help="auto: glass under the chin, classic for the bottom cases of auto")
            p.add_argument("--color", help="accent colour: " + ", ".join(styles.COLORS) + " or #RRGGBB")
            p.add_argument("--font", help="a .ttf/.otf font file to use instead of the style's font")
            p.add_argument("--karaoke", default="auto", choices=["auto", "on", "off"])
            p.add_argument("--bilingual", metavar="LANG",
                           help="original and translation together at the bottom (lines_<LANG>.txt)")
            p.add_argument("--size", type=float, default=1.0, help="text size factor")
            p.add_argument("--shift", type=int, default=0, help="move the captions down (+) or up (-) by pixels")
            p.add_argument("--safe", default="post", choices=["post", "ads"],
                           help="portrait safe area: regular posts (bottom 21%% free) or ads (bottom 35%% free)")
            p.add_argument("--max-mb", default="auto", help="cap the file size (auto: 29 in claude.ai, else none)")
            p.add_argument("--start", help="render from this time (1:20 or 80)")
            p.add_argument("--end", help="render up to this time")
            p.add_argument("--preview", action="store_true", help="render 10 s from the first caption, quickly")
            p.add_argument("--suffix", help="output name suffix (default _captioned[_bottom][_LANG][_STYLE])")
            p.add_argument("--preset", default="auto",
                           help="x264 preset (auto: medium, faster for videos over 3 minutes)")
            p.add_argument("--crf", type=int, default=18)
            p.add_argument("--budget", type=float, default=0, help="videos over 3 minutes render in 1-minute "
                           "parts: stop at about this many seconds, the same command carries on (default: no limit)")

    p = video_cmd("mux", cmd_mux, "add the subtitles (and every translation) as switchable tracks, no re-encode")
    p.add_argument("--rows", type=int, default=2, choices=[1, 2], help="most rows per subtitle")
    p.add_argument("--cpl", type=int, help="characters per subtitle row (default: from the frame)")
    p.add_argument("--out-dir")

    p = video_cmd("chapters", cmd_chapters, "check a YouTube chapter list and write it out")
    p.add_argument("--file", required=True, help="draft: one chapter a row, 'M:SS Title'")
    p.add_argument("--out-dir")

    args = ap.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
