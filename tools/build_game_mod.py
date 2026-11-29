"""Package the native Business Signs game mod for BeamNG.Earth's Add-ons menu."""

import argparse
import json
from pathlib import Path
import zipfile


ROOT = Path(__file__).resolve().parents[1]
MOD = ROOT / "mod"
FILENAME = "beamng-earth-business-signs.zip"
REQUIRED = (
    "scripts/beamngBusinessSigns/modScript.lua",
    "lua/ge/extensions/beamngBusinessSigns.lua",
    *(f"lua/ge/extensions/businessSigns/{module}.lua" for module in (
        "names", "places", "placement", "renderer", "text", "version",
    )),
    *(f"art/businessSigns/{filename}" for filename in (
        "countries.json", "catalogs/en.json", "main.materials.json", "FONT-OFL.txt",
        "RobotoCondensed-OFL.txt",
    )),
)


def build(output):
    files = {path.relative_to(MOD).as_posix(): path for path in MOD.rglob("*") if path.is_file()}
    missing = sorted(set(REQUIRED) - files.keys())
    if missing:
        raise ValueError(f"Missing game mod files: {', '.join(missing)}")
    locales = json.loads(files["art/businessSigns/countries.json"].read_bytes())["locales"]
    missing = sorted(f"art/businessSigns/catalogs/{locale}.json" for locale in locales
                     if f"art/businessSigns/catalogs/{locale}.json" not in files)
    if missing:
        raise ValueError(f"Missing localized sign catalogs: {', '.join(missing)}")
    files["LICENSE"] = ROOT / "LICENSE"
    output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for name, path in sorted(files.items()):
            archive.writestr(zipfile.ZipInfo(name), path.read_bytes(), compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    with zipfile.ZipFile(output) as archive:
        bad = archive.testzip()
        if bad:
            raise ValueError(f"Could not read {bad} back from {output}")
    print(f"{output} ({output.stat().st_size:,} bytes)")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "dist" / FILENAME)
    build(parser.parse_args().out)


if __name__ == "__main__":
    main()
