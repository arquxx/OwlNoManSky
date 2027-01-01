from __future__ import annotations

import unittest

from owlnomanssky import external_tools, nexus_api, updater


class NexusAndToolsTests(unittest.TestCase):
    def test_nexus_nomanssky_constants_and_parse(self) -> None:
        self.assertEqual(nexus_api.GAME_DOMAIN, "nomanssky")
        self.assertEqual(nexus_api.GAME_ID, "1634")
        self.assertEqual(nexus_api.parse_mod_input("https://www.nexusmods.com/nomanssky/mods/1234"), ("nomanssky", 1234))
        self.assertEqual(nexus_api.parse_mod_input("567"), ("nomanssky", 567))
        self.assertTrue(nexus_api.is_mod_manager_mod("Vortex Extension for NMS"))
        self.assertFalse(nexus_api.is_mod_manager_mod("OwlNoManSky"))

    def test_companion_tool_asset_selection(self) -> None:
        mbin_spec = external_tools.TOOL_SPECS_BY_ID["mbin_compiler"]
        fake_rels = [{
            "tag_name": "v7.15.2-pre1",
            "draft": False,
            "prerelease": False,
            "assets": [
                {"name": "MBINCompiler.exe", "browser_download_url": "https://example.invalid/MBINCompiler.exe", "size": 100},
                {"name": "MBINCompiler-linux", "browser_download_url": "https://example.invalid/MBINCompiler-linux", "size": 100},
            ],
        }]
        win_rel = external_tools.select_release_asset(mbin_spec, fake_rels, platform="win32")
        lin_rel = external_tools.select_release_asset(mbin_spec, fake_rels, platform="linux")
        self.assertEqual(win_rel.asset_name, "MBINCompiler.exe")
        self.assertEqual(lin_rel.asset_name, "MBINCompiler-linux")

        amumss = external_tools.TOOL_SPECS_BY_ID["amumss"]
        am_rel = external_tools.select_release_asset(amumss, [{
            "tag_name": "v5.6.2.0W", "draft": False, "prerelease": False,
            "assets": [{"name": "UPDATE.-.5.6.2.0.FULL.7z", "browser_download_url": "https://example.invalid/a.7z", "size": 1}],
        }], platform="win32")
        self.assertEqual(am_rel.asset_name, "UPDATE.-.5.6.2.0.FULL.7z")

    def test_updater_semver(self) -> None:
        self.assertTrue(updater.is_newer_version("1.0.0", "1.0.1"))
        self.assertTrue(updater.is_newer_version("1.0.0", "v1.2.0"))
        self.assertFalse(updater.is_newer_version("1.0.0", "1.0.0"))
        self.assertFalse(updater.is_newer_version("1.2.0", "1.1.9"))


if __name__ == "__main__":
    unittest.main()
