"""Looks at a video before anything else and says what kind it is and how to caption it: a short talking head
(captions under the chin), a long video, a video without a face or with several people (subtitles at the bottom),
plus how long the work will take and whether the result fits claude.ai's 30 MB download limit.

It reads the file's properties and looks for faces in 12-40 frames spread over the video, so it takes seconds even
for an hour-long file. It also draws scan.png, 12 or 20 frames from across the video with the lines the bottom and
top subtitles sit on, for Claude to look at: text already on screen (burned-in captions, lower thirds, tickers,
charts) decides the placement as much as the face does."""
import subprocess
import time

import numpy as np

from common import Video, ffmpeg, in_claude_ai, say, short_clock, write_json

LONG = 180  # seconds: above this a video gets bottom subtitles by default (Shorts/Reels/TikTok clips are shorter)
CLAUDE_AI_MB = 29.0


def _frame(video, t, w, h):
    run = subprocess.run([ffmpeg(), "-v", "error", "-nostdin", "-ss", f"{t:.3f}", "-i", str(video.path),
                          "-frames:v", "1", "-vf", f"scale={w}:{h}:flags=area,setsar=1", "-f", "rawvideo",
                          "-pix_fmt", "rgb24", "-"], capture_output=True)
    if len(run.stdout) < w * h * 3:
        return None
    return np.frombuffer(run.stdout[:w * h * 3], np.uint8).reshape(h, w, 3)


def faces(video, samples):
    """Face statistics over `samples` frames: share with a face, share with two or more, and the main face's
    median height, jaw line and centre as shares of the frame."""
    from face import make_finder
    s = min(1.0, 640 / max(video.w, video.h))
    w, h = max(2, int(video.w * s) // 2 * 2), max(2, int(video.h * s) // 2 * 2)
    finder, errors = make_finder((w, h))
    if finder is None:
        return {"error": "; ".join(errors)}
    found, multi, heights, chins, centres = 0, 0, [], [], []
    n = 0
    for i in range(samples):
        t = video.duration * (i + 0.5) / samples
        rgb = _frame(video, t, w, h)
        if rgb is None:
            continue
        n += 1
        got = finder.find(rgb, getattr(finder, "first_ms", 0) + int(t * 1000) + i)
        if got:
            found += 1
            multi += len(got) >= 2
            chin, top, x0, x1 = max(got, key=lambda q: q[3] - q[2])
            heights.append(chin - top)
            chins.append(chin)
            centres.append((x0 + x1) / 2)
    finder.close()
    if not n:
        return {"error": "no frame could be read"}
    med = (lambda v: round(float(np.median(v)), 3) if v else None)
    return {"samples": n, "face": round(found / n, 3), "multi": round(multi / n, 3), "height": med(heights),
            "chin": med(chins), "centre": med(centres), "finder": finder.name}


def sheet(video, path, safe="post"):
    """Frames from across the video on one sheet, each with its time, the line bottom subtitles stand on (yellow)
    and the line top subtitles hang from (cyan)."""
    from PIL import Image, ImageDraw, ImageFont
    from common import FONTS
    from plan import safe_area
    count = 12 if video.duration <= LONG else 20
    cols = 4 if video.portrait or count == 20 else 3
    tile_w = 300 if video.portrait else 420
    tile_h = max(2, round(tile_w * video.h / video.w / 2) * 2)
    rows = (count + cols - 1) // cols
    font = ImageFont.truetype(str(FONTS / "Inter-SemiBold.ttf"), 18)
    head = 34
    out = Image.new("RGB", (cols * tile_w + (cols - 1) * 6, head + rows * (tile_h + 6)), (24, 24, 28))
    d = ImageDraw.Draw(out)
    d.text((8, 7), "yellow: bottom of the subtitles at the bottom   cyan: top of the subtitles at the top",
           font=font, fill=(230, 230, 230))
    top, bottom, _ = safe_area(video.w, video.h, safe)
    for i in range(count):
        t = video.duration * (i + 0.5) / count
        rgb = _frame(video, t, tile_w, tile_h)
        tile = Image.fromarray(rgb) if rgb is not None else Image.new("RGB", (tile_w, tile_h), (60, 60, 60))
        td = ImageDraw.Draw(tile)
        for y, colour in ((bottom, (255, 210, 0)), (top, (0, 200, 255))):
            yy = round(y * tile_h / video.h)
            td.line([(0, yy), (tile_w, yy)], fill=colour, width=2)
        label = short_clock(t)
        td.rectangle([0, 0, td.textlength(label, font=font) + 10, 24], fill=(0, 0, 0))
        td.text((5, 2), label, font=font, fill=(255, 255, 255))
        out.paste(tile, ((i % cols) * (tile_w + 6), head + (i // cols) * (tile_h + 6)))
    out.save(path)
    return path


def _span(seconds):
    return f"{seconds:.0f} s" if seconds < 90 else f"{seconds / 60:.0f} min"


def estimate(video, mode):
    """Rough seconds on the claude.ai sandbox's 4 cores, measured on a copy of it: speech runs 2.4x real time up to
    3 minutes (window after window) and about 5.2x beyond (batched, group by group); the chin track and the render
    as measured on test clips."""
    d = video.duration
    transcribe = 20 + d / 2.4 if d <= LONG else 30 + d / 5.2
    measure = 0.25 * video.duration if mode == "chin" else 0
    pixels = video.w * video.h / (1080 * 1920)
    render = video.duration * (1.2 if float(video.fps) > 40 else 0.75) * max(0.35, pixels)
    return transcribe, measure, render


def scan(video_path, work):
    started = time.time()
    v = Video(video_path, need_video=False)
    say(v.summary())
    info = {"video": str(v.path), "duration": v.duration, "w": v.w, "h": v.h, "fps": float(v.fps),
            "has_video": v.has_video, "has_audio": v.has_audio, "size_mb": round(v.size_mb, 1)}
    reasons = []
    if not v.has_audio:
        reasons.append("no sound track: there is nothing to transcribe")
    if v.has_video:
        f = faces(v, int(min(40, max(12, v.duration / 4))))
        info["faces"] = f
        if "error" in f:
            say(f"faces: not checked ({f['error']})")
        else:
            say(f"faces: in {f['face']:.0%} of {f['samples']} frames" +
                (f", two or more people in {f['multi']:.0%}" if f["multi"] >= 0.1 else "") +
                (f"; the face is {f['height']:.0%} of the frame height, jaw at {f['chin']:.0%} from the top"
                 if f["height"] else ""))
    long = v.duration > LONG
    f = info.get("faces") or {}
    if not v.has_video:
        kind, mode, style = "sound only", "srt", "classic"
        reasons.append("a sound file: subtitles (SRT/VTT) and the transcript, no burned-in video")
    elif long:
        kind, mode, style = "long video", "bottom", "classic"
        reasons.append(f"{short_clock(v.duration)} long: normal subtitles at the bottom read best over a long video")
    elif "error" in f:
        kind, mode, style = "unknown", "chin", "glass"
    elif f.get("face", 0) < 0.3:
        kind, mode, style = "no face", "bottom", "classic"
        reasons.append("no face in most of it (screen recording, b-roll): subtitles at the bottom")
    elif f.get("multi", 0) > 0.5:
        kind, mode, style = "several people", "bottom", "classic"
        reasons.append("two or more people in most of it (podcast, interview): subtitles at the bottom")
    else:
        kind, mode, style = "talking head", "chin", "glass"
        if f.get("chin") and f["chin"] > 0.8:
            reasons.append("the face is low in the frame: some lines may go above the head or to the bottom")
    info.update(kind=kind, mode=mode, style=style, long=long)
    karaoke = "on" if mode == "chin" else "off"
    say(f"kind: {kind}" + (f" ({'; '.join(reasons)})" if reasons else ""))
    if mode != "srt":
        say(f"recommended: --mode {mode} --style {style} (word highlighting {karaoke}); any style can be asked for")
        tr, me, re = estimate(v, mode)
        say(f"time on claude.ai (4 cores): transcribe ~{_span(tr)}" + (f", chin track ~{_span(me)}" if me else "") +
            f", render ~{_span(re)}")
        if in_claude_ai() or v.duration > 60:
            from encode import video_budget
            kbps, size, note = video_budget(v, CLAUDE_AI_MB)
            fits = v.size_mb <= CLAUDE_AI_MB
            info["claude_ai"] = {"kbps": kbps, "size": list(size), "smaller": note}
            if note:
                say(f"claude.ai download limit: to stay under {CLAUDE_AI_MB:g} MB the captioned video goes out at "
                    f"{note} ({kbps} kb/s). For full quality: the SRT into the editor, or Claude Code on a computer")
            elif not fits:
                say(f"claude.ai download limit: the captioned video is re-encoded to stay under {CLAUDE_AI_MB:g} MB")
    else:
        tr, _, _ = estimate(v, "srt")
        say(f"time on claude.ai (4 cores): transcribe ~{_span(tr)}")
    if v.has_video:
        frames = sheet(v, work / "scan.png")
        info["sheet"] = str(frames)
        say(f"frames: {frames} (look at it: text, a lower third or a logo already at the bottom means the top or "
            "the middle, at least for that stretch)")
    write_json(work / "scan.json", info)
    say(f"SCAN kind={kind.replace(' ', '-')} mode={mode} style={style} ({time.time() - started:.0f} s)")
    return info
