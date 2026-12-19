"""The scripts end to end on generated test videos and a made-up transcript (no speech model needed)."""
import functools
import http.server
import importlib.util
import json
import subprocess
import threading

import pytest

from common import find_tool
from conftest import FFMPEG, make_transcript, make_video, needs_ffmpeg, probe, run

pytestmark = needs_ffmpeg


@pytest.fixture(scope="module")
def clip(tmp_path_factory):
    folder = tmp_path_factory.mktemp("clip")
    video = make_video(folder / "clip.mp4", 6, size="720x1280")
    make_transcript(folder / "work", 6)
    return video, folder / "work", folder


@pytest.mark.parametrize("style", ["classic", "bold", "box", "label", "subtitle", "impact"])
def test_render_bottom(clip, style):
    video, work, folder = clip
    out = folder / f"out_{style}"
    code, log = run("render", video, "--work", work, "--out-dir", out, "--mode", "bottom", "--style", style,
                    "--preset", "ultrafast")
    assert "OUTPUT" in log and "PROBLEM" not in log, log
    mp4 = next(out.glob("*.mp4"))
    streams = probe(mp4)
    assert "video" in streams and "audio" in streams
    assert abs(float(streams["video"]["duration"]) - 6.0) < 0.15
    assert (out / "clip_subtitles.srt").exists() and (out / "clip_subtitles.vtt").exists()
    assert json.loads((work / "plan.json").read_text(encoding="utf-8"))["style"] == style


def test_render_preview_names_the_part(clip):
    video, work, folder = clip
    out = folder / "out_preview"
    run("render", video, "--work", work, "--out-dir", out, "--mode", "bottom", "--style", "neon", "--start", "1",
        "--end", "3", "--preset", "ultrafast")
    mp4 = out / "clip_captioned_bottom_neon_preview.mp4"
    assert mp4.exists()
    assert abs(float(probe(mp4)["video"]["duration"]) - 2.0) < 0.15


def test_unknown_style_and_bad_colour_are_refused(clip):
    video, work, folder = clip
    code, log = run("render", video, "--work", work, "--style", "nope", check=False)
    assert code != 0
    code, log = run("render", video, "--work", work, "--mode", "bottom", "--color", "notacolour", check=False)
    assert code != 0 and "unknown colour" in log


def test_srt_and_tracks(clip):
    video, work, folder = clip
    blocks = (work / "lines.txt").read_text(encoding="utf-8").strip().split("\n\n")
    (work / "lines_en.txt").write_text("\n\n".join(f"sentence {i + 1}" for i in range(len(blocks))) + "\n",
                                       encoding="utf-8")
    out = folder / "out_srt"
    run("srt", video, "--work", work, "--out-dir", out, "--translation", "en")
    assert (out / "clip_subtitles_en.srt").read_text(encoding="utf-8-sig").count("sentence") == len(blocks)
    run("mux", video, "--work", work, "--out-dir", out)
    got = subprocess.run([find_tool("ffprobe"), "-v", "error", "-select_streams", "s", "-show_entries",
                          "stream_tags=language", "-of", "csv=p=0", str(out / "clip_subtitled.mp4")],
                         capture_output=True, text=True).stdout.split()
    assert got == ["tur", "eng"]


def test_chapters_rules(clip, tmp_path):
    video, work, folder = clip
    draft = tmp_path / "draft.txt"
    draft.write_text("0:01 Late start\n0:03 Too short\n", encoding="utf-8")
    code, log = run("chapters", video, "--file", draft, "--out-dir", tmp_path, check=False)
    assert code != 0
    assert "must start at 0:00" in log and "at least 3" in log and "10 s at least" in log


def test_styles_sheet(tmp_path):
    code, log = run("styles", "--lang", "en", "--out-dir", tmp_path)
    assert (tmp_path / "caption-styles.png").exists(), log


def test_scan_sound_only(tmp_path):
    sound = tmp_path / "talk.m4a"
    subprocess.run([FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i", "sine=frequency=300:duration=200",
                    "-c:a", "aac", str(sound)], check=True)
    code, log = run("scan", sound, "--work", tmp_path / "w")
    assert "SCAN kind=sound-only mode=srt" in log


def test_long_render_in_parts_carries_on(tmp_path):
    video = make_video(tmp_path / "long.mp4", 190, size="320x180", fps=25)
    make_transcript(tmp_path / "work", 190)
    out = tmp_path / "out"
    args = ["render", video, "--work", tmp_path / "work", "--out-dir", out, "--preset", "ultrafast"]
    code, log = run(*args, "--budget", "0.01", check=False)
    assert code == 3 and "NOT FINISHED" in log, log
    assert len(list((tmp_path / "work" / "parts").glob("part_*.mp4"))) == 1
    code, log = run(*args)
    assert "carrying on" in log and "from 4 parts" in log, log
    streams = probe(out / "long_captioned.mp4")
    assert int(streams["video"]["nb_frames"]) == 190 * 25
    assert abs(float(streams["audio"]["duration"]) - 190) < 0.1


@pytest.fixture(scope="module")
def wide(tmp_path_factory):
    folder = tmp_path_factory.mktemp("wide")
    video = make_video(folder / "wide.mp4", 12, size="1280x720")
    make_transcript(folder / "work", 12)
    return video, folder / "work", folder


def _plan(work):
    return json.loads((work / "plan.json").read_text(encoding="utf-8"))


def test_top_and_middle_placement(wide):
    video, work, folder = wide
    code, log = run("render", video, "--work", work, "--out-dir", folder / "top", "--mode", "top", "--preset",
                    "ultrafast")
    assert "PROBLEM" not in log, log
    plan = _plan(work)
    assert plan["mode"] == "top" and {c["place"] for c in plan["cards"]} == {"top"}
    assert {c["top"] for c in plan["cards"]} == {round(720 * 0.075)}  # top edge on the top safe line
    assert (folder / "top" / "wide_captioned_top.mp4").exists()
    run("render", video, "--work", work, "--out-dir", folder / "mid", "--mode", "middle", "--style", "bold",
        "--preset", "ultrafast")
    plan = _plan(work)
    assert {c["place"] for c in plan["cards"]} == {"middle"}
    assert all(abs(c["top"] + c["box_h"] / 2 - 360) <= 1 for c in plan["cards"])
    assert max(len(c["text"].split()) for c in plan["cards"]) <= 3  # bold's short pieces, not subtitle cues


def test_chosen_stretches_move_and_break_the_run(wide):
    video, work, folder = wide
    code, log = run("render", video, "--work", work, "--out-dir", folder / "place", "--mode", "bottom", "--rows",
                    "1", "--place", "0:00-0:03=top, 0:08-end=middle", "--preset", "ultrafast")
    assert "chosen stretches" in log and "PROBLEM" not in log, log
    cards = _plan(work)["cards"]
    for c in cards:
        mid = (c["in"] + c["out"]) / 2
        assert c["place"] == ("top" if mid < 3 else "middle" if mid >= 8 else "bottom")
    for a, b in zip(cards, cards[1:]):
        if a["place"] != b["place"]:
            assert not a["joined"] and b["first"]
    code, log = run("render", video, "--work", work, "--mode", "bottom", "--place", "0:01-0:02=chin", check=False)
    assert code != 0 and "chin can only be chosen" in log


def test_one_row_subtitles_and_row_length(wide):
    video, work, folder = wide
    run("render", video, "--work", work, "--out-dir", folder / "rows", "--mode", "bottom", "--rows", "1", "--cpl",
        "16", "--preset", "ultrafast")
    cards = _plan(work)["cards"]
    assert all(" / " not in c["text"] and len(c["text"]) <= 16 for c in cards)
    srt = (folder / "rows" / "wide_subtitles.srt").read_bytes().decode("utf-8-sig").split("\r\n\r\n")
    assert all(len(block.strip().split("\r\n")) == 3 for block in srt if block.strip())  # number, time, row
    out = folder / "srt2"
    code, log = run("srt", video, "--work", work, "--out-dir", out)
    assert "up to 2 rows of 42 characters" in log
    code, log = run("srt", video, "--work", work, "--out-dir", out, "--rows", "1", "--cpl", "60")
    assert "up to one row of 60 characters" in log


def test_a_long_row_asked_for_makes_the_text_fit(wide):
    video, work, folder = wide
    code, log = run("render", video, "--work", work, "--out-dir", folder / "cpl", "--mode", "bottom", "--cpl",
                    "90", "--preset", "ultrafast")
    assert "characters a row don't fit" in log and "PROBLEM" not in log, log
    assert all(c["box_w"] <= 1280 for c in _plan(work)["cards"])


def test_import_then_subtitles_and_transcript_without_a_video(tmp_path):
    srt = tmp_path / "talk.srt"
    srt.write_text("1\n00:00:00,500 --> 00:00:03,000\nBugün mutfakta çok şey oldu.\n\n"
                   "2\n00:00:03,200 --> 00:00:06,000\nFırın 220 dereceye ısındı ve kek iyice kabardı.\n\n"
                   "3\n00:00:12,000 --> 00:00:15,000\nŞimdi ikinci konuya geçelim.\n", encoding="utf-8")
    work = tmp_path / "work"
    code, log = run("import", srt, "--work", work)
    assert "imported SRT subtitles: 17 words" in log and "language: tr (guessed" in log, log
    meta = json.loads((work / "words.json").read_text(encoding="utf-8"))
    assert meta["timing"] == "lines" and meta["language"] == "tr"
    assert (work / "lines.txt").exists() and (work / "transcript.txt").exists()
    out = tmp_path / "out"
    code, log = run("srt", srt, "--work", work, "--out-dir", out)
    assert (out / "talk_subtitles.srt").exists() and (out / "talk_subtitles.vtt").exists()
    plain = (out / "talk_transcript.txt").read_text(encoding="utf-8")
    assert plain.startswith("Bugün mutfakta çok şey oldu. Fırın 220 dereceye ısındı ve kek iyice kabardı.")
    timed = (out / "talk_transcript_timed.txt").read_text(encoding="utf-8")
    assert timed.startswith("[0:00] Bugün") and "[0:12] Şimdi ikinci konuya geçelim." in timed
    draft = tmp_path / "draft.txt"
    draft.write_text("0:00 Giriş\n", encoding="utf-8")
    code, log = run("chapters", srt, "--work", work, "--file", draft, "--out-dir", out, check=False)
    assert code != 0 and "at least 3" in log  # the stand-in has the transcript's length


def test_import_for_a_video_renders_without_word_highlighting(clip, tmp_path):
    video, _, folder = clip
    vtt = tmp_path / "subs.vtt"
    vtt.write_text("WEBVTT\n\n00:00.400 --> 00:02.500\nbir iki üç dört\n\n00:02.600 --> 00:05.000\n"
                   "beş altı yedi sekiz.\n", encoding="utf-8")
    work = tmp_path / "work"
    run("import", vtt, "--video", video, "--work", work)
    code, log = run("render", video, "--work", work, "--out-dir", tmp_path / "out", "--mode", "bottom", "--style",
                    "bold", "--preset", "ultrafast")
    assert "word highlighting off" in log and "PROBLEM" not in log, log


def test_scan_draws_the_frame_sheet(clip, tmp_path):
    video, _, _ = clip
    code, log = run("scan", video, "--work", tmp_path / "w")
    assert (tmp_path / "w" / "scan.png").exists() and "frames: " in log


@pytest.mark.skipif(importlib.util.find_spec("yt_dlp") is None, reason="yt-dlp is not installed")
def test_fetch_gets_the_sound_of_a_link(tmp_path):
    served = tmp_path / "site"
    served.mkdir()
    make_video(served / "talk.mp4", 3, size="320x180")
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(served))
    handler.log_message = lambda *a: None
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        code, log = run("fetch", f"http://127.0.0.1:{server.server_port}/talk.mp4", "--out-dir", tmp_path / "dl")
    finally:
        server.shutdown()
    assert "no subtitles of its own" in log and "AUDIO " in log, log
    assert any((tmp_path / "dl").glob("talk*"))
