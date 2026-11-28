"""Install, run, or remove the BeamNG.Earth Storefront Signs companion."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import socket
import subprocess
import sys
import venv
import zipfile


HERE = Path(__file__).resolve().parent
TITLE = "BeamNG.Earth Storefront Signs"
INSTALL_ID = "beamng-earth-storefront-signs"
STATE = "installed.json"
DEFAULT_PORT = 47613
CORE = "lua/ge/extensions/beamngEarth/core.lua"
SCRIPTS = ("addon.py", "Play.cmd", "Uninstall.cmd", "README.md", "LICENSE")
SERVER_OPTIONS = (
    "--deshadow", "full", "--near-visual", "detail", "--airports", "on", "--sea", "on", "--trees", "on",
    "--buildings", "on", "--gas-stations", "on", "--update-check", "off",
)
DISCOVERY = """\
import json
import os
import apppaths
import install
import launcher

candidates = [launcher.steam_user_path(launcher.steam_launch_options()), apppaths.saved_user_dir()]
if launcher.IS_WIN:
    moved = apppaths.clean(launcher.windows_beamng_ini().get("userFolder"))
    if moved:
        candidates.extend((os.path.join(moved, "current"), moved))
candidates.extend(install.candidate_user_dirs())
print(json.dumps([path for path in candidates if path]))
"""


class AddonError(Exception):
    pass


def default_dir():
    if os.name == "nt":
        return Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local")) / TITLE
    return Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share")) / INSTALL_ID


def target(value):
    directory = Path(value).expanduser() if value else HERE if (HERE / STATE).is_file() else default_dir()
    return directory.parent.resolve() / directory.name


def read_json(path):
    with path.open(encoding="utf-8") as fp:
        return json.load(fp)


def installed(directory):
    if directory.is_symlink() or (directory.exists() and getattr(directory.lstat(), "st_reparse_tag", 0)):
        raise AddonError(f"The install directory must be a regular directory: {directory}")
    try:
        state = read_json(directory / STATE)
    except (OSError, ValueError) as error:
        raise AddonError(f"No {TITLE} installation found at {directory}.") from error
    if not isinstance(state, dict) or state.get("id") != INSTALL_ID:
        raise AddonError(f"The directory is not managed by this installer: {directory}")
    return state


def manifest(root):
    try:
        info = read_json(root / "runtime.json")
    except FileNotFoundError as error:
        raise AddonError("Use the installer ZIP from Releases. The source checkout needs a runtime bundle.") from error
    if info.get("id") != INSTALL_ID:
        raise AddonError("The runtime manifest is for a different add-on.")
    return info


def python_path(directory):
    return directory / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def mod_hashes(user_dir):
    mods = user_dir / "mods"
    unpacked = mods / "unpacked" / "beamng_earth" / CORE
    packed = mods / "beamng_earth.zip"
    hashes = []
    if unpacked.is_file():
        hashes.append(hashlib.sha256(unpacked.read_bytes().replace(b"\r\n", b"\n")).hexdigest())
    if packed.is_file():
        try:
            with zipfile.ZipFile(packed) as archive:
                content = archive.read(CORE)
        except (zipfile.BadZipFile, KeyError) as error:
            raise AddonError(f"Cannot read the BeamNG.Earth game mod: {packed}") from error
        hashes.append(hashlib.sha256(content.replace(b"\r\n", b"\n")).hexdigest())
    return hashes


def check_mod(user_dir, info):
    hashes = mod_hashes(user_dir)
    if len(hashes) > 1:
        raise AddonError(f"Two BeamNG.Earth game mod copies were found under {user_dir / 'mods'}. Use a profile with one copy.")
    if not hashes or hashes[0] not in info["core_sha256"]:
        raise AddonError(f"The BeamNG.Earth {info['base_version']} game mod was not found in {user_dir}. "
                         "Run the matching BeamNG.Earth launcher once, close it, then retry.")


def game_user_dir(value, runtime, info):
    if value:
        user_dir = Path(value.strip('"')).expanduser().resolve()
        check_mod(user_dir, info)
        return user_dir
    result = subprocess.run([sys.executable, "-c", DISCOVERY], cwd=runtime, capture_output=True, text=True, check=True)
    candidates = json.loads(result.stdout)
    for entry in candidates:
        user_dir = Path(entry).resolve()
        try:
            check_mod(user_dir, info)
        except AddonError:
            continue
        return user_dir
    if sys.stdin.isatty():
        value = input(f"BeamNG.drive user folder containing the {info['base_version']} mod: ").strip()
        if value:
            return game_user_dir(value, runtime, info)
    raise AddonError("No compatible BeamNG.Earth game mod found. Supply the BeamNG.drive user folder with --user-dir.")


def port_in_use():
    try:
        with socket.create_connection(("127.0.0.1", DEFAULT_PORT), timeout=0.5):
            return True
    except OSError:
        return False


def install_addon(directory, user_dir, osm):
    info = manifest(HERE)
    runtime = HERE / "runtime"
    if sys.version_info < (3, 10) or platform.machine().lower() not in ("amd64", "x86_64"):
        raise AddonError("Use 64-bit Python 3.10 or later on Windows or Linux.")
    native = {"win32": "earthfast.pyd", "linux": "earthfast.abi3.so"}.get(sys.platform)
    if not native or not (runtime / "server" / native).is_file():
        raise AddonError("This bundle needs a Windows or Linux x86-64 build of the BeamNG.Earth server.")
    user_dir = game_user_dir(user_dir, runtime, info)
    if directory.is_relative_to(user_dir) or user_dir.is_relative_to(directory):
        raise AddonError("Choose an add-on install directory outside the BeamNG.drive user folder.")
    directory.parent.mkdir(parents=True, exist_ok=True)
    try:
        directory.mkdir()
    except FileExistsError as error:
        raise AddonError(f"The install directory already exists: {directory}. Choose another folder or uninstall the prior copy.") from error

    try:
        shutil.copytree(runtime, directory / "runtime")
        for name in SCRIPTS + ("runtime.json",):
            shutil.copy2(HERE / name, directory / name)
        print("Installing the add-on's Python dependencies…", flush=True)
        venv.EnvBuilder(with_pip=True).create(directory / ".venv")
        py = python_path(directory)
        server = directory / "runtime" / "server"
        subprocess.run([py, "-m", "pip", "install", "--disable-pip-version-check", "-r", server / "requirements.txt"],
                       check=True)
        subprocess.run([py, "-c", "import fast, duckdb, fsspec; fast.require(fast.MIN_VERSION, 'world server')"],
                       cwd=server, check=True)
        subprocess.run([py, server / "earthd.py", "--help"], cwd=server.parent, stdout=subprocess.DEVNULL, check=True)
        state = {"id": INSTALL_ID, "user_dir": str(user_dir), "osm": osm}
        (directory / STATE).write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    except BaseException:
        shutil.rmtree(directory)
        raise
    print(f"Installed in {directory}")
    print(f"Start with {directory / 'Play.cmd'}" if os.name == "nt" else f'Run python3 "{directory / "addon.py"}" play')


def play(directory):
    state = installed(directory)
    user_dir = Path(state["user_dir"])
    check_mod(user_dir, manifest(directory))
    if port_in_use():
        raise AddonError("The world server port is in use. Close your existing BeamNG.Earth launcher first.")
    runtime = directory / "runtime"
    cache = directory / "cache"
    env = dict(os.environ, BNE_OSM_STOREFRONTS="1" if state["osm"] else "0", BNE_TELEMETRY="off")
    print("Leave this window open, start BeamNG.drive from Steam, and choose Freeroam > BeamNG.Earth.", flush=True)
    command = [python_path(directory), runtime / "server" / "earthd.py", "--user-dir", user_dir,
               "--cache-dir", cache, *SERVER_OPTIONS]
    return subprocess.call(command, cwd=runtime, env=env)


def uninstall_addon(directory):
    installed(directory)
    if port_in_use():
        raise AddonError("Close the BeamNG.Earth world server before uninstalling.")
    if Path.cwd().is_relative_to(directory):
        os.chdir(directory.parent)
    shutil.rmtree(directory)
    print(f"Removed {TITLE} and its add-on cache. Start BeamNG.Earth as usual.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("install", "play", "uninstall"))
    parser.add_argument("--install-dir", help="managed add-on directory")
    parser.add_argument("--user-dir", help="BeamNG.drive user folder (install only)")
    parser.add_argument("--overture-only", action="store_true", help="skip optional raw OSM data (install only)")
    args = parser.parse_args()
    if args.action != "install" and (args.user_dir or args.overture_only):
        parser.error("--user-dir and --overture-only apply only to install")
    directory = target(args.install_dir)
    try:
        if args.action == "install":
            install_addon(directory, args.user_dir, not args.overture_only)
        elif args.action == "play":
            return play(directory)
        else:
            uninstall_addon(directory)
    except KeyboardInterrupt:
        return 130
    except (AddonError, OSError, ValueError, subprocess.CalledProcessError) as error:
        print(f"{TITLE}: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
