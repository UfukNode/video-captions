"""Checks and prepares what the scripts need, installs what it can, and says plainly what is missing.
The last line is READY or NOT READY."""
import importlib
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

from common import cpu_count, find_tool, host, pip_install, say

FW_PIN = "faster-whisper==1.2.1"


def net_fix():
    """What the user can do about a blocked download, for the place the scripts run in."""
    where = host()
    if where == "chatgpt":
        return ("  ChatGPT's sandbox reaches only package registries, not github.com or Hugging Face, so the speech\n"
                "  model can't be downloaded there. Everything else works: `import` takes subtitles or a transcript\n"
                "  the video already has (YouTube: 'Show transcript', copied with its times; SRT, VTT). For speech\n"
                "  to text use this skill in claude.ai or Claude Code, or ChatGPT's own transcription of an attached\n"
                "  sound file, which gives the text without times.")
    if where == "claude.ai":
        return ("  Fix once (claude.ai): Settings > Capabilities > turn on 'Use the internet while making files'\n"
                "  (on some accounts 'Allow network egress'). The default level, package managers only, is enough:\n"
                "  it includes github.com and pypi.org. Team/Enterprise: an owner turns it on under Organization\n"
                "  settings > Capabilities. Then start a new chat and attach the video again.")
    return "  Check the internet connection: setup needs pypi.org and github.com once."


def _version(module):
    try:
        mod = importlib.import_module(module)
        return getattr(mod, "__version__", "ok")
    except Exception:
        return None


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def reach(url, timeout=12):
    """Follow redirects by hand so a block names the host that refused. Returns (ok, detail)."""
    opener = urllib.request.build_opener(_NoRedirect)
    for _ in range(6):
        host = urllib.parse.urlsplit(url).hostname
        req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "video-captions-setup"})
        try:
            with opener.open(req, timeout=timeout) as r:
                return True, f"{host} answered {r.status}"
        except urllib.error.HTTPError as e:
            if e.code in (301, 302, 303, 307, 308) and e.headers.get("Location"):
                url = urllib.parse.urljoin(url, e.headers["Location"])
                continue
            deny = e.headers.get("x-deny-reason") if e.headers else None
            return False, f"{host} refused (HTTP {e.code}{', ' + deny if deny else ''})"
        except Exception as e:
            return False, f"{host} unreachable ({type(e).__name__}: {str(e)[:120]})"
    return False, "too many redirects"


def check_ffmpeg():
    ff, fp = find_tool("ffmpeg"), find_tool("ffprobe")
    if (not ff or not fp) and sys.platform.startswith("linux") and shutil.which("apt-get") and os.geteuid() == 0:
        say("installing ffmpeg with apt-get (takes 1-3 minutes)...")
        subprocess.run("apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq ffmpeg",
                       shell=True, capture_output=True)
        ff, fp = find_tool("ffmpeg"), find_tool("ffprobe")
    if not ff or not fp:
        return False, "ffmpeg/ffprobe not found: install ffmpeg (Windows: winget install Gyan.FFmpeg, Mac: brew install ffmpeg)"
    version = subprocess.run([ff, "-hide_banner", "-version"], capture_output=True, text=True).stdout.split("\n")[0]
    filters = subprocess.run([ff, "-hide_banner", "-filters"], capture_output=True, text=True).stdout
    have = set(re.findall(r"^\s*\S+\s+(\w+)\s", filters, re.M))
    missing = [f for f in ("gblur", "alphamerge", "alphaextract", "lutyuv", "overlay", "crop") if f not in have]
    encoders = subprocess.run([ff, "-hide_banner", "-encoders"], capture_output=True, text=True).stdout
    if "libx264" not in encoders:
        missing.append("libx264 encoder")
    if missing:
        return False, f"{version}: missing {', '.join(missing)}; install a full ffmpeg build"
    hdr = "zscale" in have and "tonemap" in have
    return True, f"{version.replace('ffmpeg version ', 'ffmpeg ')[:40]}" + ("" if hdr else " (no zscale: HDR videos can't be tone-mapped)")


def check_python_packages():
    lines, ok = [], True
    for module, package in (("numpy", "numpy"), ("PIL", "pillow"), ("cv2", "opencv-python-headless")):
        if _version(module) is None:
            say(f"installing {package}...")
            done, err = pip_install([package])
            if not done:
                lines.append(f"[MISSING] {package}: pip failed: {err.strip()[-300:]}" + _net_hint(err))
                ok = False
                continue
        lines.append(f"[ok] {package} {_version(module)}")
    fw = _version("faster_whisper")
    if fw is None:
        say(f"installing {FW_PIN} (about 100 MB of packages, ~1 minute)...")
        done, err = pip_install([FW_PIN])
        importlib.invalidate_caches()
        fw = _version("faster_whisper")
        if not done or fw is None:
            lines.append(f"[MISSING] faster-whisper: pip failed: {err.strip()[-400:]}" + _net_hint(err))
            return False, lines
        lines.append(f"[ok] faster-whisper {fw} (installed now)")
    else:
        lines.append(f"[ok] faster-whisper {fw}")
    return ok, lines


def _net_hint(err):
    """The settings fix, when pip failed because the sandbox can't reach PyPI."""
    words = ("connection", "network", "resolve", "proxy", "403", "timed out", "unreachable")
    if any(w in err.lower() for w in words):
        return "\n  The sandbox can't reach pypi.org: its internet access is off.\n" + net_fix()
    return ""


def _from_hugging_face(name, github_error=None):
    os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
    os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
    os.environ.setdefault("HF_HUB_VERBOSITY", "error")
    from faster_whisper import download_model
    from faster_whisper.utils import _MODELS
    repo = _MODELS.get(name, name)
    try:
        path = download_model(name, local_files_only=True)
        return True, f"[ok] speech model {name} is already here ({path})"
    except Exception:
        pass
    ok, detail = reach(f"https://huggingface.co/{repo}/resolve/main/model.bin")
    if not ok:
        if github_error:
            return False, (f"[BLOCKED] the speech model can't be downloaded. github.com: {github_error}; "
                           f"huggingface.co: {detail}.\n" + net_fix())
        return False, (f"[BLOCKED] the speech model {name} lives on Hugging Face, which this sandbox can't reach "
                       f"({detail}). Use the default model (leave out --model), which comes from github.com.")
    free = shutil.disk_usage(os.path.expanduser("~")).free / 1e9
    say(f"downloading the speech model {name} from Hugging Face ({free:.1f} GB free)...")
    started = time.time()
    try:
        path = download_model(name)
    except Exception as exc:
        return False, f"[FAILED] model download: {type(exc).__name__}: {str(exc)[:300]}"
    size = sum(os.path.getsize(os.path.join(dp, f)) for dp, _, fs in os.walk(path) for f in fs) / 1e9
    return True, f"[ok] speech model {name} downloaded: {size:.1f} GB in {time.time() - started:.0f} s"


def check_model(name):
    """The default model comes from this skill's GitHub repository (claude.ai's sandbox reaches github.com by
    default, not Hugging Face); other models, or a failed GitHub download, go to Hugging Face."""
    import model_store
    if name != model_store.DEFAULT:
        return _from_hugging_face(name)
    here = model_store.local_model()
    if here:
        return True, f"[ok] speech model {name} is already here ({here})"
    model_store.ROOT.mkdir(parents=True, exist_ok=True)
    free = shutil.disk_usage(model_store.ROOT).free / 1e9
    if free < 2.0:
        return False, f"[MISSING] the speech model needs 2 GB of free disk while it downloads; {free:.1f} GB free"
    say(f"downloading the speech model {name} (~{model_store.SIZE_MB} MB) from github.com...")
    started = time.time()
    try:
        model_store.fetch()
        return True, (f"[ok] speech model {name} downloaded from GitHub: {model_store.SIZE_MB} MB "
                      f"in {time.time() - started:.0f} s")
    except Exception as exc:
        error = f"{type(exc).__name__}: {str(exc)[:240]}"
        say(f"note: the GitHub download failed ({error}); trying Hugging Face...")
        return _from_hugging_face(name, error)


def setup(model="large-v3-turbo", skip_model=False):
    ready = True
    where = host()
    say(f"[ok] python {sys.version.split()[0]} on {sys.platform}, {cpu_count()} cores"
        + {"claude.ai": " (claude.ai sandbox)", "chatgpt": " (ChatGPT sandbox, not tested there)"}.get(where, ""))
    ok, detail = check_ffmpeg()
    say(("[ok] " if ok else "[MISSING] ") + detail)
    ready &= ok
    ok, lines = check_python_packages()
    for line in lines:
        say(line)
    ready &= ok
    if ok:
        from face import check_finder
        name, version, errors = check_finder()
        if name == "mediapipe":
            say(f"[ok] face finder: MediaPipe {version} (jaw landmarks)")
        elif name:
            say(f"[ok] face finder: OpenCV YuNet {version} (face box; MediaPipe not usable: {errors[0] if errors else '?'})")
        else:
            say("[MISSING] no face finder works: " + "; ".join(errors) + " (only the bottom placement will work)")
    if ready and not skip_model:
        ok, line = check_model(model)
        say(line)
        if not ok and where != "chatgpt":  # ChatGPT's advice above says it already
            say("  Without the speech model everything but speech to text works: `import` reads existing subtitles "
                "or a transcript with times.")
        ready &= ok
    say("READY" if ready else "NOT READY")
    return ready
