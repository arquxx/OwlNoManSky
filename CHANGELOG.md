# Changelog

## v1.1.0 — Cosmic Themes, Command Deck, Runtime Hook Hub & QoL Pain-Point Suite

- **Cosmic Theme Engine & Vector Icons:** Added 7 authentic NMS palettes (`System (Auto)`, `Atlas Crimson`, `Anomaly Synthwave`, `Sentinel Amber`, `Euclid Deep Space`, `Korvax Daylight`, `Void Black OLED`; legacy `mojave` alias preserved) plus pure-Pillow 4x supersampled sidebar/card glyphs (`nms_icons.py`), instant top-bar theme switcher, and **Easy / Advanced Mode** toggle.
- **Command Deck Home Hub:** Hero status dashboard with live pills (mods, Nozavolochen, X Bridge, QoL packs), quick pain-point switches, 1-click experience preset cards (`Welcoming Fast-Start`, `PC Keyboard & Quick-Menu Fix`, `Master Architect`, plus existing presets), and save backup actions.
- **Runtime Hooks Hub (`hook_manager.py` / `hooks_ui.py`):** First-class **Nozavolochen Framework** (`xinput9_1_0.dll`) installer & manager (NMS's open-source equivalent of `xScal`), `GAMEDATA/MODS/*/mod.toml` parser & surgical toggle/setting editor, **read-only PE32+ `.text` pattern verifier** against `NMS.exe`, curated MIT plugin catalog (`Intro Skip`, `Mod Warning Skip`, `Update Notes Skip`, `Nearby Warp Countdown Skip`, `Bigger Item Grids`), Proton `WINEDLLOVERRIDES` helper, `nozavolochen.log` viewer, and `pyMHF` / `NMS.py` detection.
- **QoL & Pain-Point Studio (`qol_studio_ui.py`, `qol_tweaks.py`, `input_bridge.py`):**
  - **Built-in reversible `.EXML` + AMUMSS `.lua` mod packs:** `_OwlNMS_FastStart_NoGrind` (optional `SkipTutorial`), `_OwlNMS_InstantUI_QuickMenu`, and `_OwlNMS_ArchitectBuildMenu`.
  - **NMS-Scoped `X` Quick-Menu Confirm Bridge:** Pure-stdlib Windows `SendInput` bridge mapping `Enter` / `Space` -> Left Mouse Click **only** when `NMS.exe` is focused, with Smart `X` arming, `Esc`/RMB disarm, chat-typing guard, `Ctrl+Shift+X` pause hotkey, and checkable tray menu item.
  - **`GCUSERSETTINGSDATA.MXML` & `TKGAMESETTINGS.MXML` Managers:** Tree-preserving comfort/UI/build-limits editor (`AllowWhiteScreenTransitions`, `InstantUIInputs`, `BaseComplexityLimitsEnabled`, etc.) and safe `KeyMapping` unlocker.
- **Community Curated Packs & Shareable `.owlnms.json` OwlPacks (`community_packs.py`):** Live-verified Nexus mod bundles and portable JSON export/import with preview dialog.
- **Crash Guard & Mod Scanner Upgrades:** Recognizes `mod.toml` & `pymhf.toml` mods cleanly, reports `nozavolochenInstalled` / `nozavolochenLogTail` without quarantining `xinput9_1_0.dll`, and parses fault modules from `NMS_crash_*.dmp` filenames.

## v1.0.1 — Cross-Platform Path Detection Fix

- Fixed `detect_edition_for_path()` so Windows drive paths are classified as `steam` even when evaluated on Linux.

## v1.0.0 — Initial Public Release

- Modern No Man's Sky 5.50+ (`GAMEDATA/MODS/` & `GCMODSETTINGS.MXML`) mod manager with conflict detection and legacy `PCBANKS/MODS` + `DISABLEMODS.TXT` migration.
- Safe archive installer (`.zip`, `.7z`, `.rar`, `.pak`) with zip-slip/symlink/bomb guards, ReShade routing, AMUMSS `.lua` detection, and atomic backups.
- Nexus Mods GraphQL v2 + REST v1 browser & Collections for `nomanssky` (gameId `1634`).
- `TKGRAPHICSSETTINGS.MXML` Studio with 5 presets, auto CPU thread tuning, unified diff preview, raw XML editor, Read-Only toggle, and automatic backups.
- Save Backup & Restore manager (Steam, GOG, Xbox/Game Pass, Linux Proton).
- Purpose-built **Vulkan Crash Guard** (`OwlNoManSky.VulkanCrashGuard.ps1` + async bridge + NDJSON `WatchStream`).
- Windows Hardware Optimizer & Linux/Steam Deck Optimizer (AppID `275850`), shader cache cleaner (Vulkan/NVIDIA/AMD/DirectX), RAM cleaner.
- Photo Mode & Steam F12 screenshot gallery with cached thumbnails.
- Companion Tools manager (`MBINCompiler`, `AMUMSS`, `NomNom Save Editor`, `RTX Mobile 210 MHz Fix`, `NVIDIA Profile Inspector`).
- EN/PL localization, 5 themes, system tray with checkable `"Run on startup"`, Windows `"Always run as Administrator"` prompt, and opt-in GitHub Releases update checker.
