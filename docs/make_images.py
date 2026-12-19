"""Makes the README images: styles.jpg (the numbered style sheet) and demo.webp (four styles in motion).

    python docs/make_images.py
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "video-captions" / "scripts"))

from common import FONTS  # noqa: E402
from draw import Painter  # noqa: E402
from plan import Geometry, chin_cards  # noqa: E402
from preview import Frame, _glass_under, _over, backdrop, gallery  # noqa: E402

LINE = "Every word lights up as it is said"
DEMO = ["glass", "bold", "box", "neon"]
FPS = 15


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


def sheet(out):
    tmp = HERE / "styles.png"
    gallery(tmp, lang="en")
    Image.open(tmp).convert("RGB").save(out, quality=88, optimize=True)
    tmp.unlink()
    print("wrote", out)


if __name__ == "__main__":
    sheet(HERE / "styles.jpg")
    demo(HERE / "demo.webp")
