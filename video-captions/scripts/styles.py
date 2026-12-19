"""Caption styles: font, colours, how the spoken word is shown, outline, shadow, glow, background, motion and how
many words go on screen at once. Every size is a share of the text size ("em"), so a style looks the same at any
resolution.

Word highlighting (`karaoke`):
  dim     words not yet said are faint and light up as they are said
  color   the word being said takes the accent colour
  chip    the word being said sits on a rounded accent-coloured chip that slides from word to word
  marker  a highlighter stroke in the accent colour sweeps under the word being said, which turns dark
  reveal  each word appears as it is said
  none    all words show at once

Motion (`enter`): rise (fades in rising out of a slight blur), pop (grows in past full size and settles), bounce
(springier pop with a small tilt), fade, none.

`chunk` limits a chin caption to that many words and characters, for the punchy styles that show 1-3 words at a
time. In the bottom placement the subtitle rules decide the rows instead, and `bottom_size` caps the text size."""
from dataclasses import dataclass, field, replace

COLORS = {
    "yellow": "#FFD93D", "green": "#39FF14", "red": "#FF3B30", "orange": "#FF9F0A", "pink": "#FF4FD8",
    "purple": "#8B5CF6", "blue": "#2F80FF", "cyan": "#00E5FF", "white": "#FFFFFF", "black": "#111111",
    "gold": "#F2C46D", "lime": "#A6FF00",
}


def rgb(color):
    """'#RRGGBB', 'RRGGBB' or a name from COLORS as (r, g, b) in 0-1."""
    text = COLORS.get(str(color).strip().lower(), str(color).strip())
    text = text.lstrip("#")
    if len(text) == 3:
        text = "".join(ch * 2 for ch in text)
    if len(text) != 6 or any(ch not in "0123456789abcdefABCDEF" for ch in text):
        raise ValueError(f"unknown colour {color!r}: use a name ({', '.join(COLORS)}) or #RRGGBB")
    return tuple(int(text[i:i + 2], 16) / 255 for i in (0, 2, 4))


def luminance(c):
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


@dataclass(frozen=True)
class Style:
    name: str
    title: str
    look: str
    font: str
    fallback: str = "Inter-Bold.ttf"  # for letters the font doesn't have
    size: float = 1.0                 # text size against 52 px on a 1080 px short side
    case: str = "keep"                # keep, upper, lower
    text: str = "#FFFFFF"
    accent: str = "#FFD93D"
    emph: str = ""                    # colour of *marked* key words; empty: marks are ignored
    spoken_text: str = ""             # text colour of the word being said (marker style)
    karaoke: str = "color"
    dim: float = 0.45
    stroke: float = 0.0
    stroke_color: str = "#000000"
    shadow: tuple = ()                # (dx, dy, blur, alpha) in em
    glow: tuple = ()                  # (blur, alpha) in em, in the accent colour
    halo: tuple = ()                  # (blur, alpha[, spread]) in em: a soft dark cloud right behind the letters,
                                      # so text without an outline still reads over a white shirt or a bright sky;
                                      # spread thickens thin strokes before the blur
    back: str = ""                    # glass, label (opaque box per row), bar (translucent box per row)
    back_color: str = "#000000"
    back_alpha: float = 1.0
    radius: float = 0.25
    pad_x: float = 0.3
    pad_y: float = 0.12
    chip: tuple = (0.2, 0.07, 0.24)   # chip/marker padding x, y and corner radius in em
    word_pop: float = 1.0             # scale of the word being said
    enter: str = "rise"
    enter_from: float = 0.85          # start scale of pop/bounce
    tilt: float = 0.0                 # degrees of tilt a bounce may get
    chunk: tuple = (0, 0)             # (words, characters) at most per chin caption; 0: the lines as written
    spacing: float = 1.0              # word spacing against the font's space
    line_gap: float = 0.12            # gap between two rows in em
    bottom_size: float = 1.15         # cap on `size` in the bottom placement
    cycle: tuple = ()                 # accent colours taking turns caption by caption
    legacy: bool = False              # the original glass/classic geometry (pill-sized rows)
    tags: tuple = field(default=())

    def with_color(self, color):
        """The style with its accent (or, for styles without one, its text) in another colour."""
        c = "#%02X%02X%02X" % tuple(round(v * 255) for v in rgb(color))
        if self.back == "label":
            dark = luminance(rgb(c)) > 0.6
            return replace(self, back_color=c, text="#111111" if dark else "#FFFFFF")
        if self.karaoke in ("dim", "none", "reveal") and not self.glow:
            return replace(self, text=c)
        return replace(self, accent=c, cycle=(), emph=c if self.emph else "")


STYLES = {s.name: s for s in [
    Style("glass", "Glass", "dark frosted-glass pill, white text, words light up as they are said",
          "Inter-SemiBold.ttf", "Inter-SemiBold.ttf", karaoke="dim", back="glass", legacy=True,
          tags=("default", "calm", "premium")),
    Style("classic", "Classic", "bold white text, black outline, the word being said in yellow",
          "Inter-Bold.ttf", accent="#FFD60A", stroke=0.085, shadow=(0, 0.058, 0.077, 0.55), legacy=True,
          tags=("subtitles", "long videos")),
    Style("bold", "Bold", "big uppercase Montserrat Black, thick outline, yellow word, green key words, pops in",
          "Montserrat-Black.ttf", size=1.45, case="upper", accent="#FFD93D", emph="#39FF14", stroke=0.1,
          shadow=(0, 0.05, 0.06, 0.6), word_pop=1.08, enter="pop", chunk=(3, 15), bottom_size=1.1,
          tags=("business", "podcast", "viral")),
    Style("beast", "Beast", "chunky comic capitals, heavy outline and hard shadow, bouncy, a new colour each time",
          "Bangers-Regular.ttf", size=1.9, case="upper", accent="#FFE600", stroke=0.12,
          shadow=(0.05, 0.08, 0, 1.0), word_pop=1.12, enter="bounce", enter_from=0.55, tilt=4, chunk=(2, 12),
          spacing=1.1, bottom_size=1.25, cycle=("#FFE600", "#39FF14", "#FF3B5C"), tags=("hype", "challenge")),
    Style("box", "Box", "clean Poppins, the word being said on a sliding coloured chip",
          "Poppins-Bold.ttf", size=1.12, karaoke="chip", accent="#8B5CF6", shadow=(0, 0.03, 0.1, 0.45),
          chip=(0.16, 0.06, 0.22), enter="pop", enter_from=0.9, chunk=(4, 20), bottom_size=1.0,
          tags=("clean", "tutorial")),
    Style("marker", "Marker", "white text, a yellow highlighter sweeps under the word being said",
          "Montserrat-ExtraBold.ttf", size=1.2, karaoke="marker", accent="#FFE14D", spoken_text="#111111",
          stroke=0.06, shadow=(0, 0.04, 0.08, 0.55), chip=(0.12, 0.02, 0.1), enter="pop", enter_from=0.92,
          chunk=(3, 18), bottom_size=1.05,
          tags=("explainer", "education")),
    Style("label", "Label", "TikTok-style white box behind each line, dark text",
          "TikTokSans-Bold.ttf", size=1.08, karaoke="dim", dim=0.38, text="#111111", back="label",
          back_color="#FFFFFF", radius=0.3, pad_x=0.34, pad_y=0.14, enter="pop", enter_from=0.92, line_gap=0.06,
          bottom_size=1.0, tags=("native", "tiktok")),
    Style("minimal", "Minimal", "small lowercase TikTok Sans, soft shadow, each word appears as it is said",
          "TikTokSans-SemiBold.ttf", "Inter-SemiBold.ttf", size=0.98, case="lower", karaoke="reveal",
          shadow=(0, 0.03, 0.12, 0.6), halo=(0.1, 0.75), enter="none", bottom_size=0.95,
          tags=("aesthetic", "vlog", "2026")),
    Style("serif", "Serif", "elegant Instrument Serif italic, soft shadow, gold key words",
          "InstrumentSerif-Italic.ttf", "Inter-SemiBold.ttf", size=1.6, karaoke="dim", dim=0.6, emph="#F2C46D",
          shadow=(0, 0.03, 0.12, 0.75), halo=(0.12, 1.0, 0.05), enter="fade", chunk=(4, 22), spacing=1.25,
          bottom_size=1.35,
          tags=("luxury", "story", "editorial")),
    Style("neon", "Neon", "glowing italic capitals, the word being said lights up in neon",
          "Poppins-BlackItalic.ttf", size=1.3, case="upper", accent="#00E5FF", glow=(0.16, 0.85),
          halo=(0.1, 0.5), word_pop=1.06, enter="pop", chunk=(3, 14), spacing=1.35, bottom_size=1.05,
          tags=("tech", "gaming", "night")),
    Style("impact", "Impact", "one huge Anton word at a time, punched in, yellow key words",
          "Anton-Regular.ttf", size=2.4, case="upper", karaoke="none", emph="#FFD93D", stroke=0.05,
          shadow=(0, 0.04, 0.07, 0.75), enter="pop", enter_from=1.3, chunk=(1, 9), bottom_size=1.15,
          tags=("hook", "fast")),
    Style("subtitle", "Subtitle", "plain subtitles on a translucent dark bar, like YouTube or a TV channel",
          "Inter-SemiBold.ttf", "Inter-SemiBold.ttf", size=0.95, karaoke="none", back="bar", back_alpha=0.62,
          radius=0.14, pad_x=0.3, pad_y=0.12, enter="fade", line_gap=0.04, bottom_size=0.95,
          tags=("long videos", "tv", "accessible")),
]}

ORDER = list(STYLES)


def get(name):
    try:
        return STYLES[name]
    except KeyError:
        raise ValueError(f"unknown style {name!r}; styles: {', '.join(ORDER)}") from None


def describe_all():
    return "\n".join(f"{i:2d}. {s.name:9s} {s.look}" for i, s in enumerate(STYLES.values(), 1))
