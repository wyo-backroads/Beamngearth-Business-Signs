"""Build the installer ZIP from a clean checkout of the supported BeamNG.Earth tag."""

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import zipfile


ROOT = Path(__file__).resolve().parents[1]
BASE_VERSION = "1.10.1-beta"
BASE_COMMIT = "f51896ff721c267595cdbfd7659354c3f894bb99"
CORE = Path("mod/beamng_earth/lua/ge/extensions/beamngEarth/core.lua")
GAZETTEER = Path("mod/beamng_earth/ui/ui-vue/mods/beamngEarth/maplayers.js")
BASE_FILES = (
    "VERSION", "LICENSE", "CREDITS.md", "apppaths.py", "bmplaunch.py", "gameinstall.py", "install.py",
    "launcher.py", "modtextures.py",
)
ADDON_FILES = ("addon.py", "Install.cmd", "Play.cmd", "Uninstall.cmd", "README.md", "LICENSE")


def build(base, output):
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=base, text=True).strip()
    if commit != BASE_COMMIT or (base / "VERSION").read_text().strip() != BASE_VERSION:
        raise ValueError(f"Expected the BeamNG.Earth v{BASE_VERSION} tag ({BASE_COMMIT}).")
    git_status = subprocess.check_output(["git", "status", "--porcelain", "--", "server", *BASE_FILES, CORE, GAZETTEER],
                                         cwd=base, text=True)
    if git_status.strip():
        raise ValueError("The BeamNG.Earth checkout has changes in files used by the bundle.")

    with tempfile.TemporaryDirectory(prefix="storefront-release-") as tmp:
        runtime = Path(tmp) / "runtime"
        server = runtime / "server"
        shutil.copytree(base / "server", server, ignore=shutil.ignore_patterns("tests", "__pycache__"))
        for name in BASE_FILES:
            shutil.copy2(base / name, runtime / name)
        (runtime / GAZETTEER).parent.mkdir(parents=True)
        shutil.copy2(base / GAZETTEER, runtime / GAZETTEER)
        subprocess.run(["git", "apply", "--whitespace=error", ROOT / "feature" / "beamng-earth.patch"],
                       cwd=runtime, check=True)
        shutil.copytree(ROOT / "feature" / "server", server, dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns("__pycache__"))

        signature = hashlib.sha256((base / CORE).read_bytes().replace(b"\r\n", b"\n")).hexdigest()
        manifest = {"id": "beamng-earth-storefront-signs", "base_version": BASE_VERSION,
                    "base_commit": BASE_COMMIT, "core_sha256": [signature]}
        output.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
            for name in ADDON_FILES:
                archive.write(ROOT / name, name)
            archive.writestr("runtime.json", json.dumps(manifest, indent=2) + "\n")
            for path in sorted(runtime.rglob("*")):
                if path.is_file():
                    archive.write(path, path.relative_to(runtime.parent).as_posix())
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path, help="clean BeamNG.Earth v1.10.1-beta Git checkout")
    parser.add_argument("--out", type=Path, default=ROOT / "dist" / "BeamNG-Earth-Storefront-Signs-Installer.zip")
    args = parser.parse_args()
    output = build(args.base.resolve(), args.out.resolve())
    print(f"{output} ({output.stat().st_size / 2**20:.1f} MiB)")


if __name__ == "__main__":
    main()
