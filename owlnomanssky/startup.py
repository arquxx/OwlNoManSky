"""Starts the PyQt6 OwlNoManSky app."""

from __future__ import annotations

import os
import sys

from PyQt6.QtWidgets import QApplication, QMessageBox

from .config import AppConfig, load_config, save_config
from .i18n import DEFAULT_LANGUAGE, set_language, system_language, tr
from .loading_screen import LoadingScreen
from .logger import emit_exception
from .paths import ensure_process_temp_dir
from .qt_i18n import install_qt_translation
from .qt_theme import build_qpalette, build_qss, load_app_fonts
from .system_tools import is_process_elevated, relaunch_as_admin


def offer_system_language(cfg: AppConfig) -> None:
    if cfg.language_asked or cfg.language != DEFAULT_LANGUAGE or system_language() != "pl":
        return
    box = QMessageBox()
    box.setIcon(QMessageBox.Icon.Question)
    box.setWindowTitle("OwlNoManSky")
    box.setText("Używać OwlNoManSky po polsku?\nUse OwlNoManSky in Polish?")
    box.setInformativeText("Język zmienisz w każdej chwili w Ustawieniach.\nYou can change the language anytime in Settings.")
    polish = box.addButton("Polski", QMessageBox.ButtonRole.AcceptRole)
    english = box.addButton("English", QMessageBox.ButtonRole.RejectRole)
    box.setDefaultButton(polish)
    box.setEscapeButton(english)
    box.exec()
    cfg.language = "pl" if box.clickedButton() == polish else DEFAULT_LANGUAGE
    cfg.language_asked = True
    try:
        save_config(cfg)
    except Exception as exc:
        emit_exception("Could not save chosen language", exc)


def run_app() -> None:
    ensure_process_temp_dir()
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    load_app_fonts()
    cfg = load_config()
    if (
        sys.platform == "win32"
        and cfg.always_run_as_admin
        and not is_process_elevated()
        and "--no-elevate" not in sys.argv
        and os.environ.get("OWL_NMS_NO_ELEVATE") != "1"
        and os.environ.get("QT_QPA_PLATFORM") != "offscreen"
    ):
        if relaunch_as_admin(extra_args=["--no-elevate"]):
            sys.exit(0)
    qss, pal = build_qss(cfg.theme)
    app.setPalette(build_qpalette(pal))
    app.setStyleSheet(qss)
    offer_system_language(cfg)
    set_language(cfg.language)
    install_qt_translation(app)

    screen = LoadingScreen()
    screen.show()
    app.processEvents()
    try:
        screen.step(tr("Loading OwlNoManSky..."), 15)
        from .qt_gui import OwlNoManSkyWindow

        window = OwlNoManSkyWindow(app, cfg, on_step=screen.step)
        screen.step(tr("Ready."), 100)
        start_minimized = "--minimized" in sys.argv and cfg.minimize_to_tray and window.has_tray()
        if start_minimized:
            window.notify_tray(tr("OwlNoManSky started in the system tray."))
        else:
            window.show()
        window.post_show_checks()
        app.processEvents()
    finally:
        screen.close()
    sys.exit(app.exec())
