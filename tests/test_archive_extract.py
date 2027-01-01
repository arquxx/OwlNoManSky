from __future__ import annotations

import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from owlnomanssky import archive_extract


class ArchiveExtractTests(unittest.TestCase):
    def test_install_unpacked_mod_and_proxy_routing(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            gd = Path(td) / "NMS"
            (gd / "GAMEDATA" / "MODS").mkdir(parents=True)
            (gd / "Binaries").mkdir(parents=True)
            arc = Path(td) / "CoolMod.zip"
            with zipfile.ZipFile(arc, "w") as zf:
                zf.writestr("GAMEDATA/MODS/CoolMod/METADATA/TEST.MBIN", b"data")
                zf.writestr("dxgi.dll", b"MZproxy")

            with mock.patch.object(archive_extract, "ensure_game_closed"):
                res = archive_extract.install_mod_archive(arc, gd)

            self.assertEqual(res.mod_name, "CoolMod")
            self.assertTrue((gd / "GAMEDATA" / "MODS" / "CoolMod" / "METADATA" / "TEST.MBIN").is_file())
            self.assertTrue((gd / "Binaries" / "dxgi.dll").is_file())
            self.assertTrue(any("Binaries" in w for w in res.warnings))

    def test_install_lua_only_warns(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            gd = Path(td) / "NMS"
            (gd / "GAMEDATA" / "MODS").mkdir(parents=True)
            arc = Path(td) / "ScriptMod.zip"
            with zipfile.ZipFile(arc, "w") as zf:
                zf.writestr("my_script.lua", "-- amumss")

            with mock.patch.object(archive_extract, "ensure_game_closed"):
                res = archive_extract.install_mod_archive(arc, gd)
            self.assertTrue(res.has_lua_only)
            self.assertTrue(any("AMUMSS" in w for w in res.warnings))

    def test_zip_slip_blocked(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            gd = Path(td) / "NMS"
            (gd / "GAMEDATA" / "MODS").mkdir(parents=True)
            arc = Path(td) / "Evil.zip"
            with zipfile.ZipFile(arc, "w") as zf:
                zf.writestr("../../evil.txt", "boom")

            with mock.patch.object(archive_extract, "ensure_game_closed"):
                with self.assertRaises(RuntimeError):
                    archive_extract.install_mod_archive(arc, gd)


if __name__ == "__main__":
    unittest.main()
