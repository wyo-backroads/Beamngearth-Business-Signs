import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import addon


class AddonLifecycleTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.game = self.root / "game profile"
        self.manifest = {"id": addon.INSTALL_ID, "base_version": "1.10.1-beta",
                         "core_sha256": [hashlib.sha256(b"sample mod\n").hexdigest()]}
        self.managed = self.root / "add-on"

    def install_fake_mod(self, packed=False):
        mods = self.game / "mods"
        if packed:
            mods.mkdir(parents=True, exist_ok=True)
            with zipfile.ZipFile(mods / "beamng_earth.zip", "w") as archive:
                archive.writestr(addon.CORE, b"sample mod\r\n")
        else:
            core = mods / "unpacked" / "beamng_earth" / addon.CORE
            core.parent.mkdir(parents=True, exist_ok=True)
            core.write_bytes(b"sample mod\r\n")

    def test_stock_mod_versions_and_duplicate_guard(self):
        with self.assertRaisesRegex(addon.AddonError, "was not found"):
            addon.check_mod(self.game, self.manifest)
        self.install_fake_mod(packed=True)
        addon.check_mod(self.game, self.manifest)
        self.install_fake_mod()
        with self.assertRaisesRegex(addon.AddonError, "Two BeamNG.Earth"):
            addon.check_mod(self.game, self.manifest)

    def test_uninstall_removes_only_its_marked_directory(self):
        self.install_fake_mod()
        self.managed.mkdir()
        game_hashes = addon.mod_hashes(self.game)
        with self.assertRaises(addon.AddonError):
            addon.uninstall_addon(self.managed)
        (self.managed / addon.STATE).write_text(json.dumps({"id": addon.INSTALL_ID}))
        with patch.object(addon, "port_in_use", return_value=True):
            with self.assertRaisesRegex(addon.AddonError, "Close"):
                addon.uninstall_addon(self.managed)
        with patch.object(addon, "port_in_use", return_value=False):
            addon.uninstall_addon(self.managed)
        self.assertFalse(self.managed.exists())
        self.assertEqual(addon.mod_hashes(self.game), game_hashes)

    def test_play_uses_its_runtime_and_cache(self):
        self.install_fake_mod()
        self.managed.mkdir()
        state = {"id": addon.INSTALL_ID, "user_dir": str(self.game), "osm": True}
        (self.managed / addon.STATE).write_text(json.dumps(state))
        (self.managed / "runtime.json").write_text(json.dumps(self.manifest))
        with patch.object(addon, "port_in_use", return_value=False), patch.object(addon.subprocess, "call") as call:
            call.return_value = 0
            self.assertEqual(addon.play(self.managed), 0)
        command = call.call_args.args[0]
        self.assertEqual(command[1], self.managed / "runtime" / "server" / "earthd.py")
        self.assertEqual(command[command.index("--cache-dir") + 1], self.managed / "cache")
        self.assertEqual(call.call_args.kwargs["env"]["BNE_OSM_STOREFRONTS"], "1")


if __name__ == "__main__":
    unittest.main()
