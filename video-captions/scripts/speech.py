"""Speech to words with faster-whisper (large-v3-turbo by default): word timings on the video's clock, a timed
transcript to read, the automatic caption lines to edit, and the words the model was unsure of.

Whisper sometimes writes a whole clip without punctuation or capitals (seen on clips that start mid-sentence).
Then it runs once more with a short punctuated sentence in the video's language as the initial prompt. Not on
every run: the prompt also changes some words, sometimes for the worse. Names and terms from --prompt go in as
hotwords, which apply to every 30 s window rather than only the first."""
import glob
import os
import subprocess
import sys
import time

import numpy as np

from common import Video, cpu_count, ffmpeg, say, short_clock, write_json
from text import SENTENCE_END, auto_lines, split_sentences, write_lines

SAMPLE_RATE = 16000
FW_VERSION = "1.2.1"
NO_SPACES = {"zh", "ja", "th", "lo", "my", "yue"}  # written without spaces between words
STYLE = {
    "tr": "Merhaba. Bugün önemli bir konuyu konuşacağız, hazır mısınız? O zaman başlayalım.",
    "en": "Hello. Today we are going to talk about something important, are you ready? Then let us begin.",
}
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
os.environ.setdefault("HF_HUB_DISABLE_XET", "1")  # plain HTTPS from huggingface.co: fewer hosts to allow
os.environ.setdefault("HF_HUB_VERBOSITY", "error")


def decode_audio(video):
    run = subprocess.run([ffmpeg(), "-v", "error", "-nostdin", "-i", str(video.path), "-map", "0:a:0", "-vn",
                          "-ac", "1", "-ar", str(SAMPLE_RATE), "-f", "f32le", "-"], capture_output=True)
    if run.returncode or not run.stdout:
        raise SystemExit(f"ERROR: no readable audio in {video.path.name}: {run.stderr.decode('utf-8', 'replace')[:300]}")
    return np.frombuffer(run.stdout, np.float32)


def _cuda_dlls():
    if os.name == "nt":  # cuBLAS/cuDNN from nvidia-* wheels on Windows
        for d in glob.glob(os.path.join(sys.prefix, "Lib", "site-packages", "nvidia", "*", "bin")):
            os.add_dll_directory(d)
            os.environ["PATH"] = d + os.pathsep + os.environ.get("PATH", "")


def load_model(name, device="auto"):
    """The default model from the copy setup downloaded from GitHub (int8 weights), any other from Hugging Face."""
    from faster_whisper import WhisperModel
    from model_store import DEFAULT, local_model
    here = local_model() if name == DEFAULT else None
    source = str(here) if here else name
    if device in ("auto", "cuda"):
        try:
            import ctranslate2
            if ctranslate2.get_cuda_device_count() > 0:
                _cuda_dlls()
                kind = "int8_float16" if here else "float16"
                return WhisperModel(source, device="cuda", compute_type=kind), f"cuda/{kind}"
        except Exception as exc:
            if device == "cuda":
                raise
            say(f"note: GPU not usable ({str(exc)[:120]}), using the CPU")
    threads = cpu_count()
    return WhisperModel(source, device="cpu", compute_type="int8", cpu_threads=threads), f"cpu/int8 x{threads}"


def _pass(model, audio, v, lang, initial, hotwords):
    """One transcription: timed words on the video's clock, and Whisper's segments."""
    segments, info = model.transcribe(audio, language=lang, word_timestamps=True, vad_filter=True,
                                      initial_prompt=initial, hotwords=hotwords or None, beam_size=5)
    glue = (lang or info.language) not in NO_SPACES
    words, segs = [], []
    for seg in segments:
        text = seg.text.strip()
        say(f"  [{short_clock(seg.start + v.audio_t0)}] {text}")
        segs.append({"s": round(seg.start + v.audio_t0, 3), "e": round(seg.end + v.audio_t0, 3), "text": text})
        first = True
        for w in seg.words or []:
            token = w.word.strip()
            if not token:
                continue
            if glue and not first and not w.word[:1].isspace():
                # written without a space: part of the word before (Bitcoin + 'i, P + -NP, 62 + %)
                prev = words[-1]
                prev["w"] += token
                prev["e"] = round(w.end + v.audio_t0, 3)
                prev["p"] = min(prev["p"], round(w.probability, 3))
            else:
                words.append({"w": token, "s": round(w.start + v.audio_t0, 3), "e": round(w.end + v.audio_t0, 3),
                              "p": round(w.probability, 3)})
            first = False
    return words, segs, info


def transcribe(video_path, work, lang=None, model_name="large-v3-turbo", prompt=None, device="auto",
               max_chars=24, force_lines=False):
    v = Video(video_path)
    say(v.summary())
    if not v.has_audio:
        raise SystemExit("ERROR: the video has no sound track, there is nothing to transcribe")
    started = time.time()
    audio = decode_audio(v)
    try:
        model, backend = load_model(model_name, device)
    except Exception as exc:
        raise SystemExit(f"ERROR: could not load the speech model {model_name}: {str(exc)[:400]}\n"
                         "Run `python3 scripts/captions.py setup` first; it says what is missing.")
    say(f"model {model_name} on {backend}, loaded in {time.time() - started:.0f} s; transcribing "
        f"{len(audio) / SAMPLE_RATE:.0f} s of sound...")
    if not lang:
        try:
            lang, prob, _ = model.detect_language(audio, vad_filter=True)
            say(f"language: {lang} ({prob:.0%}); pass --lang if that is wrong")
        except Exception as exc:  # e.g. no speech left after the voice filter: let transcribe decide
            say(f"note: language detection failed ({str(exc)[:120]})")
    words, segs, info = _pass(model, audio, v, lang, None, prompt)
    ends = sum(w["w"].endswith(SENTENCE_END) for w in words)
    if len(words) >= 30 and ends * 30 < len(words) and STYLE.get(lang or info.language):
        say("the text came out without punctuation; once more with a punctuated prompt...")
        again = _pass(model, audio, v, lang, STYLE[lang or info.language], prompt)
        if sum(w["w"].endswith(SENTENCE_END) for w in again[0]) > ends:
            words, segs, info = again
    took = time.time() - started
    if not words:
        raise SystemExit("ERROR: no speech found in the sound track")
    write_json(work / "words.json", {"video": str(v.path), "language": lang or info.language, "model": model_name,
                                      "backend": backend, "duration": v.duration, "words": words, "segments": segs})
    (work / "transcript.txt").write_text(  # one sentence a row, with its start time
        "\n".join(f"[{short_clock(s[0]['s'])}] {' '.join(w['w'] for w in s)}" for s in split_sentences(words)) + "\n",
        encoding="utf-8")
    sentences = auto_lines(words, max_chars)
    write_lines(work / "lines.auto.txt", sentences)
    lines = work / "lines.txt"
    if force_lines or not lines.exists():
        write_lines(lines, sentences)
        made = "written"
    else:
        made = "kept (it already existed; the fresh automatic version is lines.auto.txt)"
    say(f"done in {took:.0f} s ({len(audio) / SAMPLE_RATE / max(took, 1e-6):.1f}x real time): {len(words)} words, "
        f"{len(sentences)} sentences")
    say(f"transcript: {work / 'transcript.txt'}")
    say(f"caption lines to review: {lines} ({made})")
    unsure = [w for w in words if w["p"] < 0.5]
    if unsure:
        say(f"words the model was unsure of ({len(unsure)}):")
        for w in unsure[:40]:
            say(f"  {short_clock(w['s'])}  {w['w']}  ({w['p']:.2f})")
    return words
