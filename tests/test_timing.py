import pytest

from common import clock, parse_time, yt_clock
from speech import _usual, plan_groups, unstretch


def test_parse_time():
    assert parse_time("83") == 83
    assert parse_time("1:23.5") == 83.5
    assert parse_time("1:02:03") == 3723
    with pytest.raises(ValueError):
        parse_time("1:2:3:4")


def test_clocks():
    assert clock(3723.456) == "01:02:03.456"
    assert clock(1.5, ",") == "00:00:01,500"
    assert yt_clock(0) == "0:00"
    assert yt_clock(754) == "12:34"
    assert yt_clock(3723) == "1:02:03"


def test_a_word_stretched_over_a_pause_is_shortened():
    words = [{"w": "oranı", "s": 305.6, "e": 306.3}, {"w": "9'a", "s": 309.05, "e": 318.57},
             {"w": "kadar", "s": 318.57, "e": 318.9}, {"w": "düştü.", "s": 318.9, "e": 319.4}]
    assert unstretch(words) == 1
    assert words[1]["e"] == 318.57  # it is said right before "kadar": the end stays
    assert words[1]["e"] - words[1]["s"] == pytest.approx(_usual("9'a"))


def test_a_last_word_before_a_pause_keeps_its_start():
    words = [{"w": "bitti", "s": 10.0, "e": 10.4}, {"w": "gerçekten.", "s": 10.45, "e": 14.0},
             {"w": "Sonra", "s": 20.0, "e": 20.3}]
    assert unstretch(words) == 1
    assert words[1]["s"] == 10.45 and words[1]["e"] < 11.5


def test_numbers_read_out_long_are_left_alone():
    words = [{"w": "yüzde", "s": 0.0, "e": 0.4}, {"w": "%31,9", "s": 0.5, "e": 2.8}, {"w": "oldu.", "s": 2.85, "e": 3.2}]
    assert unstretch(words) == 0


def test_long_sound_is_cut_into_groups_of_one_batch_at_pauses():
    # 40 stretches of 7 s speech with 1 s pauses: four make one piece of 28 s, eight pieces one group
    speech = [(i * 8.0, i * 8.0 + 7.0) for i in range(40)]
    groups = plan_groups(speech, 0.0, 330.0)
    assert groups == [(0.0, 255.5), (255.5, 330.0)]  # cut in the middle of the pause before stretch 33
    assert plan_groups(speech[:32], 0.0, 260.0) == [(0.0, 260.0)]  # exactly one batch: no cut
    assert plan_groups([], 10.0, 60.0) == []


def test_groups_start_where_a_run_carries_on():
    speech = [(100.0 + i * 8.0, 107.0 + i * 8.0) for i in range(40)]
    groups = plan_groups(speech, 95.0, 500.0)
    assert groups[0][0] == 95.0 and groups[-1][1] == 500.0
    assert all(a < b for a, b in groups)
    assert all(g1[1] == g2[0] for g1, g2 in zip(groups, groups[1:]))
