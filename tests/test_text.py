import re

from text import align, build_cues, chunks, marks, recase, spread_translation, srt_text, unmark, vtt_text


def test_marks_strips_key_word_stars():
    words, flags = marks("bu *çok önemli* bir şey".split())
    assert words == ["bu", "çok", "önemli", "bir", "şey"]
    assert flags == [False, True, True, False, False]


def test_marks_keeps_punctuation_and_censoring():
    words, flags = marks("*Bitcoin*, s*** dedi ***".split())
    assert words == ["Bitcoin,", "s***", "dedi", "***"]
    assert flags == [True, False, False, False]
    assert unmark("“*Evet*” dedi.") == "“Evet” dedi."


def test_marks_runs_to_the_end_of_the_line_when_not_closed():
    assert marks("*son iki kelime".split())[1] == [True, True, True]


def test_turkish_case():
    assert recase("istanbul ılık", "upper", "tr") == "İSTANBUL ILIK"
    assert recase("İSTANBUL ILIK", "lower", "tr") == "istanbul ılık"
    assert recase("this is it", "upper", "en") == "THIS IS IT"
    assert recase("Mixed", "keep", "tr") == "Mixed"


def test_chunks_respect_size_and_leaning_words():
    words = "ama bu iş çok daha zor olacak gibi".split()
    t = [0.4 * i for i in range(len(words))]
    pieces = chunks(words, t, [x + 0.3 for x in t], 3, 15)
    assert [j for _, j in pieces][-1] == len(words)
    for i, j in pieces:
        assert j - i <= 3
        assert len(" ".join(words[i:j])) <= 15 or j - i == 1
        assert words[j - 1] not in ("ama", "bu", "çok", "daha")  # never ends on a word that leans on the next
        assert words[i] != "gibi"  # never starts with one that leans back


def test_chunks_of_one_word_pair_a_leaning_word():
    words = "ben de geldim".split()
    t = [0.3 * i for i in range(3)]
    pieces = chunks(words, t, [x + 0.25 for x in t], 1, 9)
    assert (0, 2) in pieces


def test_align_keeps_timings_of_edited_lines():
    asr = [{"w": w, "s": s, "e": s + 0.3} for w, s in
           (("bitkoyin", 0.0), ("yüzde", 0.5), ("yirmi", 0.9), ("düştü", 1.3))]
    groups = align([["Bitcoin %20", "düştü."]], asr)
    assert [g["words"] for g in groups] == [["Bitcoin", "%20"], ["düştü."]]
    assert groups[0]["s"][0] == 0.0
    assert groups[1]["s"][0] == 1.3
    assert all(a <= b for g in groups for a, b in zip(g["s"], g["s"][1:]))


def _groups(n_sent=6, per_line=3, lines=2, step=0.45):
    asr, sentences, t = [], [], 0.2
    for k in range(n_sent):
        sent = [f"kelime{k}{i}" for i in range(per_line * lines)]
        sent[-1] += "."
        for w in sent:
            asr.append({"w": w, "s": round(t, 3), "e": round(t + 0.35, 3)})
            t += step
        sentences.append([" ".join(sent[i:i + per_line]) for i in range(0, len(sent), per_line)])
        t += 0.6
    return align(sentences, asr), sentences


def test_cues_follow_subtitle_rules():
    groups, _ = _groups()
    fps = 30.0
    cues = build_cues(groups, 32, fps)
    assert cues
    for a, b in zip(cues, cues[1:]):
        assert b["in"] - a["out"] >= 2 / fps - 1e-6  # two frames apart
    for c in cues:
        assert 1 <= len(c["rows"]) <= 2
        assert all(len(r) <= 32 for r in c["rows"])
        assert c["out"] - c["in"] <= 7.0 + 1e-6
        assert c["out"] - c["in"] >= 5 / 6 - 1e-6 or c is cues[-1]


def test_srt_and_vtt_text():
    groups, _ = _groups(2)
    cues = build_cues(groups, 32, 25.0)
    srt = srt_text(cues)
    assert srt.startswith("1\r\n00:00:00,")
    assert re.search(r"\d\d:\d\d:\d\d,\d{3} --> \d\d:\d\d:\d\d,\d{3}", srt)
    vtt = vtt_text(cues)
    assert vtt.startswith("WEBVTT\n\n")
    assert re.search(r"\d\d:\d\d:\d\d\.\d{3} --> \d\d:\d\d:\d\d\.\d{3}", vtt)
    assert vtt.count(" --> ") == srt.count(" --> ") == len(cues)


def test_translation_needs_one_block_per_sentence():
    groups, sentences = _groups(3)
    out = spread_translation(groups, [["one two"], ["three", "four"], ["five"]])
    assert [g["sent"] for g in out] == [0, 1, 1, 2]
    try:
        spread_translation(groups, [["only one"]])
    except ValueError as exc:
        assert "one translated block per original sentence block" in str(exc)
    else:
        raise AssertionError("a translation with the wrong number of blocks was accepted")
