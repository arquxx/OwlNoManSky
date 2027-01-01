from __future__ import annotations

import json
import os
import struct
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from owlnomanssky.community_packs import (
    COMMUNITY_PACKS,
    export_owlpack,
    import_owlpack,
    summarize_owlpack,
)
from owlnomanssky.hook_manager import (
    NOZAVOLOCHEN_CATALOG,
    parse_mod_toml,
    set_hook_mod_enabled,
    update_hook_mod_setting,
    verify_mod_toml_against_exe,
)
from owlnomanssky.input_bridge import (
    VK_ESCAPE,
    VK_RETURN,
    VK_SPACE,
    VK_X,
    QuickMenuInputBridge,
)
from owlnomanssky.mxml_manager import (
    TK_INPUT_KEYS,
    load_preset_files,
    read_keybindings,
    read_user_settings_properties,
    write_keybindings,
    write_user_settings_properties,
)
from owlnomanssky.nms_icons import ICON_NAMES, render_nms_icon
from owlnomanssky.nms_mods import scan_nms_mods
from owlnomanssky.preset_guide import PRESET_GUIDES
from owlnomanssky.qol_tweaks import (
    QOL_PACK_SPECS,
    install_qol_pack,
    installed_qol_packs,
    remove_qol_pack,
    render_partial_exml,
)
from owlnomanssky.qt_theme import build_qss
from owlnomanssky.theme import THEME_MODES, resolve_theme


def _build_synthetic_pe64(text_bytes: bytes, extra_data: bytes = b"") -> bytes:
    """Build a minimal PE32+ image with a single .text section for verifier tests."""
    buf = bytearray(0x400 + len(text_bytes) + len(extra_data))
    buf[0:2] = b"MZ"
    struct.pack_into("<I", buf, 0x3C, 0x80)
    buf[0x80:0x84] = b"PE\x00\x00"
    struct.pack_into("<H", buf, 0x84 + 2, 1)      # NumberOfSections
    struct.pack_into("<H", buf, 0x84 + 16, 0xF0)  # SizeOfOptionalHeader
    opt = 0x84 + 20
    struct.pack_into("<H", buf, opt, 0x20B)       # PE32+
    sec = opt + 0xF0
    buf[sec : sec + 8] = b".text\x00\x00\x00"
    struct.pack_into("<I", buf, sec + 8, len(text_bytes))   # VirtualSize
    struct.pack_into("<I", buf, sec + 12, 0x1000)           # VirtualAddress
    struct.pack_into("<I", buf, sec + 16, len(text_bytes))  # SizeOfRawData
    struct.pack_into("<I", buf, sec + 20, 0x400)            # PointerToRawData
    struct.pack_into("<I", buf, sec + 36, 0x60000020)       # IMAGE_SCN_MEM_EXECUTE
    buf[0x400 : 0x400 + len(text_bytes)] = text_bytes
    if extra_data:
        buf[0x400 + len(text_bytes) :] = extra_data
    return bytes(buf)


class ThemesAndIconsTests(unittest.TestCase):
    def test_all_themes_and_legacy_alias(self) -> None:
        for mode in THEME_MODES:
            pal = resolve_theme(mode)
            qss, qpal = build_qss(mode)
            self.assertEqual(pal.name, qpal.name)
            self.assertIn("QFrame#heroCard", qss)
            self.assertIn("QFrame#presetCard", qss)
        self.assertEqual(resolve_theme("mojave").name, "sentinel")

    def test_all_nms_icons_render(self) -> None:
        for name in ICON_NAMES:
            img = render_nms_icon(name, size=24, color="#F43F5E")
            self.assertEqual(img.size, (24, 24))
            self.assertEqual(img.mode, "RGBA")


class UserSettingsAndKeybindTests(unittest.TestCase):
    def test_user_settings_preserves_nested_lists(self) -> None:
        xml = (
            '<?xml version="1.0" encoding="utf-8"?>\n'
            '<Data template="GcUserSettingsData">\n'
            '  <Property name="InstantUIInputs" value="false" />\n'
            '  <Property name="AllowWhiteScreenTransitions" value="true" />\n'
            '  <Property name="CamerShakeStrength" value="10" />\n'
            '  <Property name="SeenSubstances">\n'
            '    <Property name="SeenSubstances" value="FUEL1" />\n'
            '  </Property>\n'
            '</Data>\n'
        )
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "GCUSERSETTINGSDATA.MXML"
            p.write_text(xml, encoding="utf-8")
            write_user_settings_properties(
                p,
                {"InstantUIInputs": "true", "AllowWhiteScreenTransitions": "false", "CamerShakeStrength": "0"},
            )
            props, root = read_user_settings_properties(p)
            self.assertEqual(props["InstantUIInputs"], "true")
            self.assertEqual(props["AllowWhiteScreenTransitions"], "false")
            self.assertEqual(props["CamerShakeStrength"], "0")
            subs = root.find("./Property[@name='SeenSubstances']/Property")
            self.assertIsNotNone(subs)
            self.assertEqual(subs.attrib["value"], "FUEL1")

    def test_keybindings_round_trip(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "TKGAMESETTINGS.MXML"
            write_keybindings(p, {"Quick_Action": TK_INPUT_KEYS["Enter"], "Build_Place": TK_INPUT_KEYS["Space"]})
            got = read_keybindings(p)
            self.assertEqual(got["Quick_Action"], 257)
            self.assertEqual(got["Build_Place"], 32)
            write_keybindings(p, {"Quick_Action": None})
            got2 = read_keybindings(p)
            self.assertNotIn("Quick_Action", got2)
            self.assertEqual(got2["Build_Place"], 32)


class QolTweaksAndModScannerTests(unittest.TestCase):
    def test_exml_uses_c_prefix_template(self) -> None:
        txt = render_partial_exml("GcUIGlobals", {"FrontendConfirmTime": "0.050000"})
        root = ET.fromstring(txt)
        self.assertEqual(root.attrib["template"], "cGcUIGlobals")

    def test_qol_pack_install_and_remove(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            gd = Path(td)
            (gd / "GAMEDATA" / "MODS").mkdir(parents=True)
            (gd / "Binaries" / "SETTINGS").mkdir(parents=True)
            for spec in QOL_PACK_SPECS:
                out = install_qol_pack(gd, spec.pack_id, skip_tutorial=(spec.pack_id == "fast_start"))
                self.assertTrue(out.is_dir())
                self.assertTrue(any(p.suffix == ".EXML" for p in out.glob("*.EXML")))
                self.assertTrue((out / "meta" / f"_AMUMSS_{spec.pack_id}.lua").is_file())
            self.assertEqual(len(installed_qol_packs(gd)), 3)
            dbg = (gd / "GAMEDATA" / "MODS" / "_OwlNMS_FastStart_NoGrind" / "GCDEBUGOPTIONS.GLOBAL.EXML").read_text(encoding="utf-8")
            self.assertIn('template="cGcDebugOptions"', dbg)
            self.assertIn('name="SkipTutorial" value="true"', dbg)
            remove_qol_pack(gd, "fast_start")
            self.assertNotIn("fast_start", installed_qol_packs(gd))


class HookManagerTests(unittest.TestCase):
    def test_mod_toml_parse_toggle_and_setting_update(self) -> None:
        raw = (
            '# Header comment preserved\n'
            '[mod]\n'
            'id = "eu.example.skip"\n'
            'version = "0.2.0"\n'
            'label = "Intro Skip"\n'
            'description = "Skip logos"\n'
            'enabled = true\n\n'
            '[[mod.text]]\n'
            'lang = "pl"\n'
            'description = "Pomija loga"\n\n'
            '[[setting]]\n'
            'id = "wait"\n'
            'kind = "bool"\n'
            'label = "Skip Wait"\n'
            'default = true\n'
        )
        with tempfile.TemporaryDirectory() as td:
            gd = Path(td)
            mod_dir = gd / "GAMEDATA" / "MODS" / "Intro Skip"
            mod_dir.mkdir(parents=True)
            tp = mod_dir / "mod.toml"
            tp.write_text(raw, encoding="utf-8")
            info_pl = parse_mod_toml(tp, lang="pl")
            self.assertEqual(info_pl.description, "Pomija loga")
            self.assertTrue(info_pl.enabled)
            set_hook_mod_enabled(tp, False)
            self.assertIn("# Header comment preserved", tp.read_text(encoding="utf-8"))
            self.assertFalse(parse_mod_toml(tp).enabled)
            self.assertTrue(update_hook_mod_setting(tp, "wait", False))
            self.assertFalse(parse_mod_toml(tp).settings[0].value)
            # Mod scanner recognizes mod.toml as valid hook mod without warnings
            summary = scan_nms_mods(gd)
            self.assertEqual(len(summary.mods), 1)
            self.assertEqual(summary.mods[0].kind, "hook")
            self.assertEqual(summary.mods[0].issues, [])

    def test_pe_pattern_verifier_write_bytes_and_retarget_jmp(self) -> None:
        # Target sequence: `test al, al; je +4` at index 0, then padding, then `E9 rel32` back to index 0
        target = b"\x84\xc0\x74\x04\x90\x90\x90\x90"
        pad = b"\x90" * 12
        # Hit prefix `E8 11 22 33 44 48 8B C8` (8 bytes) + `E9` at offset 8 -> back to 0
        prefix = b"\xe8\x11\x22\x33\x44\x48\x8b\xc8"
        jmp_pos = len(target) + len(pad) + len(prefix)
        rel = 0 - (jmp_pos + 5)
        retarget_seq = prefix + b"\xe9" + struct.pack("<i", rel)
        wb_seq = b"\x83\xf9\x05\x74\x02\x0f\x84\x01\x00\x00\x00"
        exe_bytes = _build_synthetic_pe64(target + pad + retarget_seq + b"\xcc" * 8 + wb_seq)
        with tempfile.TemporaryDirectory() as td:
            exe = Path(td) / "NMS.exe"
            exe.write_bytes(exe_bytes)
            toml_data = {
                "patch": [
                    {"id": "wb", "op": "write-bytes", "pattern": "83 f9 05 74 ?? 0f 84 ?? ?? ?? ??", "offset": 5, "expect": "0f 84", "bytes": "66 0f 1f 44 00 00"},
                    {"id": "rj", "op": "retarget-jmp", "pattern": "e8 ?? ?? ?? ?? 48 8b c8 e9 ?? ?? ?? ??", "offset": 8},
                ]
            }
            res = verify_mod_toml_against_exe(exe, toml_data)
            self.assertEqual(res.status, "VERIFIED")
            self.assertEqual(res.matched_count, 2)


class InputBridgeTests(unittest.TestCase):
    def test_smart_x_state_machine_and_focus_guard(self) -> None:
        now = [10.0]
        fg = [False]
        pressed: set[int] = set()
        clicks: list[int] = []
        br = QuickMenuInputBridge(
            mode="smart_x",
            keys="enter_space",
            fg_checker=lambda: fg[0],
            key_state_fn=lambda vk: vk in pressed,
            click_sender=lambda: clicks.append(1),
            clock_fn=lambda: now[0],
        )
        # Ignored when NMS is not foreground
        pressed.update({VK_X, VK_RETURN})
        self.assertFalse(br.step_once())
        self.assertEqual(len(clicks), 0)
        pressed.clear()

        # Focus NMS, press X to arm, release, press Enter -> click
        fg[0] = True
        br.step_once()
        pressed.add(VK_X)
        self.assertFalse(br.step_once())
        self.assertTrue(br.state.quick_menu_open)
        pressed.clear()
        br.step_once()
        pressed.add(VK_RETURN)
        self.assertTrue(br.step_once())
        self.assertEqual(len(clicks), 1)
        pressed.clear()
        br.step_once()

        # Press Space while armed -> click
        pressed.add(VK_SPACE)
        self.assertTrue(br.step_once())
        self.assertEqual(len(clicks), 2)
        pressed.clear()

        # Esc disarms
        pressed.add(VK_ESCAPE)
        br.step_once()
        self.assertFalse(br.state.quick_menu_open)
        pressed.clear()

        # Enter while disarmed starts chat guard (no click)
        pressed.add(VK_RETURN)
        self.assertFalse(br.step_once())
        self.assertTrue(br.state.chat_typing_active)
        self.assertEqual(len(clicks), 2)


class CommunityPacksAndPresetsTests(unittest.TestCase):
    def test_presets_and_owlpack_round_trip(self) -> None:
        presets = load_preset_files(Path(__file__).resolve().parent.parent / "presets")
        self.assertGreaterEqual(len(presets), 7)
        ids = {p["id"] for p in presets}
        self.assertIn("welcoming_fast_start", ids)
        self.assertIn("quick_menu_keyboard_pro", ids)
        self.assertIn("master_architect_builder", ids)
        for pid in ("welcoming_fast_start", "quick_menu_keyboard_pro", "master_architect_builder"):
            self.assertIn(pid, PRESET_GUIDES)
        self.assertGreaterEqual(len(COMMUNITY_PACKS), 4)
        self.assertGreaterEqual(len(NOZAVOLOCHEN_CATALOG), 5)

        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "demo.owlnms.json"
            export_owlpack(
                out,
                name="Demo Pack",
                author="Tester",
                theme="anomaly",
                graphics_overrides={"Borderless": "true"},
                user_settings_overrides={"InstantUIInputs": "true"},
                keybindings={"Quick_Action": 257},
                enabled_qol_packs=["fast_start"],
            )
            bundle = import_owlpack(out)
            self.assertEqual(bundle.name, "Demo Pack")
            self.assertEqual(bundle.theme, "anomaly")
            self.assertEqual(bundle.keybindings["Quick_Action"], 257)
            self.assertIn("Demo Pack", summarize_owlpack(bundle))

    def test_live_theme_switch_offscreen(self) -> None:
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
        from PyQt6.QtWidgets import QApplication
        from owlnomanssky.config import AppConfig
        from owlnomanssky.qt_gui import OwlNoManSkyWindow

        app = QApplication.instance() or QApplication([])
        cfg = AppConfig(game_dir="", theme="atlas", admin_prompt_asked=True, update_consent_asked=True)
        win = OwlNoManSkyWindow(app, cfg)
        for mode in ("anomaly", "sentinel", "light", "amoled", "atlas"):
            win._apply_live_theme(mode)
            app.processEvents()
            self.assertEqual(win.cfg.theme, mode)
        win._input_bridge.stop()
        win._sensor_timer.stop()
        win._quitting = True
        win.close()


if __name__ == "__main__":
    unittest.main()
