# OwlNoManSky

**No Man's Sky Mod Manager, MXML Studio, Save Guard & Vulkan Suite** (Windows & Linux / Steam Deck).

Built with Python 3.12, PyQt6, and Pillow — zero telemetry, open source, local-first.

## Features

- **Modern Mod Manager (NMS 5.50+ Worlds Part II):**
  - Manages unpacked folder mods and `.pak` files inside `GAMEDATA/MODS/`.
  - Edits `Binaries/SETTINGS/GCMODSETTINGS.MXML` (`DisableAllMods`, per-mod enable/disable, priority reorder) with automatic backups.
  - Detects file-level conflicts between enabled unpacked mods.
  - Flags legacy `GAMEDATA/PCBANKS/MODS/*.pak` & obsolete `DISABLEMODS.TXT` with one-click safe migration.
  - Safe archive installer (`.zip`, `.7z`, `.rar`, `.pak`) with zip-slip, symlink, and bomb guards, ReShade/proxy routing to `Binaries/`, and AMUMSS `.lua` detection.
- **Nexus Mods Browser & Collections:**
  - Pure-stdlib GraphQL v2 + REST v1 client for `nomanssky` (gameId `1634`).
  - Browse, search, sort by endorsements/downloads/momentum, view collections, and install directly with a Premium API key.
- **Graphics & MXML Studio (`TKGRAPHICSSETTINGS.MXML`):**
  - Visual editor for display, frame pacing, DLSS/FSR 2/XeSS, FOV, shadows, reflections, and CPU threads.
  - **Auto-Tune CPU Threads** helper (`NumHighThreads` / `NumLowThreads`).
  - 5 built-in presets (Balanced Quality, High FPS / Low Stutter, Ultra Visuals & Wide FOV, Steam Deck 45 FPS, Safe Defaults) with unified diff preview before every write.
  - Optional Read-Only toggle and raw MXML editor with automatic backups.
- **Save Backups & Safe Restore:**
  - Auto-discovers Steam, GOG, Xbox/Game Pass (`wgs`), and Linux Proton saves.
  - One-click timestamped ZIP backup and safe restore (creates a pre-restore safety backup first).
- **Vulkan Crash Guard (`OwlNoManSky.VulkanCrashGuard.ps1`):**
  - Scans `NMS.exe` Event ID `1000`/`1001`, GPU TDR `4101`, `%TEMP%\NMS_crash_*.dmp`, and `Binaries\FullLog.txt` (`dzn_device.c` / Dozen conflict, `VK_ERROR_OUT_OF_DEVICE_MEMORY`, `VK_ERROR_DEVICE_LOST`).
  - Detects conflicting overlays (RTSS, Afterburner, Discord, Overwolf, Medal, AMD) and `Binaries/` proxy DLLs.
  - Always runs dry-run preview before every mutation: close overlays, quarantine proxies, **Bisect Half / 0-Mod Baseline**, reset corrupt XML, WER LocalDumps, and live `WatchStream`.
- **Windows & Linux / Steam Deck Optimizers:**
  - Windows hardware audit (BIOS age, XMP, ReBAR, drivers, temps, disk >80%), RAM cleaner, and Vulkan/NVIDIA/AMD/DirectX shader cache purge.
  - Linux/Steam Deck optimizer for AppID `275850` (Proton, `gamescope`, `gamemoderun`, `mangohud`, read-only sysctl recommendations — never auto-runs `sudo`).
- **Photo Mode Gallery:** Scans `Pictures/No Man's Sky` + Steam F12 screenshots with cached thumbnails.
- **Companion Modding Tools:** SHA-256 verified GitHub Releases installer for **MBINCompiler**, **AMUMSS**, **NomNom Save Editor**, **RTX Mobile 210 MHz Fix**, and **NVIDIA Profile Inspector**.
- **EN / PL Interface, 5 Themes, System Tray (`Run on startup`), & Opt-in GitHub Update Checker.**

## Quick Start

### From Source
```bash
git clone https://github.com/arquxx/OwlNoManSky.git
cd OwlNoManSky
pip install -r requirements.txt
python main.py
```

- **Windows:** double-click `launch_owlnomanssky.bat` (creates `.venv` automatically).
- **Linux / Steam Deck:** run `./launch_linux.sh` (or install via the `.run` self-extracting installer from Releases).

## License

MIT — see [LICENSE](LICENSE).
