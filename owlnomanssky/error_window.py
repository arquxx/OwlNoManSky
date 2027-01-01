"""Readable error dialogs with copyable traceback and recent log context."""

from __future__ import annotations

import datetime as _dt
import platform
import sys
import traceback

from PyQt6.QtWidgets import QApplication, QDialog, QDialogButtonBox, QLabel, QPlainTextEdit, QVBoxLayout

from . import VERSION_NAME, __version__
from .i18n import tr
from .logger import get_recent_log_lines


def format_error_report(context: str, exc: BaseException) -> str:
    tb = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
    recent = "\n".join(line for _, line in get_recent_log_lines()[-40:])
    return (
        f"OwlNoManSky error report\n"
        f"Time:    {_dt.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n"
        f"Version: {VERSION_NAME} ({__version__})\n"
        f"System:  {platform.platform()}\n"
        f"Python:  {sys.version.split()[0]}\n"
        f"Context: {context}\n"
        f"Error:   {type(exc).__name__}: {exc}\n\n"
        f"{tb}\n"
        f"Last 40 log lines:\n{recent}\n"
    )


def show_error_dialog(context: str, exc: BaseException, parent=None) -> None:
    dlg = QDialog(parent)
    dlg.setWindowTitle(tr("OwlNoManSky — Error"))
    dlg.resize(680, 440)
    lay = QVBoxLayout(dlg)
    msg = QLabel(f"<b>{context}</b><br>{type(exc).__name__}: {exc}")
    msg.setWordWrap(True)
    lay.addWidget(msg)
    box = QPlainTextEdit()
    box.setReadOnly(True)
    box.setPlainText(format_error_report(context, exc))
    lay.addWidget(box, 1)
    btns = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok)
    btns.accepted.connect(dlg.accept)
    lay.addWidget(btns)
    dlg.exec()


def report_unexpected(context: str, exc: BaseException) -> None:
    app = QApplication.instance()
    if app is None:
        return
    show_error_dialog(context, exc)


def show_fatal_error(exc: BaseException) -> None:
    app = QApplication.instance() or QApplication(sys.argv)
    show_error_dialog(tr("Fatal startup error"), exc)
    _ = app
