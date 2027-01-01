# Changelog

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
