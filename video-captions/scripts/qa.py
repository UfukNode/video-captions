"""Checks a finished render: the gap between every shown caption and the jaw, captions moved onto the face, the rules
of the subtitle cues, the safe area, and a sheet of frames from the output at the tightest moments, cropped around
the caption at half size (small thumbnails hide 15-20 px problems)."""
import subprocess

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from common import FONTS, ffmpeg, short_clock
from plan import chin_gaps, face_hits


def _grab(path, t, w, h):
    run = subprocess.run([ffmpeg(), "-v", "error", "-nostdin", "-ss", f"{max(0.0, t):.3f}", "-i", str(path),
                          "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True)
    if len(run.stdout) < w * h * 3:
        return None
    return np.frombuffer(run.stdout[:w * h * 3], np.uint8).reshape(h, w, 3)


def check(video, cards, track, geo, out_path, sheet_path, cps_limit=17):
    report, problems = [], []
    gaps = chin_gaps(cards, track, geo) if track else []
    worst = []
    if gaps:
        g = np.array([x[1] for x in gaps])
        touching = int((g < 0).sum())
        close = int((g < 8).sum())
        report.append(f"jaw-to-caption gap over {len(g)} checks: min {g.min():.0f} px, 5th pct "
                      f"{np.percentile(g, 5):.0f}, median {np.median(g):.0f}; on the face {touching}, closer than 8 px {close}")
        if touching:
            problems.append(f"caption on the jaw in {touching} checks")
        order = sorted(gaps, key=lambda x: x[1])
        for t, gap in order:
            if all(abs(t - w[0]) > 1.0 for w in worst):
                worst.append((t, gap))
            if len(worst) == 4:
                break
    hits = face_hits(cards, track, geo) if track else []
    if hits:
        on = {id(c) for _, c in hits}
        report.append(f"over the face: {len(on)} captions placed at the top, middle or bottom overlap the face "
                      f"({len(hits)} checks); say so, or choose a place clear of it")
        for t, _ in hits:
            if len(worst) < 6 and all(abs(t - w[0]) > 1.0 for w in worst):
                worst.append((t, "face"))
    fast = []
    for c in cards:
        if c["cx"] - c["box_w"] / 2 < 0 or c["cx"] + c["box_w"] / 2 > geo.W:
            problems.append(f"{short_clock(c['in'])} caption wider than the frame: {' / '.join(r['words'][0] for r in c['rows'])}")
        if c.get("kind") == "cue":
            for r in c["rows"]:
                n = len(" ".join(r["words"]))
                if n > geo.cpl:
                    problems.append(f"{short_clock(c['in'])} row of {n} characters (limit {geo.cpl})")
            chars = sum(len(" ".join(r["words"])) for r in c["rows"])
            dur = c["out"] - c["in"]
            if dur > 0 and chars / dur > cps_limit + 0.5:
                fast.append((chars / dur, c["in"]))
            if dur > 7.05:
                problems.append(f"{short_clock(c['in'])} cue {dur:.1f} s long (max 7)")
    if fast:
        top = ", ".join(f"{cps:.0f} at {short_clock(t)}" for cps, t in sorted(fast, reverse=True)[:3])
        report.append(f"fast cues: {len(fast)} above the reading-speed guide of {cps_limit} characters/s (fastest {top}); "
                      f"speech sets the pace, shorten the words only if asked")
    places = {}
    for c in cards:
        places[c.get("place", "?")] = places.get(c.get("place", "?"), 0) + 1
    report.append("placements: " + ", ".join(f"{k} {v}" for k, v in sorted(places.items())))

    # the sheet: the tightest moments, then evenly spread ones
    shown = [((c["in"] + c["out"]) / 2, None) for c in cards if c["out"] - c["in"] > 0.4]
    picks = list(worst)
    if shown:
        for idx in np.linspace(0, len(shown) - 1, min(len(shown), 8 - len(picks) + 2)).astype(int):
            t = shown[idx][0]
            if all(abs(t - p[0]) > 1.5 for p in picks) and len(picks) < 8:
                picks.append((t, None))
    picks.sort(key=lambda x: x[0])
    tile_w = min(960, video.w // 2)
    font = ImageFont.truetype(str(FONTS / "Inter-SemiBold.ttf"), 22)
    tiles = []
    for t, gap in picks:
        img = _grab(out_path, t, video.w, video.h)
        if img is None:
            continue
        c = min(cards, key=lambda q: 0 if q["in"] <= t < q["out"] else min(abs(q["in"] - t), abs(q["out"] - t)))
        y_mid = c["top"] + c["box_h"] / 2
        span = int(min(video.h, max(geo.ph * 6, 0.42 * video.h)))
        y0 = int(min(max(0, y_mid - span * 0.62), video.h - span))
        crop = Image.fromarray(img[y0:y0 + span])
        scale = tile_w / video.w
        crop = crop.resize((tile_w, max(1, int(span * scale))), Image.LANCZOS)
        d = ImageDraw.Draw(crop)
        label = short_clock(t) + ("  over the face" if gap == "face" else f"  gap {gap:.0f} px" if gap is not None
                                  else "")
        d.rectangle([0, 0, d.textlength(label, font=font) + 16, 32], fill=(0, 0, 0))
        d.text((8, 4), label, font=font, fill=(255, 220, 0) if gap is not None else (255, 255, 255))
        tiles.append(crop)
    if tiles:
        cols = 2
        rows = (len(tiles) + cols - 1) // cols
        th = max(t.height for t in tiles)
        sheet = Image.new("RGB", (cols * tile_w + (cols - 1) * 8, rows * th + (rows - 1) * 8), (40, 40, 40))
        for i, tile in enumerate(tiles):
            sheet.paste(tile, ((i % cols) * (tile_w + 8), (i // cols) * (th + 8)))
        sheet.save(sheet_path)
        report.append(f"check sheet: {sheet_path} ({len(tiles)} frames at half size, tightest moments in yellow)")
    return report, problems
