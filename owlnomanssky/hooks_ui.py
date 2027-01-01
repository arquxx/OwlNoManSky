"""Runtime Hooks & Native Plugins UI page (Nozavolochen + pyMHF / NMS.py)."""

from __future__ import annotations

import html
from pathlib import Path
from typing import Any

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from .config import nms_binaries_dir
from .external_tools import install_or_update_tool, load_tools_state
from .hook_manager import (
    NOZAVOLOCHEN_CATALOG,
    PROTON_NOZAVOLOCHEN_ENV,
    get_nozavolochen_status,
    install_nozavolochen_to_game,
    probe_pymhf_status,
    scan_hook_mods,
    set_hook_mod_enabled,
    verify_mod_toml_against_exe,
)
from .i18n import tr
from .system_tools import safe_open_url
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


def build_hooks_page(win: Any) -> QWidget:
    """Build the Runtime Hooks & Native Plugins management tab."""
    outer = QWidget()
    olay = QVBoxLayout(outer)
    olay.setContentsMargins(0, 0, 0, 0)
    tabs = QTabWidget()

    # ── Subtab 1: Nozavolochen (xScal equivalent) ────────────────────────────
    t1 = QWidget()
    l1 = QVBoxLayout(t1)

    c_fw, cf = _card(tr("Nozavolochen Runtime Framework (NMS Equivalent of xScal)"), "heroCard")
    win._lbl_nz_status = QLabel("")
    win._lbl_nz_status.setWordWrap(True)
    cf.addWidget(win._lbl_nz_status)
    cf.addWidget(QLabel(
        tr("Single open-source MIT xinput9_1_0.dll host in Binaries/ that loads spec-driven mod.toml patches at game boot and provides a live ` (grave key) in-game overlay.")
    ))
    fw_btns = QHBoxLayout()
    b_fw_inst = QPushButton(tr("Install / Update Nozavolochen DLL (GitHub)"))
    b_fw_inst.setObjectName("accentButton")
    b_fw_inst.clicked.connect(lambda: _install_nozavolochen_flow(win))
    b_fw_ref = QPushButton(tr("Refresh && Verify Against NMS.exe"))
    b_fw_ref.clicked.connect(lambda: refresh_hooks_page(win, verify_exe=True))
    b_fw_proton = QPushButton(tr("Copy Proton Launch Env"))
    b_fw_proton.clicked.connect(lambda: (QApplication.clipboard().setText(PROTON_NOZAVOLOCHEN_ENV), win._set_status(tr("Copied Proton WINEDLLOVERRIDES launch option."))))
    b_fw_docs = QPushButton(tr("Open Docs"))
    b_fw_docs.clicked.connect(lambda: safe_open_url("https://nozavolochen.github.io/docs/"))
    fw_btns.addWidget(b_fw_inst)
    fw_btns.addWidget(b_fw_ref)
    fw_btns.addWidget(b_fw_proton)
    fw_btns.addWidget(b_fw_docs)
    fw_btns.addStretch(1)
    cf.addLayout(fw_btns)
    l1.addWidget(c_fw)

    win._tbl_hooks = QTableWidget(0, 6)
    win._tbl_hooks.setHorizontalHeaderLabels([tr("On"), tr("Plugin"), tr("Version"), tr("Patches"), tr("NMS.exe Check"), tr("Description")])
    win._tbl_hooks.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
    win._tbl_hooks.horizontalHeader().setSectionResizeMode(5, QHeaderView.ResizeMode.Stretch)
    win._tbl_hooks.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
    win._tbl_hooks.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
    win._tbl_hooks.itemChanged.connect(lambda it: _on_hook_toggle(win, it))
    l1.addWidget(win._tbl_hooks, 1)

    c_cat, cc = _card(tr("Verified Open-Source Nozavolochen Plugin Catalog"))
    for item in NOZAVOLOCHEN_CATALOG:
        rr = QHBoxLayout()
        rr.addWidget(QLabel(f"<b>{html.escape(item.name)}</b> <span style='opacity:0.7'>[{item.category} | #{item.mod_id}]</span> — {html.escape(item.summary)}"), 1)
        if item.direct_toml_install:
            bi = QPushButton(tr("Install mod.toml"))
            bi.clicked.connect(lambda _=False, it=item: win._install_hook_catalog_item(it))
            rr.addWidget(bi)
        bn = QPushButton(tr("Nexus"))
        bn.clicked.connect(lambda _=False, u=item.nexus_url: safe_open_url(u))
        rr.addWidget(bn)
        cc.addLayout(rr)
    l1.addWidget(c_cat)

    tabs.addTab(t1, tr("Nozavolochen (mod.toml)"))

    # ── Subtab 2: pyMHF / NMS.py + Log Viewer ────────────────────────────────
    t2 = QWidget()
    l2 = QVBoxLayout(t2)

    c_py, cp = _card(tr("pyMHF / NMS.py Python Runtime Hooking"))
    win._lbl_pymhf_status = QLabel("")
    win._lbl_pymhf_status.setWordWrap(True)
    cp.addWidget(win._lbl_pymhf_status)
    cp.addWidget(QLabel(
        tr("Warning: NMS.py hooks internal memory offsets that shift with game updates. Keep save backups current and use only trusted Python hook mods.")
    ))
    py_btns = QHBoxLayout()
    b_gh_py = QPushButton(tr("NMS.py GitHub"))
    b_gh_py.clicked.connect(lambda: safe_open_url("https://github.com/monkeyman192/NMS.py"))
    b_gh_mh = QPushButton(tr("pyMHF GitHub"))
    b_gh_mh.clicked.connect(lambda: safe_open_url("https://github.com/monkeyman192/pyMHF"))
    py_btns.addWidget(b_gh_py)
    py_btns.addWidget(b_gh_mh)
    py_btns.addStretch(1)
    cp.addLayout(py_btns)
    l2.addWidget(c_py)

    c_log, cl = _card(tr("Binaries/nozavolochen.log Tail"))
    win._txt_nz_log = QPlainTextEdit()
    win._txt_nz_log.setReadOnly(True)
    win._txt_nz_log.setFont(mono_font(9))
    cl.addWidget(win._txt_nz_log, 1)
    l2.addWidget(c_log, 1)

    tabs.addTab(t2, tr("pyMHF / Logs"))
    olay.addWidget(tabs)
    win._hook_mods = []
    return outer


def refresh_hooks_page(win: Any, *, verify_exe: bool = False) -> None:
    gd = win.cfg.game_dir
    if not gd:
        win._lbl_nz_status.setText(tr("Set a valid No Man's Sky folder in Settings to manage runtime hooks."))
        win._tbl_hooks.setRowCount(0)
        return
    st = get_nozavolochen_status(gd)
    if st.dll_installed:
        win._lbl_nz_status.setText(
            tr("<b>INSTALLED</b> — Binaries/xinput9_1_0.dll ({sz:,} B) | {n} mod.toml plugin(s) discovered", sz=st.dll_size, n=st.mods_count)
        )
    else:
        win._lbl_nz_status.setText(
            tr("<b>NOT INSTALLED</b> — Click 'Install / Update Nozavolochen DLL' to deploy Binaries/xinput9_1_0.dll.")
        )
    win._txt_nz_log.setPlainText("\n".join(st.log_tail) if st.log_tail else tr("(No nozavolochen.log yet — generated after launching NMS with the framework installed.)"))

    mods = scan_hook_mods(gd, lang=win.cfg.language)
    win._hook_mods = mods
    exe_p = nms_binaries_dir(gd) / "NMS.exe"

    win._tbl_hooks.blockSignals(True)
    win._tbl_hooks.setRowCount(len(mods))
    for r, hm in enumerate(mods):
        chk = QTableWidgetItem()
        chk.setFlags(Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
        chk.setCheckState(Qt.CheckState.Checked if hm.enabled else Qt.CheckState.Unchecked)
        win._tbl_hooks.setItem(r, 0, chk)
        win._tbl_hooks.setItem(r, 1, QTableWidgetItem(hm.label))
        win._tbl_hooks.setItem(r, 2, QTableWidgetItem(hm.version or "—"))
        win._tbl_hooks.setItem(r, 3, QTableWidgetItem(str(len(hm.patches))))
        badge = tr("Parse error") if hm.parse_error else tr("Click Verify")
        if verify_exe and not hm.parse_error:
            vr = verify_mod_toml_against_exe(exe_p, hm)
            badge = vr.badge_text
        win._tbl_hooks.setItem(r, 4, QTableWidgetItem(badge))
        win._tbl_hooks.setItem(r, 5, QTableWidgetItem(hm.parse_error or hm.description))
    win._tbl_hooks.blockSignals(False)

    pm = probe_pymhf_status(Path(gd))
    win._lbl_pymhf_status.setText(
        f"Python: {pm.python_exe}\n"
        f"pyMHF installed: {tr('Yes') if pm.pymhf_installed else tr('No')}  |  "
        f"NMS.py installed: {tr('Yes') if pm.nmspy_installed else tr('No')}\n"
        f"Discovered Python mods in GAMEDATA/MODS: {', '.join(pm.discovered_mods) if pm.discovered_mods else tr('(none)')}"
    )


def _on_hook_toggle(win: Any, item: QTableWidgetItem) -> None:
    if item.column() != 0:
        return
    r = item.row()
    if 0 <= r < len(win._hook_mods):
        hm = win._hook_mods[r]
        try:
            set_hook_mod_enabled(hm.toml_path, item.checkState() == Qt.CheckState.Checked)
            hm.enabled = item.checkState() == Qt.CheckState.Checked
        except Exception as exc:
            QMessageBox.warning(win, "OwlNoManSky", str(exc))


def _install_nozavolochen_flow(win: Any) -> None:
    if not win.cfg.game_dir:
        QMessageBox.warning(win, "OwlNoManSky", tr("Set a valid No Man's Sky folder in Settings first."))
        return
    gd = Path(win.cfg.game_dir)
    win._set_status(tr("Downloading Nozavolochen Framework from GitHub Releases..."))

    def _job():
        ts = install_or_update_tool("nozavolochen_framework", include_prereleases=False)
        dll_cand = Path(ts.install_dir) / (ts.executable_rel or "xinput9_1_0.dll")
        if not dll_cand.is_file():
            found = list(Path(ts.install_dir).rglob("xinput9_1_0.dll"))
            if not found:
                raise RuntimeError(tr("xinput9_1_0.dll not found inside downloaded Nozavolochen release."))
            dll_cand = found[0]
        dst = install_nozavolochen_to_game(gd, dll_cand)
        return ts.version_tag, dst

    win._runner.start(
        _job,
        on_ok=lambda tup: (
            refresh_hooks_page(win, verify_exe=True),
            win._refresh_command_deck(),
            QMessageBox.information(
                win, "OwlNoManSky",
                tr("Installed Nozavolochen {v} to:\n{p}\n\nPress ` (grave key) in-game for live settings.\nLinux/Proton launch env:\n{env}", v=tup[0], p=tup[1], env=PROTON_NOZAVOLOCHEN_ENV),
            ),
        ),
        on_err=lambda exc: QMessageBox.warning(win, "OwlNoManSky", str(exc)),
    )
