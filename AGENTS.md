---
description: "OwlNoManSky invariants: NMS 5.5+/v9 MXML schema, shipped vulkan-1.dll protection, verified IDs/repos, and cross-platform CI rules."
---
# OwlNoManSky Repository Invariants

## 1. No Man's Sky Modding & File Invariants (5.50+ / v9)
- **Mod folder & config:** Active mods live in `GAMEDATA/MODS/` (unpacked folders or `.pak`) controlled by `Binaries/SETTINGS/GCMODSETTINGS.MXML` (`DisableAllMods`, `ModPriority`, `Enabled`). Treat `GAMEDATA/PCBANKS/MODS/` and `DISABLEMODS.TXT` as legacy/deprecated.
- **`TKGRAPHICSSETTINGS.MXML` v9 is nested:** Quality settings live under `<Property name="GraphicsDetail" value="TkGraphicsDetailPreset">` and nested `TkGraphicsDetailTypes` blocks (`GraphicDetail` child property), e.g., `GraphicsDetail.TextureQuality.GraphicDetail`. Never flatten these to top-level keys; preserve unknown siblings and `MaxGraphicDetail`.
- **Never quarantine `Binaries/vulkan-1.dll`:** That file is No Man's Sky's shipped Vulkan Loader (`1.4.307.Dev Build`). Crash Guard and `archive_extract.py` must only target competing proxies (`dxgi.dll`, `d3d11.dll`, `d3d12.dll`, `reshade64.dll`, `reshade.ini`).

## 2. Verified IDs & Companion Tool Sources
- Steam AppID: `275850` | GOG Product ID: `1446213994` | Nexus Mods: `nomanssky` (`gameId=1634`).
- Live GitHub Releases tools: `monkeyman192/MBINCompiler` (direct binaries), `HolterPhylo/AMUMSS` (`UPDATE.-.*.FULL.7z`), `zencq/NomNom` (`NomNom-win-x64-stable-Portable.zip`), `SimphiweGithub/Nvidia-RTX-Mobile-210MHz-Fix`, `Orbmu2k/nvidiaProfileInspector`.
- `goatfungus/NMSSaveEditor` ships **0** GitHub Releases (repo master branch only)—keep it as a reference link, not a Releases updater target.

## 3. Cross-Platform CI & Hygiene
- `detect_edition_for_path()` must treat Windows drive paths (`X:\...`) as `"steam"`, never `"linux_proton"`, even when executed on `ubuntu-latest`.
- Keep `.gitattributes` enforcing `eol=lf` on `*.sh`, and never place `/home/<user>` or `/Users/<user>` literals inside tests or scripts (triggers `ci.yml` hygiene scan).
- Never overwrite or touch `OwlManager76`; keep `OwlNoManSky` standalone using GitHub Releases (`arquxx/OwlNoManSky`) for updates.

## 4. Runtime Hooks, Loose `.EXML` Overrides & User Settings (v1.1.0+)
- **Protect Nozavolochen host DLL (`Binaries/xinput9_1_0.dll`):** When Nozavolochen Framework is installed, keep `xinput9_1_0.dll` out of Crash Guard's rogue proxy quarantine list.
- **Loose `.EXML` overrides use leading `c` prefix:** Files generated into `GAMEDATA/MODS/<ModFolder>/*.EXML` MUST use `<Data template="cGc...">` (matching `MBINCompiler` `NMSTemplate.cs`), whereas `Binaries/SETTINGS/*.MXML` use `.MXML` without leading `c`.
- **`GCUSERSETTINGSDATA.MXML` quirks:** Preserve exact Hello Games key spelling (`CamerShakeStrength`) and ALWAYS clone the existing XML tree so nested lists (`SeenSubstances`, `UnlockedTitles`, `BlockList`, `GyroSettings`) remain untouched.
- **Quick-Menu Input Bridge:** Keep `QuickMenuInputBridge` strictly scoped to `NMS.exe` foreground focus with zero DLL injection and clean `.stop()` on window close.
