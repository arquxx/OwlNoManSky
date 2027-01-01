from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from owlnomanssky import config, game_guard, i18n


class ConfigTests(unittest.TestCase):
    def test_vdf_and_acf_parsing(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            vdf = Path(td) / "libraryfolders.vdf"
            vdf.write_text('"libraryfolders"\n{\n  "0"\n  {\n    "path" "D:\\\\SteamLibrary"\n  }\n}\n', encoding="utf-8")
            self.assertEqual(config._parse_vdf_library_paths(vdf), [Path(r"D:\SteamLibrary")])

            acf = Path(td) / "appmanifest_275850.acf"
            acf.write_text('"AppState"\n{\n  "appid" "275850"\n  "installdir" "No Man\'s Sky"\n}\n', encoding="utf-8")
            self.assertEqual(config._parse_acf_installdir(acf), "No Man's Sky")

    def test_gaming_root_parsing(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            gr = Path(td) / ".GamingRoot"
            gr.write_bytes(b"RGBX\x01\x00\x00\x00" + "XboxGames\x00".encode("utf-16-le"))
            self.assertEqual(config._parse_gaming_root_relpaths(gr), ["XboxGames"])

    def test_edition_detection_and_paths(self) -> None:
        self.assertEqual(config.detect_edition_for_path(r"C:\XboxGames\No Man's Sky\Content"), "gamepass")
        self.assertEqual(config.detect_edition_for_path(r"C:\GOG Games\No Man's Sky"), "gog")
        self.assertEqual(config.detect_edition_for_path(r"F:\SteamLibrary\steamapps\common\No Man's Sky"), "steam")
        self.assertEqual(config.detect_edition_for_path("/opt/steam/steamapps/compatdata/275850/pfx"), "linux_proton")
        self.assertEqual(config.default_launch_url("steam"), "steam://rungameid/275850")
        self.assertEqual(config.default_launch_url("gog"), "goggalaxy://openGameView/1446213994")

    def test_config_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cfg_path = Path(td) / "config.json"
            with mock.patch.object(config, "CONFIG_PATH", cfg_path):
                cfg = config.AppConfig(game_dir=td, theme="amoled", always_run_as_admin=True, auto_check_updates=False)
                config.save_config(cfg)
                self.assertTrue(cfg_path.is_file())
                loaded = config.load_config()
                self.assertEqual(loaded.theme, "amoled")
                self.assertTrue(loaded.always_run_as_admin)
                self.assertFalse(loaded.auto_check_updates)

    def test_game_guard_uses_nms_exe(self) -> None:
        self.assertEqual(game_guard.GAME_EXES, ("NMS.exe",))
        with mock.patch.object(game_guard, "process_names", return_value={"nms.exe"}):
            self.assertTrue(game_guard.is_game_running())
            with self.assertRaises(game_guard.GameRunningError):
                game_guard.ensure_game_closed("test")

    def test_polish_catalog_loads(self) -> None:
        prev = i18n.current_language()
        try:
            i18n.set_language("pl")
            self.assertEqual(i18n.tr("Mods"), "Mody")
            self.assertEqual(i18n.tr("Launch NMS"), "Uruchom NMS")
        finally:
            i18n.set_language(prev)


if __name__ == "__main__":
    unittest.main()
