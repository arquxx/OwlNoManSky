"""Main PyQt6 window for OwlNoManSky (No Man's Sky Mod Manager, MXML Studio & Vulkan Suite)."""

from __future__ import annotations

import datetime as _dt
import html
import os
import subprocess
import sys
import webbrowser
from pathlib import Path
from typing import Any, Callable

from PyQt6.QtCore import QSize, Qt, QTimer
from PyQt6.QtGui import QAction, QColor, QIcon, QPixmap
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QSplitter,
    QStackedWidget,
    QSystemTrayIcon,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from . import APP_NAME, GITHUB_REPO, VERSION_NAME, __version__
from .archive_extract import install_mod_archive
from .community_packs import COMMUNITY_PACKS, export_owlpack, import_owlpack, summarize_owlpack
from .config import (
    EDITION_LABELS,
    AppConfig,
    GameProfile,
    default_launch_url,
    discover_installs,
    is_valid_nms_dir,
    load_config,
    nms_graphics_mxml,
    nms_mods_dir,
    nms_settings_dir,
    nms_user_settings_mxml,
    save_config,
)
from .hook_manager import (
    install_catalog_hook_toml,
    is_nozavolochen_installed,
    probe_pymhf_status,
)
from .hooks_ui import build_hooks_page, refresh_hooks_page
from .input_bridge import QuickMenuInputBridge
from .nms_icons import qt_icon
from .preset_guide import PRESET_GUIDES, guide_for_preset
from .qol_studio_ui import build_qol_studio_page, refresh_qol_studio
from .qol_tweaks import (
    build_pack_preview_text,
    install_qol_pack,
    installed_qol_packs,
    remove_qol_pack,
)
from .crash_guard import (
    CrashGuardError,
    WatchStreamHandle,
    run_action as cg_run_action,
    start_watch_stream,
)
from .external_tools import (
    REFERENCE_LINKS,
    TOOL_SPECS,
    check_tool_update,
    install_or_update_tool,
    load_tools_state,
)
from .gallery import PhotoEntry, discover_photo_dirs, get_or_create_thumbnail, scan_gallery_photos
from .game_guard import GameRunningError, is_game_running
from .i18n import DEFAULT_LANGUAGE, LANGUAGE_LABELS, set_language, tr
from .linux_optimizer import format_linux_report, probe_linux_system
from .linux_vulkan import PROTON_LAUNCH_DECK, PROTON_LAUNCH_DESKTOP, STEAM_APP_ID
from .logger import LOG_FILE, emit, emit_exception, log_startup_diagnostics, set_ui_sink
from .mxml_manager import (
    GRAPHICS_SCHEMA,
    USER_SETTINGS_SCHEMA,
    backup_mxml,
    build_updated_graphics_xml,
    build_updated_user_settings_xml,
    is_readonly,
    list_mxml_backups,
    load_preset_files,
    read_graphics_properties,
    read_keybindings,
    read_mxml_text,
    read_user_settings_properties,
    recommend_cpu_threads,
    set_readonly,
    unified_diff_text,
    validate_mxml_file,
    write_graphics_properties,
    write_keybindings,
    write_user_settings_properties,
)
from .nexus_api import (
    GAME_DOMAIN,
    LOCAL_SORT_OPTIONS,
    SORT_OPTIONS,
    CollectionSummary,
    ModSummary,
    browse_collections,
    browse_mods,
    get_download_url,
    list_mod_files,
    parse_mod_input,
    stream_download,
)
from .nms_mods import (
    InstalledModInfo,
    ModAuditSummary,
    migrate_legacy_mods,
    record_installed_mod,
    remove_installed_mod,
    scan_nms_mods,
    sync_and_save_mod_settings,
)
from .paths import get_cache_dir, get_mxml_backups_dir, open_path_cross_platform
from .qt_i18n import TrComboBox, install_qt_translation
from .qt_theme import asset_dir, build_qpalette, build_qss, mono_font
from .qt_workers import BackgroundRunner
from .save_manager import (
    SaveBackupInfo,
    SaveLocation,
    backup_saves,
    discover_save_locations,
    list_save_backups,
    restore_save_backup,
)
from .shader_cache import clear_caches, find_caches
from .system_tools import (
    check_disk_usage_alerts,
    free_ram,
    is_autostart_enabled,
    is_process_elevated,
    probe_system_sensors,
    relaunch_as_admin,
    safe_open_url,
    set_autostart,
)
from .theme import THEME_LABELS, THEME_MODES, resolve_theme
from .updater import check_for_updates


def _human_size(num: int) -> str:
    n = float(max(0, num))
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024.0
    return f"{num} B"


def _presets_dir() -> Path:
    bundled = getattr(sys, "_MEIPASS", None)
    base = Path(bundled) if bundled else Path(__file__).resolve().parent.parent
    return base / "presets"


def _scroll(widget: QWidget) -> QScrollArea:
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setFrameShape(QFrame.Shape.NoFrame)
    area.setWidget(widget)
    return area


def _card(title: str = "") -> tuple[QFrame, QVBoxLayout]:
    frame = QFrame()
    frame.setObjectName("card")
    lay = QVBoxLayout(frame)
    lay.setContentsMargins(14, 12, 14, 12)
    lay.setSpacing(8)
    if title:
        lbl = QLabel(title)
        lbl.setStyleSheet("font-size: 13px; font-weight: 700;")
        lay.addWidget(lbl)
    return frame, lay


class DiffConfirmDialog(QDialog):
    def __init__(self, title: str, summary: str, diff_text: str, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(780, 520)
        lay = QVBoxLayout(self)
        lbl = QLabel(summary)
        lbl.setWordWrap(True)
        lay.addWidget(lbl)
        edit = QPlainTextEdit()
        edit.setReadOnly(True)
        edit.setFont(mono_font(9))
        edit.setPlainText(diff_text or tr("(No changes)"))
        lay.addWidget(edit, 1)
        btns = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        btns.button(QDialogButtonBox.StandardButton.Ok).setText(tr("Apply Changes"))
        btns.accepted.connect(self.accept)
        btns.rejected.connect(self.reject)
        lay.addWidget(btns)


class OwlNoManSkyWindow(QMainWindow):
    def __init__(
        self,
        app: QApplication,
        cfg: AppConfig | None = None,
        on_step: Callable[[str, int], None] | None = None,
    ) -> None:
        super().__init__()
        self._app = app
        self.cfg = cfg if cfg is not None else load_config()
        self.cfg.sync_from_active_profile()
        self._runner = BackgroundRunner()
        self._quitting = False
        self._watch_handle: WatchStreamHandle | None = None
        self._tray: QSystemTrayIcon | None = None
        self._tray_autostart_act: QAction | None = None
        self._tray_bridge_act: QAction | None = None
        self._input_bridge = QuickMenuInputBridge(
            mode=self.cfg.quick_menu_bridge_mode,
            keys=self.cfg.quick_menu_bridge_keys,
            on_toggle_hotkey=lambda active: QTimer.singleShot(0, lambda a=active: self.notify_tray(tr("Quick-Menu Bridge: {s}", s=tr("ACTIVE") if a else tr("PAUSED")))),
        )

        self._mod_summary: ModAuditSummary | None = None
        self._browse_results: list[ModSummary] = []
        self._save_locations: list[SaveLocation] = []
        self._save_backups: list[SaveBackupInfo] = []
        self._gfx_widgets: dict[str, QWidget] = {}
        self._user_widgets: dict[str, QWidget] = {}
        self._hook_mods: list[Any] = []
        self._cg_snapshot: dict[str, Any] = {}
        self._photo_entries: list[PhotoEntry] = []
        self._presets: list[dict[str, Any]] = load_preset_files(_presets_dir())
        self._nav_specs: list[tuple[str, str, int, bool]] = []

        self.setWindowTitle(f"OwlNoManSky {VERSION_NAME}")
        self.resize(1300, 840)
        self.setMinimumSize(980, 640)
        ico = asset_dir() / "owlnomanssky.ico"
        if ico.is_file():
            self.setWindowIcon(QIcon(str(ico)))

        if on_step:
            on_step(tr("Building interface..."), 35)
        self._build_ui()
        self._setup_tray()
        set_ui_sink(self._on_log_line, replay=True)
        log_startup_diagnostics(self.cfg, version=__version__)

        if on_step:
            on_step(tr("Scanning No Man's Sky..."), 75)
        self._refresh_header_state()
        self.refresh_mods()
        self.refresh_graphics()
        self.refresh_saves()
        self.refresh_tools_table()
        refresh_qol_studio(self)
        refresh_hooks_page(self, verify_exe=False)
        self._refresh_command_deck()
        if self.cfg.quick_menu_bridge_enabled and sys.platform == "win32":
            self._input_bridge.start()
            refresh_qol_studio(self)
            self._refresh_command_deck()

        self._sensor_timer = QTimer(self)
        self._sensor_timer.timeout.connect(self._poll_sensors)
        self._sensor_timer.start(8000)
        self._poll_sensors()

    # ── UI Shell ─────────────────────────────────────────────────────────────

    def _build_ui(self) -> None:
        root = QWidget()
        root.setObjectName("centralRoot")
        self.setCentralWidget(root)
        outer = QHBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # Sidebar navigation
        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(215)
        s_lay = QVBoxLayout(sidebar)
        s_lay.setContentsMargins(10, 14, 10, 12)
        s_lay.setSpacing(4)

        brand_row = QHBoxLayout()
        icon_lbl = QLabel()
        png = asset_dir() / "owlnomanssky.png"
        if png.is_file():
            icon_lbl.setPixmap(QPixmap(str(png)).scaled(32, 32, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        brand_row.addWidget(icon_lbl)
        brand_txt = QLabel(f"<b>OwlNoManSky</b><br><span style='font-size:10px;opacity:0.75'>{VERSION_NAME}</span>")
        brand_row.addWidget(brand_txt, 1)
        s_lay.addLayout(brand_row)
        s_lay.addSpacing(10)

        self._nav = QListWidget()
        self._nav.setObjectName("navList")
        self._nav.setIconSize(QSize(18, 18))
        self._nav_specs = [
            (tr("Command Deck"), "deck", 0, True),
            (tr("QoL && Pain-Point Fixes"), "qol", 1, True),
            (tr("Runtime Hooks"), "hooks", 2, False),
            (tr("Mods"), "mods", 3, True),
            (tr("Community && Nexus"), "nexus", 4, True),
            (tr("Graphics && MXML"), "sliders", 5, False),
            (tr("Saves"), "saves", 6, True),
            (tr("Crash Guard"), "shield", 7, True),
            (tr("Optimizers"), "rocket", 8, False),
            (tr("Gallery"), "gallery", 9, False),
            (tr("Tools"), "tools", 10, False),
            (tr("Settings && Logs"), "settings", 11, True),
        ]
        self._nav.currentRowChanged.connect(self._on_nav_changed)
        s_lay.addWidget(self._nav, 1)

        self._btn_launch = QPushButton(tr("Launch NMS"))
        self._btn_launch.setObjectName("accentButton")
        self._btn_launch.setMinimumHeight(38)
        self._btn_launch.clicked.connect(self._launch_game)
        s_lay.addWidget(self._btn_launch)

        self._lbl_game_status = QLabel("")
        self._lbl_game_status.setWordWrap(True)
        self._lbl_game_status.setStyleSheet("font-size:11px;")
        s_lay.addWidget(self._lbl_game_status)
        outer.addWidget(sidebar)

        # Content column
        right = QVBoxLayout()
        right.setContentsMargins(14, 10, 14, 8)
        right.setSpacing(8)

        # Top header strip
        hdr = QHBoxLayout()
        self._lbl_page_title = QLabel(tr("Command Deck"))
        self._lbl_page_title.setStyleSheet("font-size: 18px; font-weight: 800;")
        hdr.addWidget(self._lbl_page_title)
        hdr.addStretch(1)
        self._lbl_path_badge = QLabel("")
        self._lbl_path_badge.setStyleSheet("font-size:11px;")
        hdr.addWidget(self._lbl_path_badge)

        self._btn_mode_toggle = QPushButton()
        self._btn_mode_toggle.setObjectName("modeToggle")
        self._btn_mode_toggle.setCheckable(True)
        self._btn_mode_toggle.setChecked(self.cfg.ui_mode == "advanced")
        self._btn_mode_toggle.clicked.connect(self._on_mode_toggle_clicked)
        hdr.addWidget(self._btn_mode_toggle)

        self._cmb_theme_top = QComboBox()
        self._cmb_theme_top.setMinimumWidth(145)
        for m in THEME_MODES:
            self._cmb_theme_top.addItem(THEME_LABELS[m], m)
        ti = self._cmb_theme_top.findData(self.cfg.theme if self.cfg.theme in THEME_MODES else "atlas")
        self._cmb_theme_top.setCurrentIndex(max(0, ti))
        self._cmb_theme_top.currentIndexChanged.connect(self._on_theme_changed_top)
        hdr.addWidget(self._cmb_theme_top)

        self._cmb_profile_top = QComboBox()
        self._cmb_profile_top.setMinimumWidth(160)
        self._cmb_profile_top.currentIndexChanged.connect(self._on_profile_changed_top)
        hdr.addWidget(self._cmb_profile_top)
        right.addLayout(hdr)

        self._stack = QStackedWidget()
        self._stack.addWidget(self._build_command_deck_page())
        self._stack.addWidget(build_qol_studio_page(self))
        self._stack.addWidget(build_hooks_page(self))
        self._stack.addWidget(self._build_mods_page())
        self._stack.addWidget(self._build_browse_page())
        self._stack.addWidget(self._build_graphics_page())
        self._stack.addWidget(self._build_saves_page())
        self._stack.addWidget(self._build_crash_guard_page())
        self._stack.addWidget(self._build_optimizers_page())
        self._stack.addWidget(self._build_gallery_page())
        self._stack.addWidget(self._build_tools_page())
        self._stack.addWidget(self._build_settings_page())
        right.addWidget(self._stack, 1)

        # Bottom status / sensor strip
        foot = QHBoxLayout()
        self._lbl_status = QLabel(tr("Ready."))
        foot.addWidget(self._lbl_status, 1)
        self._lbl_sensors = QLabel("")
        self._lbl_sensors.setStyleSheet("font-size:11px;")
        foot.addWidget(self._lbl_sensors)
        right.addLayout(foot)

        outer.addLayout(right, 1)
        self._rebuild_nav()

    def _rebuild_nav(self) -> None:
        pal = resolve_theme(self.cfg.theme)
        is_adv = self.cfg.ui_mode == "advanced"
        self._btn_mode_toggle.setText(tr("Advanced Mode") if is_adv else tr("Easy Mode"))
        self._btn_mode_toggle.setChecked(is_adv)
        prev_stack_idx = self._stack.currentIndex()
        self._nav.blockSignals(True)
        self._nav.clear()
        select_row = 0
        for label, icon_key, stack_idx, easy_ok in self._nav_specs:
            if not is_adv and not easy_ok:
                continue
            it = QListWidgetItem(label)
            it.setData(Qt.ItemDataRole.UserRole, stack_idx)
            it.setIcon(qt_icon(icon_key, 18, pal.nav_fg))
            it.setSizeHint(QSize(185, 36))
            self._nav.addItem(it)
            if stack_idx == prev_stack_idx:
                select_row = self._nav.count() - 1
        self._nav.setCurrentRow(select_row)
        self._nav.blockSignals(False)
        self._on_nav_changed(select_row)

    def _on_mode_toggle_clicked(self) -> None:
        self.cfg.ui_mode = "advanced" if self._btn_mode_toggle.isChecked() else "easy"
        save_config(self.cfg)
        self._rebuild_nav()
        self._set_status(tr("Switched to {m} mode.", m=self.cfg.ui_mode))

    def _on_theme_changed_top(self, _idx: int) -> None:
        mode = str(self._cmb_theme_top.currentData() or "atlas")
        self._apply_live_theme(mode)

    def _apply_live_theme(self, mode: str) -> None:
        self.cfg.theme = mode
        save_config(self.cfg)
        qss, pal = build_qss(mode)
        self._app.setPalette(build_qpalette(pal))
        self._app.setStyleSheet(qss)
        if hasattr(self, "_cmb_theme"):
            idx = self._cmb_theme.findData(mode)
            if idx >= 0:
                self._cmb_theme.blockSignals(True)
                self._cmb_theme.setCurrentIndex(idx)
                self._cmb_theme.blockSignals(False)
        if hasattr(self, "_cmb_theme_top"):
            idx = self._cmb_theme_top.findData(mode)
            if idx >= 0:
                self._cmb_theme_top.blockSignals(True)
                self._cmb_theme_top.setCurrentIndex(idx)
                self._cmb_theme_top.blockSignals(False)
        self._rebuild_nav()

    def _on_nav_changed(self, row: int) -> None:
        item = self._nav.item(row) if row >= 0 else None
        if not item:
            return
        stack_idx = item.data(Qt.ItemDataRole.UserRole)
        if isinstance(stack_idx, int) and 0 <= stack_idx < self._stack.count():
            self._stack.setCurrentIndex(stack_idx)
            self._lbl_page_title.setText(item.text().replace("&&", "&"))

    def _set_status(self, text: str) -> None:
        self._lbl_status.setText(text)

    def _refresh_header_state(self) -> None:
        self._cmb_profile_top.blockSignals(True)
        self._cmb_profile_top.clear()
        cur_idx = 0
        for idx, p in enumerate(self.cfg.profiles):
            self._cmb_profile_top.addItem(f"{p.name} ({EDITION_LABELS.get(p.edition, p.edition)})", p.id)
            if p.id == self.cfg.active_profile_id:
                cur_idx = idx
        self._cmb_profile_top.setCurrentIndex(cur_idx)
        self._cmb_profile_top.blockSignals(False)

        valid = is_valid_nms_dir(self.cfg.game_dir)
        self._lbl_path_badge.setText(
            f"NMS: {self.cfg.game_dir}" if valid else tr("Game path not set — configure in Settings")
        )
        running = is_game_running()
        admin = is_process_elevated()
        parts = []
        parts.append(tr("Game running") if running else tr("Game closed"))
        if sys.platform == "win32":
            parts.append(tr("Admin") if admin else tr("Standard user"))
        self._lbl_game_status.setText("  |  ".join(parts))

    def _on_profile_changed_top(self, idx: int) -> None:
        pid = self._cmb_profile_top.itemData(idx)
        if not pid:
            return
        self.cfg.active_profile_id = str(pid)
        self.cfg.sync_from_active_profile()
        save_config(self.cfg)
        self._refresh_header_state()
        self.refresh_mods()
        self.refresh_graphics()
        self.refresh_saves()
        refresh_qol_studio(self)
        refresh_hooks_page(self, verify_exe=False)
        self._refresh_command_deck()

    def _launch_game(self) -> None:
        if self.cfg.crash_guard_watch_on_launch and sys.platform == "win32" and self._watch_handle is None:
            self._start_watch()
        prof = self.cfg.active_profile()
        url = prof.launch_url if prof else default_launch_url(self.cfg.game_edition)
        if url and safe_open_url(url):
            emit("INFO", f"Launched No Man's Sky via {url}")
            self._set_status(tr("Launching No Man's Sky..."))
            return
        exe = Path(self.cfg.game_dir) / "Binaries" / "NMS.exe"
        if exe.is_file():
            subprocess.Popen([str(exe)], cwd=str(exe.parent))
            emit("INFO", f"Launched {exe}")
            self._set_status(tr("Launching NMS.exe..."))
        else:
            QMessageBox.warning(self, APP_NAME, tr("No valid No Man's Sky executable or launch URL configured."))

    # ── Page 0: Command Deck (Welcoming Home Hub) ────────────────────────────

    def _build_command_deck_page(self) -> QWidget:
        host = QWidget()
        lay = QVBoxLayout(host)
        lay.setSpacing(12)

        hero = QFrame()
        hero.setObjectName("heroCard")
        hl = QVBoxLayout(hero)
        hl.setContentsMargins(18, 16, 18, 16)
        hl.setSpacing(8)
        top_r = QHBoxLayout()
        tcol = QVBoxLayout()
        t_lbl = QLabel(tr("No Man's Sky — Ready, Fast & Friction-Free"))
        t_lbl.setStyleSheet("font-size: 20px; font-weight: 800;")
        tcol.addWidget(t_lbl)
        self._lbl_deck_summary = QLabel("")
        self._lbl_deck_summary.setWordWrap(True)
        tcol.addWidget(self._lbl_deck_summary)
        top_r.addLayout(tcol, 1)
        b_bk = QPushButton(tr("Backup Saves Now"))
        b_bk.setObjectName("accentButton")
        b_bk.clicked.connect(self._backup_selected_save)
        b_exp = QPushButton(tr("Export OwlPack"))
        b_exp.clicked.connect(self._export_owlpack_dialog)
        b_imp = QPushButton(tr("Import OwlPack"))
        b_imp.clicked.connect(self._import_owlpack_dialog)
        top_r.addWidget(b_bk)
        top_r.addWidget(b_exp)
        top_r.addWidget(b_imp)
        hl.addLayout(top_r)

        pills = QHBoxLayout()
        self._lbl_pill_mods = QLabel("")
        self._lbl_pill_hooks = QLabel("")
        self._lbl_pill_bridge = QLabel("")
        self._lbl_pill_qol = QLabel("")
        for p in (self._lbl_pill_mods, self._lbl_pill_hooks, self._lbl_pill_bridge, self._lbl_pill_qol):
            pills.addWidget(p)
        pills.addStretch(1)
        hl.addLayout(pills)
        lay.addWidget(hero)

        qt_card, qtl = _card(tr("Instant Pain-Point Fixes"))
        grid_sw = QGridLayout()
        self.chk_deck_bridge = QCheckBox(tr("X Quick-Menu Enter/Space -> LMB Confirm Bridge"))
        self.chk_deck_bridge.toggled.connect(self._on_bridge_toggled)
        self.chk_deck_white = QCheckBox(tr("Disable Blinding White-Screen Transitions"))
        self.chk_deck_white.clicked.connect(lambda c: self._quick_update_user_setting("AllowWhiteScreenTransitions", "false" if c else "true"))
        self.chk_deck_instant = QCheckBox(tr("Instant UI Inputs (No Hold-to-Confirm Delay)"))
        self.chk_deck_instant.clicked.connect(lambda c: self._quick_update_user_setting("InstantUIInputs", "true" if c else "false"))
        self.chk_deck_build = QCheckBox(tr("Remove Base Complexity Limits"))
        self.chk_deck_build.clicked.connect(lambda c: self._quick_update_user_setting("BaseComplexityLimitsEnabled", "false" if c else "true"))
        grid_sw.addWidget(self.chk_deck_bridge, 0, 0)
        grid_sw.addWidget(self.chk_deck_white, 0, 1)
        grid_sw.addWidget(self.chk_deck_instant, 1, 0)
        grid_sw.addWidget(self.chk_deck_build, 1, 1)
        qtl.addLayout(grid_sw)
        lay.addWidget(qt_card)

        p_head = QLabel(tr("One-Click Experience Presets (Diff Preview Before Every Write)"))
        p_head.setStyleSheet("font-size: 14px; font-weight: 800;")
        lay.addWidget(p_head)
        pg = QGridLayout()
        pg.setSpacing(10)
        pal = resolve_theme(self.cfg.theme)
        for idx, preset in enumerate(self._presets):
            pid = str(preset.get("id") or "")
            guide = guide_for_preset(pid)
            card = QFrame()
            card.setObjectName("presetCard")
            cl = QVBoxLayout(card)
            cl.setContentsMargins(12, 10, 12, 10)
            cl.setSpacing(5)
            hr = QHBoxLayout()
            il = QLabel()
            ic = qt_icon(guide.icon if guide else "spark", 20, pal.accent)
            il.setPixmap(ic.pixmap(20, 20))
            hr.addWidget(il)
            tl = QLabel(f"<b>{html.escape(guide.title if guide else str(preset.get('name', pid)))}</b>")
            hr.addWidget(tl, 1)
            cl.addLayout(hr)
            desc = QLabel(guide.tagline if guide else str(preset.get("description", "")))
            desc.setWordWrap(True)
            cl.addWidget(desc)
            if guide:
                gf = QLabel(f"<span style='opacity:0.78'>{html.escape(guide.good_for)}</span>")
                gf.setWordWrap(True)
                cl.addWidget(gf)
            btn = QPushButton(tr("Preview && Apply"))
            btn.setObjectName("accentButton" if (guide and guide.featured) else "")
            btn.clicked.connect(lambda _=False, pr=preset: self._apply_preset_dict(pr))
            cl.addWidget(btn)
            pg.addWidget(card, idx // 2, idx % 2)
        lay.addLayout(pg)
        lay.addStretch(1)
        return _scroll(host)

    def _refresh_command_deck(self) -> None:
        if not hasattr(self, "_lbl_deck_summary"):
            return
        gd = self.cfg.game_dir
        valid = is_valid_nms_dir(gd)
        if valid:
            self._lbl_deck_summary.setText(tr("Active install: {p} ({ed}) | {n} save backup(s) stored", p=gd, ed=EDITION_LABELS.get(self.cfg.game_edition, self.cfg.game_edition), n=len(self._save_backups)))
        else:
            self._lbl_deck_summary.setText(tr("Select your No Man's Sky folder in Settings to unlock presets, QoL packs, and runtime hooks."))

        mods_n = len(self._mod_summary.mods) if self._mod_summary else 0
        self._lbl_pill_mods.setText(tr("{n} mod(s)", n=mods_n))
        self._lbl_pill_mods.setObjectName("pillOk" if valid else "pillWarn")

        hz = valid and is_nozavolochen_installed(gd)
        self._lbl_pill_hooks.setText(tr("Nozavolochen: ON") if hz else tr("Nozavolochen: OFF"))
        self._lbl_pill_hooks.setObjectName("pillOk" if hz else "pillWarn")

        br = self._input_bridge.is_running
        self._lbl_pill_bridge.setText(tr("X Bridge: ACTIVE") if br else tr("X Bridge: OFF"))
        self._lbl_pill_bridge.setObjectName("pillOk" if br else "pillWarn")

        qol_n = len(installed_qol_packs(gd)) if valid else 0
        self._lbl_pill_qol.setText(tr("{n}/3 QoL .EXML packs", n=qol_n))
        self._lbl_pill_qol.setObjectName("pillOk" if qol_n > 0 else "pillWarn")

        for lbl in (self._lbl_pill_mods, self._lbl_pill_hooks, self._lbl_pill_bridge, self._lbl_pill_qol):
            lbl.style().unpolish(lbl)
            lbl.style().polish(lbl)

        self.chk_deck_bridge.blockSignals(True)
        self.chk_deck_bridge.setChecked(bool(self.cfg.quick_menu_bridge_enabled))
        self.chk_deck_bridge.blockSignals(False)
        if valid:
            us = nms_user_settings_mxml(gd)
            if us.is_file():
                try:
                    props, _ = read_user_settings_properties(us)
                    self.chk_deck_white.setChecked(props.get("AllowWhiteScreenTransitions", "true").lower() == "false")
                    self.chk_deck_instant.setChecked(props.get("InstantUIInputs", "false").lower() == "true")
                    self.chk_deck_build.setChecked(props.get("BaseComplexityLimitsEnabled", "true").lower() == "false")
                except Exception:
                    pass

    def _on_bridge_toggled(self, checked: bool) -> None:
        self.cfg.quick_menu_bridge_enabled = bool(checked)
        self._input_bridge.configure(mode=self.cfg.quick_menu_bridge_mode, keys=self.cfg.quick_menu_bridge_keys)
        if checked:
            self._input_bridge.start()
        else:
            self._input_bridge.stop()
        save_config(self.cfg)
        if self._tray_bridge_act is not None:
            self._tray_bridge_act.blockSignals(True)
            self._tray_bridge_act.setChecked(checked)
            self._tray_bridge_act.blockSignals(False)
        refresh_qol_studio(self)
        self._refresh_command_deck()

    def _on_bridge_config_changed(self) -> None:
        self.cfg.quick_menu_bridge_mode = str(self._cmb_bridge_mode.currentData() or "smart_x")
        self.cfg.quick_menu_bridge_keys = str(self._cmb_bridge_keys.currentData() or "enter_space")
        self._input_bridge.configure(mode=self.cfg.quick_menu_bridge_mode, keys=self.cfg.quick_menu_bridge_keys)
        save_config(self.cfg)
        refresh_qol_studio(self)

    def _quick_update_user_setting(self, key: str, value: str) -> None:
        if not self.cfg.game_dir:
            QMessageBox.warning(self, APP_NAME, tr("Set a valid No Man's Sky folder in Settings first."))
            return
        try:
            write_user_settings_properties(nms_user_settings_mxml(self.cfg.game_dir), {key: value})
            self.refresh_graphics()
            refresh_qol_studio(self)
            self._refresh_command_deck()
            self._set_status(tr("Updated {k} = {v}", k=key, v=value))
        except Exception as exc:
            QMessageBox.warning(self, APP_NAME, str(exc))

    def _quick_update_graphics_setting(self, key: str, value: str) -> None:
        if not self.cfg.game_dir:
            QMessageBox.warning(self, APP_NAME, tr("Set a valid No Man's Sky folder in Settings first."))
            return
        try:
            write_graphics_properties(nms_graphics_mxml(self.cfg.game_dir), {key: value})
            self.refresh_graphics()
            refresh_qol_studio(self)
            self._set_status(tr("Updated {k} = {v}", k=key, v=value))
        except Exception as exc:
            QMessageBox.warning(self, APP_NAME, str(exc))

    def _preview_qol_pack(self, pack_id: str) -> None:
        skip_tut = bool(hasattr(self, "chk_qol_skip_tutorial") and self.chk_qol_skip_tutorial.isChecked())
        dlg = DiffConfirmDialog(tr("Preview QoL Pack (.EXML)"), tr("Generated loose .EXML partial override (plus companion AMUMSS .lua recipe)."), build_pack_preview_text(pack_id, skip_tutorial=skip_tut), self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self._install_qol_pack_ui(pack_id)

    def _install_qol_pack_ui(self, pack_id: str) -> None:
        if not is_valid_nms_dir(self.cfg.game_dir):
            QMessageBox.warning(self, APP_NAME, tr("Set a valid No Man's Sky folder in Settings first."))
            return
        skip_tut = bool(hasattr(self, "chk_qol_skip_tutorial") and self.chk_qol_skip_tutorial.isChecked())
        try:
            install_qol_pack(Path(self.cfg.game_dir), pack_id, skip_tutorial=skip_tut)
            self.refresh_mods()
            refresh_qol_studio(self)
            self._refresh_command_deck()
            QMessageBox.information(self, APP_NAME, tr("Installed QoL pack '{pid}' into GAMEDATA/MODS.", pid=pack_id))
        except Exception as exc:
            QMessageBox.warning(self, APP_NAME, str(exc))

    def _remove_qol_pack_ui(self, pack_id: str) -> None:
        if not is_valid_nms_dir(self.cfg.game_dir):
            return
        try:
            remove_qol_pack(Path(self.cfg.game_dir), pack_id)
            self.refresh_mods()
            refresh_qol_studio(self)
            self._refresh_command_deck()
        except Exception as exc:
            QMessageBox.warning(self, APP_NAME, str(exc))

    def _install_hook_catalog_item(self, item: Any) -> None:
        if not is_valid_nms_dir(self.cfg.game_dir):
            QMessageBox.warning(self, APP_NAME, tr("Set a valid No Man's Sky folder in Settings first."))
            return
        gd = Path(self.cfg.game_dir)
        self._set_status(tr("Installing {name} mod.toml...", name=item.name))
        self._runner.start(
            lambda: install_catalog_hook_toml(item, gd),
            on_ok=lambda p: (
                refresh_hooks_page(self, verify_exe=True),
                self.refresh_mods(),
                QMessageBox.information(self, APP_NAME, tr("Installed {n} -> {p}", n=item.name, p=p)),
            ),
            on_err=lambda exc: QMessageBox.warning(self, APP_NAME, str(exc)),
        )

    def _export_owlpack_dialog(self) -> None:
        path_str, _ = QFileDialog.getSaveFileName(self, tr("Export Community OwlPack"), str(Path(self.cfg.downloads_dir) / "MySetup.owlnms.json"), "OwlPack (*.owlnms.json);;JSON (*.json)")
        if not path_str:
            return
        gfx_vals = self._collect_gfx_values()
        us_vals = self._collect_user_values() if self._user_widgets else {}
        gd = self.cfg.game_dir
        kbs = read_keybindings(Path(gd) / "Binaries" / "SETTINGS" / "TKGAMESETTINGS.MXML") if gd else {}
        qols = installed_qol_packs(gd) if gd else []
        rec_mods = [{"name": m.name, "kind": m.kind} for m in (self._mod_summary.mods if self._mod_summary else [])]
        export_owlpack(
            Path(path_str),
            name=Path(path_str).stem.replace(".owlnms", ""),
            theme=self.cfg.theme,
            graphics_overrides=gfx_vals,
            user_settings_overrides=us_vals,
            keybindings=kbs,
            enabled_qol_packs=qols,
            recommended_mods=rec_mods,
        )
        QMessageBox.information(self, APP_NAME, tr("Exported OwlPack to:\n{p}", p=path_str))

    def _import_owlpack_dialog(self) -> None:
        path_str, _ = QFileDialog.getOpenFileName(self, tr("Import Community OwlPack"), self.cfg.downloads_dir, "OwlPack (*.owlnms.json *.json)")
        if not path_str:
            return
        try:
            bundle = import_owlpack(Path(path_str))
        except Exception as exc:
            QMessageBox.warning(self, APP_NAME, str(exc))
            return
        dlg = DiffConfirmDialog(tr("Import OwlPack: {name}", name=bundle.name), tr("Review bundle contents before applying:"), summarize_owlpack(bundle), self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            if bundle.theme in THEME_MODES:
                self._apply_live_theme(bundle.theme)
            if is_valid_nms_dir(self.cfg.game_dir):
                gd = Path(self.cfg.game_dir)
                if bundle.graphics_overrides:
                    write_graphics_properties(nms_graphics_mxml(gd), bundle.graphics_overrides)
                if bundle.user_settings_overrides:
                    write_user_settings_properties(nms_user_settings_mxml(gd), bundle.user_settings_overrides)
                if bundle.keybindings:
                    write_keybindings(gd / "Binaries" / "SETTINGS" / "TKGAMESETTINGS.MXML", bundle.keybindings)
                for pid in bundle.enabled_qol_packs:
                    install_qol_pack(gd, pid)
                self.refresh_graphics()
                self.refresh_mods()
                refresh_qol_studio(self)
                self._refresh_command_deck()
            QMessageBox.information(self, APP_NAME, tr("Imported OwlPack '{name}'.", name=bundle.name))
        except Exception as exc:
            QMessageBox.warning(self, APP_NAME, str(exc))

    # ── Page 1: Mods ─────────────────────────────────────────────────────────

    def _build_mods_page(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setSpacing(8)

        bar = QHBoxLayout()
        btn_install = QPushButton(tr("Install Archive (.zip/.7z/.rar/.pak)"))
        btn_install.setObjectName("accentButton")
        btn_install.clicked.connect(self._install_mod_dialog)
        bar.addWidget(btn_install)

        btn_refresh = QPushButton(tr("Refresh"))
        btn_refresh.clicked.connect(self.refresh_mods)
        bar.addWidget(btn_refresh)

        btn_open = QPushButton(tr("Open MODS Folder"))
        btn_open.clicked.connect(self._open_mods_folder)
        bar.addWidget(btn_open)

        bar.addStretch(1)
        self.chk_disable_all_mods = QCheckBox(tr("DisableAllMods (pause all mods)"))
        self.chk_disable_all_mods.toggled.connect(self._on_disable_all_toggled)
        bar.addWidget(self.chk_disable_all_mods)
        lay.addLayout(bar)

        self._lbl_legacy_warn = QLabel("")
        self._lbl_legacy_warn.setWordWrap(True)
        self._lbl_legacy_warn.setVisible(False)
        self._lbl_legacy_warn.setStyleSheet("padding:6px 10px;border:1px solid #d97706;border-radius:6px;")
        lay.addWidget(self._lbl_legacy_warn)

        self._btn_migrate_legacy = QPushButton(tr("Migrate Legacy PCBANKS/MODS -> GAMEDATA/MODS"))
        self._btn_migrate_legacy.setVisible(False)
        self._btn_migrate_legacy.clicked.connect(self._migrate_legacy)
        lay.addWidget(self._btn_migrate_legacy)

        self._tbl_mods = QTableWidget(0, 6)
        self._tbl_mods.setHorizontalHeaderLabels([tr("On"), tr("Mod Name"), tr("Format"), tr("Files"), tr("Size"), tr("Health / Conflicts")])
        self._tbl_mods.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self._tbl_mods.horizontalHeader().setSectionResizeMode(5, QHeaderView.ResizeMode.Stretch)
        self._tbl_mods.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self._tbl_mods.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._tbl_mods.itemChanged.connect(self._on_mod_check_changed)
        lay.addWidget(self._tbl_mods, 1)

        foot = QHBoxLayout()
        btn_up = QPushButton(tr("Move Up"))
        btn_up.clicked.connect(lambda: self._move_mod(-1))
        btn_dn = QPushButton(tr("Move Down"))
        btn_dn.clicked.connect(lambda: self._move_mod(1))
        btn_save = QPushButton(tr("Save GCMODSETTINGS.MXML"))
        btn_save.setObjectName("accentButton")
        btn_save.clicked.connect(self._save_mod_settings)
        btn_rm = QPushButton(tr("Remove Selected"))
        btn_rm.clicked.connect(self._remove_selected_mod)
        foot.addWidget(btn_up)
        foot.addWidget(btn_dn)
        foot.addWidget(btn_save)
        foot.addStretch(1)
        foot.addWidget(btn_rm)
        lay.addLayout(foot)

        self._lbl_mod_summary = QLabel("")
        lay.addWidget(self._lbl_mod_summary)
        return w

    def refresh_mods(self) -> None:
        gd = Path(self.cfg.game_dir) if self.cfg.game_dir else None
        if not gd or not is_valid_nms_dir(gd):
            self._mod_summary = None
            self._tbl_mods.setRowCount(0)
            self._lbl_mod_summary.setText(tr("Set a valid No Man's Sky folder in Settings to inspect mods."))
            self._lbl_legacy_warn.setVisible(False)
            self._btn_migrate_legacy.setVisible(False)
            return

        summary = scan_nms_mods(gd)
        self._mod_summary = summary
        self.chk_disable_all_mods.blockSignals(True)
        self.chk_disable_all_mods.setChecked(summary.disable_all_mods)
        self.chk_disable_all_mods.blockSignals(False)

        show_leg = bool(summary.legacy_pak_files or summary.has_obsolete_disablemods)
        if show_leg:
            self._lbl_legacy_warn.setText(
                tr(
                    "Legacy pre-5.5 layout detected: {paks} .pak file(s) in PCBANKS/MODS, DISABLEMODS.TXT: {dm}. Modern NMS reads GAMEDATA/MODS and GCMODSETTINGS.MXML.",
                    paks=len(summary.legacy_pak_files),
                    dm=tr("present") if summary.has_obsolete_disablemods else tr("no"),
                )
            )
        self._lbl_legacy_warn.setVisible(show_leg)
        self._btn_migrate_legacy.setVisible(show_leg)

        self._tbl_mods.blockSignals(True)
        self._tbl_mods.setRowCount(len(summary.mods))
        for r, mod in enumerate(summary.mods):
            chk = QTableWidgetItem()
            chk.setFlags(Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
            chk.setCheckState(Qt.CheckState.Checked if mod.enabled else Qt.CheckState.Unchecked)
            self._tbl_mods.setItem(r, 0, chk)
            self._tbl_mods.setItem(r, 1, QTableWidgetItem(mod.name))
            self._tbl_mods.setItem(r, 2, QTableWidgetItem(mod.kind.upper()))
            self._tbl_mods.setItem(r, 3, QTableWidgetItem(str(mod.file_count)))
            self._tbl_mods.setItem(r, 4, QTableWidgetItem(_human_size(mod.size_bytes)))
            notes = list(mod.issues)
            if mod.conflicts_with:
                notes.append(tr("Conflicts with: {mods}", mods=", ".join(mod.conflicts_with)))
            self._tbl_mods.setItem(r, 5, QTableWidgetItem(" | ".join(notes) if notes else tr("OK")))
        self._tbl_mods.blockSignals(False)

        self._lbl_mod_summary.setText(
            tr(
                "{count} mod(s) in GAMEDATA/MODS  |  {conflicts} conflict pair(s)",
                count=len(summary.mods),
                conflicts=len(summary.conflict_pairs),
            )
        )

    def _on_mod_check_changed(self, item: QTableWidgetItem) -> None:
        if item.column() != 0 or not self._mod_summary:
            return
        r = item.row()
        if 0 <= r < len(self._mod_summary.mods):
            self._mod_summary.mods[r].enabled = item.checkState() == Qt.CheckState.Checked

    def _on_disable_all_toggled(self, checked: bool) -> None:
        if self._mod_summary:
            self._mod_summary.disable_all_mods = checked

    def _move_mod(self, delta: int) -> None:
        if not self._mod_summary:
            return
        row = self._tbl_mods.currentRow()
        target = row + delta
        if row < 0 or not (0 <= target < len(self._mod_summary.mods)):
            return
        mods = self._mod_summary.mods
        mods[row], mods[target] = mods[target], mods[row]
        self._sync_table_from_summary()
        self._tbl_mods.selectRow(target)

    def _sync_table_from_summary(self) -> None:
        if not self._mod_summary:
            return
        self._tbl_mods.blockSignals(True)
        for r, mod in enumerate(self._mod_summary.mods):
            self._tbl_mods.item(r, 0).setCheckState(Qt.CheckState.Checked if mod.enabled else Qt.CheckState.Unchecked)
            self._tbl_mods.item(r, 1).setText(mod.name)
            self._tbl_mods.item(r, 2).setText(mod.kind.upper())
            self._tbl_mods.item(r, 3).setText(str(mod.file_count))
            self._tbl_mods.item(r, 4).setText(_human_size(mod.size_bytes))
            notes = list(mod.issues)
            if mod.conflicts_with:
                notes.append(tr("Conflicts with: {mods}", mods=", ".join(mod.conflicts_with)))
            self._tbl_mods.item(r, 5).setText(" | ".join(notes) if notes else tr("OK"))
        self._tbl_mods.blockSignals(False)

    def _save_mod_settings(self) -> None:
        if not self._mod_summary:
            return
        try:
            sync_and_save_mod_settings(
                Path(self.cfg.game_dir),
                self._mod_summary.mods,
                disable_all_mods=self.chk_disable_all_mods.isChecked(),
            )
            self._set_status(tr("Saved GCMODSETTINGS.MXML."))
            QMessageBox.information(self, APP_NAME, tr("Saved GCMODSETTINGS.MXML successfully."))
        except Exception as exc:
            QMessageBox.warning(self, APP_NAME, str(exc))

    def _install_mod_dialog(self) -> None:
        if not is_valid_nms_dir(self.cfg.game_dir):
            QMessageBox.warning(self, APP_NAME, tr("Set a valid No Man's Sky folder in Settings first."))
            return
        path_str, _ = QFileDialog.getOpenFileName(
            self, tr("Select No Man's Sky mod archive"), self.cfg.downloads_dir,
            "Mod Archives (*.zip *.7z *.rar *.pak);;All Files (*)",
        )
        if not path_str:
            return
        arc = Path(path_str)
        gd = Path(self.cfg.game_dir)
        self._set_status(tr("Installing {name}...", name=arc.name))
        self._runner.start(
            lambda: install_mod_archive(arc, gd),
            on_ok=lambda res: self._on_mod_installed(res, arc),
            on_err=lambda exc: QMessageBox.warning(self, APP_NAME, str(exc)),
        )

    def _on_mod_installed(self, res: Any, arc: Path) -> None:
        record_installed_mod(res.mod_name, res.installed_paths, self.cfg.game_dir, archive_name=arc.name)
        msg = tr("Installed '{name}' ({n} file(s)).", name=res.mod_name, n=len(res.installed_paths))
        if res.warnings:
            msg += "\n\n" + "\n".join(f"• {w}" for w in res.warnings)
        QMessageBox.information(self, APP_NAME, msg)
        self._set_status(tr("Installed {name}.", name=res.mod_name))
        self.refresh_mods()

    def _remove_selected_mod(self) -> None:
        if not self._mod_summary:
            return
        r = self._tbl_mods.currentRow()
        if not (0 <= r < len(self._mod_summary.mods)):
            return
        mod = self._mod_summary.mods[r]
        if QMessageBox.question(self, APP_NAME, tr("Remove mod '{name}' from GAMEDATA/MODS?", name=mod.name)) != QMessageBox.StandardButton.Yes:
            return
        try:
            remove_installed_mod(Path(self.cfg.game_dir), mod)
            self.refresh_mods()
        except Exception as exc:
            QMessageBox.warning(self, APP_NAME, str(exc))

    def _migrate_legacy(self) -> None:
        if QMessageBox.question(self, APP_NAME, tr("Move legacy .pak files from PCBANKS/MODS to GAMEDATA/MODS and remove obsolete DISABLEMODS.TXT?")) != QMessageBox.StandardButton.Yes:
            return
        try:
            moved, dm = migrate_legacy_mods(Path(self.cfg.game_dir))
            QMessageBox.information(
                self, APP_NAME,
                tr("Migrated {n} .pak file(s). DISABLEMODS.TXT removed: {dm}.", n=len(moved), dm=tr("Yes") if dm else tr("No")),
            )
            self.refresh_mods()
        except Exception as exc:
            QMessageBox.warning(self, APP_NAME, str(exc))

    def _open_mods_folder(self) -> None:
        if not self.cfg.game_dir:
            return
        md = nms_mods_dir(self.cfg.game_dir)
        md.mkdir(parents=True, exist_ok=True)
        open_path_cross_platform(md)

    # ── Page 2: Browse Nexus ─────────────────────────────────────────────────

    def _build_browse_page(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        tabs = QTabWidget()

        # Mods subtab
        tm = QWidget()
        ml = QVBoxLayout(tm)
        bar = QHBoxLayout()
        self._inp_nexus_q = QLineEdit()
        self._inp_nexus_q.setPlaceholderText(tr("Search No Man's Sky mods, author, ID, or Nexus URL..."))
        self._inp_nexus_q.returnPressed.connect(self._run_nexus_search)
        bar.addWidget(self._inp_nexus_q, 1)

        self._cmb_nexus_sort = TrComboBox()
        self._cmb_nexus_sort.addItems([*SORT_OPTIONS.keys(), *LOCAL_SORT_OPTIONS])
        bar.addWidget(self._cmb_nexus_sort)

        self.chk_hide_adult = QCheckBox(tr("Hide adult"))
        bar.addWidget(self.chk_hide_adult)

        btn_go = QPushButton(tr("Search"))
        btn_go.setObjectName("accentButton")
        btn_go.clicked.connect(self._run_nexus_search)
        bar.addWidget(btn_go)
        ml.addLayout(bar)

        self._tbl_nexus = QTableWidget(0, 6)
        self._tbl_nexus.setHorizontalHeaderLabels([tr("ID"), tr("Name"), tr("Author"), tr("Category"), tr("Endorsements"), tr("Tier")])
        self._tbl_nexus.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self._tbl_nexus.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self._tbl_nexus.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._tbl_nexus.itemSelectionChanged.connect(self._on_nexus_select)
        ml.addWidget(self._tbl_nexus, 1)

        self._lbl_nexus_summary = QLabel(tr("Select a mod to view its summary."))
        self._lbl_nexus_summary.setWordWrap(True)
        ml.addWidget(self._lbl_nexus_summary)

        ab = QHBoxLayout()
        btn_open = QPushButton(tr("Open on Nexus"))
        btn_open.clicked.connect(self._open_selected_nexus)
        btn_dl = QPushButton(tr("Download & Install (Premium API Key)"))
        btn_dl.setObjectName("accentButton")
        btn_dl.clicked.connect(self._download_selected_nexus)
        ab.addWidget(btn_open)
        ab.addWidget(btn_dl)
        ab.addStretch(1)
        ml.addLayout(ab)
        tabs.addTab(tm, tr("Mods"))

        # Collections subtab
        tc = QWidget()
        cl = QVBoxLayout(tc)
        btn_col = QPushButton(tr("Load Top NMS Collections"))
        btn_col.clicked.connect(self._load_collections)
        cl.addWidget(btn_col, 0, Qt.AlignmentFlag.AlignLeft)
        self._tbl_col = QTableWidget(0, 5)
        self._tbl_col.setHorizontalHeaderLabels([tr("Name"), tr("Author"), tr("Mods"), tr("Endorsements"), tr("Summary")])
        self._tbl_col.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self._tbl_col.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        self._tbl_col.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        cl.addWidget(self._tbl_col, 1)
        tabs.addTab(tc, tr("Collections"))

        # Curated Community Essential Packs subtab
        tp = QWidget()
        tpl = QVBoxLayout(tp)
        pbar = QHBoxLayout()
        pbar.addWidget(QLabel(tr("Live-verified Nexus Mods packs for No Man's Sky:")), 1)
        b_pe = QPushButton(tr("Export My OwlPack"))
        b_pe.clicked.connect(self._export_owlpack_dialog)
        b_pi = QPushButton(tr("Import OwlPack"))
        b_pi.clicked.connect(self._import_owlpack_dialog)
        pbar.addWidget(b_pe)
        pbar.addWidget(b_pi)
        tpl.addLayout(pbar)
        pack_host = QWidget()
        pack_lay = QVBoxLayout(pack_host)
        for cp in COMMUNITY_PACKS:
            c_box, c_bl = _card(f"{cp.title} — {cp.tagline}")
            for me in cp.mods:
                mr = QHBoxLayout()
                badge = " [HOOK]" if me.kind == "hook" else ""
                mr.addWidget(QLabel(f"<b>{html.escape(me.name)}{badge}</b> by {html.escape(me.author)} — {html.escape(me.summary)}"), 1)
                bo = QPushButton(tr("Nexus #{id}", id=me.mod_id))
                bo.clicked.connect(lambda _=False, u=me.nexus_url: safe_open_url(u))
                mr.addWidget(bo)
                c_bl.addLayout(mr)
            pack_lay.addWidget(c_box)
        pack_lay.addStretch(1)
        tpl.addWidget(_scroll(pack_host), 1)
        tabs.addTab(tp, tr("Curated Packs"))

        lay.addWidget(tabs)
        return w

    def _run_nexus_search(self) -> None:
        q = self._inp_nexus_q.text().strip()
        sort_lbl = self._cmb_nexus_sort.currentText()
        hide_ad = self.chk_hide_adult.isChecked()
        key = self.cfg.effective_api_key()
        self._set_status(tr("Searching Nexus Mods (No Man's Sky)..."))
        self._runner.start(
            lambda: browse_mods(game=GAME_DOMAIN, query=q, sort_label=sort_lbl, hide_adult=hide_ad, count=self.cfg.browse_page_size, api_key=key),
            on_ok=self._on_nexus_loaded,
            on_err=lambda exc: QMessageBox.warning(self, APP_NAME, str(exc)),
        )

    def _on_nexus_loaded(self, res: Any) -> None:
        self._browse_results = list(res.items)
        self._tbl_nexus.setRowCount(len(self._browse_results))
        for r, m in enumerate(self._browse_results):
            self._tbl_nexus.setItem(r, 0, QTableWidgetItem(str(m.mod_id)))
            self._tbl_nexus.setItem(r, 1, QTableWidgetItem(m.name))
            self._tbl_nexus.setItem(r, 2, QTableWidgetItem(m.author))
            self._tbl_nexus.setItem(r, 3, QTableWidgetItem(m.category))
            self._tbl_nexus.setItem(r, 4, QTableWidgetItem(f"{m.endorsements:,}"))
            self._tbl_nexus.setItem(r, 5, QTableWidgetItem(m.tier))
        self._set_status(tr("Loaded {n} mod(s) from Nexus Mods.", n=len(self._browse_results)))

    def _on_nexus_select(self) -> None:
        r = self._tbl_nexus.currentRow()
        if 0 <= r < len(self._browse_results):
            m = self._browse_results[r]
            self._lbl_nexus_summary.setText(f"<b>{html.escape(m.name)}</b> v{html.escape(m.version)} — {html.escape(m.summary)}")

    def _open_selected_nexus(self) -> None:
        r = self._tbl_nexus.currentRow()
        if 0 <= r < len(self._browse_results):
            safe_open_url(f"https://www.nexusmods.com/{GAME_DOMAIN}/mods/{self._browse_results[r].mod_id}")

    def _download_selected_nexus(self) -> None:
        r = self._tbl_nexus.currentRow()
        if not (0 <= r < len(self._browse_results)):
            return
        key = self.cfg.effective_api_key()
        if not key:
            QMessageBox.information(self, APP_NAME, tr("Add your Nexus Mods API key in Settings to download directly (or click 'Open on Nexus')."))
            return
        if not is_valid_nms_dir(self.cfg.game_dir):
            QMessageBox.warning(self, APP_NAME, tr("Set a valid No Man's Sky folder in Settings first."))
            return
        mod = self._browse_results[r]
        gd = Path(self.cfg.game_dir)
        dl_dir = Path(self.cfg.downloads_dir)

        def _job():
            files = list_mod_files(key, mod.mod_id, GAME_DOMAIN)
            if not files:
                raise RuntimeError(tr("No files found for this mod."))
            chosen = next((f for f in files if f.category_name.upper() == "MAIN"), files[0])
            url = get_download_url(key, mod.mod_id, chosen.file_id, GAME_DOMAIN)
            arc = stream_download(url, dl_dir, chosen.file_name or f"mod_{mod.mod_id}.zip")
            return install_mod_archive(arc, gd, mod_name=mod.name), arc

        self._set_status(tr("Downloading {name}...", name=mod.name))
        self._runner.start(
            _job,
            on_ok=lambda tup: self._on_mod_installed(tup[0], tup[1]),
            on_err=lambda exc: QMessageBox.warning(self, APP_NAME, str(exc)),
        )

    def _load_collections(self) -> None:
        key = self.cfg.effective_api_key()
        self._runner.start(
            lambda: browse_collections(game=GAME_DOMAIN, count=20, api_key=key),
            on_ok=self._on_collections_loaded,
            on_err=lambda exc: QMessageBox.warning(self, APP_NAME, str(exc)),
        )

    def _on_collections_loaded(self, cols: list[CollectionSummary]) -> None:
        self._tbl_col.setRowCount(len(cols))
        for r, c in enumerate(cols):
            self._tbl_col.setItem(r, 0, QTableWidgetItem(c.name))
            self._tbl_col.setItem(r, 1, QTableWidgetItem(c.author))
            self._tbl_col.setItem(r, 2, QTableWidgetItem(str(c.mod_count)))
            self._tbl_col.setItem(r, 3, QTableWidgetItem(f"{c.endorsements:,}"))
            self._tbl_col.setItem(r, 4, QTableWidgetItem(c.summary))

    # ── Page 3: Graphics (MXML Studio) ───────────────────────────────────────

    def _build_graphics_page(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)

        top = QHBoxLayout()
        self._cmb_preset = QComboBox()
        self._presets = load_preset_files(_presets_dir())
        for pr in self._presets:
            self._cmb_preset.addItem(pr.get("name", pr["id"]))
        top.addWidget(QLabel(tr("Preset:")))
        top.addWidget(self._cmb_preset, 1)

        btn_preset = QPushButton(tr("Preview && Apply Preset"))
        btn_preset.setObjectName("accentButton")
        btn_preset.clicked.connect(self._apply_selected_preset)
        top.addWidget(btn_preset)

        btn_cpu = QPushButton(tr("Auto-Tune CPU Threads"))
        btn_cpu.clicked.connect(self._autotune_threads)
        top.addWidget(btn_cpu)

        self.chk_gfx_ro = QCheckBox(tr("Read-Only"))
        self.chk_gfx_ro.clicked.connect(self._toggle_gfx_readonly)
        top.addWidget(self.chk_gfx_ro)
        lay.addLayout(top)

        tabs = QTabWidget()

        # Structured form
        form_host = QWidget()
        form = QFormLayout(form_host)
        for meta in GRAPHICS_SCHEMA:
            if meta.kind == "bool":
                wdg: QWidget = QCheckBox(meta.description)
            elif meta.kind == "enum":
                cb = QComboBox()
                cb.addItems(meta.choices)
                cb.setToolTip(meta.description)
                wdg = cb
            elif meta.kind == "int":
                sb = QSpinBox()
                sb.setRange(int(meta.minimum), int(meta.maximum))
                sb.setToolTip(meta.description)
                wdg = sb
            else:
                dsb = QDoubleSpinBox()
                dsb.setRange(meta.minimum, meta.maximum)
                dsb.setDecimals(2)
                dsb.setSingleStep(0.1 if meta.maximum <= 2.0 else 1.0)
                dsb.setToolTip(meta.description)
                wdg = dsb
            self._gfx_widgets[meta.key] = wdg
            form.addRow(f"<b>{meta.label}</b><br><span style='font-size:10px;opacity:0.7'>{meta.key}</span>", wdg)
        tabs.addTab(_scroll(form_host), tr("Visual Editor"))

        # GCUSERSETTINGSDATA.MXML subtab (UI, Quick-Menu, Comfort & Build Limits)
        user_host = QWidget()
        uform = QFormLayout(user_host)
        for umeta in USER_SETTINGS_SCHEMA:
            if umeta.kind == "bool":
                uwdg: QWidget = QCheckBox(umeta.description)
            elif umeta.kind == "int":
                sb = QSpinBox()
                sb.setRange(int(umeta.minimum), int(umeta.maximum))
                sb.setToolTip(umeta.description)
                uwdg = sb
            else:
                dsb = QDoubleSpinBox()
                dsb.setRange(umeta.minimum, umeta.maximum)
                dsb.setDecimals(2)
                dsb.setToolTip(umeta.description)
                uwdg = dsb
            self._user_widgets[umeta.key] = uwdg
            uform.addRow(f"<b>{umeta.label}</b><br><span style='font-size:10px;opacity:0.7'>{umeta.key}</span>", uwdg)
        btn_save_user = QPushButton(tr("Save GCUSERSETTINGSDATA.MXML"))
        btn_save_user.setObjectName("accentButton")
        btn_save_user.clicked.connect(self._save_user_settings_ui)
        uform.addRow("", btn_save_user)
        tabs.addTab(_scroll(user_host), tr("User Settings (Comfort/UI)"))

        # Raw XML editor
        raw_host = QWidget()
        rl = QVBoxLayout(raw_host)
        self._txt_gfx_raw = QPlainTextEdit()
        self._txt_gfx_raw.setFont(mono_font(9))
        rl.addWidget(self._txt_gfx_raw, 1)
        tabs.addTab(raw_host, tr("Raw MXML"))

        lay.addWidget(tabs, 1)

        foot = QHBoxLayout()
        btn_ref = QPushButton(tr("Reload"))
        btn_ref.clicked.connect(self.refresh_graphics)
        btn_bak = QPushButton(tr("Open Backups Folder"))
        btn_bak.clicked.connect(lambda: open_path_cross_platform(get_mxml_backups_dir()) if get_mxml_backups_dir().exists() else None)
        btn_save = QPushButton(tr("Preview Diff && Save"))
        btn_save.setObjectName("accentButton")
        btn_save.clicked.connect(self._save_graphics_with_diff)
        foot.addWidget(btn_ref)
        foot.addWidget(btn_bak)
        foot.addStretch(1)
        foot.addWidget(btn_save)
        lay.addLayout(foot)
        return w

    def refresh_graphics(self) -> None:
        if not self.cfg.game_dir:
            return
        gfx = nms_graphics_mxml(self.cfg.game_dir)
        self.chk_gfx_ro.blockSignals(True)
        self.chk_gfx_ro.setChecked(is_readonly(gfx))
        self.chk_gfx_ro.blockSignals(False)
        if not gfx.is_file():
            self._txt_gfx_raw.setPlainText(tr("# TKGRAPHICSSETTINGS.MXML not found yet.\n# Launch No Man's Sky once, or apply a preset to create it."))
            return
        try:
            self._txt_gfx_raw.setPlainText(read_mxml_text(gfx))
            props, _ = read_graphics_properties(gfx)
        except Exception as exc:
            self._set_status(tr("Invalid TKGRAPHICSSETTINGS.MXML: {exc}", exc=exc))
            return
        for meta in GRAPHICS_SCHEMA:
            val = props.get(meta.key, meta.default)
            wdg = self._gfx_widgets[meta.key]
            if isinstance(wdg, QCheckBox):
                wdg.setChecked(val.lower() == "true")
            elif isinstance(wdg, QComboBox):
                idx = wdg.findText(val)
                if idx >= 0:
                    wdg.setCurrentIndex(idx)
            elif isinstance(wdg, QSpinBox):
                try:
                    wdg.setValue(int(float(val)))
                except ValueError:
                    pass
            elif isinstance(wdg, QDoubleSpinBox):
                try:
                    wdg.setValue(float(val))
                except ValueError:
                    pass

        us = Path(self.cfg.game_dir) / "Binaries" / "SETTINGS" / "GCUSERSETTINGSDATA.MXML"
        if us.is_file() and self._user_widgets:
            try:
                uprops, _ = read_user_settings_properties(us)
                for umeta in USER_SETTINGS_SCHEMA:
                    uval = uprops.get(umeta.key, umeta.default)
                    uwdg = self._user_widgets[umeta.key]
                    if isinstance(uwdg, QCheckBox):
                        uwdg.setChecked(uval.lower() == "true")
                    elif isinstance(uwdg, QSpinBox):
                        try:
                            uwdg.setValue(int(float(uval)))
                        except ValueError:
                            pass
                    elif isinstance(uwdg, QDoubleSpinBox):
                        try:
                            uwdg.setValue(float(uval))
                        except ValueError:
                            pass
            except Exception as exc:
                self._set_status(tr("Invalid GCUSERSETTINGSDATA.MXML: {exc}", exc=exc))

    def _collect_user_values(self) -> dict[str, str]:
        out: dict[str, str] = {}
        for umeta in USER_SETTINGS_SCHEMA:
            wdg = self._user_widgets.get(umeta.key)
            if isinstance(wdg, QCheckBox):
                out[umeta.key] = "true" if wdg.isChecked() else "false"
            elif isinstance(wdg, QSpinBox):
                out[umeta.key] = str(wdg.value())
            elif isinstance(wdg, QDoubleSpinBox):
                out[umeta.key] = f"{wdg.value():.6f}"
        return out

    def _save_user_settings_ui(self) -> None:
        if not self.cfg.game_dir:
            return
        try:
            write_user_settings_properties(nms_user_settings_mxml(self.cfg.game_dir), self._collect_user_values())
            refresh_qol_studio(self)
            self._refresh_command_deck()
            QMessageBox.information(self, APP_NAME, tr("Saved GCUSERSETTINGSDATA.MXML (backup created)."))
        except Exception as exc:
            QMessageBox.warning(self, APP_NAME, str(exc))

    def _collect_gfx_values(self) -> dict[str, str]:
        out: dict[str, str] = {}
        for meta in GRAPHICS_SCHEMA:
            wdg = self._gfx_widgets[meta.key]
            if isinstance(wdg, QCheckBox):
                out[meta.key] = "true" if wdg.isChecked() else "false"
            elif isinstance(wdg, QComboBox):
                out[meta.key] = wdg.currentText()
            elif isinstance(wdg, QSpinBox):
                out[meta.key] = str(wdg.value())
            elif isinstance(wdg, QDoubleSpinBox):
                out[meta.key] = f"{wdg.value():.6f}"
        return out

    def _autotune_threads(self) -> None:
        hi, lo = recommend_cpu_threads()
        self._gfx_widgets["NumHighThreads"].setValue(hi)  # type: ignore[attr-defined]
        self._gfx_widgets["NumLowThreads"].setValue(lo)  # type: ignore[attr-defined]
        self._set_status(tr("Suggested CPU threads: NumHighThreads={hi}, NumLowThreads={lo} ({cores} logical).", hi=hi, lo=lo, cores=os.cpu_count() or 4))

    def _apply_selected_preset(self) -> None:
        idx = self._cmb_preset.currentIndex()
        if not (0 <= idx < len(self._presets)):
            return
        self._apply_preset_dict(self._presets[idx])

    def _apply_preset_dict(self, preset: dict[str, Any]) -> None:
        if not self.cfg.game_dir:
            QMessageBox.warning(self, APP_NAME, tr("Set a valid No Man's Sky folder in Settings first."))
            return
        updates = dict(preset["values"])
        if preset.get("id") in ("balanced", "welcoming_fast_start", "high_fps", "ultra_wide"):
            hi, lo = recommend_cpu_threads()
            updates["NumHighThreads"] = str(hi)
            updates["NumLowThreads"] = str(lo)
        user_updates = dict(preset.get("user_settings") or {})
        qol_ids = list(preset.get("qol_packs") or [])
        enable_br = bool(preset.get("enable_bridge"))
        gfx = nms_graphics_mxml(self.cfg.game_dir)
        before = read_mxml_text(gfx) if gfx.is_file() else ""
        _, root = read_graphics_properties(gfx) if gfx.is_file() else ({}, None)
        import xml.etree.ElementTree as ET
        after = build_updated_graphics_xml(root if root is not None else ET.Element("Data", {"template": "TkGraphicsSettings"}), updates)
        extra_lines = []
        if user_updates:
            extra_lines.append("\n--- GCUSERSETTINGSDATA.MXML updates ---")
            extra_lines.extend(f"+ {k} = {v}" for k, v in user_updates.items())
        if qol_ids:
            extra_lines.append(f"\n--- QoL .EXML packs to install: {', '.join(qol_ids)} ---")
        if enable_br:
            extra_lines.append("\n--- Will enable X Quick-Menu Enter/Space Confirm Bridge ---")
        diff_body = unified_diff_text(before, after) + ("\n" + "\n".join(extra_lines) if extra_lines else "")
        dlg = DiffConfirmDialog(
            tr("Apply Preset: {name}", name=preset["name"]),
            preset.get("description", ""),
            diff_body,
            self,
        )
        if dlg.exec() == QDialog.DialogCode.Accepted:
            try:
                write_graphics_properties(gfx, updates, allow_readonly_override=False)
                if user_updates:
                    write_user_settings_properties(nms_user_settings_mxml(self.cfg.game_dir), user_updates)
                for pid in qol_ids:
                    install_qol_pack(Path(self.cfg.game_dir), pid)
                if enable_br:
                    self._on_bridge_toggled(True)
                self.refresh_graphics()
                self.refresh_mods()
                refresh_qol_studio(self)
                self._refresh_command_deck()
                self._set_status(tr("Applied preset '{name}'.", name=preset["name"]))
            except Exception as exc:
                QMessageBox.warning(self, APP_NAME, str(exc))

    def _save_graphics_with_diff(self) -> None:
        if not self.cfg.game_dir:
            return
        gfx = nms_graphics_mxml(self.cfg.game_dir)
        updates = self._collect_gfx_values()
        before = read_mxml_text(gfx) if gfx.is_file() else ""
        import xml.etree.ElementTree as ET
        _, root = read_graphics_properties(gfx) if gfx.is_file() else ({}, None)
        after = build_updated_graphics_xml(root if root is not None else ET.Element("Data", {"template": "TkGraphicsSettings"}), updates)
        dlg = DiffConfirmDialog(tr("Save TKGRAPHICSSETTINGS.MXML"), tr("Review changes before writing (automatic backup will be created)."), unified_diff_text(before, after), self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            try:
                write_graphics_properties(gfx, updates)
                self.refresh_graphics()
                self._set_status(tr("Saved TKGRAPHICSSETTINGS.MXML."))
            except Exception as exc:
                QMessageBox.warning(self, APP_NAME, str(exc))

    def _toggle_gfx_readonly(self) -> None:
        if not self.cfg.game_dir:
            return
        gfx = nms_graphics_mxml(self.cfg.game_dir)
        try:
            set_readonly(gfx, self.chk_gfx_ro.isChecked())
        except Exception as exc:
            QMessageBox.warning(self, APP_NAME, str(exc))
            self.chk_gfx_ro.setChecked(is_readonly(gfx))

    # ── Page 4: Saves ────────────────────────────────────────────────────────

    def _build_saves_page(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)

        c1, l1 = _card(tr("Detected Save Locations"))
        self._tbl_saves = QTableWidget(0, 4)
        self._tbl_saves.setHorizontalHeaderLabels([tr("Edition"), tr("Files"), tr("Size"), tr("Path")])
        self._tbl_saves.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self._tbl_saves.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self._tbl_saves.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        l1.addWidget(self._tbl_saves)
        b1 = QHBoxLayout()
        btn_bk = QPushButton(tr("Backup Selected Save Now"))
        btn_bk.setObjectName("accentButton")
        btn_bk.clicked.connect(self._backup_selected_save)
        btn_op = QPushButton(tr("Open Save Folder"))
        btn_op.clicked.connect(self._open_selected_save)
        btn_rf = QPushButton(tr("Refresh"))
        btn_rf.clicked.connect(self.refresh_saves)
        b1.addWidget(btn_bk)
        b1.addWidget(btn_op)
        b1.addWidget(btn_rf)
        b1.addStretch(1)
        l1.addLayout(b1)
        lay.addWidget(c1)

        c2, l2 = _card(tr("Save Backups"))
        self._tbl_save_bks = QTableWidget(0, 3)
        self._tbl_save_bks.setHorizontalHeaderLabels([tr("Backup Archive"), tr("Size"), tr("Created")])
        self._tbl_save_bks.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self._tbl_save_bks.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self._tbl_save_bks.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        l2.addWidget(self._tbl_save_bks)
        b2 = QHBoxLayout()
        btn_rs = QPushButton(tr("Restore Selected Backup"))
        btn_rs.clicked.connect(self._restore_selected_save)
        btn_del = QPushButton(tr("Delete Backup"))
        btn_del.clicked.connect(self._delete_selected_save_backup)
        b2.addWidget(btn_rs)
        b2.addWidget(btn_del)
        b2.addStretch(1)
        l2.addLayout(b2)
        lay.addWidget(c2, 1)
        return w

    def refresh_saves(self) -> None:
        gd = Path(self.cfg.game_dir) if self.cfg.game_dir else None
        self._save_locations = discover_save_locations(gd)
        self._tbl_saves.setRowCount(len(self._save_locations))
        for r, loc in enumerate(self._save_locations):
            self._tbl_saves.setItem(r, 0, QTableWidgetItem(loc.label))
            self._tbl_saves.setItem(r, 1, QTableWidgetItem(str(loc.file_count)))
            self._tbl_saves.setItem(r, 2, QTableWidgetItem(_human_size(loc.total_bytes)))
            self._tbl_saves.setItem(r, 3, QTableWidgetItem(str(loc.path)))

        self._save_backups = list_save_backups()
        self._tbl_save_bks.setRowCount(len(self._save_backups))
        for r, bk in enumerate(self._save_backups):
            self._tbl_save_bks.setItem(r, 0, QTableWidgetItem(bk.name))
            self._tbl_save_bks.setItem(r, 1, QTableWidgetItem(_human_size(bk.size_bytes)))
            self._tbl_save_bks.setItem(r, 2, QTableWidgetItem(_dt.datetime.fromtimestamp(bk.created_ts).strftime("%Y-%m-%d %H:%M:%S")))

    def _backup_selected_save(self) -> None:
        r = self._tbl_saves.currentRow()
        if r < 0 and self._save_locations:
            r = 0
        if not (0 <= r < len(self._save_locations)):
            return
        loc = self._save_locations[r]
        try:
            out = backup_saves(loc)
            QMessageBox.information(self, APP_NAME, tr("Save backup created:\n{name}", name=out.name))
            self.refresh_saves()
        except Exception as exc:
            QMessageBox.warning(self, APP_NAME, str(exc))

    def _open_selected_save(self) -> None:
        r = self._tbl_saves.currentRow()
        if 0 <= r < len(self._save_locations):
            open_path_cross_platform(self._save_locations[r].path)

    def _restore_selected_save(self) -> None:
        rb = self._tbl_save_bks.currentRow()
        rl = self._tbl_saves.currentRow()
        if rl < 0 and self._save_locations:
            rl = 0
        if not (0 <= rb < len(self._save_backups)) or not (0 <= rl < len(self._save_locations)):
            return
        bk = self._save_backups[rb]
        loc = self._save_locations[rl]
        if QMessageBox.question(self, APP_NAME, tr("Restore '{bk}' into '{loc}'?\n\nA safety backup of your current saves will be created first.", bk=bk.name, loc=loc.label)) != QMessageBox.StandardButton.Yes:
            return
        try:
            restore_save_backup(bk.path, loc)
            QMessageBox.information(self, APP_NAME, tr("Save backup restored successfully."))
            self.refresh_saves()
        except Exception as exc:
            QMessageBox.warning(self, APP_NAME, str(exc))

    def _delete_selected_save_backup(self) -> None:
        rb = self._tbl_save_bks.currentRow()
        if not (0 <= rb < len(self._save_backups)):
            return
        bk = self._save_backups[rb]
        if QMessageBox.question(self, APP_NAME, tr("Delete backup '{name}'?", name=bk.name)) == QMessageBox.StandardButton.Yes:
            bk.path.unlink(missing_ok=True)
            self.refresh_saves()

    # ── Page 5: Vulkan Crash Guard ───────────────────────────────────────────

    def _build_crash_guard_page(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)

        bar = QHBoxLayout()
        btn_scan = QPushButton(tr("Run Vulkan Crash Scan"))
        btn_scan.setObjectName("accentButton")
        btn_scan.clicked.connect(self._cg_scan)
        bar.addWidget(btn_scan)

        self._btn_watch = QPushButton(tr("Watch Next Launch"))
        self._btn_watch.clicked.connect(self._toggle_watch)
        bar.addWidget(self._btn_watch)

        btn_restore = QPushButton(tr("Restore All Quarantined"))
        btn_restore.clicked.connect(lambda: self._cg_mutate("RestoreAll", tr("Restore all quarantined proxies & mods")))
        bar.addWidget(btn_restore)

        btn_export = QPushButton(tr("Export Report"))
        btn_export.clicked.connect(self._cg_export)
        bar.addWidget(btn_export)
        bar.addStretch(1)
        lay.addLayout(bar)

        cv, lv = _card(tr("Verdict Summary"))
        self._lbl_cg_verdict = QLabel(tr("Click 'Run Vulkan Crash Scan' to inspect NMS.exe crashes, Vulkan layers, overlays, and MXML health."))
        self._lbl_cg_verdict.setWordWrap(True)
        lv.addWidget(self._lbl_cg_verdict)
        lay.addWidget(cv)

        act_row = QHBoxLayout()
        for label, action, kw in (
            (tr("Close Overlays"), "KillOverlays", {}),
            (tr("Quarantine Binaries/ Proxies"), "QuarantineProxies", {}),
            (tr("Bisect Half of Mods"), "QuarantineMods", {"mod_mode": "BisectHalf"}),
            (tr("0-Mod Baseline"), "QuarantineMods", {"mod_mode": "All"}),
            (tr("Reset Corrupt Graphics XML"), "ResetGraphicsSettings", {}),
            (tr("Enable WER Dumps (Admin)"), "EnableWerDumps", {}),
        ):
            b = QPushButton(label)
            b.clicked.connect(lambda _=False, a=action, l=label, k=kw: self._cg_mutate(a, l, **k))
            act_row.addWidget(b)
        act_row.addStretch(1)
        lay.addLayout(act_row)

        self._txt_cg_out = QPlainTextEdit()
        self._txt_cg_out.setReadOnly(True)
        self._txt_cg_out.setFont(mono_font(9))
        lay.addWidget(self._txt_cg_out, 1)
        return w

    def _cg_scan(self) -> None:
        self._set_status(tr("Running Vulkan Crash Guard scan..."))
        self._runner.start(
            lambda: cg_run_action("Scan", self.cfg.game_dir),
            on_ok=self._on_cg_scan_ok,
            on_err=lambda exc: self._txt_cg_out.setPlainText(str(exc)),
        )

    def _on_cg_scan_ok(self, env: Any) -> None:
        self._cg_snapshot = env.data
        v = env.data.get("verdict") or {}
        ev = env.data.get("events") or {}
        au = env.data.get("audit") or {}
        self._lbl_cg_verdict.setText(
            f"<b>[{html.escape(str(v.get('severity', 'INFO')))}] {html.escape(str(v.get('headline', '')))}</b><br>"
            f"{html.escape(str(v.get('explanation', '')))}"
        )
        lines = [
            f"Admin: {env.is_admin}  |  WER LocalDumps: {env.data.get('werEnabled')}",
            f"Event 1000 crashes: {len(ev.get('appCrashes1000') or [])}  |  WER 1001: {ev.get('werReports1001', 0)}  |  GPU TDR 4101: {ev.get('gpuTdr4101', 0)}",
            f"Dozen/dzn conflict: {au.get('vulkanDozenConflict')}  |  OOM: {au.get('vulkanOutOfMemory')}  |  DeviceLost: {au.get('vulkanDeviceLost')}",
            f"Graphics XML valid: {au.get('graphicsXmlValid')}  |  DisableAllMods: {au.get('disableAllModsFlag')}",
            "",
            "Evidence:",
            *[f"  - {e}" for e in (v.get("evidence") or ["(none)"])],
            "",
            "Running Overlays:",
            *[f"  - {o.get('displayName')} (PID {o.get('pid')}, risk={o.get('risk')}, protected={o.get('protected')})" for o in (env.data.get("overlays") or [])],
            "",
            "FullLog.txt Tail:",
            *(au.get("fullLogTail") or ["(no FullLog.txt found)"]),
        ]
        self._txt_cg_out.setPlainText("\n".join(lines))
        self._set_status(tr("Crash Guard scan complete."))

    def _cg_mutate(self, action: str, label: str, **kwargs: Any) -> None:
        try:
            dry = cg_run_action(action, self.cfg.game_dir, dry_run=True, **kwargs)
        except Exception as exc:
            QMessageBox.warning(self, APP_NAME, str(exc))
            return
        planned = dry.data.get("planned") or []
        if not planned:
            QMessageBox.information(self, APP_NAME, tr("Nothing to change for: {label}", label=label))
            return
        dlg = DiffConfirmDialog(tr("Confirm: {label}", label=label), tr("Preview of planned changes:"), "\n".join(f"• {p}" for p in planned), self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            try:
                cg_run_action(action, self.cfg.game_dir, dry_run=False, **kwargs)
                self._cg_scan()
                self.refresh_mods()
            except Exception as exc:
                QMessageBox.warning(self, APP_NAME, str(exc))

    def _cg_export(self) -> None:
        try:
            env = cg_run_action("ExportReport", self.cfg.game_dir)
            QMessageBox.information(self, APP_NAME, tr("Exported report to:\n{p}", p=env.data.get("outputPath", "")))
        except Exception as exc:
            QMessageBox.warning(self, APP_NAME, str(exc))

    def _toggle_watch(self) -> None:
        if self._watch_handle is not None:
            self._watch_handle.cancel()
            self._watch_handle = None
            self._btn_watch.setText(tr("Watch Next Launch"))
            self._set_status(tr("Crash Watch stopped."))
            return
        self._start_watch()

    def _start_watch(self) -> None:
        try:
            self._watch_handle = start_watch_stream(
                self.cfg.game_dir,
                on_event=lambda ev: QTimer.singleShot(0, lambda e=ev: self._on_watch_event(e)),
                on_done=lambda: QTimer.singleShot(0, self._on_watch_done),
            )
            self._btn_watch.setText(tr("Stop Watching"))
            self._set_status(tr("Watching for NMS.exe launch..."))
        except Exception as exc:
            QMessageBox.warning(self, APP_NAME, str(exc))

    def _on_watch_event(self, ev: dict[str, Any]) -> None:
        kind = ev.get("event", "")
        if kind != "heartbeat":
            self._txt_cg_out.appendPlainText(f"[{ev.get('ts', '')}] {kind}: {ev.get('data', {})}")
        if kind == "crash_captured":
            QMessageBox.warning(self, APP_NAME, tr("NMS.exe crash captured!\n\n{data}", data=ev.get("data")))

    def _on_watch_done(self) -> None:
        self._watch_handle = None
        self._btn_watch.setText(tr("Watch Next Launch"))

    # ── Page 6: Optimizers ───────────────────────────────────────────────────

    def _build_optimizers_page(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)

        c1, l1 = _card(tr("Quick System Actions"))
        row = QHBoxLayout()
        btn_ram = QPushButton(tr("Free RAM"))
        btn_ram.clicked.connect(self._do_free_ram)
        btn_sc = QPushButton(tr("Clear GPU Shader Caches (Vulkan/DX/NVIDIA/AMD)"))
        btn_sc.clicked.connect(self._do_clear_shaders)
        btn_disk = QPushButton(tr("Check Disk Usage (>80%)"))
        btn_disk.clicked.connect(self._do_check_disks)
        row.addWidget(btn_ram)
        row.addWidget(btn_sc)
        row.addWidget(btn_disk)
        row.addStretch(1)
        l1.addLayout(row)
        lay.addWidget(c1)

        if sys.platform == "win32":
            c2, l2 = _card(tr("Windows Hardware & Driver Optimizer"))
            btn_wo = QPushButton(tr("Scan BIOS, XMP, ReBAR, Drivers & Temps"))
            btn_wo.setObjectName("accentButton")
            btn_wo.clicked.connect(self._run_win_opt_scan)
            l2.addWidget(btn_wo, 0, Qt.AlignmentFlag.AlignLeft)
            self._txt_opt = QPlainTextEdit()
            self._txt_opt.setReadOnly(True)
            self._txt_opt.setFont(mono_font(9))
            l2.addWidget(self._txt_opt, 1)
            lay.addWidget(c2, 1)
        else:
            c2, l2 = _card(tr("Linux / Steam Deck Optimizer (AppID {id})", id=STEAM_APP_ID))
            l2.addWidget(QLabel(f"Desktop Launch Options: <code>{PROTON_LAUNCH_DESKTOP}</code>"))
            l2.addWidget(QLabel(f"Steam Deck Launch Options: <code>{PROTON_LAUNCH_DECK}</code>"))
            btn_lo = QPushButton(tr("Scan Distro, Proton & Vulkan Stack (read-only)"))
            btn_lo.setObjectName("accentButton")
            btn_lo.clicked.connect(self._run_linux_opt_scan)
            l2.addWidget(btn_lo, 0, Qt.AlignmentFlag.AlignLeft)
            self._txt_opt = QPlainTextEdit()
            self._txt_opt.setReadOnly(True)
            self._txt_opt.setFont(mono_font(9))
            l2.addWidget(self._txt_opt, 1)
            lay.addWidget(c2, 1)
        return w

    def _do_free_ram(self) -> None:
        res = free_ram()
        QMessageBox.information(self, APP_NAME, tr("RAM before: {b} MB\nRAM after: {a} MB\nFreed: {f} MB\n\n{note}", b=res.before_used_mb, a=res.after_used_mb, f=res.freed_mb, note=res.note))

    def _do_clear_shaders(self) -> None:
        caches = find_caches()
        if not caches:
            QMessageBox.information(self, APP_NAME, tr("No shader caches found."))
            return
        summary = "\n".join(f"• {c.name}: {c.files} file(s), {_human_size(c.size)}" for c in caches)
        if QMessageBox.question(self, APP_NAME, tr("Clear compiled shader caches?\n\n{s}\n\nGames rebuild them automatically on next launch.", s=summary)) != QMessageBox.StandardButton.Yes:
            return
        try:
            res = clear_caches(caches)
            QMessageBox.information(self, APP_NAME, tr("Removed {f} file(s) ({sz}). In use/skipped: {u}.", f=res.files, sz=_human_size(res.size), u=res.in_use))
        except Exception as exc:
            QMessageBox.warning(self, APP_NAME, str(exc))

    def _do_check_disks(self) -> None:
        alerts = check_disk_usage_alerts(self.cfg.disk_alert_threshold_percent)
        if not alerts:
            QMessageBox.information(self, APP_NAME, tr("All checked drives are below {thr}% usage.", thr=self.cfg.disk_alert_threshold_percent))
            return
        txt = "\n".join(f"• {a.drive} — {a.used_percent}% used ({a.free_gb} GB free of {a.total_gb} GB)" for a in alerts)
        QMessageBox.warning(self, APP_NAME, tr("High disk usage detected:\n\n{txt}", txt=txt))

    def _run_win_opt_scan(self) -> None:
        from .win_optimizer import format_report_text, run_action as wo_run

        self._txt_opt.setPlainText(tr("Scanning Windows hardware, BIOS, RAM, ReBAR & drivers..."))
        self._runner.start(
            lambda: wo_run("Scan"),
            on_ok=lambda snap: self._txt_opt.setPlainText(format_report_text(snap)),
            on_err=lambda exc: self._txt_opt.setPlainText(str(exc)),
        )

    def _run_linux_opt_scan(self) -> None:
        self._txt_opt.setPlainText(tr("Scanning Linux distro, Proton, Vulkan & kernel settings..."))
        self._runner.start(
            lambda: format_linux_report(probe_linux_system()),
            on_ok=lambda txt: self._txt_opt.setPlainText(txt),
            on_err=lambda exc: self._txt_opt.setPlainText(str(exc)),
        )

    # ── Page 7: Gallery ──────────────────────────────────────────────────────

    def _build_gallery_page(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        bar = QHBoxLayout()
        btn_scan = QPushButton(tr("Scan Screenshots"))
        btn_scan.setObjectName("accentButton")
        btn_scan.clicked.connect(self.refresh_gallery)
        bar.addWidget(btn_scan)
        bar.addStretch(1)
        self._lbl_gal_count = QLabel("")
        bar.addWidget(self._lbl_gal_count)
        lay.addLayout(bar)

        self._list_gal = QListWidget()
        self._list_gal.setViewMode(QListWidget.ViewMode.IconMode)
        self._list_gal.setIconSize(QSize(240, 135))
        self._list_gal.setResizeMode(QListWidget.ResizeMode.Adjust)
        self._list_gal.setSpacing(10)
        self._list_gal.itemDoubleClicked.connect(self._open_photo)
        lay.addWidget(self._list_gal, 1)
        return w

    def refresh_gallery(self) -> None:
        gd = Path(self.cfg.game_dir) if self.cfg.game_dir else None
        dirs = discover_photo_dirs(gd)
        self._photo_entries = scan_gallery_photos(dirs)
        self._list_gal.clear()
        self._lbl_gal_count.setText(tr("{n} screenshot(s) found", n=len(self._photo_entries)))
        cache = get_cache_dir() / "gallery_thumbs"
        for p in self._photo_entries[:120]:
            it = QListWidgetItem(p.name)
            it.setData(Qt.ItemDataRole.UserRole, str(p.path))
            try:
                th = get_or_create_thumbnail(p, cache, (240, 135))
                it.setIcon(QIcon(str(th)))
            except Exception:
                pass
            self._list_gal.addItem(it)

    def _open_photo(self, item: QListWidgetItem) -> None:
        p = item.data(Qt.ItemDataRole.UserRole)
        if p:
            open_path_cross_platform(Path(str(p)))

    # ── Page 8: Companion Tools ──────────────────────────────────────────────

    def _build_tools_page(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)

        bar = QHBoxLayout()
        btn_chk = QPushButton(tr("Check Latest Releases"))
        btn_chk.setObjectName("accentButton")
        btn_chk.clicked.connect(self._check_all_tools)
        bar.addWidget(btn_chk)
        btn_inst = QPushButton(tr("Install / Update Selected"))
        btn_inst.clicked.connect(self._install_selected_tool)
        bar.addWidget(btn_inst)
        btn_launch = QPushButton(tr("Launch Selected"))
        btn_launch.clicked.connect(self._launch_selected_tool)
        bar.addWidget(btn_launch)
        bar.addStretch(1)
        lay.addLayout(bar)

        self._tbl_tools = QTableWidget(0, 5)
        self._tbl_tools.setHorizontalHeaderLabels([tr("Tool"), tr("Category"), tr("Installed"), tr("Latest"), tr("Description")])
        self._tbl_tools.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        self._tbl_tools.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self._tbl_tools.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        lay.addWidget(self._tbl_tools, 1)

        c_ref, l_ref = _card(tr("Community Reference Links"))
        for title, url, desc in REFERENCE_LINKS:
            row = QHBoxLayout()
            row.addWidget(QLabel(f"<b>{html.escape(title)}</b> — {html.escape(desc)}"), 1)
            b = QPushButton(tr("Open"))
            b.clicked.connect(lambda _=False, u=url: safe_open_url(u))
            row.addWidget(b)
            l_ref.addLayout(row)
        lay.addWidget(c_ref)
        return w

    def refresh_tools_table(self) -> None:
        state = load_tools_state()
        self._tbl_tools.setRowCount(len(TOOL_SPECS))
        for r, spec in enumerate(TOOL_SPECS):
            st = state.get(spec.tool_id)
            self._tbl_tools.setItem(r, 0, QTableWidgetItem(spec.name))
            self._tbl_tools.setItem(r, 1, QTableWidgetItem(spec.category))
            self._tbl_tools.setItem(r, 2, QTableWidgetItem(st.version_tag if st else tr("Not installed")))
            self._tbl_tools.setItem(r, 3, QTableWidgetItem("—"))
            self._tbl_tools.setItem(r, 4, QTableWidgetItem(spec.description))

    def _check_all_tools(self) -> None:
        self._set_status(tr("Checking GitHub releases for NMS companion tools..."))
        for r, spec in enumerate(TOOL_SPECS):
            self._runner.start(
                lambda s=spec: check_tool_update(s.tool_id, include_prereleases=self.cfg.tools_include_prereleases),
                on_ok=lambda st, row=r: self._tbl_tools.setItem(row, 3, QTableWidgetItem(st.remote.version_tag if st.remote else (st.error or tr("N/A")))),
                on_err=lambda _exc: None,
            )

    def _install_selected_tool(self) -> None:
        r = self._tbl_tools.currentRow()
        if not (0 <= r < len(TOOL_SPECS)):
            return
        spec = TOOL_SPECS[r]
        self._set_status(tr("Installing {name}...", name=spec.name))
        self._runner.start(
            lambda: install_or_update_tool(spec.tool_id, include_prereleases=self.cfg.tools_include_prereleases),
            on_ok=lambda st: (self.refresh_tools_table(), QMessageBox.information(self, APP_NAME, tr("Installed {n} {v}.", n=spec.name, v=st.version_tag))),
            on_err=lambda exc: QMessageBox.warning(self, APP_NAME, str(exc)),
        )

    def _launch_selected_tool(self) -> None:
        r = self._tbl_tools.currentRow()
        if not (0 <= r < len(TOOL_SPECS)):
            return
        st = load_tools_state().get(TOOL_SPECS[r].tool_id)
        if not st or not st.install_dir or not st.executable_rel:
            QMessageBox.information(self, APP_NAME, tr("Install this tool first."))
            return
        exe = Path(st.install_dir) / st.executable_rel
        if exe.is_file():
            open_path_cross_platform(exe)

    # ── Page 9: Settings & Logs ──────────────────────────────────────────────

    def _build_settings_page(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        tabs = QTabWidget()

        ts = QWidget()
        form = QFormLayout(ts)

        self._inp_game_dir = QLineEdit(self.cfg.game_dir)
        row_gd = QHBoxLayout()
        row_gd.addWidget(self._inp_game_dir, 1)
        b_gd = QPushButton(tr("Browse..."))
        b_gd.clicked.connect(self._browse_game_dir)
        row_gd.addWidget(b_gd)
        b_det = QPushButton(tr("Auto-Detect"))
        b_det.clicked.connect(self._autodetect_game)
        row_gd.addWidget(b_det)
        form.addRow(tr("No Man's Sky Folder:"), row_gd)

        self._inp_dl_dir = QLineEdit(self.cfg.downloads_dir)
        form.addRow(tr("Downloads Folder:"), self._inp_dl_dir)

        self._inp_api_key = QLineEdit(self.cfg.nexus_api_key)
        self._inp_api_key.setEchoMode(QLineEdit.EchoMode.Password)
        self._inp_api_key.setPlaceholderText(tr("Optional — required only for direct Premium downloads"))
        form.addRow(tr("Nexus Mods API Key:"), self._inp_api_key)

        self._cmb_theme = QComboBox()
        for m in THEME_MODES:
            self._cmb_theme.addItem(THEME_LABELS[m], m)
        ti = self._cmb_theme.findData(self.cfg.theme if self.cfg.theme in THEME_MODES else "atlas")
        self._cmb_theme.setCurrentIndex(max(0, ti))
        form.addRow(tr("Theme:"), self._cmb_theme)

        self._cmb_lang = QComboBox()
        for code, lbl in LANGUAGE_LABELS.items():
            self._cmb_lang.addItem(lbl, code)
        self._cmb_lang.setCurrentIndex(0 if self.cfg.language == "en" else 1)
        form.addRow(tr("Language (restart to apply fully):"), self._cmb_lang)

        self.chk_start_os = QCheckBox(tr("Run on startup (minimized to tray)"))
        self.chk_start_os.setChecked(is_autostart_enabled())
        form.addRow("", self.chk_start_os)

        self.chk_min_tray = QCheckBox(tr("Minimize to system tray"))
        self.chk_min_tray.setChecked(self.cfg.minimize_to_tray)
        form.addRow("", self.chk_min_tray)

        self.chk_auto_updates = QCheckBox(tr("Check GitHub Releases for updates on startup"))
        self.chk_auto_updates.setChecked(self.cfg.auto_check_updates)
        form.addRow("", self.chk_auto_updates)

        self.chk_watch_launch = QCheckBox(tr("Start Crash Guard WatchStream when clicking Launch NMS"))
        self.chk_watch_launch.setChecked(self.cfg.crash_guard_watch_on_launch)
        form.addRow("", self.chk_watch_launch)

        self.chk_always_admin = QCheckBox(tr("Always run as Administrator (Windows)"))
        self.chk_always_admin.setChecked(self.cfg.always_run_as_admin)
        self.chk_always_admin.setVisible(sys.platform == "win32")
        form.addRow("", self.chk_always_admin)

        btn_row = QHBoxLayout()
        btn_save = QPushButton(tr("Save Settings"))
        btn_save.setObjectName("accentButton")
        btn_save.clicked.connect(self._save_settings)
        btn_chk_upd = QPushButton(tr("Check for Updates Now"))
        btn_chk_upd.clicked.connect(lambda: self._check_updates(interactive=True))
        btn_row.addWidget(btn_save)
        btn_row.addWidget(btn_chk_upd)
        btn_row.addStretch(1)
        form.addRow("", btn_row)

        tabs.addTab(_scroll(ts), tr("General"))

        tl = QWidget()
        ll = QVBoxLayout(tl)
        self._txt_log = QPlainTextEdit()
        self._txt_log.setReadOnly(True)
        self._txt_log.setFont(mono_font(9))
        ll.addWidget(self._txt_log, 1)
        b_log = QPushButton(tr("Open Log File"))
        b_log.clicked.connect(lambda: open_path_cross_platform(LOG_FILE) if LOG_FILE.is_file() else None)
        ll.addWidget(b_log, 0, Qt.AlignmentFlag.AlignLeft)
        tabs.addTab(tl, tr("Activity Log"))

        lay.addWidget(tabs)
        return w

    def _browse_game_dir(self) -> None:
        chosen = QFileDialog.getExistingDirectory(self, tr("Select No Man's Sky installation folder"), self._inp_game_dir.text())
        if chosen:
            self._inp_game_dir.setText(chosen)

    def _autodetect_game(self) -> None:
        found = discover_installs()
        if not found:
            QMessageBox.information(self, APP_NAME, tr("No No Man's Sky installation detected automatically."))
            return
        self._inp_game_dir.setText(found[0]["game_dir"])
        self._set_status(tr("Detected {ed}: {path}", ed=EDITION_LABELS.get(found[0]["edition"], found[0]["edition"]), path=found[0]["game_dir"]))

    def _save_settings(self) -> None:
        self.cfg.game_dir = self._inp_game_dir.text().strip()
        prof = self.cfg.active_profile()
        if prof is not None:
            prof.game_dir = self.cfg.game_dir
        self.cfg.downloads_dir = self._inp_dl_dir.text().strip() or self.cfg.downloads_dir
        self.cfg.nexus_api_key = self._inp_api_key.text().strip()
        self.cfg.theme = str(self._cmb_theme.currentData() or "dark")
        self.cfg.language = str(self._cmb_lang.currentData() or DEFAULT_LANGUAGE)
        self.cfg.minimize_to_tray = self.chk_min_tray.isChecked()
        self.cfg.auto_check_updates = self.chk_auto_updates.isChecked()
        self.cfg.crash_guard_watch_on_launch = self.chk_watch_launch.isChecked()
        self.cfg.always_run_as_admin = self.chk_always_admin.isChecked()
        self.cfg.start_with_os = self.chk_start_os.isChecked()
        try:
            set_autostart(self.cfg.start_with_os)
        except Exception as exc:
            emit_exception("Failed updating autostart", exc)
        save_config(self.cfg)
        self._apply_live_theme(self.cfg.theme)
        self._sync_tray_autostart()
        self._refresh_header_state()
        self.refresh_mods()
        self.refresh_graphics()
        self.refresh_saves()
        refresh_qol_studio(self)
        refresh_hooks_page(self, verify_exe=False)
        self._refresh_command_deck()
        self._set_status(tr("Settings saved."))

    # ── System Tray, Sensors & Startup Checks ────────────────────────────────

    def _setup_tray(self) -> None:
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        ico = asset_dir() / "owlnomanssky.ico"
        tray = QSystemTrayIcon(QIcon(str(ico)) if ico.is_file() else self.windowIcon(), self)
        tray.setToolTip(f"OwlNoManSky {VERSION_NAME}")
        menu = QMenu(self)
        act_show = menu.addAction(tr("Show OwlNoManSky"))
        act_show.triggered.connect(lambda: (self.showNormal(), self.raise_(), self.activateWindow()))
        act_launch = menu.addAction(tr("Launch No Man's Sky"))
        act_launch.triggered.connect(self._launch_game)
        self._tray_bridge_act = menu.addAction(tr("Quick-Menu Enter/Space Bridge"))
        self._tray_bridge_act.setCheckable(True)
        self._tray_bridge_act.setChecked(bool(self.cfg.quick_menu_bridge_enabled))
        self._tray_bridge_act.toggled.connect(self._on_bridge_toggled)
        self._tray_autostart_act = menu.addAction(tr("Run on startup"))
        self._tray_autostart_act.setCheckable(True)
        self._tray_autostart_act.setChecked(is_autostart_enabled())
        self._tray_autostart_act.toggled.connect(self._on_tray_autostart_toggled)
        menu.addSeparator()
        act_quit = menu.addAction(tr("Quit"))
        act_quit.triggered.connect(self._quit_completely)
        tray.setContextMenu(menu)
        tray.show()
        self._tray = tray

    def has_tray(self) -> bool:
        return self._tray is not None

    def notify_tray(self, msg: str) -> None:
        if self._tray is not None:
            self._tray.showMessage(APP_NAME, msg, QSystemTrayIcon.MessageIcon.Information, 3000)

    def _sync_tray_autostart(self) -> None:
        if self._tray_autostart_act is not None:
            self._tray_autostart_act.blockSignals(True)
            self._tray_autostart_act.setChecked(is_autostart_enabled())
            self._tray_autostart_act.blockSignals(False)

    def _on_tray_autostart_toggled(self, checked: bool) -> None:
        try:
            set_autostart(checked)
            self.cfg.start_with_os = checked
            self.chk_start_os.blockSignals(True)
            self.chk_start_os.setChecked(checked)
            self.chk_start_os.blockSignals(False)
            save_config(self.cfg)
        except Exception as exc:
            self._sync_tray_autostart()
            QMessageBox.warning(self, APP_NAME, str(exc))

    def _quit_completely(self) -> None:
        self._quitting = True
        self._input_bridge.stop()
        if self._watch_handle is not None:
            self._watch_handle.cancel()
            self._watch_handle = None
        if self._tray is not None:
            self._tray.hide()
        self._app.quit()

    def closeEvent(self, event) -> None:  # type: ignore[override]
        if not self._quitting and self.cfg.minimize_to_tray and self._tray is not None:
            event.ignore()
            self.hide()
            self.notify_tray(tr("OwlNoManSky is still running in the system tray."))
            return
        self._input_bridge.stop()
        if self._watch_handle is not None:
            self._watch_handle.cancel()
            self._watch_handle = None
        super().closeEvent(event)

    def _on_log_line(self, _lvl: str, line: str) -> None:
        if hasattr(self, "_txt_log"):
            self._txt_log.appendPlainText(line)

    def _poll_sensors(self) -> None:
        try:
            snap = probe_system_sensors()
            parts = [f"CPU {snap.cpu_percent:.0f}%"]
            if snap.ram_total_mb > 0:
                parts.append(f"RAM {snap.ram_used_mb / 1024:.1f}/{snap.ram_total_mb / 1024:.1f} GB")
            if snap.gpu_temp_c is not None:
                parts.append(f"GPU {snap.gpu_temp_c}°C")
            self._lbl_sensors.setText("  |  ".join(parts))
        except Exception:
            pass

    def post_show_checks(self) -> None:
        QTimer.singleShot(1200, self._maybe_prompt_consents)

    def _maybe_prompt_consents(self) -> None:
        if os.environ.get("QT_QPA_PLATFORM") == "offscreen":
            return
        if not self.cfg.update_consent_asked:
            ans = QMessageBox.question(
                self,
                APP_NAME,
                tr("Check GitHub Releases automatically for new OwlNoManSky versions on startup?"),
            )
            self.cfg.auto_check_updates = ans == QMessageBox.StandardButton.Yes
            self.cfg.update_consent_asked = True
            self.chk_auto_updates.setChecked(self.cfg.auto_check_updates)
            save_config(self.cfg)
        if self.cfg.auto_check_updates:
            self._check_updates(interactive=False)

        if sys.platform == "win32" and not self.cfg.admin_prompt_asked:
            ans = QMessageBox.question(
                self,
                APP_NAME,
                tr("Always open OwlNoManSky as Administrator?\n(Needed for WER crash dumps, BIOS/ReBAR checks, and SSD optimization.)"),
            )
            self.cfg.always_run_as_admin = ans == QMessageBox.StandardButton.Yes
            self.cfg.admin_prompt_asked = True
            self.chk_always_admin.setChecked(self.cfg.always_run_as_admin)
            save_config(self.cfg)

    def _check_updates(self, *, interactive: bool) -> None:
        self._runner.start(
            check_for_updates,
            on_ok=lambda res: self._on_update_result(res, interactive=interactive),
            on_err=lambda exc: QMessageBox.warning(self, APP_NAME, str(exc)) if interactive else None,
        )

    def _on_update_result(self, res: Any, *, interactive: bool) -> None:
        if res.update_available:
            ans = QMessageBox.information(
                self, APP_NAME,
                tr("OwlNoManSky {v} is available (current: {cur}).\n\nOpen GitHub Releases?", v=res.latest_version, cur=res.current_version),
                QMessageBox.StandardButton.Open | QMessageBox.StandardButton.Ignore,
            )
            if ans == QMessageBox.StandardButton.Open:
                safe_open_url(res.html_url)
        elif interactive:
            if res.error:
                QMessageBox.warning(self, APP_NAME, res.error)
            else:
                QMessageBox.information(self, APP_NAME, tr("You are running the latest version ({v}).", v=res.current_version))
