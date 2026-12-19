"""Burns the caption band into the video with ffmpeg: the source is decoded once and encoded once, the band comes
in through a pipe, and the sound is copied as it is (re-encoded to AAC only when MP4 can't hold its codec).

Glass: the band's alpha, scaled so the pill's 0.6 becomes 1, masks a blurred, dimmed and desaturated copy of the
picture under the band; the band goes on top of that.

A long video is rendered in parts of PART_S seconds kept in the work folder (parts/), joined without re-encoding,
with the sound copied from the source in one piece. A render stopped by --budget or by a time limit carries on from
its last finished part; parts made with other captions or settings are thrown away."""
import hashlib
import math
import subprocess
import time
from pathlib import Path

from common import MP4_AUDIO, ffmpeg, ffprobe, say

GLASS_BLUR, GLASS_DIM, GLASS_SAT = 14, 0.45, 0.5
# HDR to SDR: HDR reference white (203 nits, ITU-R BT.2408) becomes SDR white and mobius rolls off only what is
# brighter. On PQ and HLG test clips made from an SDR video this came back within 7/255 of the original on average;
# hable at 100 nits, the usual recipe, came back 23-48/255 off and darker.
TONEMAP = ("zscale=t=linear:npl=203,format=gbrpf32le,zscale=p=bt709,tonemap=tonemap=mobius:desat=0,"
           "zscale=t=bt709:m=bt709:r=tv")


def _matrix(video):
    """The source's colour matrix: the band must be converted with the same one."""
    if video.hdr:
        return "bt709", ["-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709"]
    cs = video.color_space
    if cs in ("bt470bg", "smpte170m") or (not cs or cs == "unknown") and video.h < 720 and video.w < 1280:
        return "bt601", ["-colorspace", "smpte170m", "-color_primaries", video.color_primaries or "smpte170m",
                         "-color_trc", video.color_transfer or "smpte170m"]
    return "bt709", ["-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709"]


PART_S = 60  # seconds of video in one part of a long render
MIN_BPP = 0.03  # bits per pixel and frame below which a smaller picture looks better than a starved one


def video_budget(video, max_mb, seconds=None):
    """Video bitrate (kb/s) that keeps the file under max_mb, and the output size that bitrate can carry well:
    the full frame, or 720p/540p when the full frame would get under MIN_BPP. (kbps, (w, h), note)"""
    seconds = seconds or video.duration
    audio_kbps = (video.audio_kbps if video.audio_codec in MP4_AUDIO else 256) if video.has_audio else 0
    total_kbps = max_mb * 8000 / max(1.0, seconds)
    v_kbps = int((total_kbps - audio_kbps) * 0.93 - 24)
    w, h = video.w, video.h
    fps = float(video.fps) or 30.0
    note = None
    for short in (720, 540):
        if v_kbps * 1000 / (w * h * fps) >= MIN_BPP or min(w, h) <= short:
            break
        f = short / min(video.w, video.h)
        w, h = int(round(video.w * f / 2)) * 2, int(round(video.h * f / 2)) * 2
        note = f"{w}x{h}"
    return v_kbps, (w, h), note


def filtergraph(video, painter, glass, k, size=None):
    pre = []
    if video.sar != 1:
        pre.append(f"scale={video.w}:{video.h},setsar=1")
    if video.hdr:
        pre.append(TONEMAP)
    pre.append("scale=out_range=tv,format=yuv420p")
    matrix, _ = _matrix(video)
    y0, bh, W = painter.y0, painter.bh, video.w
    band = f"[1:v]scale=out_color_matrix={matrix}:out_range=tv,format=yuva444p"
    post = f"scale={size[0]}:{size[1]}:flags=lanczos," if size and size != (video.w, video.h) else ""
    if not glass:
        return (f"[0:v]{','.join(pre)}[c0];{band}[cA];"
                f"[c0][cA]overlay=0:{y0}:eof_action=pass,{post}format=yuv420p[vout]")
    sigma = max(2.0, GLASS_BLUR * k)
    return (f"[0:v]{','.join(pre)}[c0];{band},split[cA][cB];"
            f"[cB]alphaextract,format=gray,lut=c0='min(255,val*{1 / 0.6:.4f})'[cM];"
            f"[c0]split[cS][cT];[cT]crop={W}:{bh}:0:{y0},gblur=sigma={sigma:.1f},"
            f"lutyuv=y='16+(val-16)*{GLASS_DIM}':u='128+(val-128)*{GLASS_SAT}':v='128+(val-128)*{GLASS_SAT}'[cBl];"
            f"[cBl][cM]alphamerge[cG];"
            f"[cS][cG]overlay=0:{y0}:eof_action=pass[cO];"
            f"[cO][cA]overlay=0:{y0}:eof_action=pass,{post}format=yuv420p[vout]")


def _audio_args(video):
    if not video.has_audio:
        return []
    return ["-c:a", "copy"] if video.audio_codec in MP4_AUDIO else ["-c:a", "aac", "-b:a", "256k"]


def _rate(video, max_mb, seconds):
    """-maxrate/-bufsize for a size cap, and the output size that bitrate can carry."""
    if not max_mb or max_mb <= 0:
        return [], None
    v_kbps, size, note = video_budget(video, max_mb, seconds)
    if note:
        say(f"to stay under {max_mb:g} MB the picture goes out at {note}: sharper than a full-size picture "
            f"with too few bits ({v_kbps} kb/s)")
    if v_kbps < 300:
        say(f"warning: {max_mb:g} MB for {seconds:.0f} s leaves only {v_kbps} kb/s for the picture")
        v_kbps = max(v_kbps, 150)
    return ["-maxrate", f"{v_kbps}k", "-bufsize", f"{2 * v_kbps}k"], size


def _pipe(cmd, painter, times, work, progress=None):
    """Runs ffmpeg with the band's frames for `times` on its stdin. Returns ffmpeg's exit code."""
    log = open(work / "ffmpeg.log", "w", encoding="utf-8", errors="replace")
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=log)
    try:
        for t in times:
            proc.stdin.write(painter.frame(t))
            if progress:
                progress(t)
    except (BrokenPipeError, OSError):
        pass  # ffmpeg stops reading once the picture has ended
    try:
        proc.stdin.close()
    except OSError:
        pass
    proc.wait()
    log.close()
    return proc.returncode


def _failed(code, work):
    err = (work / "ffmpeg.log").read_text(encoding="utf-8", errors="replace")[-1500:]
    raise SystemExit(f"ERROR: ffmpeg failed ({code}):\n{err}")


def _band_input(video, painter, offset):
    return ["-itsoffset", f"{offset:.6f}", "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{video.w}x{painter.bh}",
            "-framerate", f"{video.fps.numerator}/{video.fps.denominator}", "-i", "pipe:0"]


def _x264(preset, crf, rate, tags):
    return ["-c:v", "libx264", "-preset", preset, "-crf", str(crf), *rate, "-pix_fmt", "yuv420p", "-profile:v", "high",
            "-color_range", "tv", *tags]


def encode(video, painter, out_path, work, glass=True, max_mb=0.0, preset="medium", crf=18, start=0.0, end=None,
           parts=False, budget=0.0):
    """Burns the band in. start/end (seconds) render only that part, for a quick preview. parts=True renders a long
    video in pieces of PART_S seconds kept in the work folder, so a stopped render carries on where it stopped."""
    end = video.duration if end is None else min(end, video.duration)
    part = start > 0 or end < video.duration
    if parts and not part:
        return _encode_parts(video, painter, out_path, work, glass, max_mb, preset, crf, budget)
    fps = float(video.fps)
    seconds = max(0.1, end - start)
    n_frames = int(math.ceil((seconds - (0 if part else video.video_t0)) * fps)) + 2
    _, tags = _matrix(video)
    audio = ["-map", "0:a:0", *_audio_args(video)] if video.has_audio else []
    rate, size = _rate(video, max_mb, seconds)
    out_path = Path(out_path)
    tmp = out_path.with_name(out_path.stem + ".part.mp4")
    seek = ["-ss", f"{start:.3f}", "-t", f"{seconds:.3f}"] if part else []
    cmd = [ffmpeg(), "-hide_banner", "-loglevel", "error", "-y", "-nostdin", *seek, "-i", str(video.path),
           *_band_input(video, painter, 0 if part else video.video_t0),
           "-filter_complex", filtergraph(video, painter, glass, painter.k, size), "-map", "[vout]", *audio,
           *_x264(preset, crf, rate, tags), "-fps_mode", "passthrough", "-movflags", "+faststart", str(tmp)]
    started, shown = time.time(), [0.0]
    t_first = start if part else video.video_t0

    def progress(t):
        if t - shown[0] >= 15:
            shown[0] = t
            say(f"  rendered {t:.0f}/{end:.0f} s ({time.time() - started:.0f} s so far)")

    code = _pipe(cmd, painter, (t_first + n / fps for n in range(n_frames)), work, progress)
    if code != 0 or not tmp.exists():
        _failed(code, work)
    tmp.replace(out_path)
    took = time.time() - started
    size = out_path.stat().st_size / 1e6
    say(f"wrote {out_path.name}: {size:.1f} MB in {took:.0f} s ({seconds / max(took, 1e-6):.2f}x real time)")
    return size


def _fingerprint(video, painter, glass, max_mb, preset, crf):
    """What the parts depend on: the source, the plan and the encoder settings."""
    h = hashlib.sha1()
    h.update(f"{video.path}|{video.size_mb}|{glass}|{max_mb}|{preset}|{crf}|{painter.y0}|{painter.bh}".encode())
    for c in painter.cards:
        h.update(repr((c["in"], c["out"], c.get("top"), c.get("cx"), [r["words"] for r in c["rows"]])).encode())
    return h.hexdigest()[:16]


def _encode_parts(video, painter, out_path, work, glass, max_mb, preset, crf, budget):
    started = time.time()
    fps = video.fps
    per = max(1, int(round(PART_S * fps)))
    total = max(1, int(math.ceil((video.duration - video.video_t0) * fps)))
    count = int(math.ceil(total / per))
    _, tags = _matrix(video)
    rate, size = _rate(video, max_mb, video.duration)
    folder = work / "parts"
    key = _fingerprint(video, painter, glass, max_mb, preset, crf)
    key_file = folder / "key.txt"
    if folder.is_dir() and (not key_file.exists() or key_file.read_text(encoding="utf-8").strip() != key):
        for old in folder.glob("*.mp4"):
            old.unlink()
    folder.mkdir(parents=True, exist_ok=True)
    key_file.write_text(key, encoding="utf-8")
    done = [i for i in range(count) if (folder / f"part_{i:04d}.mp4").exists()]
    if done:
        say(f"carrying on: {len(done)} of {count} parts were already rendered")
    graph = filtergraph(video, painter, glass, painter.k, size)
    rendered, work_s = 0, 0.0
    for i in range(count):
        name = folder / f"part_{i:04d}.mp4"
        if name.exists():
            continue
        frames = min(per, total - i * per)
        t0 = float(i * per / fps)
        if budget and rendered and time.time() - started + work_s / rendered > budget:
            left = count - i
            say(f"NOT FINISHED: {count - left} of {count} parts rendered within the {budget:.0f} s budget "
                f"(kept in {folder}). Run the same command again to carry on.")
            raise SystemExit(3)
        tmp = folder / f"part_{i:04d}.tmp.mp4"
        cmd = [ffmpeg(), "-hide_banner", "-loglevel", "error", "-y", "-nostdin", "-ss", f"{video.video_t0 + t0:.6f}",
               "-i", str(video.path), *_band_input(video, painter, 0),
               "-filter_complex", graph, "-map", "[vout]", "-an", "-frames:v", str(frames),
               *_x264(preset, crf, rate, tags), "-fps_mode", "cfr", "-r", f"{fps.numerator}/{fps.denominator}",
               str(tmp)]
        t_start = time.time()
        code = _pipe(cmd, painter, (video.video_t0 + t0 + n / float(fps) for n in range(frames + 2)), work)
        if code != 0 or not tmp.exists():
            _failed(code, work)
        tmp.replace(name)
        rendered += 1
        work_s += time.time() - t_start
        speed = rendered * PART_S / max(work_s, 1e-6)
        say(f"  part {i + 1}/{count} ({min(video.duration, t0 + frames / float(fps)):.0f}/{video.duration:.0f} s), "
            f"{speed:.1f}x real time")
    listing = folder / "parts.txt"
    listing.write_text("".join(f"file 'part_{i:04d}.mp4'\n" for i in range(count)), encoding="utf-8")
    out_path = Path(out_path)
    tmp = out_path.with_name(out_path.stem + ".part.mp4")
    audio = ["-map", "1:a:0", *_audio_args(video)] if video.has_audio else []
    cmd = [ffmpeg(), "-hide_banner", "-loglevel", "error", "-y", "-nostdin", "-itsoffset", f"{video.video_t0:.6f}",
           "-f", "concat", "-safe", "0", "-i", str(listing), "-i", str(video.path), "-map", "0:v:0", *audio,
           "-c:v", "copy", "-movflags", "+faststart", str(tmp)]
    run = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if run.returncode or not tmp.exists():
        raise SystemExit(f"ERROR: joining the parts failed: {run.stderr.strip()[-800:]}")
    tmp.replace(out_path)
    for f in folder.glob("part_*.mp4"):
        f.unlink()
    size = out_path.stat().st_size / 1e6
    say(f"wrote {out_path.name}: {size:.1f} MB from {count} parts")
    return size


def duration_of(path):
    run = subprocess.run([ffprobe(), "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                         capture_output=True, text=True)
    try:
        return float(run.stdout.strip())
    except ValueError:
        return 0.0
