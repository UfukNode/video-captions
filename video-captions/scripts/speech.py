"""Speech to words with faster-whisper (large-v3-turbo by default): word timings on the video's clock, a timed
transcript to read, the automatic caption lines to edit, and the words the model was unsure of.

Sound up to 3 minutes is decoded one 30 s window after the other, each window reading the text before it. Whisper
then sometimes writes a whole clip without punctuation or capitals (seen on clips that start mid-sentence); it runs
once more with a short punctuated sentence in the video's language as the initial prompt. Not on every run: the
prompt also changes some words, sometimes for the worse. Names and terms from --prompt go in as hotwords, which
apply to every window rather than only the first.

Longer sound is decoded in batches of 8 pieces of up to 30 s of speech (faster-whisper's batched pipeline), each
piece on its own. On 4 CPU cores that ran 5.6x real time against 2.4x window after window, on a 4-minute Turkish
talk, and kept its punctuation, which the window-after-window run had lost. The pipeline hands over a batch's
segments all at once when the whole batch is decoded, so the sound is first cut at pauses into groups of one batch
each (about 4 minutes of speech) and decoded group by group: progress, the time left and --budget are measured
between groups.

What is transcribed is saved as it goes (words.partial.json): every 15 s of work, and after each group of a long
recording. When the command stops, at the end of --budget or at a time limit of the environment, the same command
carries on after the last saved segment."""
import glob
import math
import os
import subprocess
import sys
import time

import numpy as np

from common import Video, cpu_count, ffmpeg, read_json, say, short_clock, write_json
from text import SENTENCE_END, auto_lines, split_sentences, write_lines

SAMPLE_RATE = 16000
FW_VERSION = "1.2.1"
NO_SPACES = {"zh", "ja", "th", "lo", "my", "yue"}  # written without spaces between words
STYLE = {
    "tr": "Merhaba. Bugün önemli bir konuyu konuşacağız, hazır mısınız? O zaman başlayalım.",
    "en": "Hello. Today we are going to talk about something important, are you ready? Then let us begin.",
}
LONG_AUDIO = 180  # s of sound from which the batched pipeline is used, one group of pieces at a time
GROUP = 8  # pieces per group: one batch of the pipeline
PIECE = 28.0  # s of speech per piece when planning groups; the pipeline packs up to 30, so a group stays one batch
MAX_WORD = 1.5  # s: a word timed longer than this has taken in the pause next to it
SAVE_EVERY = 15  # s of work between saves of words.partial.json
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


def _pass(model, audio, v, lang, initial, hotwords, offset=0.0, words=None, segs=None, tick=None, batched=False,
          end=None):
    """One transcription of the sound from `offset` to `end` seconds (default: to the end): timed words on the
    video's clock and Whisper's segments, added to `words` and `segs`. tick(words, segs, start, end, text) runs
    after each segment."""
    words = [] if words is None else words
    segs = [] if segs is None else segs
    piece = audio[int(round(offset * SAMPLE_RATE)):None if end is None else int(round(end * SAMPLE_RATE))]
    if batched:
        from faster_whisper import BatchedInferencePipeline
        segments, info = BatchedInferencePipeline(model).transcribe(
            piece, language=lang, word_timestamps=True, vad_filter=True, initial_prompt=initial,
            hotwords=hotwords or None, beam_size=5, batch_size=8)
    else:
        segments, info = model.transcribe(piece, language=lang, word_timestamps=True, vad_filter=True,
                                          initial_prompt=initial, hotwords=hotwords or None, beam_size=5)
    shift = offset + v.audio_t0
    glue = (lang or info.language) not in NO_SPACES
    for seg in segments:
        text = seg.text.strip()
        segs.append({"s": round(seg.start + shift, 3), "e": round(seg.end + shift, 3), "text": text})
        first = True
        for w in seg.words or []:
            token = w.word.strip()
            if not token:
                continue
            if glue and not first and not w.word[:1].isspace():
                # written without a space: part of the word before (Bitcoin + 'i, P + -NP, 62 + %)
                prev = words[-1]
                prev["w"] += token
                prev["e"] = round(w.end + shift, 3)
                prev["p"] = min(prev["p"], round(w.probability, 3))
            else:
                words.append({"w": token, "s": round(w.start + shift, 3), "e": round(w.end + shift, 3),
                              "p": round(w.probability, 3)})
            first = False
        if tick:
            tick(words, segs, seg.start + shift, offset + seg.end, text)
    return words, segs, info


def plan_groups(speech, start, end, piece=PIECE, group=GROUP):
    """Cuts the sound from `start` to `end` (s) into groups the batched pipeline decodes as one batch each. It packs
    the stretches of speech, in order, into pieces of up to 30 s of speech and decodes `group` pieces at a time; a
    group ends where the next would start a piece too many, in the middle of the pause before that stretch.
    `speech`: (start, end) pairs in seconds. Returns [(start, end)], covering start to end; [] without speech."""
    groups, first, pieces, fill, last = [], start, 0, 0.0, start
    for a, b in speech:
        if pieces and fill + (b - a) <= piece:
            fill, last = fill + (b - a), b
            continue
        if pieces == group:
            cut = round((last + a) / 2, 3)
            groups.append((first, cut))
            first, pieces = cut, 0
        pieces, fill, last = pieces + 1, b - a, b
    if pieces:
        groups.append((first, end))
    return groups


def _groups(audio, offset):
    """The sound after `offset` in groups of one batch each, from the same voice filter the pipeline runs."""
    from faster_whisper.vad import VadOptions, get_speech_timestamps
    first = int(round(offset * SAMPLE_RATE))
    found = get_speech_timestamps(audio[first:], VadOptions(max_speech_duration_s=30, min_silence_duration_ms=160))
    speech = [((first + s["start"]) / SAMPLE_RATE, (first + s["end"]) / SAMPLE_RATE) for s in found]
    return plan_groups(speech, offset, len(audio) / SAMPLE_RATE)


def _usual(word):
    """A usual spoken length for a written word: letters are quick, digits and signs are read out as whole words."""
    t, number = 0.25, any(ch.isdigit() for ch in word)
    for ch in word.rstrip(".,;:!?…"):
        if ch.isalpha():
            t += 0.07
        elif ch.isdigit() or ch in "%$€£₺+=" or (number and ch in ".,"):  # 31,9 is "otuz bir virgül dokuz"
            t += 0.3
    return min(3.0, max(0.4, t))


def unstretch(words):
    """Whisper sometimes times a word over the pause before or after it (seen: a 3-letter word over 9.5 s, which kept
    a subtitle on screen through the silence). A word timed longer than MAX_WORD and 1.6 times its usual length gets
    its usual length and keeps the side that touches the word it is spoken with: the next word when that is closer
    than the previous one, else the previous one. Returns how many words were shortened."""
    fixed = 0
    for i, w in enumerate(words):
        usual = _usual(w["w"])
        if w["e"] - w["s"] <= max(MAX_WORD, 1.6 * usual):
            continue
        before = w["s"] - words[i - 1]["e"] if i else math.inf
        after = words[i + 1]["s"] - w["e"] if i + 1 < len(words) else math.inf
        if after < before:
            w["s"] = round(w["e"] - usual, 3)
        else:
            w["e"] = round(w["s"] + usual, 3)
        fixed += 1
    return fixed


def save_transcript(work, words, segs, meta, max_chars=24, force_lines=False):
    """words.json, transcript.txt (one sentence a row with its start time), lines.auto.txt, and lines.txt unless
    one is there already (force_lines replaces it): the files every later command reads. Returns (sentences, how
    lines.txt was handled)."""
    write_json(work / "words.json", {**meta, "words": words, "segments": segs})
    (work / "transcript.txt").write_text(
        "\n".join(f"[{short_clock(s[0]['s'])}] {' '.join(w['w'] for w in s)}" for s in split_sentences(words)) + "\n",
        encoding="utf-8")
    sentences = auto_lines(words, max_chars)
    write_lines(work / "lines.auto.txt", sentences)
    lines = work / "lines.txt"
    if force_lines or not lines.exists():
        write_lines(lines, sentences)
        return sentences, "written"
    return sentences, "kept (it already existed; the fresh automatic version is lines.auto.txt)"


class OutOfTime(Exception):
    """The time budget ran out; what was transcribed is saved in words.partial.json."""


def transcribe(video_path, work, lang=None, model_name="large-v3-turbo", prompt=None, device="auto",
               max_chars=24, force_lines=False, budget=0.0):
    """Writes words.json, transcript.txt and lines(.auto).txt into the work folder. A long recording is saved as it
    goes (words.partial.json): when the command is stopped, by --budget or by a time limit, the same command
    carries on from there."""
    v = Video(video_path, need_video=False)
    say(v.summary())
    if not v.has_audio:
        raise SystemExit("ERROR: the file has no sound track, there is nothing to transcribe")
    started = time.time()
    audio = decode_audio(v)
    total = len(audio) / SAMPLE_RATE
    partial = work / "words.partial.json"
    key = {"file": str(v.path), "bytes": v.path.stat().st_size, "model": model_name, "prompt": prompt or ""}
    saved = None
    if partial.exists():
        try:
            saved = read_json(partial)
        except (OSError, ValueError):
            saved = None
        if not saved or saved.get("key") != key or (lang and saved.get("language") != lang):
            saved = None
    try:
        model, backend = load_model(model_name, device)
    except Exception as exc:
        raise SystemExit(f"ERROR: could not load the speech model {model_name}: {str(exc)[:400]}\n"
                         "Run `python3 scripts/captions.py setup` first; it says what is missing.")
    batched = total > LONG_AUDIO
    say(f"model {model_name} on {backend}, loaded in {time.time() - started:.0f} s; {short_clock(total)} of sound"
        + (", decoded in batches" if batched else ""))
    if saved:
        lang, words, segs, offset = saved["language"], saved["words"], saved["segments"], float(saved["done"])
        say(f"carrying on after {short_clock(offset)} ({len(words)} words saved in {partial.name})")
    else:
        words, segs, offset = [], [], 0.0
        if not lang:
            try:
                lang, prob, _ = model.detect_language(audio, vad_filter=True)
                say(f"language: {lang} ({prob:.0%}); pass --lang if that is wrong")
            except Exception as exc:  # e.g. no speech left after the voice filter: let transcribe decide
                say(f"note: language detection failed ({str(exc)[:120]})")
    resumed = offset > 0
    clock = {"saved": time.time(), "lang": lang}

    def save(ws, ss, done):
        write_json(partial, {"key": key, "language": clock["lang"], "done": round(done, 3), "total": round(total, 3),
                             "words": ws, "segments": ss})
        clock["saved"] = time.time()

    def unfinished(done):
        save(words, segs, done)
        say(f"NOT FINISHED: transcribed {short_clock(done)} of {short_clock(total)} within the {budget:.0f} s "
            f"budget, saved in {partial}. Run the same command again to carry on.")
        raise SystemExit(3)

    def tick(ws, ss, s0, done, text):  # window after window: after each segment
        say(f"  [{short_clock(s0)}] {text}")
        now = time.time()
        if now - clock["saved"] >= SAVE_EVERY:
            save(ws, ss, done)
        if budget and now - started >= budget and done < total - 1:
            raise OutOfTime(done)

    if offset < total - 1 and not batched:
        try:
            words, segs, info = _pass(model, audio, v, lang, None, prompt, offset, words, segs, tick)
        except OutOfTime as stop:
            unfinished(stop.args[0])
        lang = clock["lang"] = lang or info.language
        save(words, segs, total)
    elif offset < total - 1:
        t0, first = time.time(), offset
        groups = _groups(audio, offset)
        say(f"  {len(groups)} group{'s' if len(groups) != 1 else ''} of up to {GROUP} pieces, cut at pauses")
        for i, (a, b) in enumerate(groups):  # a run always decodes one group, then stops before one that won't end
            if budget and i and time.time() - started + 1.2 * (b - a) * (time.time() - t0) / (a - first) > budget:
                unfinished(a)
            words, segs, info = _pass(model, audio, v, lang, None, prompt, a, words, segs, batched=True, end=b)
            lang = clock["lang"] = lang or info.language
            save(words, segs, b)
            speed = (b - first) / max(time.time() - t0, 1e-6)
            left = f", about {max(1, round((total - b) / speed / 60))} min left" if i + 1 < len(groups) else ""
            say(f"  {short_clock(b)} of {short_clock(total)} ({b / total:.0%}), {speed:.1f}x real time{left}")
        save(words, segs, total)
    ends = sum(w["w"].endswith(SENTENCE_END) for w in words)
    if not resumed and not batched and len(words) >= 30 and ends * 30 < len(words) and STYLE.get(lang):
        say("the text came out without punctuation; once more with a punctuated prompt...")
        again = _pass(model, audio, v, lang, STYLE[lang], prompt)
        if sum(w["w"].endswith(SENTENCE_END) for w in again[0]) > ends:
            words, segs = again[0], again[1]
    elif batched and len(words) >= 30 and ends * 30 < len(words):
        say("note: the text came out with little punctuation; on a recording this long it isn't transcribed twice. "
            "Lines are cut by length; add sentence ends in lines.txt where they belong.")
    took = time.time() - started
    if not words:
        partial.unlink(missing_ok=True)
        raise SystemExit("ERROR: no speech found in the sound track")
    stretched = unstretch(words)
    if stretched:
        say(f"{stretched} words were timed over a pause; shortened to their usual length")
    meta = {"video": str(v.path), "language": lang, "model": model_name, "backend": backend, "duration": v.duration}
    sentences, made = save_transcript(work, words, segs, meta, max_chars, force_lines)
    partial.unlink(missing_ok=True)
    lines = work / "lines.txt"
    carried = f", carrying on after {short_clock(offset)}" if resumed else ""
    say(f"done in {took:.0f} s ({(total - offset) / max(took, 1e-6):.1f}x real time{carried}): {len(words)} words, "
        f"{len(sentences)} sentences")
    say(f"transcript: {work / 'transcript.txt'}")
    say(f"caption lines to review: {lines} ({made})")
    unsure = [w for w in words if w["p"] < 0.5]
    if unsure:
        say(f"words the model was unsure of ({len(unsure)}):")
        for w in unsure[:40]:
            say(f"  {short_clock(w['s'])}  {w['w']}  ({w['p']:.2f})")
        if len(unsure) > 40:
            say(f"  ... and {len(unsure) - 40} more (p < 0.5 in words.json)")
    return words
