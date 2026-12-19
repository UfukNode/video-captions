"""The scripts end to end on generated test videos and a made-up transcript (no speech model needed)."""
import json
import subprocess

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
