"""Reading subtitles and transcripts that already exist (import)."""
import json

import pytest

from plan import face_hits
from sources import guess_language, parse


def _write(tmp_path, name, text):
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


def _text(words):
    return " ".join(w["w"] for w in words)


def test_srt_with_numbers_two_rows_and_a_sound_note(tmp_path):
    path = _write(tmp_path, "a.srt", "1\n00:00:01,000 --> 00:00:03,000\nHello there,\nhow are you?\n\n"
                                     "2\n00:00:03,500 --> 00:00:04,000\n[Music]\n\n"
                                     "3\n00:00:05,000 --> 00:00:06,500\n<i>Fine</i> &amp; you?\n")
    words, kind, timed, notes = parse(path)
    assert kind == "SRT subtitles" and not timed and notes == 1
    assert _text(words) == "Hello there, how are you? Fine & you?"
    assert words[0]["s"] == 1.0 and words[4]["e"] == pytest.approx(3.0, abs=0.01)
    assert words[5]["s"] == 5.0
    assert all(a["s"] <= b["s"] for a, b in zip(words, words[1:]))


def test_youtube_rolling_vtt_keeps_one_time_per_word(tmp_path):
    vtt = ("WEBVTT\nKind: captions\nLanguage: en\n\n"
           "00:00:00.320 --> 00:00:02.510 align:start position:0%\n"
           "so<00:00:00.640><c> today</c><00:00:01.120><c> we</c>\n\n"
           "00:00:02.510 --> 00:00:02.520 align:start position:0%\nso today we\n \n\n"
           "00:00:02.520 --> 00:00:05.000 align:start position:0%\nso today we\n"
           "talk<00:00:02.900><c> about</c><00:00:03.400><c> money</c>\n")
    words, kind, timed, _ = parse(_write(tmp_path, "b.vtt", vtt))
    assert kind == "WebVTT subtitles" and timed
    assert _text(words) == "so today we talk about money"
    assert [w["s"] for w in words] == [0.32, 0.64, 1.12, 2.52, 2.9, 3.4]


def test_youtube_json3(tmp_path):
    data = {"events": [{"tStartMs": 0, "dDurationMs": 4000, "id": 1},
                       {"tStartMs": 1000, "dDurationMs": 3000, "segs": [{"utf8": "Merhaba"},
                                                                         {"utf8": " arkadaşlar", "tOffsetMs": 600}]},
                       {"tStartMs": 2000, "dDurationMs": 10, "aAppend": 1, "segs": [{"utf8": "\n"}]},
                       {"tStartMs": 4000, "dDurationMs": 2000, "segs": [{"utf8": "[Müzik]"}]},
                       {"tStartMs": 6000, "dDurationMs": 2000, "segs": [{"utf8": "bugün başlıyoruz"}]}]}
    words, kind, timed, notes = parse(_write(tmp_path, "c.json3", json.dumps(data)))
    assert kind == "YouTube json3 captions" and timed and notes == 1
    assert _text(words) == "Merhaba arkadaşlar bugün başlıyoruz"
    assert [w["s"] for w in words[:2]] == [1.0, 1.6]
    assert words[2]["s"] == 6.0


def test_transcript_copied_from_youtube(tmp_path):
    text = ("Transcript\n0:00\n0 seconds\nso today we're going to\n0:04\n4 seconds\ntalk about money\n"
            "1:02:03\n1 hour, 2 minutes, 3 seconds\nand that's it\n")
    words, kind, timed, _ = parse(_write(tmp_path, "d.txt", text))
    assert kind == "a transcript with times" and not timed
    assert _text(words) == "so today we're going to talk about money and that's it"
    assert words[0]["s"] == 0.0 and words[5]["s"] == 4.0 and words[-3]["s"] == 3723.0


def test_rows_with_times_in_front(tmp_path):
    words, _, _, _ = parse(_write(tmp_path, "e.txt", "[0:05] Birinci cümle.\n[0:09] İkinci cümle burada.\n"))
    assert words[0]["s"] == 5.0 and words[2]["s"] == 9.0
    assert words[1]["e"] <= 9.0


def test_text_without_times_is_refused(tmp_path):
    with pytest.raises(ValueError, match="no timed text"):
        parse(_write(tmp_path, "f.txt", "Just some words\nwith no times at all.\n"))


def test_language_guess():
    tr = [{"w": w} for w in "bu bir deneme ve çok güzel bir gün ama daha var gibi".split()]
    en = [{"w": w} for w in "this is the test and it is good for you to see that".split()]
    assert guess_language(tr) == "tr" and guess_language(en) == "en"
    assert guess_language([{"w": "ok"}]) is None


def test_a_caption_moved_over_the_face_is_counted():
    n = 50  # 5 s at 10 a second, a face from y 300 to 900, x 200 to 880
    track = {"rate": 10, "chin": [900.0] * n, "top": [300.0] * n, "x0": [200.0] * n, "x1": [880.0] * n}

    class Geo:
        W, H = 1080, 1920

    def card(top, place):
        return {"in": 1.0, "out": 3.0, "cx": 540, "box_w": 600, "box_h": 80, "top": top, "place": place}

    assert len(face_hits([card(600, "middle")], track, Geo)) > 0
    assert face_hits([card(1000, "middle"), card(600, "chin")], track, Geo) == []
