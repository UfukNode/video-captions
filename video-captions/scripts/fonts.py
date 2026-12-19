"""Fonts: loading a style's font at a size, and which letters a font file has (its cmap), so a word with a letter
the style's font lacks (a ₺, a Cyrillic word) is drawn with the fallback font instead of empty boxes."""
import struct
from functools import lru_cache
from pathlib import Path

from PIL import ImageFont

from common import FONTS


def font_path(name):
    """A bundled font by file name, or a path to the user's own font file."""
    p = Path(name)
    if p.is_file():
        return p
    q = FONTS / name
    if q.is_file():
        return q
    raise FileNotFoundError(f"font not found: {name}")


@lru_cache(maxsize=64)
def load(path, size):
    return ImageFont.truetype(str(path), int(size))


@lru_cache(maxsize=32)
def chars(path):
    """The code points a font maps to a glyph, or None if its cmap can't be read (then everything is assumed)."""
    try:
        data = Path(path).read_bytes()
        base = 0
        if data[:4] == b"ttcf":  # a collection: the first font
            base = struct.unpack(">I", data[12:16])[0]
        num = struct.unpack(">H", data[base + 4:base + 6])[0]
        cmap = None
        for i in range(num):
            rec = base + 12 + 16 * i
            tag, _, off, _ = struct.unpack(">4sIII", data[rec:rec + 16])
            if tag == b"cmap":
                cmap = off
        if cmap is None:
            return None
        n = struct.unpack(">H", data[cmap + 2:cmap + 4])[0]
        subtables = {}
        for i in range(n):
            pid, eid, off = struct.unpack(">HHI", data[cmap + 4 + 8 * i:cmap + 12 + 8 * i])
            subtables[(pid, eid)] = cmap + off
        for key in ((3, 10), (0, 6), (0, 4), (3, 1), (0, 3), (0, 1), (0, 0)):
            if key in subtables:
                got = _subtable(data, subtables[key])
                if got:
                    return frozenset(got)
        return None
    except (OSError, struct.error, IndexError):
        return None


def _subtable(data, at):
    fmt = struct.unpack(">H", data[at:at + 2])[0]
    out = set()
    if fmt == 4:
        seg2 = struct.unpack(">H", data[at + 6:at + 8])[0]
        seg = seg2 // 2
        ends = struct.unpack(f">{seg}H", data[at + 14:at + 14 + seg2])
        starts = struct.unpack(f">{seg}H", data[at + 16 + seg2:at + 16 + 2 * seg2])
        deltas = struct.unpack(f">{seg}h", data[at + 16 + 2 * seg2:at + 16 + 3 * seg2])
        ro_at = at + 16 + 3 * seg2
        ranges = struct.unpack(f">{seg}H", data[ro_at:ro_at + seg2])
        for k in range(seg):
            for c in range(starts[k], ends[k] + 1):
                if c == 0xFFFF:
                    continue
                if ranges[k] == 0:
                    g = (c + deltas[k]) & 0xFFFF
                else:
                    pos = ro_at + 2 * k + ranges[k] + 2 * (c - starts[k])
                    g = struct.unpack(">H", data[pos:pos + 2])[0]
                    if g:
                        g = (g + deltas[k]) & 0xFFFF
                if g:
                    out.add(c)
    elif fmt == 12:
        groups = struct.unpack(">I", data[at + 12:at + 16])[0]
        for k in range(groups):
            s, e, g = struct.unpack(">III", data[at + 16 + 12 * k:at + 28 + 12 * k])
            for c in range(s, e + 1):
                if g + (c - s):
                    out.add(c)
    elif fmt == 6:
        first, count = struct.unpack(">HH", data[at + 6:at + 10])
        ids = struct.unpack(f">{count}H", data[at + 10:at + 10 + 2 * count])
        out.update(first + i for i, g in enumerate(ids) if g)
    return out


def covers(path, text):
    have = chars(path)
    return have is None or all(ord(ch) in have or ch.isspace() for ch in text)
