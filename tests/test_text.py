import re

from text import (align, build_cues, chunks, marks, recase, spread_translation, srt_text, transcript_text, unmark,
                  vtt_text)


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


def _timed(sentences, step=0.4, pause=0.6, start=0.2):
    asr, t = [], start
    for lines in sentences:
        for line in lines:
            for w in line.split():
                asr.append({"w": w, "s": round(t, 3), "e": round(t + 0.3, 3)})
                t += step
        t += pause
    return align(sentences, asr)


def test_a_short_sentence_is_one_row_and_one_row_can_be_asked_for():
    groups = _timed([["Oyuncu sayısı azdır."],
                     ["Bu oyunda herkes", "kendi takımını kurar", "ve rakibine karşı", "sırayla oynar."]])
    two = build_cues(groups, 42, 30.0)
    assert two[0]["rows"] == ["Oyuncu sayısı azdır."]  # fits in one row, so one row although two are allowed
    assert any(len(c["rows"]) == 2 for c in two)
    one = build_cues(groups, 42, 30.0, rows=1)
    assert all(len(c["rows"]) == 1 and len(c["rows"][0]) <= 42 for c in one)
    assert len(one) > len(two)
    assert " ".join(w for c in one for w in c["words"]) == " ".join(w for c in two for w in c["words"])


def test_a_short_translated_sentence_is_one_row_too():
    groups = _timed([["Yarın görüşürüz."],
                     ["Bu oyunda herkes", "kendi takımını kurar", "ve rakibine karşı", "sırayla oynar."]])
    en = spread_translation(groups, [["See you tomorrow."],
                                     ["In this game everyone", "builds their own team", "and plays in turn",
                                      "against their rival."]])
    two = build_cues(en, 42, 30.0)
    assert two[0]["rows"] == ["See you tomorrow."]
    assert any(len(c["rows"]) == 2 for c in two)
    one = build_cues(en, 42, 30.0, rows=1)
    assert all(len(c["rows"]) == 1 for c in one) and len(one) > len(two)


def test_short_rows_cut_a_long_line_where_it_reads_well():
    groups = _timed([["Kiralar 42 bin lira sınırını aştı ve geri inmedi."]])
    cues = build_cues(groups, 16, 30.0, rows=1)
    rows = [c["rows"][0] for c in cues]
    assert all(len(r) <= 16 for r in rows), rows
    assert "42 bin lira" in rows  # a number stays with its unit
    assert not any(r.split()[-1] == "ve" for r in rows)  # no row ends on a word that leans forward
    assert " ".join(rows) == "Kiralar 42 bin lira sınırını aştı ve geri inmedi."


def _said(*runs):
    """ASR words from (text, start, seconds per word) runs."""
    asr = []
    for text, t, step in runs:
        for w in text.split():
            asr.append({"w": w, "s": round(t, 3), "e": round(t + step * 0.85, 3)})
            t += step
    return asr


def test_a_quick_short_cue_still_gets_five_sixths_of_a_second():
    # "Hamuru açmak da" takes 0.6 s and the next phrase follows at once; with 32 characters a row the two can't
    # share a cue, so the short one starts a little early and the next one comes a little late
    asr = _said(("Bu tarif ilk bakışta zor görünüyor ama değil.", 0.0, 0.3), ("Hamuru açmak da", 2.85, 0.2),
                ("çay demlemek kadar kolay hâle gelir.", 3.45, 0.35))
    groups = align([["Bu tarif ilk bakışta", "zor görünüyor ama değil."],
                    ["Hamuru açmak da", "çay demlemek kadar kolay hâle gelir."]], asr)
    cues = build_cues(groups, 32, 30.0)
    assert cues[1]["rows"] == ["Hamuru açmak da"]
    for a, b in zip(cues, cues[1:]):
        assert a["out"] - a["in"] >= 5 / 6 - 1e-6
        assert b["in"] - a["out"] >= 2 / 30 - 1e-6
    for c in cues:
        assert c["s"][0] - 0.25 - 1e-6 <= c["in"] <= c["s"][0] + 0.2 + 1e-6  # still with its speech


def test_a_quick_sentence_joins_its_neighbour():
    asr = _said(("Evet.", 0.0, 0.3), ("Başlıyoruz şimdi.", 0.3, 0.3),
                ("Bugün uzun bir konu var ve hepsini tek tek anlatacağım.", 1.5, 0.3))
    groups = align([["Evet."], ["Başlıyoruz şimdi."], ["Bugün uzun bir konu var", "ve hepsini tek tek anlatacağım."]],
                   asr)
    cues = build_cues(groups, 32, 30.0)
    assert cues[0]["rows"] == ["Evet. Başlıyoruz şimdi."]
    assert all(a["out"] - a["in"] >= 5 / 6 - 1e-6 for a in cues[:-1])


def test_a_quick_sentence_moves_into_the_rows_of_the_cue_before():
    asr = _said(("Bu yemek için gerçekten iyi şeyler diyemem.", 0.0, 0.33), ("Çok tuzlu.", 2.38, 0.3),
                ("Sosun kıvamı da ilk denemede bozuldu.", 2.95, 0.3))
    groups = align([["Bu yemek için gerçekten", "iyi şeyler diyemem."], ["Çok tuzlu."],
                    ["Sosun kıvamı da", "ilk denemede bozuldu."]], asr)
    cues = build_cues(groups, 32, 30.0)
    assert cues[0]["rows"] == ["Bu yemek için gerçekten", "iyi şeyler diyemem. Çok tuzlu."]
    assert all(a["out"] - a["in"] >= 5 / 6 - 1e-6 for a in cues[:-1])


def test_a_joined_cue_never_ends_inside_a_new_sentence():
    # "pikniğe gidiyor mu?" is said quickly; joined with the next cue it would read
    # "pikniğe gidiyor mu? Herkes hava durumunu", a sentence that starts at the end of one subtitle and goes on in
    # the next
    asr = _said(("Hafta sonu bütün aile birlikte", 0.0, 0.3), ("pikniğe gidiyor mu?", 1.5, 0.24),
                ("Herkes hava durumunu dikkatle takip ediyor.", 2.22, 0.3))
    groups = align([["Hafta sonu bütün aile birlikte", "pikniğe gidiyor mu?"],
                    ["Herkes hava durumunu", "dikkatle takip ediyor."]], asr)
    cues = build_cues(groups, 42, 30.0, rows=1)
    for c in cues:
        inside = [w for w in c["words"][:-1] if w.endswith((".", "?", "!"))]
        assert not inside or c["words"][-1].endswith((".", "?", "!")), c["rows"]
    assert all(a["out"] - a["in"] >= 5 / 6 - 1e-6 for a in cues[:-1])


def test_transcript_in_paragraphs_with_times():
    sentences = [[f"Cümle {i} burada bitiyor."] for i in range(1, 5)] + [["Uzun bir aradan sonra devam."]]
    asr, t = [], 0.0
    for k, lines in enumerate(sentences):
        if k == 4:
            t += 5.0  # a long pause starts a new paragraph
        for w in lines[0].split():
            asr.append({"w": w, "s": round(t, 3), "e": round(t + 0.3, 3)})
            t += 0.4
        t += 0.3
    groups = align(sentences, asr)
    plain = transcript_text(groups)
    assert plain.split("\n\n")[0] == "Cümle 1 burada bitiyor. Cümle 2 burada bitiyor. Cümle 3 burada bitiyor. " \
                                       "Cümle 4 burada bitiyor."
    assert plain.count("\n\n") == 1
    timed = transcript_text(groups, timed=True)
    assert timed.startswith("[0:00] Cümle 1") and "\n\n[0:1" in timed
