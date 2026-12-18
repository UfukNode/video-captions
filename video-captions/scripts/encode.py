"""Burns the caption band into the video with ffmpeg: the source is decoded once and encoded once, the band comes
in through a pipe, and the sound is copied as it is (re-encoded to AAC only when MP4 can't hold its codec).

Glass: the band's alpha, scaled so the pill's 0.6 becomes 1, masks a blurred, dimmed and desaturated copy of the
picture under the band; the band goes on top of that."""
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


def filtergraph(video, painter, glass, k):
    pre = []
    if video.sar != 1:
        pre.append(f"scale={video.w}:{video.h},setsar=1")
    if video.hdr:
        pre.append(TONEMAP)
    pre.append("scale=out_range=tv,format=yuv420p")
    matrix, _ = _matrix(video)
    y0, bh, W = painter.y0, painter.bh, video.w
    band = f"[1:v]scale=out_color_matrix={matrix}:out_range=tv,format=yuva444p"
    if not glass:
        return (f"[0:v]{','.join(pre)}[c0];{band}[cA];"
                f"[c0][cA]overlay=0:{y0}:eof_action=pass,format=yuv420p[vout]")
    sigma = max(2.0, GLASS_BLUR * k)
    return (f"[0:v]{','.join(pre)}[c0];{band},split[cA][cB];"
            f"[cB]alphaextract,format=gray,lut=c0='min(255,val*{1 / 0.6:.4f})'[cM];"
            f"[c0]split[cS][cT];[cT]crop={W}:{bh}:0:{y0},gblur=sigma={sigma:.1f},"
            f"lutyuv=y='16+(val-16)*{GLASS_DIM}':u='128+(val-128)*{GLASS_SAT}':v='128+(val-128)*{GLASS_SAT}'[cBl];"
            f"[cBl][cM]alphamerge[cG];"
            f"[cS][cG]overlay=0:{y0}:eof_action=pass[cO];"
            f"[cO][cA]overlay=0:{y0}:eof_action=pass,format=yuv420p[vout]")


def encode(video, painter, out_path, work, glass=True, max_mb=0.0, preset="medium", crf=18):
    fps = float(video.fps)
    n_frames = int(math.ceil((video.duration - video.video_t0) * fps)) + 2
    _, tags = _matrix(video)
    audio = []
    if video.has_audio:
        audio = ["-map", "0:a:0", "-c:a", "copy"] if video.audio_codec in MP4_AUDIO else \
            ["-map", "0:a:0", "-c:a", "aac", "-b:a", "256k"]
    rate = []
    if max_mb and max_mb > 0:
        audio_kbps = video.audio_kbps if video.audio_codec in MP4_AUDIO else 256
        total_kbps = max_mb * 8000 / max(1.0, video.duration)
        v_kbps = int((total_kbps - audio_kbps) * 0.93 - 24)
        if v_kbps < 300:
            say(f"warning: {max_mb:g} MB for {video.duration:.0f} s leaves only {v_kbps} kb/s for the picture")
            v_kbps = max(v_kbps, 150)
        rate = ["-maxrate", f"{v_kbps}k", "-bufsize", f"{2 * v_kbps}k"]
    out_path = Path(out_path)
    tmp = out_path.with_name(out_path.stem + ".part.mp4")
    cmd = [ffmpeg(), "-hide_banner", "-loglevel", "error", "-y", "-nostdin",
           "-i", str(video.path),
           "-itsoffset", f"{video.video_t0:.6f}", "-f", "rawvideo", "-pix_fmt", "rgba",
           "-s", f"{video.w}x{painter.bh}", "-framerate", f"{video.fps.numerator}/{video.fps.denominator}",
           "-i", "pipe:0",
           "-filter_complex", filtergraph(video, painter, glass, painter.k), "-map", "[vout]", *audio,
           "-c:v", "libx264", "-preset", preset, "-crf", str(crf), *rate, "-pix_fmt", "yuv420p",
           "-profile:v", "high", "-color_range", "tv", *tags, "-fps_mode", "passthrough",
           "-movflags", "+faststart", str(tmp)]
    log = open(work / "ffmpeg.log", "w", encoding="utf-8", errors="replace")
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=log)
    started, last = time.time(), 0.0
    try:
        for n in range(n_frames):
            t = video.video_t0 + n / fps
            proc.stdin.write(painter.frame(t))
            if t - last >= 15:
                last = t
                say(f"  rendered {t:.0f}/{video.duration:.0f} s ({time.time() - started:.0f} s so far)")
    except (BrokenPipeError, OSError):
        pass  # ffmpeg stops reading once the picture has ended
    try:
        proc.stdin.close()
    except OSError:
        pass
    proc.wait()
    log.close()
    if proc.returncode != 0 or not tmp.exists():
        err = (work / "ffmpeg.log").read_text(encoding="utf-8", errors="replace")[-1500:]
        raise SystemExit(f"ERROR: ffmpeg failed ({proc.returncode}):\n{err}")
    tmp.replace(out_path)
    took = time.time() - started
    size = out_path.stat().st_size / 1e6
    say(f"wrote {out_path.name}: {size:.1f} MB in {took:.0f} s ({video.duration / max(took, 1e-6):.2f}x real time)")
    return size


def duration_of(path):
    run = subprocess.run([ffprobe(), "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                         capture_output=True, text=True)
    try:
        return float(run.stdout.strip())
    except ValueError:
        return 0.0
