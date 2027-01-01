from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from owlnomanssky import mxml_manager, nms_mods

SAMPLE_GFX = """<?xml version="1.0" encoding="utf-8"?>
<Data template="TkGraphicsSettings">
  <Property name="Version" value="9" />
  <Property name="FullScreen" value="true" />
  <Property name="Borderless" value="false" />
  <Property name="VsyncEx" value="On" />
  <Property name="GraphicsDetail" value="TkGraphicsDetailPreset">
    <Property name="TextureQuality" value="TkGraphicsDetailTypes">
      <Property name="GraphicDetail" value="Low" />
      <Property name="MaxGraphicDetail" value="Ultra" />
    </Property>
    <Property name="AntiAliasing" value="FFXSR2" />
    <Property name="AnisotropyLevel" value="16" />
  </Property>
  <Property name="NumHighThreads" value="4" />
  <Property name="NumLowThreads" value="1" />
  <Property name="MotionBlurStrength" value="0.500000" />
</Data>
"""


class MxmlAndModsTests(unittest.TestCase):
    def test_graphics_read_write_diff_and_cpu_tune(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "TKGRAPHICSSETTINGS.MXML"
            p.write_text(SAMPLE_GFX, encoding="utf-8")
            props, root = mxml_manager.read_graphics_properties(p)
            self.assertEqual(props["FullScreen"], "true")
            self.assertEqual(props["GraphicsDetail.TextureQuality.GraphicDetail"], "Low")
            self.assertEqual(props["GraphicsDetail.AntiAliasing"], "FFXSR2")

            hi, lo = mxml_manager.recommend_cpu_threads(16)
            self.assertEqual((hi, lo), (10, 4))

            updated = mxml_manager.build_updated_graphics_xml(
                root,
                {
                    "FullScreen": "false",
                    "Borderless": "true",
                    "NumHighThreads": "10",
                    "GraphicsDetail.TextureQuality.GraphicDetail": "Ultra",
                },
            )
            diff = mxml_manager.unified_diff_text(SAMPLE_GFX, updated)
            self.assertIn('value="Ultra"', diff)
            self.assertIn('value="false"', diff)

            with mock.patch.object(mxml_manager, "ensure_game_closed"), mock.patch.object(mxml_manager, "get_mxml_backups_dir", return_value=Path(td) / "bak"):
                bak = mxml_manager.write_graphics_properties(
                    p,
                    {"FullScreen": "false", "Borderless": "true", "GraphicsDetail.TextureQuality.GraphicDetail": "High"},
                )
                self.assertIsNotNone(bak)
                self.assertTrue(bak.is_file())
            after, _ = mxml_manager.read_graphics_properties(p)
            self.assertEqual(after["Borderless"], "true")
            self.assertEqual(after["GraphicsDetail.TextureQuality.GraphicDetail"], "High")
            self.assertEqual(after["GraphicsDetail.TextureQuality.MaxGraphicDetail"], "Ultra")

    def test_presets_all_valid_json(self) -> None:
        presets_dir = Path(__file__).resolve().parent.parent / "presets"
        presets = mxml_manager.load_preset_files(presets_dir)
        self.assertGreaterEqual(len(presets), 5)
        for pr in presets:
            self.assertIn("id", pr)
            self.assertIn("values", pr)

    def test_mod_settings_roundtrip_and_conflict_scan(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            gd = Path(td) / "NMS"
            mods = gd / "GAMEDATA" / "MODS"
            legacy = gd / "GAMEDATA" / "PCBANKS" / "MODS"
            (mods / "ModA" / "METADATA").mkdir(parents=True)
            (mods / "ModB" / "METADATA").mkdir(parents=True)
            (mods / "ModA" / "METADATA" / "SHARED.MBIN").write_bytes(b"a")
            (mods / "ModB" / "METADATA" / "SHARED.MBIN").write_bytes(b"b")
            (mods / "LuaOnly").mkdir(parents=True)
            (mods / "LuaOnly" / "test.lua").write_text("-- lua", encoding="utf-8")
            legacy.mkdir(parents=True)
            (legacy / "OldMod.pak").write_bytes(b"pak")
            (gd / "GAMEDATA" / "PCBANKS" / "DISABLEMODS.TXT").write_text("", encoding="utf-8")
            (gd / "Binaries" / "SETTINGS").mkdir(parents=True)

            summary = nms_mods.scan_nms_mods(gd)
            self.assertEqual(len(summary.mods), 3)
            self.assertEqual(len(summary.legacy_pak_files), 1)
            self.assertTrue(summary.has_obsolete_disablemods)
            self.assertEqual(summary.conflict_pairs, [("ModA", "ModB", 1)])
            lua_mod = next(m for m in summary.mods if m.name == "LuaOnly")
            self.assertTrue(lua_mod.has_lua_scripts)
            self.assertFalse(lua_mod.has_game_files)

            # Save GCMODSETTINGS.MXML with ModB disabled
            for m in summary.mods:
                if m.name == "ModB":
                    m.enabled = False
            with mock.patch.object(mxml_manager, "ensure_game_closed"), mock.patch.object(mxml_manager, "get_mxml_backups_dir", return_value=Path(td) / "bak"):
                nms_mods.sync_and_save_mod_settings(gd, summary.mods, disable_all_mods=True)
            rescan = nms_mods.scan_nms_mods(gd)
            self.assertTrue(rescan.disable_all_mods)
            self.assertFalse(next(m for m in rescan.mods if m.name == "ModB").enabled)
            self.assertEqual(rescan.conflict_pairs, [])

            # Migrate legacy PCBANKS/MODS
            with mock.patch.object(nms_mods, "ensure_game_closed"):
                moved, dm_removed = nms_mods.migrate_legacy_mods(gd)
            self.assertEqual(moved, ["OldMod.pak"])
            self.assertTrue(dm_removed)
            self.assertTrue((mods / "OldMod.pak").is_file())


if __name__ == "__main__":
    unittest.main()
