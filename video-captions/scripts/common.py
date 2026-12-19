"""Shared pieces of the video-captions scripts: finding tools, reading a video's properties, the work folder and
the output folder. Works in the claude.ai sandbox (/mnt/user-data), in Cowork and in Claude Code, and is written to
work in ChatGPT's sandbox (/mnt/data) too."""
import contextlib
import json
import os
import re
import shutil
import subprocess
import sys
import sysconfig
from fractions import Fraction
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
FONTS = SKILL / "assets" / "fonts"
MODELS = SKILL / "assets" / "models"
CLAUDE_AI_UPLOADS = Path("/mnt/user-data/uploads")
CLAUDE_AI_OUT = Path("/mnt/user-data/outputs")
CLAUDE_AI_HOME = Path("/home/claude")
CHATGPT_DATA = Path("/mnt/data")
MP4_AUDIO = {"aac", "mp3", "alac", "ac3", "eac3"}  # copied as they are; anything else becomes AAC


def say(*parts):
    print(*parts, flush=True)


def fail(msg):
    print(f"ERROR: {msg}", file=sys.stderr, flush=True)
    sys.exit(1)


def utf8_console():
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


def in_claude_ai():
    return CLAUDE_AI_OUT.parent.is_dir()


def host():
    """Where the scripts run, for advice in messages: claude.ai, chatgpt (a sandbox with /mnt/data, ChatGPT's file
    folder) or local. VIDEO_CAPTIONS_HOST overrides the guess."""
    if os.environ.get("VIDEO_CAPTIONS_HOST"):
        return os.environ["VIDEO_CAPTIONS_HOST"]
    if in_claude_ai():
        return "claude.ai"
    if CHATGPT_DATA.is_dir() and sys.platform.startswith("linux"):
        return "chatgpt"
    return "local"


def find_tool(name):
    """ffmpeg/ffprobe on PATH, else the Windows winget build (Gyan), else None."""
    path = shutil.which(name)
    if path:
        return path
    if os.name == "nt":
        import glob
        pattern = os.path.expandvars(
            rf"%LOCALAPPDATA%\Microsoft\WinGet\Packages\Gyan.FFmpeg_*\ffmpeg-*-full_build\bin\{name}.exe")
        found = sorted(glob.glob(pattern), reverse=True)
        if found:
            return found[0]
    return None


def ffmpeg():
    return find_tool("ffmpeg") or fail("ffmpeg not found. Run: python3 scripts/captions.py setup")


def ffprobe():
    return find_tool("ffprobe") or fail("ffprobe not found. Run: python3 scripts/captions.py setup")


@contextlib.contextmanager
def quiet_stderr():
    """Silence native log spam (MediaPipe/TFLite write to file descriptor 2) for the duration."""
    try:
        fd = sys.stderr.fileno()
    except (AttributeError, OSError, ValueError):
        yield
        return
    sys.stderr.flush()
    saved = os.dup(fd)
    with open(os.devnull, "w") as null:
        os.dup2(null.fileno(), fd)
        try:
            yield
        finally:
            sys.stderr.flush()
            os.dup2(saved, fd)
            os.close(saved)


def cpu_count():
    """Cores this process may use (a container's CPU set, not the host's count)."""
    try:
        return max(1, len(os.sched_getaffinity(0)))
    except (AttributeError, OSError):
        return max(1, os.cpu_count() or 4)


def in_venv():
    return sys.prefix != getattr(sys, "base_prefix", sys.prefix)


def pip_install(packages):
    """pip install into the running Python. The claude.ai sandbox's system Python is 'externally managed', so it
    needs --break-system-packages there; a venv doesn't."""
    cmd = [sys.executable, "-m", "pip", "install", "--quiet", "--disable-pip-version-check", *packages]
    marker = Path(sysconfig.get_paths()["stdlib"]) / "EXTERNALLY-MANAGED"
    if marker.exists() and not in_venv():
        cmd.insert(4, "--break-system-packages")
    run = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return run.returncode == 0, (run.stderr or run.stdout)[-1200:]


def _fraction(text):
    try:
        num, den = (int(x) for x in str(text).split("/"))
        return Fraction(num, den) if den else Fraction(0)
    except (ValueError, ZeroDivisionError):
        return Fraction(0)


def _float(value, default=0.0):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


class Video:
    """What the scripts need to know about a video, in display orientation (rotation and pixel aspect applied).
    With need_video=False a sound file (mp3, m4a, wav) is accepted too, as a 1920x1080 frame with no picture:
    enough to transcribe it and write subtitles for a long video whose picture is too big to upload."""

    def __init__(self, path, need_video=True):
        self.path = Path(path).resolve()
        if not self.path.is_file():
            fail(f"video not found: {self.path}")
        run = subprocess.run([ffprobe(), "-v", "error", "-print_format", "json", "-show_format", "-show_streams",
                              str(self.path)], capture_output=True, text=True, encoding="utf-8", errors="replace")
        if run.returncode:
            fail(f"cannot read {self.path.name}: {run.stderr.strip()[:300]}")
        data = json.loads(run.stdout)
        streams = data.get("streams", [])
        v = next((s for s in streams if s.get("codec_type") == "video"
                  and not (s.get("disposition") or {}).get("attached_pic")), None)
        a = next((s for s in streams if s.get("codec_type") == "audio"), None)
        self.has_video = v is not None
        if v is None:
            if need_video or a is None:
                fail(f"{self.path.name} has no video stream" + ("" if a is None else
                     " (it is a sound file: transcribe and srt work on it, render needs the video)"))
            v = {"width": 1920, "height": 1080, "avg_frame_rate": "30/1", "r_frame_rate": "30/1",
                 "start_time": a.get("start_time"), "codec_name": "none", "pix_fmt": "none"}
        fmt = data.get("format", {})
        self.coded_w, self.coded_h = int(v["width"]), int(v["height"])
        rot = 0
        for side in v.get("side_data_list") or []:
            if "rotation" in side:
                rot = int(round(_float(side["rotation"])))
        if not rot and "rotate" in (v.get("tags") or {}):
            rot = int(_float(v["tags"]["rotate"]))
        self.rotation = rot % 360
        sar = _fraction(str(v.get("sample_aspect_ratio", "1:1")).replace(":", "/"))
        self.sar = sar if sar > 0 else Fraction(1)
        w, h = self.coded_w, self.coded_h
        if self.sar != 1:  # anamorphic: the scripts work on square pixels
            w = int(round(w * self.sar / 2)) * 2
        if self.rotation in (90, 270):
            w, h = h, w
        self.w, self.h = w, h
        avg, rfr = _fraction(v.get("avg_frame_rate")), _fraction(v.get("r_frame_rate"))
        fps = avg if 0 < avg <= 240 else rfr
        self.fps = fps if 0 < fps <= 240 else Fraction(30)
        self.vfr = avg > 0 and rfr > 0 and abs(float(avg) - float(rfr)) > 0.5
        self.duration = _float(fmt.get("duration")) or _float(v.get("duration"))
        if self.duration <= 0:
            fail(f"{self.path.name}: unknown duration")
        t0 = _float(fmt.get("start_time"))
        # ffmpeg shifts every stream by the file's start; these are the streams' starts on that shifted clock
        self.video_t0 = _float(v.get("start_time"), t0) - t0
        self.audio_t0 = (_float(a.get("start_time"), t0) - t0) if a else 0.0
        self.codec = v.get("codec_name", "?")
        self.pix_fmt = v.get("pix_fmt", "?")
        self.color_space = v.get("color_space", "")
        self.color_transfer = v.get("color_transfer", "")
        self.color_primaries = v.get("color_primaries", "")
        self.color_range = v.get("color_range", "")
        self.hdr = self.color_transfer in ("smpte2084", "arib-std-b67")
        self.has_audio = a is not None
        self.audio_codec = a.get("codec_name", "") if a else ""
        self.audio_kbps = _float((a or {}).get("bit_rate"), 192000) / 1000
        self.size_mb = self.path.stat().st_size / 1e6

    @property
    def portrait(self):
        return self.h > self.w * 1.2

    @property
    def wide(self):
        return self.w > self.h * 1.5

    def summary(self):
        if not self.has_video:
            return (f"{self.path.name}: sound only, {self.duration:.1f} s, audio {self.audio_codec}, "
                    f"{self.size_mb:.1f} MB")
        kind = "portrait" if self.portrait else ("wide" if self.wide else "square-ish")
        extra = []
        if self.rotation:
            extra.append(f"rotated {self.rotation}")
        if self.sar != 1:
            extra.append(f"anamorphic sar {self.sar}")
        if self.vfr:
            extra.append("variable frame rate")
        if self.hdr:
            extra.append(f"HDR ({self.color_transfer}), will be tone-mapped to SDR")
        audio = f"audio {self.audio_codec}" if self.has_audio else "NO AUDIO"
        return (f"{self.path.name}: {self.w}x{self.h} {kind}, {float(self.fps):.3g} fps, {self.duration:.1f} s, "
                f"{self.codec}/{self.pix_fmt}, {audio}, {self.size_mb:.1f} MB" + (f" ({', '.join(extra)})" if extra else ""))


def safe_stem(path):
    stem = re.sub(r"[^\w\-]+", "_", Path(path).stem, flags=re.UNICODE).strip("_")
    return stem or "video"


def _writable(folder):
    try:
        folder.mkdir(parents=True, exist_ok=True)
        return os.access(folder, os.W_OK)
    except OSError:
        return False


def work_root():
    """The folder that holds every video's work folder: /home/claude/captions-work in claude.ai, else
    ./captions-work, or the home or temp folder when the current one is read-only."""
    import tempfile
    if CLAUDE_AI_HOME.is_dir() and os.access(CLAUDE_AI_HOME, os.W_OK):
        return CLAUDE_AI_HOME / "captions-work"
    for base in (Path.cwd(), Path.home(), Path(tempfile.gettempdir())):
        if _writable(base / "captions-work"):
            return base / "captions-work"
    return Path.cwd() / "captions-work"


def work_dir(video, override=None):
    """Per-video scratch folder: transcript, lines, chin track, plan, QA sheet."""
    folder = Path(override) if override else work_root() / safe_stem(video)
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def out_dir(video, override=None):
    """Where finished files go: claude.ai's outputs folder, else next to the video."""
    if override:
        folder = Path(override)
    elif CLAUDE_AI_OUT.is_dir() and os.access(CLAUDE_AI_OUT, os.W_OK):
        folder = CLAUDE_AI_OUT
    else:
        folder = Path(video).resolve().parent
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write_json(path, data):
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def clock(t, sep="."):
    ms = max(0, int(round(t * 1000)))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d}{sep}{ms % 1000:03d}"


def short_clock(t):
    return f"{int(t // 60)}:{t % 60:04.1f}"


def yt_clock(t):
    """YouTube chapter time: 0:00, 12:34 or 1:02:03."""
    s = max(0, int(t))
    return f"{s // 3600}:{s // 60 % 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"


def parse_time(text):
    """Seconds from '83', '83.5', '1:23', '01:23.5' or '1:02:03'."""
    parts = str(text).strip().split(":")
    if not parts or len(parts) > 3:
        raise ValueError(f"not a time: {text!r}")
    value = 0.0
    for p in parts:
        value = value * 60 + float(p)
    return value
