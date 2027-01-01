from __future__ import annotations

import json
import os
import unittest

from owlnomanssky import crash_guard


class CrashGuardAndUiTests(unittest.TestCase):
    def test_parse_envelope_and_schema_guard(self) -> None:
        payload = json.dumps({
            "schemaVersion": "1.0.0",
            "ok": True,
            "action": "Scan",
            "isAdmin": False,
            "error": "",
            "data": {"verdict": {"severity": "INFO", "headline": "OK"}},
            "auditTrace": [{"ts": "12:00:00", "step": "Scan", "status": "OK", "detail": "done"}],
        })
        env = crash_guard.parse_envelope("noise banner\n" + payload)
        self.assertTrue(env.ok)
        self.assertEqual(env.action, "Scan")
        self.assertEqual(len(env.audit_trace), 1)

        with self.assertRaises(crash_guard.CrashGuardError):
            crash_guard.parse_envelope(json.dumps({"schemaVersion": "9.9.9", "ok": True}))

    def test_parse_ndjson_event(self) -> None:
        ev = crash_guard.parse_ndjson_event(json.dumps({"schemaVersion": "1.0.0", "event": "crash_captured", "ts": "12:00:01", "data": {}}))
        self.assertIsNotNone(ev)
        self.assertEqual(ev["event"], "crash_captured")
        self.assertIsNone(crash_guard.parse_ndjson_event("not json"))

    def test_main_window_offscreen_smoke(self) -> None:
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
        from PyQt6.QtWidgets import QApplication
        from owlnomanssky.config import AppConfig
        from owlnomanssky.qt_gui import OwlNoManSkyWindow
        from owlnomanssky.qt_theme import build_qpalette, build_qss

        app = QApplication.instance() or QApplication([])
        qss, pal = build_qss("dark")
        app.setPalette(build_qpalette(pal))
        app.setStyleSheet(qss)
        cfg = AppConfig(game_dir="", theme="dark", admin_prompt_asked=True, update_consent_asked=True)
        win = OwlNoManSkyWindow(app, cfg)
        self.assertEqual(win._stack.count(), 12)
        win.cfg.ui_mode = "advanced"
        win._rebuild_nav()
        self.assertEqual(win._nav.count(), 12)
        for i in range(win._nav.count()):
            win._nav.setCurrentRow(i)
            app.processEvents()
        win.cfg.ui_mode = "easy"
        win._rebuild_nav()
        self.assertEqual(win._nav.count(), 7)
        win._input_bridge.stop()
        win._sensor_timer.stop()
        win._quitting = True
        win.close()


if __name__ == "__main__":
    unittest.main()
