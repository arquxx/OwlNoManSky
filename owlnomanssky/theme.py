"""Native Windows theme detection and ttk/Tk theming (System, Light, Dark) with DWM titlebar."""

from __future__ import annotations

import ctypes
import sys
from dataclasses import dataclass
from typing import TYPE_CHECKING, Iterable

if TYPE_CHECKING:
    import tkinter as tk

THEME_MODES: tuple[str, ...] = ("system", "atlas", "anomaly", "sentinel", "dark", "light", "amoled")
THEME_LABELS: dict[str, str] = {
    "system": "System (Auto)",
    "atlas": "Atlas Crimson",
    "anomaly": "Anomaly Synthwave",
    "sentinel": "Sentinel Amber",
    "dark": "Euclid Deep Space",
    "light": "Korvax Daylight",
    "amoled": "Void Black OLED",
}
LABEL_TO_MODE: dict[str, str] = {v: k for k, v in THEME_LABELS.items()}


@dataclass(frozen=True)
class ThemePalette:
    name: str
    is_dark: bool
    ttk_theme: str
    bg: str
    surface: str
    surface_alt: str
    fg: str
    fg_muted: str
    border: str
    accent: str
    accent_fg: str
    select_bg: str
    select_fg: str
    button_bg: str
    button_active: str
    input_bg: str
    tab_bg: str
    header_bg: str
    header_fg: str
    pill_bg: str
    accent_secondary: str
    row_alt: str
    nav_bg: str
    nav_fg: str
    nav_active_bg: str
    nav_active_fg: str
    nav_hover_bg: str
    card_bg: str
    toolbar_bg: str


LIGHT_PALETTE = ThemePalette(
    name="light",
    is_dark=False,
    ttk_theme="vista",
    bg="#EEF3F8",
    surface="#FFFFFF",
    surface_alt="#DCE6F2",
    fg="#0F172A",
    fg_muted="#475569",
    border="#CBD5E1",
    accent="#0284C7",
    accent_fg="#FFFFFF",
    select_bg="#BAE6FD",
    select_fg="#0F172A",
    button_bg="#DCE6F2",
    button_active="#CBD5E1",
    input_bg="#FFFFFF",
    tab_bg="#E2E8F0",
    header_bg="#0F172A",
    header_fg="#F8FAFC",
    pill_bg="#1E293B",
    accent_secondary="#E11D48",
    row_alt="#F8FAFC",
    nav_bg="#0F172A",
    nav_fg="#F8FAFC",
    nav_active_bg="#38BDF8",
    nav_active_fg="#0F172A",
    nav_hover_bg="#1E293B",
    card_bg="#FFFFFF",
    toolbar_bg="#E2E8F0",
)

# Euclid Deep Space: refined deep space navy with starlight gold and cyan accents.
DARK_PALETTE = ThemePalette(
    name="dark",
    is_dark=True,
    ttk_theme="clam",
    bg="#0B192C",
    surface="#11243E",
    surface_alt="#1B365C",
    fg="#F1F5F9",
    fg_muted="#9FB3C8",
    border="#274975",
    accent="#FBBF24",
    accent_fg="#0B192C",
    select_bg="#244B7A",
    select_fg="#FFFFFF",
    button_bg="#1B365C",
    button_active="#274B7D",
    input_bg="#081424",
    tab_bg="#07111F",
    header_bg="#07111F",
    header_fg="#F8FAFC",
    pill_bg="#163052",
    accent_secondary="#38BDF8",
    row_alt="#142B48",
    nav_bg="#07111F",
    nav_fg="#F1F5F9",
    nav_active_bg="#FBBF24",
    nav_active_fg="#0B192C",
    nav_hover_bg="#163052",
    card_bg="#132946",
    toolbar_bg="#0D1D33",
)

# Atlas Crimson: signature OwlNoManSky cosmic dark theme.
ATLAS_PALETTE = ThemePalette(
    name="atlas",
    is_dark=True,
    ttk_theme="clam",
    bg="#0B0E17",
    surface="#121726",
    surface_alt="#1B2238",
    fg="#F3F6FC",
    fg_muted="#94A3B8",
    border="#283350",
    accent="#F43F5E",
    accent_fg="#FFFFFF",
    select_bg="#3B1D31",
    select_fg="#FFFFFF",
    button_bg="#1B2238",
    button_active="#26304E",
    input_bg="#080B12",
    tab_bg="#070910",
    header_bg="#070910",
    header_fg="#F8FAFC",
    pill_bg="#1E2740",
    accent_secondary="#38BDF8",
    row_alt="#151C2F",
    nav_bg="#070910",
    nav_fg="#F3F6FC",
    nav_active_bg="#F43F5E",
    nav_active_fg="#FFFFFF",
    nav_hover_bg="#192136",
    card_bg="#141A2B",
    toolbar_bg="#0D111C",
)

# Anomaly Synthwave: Space Anomaly violet and electric cyan palette.
ANOMALY_PALETTE = ThemePalette(
    name="anomaly",
    is_dark=True,
    ttk_theme="clam",
    bg="#0E0A1F",
    surface="#171130",
    surface_alt="#231A47",
    fg="#F5F3FF",
    fg_muted="#A79EC8",
    border="#362869",
    accent="#22D3EE",
    accent_fg="#081018",
    select_bg="#2B1F5C",
    select_fg="#FFFFFF",
    button_bg="#231A47",
    button_active="#312562",
    input_bg="#0A0717",
    tab_bg="#090614",
    header_bg="#090614",
    header_fg="#F5F3FF",
    pill_bg="#261B4D",
    accent_secondary="#C084FC",
    row_alt="#1C153B",
    nav_bg="#090614",
    nav_fg="#F5F3FF",
    nav_active_bg="#22D3EE",
    nav_active_fg="#081018",
    nav_hover_bg="#1F1740",
    card_bg="#191336",
    toolbar_bg="#110C24",
)

# Sentinel Amber: warm visor amber and crimson-coral alert accents (legacy "mojave" alias).
SENTINEL_PALETTE = ThemePalette(
    name="sentinel",
    is_dark=True,
    ttk_theme="clam",
    bg="#12100E",
    surface="#1B1713",
    surface_alt="#28221B",
    fg="#FEF3C7",
    fg_muted="#C4A47C",
    border="#4A3B2A",
    accent="#F59E0B",
    accent_fg="#12100E",
    select_bg="#57390E",
    select_fg="#FFFBEB",
    button_bg="#28221B",
    button_active="#3A3025",
    input_bg="#0D0B09",
    tab_bg="#0B0908",
    header_bg="#0B0908",
    header_fg="#FEF3C7",
    pill_bg="#2C241B",
    accent_secondary="#FB7185",
    row_alt="#211C16",
    nav_bg="#0B0908",
    nav_fg="#FEF3C7",
    nav_active_bg="#F59E0B",
    nav_active_fg="#12100E",
    nav_hover_bg="#261F17",
    card_bg="#1E1914",
    toolbar_bg="#14110E",
)
MOJAVE_AMBER_PALETTE = SENTINEL_PALETTE

AMOLED_PALETTE = ThemePalette(
    name="amoled",
    is_dark=True,
    ttk_theme="clam",
    bg="#000000",
    surface="#07090D",
    surface_alt="#10141C",
    fg="#F4F6FA",
    fg_muted="#8A94A3",
    border="#222933",
    accent="#38BDF8",
    accent_fg="#000000",
    select_bg="#075985",
    select_fg="#FFFFFF",
    button_bg="#0F131A",
    button_active="#1B222E",
    input_bg="#040507",
    tab_bg="#06080B",
    header_bg="#000000",
    header_fg="#FFFFFF",
    pill_bg="#111827",
    accent_secondary="#34D399",
    row_alt="#0C1016",
    nav_bg="#000000",
    nav_fg="#E5E7EB",
    nav_active_bg="#38BDF8",
    nav_active_fg="#000000",
    nav_hover_bg="#111827",
    card_bg="#0A0D12",
    toolbar_bg="#05070A",
)


def detect_windows_dark_mode() -> bool:
    """Detect OS dark mode on Windows (registry), Linux (KDE/GNOME/GTK), and macOS."""
    if sys.platform == "win32":
        try:
            import winreg

            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
            ) as key:
                val, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
                return int(val) == 0
        except OSError:
            return False
    if sys.platform == "darwin":
        try:
            import subprocess

            out = subprocess.check_output(
                ["defaults", "read", "-g", "AppleInterfaceStyle"],
                stderr=subprocess.DEVNULL,
                timeout=1.5,
            )
            return b"dark" in out.lower()
        except Exception:
            return False
    # Linux / POSIX: check GTK_THEME, KDE kdeglobals, and GNOME gsettings
    import os
    from pathlib import Path

    gtk_theme = os.getenv("GTK_THEME", "").lower()
    if gtk_theme:
        if "dark" in gtk_theme:
            return True
        if "light" in gtk_theme:
            return False
    xdg_cfg = Path(os.getenv("XDG_CONFIG_HOME") or (Path.home() / ".config"))
    kdeglobals = xdg_cfg / "kdeglobals"
    if kdeglobals.is_file():
        try:
            txt = kdeglobals.read_text(encoding="utf-8", errors="replace")
            for line in txt.splitlines():
                if line.strip().lower().startswith("colorscheme="):
                    return "dark" in line.lower()
        except OSError:
            pass
    try:
        import subprocess

        out = subprocess.check_output(
            ["gsettings", "get", "org.gnome.desktop.interface", "color-scheme"],
            stderr=subprocess.DEVNULL,
            timeout=1.5,
        )
        return b"prefer-dark" in out.lower()
    except Exception:
        return False


def resolve_theme(mode: str) -> ThemePalette:
    normalized = (mode or "atlas").strip().lower()
    if normalized == "atlas":
        return ATLAS_PALETTE
    if normalized == "anomaly":
        return ANOMALY_PALETTE
    if normalized in ("sentinel", "mojave"):
        return SENTINEL_PALETTE
    if normalized == "dark":
        return DARK_PALETTE
    if normalized == "light":
        return LIGHT_PALETTE
    if normalized == "amoled":
        return AMOLED_PALETTE
    return ATLAS_PALETTE if detect_windows_dark_mode() else LIGHT_PALETTE


def tier_colors(pal: ThemePalette) -> dict[str, str]:
    """Return readable foreground colors per standing tier for the active theme."""
    if not pal.is_dark:
        return {
            "Primary": "#B45309",
            "Featured": "#9A6700",
            "Active Giant": "#0550AE",
            "Rising Star": "#9A6700",
            "Hidden Gem": "#116329",
            "Classic Giant": "#6E40C9",
            "Active": "#1B1F24",
            "Established": "#4B5563",
            "Stale": "#8C959F",
            "Obsolete": "#CF222E",
            "Niche": "#57606A",
        }
    if pal.name in ("sentinel", "mojave"):
        return {
            "Primary": "#FFC44D",
            "Featured": "#FFB642",
            "Active Giant": "#FFD97D",
            "Rising Star": "#FF9F1C",
            "Hidden Gem": "#A7F3A0",
            "Classic Giant": "#D9A05B",
            "Active": "#FFE3B3",
            "Established": "#C7A270",
            "Stale": "#7A6245",
            "Obsolete": "#FF6B6B",
            "Niche": "#B88E56",
        }
    if pal.name == "amoled":
        return {
            "Primary": "#FBBF24",
            "Featured": "#38BDF8",
            "Active Giant": "#38BDF8",
            "Rising Star": "#FBBF24",
            "Hidden Gem": "#34D399",
            "Classic Giant": "#C084FC",
            "Active": "#F2F4F8",
            "Established": "#A3B1C2",
            "Stale": "#5C6670",
            "Obsolete": "#F87171",
            "Niche": "#9CA3AF",
        }
    return {
        "Primary": "#FBBF24",
        "Featured": "#F59E0B",
        "Active Giant": "#60A5FA",
        "Rising Star": "#F59E0B",
        "Hidden Gem": "#34D399",
        "Classic Giant": "#C084FC",
        "Active": "#E6EDF3",
        "Established": "#9BA7B4",
        "Stale": "#64748B",
        "Obsolete": "#F85149",
        "Niche": "#94A3B8",
    }


def status_colors(pal: ThemePalette) -> dict[str, str]:
    """Return semantic foreground colors for logs, audit severities, file categories, and missing mods."""
    if not pal.is_dark:
        return {
            "INFO": "#1B1F24",
            "DEBUG": "#6E7781",
            "OK": "#116329",
            "WARN": "#9A6700",
            "ERROR": "#CF222E",
            "MAIN": "#0550AE",
            "UPDATE": "#9A6700",
            "OPTIONAL": "#6E7781",
            "OLD_VERSION": "#8C959F",
            "MISSING": "#CF222E",
        }
    if pal.name in ("sentinel", "mojave"):
        return {
            "INFO": "#FFE3B3",
            "DEBUG": "#9E7E52",
            "OK": "#8CE99A",
            "WARN": "#FFB642",
            "ERROR": "#FF6B6B",
            "MAIN": "#FFD97D",
            "UPDATE": "#FF9F1C",
            "OPTIONAL": "#B88E56",
            "OLD_VERSION": "#7A6245",
            "MISSING": "#FF6B6B",
        }
    if pal.name == "amoled":
        return {
            "INFO": "#E5E7EB",
            "DEBUG": "#6B7280",
            "OK": "#34D399",
            "WARN": "#FBBF24",
            "ERROR": "#F87171",
            "MAIN": "#38BDF8",
            "UPDATE": "#FBBF24",
            "OPTIONAL": "#9CA3AF",
            "OLD_VERSION": "#5C6670",
            "MISSING": "#F87171",
        }
    return {
        "INFO": "#f7f5ea",
        "DEBUG": "#93abc9",
        "OK": "#8fe3ab",
        "WARN": "#ffc766",
        "ERROR": "#ffab9c",
        "MAIN": "#a8cdf5",
        "UPDATE": "#ffc766",
        "OPTIONAL": "#adc1da",
        "OLD_VERSION": "#93abc9",
        "MISSING": "#ffab9c",
    }


def apply_dwm_titlebar(root: tk.Tk, is_dark: bool) -> None:
    """Apply native Windows 10/11 immersive dark/light titlebar via dwmapi."""
    if sys.platform != "win32":
        return
    try:
        root.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(root.winfo_id())
        if not hwnd:
            hwnd = root.winfo_id()
        value = ctypes.c_int(1 if is_dark else 0)
        # DWMWA_USE_IMMERSIVE_DARK_MODE = 20 (19 on older Win10 builds)
        dwmapi = ctypes.windll.dwmapi
        res = dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(value), ctypes.sizeof(value))
        if res != 0:
            dwmapi.DwmSetWindowAttribute(hwnd, 19, ctypes.byref(value), ctypes.sizeof(value))
    except Exception:
        pass


def apply_theme(
    root: tk.Tk,
    mode: str,
    *,
    listboxes: Iterable[tk.Listbox] = (),
    texts: Iterable[tk.Text] = (),
) -> ThemePalette:
    """Apply native Windows palette to ttk widgets, classic Tk widgets, and window titlebar."""
    from tkinter import ttk

    pal = resolve_theme(mode)
    style = ttk.Style(root)

    available = set(style.theme_names())
    target_theme = pal.ttk_theme if pal.ttk_theme in available else "clam"
    style.theme_use(target_theme)

    root.configure(bg=pal.bg)
    # Style Combobox popdown Listbox globally
    root.option_add("*TCombobox*Listbox.background", pal.input_bg)
    root.option_add("*TCombobox*Listbox.foreground", pal.fg)
    root.option_add("*TCombobox*Listbox.selectBackground", pal.select_bg)
    root.option_add("*TCombobox*Listbox.selectForeground", pal.select_fg)

    if pal.is_dark or target_theme == "clam":
        style.configure(".", background=pal.bg, foreground=pal.fg, fieldbackground=pal.input_bg, bordercolor=pal.border)
        style.configure("TFrame", background=pal.bg)
        style.configure("TPanedwindow", background=pal.bg)
        style.configure("TSeparator", background=pal.border)
        style.configure("TLabelframe", background=pal.bg, bordercolor=pal.border, relief="solid")
        style.configure("TLabelframe.Label", background=pal.bg, foreground=pal.accent)
        style.configure("TLabel", background=pal.bg, foreground=pal.fg, font=("Segoe UI", 9))
        style.configure("Muted.TLabel", background=pal.bg, foreground=pal.fg_muted, font=("Segoe UI", 9))
        style.configure("SectionTitle.TLabel", background=pal.bg, foreground=pal.accent, font=("Segoe UI Semibold", 12))
        style.configure("SectionSub.TLabel", background=pal.bg, foreground=pal.fg_muted, font=("Segoe UI", 9))
        style.configure("TCheckbutton", background=pal.bg, foreground=pal.fg, font=("Segoe UI", 9))
        style.map("TCheckbutton", background=[("active", pal.bg)], foreground=[("disabled", pal.fg_muted)])

        style.configure("TButton", background=pal.button_bg, foreground=pal.fg, bordercolor=pal.border, padding=(9, 4), font=("Segoe UI", 9))
        style.map(
            "TButton",
            background=[("active", pal.button_active), ("pressed", pal.select_bg), ("disabled", pal.bg)],
            foreground=[("disabled", pal.fg_muted)],
        )
        style.configure("Accent.TButton", background=pal.accent, foreground=pal.accent_fg, bordercolor=pal.accent, padding=(12, 4), font=("Segoe UI Semibold", 9))
        style.map(
            "Accent.TButton",
            background=[("active", pal.accent_secondary), ("pressed", pal.select_bg)],
            foreground=[("active", pal.accent_fg), ("pressed", pal.select_fg)],
        )
        style.configure("Lens.TButton", background=pal.button_bg, foreground=pal.fg_muted, bordercolor=pal.border, padding=(9, 3), font=("Segoe UI", 9))
        style.map("Lens.TButton", background=[("active", pal.button_active)], foreground=[("active", pal.fg)])
        style.configure("LensActive.TButton", background=pal.accent, foreground=pal.accent_fg, bordercolor=pal.accent, padding=(9, 3), font=("Segoe UI Semibold", 9))
        style.map("LensActive.TButton", background=[("active", pal.accent_secondary)], foreground=[("active", pal.accent_fg)])

        style.configure("TEntry", fieldbackground=pal.input_bg, foreground=pal.fg, insertcolor=pal.fg, bordercolor=pal.border)
        style.map("TEntry", fieldbackground=[("readonly", pal.surface_alt)], bordercolor=[("focus", pal.accent)])

        style.configure(
            "TCombobox",
            fieldbackground=pal.input_bg,
            background=pal.button_bg,
            foreground=pal.fg,
            arrowcolor=pal.fg,
            bordercolor=pal.border,
        )
        style.map(
            "TCombobox",
            fieldbackground=[("readonly", pal.input_bg)],
            foreground=[("readonly", pal.fg)],
            selectbackground=[("readonly", pal.input_bg)],
            selectforeground=[("readonly", pal.fg)],
            bordercolor=[("focus", pal.accent)],
        )

        style.configure("TNotebook", background=pal.bg, bordercolor=pal.border, tabmargins=(4, 4, 4, 0))
        style.configure(
            "TNotebook.Tab",
            background=pal.tab_bg,
            foreground=pal.fg_muted,
            padding=(14, 7),
            bordercolor=pal.border,
            font=("Segoe UI Semibold", 9),
        )
        style.map(
            "TNotebook.Tab",
            background=[("selected", pal.surface_alt), ("active", pal.button_active)],
            foreground=[("selected", pal.accent if pal.is_dark else pal.fg), ("active", pal.fg)],
        )

        style.configure(
            "Treeview",
            background=pal.surface,
            fieldbackground=pal.surface,
            foreground=pal.fg,
            bordercolor=pal.border,
            rowheight=26,
            font=("Segoe UI", 9),
        )
        style.configure(
            "Treeview.Heading",
            background=pal.surface_alt,
            foreground=pal.accent if pal.is_dark else pal.fg,
            bordercolor=pal.border,
            relief="flat",
            padding=(5, 6),
            font=("Segoe UI Semibold", 9),
        )
        style.map(
            "Treeview",
            background=[("selected", pal.select_bg)],
            foreground=[("selected", pal.select_fg)],
        )
        style.map("Treeview.Heading", background=[("active", pal.button_active)])

        style.configure(
            "TProgressbar",
            background=pal.accent,
            troughcolor=pal.surface,
            bordercolor=pal.border,
        )
        style.configure(
            "Vertical.TScrollbar",
            background=pal.button_bg,
            troughcolor=pal.bg,
            arrowcolor=pal.fg,
            bordercolor=pal.border,
        )
        style.map("Vertical.TScrollbar", background=[("active", pal.button_active)])
    else:
        # Preserve authentic native Windows vista styling in Light mode
        style.configure("Muted.TLabel", foreground=pal.fg_muted, font=("Segoe UI", 9))
        style.configure("SectionTitle.TLabel", foreground=pal.accent, font=("Segoe UI Semibold", 12))
        style.configure("SectionSub.TLabel", foreground=pal.fg_muted, font=("Segoe UI", 9))
        style.configure("Accent.TButton", padding=(12, 4), font=("Segoe UI Semibold", 9))
        style.configure("Lens.TButton", padding=(9, 3), font=("Segoe UI", 9))
        style.configure("LensActive.TButton", padding=(9, 3), font=("Segoe UI Semibold", 9))
        style.configure("Treeview", rowheight=26, font=("Segoe UI", 9))
        style.configure("Treeview.Heading", font=("Segoe UI Semibold", 9))

    # Classic non-ttk Tk widgets need explicit colors
    for lb in listboxes:
        lb.configure(
            bg=pal.surface,
            fg=pal.fg,
            selectbackground=pal.select_bg,
            selectforeground=pal.select_fg,
            highlightthickness=1,
            highlightbackground=pal.border,
            highlightcolor=pal.accent,
            relief="flat",
        )
    for txt in texts:
        txt.configure(
            bg=pal.surface,
            fg=pal.fg,
            insertbackground=pal.fg,
            selectbackground=pal.select_bg,
            selectforeground=pal.select_fg,
            highlightthickness=1,
            highlightbackground=pal.border,
            highlightcolor=pal.accent,
            relief="flat",
        )

    apply_dwm_titlebar(root, pal.is_dark)
    return pal
