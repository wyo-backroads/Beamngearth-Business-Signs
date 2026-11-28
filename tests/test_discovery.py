import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import addon


class UserDirectoryDiscoveryTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="storefront-discovery-")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.runtime = self.root / "runtime"
        self.runtime.mkdir()
        self.saved = self.root / "BeamNG option"
        self.moved = self.root / "BeamNG launcher option"
        self.steam = self.root / "Steam launch option"
        self.default = self.root / "BeamNG" / "BeamNG.drive" / "current"
        self.core = b"-- official mod\n"
        self.info = {"base_version": "1.10.1-beta", "core_sha256": [hashlib.sha256(self.core).hexdigest()]}
        self.write_module("apppaths", f"def saved_user_dir(): return {str(self.saved)!r}\n"
                                      "def clean(path): return path\n")
        self.write_module("install", f"def candidate_user_dirs(): return [{str(self.default)!r}]\n")
        self.write_module("launcher", "IS_WIN = True\n"
                                      f"def windows_beamng_ini(): return {{'userFolder': {str(self.moved)!r}}}\n"
                                      f"def steam_launch_options(): return {str(self.steam)!r}\n"
                                      "def steam_user_path(options): return options\n")

    def write_module(self, name, source):
        (self.runtime / f"{name}.py").write_text(source, encoding="utf-8")

    def make_mod(self, user_dir, content=None):
        mod = user_dir / "mods" / "unpacked" / "beamng_earth" / addon.CORE
        mod.parent.mkdir(parents=True)
        mod.write_bytes(self.core if content is None else content)

    def test_discovery_subprocess_emits_candidates_as_json_in_launcher_order(self):
        output = subprocess.check_output([sys.executable, "-c", addon.DISCOVERY], cwd=self.runtime, text=True)
        expected = [self.steam, self.saved, self.moved / "current", self.moved, self.default]
        self.assertEqual(json.loads(output), [str(path) for path in expected])

    def test_moved_profile_wins_over_default_when_preferred_mods_do_not_match(self):
        self.make_mod(self.steam, b"wrong version")
        self.make_mod(self.saved, b"wrong version")
        self.make_mod(self.moved / "current")
        self.make_mod(self.default)
        self.assertEqual(addon.game_user_dir(None, self.runtime, self.info), (self.moved / "current").resolve())

    def test_explicit_profile_skips_discovery_but_checks_the_hash(self):
        self.make_mod(self.default)
        self.make_mod(self.saved, b"wrong version")
        with mock.patch.object(addon.subprocess, "run") as run:
            self.assertEqual(addon.game_user_dir(str(self.default), self.runtime, self.info), self.default.resolve())
            with self.assertRaisesRegex(addon.AddonError, "game mod was not found"):
                addon.game_user_dir(str(self.saved), self.runtime, self.info)
            run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
