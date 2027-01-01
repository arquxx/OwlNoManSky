"""Configuration, multi-platform Game Profiles, and Steam/GOG/Game Pass/Linux Proton discovery for No Man's Sky."""

from __future__ import annotations

import json
import os
import re
import string
import sys
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .linux_vulkan import GOG_GAME_ID, STEAM_APP_ID
from .paths import (
    get_config_file,
    get_default_downloads_dir,
)

CONFIG_PATH = get_config_file()
DEFAULT_DOWNLOADS_DIR = get_default_downloads_dir()

EDITION_LABELS: dict[str, str] = {
    "steam": "Steam",
    "gog": "GOG",
    "gamepass": "Game Pass / MS Store",
    "linux_proton": "Linux Proton / Vulkan",
}


def default_launch_url(edition: str) -> str:
    ed = (edition or "").lower()
    if ed in ("steam", "linux_proton"):
        return f"steam://rungameid/{STEAM_APP_ID}"
    if ed == "gog":
        return f"goggalaxy://openGameView/{GOG_GAME_ID}"
    return ""


def _parse_vdf_library_paths(vdf_path: Path) -> list[Path]:
    if not vdf_path.is_file():
        return []
    try:
        txt = vdf_path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    found: list[Path] = []
    seen: set[str] = set()
    for raw in re.findall(r'"path"\s+"([^"]+)"', txt):
        cleaned = raw.replace("\\\\", "\\").strip()
        if cleaned and cleaned.lower() not in seen:
            seen.add(cleaned.lower())
            found.append(Path(cleaned))
    for raw in re.findall(r'^\s*"\d+"\s+"([A-Za-z]:\\[^"]+|/[^"]+)"', txt, flags=re.MULTILINE):
        cleaned = raw.replace("\\\\", "\\").strip()
        if cleaned and cleaned.lower() not in seen:
            seen.add(cleaned.lower())
            found.append(Path(cleaned))
    return found


def _parse_acf_installdir(acf_path: Path) -> str:
    if not acf_path.is_file():
        return ""
    try:
        txt = acf_path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    m = re.search(r'"installdir"\s+"([^"]+)"', txt)
    return m.group(1).strip() if m else ""


def _parse_gaming_root_relpaths(gr_path: Path) -> list[str]:
    if not gr_path.is_file():
        return []
    try:
        raw = gr_path.read_bytes()
    except OSError:
        return []
    if len(raw) < 10 or not raw.startswith(b"RGBX"):
        return []
    payload = raw[8:].decode("utf-16-le", errors="ignore")
    return [p.strip().strip("\\/") for p in payload.split("\x00") if p.strip().strip("\\/")]


def discover_steam_libraries() -> list[tuple[Path, str]]:
    libs: list[tuple[Path, str]] = []
    seen: set[str] = set()

    def _add_lib(path: Path, source: str) -> None:
        try:
            norm = os.path.normcase(os.path.normpath(str(path)))
        except Exception:
            norm = str(path).lower()
        if norm in seen or not path.is_dir():
            return
        seen.add(norm)
        libs.append((path, source))

    seed_roots: list[tuple[Path, str]] = []
    if sys.platform == "win32":
        try:
            import winreg

            for hive, subkey, val_name in (
                (winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"),
                (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath"),
                (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Valve\Steam", "InstallPath"),
            ):
                try:
                    with winreg.OpenKey(hive, subkey) as k:
                        sp, _ = winreg.QueryValueEx(k, val_name)
                        if sp:
                            seed_roots.append((Path(sp), "Steam Registry"))
                except OSError:
                    continue
        except ImportError:
            pass
        for letter in string.ascii_uppercase[2:]:
            drv = Path(f"{letter}:\\")
            if not drv.exists():
                continue
            for rel in ("SteamLibrary", "Steam", r"Games\Steam", r"Games\SteamLibrary", r"Program Files (x86)\Steam"):
                cand = drv / rel
                if (cand / "steamapps").is_dir():
                    seed_roots.append((cand, f"Drive {letter}:"))
    else:
        home = Path.home()
        for cand, label in (
            (home / ".local/share/Steam", "Steam"),
            (home / ".steam/steam", "Steam"),
            (home / ".steam/root", "Steam"),
            (home / ".var/app/com.valvesoftware.Steam/.local/share/Steam", "Flatpak Steam"),
            (home / "snap/steam/common/.local/share/Steam", "Snap Steam"),
        ):
            if cand.is_dir():
                seed_roots.append((cand, label))

    for root, src in seed_roots:
        _add_lib(root, src)
        for vdf_rel in ("steamapps/libraryfolders.vdf", "config/libraryfolders.vdf"):
            vdf_file = root / vdf_rel
            for extra in _parse_vdf_library_paths(vdf_file):
                _add_lib(extra, f"Steam VDF ({vdf_file.name})")
    return libs


def discover_gog_installs() -> list[tuple[Path, str]]:
    found: list[tuple[Path, str]] = []
    if sys.platform != "win32":
        return found
    try:
        import winreg

        for subkey in (
            rf"SOFTWARE\WOW6432Node\GOG.com\Games\{GOG_GAME_ID}",
            rf"SOFTWARE\GOG.com\Games\{GOG_GAME_ID}",
        ):
            try:
                with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, subkey) as k:
                    val, _ = winreg.QueryValueEx(k, "path")
                    if val and Path(val).is_dir():
                        found.append((Path(val), "GOG Registry"))
            except OSError:
                continue
    except ImportError:
        pass
    for letter in string.ascii_uppercase[2:]:
        for rel in (r"GOG Games\No Man's Sky", r"Games\No Man's Sky"):
            cand = Path(f"{letter}:\\") / rel
            if (cand / "Binaries" / "NMS.exe").is_file():
                found.append((cand, f"Drive {letter}:"))
    return found


def discover_xbox_gaming_roots() -> list[tuple[Path, str]]:
    roots: list[tuple[Path, str]] = []
    seen: set[str] = set()
    if sys.platform != "win32":
        return roots

    def _add(path: Path, src: str) -> None:
        key = os.path.normcase(os.path.normpath(str(path)))
        if key in seen or not path.is_dir():
            return
        seen.add(key)
        roots.append((path, src))

    for letter in string.ascii_uppercase[2:]:
        drv = Path(f"{letter}:\\")
        if not drv.exists():
            continue
        gr = drv / ".GamingRoot"
        if gr.is_file():
            for rel in _parse_gaming_root_relpaths(gr):
                _add(drv / rel, f".GamingRoot ({letter}:\\{rel})")
        _add(drv / "XboxGames", f"XboxGames ({letter}:)")
        _add(drv / "WindowsGames", f"WindowsGames ({letter}:)")
    _add(Path(r"C:\Program Files\ModifiableWindowsApps"), "ModifiableWindowsApps")
    return roots


def is_valid_nms_dir(game_dir: Path | str) -> bool:
    p = Path(game_dir)
    if not p.is_dir():
        return False
    return (p / "Binaries" / "NMS.exe").is_file() or (p / "GAMEDATA").is_dir()


def nms_mods_dir(game_dir: Path | str) -> Path:
    return Path(game_dir) / "GAMEDATA" / "MODS"


def nms_legacy_mods_dir(game_dir: Path | str) -> Path:
    return Path(game_dir) / "GAMEDATA" / "PCBANKS" / "MODS"


def nms_disablemods_file(game_dir: Path | str) -> Path:
    return Path(game_dir) / "GAMEDATA" / "PCBANKS" / "DISABLEMODS.TXT"


def nms_settings_dir(game_dir: Path | str) -> Path:
    return Path(game_dir) / "Binaries" / "SETTINGS"


def nms_binaries_dir(game_dir: Path | str) -> Path:
    return Path(game_dir) / "Binaries"


def nms_graphics_mxml(game_dir: Path | str) -> Path:
    return nms_settings_dir(game_dir) / "TKGRAPHICSSETTINGS.MXML"


def nms_mod_settings_mxml(game_dir: Path | str) -> Path:
    return nms_settings_dir(game_dir) / "GCMODSETTINGS.MXML"


def nms_game_settings_mxml(game_dir: Path | str) -> Path:
    return nms_settings_dir(game_dir) / "TKGAMESETTINGS.MXML"


def nms_user_settings_mxml(game_dir: Path | str) -> Path:
    return nms_settings_dir(game_dir) / "GCUSERSETTINGSDATA.MXML"


def detect_edition_for_path(game_dir: str) -> str:
    low = (game_dir or "").lower()
    if "xboxgames" in low or "modifiablewindowsapps" in low or "windowsapps" in low:
        return "gamepass"
    if "gog" in low:
        return "gog"
    is_win_drive = len(game_dir) >= 2 and game_dir[1] == ":" and game_dir[0].isalpha()
    if "compatdata" in low or (sys.platform.startswith("linux") and not is_win_drive and "no man" in low):
        return "linux_proton"
    return "steam"


@dataclass
class GameProfile:
    id: str
    name: str
    edition: str = "steam"  # steam | gog | gamepass | linux_proton
    game_dir: str = ""
    launch_url: str = f"steam://rungameid/{STEAM_APP_ID}"
    icon: str = "atlas"


def discover_installs() -> list[dict[str, str]]:
    found: list[dict[str, str]] = []
    seen: set[str] = set()

    def _add(edition: str, path: Path, source: str = "") -> None:
        key = os.path.normcase(os.path.normpath(str(path)))
        if key in seen or not path.is_dir():
            return
        has_exe = (path / "Binaries" / "NMS.exe").is_file()
        seen.add(key)
        found.append(
            {
                "edition": edition,
                "game_dir": str(path),
                "source": source or EDITION_LABELS.get(edition, edition),
                "has_exe": "1" if has_exe else "0",
                "launch_url": default_launch_url(edition),
            }
        )

    for lib_root, src in discover_steam_libraries():
        steamapps = lib_root / "steamapps"
        common = steamapps / "common"
        installdir = _parse_acf_installdir(steamapps / f"appmanifest_{STEAM_APP_ID}.acf") or "No Man's Sky"
        for folder_name in dict.fromkeys((installdir, "No Man's Sky")):
            cand = common / folder_name
            if cand.is_dir() and ((cand / "GAMEDATA").is_dir() or (cand / "Binaries").is_dir()):
                ed = "steam" if sys.platform == "win32" else "linux_proton"
                _add(ed, cand, source=src)

    for path, src in discover_gog_installs():
        _add("gog", path, source=src)

    if sys.platform == "win32":
        for xg_root, src in discover_xbox_gaming_roots():
            for rel in (Path("No Man's Sky/Content"), Path("No Man's Sky"), Path("NoManSky/Content")):
                cand = xg_root / rel
                if cand.is_dir() and ((cand / "GAMEDATA").is_dir() or (cand / "Binaries").is_dir()):
                    _add("gamepass", cand, source=src)
            try:
                children = list(xg_root.iterdir())
            except OSError:
                continue
            for child in children:
                if not child.is_dir():
                    continue
                nm = child.name.lower().replace("'", "").replace(" ", "")
                if "nomansky" in nm:
                    for sub in (child / "Content", child):
                        if (sub / "GAMEDATA").is_dir() or (sub / "Binaries").is_dir():
                            _add("gamepass", sub, source=src)

    found.sort(key=lambda item: (item["has_exe"] != "1", item["edition"] not in ("steam", "linux_proton", "gog", "gamepass")))
    return found


def build_default_profiles() -> list[GameProfile]:
    installs = discover_installs()
    profiles: list[GameProfile] = []
    used_labels: set[str] = set()
    for item in installs:
        ed = item["edition"]
        base_name = EDITION_LABELS.get(ed, ed)
        drive = Path(item["game_dir"]).drive
        label = base_name if base_name not in used_labels else f"{base_name} ({drive or 'Alt'})"
        used_labels.add(label)
        profiles.append(
            GameProfile(
                id=uuid.uuid4().hex[:8],
                name=label,
                edition=ed,
                game_dir=item["game_dir"],
                launch_url=item["launch_url"],
            )
        )
    if not profiles:
        profiles.append(
            GameProfile(
                id="default",
                name="Steam (Default)",
                edition="steam",
                game_dir="",
                launch_url=default_launch_url("steam"),
            )
        )
    return profiles


BROWSE_PAGE_SIZE_MIN = 5
BROWSE_PAGE_SIZE_MAX = 200


def clamp_browse_page_size(value: int) -> int:
    return max(BROWSE_PAGE_SIZE_MIN, min(BROWSE_PAGE_SIZE_MAX, value))


@dataclass
class AppConfig:
    game_dir: str = ""
    downloads_dir: str = str(DEFAULT_DOWNLOADS_DIR)
    game_domain: str = "nomanssky"
    game_edition: str = "steam"  # steam | gog | gamepass | linux_proton
    theme: str = "atlas"  # system | atlas | anomaly | sentinel | dark | light | amoled (legacy: mojave)
    language: str = "en"  # en | pl
    language_asked: bool = False
    ui_mode: str = "easy"  # easy | advanced
    quick_menu_bridge_enabled: bool = False
    quick_menu_bridge_mode: str = "smart_x"  # smart_x | enter_always
    quick_menu_bridge_keys: str = "enter_space"  # enter_space | enter_only | space_only
    welcome_dismissed: bool = False
    nexus_api_key: str = ""
    profiles: list[GameProfile] = field(default_factory=list)
    active_profile_id: str = ""
    auto_check_updates: bool = False
    update_consent_asked: bool = False
    update_skipped_version: str = ""
    update_last_checked: str = ""
    auto_check_mod_updates: bool = False
    auto_check_tool_updates: bool = False
    tools_include_prereleases: bool = True
    fine_timer: bool = False
    crash_guard_watch_on_launch: bool = False
    skipped_mod_updates: dict[str, int] = field(default_factory=dict)
    archive_keep_policy: str = "ask"  # ask | keep | delete
    browse_page_size: int = 40
    start_with_os: bool = False
    minimize_to_tray: bool = True
    always_run_as_admin: bool = False
    admin_prompt_asked: bool = False
    disk_alert_threshold_percent: int = 80

    def effective_api_key(self) -> str:
        env_key = os.getenv("NEXUS_API_KEY", "").strip()
        if env_key:
            return env_key
        return self.nexus_api_key.strip()

    def active_profile(self) -> GameProfile | None:
        for p in self.profiles:
            if p.id == self.active_profile_id:
                return p
        return self.profiles[0] if self.profiles else None

    def sync_from_active_profile(self) -> None:
        prof = self.active_profile()
        if prof is None:
            return
        self.active_profile_id = prof.id
        self.game_edition = prof.edition
        self.game_dir = prof.game_dir


def load_config() -> AppConfig:
    defaults = build_default_profiles()
    cfg = AppConfig(
        game_dir=defaults[0].game_dir,
        game_edition=defaults[0].edition,
        profiles=defaults,
        active_profile_id=defaults[0].id,
    )
    if not CONFIG_PATH.is_file():
        return cfg
    try:
        raw = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return cfg
    if not isinstance(raw, dict):
        return cfg

    for key in (
        "game_dir",
        "downloads_dir",
        "game_domain",
        "game_edition",
        "theme",
        "language",
        "ui_mode",
        "quick_menu_bridge_mode",
        "quick_menu_bridge_keys",
        "nexus_api_key",
        "active_profile_id",
        "update_skipped_version",
        "update_last_checked",
        "archive_keep_policy",
    ):
        val = raw.get(key)
        if isinstance(val, str) and (val.strip() or key in ("nexus_api_key", "update_skipped_version")):
            setattr(cfg, key, val.strip())

    for bkey in (
        "language_asked",
        "quick_menu_bridge_enabled",
        "welcome_dismissed",
        "auto_check_updates",
        "update_consent_asked",
        "auto_check_mod_updates",
        "auto_check_tool_updates",
        "tools_include_prereleases",
        "fine_timer",
        "crash_guard_watch_on_launch",
        "start_with_os",
        "minimize_to_tray",
        "always_run_as_admin",
        "admin_prompt_asked",
    ):
        bval = raw.get(bkey)
        if isinstance(bval, bool):
            setattr(cfg, bkey, bval)

    raw_ps = raw.get("browse_page_size")
    if isinstance(raw_ps, int) and not isinstance(raw_ps, bool):
        cfg.browse_page_size = clamp_browse_page_size(raw_ps)
    raw_disk = raw.get("disk_alert_threshold_percent")
    if isinstance(raw_disk, int) and not isinstance(raw_disk, bool):
        cfg.disk_alert_threshold_percent = max(50, min(98, raw_disk))

    raw_skipped = raw.get("skipped_mod_updates")
    if isinstance(raw_skipped, dict):
        cfg.skipped_mod_updates = {str(k): v for k, v in raw_skipped.items() if isinstance(v, int)}

    raw_profiles = raw.get("profiles")
    if isinstance(raw_profiles, list) and raw_profiles:
        loaded: list[GameProfile] = []
        for item in raw_profiles:
            if not isinstance(item, dict) or not item.get("id"):
                continue
            loaded.append(
                GameProfile(
                    id=str(item["id"]),
                    name=str(item.get("name") or "Profile"),
                    edition=str(item.get("edition") or "steam"),
                    game_dir=str(item.get("game_dir") or ""),
                    launch_url=str(item.get("launch_url") or default_launch_url(str(item.get("edition") or "steam"))),
                    icon=str(item.get("icon") or "atlas"),
                )
            )
        if loaded:
            cfg.profiles = loaded
    if not cfg.active_profile_id and cfg.profiles:
        cfg.active_profile_id = cfg.profiles[0].id
    return cfg


def save_config(cfg: AppConfig) -> None:
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = CONFIG_PATH.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(asdict(cfg), indent=2), encoding="utf-8")
    if os.name != "nt":
        try:
            os.chmod(tmp, 0o600)
        except OSError:
            pass
    os.replace(tmp, CONFIG_PATH)
