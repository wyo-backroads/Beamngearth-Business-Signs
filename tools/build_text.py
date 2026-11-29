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
LABELS = Path(__file__).with_name("sign_labels.json")
DISTRICTS = Path(__file__).with_name("sign_districts.json")
COUNTRIES_URL = ("https://raw.githubusercontent.com/nvkelso/natural-earth-vector/v5.1.2/"
                 "geojson/ne_110m_admin_0_countries.geojson")
COUNTRIES_HASH = "6866c877d39cba9c357620878839b336d569f8c662d3cfab4cb1dbe2d39c977f"
MAX_RECTS = 384
CIVIC = {"townhall", "police", "hospital"}
NAME_COUNT = 20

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
    """A cropped grayscale mask of the complete label."""
    left, top, right, bottom = font.getbbox(value, anchor="ls")
    if right <= left or bottom <= top:
        return None
    image = Image.new("L", (right - left, bottom - top))
    ImageDraw.Draw(image).text((-left, -top), value, 255, font=font, anchor="ls")
    box = image.getbbox()
    if box is None:
        return None
    return image.crop(box)


def load_font(entry):
    font = ImageFont.truetype(str(entry["file"]), 38, layout_engine=ImageFont.Layout.RAQM)
    if "weight" in entry:
        font.set_variation_by_axes([entry["weight"]])
    return font


def headings(coverage, labels):
    """Shape complete category names so ligatures and right-to-left text work in the game."""
    fonts = []
    for entry in coverage:
        font = load_font(entry)
        codes = {code for low, high in entry["ranges"] for code in range(low, high + 1)}
        fonts.append((font, codes))
    result = {}
    for value in sorted({label for row in labels.values() for names in row.values() for label in names}):
        codes = {ord(char) for char in value if char not in "\u200c\u200d"}
        font = next((font for font, covered in fonts if codes <= covered), None)
        if font is None:
            raise ValueError(f"No font covers {value!r}")
        image = rasterize(font, value)
        if image is None:
            raise ValueError(f"No visible lettering for {value!r}")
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
    return {"names": aliases, "codes": codes, "locales": dict.fromkeys(TRANSLATIONS, True),
            "regions": [region for _, region in sorted(regions)]}


def write_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")


def sign_labels():
    names = json.loads(LABELS.read_bytes())
    districts = json.loads(DISTRICTS.read_bytes())
    if names.keys() != TRANSLATIONS.keys() or districts.keys() != names.keys():
        raise ValueError("Fictional sign locales do not match the supported languages")
    labels = {}
    for language, localized in names.items():
        defaults = TRANSLATIONS[language]
        if localized.keys() != defaults.keys() - CIVIC:
            raise ValueError(f"Incomplete fictional storefront labels for {language}")
        if len(districts[language]) != NAME_COUNT - 1 or len(set(districts[language])) != NAME_COUNT - 1:
            raise ValueError(f"Expected {NAME_COUNT - 1} distinct sign districts for {language}")
        names_by_type = {key: [defaults[key]] for key in sorted(CIVIC)}
        for category, label in localized.items():
            kind = defaults[category]
            if language == "en":
                variants = [f"{district} {kind}" for district in districts[language]]
            else:
                variants = [f"{kind} - {district}" for district in districts[language]]
            names_by_type[category] = [label, *variants]
            if len(set(names_by_type[category])) != NAME_COUNT:
                raise ValueError(f"Duplicate {category} signs for {language}")
        labels[language] = names_by_type
    return labels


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
    labels = sign_labels()
    write_json(ASSETS / "countries.json", country_data(json.loads(geography)))
    shapes = headings(coverage, labels)
    output = ASSETS / "catalogs"
    output.mkdir(exist_ok=True)
    for language, localized in labels.items():
        used = sorted({label for variants in localized.values() for label in variants})
        write_json(output / f"{language}.json", {"labels": localized, "shapes": {label: shapes[label] for label in used}})
    shutil.copyfile(FONT_DIR / "OFL.txt", ASSETS / "FONT-OFL.txt")
    shutil.copyfile(SIGN_FONTS / "RobotoCondensed-OFL.txt", ASSETS / "RobotoCondensed-OFL.txt")


if __name__ == "__main__":
    main()
