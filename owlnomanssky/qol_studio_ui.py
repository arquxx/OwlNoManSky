"""QoL & Hardcoded Pain-Point Studio UI builder for OwlNoManSky."""

from __future__ import annotations

import html
from pathlib import Path
from typing import Any

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from .config import nms_graphics_mxml, nms_user_settings_mxml, save_config
from .hook_manager import NOZAVOLOCHEN_CATALOG, install_catalog_hook_toml
from .i18n import tr
from .input_bridge import is_bridge_supported, linux_bridge_hint
from .mxml_manager import (
    KEYBIND_ACTIONS,
    TK_INPUT_KEY_LABELS,
    TK_INPUT_KEYS,
    read_graphics_properties,
    read_keybindings,
    read_user_settings_properties,
    write_graphics_properties,
    write_keybindings,
    write_user_settings_properties,
)
from .system_tools import safe_open_url
from .qol_tweaks import (
    QOL_PACKS_BY_ID,
    build_pack_preview_text,
    install_qol_pack,
    is_qol_pack_installed,
    remove_qol_pack,
)
from .qt_theme import mono_font


def _card(title: str = "", obj_name: str = "card") -> tuple[QFrame, QVBoxLayout]:
    frame = QFrame()
    frame.setObjectName(obj_name)
    lay = QVBoxLayout(frame)
    lay.setContentsMargins(14, 12, 14, 12)
    lay.setSpacing(8)
    if title:
        lbl = QLabel(title)
        lbl.setStyleSheet("font-size: 13px; font-weight: 700;")
        lay.addWidget(lbl)
    return frame, lay


def _scroll(widget: QWidget) -> QScrollArea:
    sc = QScrollArea()
    sc.setWidgetResizable(True)
    sc.setFrameShape(QFrame.Shape.NoFrame)
    sc.setWidget(widget)
    return sc


def build_qol_studio_page(win: Any) -> QWidget:
    """Build the 3-tab QoL & Pain-Point Studio attached to OwlNoManSkyWindow."""
    outer = QWidget()
    olay = QVBoxLayout(outer)
    olay.setContentsMargins(0, 0, 0, 0)
    tabs = QTabWidget()

    # ── Subtab 1: Startup, White-Screen & Awakenings Skipper ─────────────────
    t1 = QWidget()
    l1 = QVBoxLayout(t1)
    c_intro, ci = _card(tr("Startup Sequence, White Screen & Awakenings Relief"))
    ci.addWidget(QLabel(
        tr("Fix the blinding white 'Initialise...' transition, skip splash logos, and optionally bypass the repetitive Awakenings tutorial loop on new saves.")
    ))
    win.chk_qol_white_off = QCheckBox(tr("Disable blinding white-screen transitions (GCUSERSETTINGSDATA: AllowWhiteScreenTransitions=false)"))
    win.chk_qol_white_off.clicked.connect(lambda checked: win._quick_update_user_setting("AllowWhiteScreenTransitions", "false" if checked else "true"))
    ci.addWidget(win.chk_qol_white_off)

    win.chk_qol_skip_tutorial = QCheckBox(tr("Include SkipTutorial=true in Fast Start .EXML pack (skips Awakenings tutorial on new saves)"))
    ci.addWidget(win.chk_qol_skip_tutorial)

    r_fs = QHBoxLayout()
    win._lbl_qol_fast_start = QLabel("")
    r_fs.addWidget(win._lbl_qol_fast_start, 1)
    b_fs_prev = QPushButton(tr("Preview .EXML"))
    b_fs_prev.clicked.connect(lambda: win._preview_qol_pack("fast_start"))
    b_fs_inst = QPushButton(tr("Install / Update Fast Start Pack"))
    b_fs_inst.setObjectName("accentButton")
    b_fs_inst.clicked.connect(lambda: win._install_qol_pack_ui("fast_start"))
    b_fs_rm = QPushButton(tr("Remove"))
    b_fs_rm.clicked.connect(lambda: win._remove_qol_pack_ui("fast_start"))
    r_fs.addWidget(b_fs_prev)
    r_fs.addWidget(b_fs_inst)
    r_fs.addWidget(b_fs_rm)
    ci.addLayout(r_fs)
    l1.addWidget(c_intro)

    c_nz, cn = _card(tr("Nozavolochen Runtime Startup Skip Plugins (1-Click MIT Specs)"))
    cn.addWidget(QLabel(
        tr("Patches hardcoded NMS.exe startup gates directly at boot via Nozavolochen (GAMEDATA/MODS/<Mod>/mod.toml). Requires xinput9_1_0.dll in Runtime Hooks tab.")
    ))
    grid_nz = QGridLayout()
    startup_items = [it for it in NOZAVOLOCHEN_CATALOG if it.slug in ("intro_skip", "mod_warning_skip", "update_notes_skip", "nearby_warp_skip")]
    for idx, item in enumerate(startup_items):
        card, cl = _card("", "quickToggleCard")
        cl.addWidget(QLabel(f"<b>{html.escape(item.name)}</b> <span style='opacity:0.7'>(Nexus #{item.mod_id})</span>"))
        desc = QLabel(item.summary)
        desc.setWordWrap(True)
        cl.addWidget(desc)
        brow = QHBoxLayout()
        bi = QPushButton(tr("Install mod.toml"))
        bi.setObjectName("accentButton")
        bi.clicked.connect(lambda _=False, it=item: win._install_hook_catalog_item(it))
        bo = QPushButton(tr("Nexus"))
        bo.clicked.connect(lambda _=False, u=item.nexus_url: safe_open_url(u))
        brow.addWidget(bi)
        brow.addWidget(bo)
        brow.addStretch(1)
        cl.addLayout(brow)
        grid_nz.addWidget(card, idx // 2, idx % 2)
    cn.addLayout(grid_nz)
    l1.addWidget(c_nz)
    l1.addStretch(1)
    tabs.addTab(_scroll(t1), tr("Fast Start & Intro"))

    # ── Subtab 2: X Quick Menu & PC Keyboard Confirm Bridge ──────────────────
    t2 = QWidget()
    l2 = QVBoxLayout(t2)
    c_br, cb = _card(tr("X Quick-Menu Keyboard Confirm Bridge (Enter / Space -> Left Mouse Click)"), "heroCard")
    info_br = QLabel(tr(
        "Solves the hardcoded NMS Quick Menu limitation where keyboard players cannot confirm certain prompts with Enter or Space without clicking Left Mouse Button. "
        "Runs ZERO DLL injection and fires ONLY while NMS.exe is the focused foreground window (Ctrl+Shift+X emergency pause)."
    ))
    info_br.setWordWrap(True)
    cb.addWidget(info_br)
    if not is_bridge_supported():
        hint = QLabel(f"<i>{html.escape(linux_bridge_hint())}</i>")
        hint.setWordWrap(True)
        cb.addWidget(hint)

    br_form = QFormLayout()
    win.chk_qol_bridge_on = QCheckBox(tr("Enable Quick-Menu Confirm Bridge while OwlNoManSky is running"))
    win.chk_qol_bridge_on.toggled.connect(win._on_bridge_toggled)
    br_form.addRow(win.chk_qol_bridge_on)

    win._cmb_bridge_mode = QComboBox()
    win._cmb_bridge_mode.addItem(tr("Smart X Mode (arms after pressing X; Esc/RMB disarms; chat-safe)"), "smart_x")
    win._cmb_bridge_mode.addItem(tr("Always Map Key Inside NMS.exe"), "enter_always")
    win._cmb_bridge_mode.currentIndexChanged.connect(lambda _i: win._on_bridge_config_changed())
    br_form.addRow(tr("Trigger Mode:"), win._cmb_bridge_mode)

    win._cmb_bridge_keys = QComboBox()
    win._cmb_bridge_keys.addItem(tr("Enter + Space -> Left Click"), "enter_space")
    win._cmb_bridge_keys.addItem(tr("Enter only -> Left Click"), "enter_only")
    win._cmb_bridge_keys.addItem(tr("Space only -> Left Click"), "space_only")
    win._cmb_bridge_keys.currentIndexChanged.connect(lambda _i: win._on_bridge_config_changed())
    br_form.addRow(tr("Confirm Keys:"), win._cmb_bridge_keys)
    cb.addLayout(br_form)

    win._lbl_bridge_status = QLabel("")
    cb.addWidget(win._lbl_bridge_status)
    l2.addWidget(c_br)

    c_ui, cu = _card(tr("Instant UI, Fast Text & Snappy Quick Menu (.EXML + GCUSERSETTINGSDATA)"))
    win.chk_qol_instant_ui = QCheckBox(tr("Instant UI Inputs (remove hold-to-confirm circle timers where supported)"))
    win.chk_qol_instant_ui.clicked.connect(lambda checked: win._quick_update_user_setting("InstantUIInputs", "true" if checked else "false"))
    cu.addWidget(win.chk_qol_instant_ui)
    r_ui = QHBoxLayout()
    win._lbl_qol_instant_ui = QLabel("")
    r_ui.addWidget(win._lbl_qol_instant_ui, 1)
    bu_p = QPushButton(tr("Preview .EXML"))
    bu_p.clicked.connect(lambda: win._preview_qol_pack("instant_ui"))
    bu_i = QPushButton(tr("Install / Update Instant UI Pack"))
    bu_i.setObjectName("accentButton")
    bu_i.clicked.connect(lambda: win._install_qol_pack_ui("instant_ui"))
    bu_r = QPushButton(tr("Remove"))
    bu_r.clicked.connect(lambda: win._remove_qol_pack_ui("instant_ui"))
    r_ui.addWidget(bu_p)
    r_ui.addWidget(bu_i)
    r_ui.addWidget(bu_r)
    cu.addLayout(r_ui)
    l2.addWidget(c_ui)

    c_kb, ck = _card(tr("TKGAMESETTINGS.MXML Hidden Keybinding Unlocker"))
    ck.addWidget(QLabel(tr("Directly override Quick Menu, Frontend Confirm, and Build Menu actions (creates automatic backup).")))
    win._kb_combos: dict[str, QComboBox] = {}
    kb_form = QFormLayout()
    for action, label, tip in KEYBIND_ACTIONS:
        cb_k = QComboBox()
        cb_k.addItem(tr("(Default / Unchanged)"), None)
        for kname, kcode in TK_INPUT_KEYS.items():
            cb_k.addItem(f"{kname} (0x{kcode:X})", kcode)
        cb_k.setToolTip(tip)
        win._kb_combos[action] = cb_k
        kb_form.addRow(f"<b>{label}</b> <span style='opacity:0.65'>({action})</span>", cb_k)
    ck.addLayout(kb_form)
    bk_row = QHBoxLayout()
    bk_save = QPushButton(tr("Save Keybindings to TKGAMESETTINGS.MXML"))
    bk_save.setObjectName("accentButton")
    bk_save.clicked.connect(lambda: save_keybindings_ui(win))
    bk_row.addWidget(bk_save)
    bk_row.addStretch(1)
    ck.addLayout(bk_row)
    l2.addWidget(c_kb)
    l2.addStretch(1)
    tabs.addTab(_scroll(t2), tr("Quick Menu (X) & Keys"))

    # ── Subtab 3: Build Menu & Master Architect Overhaul ─────────────────────
    t3 = QWidget()
    l3 = QVBoxLayout(t3)
    c_bm, cm = _card(tr("Build Menu & Placement Overhaul"))
    cm.addWidget(QLabel(
        tr("Removes base complexity caps, eliminates build-menu animation/popup delays, speeds scaling/rotation, and expands placement reach to 150m.")
    ))
    win.chk_qol_build_limits = QCheckBox(tr("Disable BaseComplexityLimitsEnabled (GCUSERSETTINGSDATA.MXML)"))
    win.chk_qol_build_limits.clicked.connect(lambda checked: win._quick_update_user_setting("BaseComplexityLimitsEnabled", "false" if checked else "true"))
    cm.addWidget(win.chk_qol_build_limits)
    win.chk_qol_build_restr = QCheckBox(tr("Enable RemoveBaseBuildingRestrictions (TKGRAPHICSSETTINGS.MXML)"))
    win.chk_qol_build_restr.clicked.connect(lambda checked: win._quick_update_graphics_setting("RemoveBaseBuildingRestrictions", "true" if checked else "false"))
    cm.addWidget(win.chk_qol_build_restr)

    r_bm = QHBoxLayout()
    win._lbl_qol_architect = QLabel("")
    r_bm.addWidget(win._lbl_qol_architect, 1)
    bb_p = QPushButton(tr("Preview .EXML"))
    bb_p.clicked.connect(lambda: win._preview_qol_pack("architect_build"))
    bb_i = QPushButton(tr("Install / Update Architect Build Pack"))
    bb_i.setObjectName("accentButton")
    bb_i.clicked.connect(lambda: win._install_qol_pack_ui("architect_build"))
    bb_r = QPushButton(tr("Remove"))
    bb_r.clicked.connect(lambda: win._remove_qol_pack_ui("architect_build"))
    r_bm.addWidget(bb_p)
    r_bm.addWidget(bb_i)
    r_bm.addWidget(bb_r)
    cm.addLayout(r_bm)
    l3.addWidget(c_bm)

    c_bm_mods, cmm = _card(tr("Top Community Build Menu Mods (Verified Nexus Links)"))
    for mid, title, note in (
        (1096, "Exosolar's and Babs' Beyond Base Building", "Unmatched vanilla building freedom, scaling, and placement."),
        (2197, "BuildFrame RecTUM", "Recategorizes and streamlines cluttered vanilla Build Menu groups."),
        (2318, "Easy Build 1.8 (Lo2k)", "Tighter snapping distance for precision builds."),
    ):
        rr = QHBoxLayout()
        rr.addWidget(QLabel(f"<b>{html.escape(title)}</b> — {html.escape(note)}"), 1)
        b = QPushButton(tr("Open on Nexus"))
        b.clicked.connect(lambda _=False, m=mid: safe_open_url(f"https://www.nexusmods.com/nomanssky/mods/{m}"))
        rr.addWidget(b)
        cmm.addLayout(rr)
    l3.addWidget(c_bm_mods)
    l3.addStretch(1)
    tabs.addTab(_scroll(t3), tr("Build Menu Overhaul"))

    olay.addWidget(tabs)
    return outer


def refresh_qol_studio(win: Any) -> None:
    """Sync QoL studio toggles, pack status badges, bridge settings, and keybindings."""
    gd = win.cfg.game_dir
    for pid, lbl_attr in (
        ("fast_start", "_lbl_qol_fast_start"),
        ("instant_ui", "_lbl_qol_instant_ui"),
        ("architect_build", "_lbl_qol_architect"),
    ):
        lbl = getattr(win, lbl_attr, None)
        if lbl is not None:
            on = bool(gd) and is_qol_pack_installed(gd, pid)
            lbl.setText(tr("Status: INSTALLED in GAMEDATA/MODS") if on else tr("Status: Not installed"))
            lbl.setObjectName("pillOk" if on else "pillMuted")
            lbl.style().unpolish(lbl)
            lbl.style().polish(lbl)

    if gd:
        us = nms_user_settings_mxml(gd)
        if us.is_file():
            try:
                props, _ = read_user_settings_properties(us)
                win.chk_qol_white_off.setChecked(props.get("AllowWhiteScreenTransitions", "true").lower() == "false")
                win.chk_qol_instant_ui.setChecked(props.get("InstantUIInputs", "false").lower() == "true")
                win.chk_qol_build_limits.setChecked(props.get("BaseComplexityLimitsEnabled", "true").lower() == "false")
            except Exception:
                pass
        gfx = nms_graphics_mxml(gd)
        if gfx.is_file():
            try:
                gprops, _ = read_graphics_properties(gfx)
                win.chk_qol_build_restr.setChecked(gprops.get("RemoveBaseBuildingRestrictions", "false").lower() == "true")
            except Exception:
                pass
        gs = Path(gd) / "Binaries" / "SETTINGS" / "TKGAMESETTINGS.MXML"
        if gs.is_file() and hasattr(win, "_kb_combos"):
            try:
                kbs = read_keybindings(gs)
                for action, cb in win._kb_combos.items():
                    code = kbs.get(action)
                    idx = cb.findData(code) if code is not None else 0
                    cb.setCurrentIndex(max(0, idx))
            except Exception:
                pass

    if hasattr(win, "chk_qol_bridge_on"):
        win.chk_qol_bridge_on.blockSignals(True)
        win.chk_qol_bridge_on.setChecked(bool(win.cfg.quick_menu_bridge_enabled))
        win.chk_qol_bridge_on.blockSignals(False)
        mi = win._cmb_bridge_mode.findData(win.cfg.quick_menu_bridge_mode)
        win._cmb_bridge_mode.blockSignals(True)
        win._cmb_bridge_mode.setCurrentIndex(max(0, mi))
        win._cmb_bridge_mode.blockSignals(False)
        ki = win._cmb_bridge_keys.findData(win.cfg.quick_menu_bridge_keys)
        win._cmb_bridge_keys.blockSignals(True)
        win._cmb_bridge_keys.setCurrentIndex(max(0, ki))
        win._cmb_bridge_keys.blockSignals(False)
        running = win._input_bridge.is_running
        win._lbl_bridge_status.setText(
            tr("Bridge ACTIVE — watching NMS.exe foreground ({m} / {k})", m=win.cfg.quick_menu_bridge_mode, k=win.cfg.quick_menu_bridge_keys)
            if running
            else tr("Bridge paused / inactive.")
        )


def save_keybindings_ui(win: Any) -> None:
    if not win.cfg.game_dir:
        QMessageBox.warning(win, "OwlNoManSky", tr("Set a valid No Man's Sky folder in Settings first."))
        return
    gs = Path(win.cfg.game_dir) / "Binaries" / "SETTINGS" / "TKGAMESETTINGS.MXML"
    updates: dict[str, int | None] = {}
    for action, cb in win._kb_combos.items():
        updates[action] = cb.currentData()
    try:
        write_keybindings(gs, updates)
        QMessageBox.information(win, "OwlNoManSky", tr("Saved keybindings to TKGAMESETTINGS.MXML (backup created)."))
    except Exception as exc:
        QMessageBox.warning(win, "OwlNoManSky", str(exc))
