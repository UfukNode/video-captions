from fractions import Fraction

import pytest

import fonts
import styles
from draw import Painter
from plan import Geometry, chin_cards
from text import align

TURKISH = "ÇĞİÖŞÜçğıöşüâî"


class Frame:
    """The parts of Video that Geometry reads."""

    def __init__(self, w=1080, h=1920):
        self.w, self.h, self.fps = w, h, Fraction(30)

    @property
    def portrait(self):
        return self.h > self.w * 1.2

    @property
    def wide(self):
        return self.w > self.h * 1.5


def test_twelve_styles_in_order():
    assert len(styles.ORDER) == len(set(styles.ORDER)) == 12
    assert styles.ORDER[:2] == ["glass", "classic"]
    with pytest.raises(ValueError):
        styles.get("nope")


@pytest.mark.parametrize("name", styles.ORDER)
def test_fonts_exist_and_cover_turkish(name):
    st = styles.get(name)
    main, fallback = fonts.font_path(st.font), fonts.font_path(st.fallback)
    assert main.is_file() and fallback.is_file()
    for ch in TURKISH:
        assert fonts.covers(main, ch) or fonts.covers(fallback, ch), f"{name}: no glyph for {ch}"


@pytest.mark.parametrize("name", styles.ORDER)
def test_colours(name):
    st = styles.get(name)
    for colour in ("yellow", "#ff3366", "00E5FF"):
        assert st.with_color(colour).name == name
    with pytest.raises(ValueError):
        st.with_color("not-a-colour")


@pytest.mark.parametrize("size", [(1080, 1920), (1920, 1080), (1080, 1080), (720, 1280)])
@pytest.mark.parametrize("name", styles.ORDER)
def test_geometry_fits_the_frame(name, size):
    geo = Geometry(Frame(*size), name, lang="tr")
    assert geo.max_w <= geo.W
    assert geo.safe_top < geo.safe_bottom <= geo.H
    assert geo.margin >= geo.stroke_px
    assert 12 <= geo.cpl <= 42
    row = geo.row(["kelime", "ŞİMDİ", "bir", "kelime"], [0, 1, 2, 3])
    for x, w, nx in zip(row["x"], row["wpx"], row["x"][1:]):
        assert nx >= x + w + geo.space - 1e-6  # words never touch


@pytest.mark.parametrize("name", styles.ORDER)
def test_chin_cards_stay_inside_the_width(name):
    geo = Geometry(Frame(), name, lang="tr")
    words = "Yapay zeka Bitcoin'i sıfırlayacak formülü gerçekten buldu mu acaba?".split()
    asr = [{"w": w, "s": 0.4 * i, "e": 0.4 * i + 0.3} for i, w in enumerate(words)]
    cards = chin_cards(align([[" ".join(words)]], asr), geo, duration=10)
    assert cards
    for c in cards:
        assert c["box_w"] <= geo.max_w + 1
        assert c["in"] < c["out"]
    if geo.st.chunk[0]:
        assert all(len(c["rows"][0]["words"]) <= geo.st.chunk[0] + 1 for c in cards)


@pytest.mark.parametrize("name", [n for n in styles.ORDER if styles.get(n).enter != "rise"])
def test_captions_that_follow_at_once_leave_no_blank_frame(name):
    """Between the chunks of a sentence some text is always fully there (or dimmed, in a dim style)."""
    st = styles.get(name)
    geo = Geometry(Frame(), name, lang="tr")
    lines = ["Yapay zeka Bitcoin'i", "sıfırlayacak formülü", "gerçekten buldu mu acaba?",
             "Bunu bugün birlikte", "adım adım konuşacağız."]
    words = " ".join(lines).split()
    asr = [{"w": w, "s": round(0.3 * i, 3), "e": round(0.3 * i + 0.25, 3)} for i, w in enumerate(words)]
    cards = chin_cards(align([lines], asr), geo, duration=12, karaoke=st.karaoke != "none")
    for c in cards:
        c["cx"], c["top"], c["place"], c["dy"] = geo.W / 2, 1300, "chin", 0
    assert all(c["joined"] for c in cards[:-1])  # one sentence spoken without a pause
    painter = Painter(cards, geo)
    least = st.dim if st.karaoke == "dim" else 1.0
    start, end = cards[0]["in"] + 0.25, cards[-1]["out"] - 0.2
    times = {start + i / 60 for i in range(int((end - start) * 60))}
    times |= {t for c in cards[1:] for t in (c["in"], c["in"] - 1e-4)}
    for t in sorted(times):
        shown = [item[1] * max(w[1] for row in item[6] for w in row) for item in painter.state(t)[1]]
        assert max(shown, default=0) >= least - 1e-6, f"{name}: faint or blank at {t:.3f} s"
