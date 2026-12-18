#!/usr/bin/env python3
"""video-captions: transcribe a video and burn in captions just under the speaker's chin, or as rule-based
subtitles at the bottom of the safe area.

  python3 scripts/captions.py setup      [--model large-v3-turbo] [--no-model]
  python3 scripts/captions.py transcribe VIDEO [--lang tr] [--model large-v3-turbo] [--prompt "Names, terms"]
  python3 scripts/captions.py measure    VIDEO
  python3 scripts/captions.py render     VIDEO [--mode chin|bottom] [--style glass|classic] [--karaoke auto|on|off]
                                        [--lines FILE] [--translation LANG] [--size 1.0] [--shift PX]
                                        [--safe post|ads] [--max-mb auto|N] [--suffix TEXT] [--preset medium]
  python3 scripts/captions.py srt        VIDEO [--lines FILE] [--translation LANG]

Everything for one video lives in its work folder (--work, default /home/claude/captions-work/<name> in claude.ai,
./captions-work/<name> elsewhere): words.json, transcript.txt, lines.txt (edit this), chin.json, plan.json,
check.png. Finished files go to /mnt/user-data/outputs in claude.ai, else next to the video (--out-dir)."""
import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import Video, fail, in_claude_ai, out_dir, read_json, safe_stem, say, utf8_console, work_dir  # noqa: E402


def _groups(args, work):
    from text import align, read_lines, spread_translation
    words_file = work / "words.json"
    if not words_file.exists():
        fail(f"no transcript yet for this video ({words_file}); run: captions.py transcribe VIDEO")
    words = read_json(words_file)["words"]
    src_lines = work / "lines.txt"
    if not src_lines.exists():
        fail(f"{src_lines} is missing; run transcribe again")
    source = align(read_lines(src_lines), words)
    if not args.translation:
        if args.lines and Path(args.lines).resolve() != src_lines.resolve():
            return align(read_lines(args.lines), words), None
        return source, None
    tfile = Path(args.lines) if args.lines else work / f"lines_{args.translation}.txt"
    if not tfile.exists():
        fail(f"translation file {tfile} not found: write one block per sentence block of lines.txt")
    try:
        return spread_translation(source, read_lines(tfile)), args.translation
    except ValueError as exc:
        fail(str(exc))


def cmd_setup(args):
    from setup_env import setup
    sys.exit(0 if setup(args.model, args.no_model) else 1)


def cmd_transcribe(args):
    from speech import transcribe
    work = work_dir(args.video, args.work)
    transcribe(args.video, work, args.lang, args.model, args.prompt, args.device, args.max_chars, args.force_lines)


def cmd_measure(args):
    from face import measure
    measure(args.video, work_dir(args.video, args.work), args.finder)


def _write_srt(video, groups, lang, dest, work):
    from plan import Geometry
    from text import build_cues, plain_text, read_lines, srt_text
    cues = build_cues(groups, Geometry(video).cpl, float(video.fps))  # the same cues as the bottom placement
    stem = safe_stem(video.path)
    srt = dest / (f"{stem}_subtitles_{lang}.srt" if lang else f"{stem}_subtitles.srt")
    srt.write_text(srt_text(cues), encoding="utf-8-sig", newline="")
    say(f"wrote {srt.name} ({len(cues)} subtitles)")
    if not lang:
        txt = dest / f"{stem}_transcript.txt"
        txt.write_text(plain_text(read_lines(work / "lines.txt")), encoding="utf-8")
        say(f"wrote {txt.name}")
    return srt


def cmd_srt(args):
    video = Video(args.video)
    work = work_dir(args.video, args.work)
    groups, lang = _groups(args, work)
    _write_srt(video, groups, lang, out_dir(args.video, args.out_dir), work)


def cmd_render(args):
    from draw import Painter
    from encode import duration_of, encode
    from plan import Geometry, bottom_cards, chin_cards, place_under_chin
    from qa import check
    from common import write_json
    started = time.time()
    video = Video(args.video)
    say(video.summary())
    work = work_dir(args.video, args.work)
    groups, lang = _groups(args, work)
    if not groups:
        fail("the lines file has no captions")
    geo = Geometry(video, args.style, args.size, args.shift, args.safe)
    say(geo.describe())
    karaoke = {"on": True, "off": False}.get(args.karaoke, args.mode == "chin" and not lang)
    mode, note, track = args.mode, None, None
    if mode == "chin":
        chin_file = work / "chin.json"
        if not chin_file.exists():
            from face import measure
            say("no chin track yet, measuring it now...")
            measure(args.video, work)
        track = read_json(chin_file)
        cards = chin_cards(groups, geo, video.duration, karaoke)
        note = place_under_chin(cards, track, geo)
        if note is None:
            say("no face in this video: using the bottom placement instead")
            mode = "bottom"
    if mode == "bottom":
        cards = bottom_cards(groups, geo, video.duration, float(video.fps), karaoke)
        note = f"bottom placement: cue bottoms at y {geo.safe_bottom + geo.shift} of {geo.H}"
    say(note)
    if not cards:
        fail("no captions fall inside the video's duration")
    max_mb = args.max_mb
    if max_mb == "auto":
        max_mb = 29.0 if in_claude_ai() else 0.0
    max_mb = float(max_mb)
    dest = out_dir(args.video, args.out_dir)
    suffix = args.suffix if args.suffix is not None else (
        "_captioned" + ("_bottom" if mode == "bottom" and args.mode == "bottom" else "") + (f"_{lang}" if lang else ""))
    out_path = dest / f"{safe_stem(video.path)}{suffix}.mp4"
    painter = Painter(cards, geo)
    write_json(work / "plan.json", {"mode": mode, "style": args.style, "lang": lang, "band": [painter.y0, painter.bh],
                                    "cards": [{k: v for k, v in c.items() if k not in ("rows",)} |
                                              {"text": " / ".join(" ".join(r["words"]) for r in c["rows"])}
                                              for c in cards]})
    say(f"{len(cards)} captions, band y {painter.y0}-{painter.y1}; rendering {out_path.name}...")
    size = encode(video, painter, out_path, work, glass=args.style == "glass", max_mb=max_mb, preset=args.preset,
                  crf=args.crf)
    if max_mb and size > max_mb:
        say(f"{size:.1f} MB is over {max_mb:g} MB, encoding again a little smaller...")
        size = encode(video, painter, out_path, work, glass=args.style == "glass", max_mb=max_mb * 0.85,
                      preset=args.preset, crf=args.crf)
    got = duration_of(out_path)
    if abs(got - video.duration) > 0.25:
        say(f"WARNING: output lasts {got:.2f} s, the source {video.duration:.2f} s")
    _write_srt(video, groups, lang, dest, work)
    report, problems = check(video, cards, track if mode == "chin" else None, geo, out_path, work / "check.png",
                             cps_limit=17 if (lang or read_json(work / "words.json")["language"]) == "tr" else 20)
    for line in report:
        say(line)
    for p in problems:
        say(f"PROBLEM: {p}")
    say(f"OUTPUT {out_path}")
    say(f"finished in {time.time() - started:.0f} s" + ("" if not problems else f" with {len(problems)} problems"))


def main():
    utf8_console()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("setup", help="check and install what is needed, download the speech model")
    p.add_argument("--model", default="large-v3-turbo")
    p.add_argument("--no-model", action="store_true", help="skip the speech model check")
    p.set_defaults(func=cmd_setup)

    def video_cmd(name, func, help_text):
        q = sub.add_parser(name, help=help_text)
        q.add_argument("video")
        q.add_argument("--work", help="work folder (default: captions-work/<video name>)")
        q.set_defaults(func=func)
        return q

    p = video_cmd("transcribe", cmd_transcribe, "speech to timed words, transcript.txt and lines.txt")
    p.add_argument("--lang", help="language code (tr, en, ...); detected when left out")
    p.add_argument("--model", default="large-v3-turbo", help="large-v3-turbo (default), large-v3, medium, small")
    p.add_argument("--prompt", help="names and terms to spell right, e.g. 'Bitcoin, Arkham, Claude'")
    p.add_argument("--device", default="auto", choices=["auto", "cpu", "cuda"])
    p.add_argument("--max-chars", type=int, default=24, help="length of the automatic caption lines")
    p.add_argument("--force-lines", action="store_true", help="overwrite an existing lines.txt")

    p = video_cmd("measure", cmd_measure, "track the speaker's chin (chin.json)")
    p.add_argument("--finder", default="auto", choices=["auto", "mediapipe", "yunet"])

    for name, func, text in (("render", cmd_render, "burn the captions in, write the SRT and the check sheet"),
                             ("srt", cmd_srt, "write only the SRT and the plain transcript")):
        p = video_cmd(name, func, text)
        p.add_argument("--lines", help="caption lines file (default: the work folder's lines.txt)")
        p.add_argument("--translation", metavar="LANG",
                       help="show a translation: lines_<LANG>.txt with one block per sentence of lines.txt")
        p.add_argument("--out-dir", help="where finished files go")
        if name == "render":
            p.add_argument("--mode", default="chin", choices=["chin", "bottom"])
            p.add_argument("--style", default="glass", choices=["glass", "classic"])
            p.add_argument("--karaoke", default="auto", choices=["auto", "on", "off"])
            p.add_argument("--size", type=float, default=1.0, help="text size factor")
            p.add_argument("--shift", type=int, default=0, help="move the captions down (+) or up (-) by pixels")
            p.add_argument("--safe", default="post", choices=["post", "ads"],
                           help="portrait safe area: regular posts (bottom 21%% free) or ads (bottom 35%% free)")
            p.add_argument("--max-mb", default="auto", help="cap the file size (auto: 29 in claude.ai, else none)")
            p.add_argument("--suffix", help="output name suffix (default _captioned[_bottom][_LANG])")
            p.add_argument("--preset", default="medium", help="x264 preset: faster encodes with fast/veryfast")
            p.add_argument("--crf", type=int, default=18)
    args = ap.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
