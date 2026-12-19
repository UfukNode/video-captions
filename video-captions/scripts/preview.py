"""A sheet with every caption style, numbered, so the user can pick one by number or name. On a frame of their video
with one of their own caption lines (placed under the chin when the chin track exists), or, before any video, on a
plain studio backdrop with a sample line."""
import math
import subprocess

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

import styles
from common import FONTS, ffmpeg, read_json, say
from draw import Painter
from encode import GLASS_BLUR, GLASS_DIM, GLASS_SAT
from plan import Geometry, chin_cards

try:
    import cv2
except ImportError:
    cv2 = None

SAMPLES = {"tr": "Her kelime anında yanıyor", "en": "Every word lights up"}


class Frame:
    """Stands in for a Video when there is no video: just the frame size."""

    def __init__(self, w=1080, h=1920):
        self.w, self.h = w, h

    @property
    def portrait(self):
        return self.h > self.w * 1.2

    @property
    def wide(self):
        return self.w > self.h * 1.5


def backdrop(w, h):
    """A dark studio-like gradient with two soft lights: shows every style fairly, bright text and dark boxes."""
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    top, bottom = np.array([44, 52, 70], np.float32), np.array([18, 20, 27], np.float32)
    g = (yy / h)[..., None]
    img = top * (1 - g) + bottom * g
    for cx, cy, r, col, s in ((0.2, 0.35, 0.55, (210, 150, 90), 0.35), (0.85, 0.62, 0.5, (70, 150, 170), 0.3)):
        d = ((xx - cx * w) ** 2 + (yy - cy * h) ** 2) / (r * max(w, h)) ** 2
        img += np.exp(-d * 3)[..., None] * np.array(col, np.float32) * s
    rng = np.random.default_rng(7)
    img += rng.normal(0, 2.0, img.shape).astype(np.float32)
    return np.clip(img, 0, 255).astype(np.uint8)


def grab(video, t):
    run = subprocess.run([ffmpeg(), "-v", "error", "-nostdin", "-ss", f"{max(0.0, t):.3f}", "-i", str(video.path),
                          "-frames:v", "1", "-vf", f"scale={video.w}:{video.h},setsar=1", "-f", "rawvideo",
                          "-pix_fmt", "rgb24", "-"], capture_output=True)
    n = video.w * video.h * 3
    if len(run.stdout) < n:
        return None
    return np.frombuffer(run.stdout[:n], np.uint8).reshape(video.h, video.w, 3).copy()


def _glass_under(img, band, y0):
    """What the encoder does under a glass pill: blur, dim and desaturate the picture where the band is."""
    a = band[..., 3].astype(np.float32) / 255
    if not a.any():
        return img
    k = img.shape[1] / 1080
    part = img[y0:y0 + band.shape[0]].astype(np.float32)
    sigma = max(2.0, GLASS_BLUR * k)
    blurred = cv2.GaussianBlur(part, (0, 0), sigma) if cv2 is not None else np.asarray(
        Image.fromarray(part.astype(np.uint8)).filter(ImageFilter.GaussianBlur(sigma)), np.float32)
    luma = blurred @ np.array([0.299, 0.587, 0.114], np.float32)
    dim = luma[..., None] * GLASS_DIM + (blurred - luma[..., None]) * GLASS_SAT
    m = np.clip(a / 0.6, 0, 1)[..., None]
    img[y0:y0 + band.shape[0]] = np.clip(part * (1 - m) + dim * m, 0, 255).astype(np.uint8)
    return img


def _over(img, band, y0):
    a = band[..., 3:4].astype(np.float32) / 255
    part = img[y0:y0 + band.shape[0]].astype(np.float32)
    img[y0:y0 + band.shape[0]] = np.clip(band[..., :3] * a + part * (1 - a), 0, 255).astype(np.uint8)
    return img


def _sample_line(work):
    """One of the user's own caption lines (3-4 words, 14-24 characters) with its timings, if transcribed."""
    try:
        from text import align, read_lines
        words = read_json(work / "words.json")["words"]
        groups = align(read_lines(work / "lines.txt"), words)
    except (OSError, KeyError, ValueError):
        return None
    good = [g for g in groups if 3 <= len(g["words"]) <= 4 and 14 <= len(g["t"]) <= 24]
    good = good or [g for g in groups if 2 <= len(g["words"]) <= 5]
    if not good:
        return None
    return good[len(good) // 3]


def gallery(out_path, video=None, work=None, lang="tr", names=None, tile_w=None, cols=None):
    names = names or styles.ORDER
    frame_size = Frame(video.w, video.h) if video is not None else Frame()
    W, H = frame_size.w, frame_size.h
    line = _sample_line(work) if (video is not None and work is not None) else None
    if line is None:
        text = SAMPLES.get(lang, SAMPLES["en"])
        ws = text.split()
        line = {"t": text, "words": ws, "s": [0.3 + 0.42 * i for i in range(len(ws))],
                "ends": [0.3 + 0.42 * i + 0.36 for i in range(len(ws))], "em": [False] * len(ws), "sent": 0,
                "line": 0}
    n_show = min(2, len(line["words"]) - 1)
    t = line["s"][n_show] + 0.22
    base = grab(video, t) if video is not None else None
    if base is None:
        base = backdrop(W, H)
    cx, top = W / 2, round(H * (0.56 if frame_size.portrait else 0.7))
    if work is not None and (work / "chin.json").exists():
        track = read_json(work / "chin.json")
        i = min(len(track["chin"]) - 1, int(t * track["rate"]))
        if track["chin"][i] is not None:
            top = int(track["chin"][i] + max(6, round(16 * min(W, H) / 1080)))
    tiles = []
    for name in names:
        st = styles.get(name)
        geo = Geometry(frame_size, st, lang=lang, mode="chin")
        cards = chin_cards([line], geo, duration=t + 5, karaoke=st.karaoke != "none")
        for c in cards:
            c["cx"], c["top"], c["place"], c["dy"] = cx, min(top, geo.safe_bottom - c["box_h"]), "chin", 0
        painter = Painter(cards, geo)
        band = np.frombuffer(painter.frame(t), np.uint8).reshape(painter.bh, W, 4)
        img = base.copy()
        if painter.glass:
            img = _glass_under(img, band, painter.y0)
        img = _over(img, band, painter.y0)
        shown = [c for c in cards if c["in"] <= t < max(c["out"], painter._until(cards.index(c)))] or cards
        tiles.append((name, img, shown[0]["top"] + shown[0]["box_h"] / 2, geo.ph))
    span = int(min(H, max(max(ph for *_, ph in tiles) * 3.2, 0.3 * H if frame_size.portrait else 0.45 * H)))
    crops = []
    for name, img, mid, _ in tiles:  # one height for every tile, so the sheet stays a grid
        y0 = int(min(max(0, mid - span * 0.55), H - span))
        crops.append((name, Image.fromarray(img[y0:y0 + span])))
    tiles = crops
    cols = cols or (3 if len(tiles) > 4 else len(tiles))
    tile_w = tile_w or (360 if frame_size.portrait else 480)
    font = ImageFont.truetype(str(FONTS / "Inter-SemiBold.ttf"), 22)
    small = []
    for i, (name, im) in enumerate(tiles, 1):
        im = im.resize((tile_w, max(1, round(im.height * tile_w / im.width))), Image.LANCZOS)
        d = ImageDraw.Draw(im)
        label = f"{names.index(name) + 1}  {name}"
        wl = d.textlength(label, font=font)
        d.rounded_rectangle([8, 8, 8 + wl + 20, 42], radius=10, fill=(0, 0, 0))
        d.text((18, 12), label, font=font, fill=(255, 255, 255))
        small.append(im)
    th = max(im.height for im in small)
    rows = math.ceil(len(small) / cols)
    gap = 6
    sheet = Image.new("RGB", (cols * tile_w + (cols - 1) * gap, rows * th + (rows - 1) * gap), (28, 28, 32))
    for i, im in enumerate(small):
        sheet.paste(im, ((i % cols) * (tile_w + gap), (i // cols) * (th + gap)))
    sheet.save(out_path)
    say(f"STYLES {out_path} ({len(small)} styles, {'on the video' if video is not None else 'sample line'})")
    return out_path
