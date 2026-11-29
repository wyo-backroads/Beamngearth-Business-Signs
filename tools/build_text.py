#!/usr/bin/env python3
"""Build the game add-on's font geometry and country names using Pillow with RAQM."""

import argparse
import hashlib
import json
import math
from pathlib import Path
import shutil
import sys
from urllib.request import urlopen

from PIL import Image, ImageDraw, ImageFont, features

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "feature" / "server"
FONT_DIR = SOURCE / "storefront-fonts"
SIGN_FONTS = ROOT / "tools" / "fonts"
ASSETS = ROOT / "mod" / "art" / "businessSigns"
COUNTRIES_URL = ("https://raw.githubusercontent.com/nvkelso/natural-earth-vector/v5.1.2/"
                 "geojson/ne_110m_admin_0_countries.geojson")
COUNTRIES_HASH = "6866c877d39cba9c357620878839b336d569f8c662d3cfab4cb1dbe2d39c977f"
ALPHABET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz-_"
MAX_RECTS = 384

sys.path.insert(0, str(SOURCE))
from storefrontlocale import TRANSLATIONS, language_for  # noqa: E402


def rectangles(image):
    """Merge matching horizontal runs across consecutive scanlines."""
    width, height = image.size
    pixels = image.tobytes()
    active, result = {}, []
    for y in range(height):
        row = b"\0" + pixels[y * width:(y + 1) * width] + b"\0"
        edges = [x for x in range(width + 1) if (row[x] >= 128) != (row[x + 1] >= 128)]
        current = set(zip(edges[::2], edges[1::2]))
        for left, right in sorted(active.keys() - current):
            result.append((left, active.pop((left, right)), right, y))
        for run in current:
            active.setdefault(run, y)
    result.extend((left, start, right, height) for (left, right), start in sorted(active.items()))
    return result


def rasterize(font, value):
    """A cropped grayscale mask and its bearings from the baseline origin."""
    left, top, right, bottom = font.getbbox(value, anchor="ls")
    if right <= left or bottom <= top:
        return None
    image = Image.new("L", (right - left, bottom - top))
    ImageDraw.Draw(image).text((-left, -top), value, 255, font=font, anchor="ls")
    box = image.getbbox()
    if box is None:
        return None
    return image.crop(box), left + box[0], top + box[1]


def load_font(entry, size, layout_engine):
    font = ImageFont.truetype(str(entry["file"]), size, layout_engine=layout_engine)
    if "weight" in entry:
        font.set_variation_by_axes([entry["weight"]])
    return font


def glyphs(coverage):
    """Bake simple glyphs as compact rectangle runs, ordered by preferred font."""
    result = {}
    for entry in coverage:
        if entry.get("requires_shaping"):
            continue
        font = load_font(entry, 18, ImageFont.Layout.BASIC)
        for low, high in entry["ranges"]:
            for code in range(low, high + 1):
                if str(code) in result:
                    continue
                char = chr(code)
                if not char.isprintable():
                    continue
                shape = rasterize(font, char)
                if shape is None:
                    continue
                image, x, y = shape
                rects = rectangles(image)
                if not rects:
                    continue
                encoded = "".join(ALPHABET[coordinate] for rect in rects for coordinate in rect)
                result[str(code)] = [round(font.getlength(char), 2), x, y, encoded]
    return result


def headings(coverage):
    """Shape complete category names so ligatures and right-to-left text work in the game."""
    fonts = []
    for entry in coverage:
        font = load_font(entry, 38, ImageFont.Layout.RAQM)
        codes = {code for low, high in entry["ranges"] for code in range(low, high + 1)}
        fonts.append((font, codes))
    result = {}
    for value in sorted({label for row in TRANSLATIONS.values() for label in row.values()}):
        codes = {ord(char) for char in value if char not in "\u200c\u200d"}
        font = next((font for font, covered in fonts if codes <= covered), None)
        if font is None:
            raise ValueError(f"No font covers {value!r}")
        image, _, _ = rasterize(font, value)
        for height in (22, 18, 15, 12):
            scale = min(1, height / image.height, 240 / image.width)
            size = (max(1, round(image.width * scale)), max(1, round(image.height * scale)))
            rects = rectangles(image.resize(size, Image.Resampling.LANCZOS))
            if 0 < len(rects) <= MAX_RECTS:
                result[value] = {"width": size[0], "height": size[1], "rects": rects}
                break
        else:
            raise ValueError(f"Could not fit {value!r} into {MAX_RECTS} quads")
    return result


def country_data(data):
    """Country-name aliases plus coarse polygons used when the status bar has no country yet."""
    aliases = {}
    regions = []
    codes = {}
    for feature in data["features"]:
        props = feature["properties"]
        code = props["ISO_A2_EH"]
        if len(code) != 2:
            continue
        language = language_for(code)
        codes[code] = language
        for key in ("ADMIN", "NAME", "NAME_LONG", "FORMAL_EN", "NAME_CIAWF", "BRK_NAME", "NAME_ALT"):
            if isinstance(props[key], str):
                aliases[props[key]] = language
        for key, value in props.items():
            if key.startswith("NAME_") and len(key) in (7, 8) and isinstance(value, str):
                aliases[value] = language
        geom = feature["geometry"]
        polygons = [geom["coordinates"]] if geom["type"] == "Polygon" else geom["coordinates"]
        for polygon in polygons:
            points = [(round(lon, 3), round(lat, 3)) for lon, lat in polygon[0][:-1]]
            x, y = zip(*points)
            area = abs(math.fsum(x[i - 1] * y[i] - y[i - 1] * x[i] for i in range(len(x))))
            regions.append((area, [language, min(x), min(y), max(x), max(y), [v for p in points for v in p]]))
    # Distinguish cases where a commonly displayed name is unclear or the shape is too small for this dataset.
    aliases.update({"Republic of Korea": "ko", "Korea, Republic of": "ko", "South Korea": "ko",
                    "North Korea": "ko", "Hong Kong": "zh-hant", "香港": "zh-hant",
                    "Macau": "zh-hant", "Macao": "zh-hant", "澳門": "zh-hant", "澳门": "zh-hant",
                    "Andorra": "ca", "Monaco": "fr", "Singapore": "en", "San Marino": "it",
                    "Liechtenstein": "de", "Vatican City": "it", "Türkiye": "tr", "Taiwan": "zh-hant",
                    "United States of America": "en", "United States": "en", "Canada": "en"})
    codes.update({code: language_for(code) for code in
                  (a + b for a in "ABCDEFGHIJKLMNOPQRSTUVWXYZ" for b in "ABCDEFGHIJKLMNOPQRSTUVWXYZ")
                  if language_for(code) != "en"})
    return {"names": aliases, "codes": codes, "regions": [region for _, region in sorted(regions)]}


def write_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--countries", type=Path, help="use a local copy of the pinned Natural Earth GeoJSON")
    args = parser.parse_args()
    if not features.check_feature("raqm"):
        parser.error("Pillow must include RAQM to shape category headings")
    ASSETS.mkdir(parents=True, exist_ok=True)
    if args.countries:
        geography = args.countries.read_bytes()
    else:
        with urlopen(COUNTRIES_URL, timeout=30) as response:
            geography = response.read()
    if hashlib.sha256(geography).hexdigest() != COUNTRIES_HASH:
        parser.error("Natural Earth GeoJSON has a different checksum")
    preferred = json.loads((SIGN_FONTS / "RobotoCondensed.json").read_bytes())
    fallback = json.loads((FONT_DIR / "coverage.json").read_bytes())
    coverage = [dict(preferred, file=SIGN_FONTS / preferred["file"])]
    coverage.extend(dict(entry, file=FONT_DIR / entry["file"]) for entry in fallback)
    write_json(ASSETS / "countries.json", country_data(json.loads(geography)))
    write_json(ASSETS / "glyphs.json", glyphs(coverage))
    write_json(ASSETS / "headings.json", {"labels": TRANSLATIONS, "shapes": headings(coverage)})
    shutil.copyfile(FONT_DIR / "OFL.txt", ASSETS / "FONT-OFL.txt")
    shutil.copyfile(SIGN_FONTS / "RobotoCondensed-OFL.txt", ASSETS / "RobotoCondensed-OFL.txt")


if __name__ == "__main__":
    main()
