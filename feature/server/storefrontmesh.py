"""Raised letters on storefront boards, baked into the near building mesh."""

from functools import lru_cache
import json
from pathlib import Path
import unicodedata

from PIL import Image, ImageDraw, ImageFont, features

import storefrontlocale


FONT_DIR = Path(__file__).with_name("storefront-fonts")
DEPTH = 0.08
LETTER_OFFSET = 0.004
MAX_LABEL_LENGTH = 80
MAX_LETTER_QUADS = 384
JOINERS = "\u200c\u200d"
UV = ((0.002, 0.995), (0.012, 0.995), (0.012, 0.999), (0.002, 0.999))
INK = (255, 249, 228, 255)
COLORS = {
    "bakery": (101, 44, 25), "pharmacy": (18, 91, 66), "bar": (87, 28, 54),
    "pub": (45, 68, 42), "cafe": (72, 46, 35), "restaurant": (116, 33, 30),
    "fast_food": (125, 43, 28), "supermarket": (30, 66, 111), "convenience": (26, 79, 97),
    "townhall": (82, 62, 41), "police": (30, 50, 100), "hospital": (30, 91, 115),
}
CJK_LANGUAGES = {"JP": "ja", "KR": "ko", "CN": "zh-Hans", "TW": "zh-Hant", "HK": "zh-HK", "MO": "zh-HK"}


@lru_cache(maxsize=1)
def _fonts():
    try:
        entries = json.loads((FONT_DIR / "coverage.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        return ()
    shaping = features.check_feature("raqm") and features.check_feature("fribidi")
    fonts = []
    for entry in entries:
        if entry.get("requires_shaping", False) and not shaping:
            continue
        support = frozenset(code for low, high in entry["ranges"] for code in range(low, high + 1))
        try:
            font = ImageFont.truetype(str(FONT_DIR / entry["file"]), 40, index=entry.get("index", 0))
        except OSError:
            continue
        fonts.append((font, support, entry.get("countries", ())))
    return tuple(fonts)


@lru_cache(maxsize=1)
def _shaped_labels():
    """Fixed category headings for Pillow builds without complex text layout."""
    try:
        return json.loads((FONT_DIR / "shaped-labels.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}


def _rectangles(mask):
    """Merge exactly matching runs on consecutive rows into one letter rectangle."""
    width, height = mask.size
    pixels = mask.tobytes()
    active = {}
    rects = []
    for y in range(height):
        row = b"\0" + pixels[y * width:(y + 1) * width] + b"\0"
        edges = [x for x in range(width + 1) if (row[x] >= 128) != (row[x + 1] >= 128)]
        runs = set(zip(edges[::2], edges[1::2]))
        for left, right in sorted(active.keys() - runs):
            rects.append((left, active.pop((left, right)), right, y))
        for run in runs:
            active.setdefault(run, y)
    rects.extend((left, start, right, height) for (left, right), start in sorted(active.items()))
    return tuple(rects)


@lru_cache(maxsize=256)
def letters(label, country=None):
    """A bounded rectangle mesh in glyph-space, or None if the text cannot be drawn."""
    label = unicodedata.normalize("NFC", " ".join(label.split()))
    label = "".join(c for c in label if not unicodedata.category(c).startswith("C") or c in JOINERS)
    if len(label) > MAX_LABEL_LENGTH:
        label = label[:MAX_LABEL_LENGTH - 1].rstrip() + "…"
    codes = {ord(c) for c in label if c not in JOINERS}
    if not codes or not any(c.isalnum() for c in label):
        return None
    matches = [(font, countries) for font, support, countries in _fonts() if codes <= support]
    if not matches:
        return _shaped_labels().get(label)
    font, countries = next((row for row in matches if country in row[1]), matches[0])
    language = CJK_LANGUAGES.get(country) if countries and country in CJK_LANGUAGES else None
    if font.layout_engine != ImageFont.Layout.RAQM:
        language = None
    left, top, right, bottom = font.getbbox(label, language=language)
    if right <= left or bottom <= top:
        return None
    image = Image.new("L", (right - left, bottom - top))
    ImageDraw.Draw(image).text((-left, -top), label, 255, font=font, language=language)
    if image.getbbox() is None:
        return None
    image = image.crop(image.getbbox())
    width, height = image.size
    for max_height in (24, 18, 14, 11):
        scale = min(1.0, max_height / height, 264 / width)
        size = (max(1, round(width * scale)), max(1, round(height * scale)))
        rects = _rectangles(image.resize(size, Image.Resampling.LANCZOS))
        if rects and len(rects) <= MAX_LETTER_QUADS:
            return width / height, *size, rects
    return None


def display_label(poi, country=None):
    """Choose mapped text when the installed fonts cover it, then a category heading."""
    labels = (
        storefrontlocale.label(poi.category, country, local_name=getattr(poi, "local_name", ""), name=poi.name,
                               names=poi.names, brand=poi.brand),
        storefrontlocale.generic_label(poi.category, country),
        storefrontlocale.generic_label(poi.category, "US"),
    )
    return next((label for label in labels if letters(label, country)), "")


def append(mesh, sign, material, country=None):
    """Append the panel and raised lettering using the building mesh's vertex-colour material."""
    aspect, width_px, height_px, rects = letters(sign.label, country)
    x, y, z = sign.center
    dx, dy = sign.direction
    half_width, half_height = sign.width / 2, sign.height / 2
    panel = (material, COLORS.get(sign.category, (42, 62, 76)) + (255,))
    ink = (material, INK)

    def point(u, v, depth):
        return x + dx * u + dy * depth, y + dy * u - dx * depth, z + v

    a, b, c, d = (point(u, v, DEPTH) for u, v in ((-half_width, -half_height), (half_width, -half_height),
                                                 (half_width, half_height), (-half_width, half_height)))
    e, f, g, h = (point(u, v, -DEPTH) for u, v in ((-half_width, -half_height), (half_width, -half_height),
                                                  (half_width, half_height), (-half_width, half_height)))
    for corners in ((a, b, c, d), (e, f, b, a), (b, f, g, c), (d, c, g, h), (e, a, d, h)):
        mesh.quad(*corners, *UV, panel)

    height = min(sign.height * 0.68, sign.width * 0.88 / aspect)
    width = height * aspect
    front = DEPTH + LETTER_OFFSET
    for left, top, right, bottom in rects:
        u0, u1 = (left / width_px - 0.5) * width, (right / width_px - 0.5) * width
        v0, v1 = (0.5 - bottom / height_px) * height, (0.5 - top / height_px) * height
        mesh.quad(point(u0, v0, front), point(u1, v0, front), point(u1, v1, front), point(u0, v1, front), *UV, ink)
