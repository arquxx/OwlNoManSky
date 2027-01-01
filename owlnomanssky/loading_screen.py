"""Simple loading window shown while the main window imports."""

from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QPixmap
from PyQt6.QtWidgets import QApplication, QLabel, QProgressBar, QVBoxLayout, QWidget

from . import VERSION_NAME
from .i18n import tr
from .qt_theme import asset_dir


class LoadingScreen(QWidget):
    def __init__(self) -> None:
        super().__init__(None, Qt.WindowType.SplashScreen | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
        self.setFixedSize(440, 250)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(28, 24, 28, 24)
        lay.setSpacing(10)

        icon_lbl = QLabel()
        icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        png = asset_dir() / "owlnomanssky.png"
        if png.is_file():
            pm = QPixmap(str(png)).scaled(72, 72, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            icon_lbl.setPixmap(pm)
        lay.addWidget(icon_lbl)

        title = QLabel(f"OwlNoManSky {VERSION_NAME}")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setStyleSheet("font-size: 20px; font-weight: 800;")
        lay.addWidget(title)

        sub = QLabel(tr("No Man's Sky Mod Manager, MXML Studio & Vulkan Suite"))
        sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
        sub.setObjectName("muted")
        lay.addWidget(sub)

        self._status = QLabel(tr("Starting..."))
        self._status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self._status)

        self._bar = QProgressBar()
        self._bar.setRange(0, 100)
        self._bar.setValue(5)
        self._bar.setTextVisible(False)
        self._bar.setFixedHeight(8)
        lay.addWidget(self._bar)

    def step(self, message: str, percent: int) -> None:
        self._status.setText(message)
        self._bar.setValue(max(0, min(100, percent)))
        app = QApplication.instance()
        if app is not None:
            app.processEvents()
