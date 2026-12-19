import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "video-captions" / "scripts"
CAPTIONS = SCRIPTS / "captions.py"
sys.path.insert(0, str(SCRIPTS))

from common import find_tool  # noqa: E402

FFMPEG = find_tool("ffmpeg")
needs_ffmpeg = pytest.mark.skipif(FFMPEG is None, reason="ffmpeg is not installed")

NUMBERS = "sıfır bir iki üç dört beş altı yedi sekiz dokuz on".split()


def make_video(path, seconds, size="640x360", fps=30, audio=True):
    """A test picture with a moving pattern and, if asked, a tone."""
    cmd = [FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc2=size={size}:rate={fps}:duration={seconds}"]
    if audio:
        cmd += ["-f", "lavfi", "-i", f"sine=frequency=440:duration={seconds}:sample_rate=48000"]
    cmd += ["-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p"]
    cmd += ["-c:a", "aac", "-b:a", "64k", "-shortest"] if audio else []
    subprocess.run(cmd + [str(path)], check=True)
    return path


def make_transcript(work, seconds, lang="tr", per_line=3, lines_per_sentence=2, step=0.5):
    """words.json and lines.txt as transcribe would write them, for speech that counts in Turkish."""
    work.mkdir(parents=True, exist_ok=True)
    words, sentences, t, k = [], [], 0.4, 0
    while t + per_line * lines_per_sentence * step < seconds - 0.5:
        sent = [NUMBERS[(k + i) % len(NUMBERS)] for i in range(per_line * lines_per_sentence)]
        sent[-1] += "."
        for w in sent:
            words.append({"w": w, "s": round(t, 3), "e": round(t + step * 0.8, 3), "p": 0.99})
            t += step
        sentences.append([" ".join(sent[i:i + per_line]) for i in range(0, len(sent), per_line)])
        t += 0.4
        k += 1
    (work / "words.json").write_text(json.dumps({"video": "test", "language": lang, "model": "none",
                                                 "duration": seconds, "words": words, "segments": []},
                                                ensure_ascii=False), encoding="utf-8")
    (work / "lines.txt").write_text("\n\n".join("\n".join(s) for s in sentences) + "\n", encoding="utf-8")
    return sentences


def run(*args, check=True):
    """captions.py with these arguments; returns (exit code, output)."""
    proc = subprocess.run([sys.executable, str(CAPTIONS), *map(str, args)], capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    out = proc.stdout + proc.stderr
    if check and proc.returncode != 0:
        raise AssertionError(f"captions.py {' '.join(map(str, args))} exited {proc.returncode}:\n{out[-3000:]}")
    return proc.returncode, out


def probe(path):
    ffprobe = find_tool("ffprobe")
    out = subprocess.run([ffprobe, "-v", "error", "-show_entries", "stream=codec_type,nb_frames,duration",
                          "-of", "json", str(path)], capture_output=True, text=True, check=True).stdout
    return {s["codec_type"]: s for s in json.loads(out)["streams"]}
