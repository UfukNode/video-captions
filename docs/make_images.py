"""Makes the README images: styles.jpg (the numbered style sheet), demo.webp (four styles in motion) and fonts.png
(the bundled fonts).

    python docs/make_images.py
"""
import re
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "video-captions" / "scripts"))

import styles  # noqa: E402
from common import FONTS  # noqa: E402
from draw import Painter  # noqa: E402
from plan import Geometry, chin_cards  # noqa: E402
from preview import Frame, _glass_under, _over, backdrop, gallery  # noqa: E402
from text import recase  # noqa: E402

LINE = "Every word lights up as it is said"
DEMO = ["glass", "bold", "box", "neon"]
FPS = 15
SAMPLE = ("Her kelime anında yanıyor", "Every word lights up  ·  ÇĞİÖŞÜ çğıöşü âîû  0123456789")


def demo(out, names=DEMO, w=540, h=960, crop=(340, 560)):
    words = LINE.split()
    starts = [0.35 + 0.34 * i for i in range(len(words))]
    line = {"t": LINE, "words": words, "s": starts, "ends": [s + 0.3 for s in starts],
            "em": [w in ("lights", "said") for w in words], "sent": 0, "line": 0}
    frame = Frame(w, h)
    base = backdrop(w, h)
    painters = []
    for name in names:
        geo = Geometry(frame, name, lang="en", mode="chin")
        cards = chin_cards([line], geo, duration=4.0)
        for c in cards:
            c["cx"], c["top"], c["place"], c["dy"] = w / 2, round(h * 0.45), "chin", 0
        painters.append((name, geo, Painter(cards, geo)))
    font = ImageFont.truetype(str(FONTS / "Inter-SemiBold.ttf"), 20)
    frames = []
    for n in range(int(3.6 * FPS)):
        t = n / FPS
        tiles = []
        for name, geo, p in painters:
            band = np.frombuffer(p.frame(t), np.uint8).reshape(p.bh, w, 4)
            img = base.copy()
            if p.glass:
                img = _glass_under(img, band, p.y0)
            img = Image.fromarray(_over(img, band, p.y0)[crop[0]:crop[1]])
            d = ImageDraw.Draw(img)
            d.text((14, 10), name, font=font, fill=(255, 255, 255))
            tiles.append(img)
        sheet = Image.new("RGB", (w * 2 + 4, (crop[1] - crop[0]) * 2 + 4), (28, 28, 32))
        for i, im in enumerate(tiles):
            sheet.paste(im, ((i % 2) * (w + 4), (i // 2) * (crop[1] - crop[0] + 4)))
        frames.append(sheet)
    frames[0].save(out, save_all=True, append_images=frames[1:], duration=int(1000 / FPS), loop=0, quality=82,
                   method=6)
    print("wrote", out)


def _fit(path, cap, text, width):
    """The font at the size whose capital H is `cap` px tall, smaller if `text` would be wider than `width`."""
    top, bottom = ImageFont.truetype(str(path), 100).getbbox("H")[1::2]
    size = round(100 * cap / (bottom - top))
    font = ImageFont.truetype(str(path), size)
    while font.getlength(text) > width and size > 8:
        size -= 1
        font = ImageFont.truetype(str(path), size)
    return font


def fonts(out, w=1600, row=124, top=150):
    """The bundled fonts, each with the styles that use it and a sample set in it, in its style's letter case."""
    files = []
    for st in styles.STYLES.values():
        if st.font not in files:
            files.append(st.font)
    img = Image.new("RGB", (w, top + row * len(files) + 36), (21, 22, 26))
    d = ImageDraw.Draw(img)
    label = ImageFont.truetype(str(FONTS / "Inter-SemiBold.ttf"), 30)
    small = ImageFont.truetype(str(FONTS / "Inter-SemiBold.ttf"), 21)
    grey = (150, 156, 164)
    d.text((56, 44), "Bundled fonts", font=ImageFont.truetype(str(FONTS / "Inter-Bold.ttf"), 46), fill=(255, 255, 255))
    d.text((56, 104), "All under the SIL Open Font License 1.1, all with the Turkish letters. Each sample is set in "
           "its font, in the letter case of its style.", font=small, fill=grey)
    x0 = 520
    for i, f in enumerate(files):
        y = top + i * row
        if i % 2 == 0:
            d.rectangle((0, y, w, y + row - 1), fill=(27, 28, 33))
        family, kind = ImageFont.truetype(str(FONTS / f), 20).getname()
        kind = re.sub(r"^\d+pt ", "", kind)  # TikTok Sans instances are named "36pt Bold"
        d.text((56, y + 30), family if kind == "Regular" else f"{family} {kind}", font=label, fill=(255, 255, 255))
        users = [s for s in styles.STYLES.values() if s.font == f]
        d.text((56, y + 74), " · ".join(s.name for s in users), font=small, fill=grey)
        text = recase(SAMPLE[0], users[0].case, "tr")
        d.text((x0, y + 62), text, font=_fit(FONTS / f, 40, text, w - x0 - 56), fill=(255, 255, 255), anchor="ls")
        d.text((x0, y + 100), SAMPLE[1], font=_fit(FONTS / f, 17, SAMPLE[1], w - x0 - 56), fill=(184, 189, 196),
               anchor="ls")
    img.save(out, optimize=True)
    print("wrote", out)


def sheet(out):
    tmp = HERE / "styles.png"
    gallery(tmp, lang="en")
    Image.open(tmp).convert("RGB").save(out, quality=88, optimize=True)
    tmp.unlink()
    print("wrote", out)


if __name__ == "__main__":
    sheet(HERE / "styles.jpg")
    demo(HERE / "demo.webp")
    fonts(HERE / "fonts.png")
