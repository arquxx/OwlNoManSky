"""Built-in reversible loose .EXML + AMUMSS .lua QoL mod pack builder for No Man's Sky 5.50+.

Format invariant verified against MBINCompiler (libMBIN NMSTemplate.cs):
- Loose overrides inside GAMEDATA/MODS/<ModFolder>/ use the `.EXML` extension.
- Root node uses `<Data template="cGc...">` (leading `c` prefix, direct `<Property>` children).
- Every generated pack also ships a matching AMUMSS `.lua` recipe under `meta/` for power users.
"""

from __future__ import annotations

import shutil
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

from .config import nms_mod_settings_mxml, nms_mods_dir
from .game_guard import ensure_game_closed
from .i18n import tr
from .logger import emit
from .mxml_manager import ModSettingEntry, read_mod_settings, write_mod_settings


@dataclass(frozen=True)
class ExmlPatchFile:
    rel_path: str  # e.g. "GCDEBUGOPTIONS.GLOBAL.EXML" or "GLOBALS/GCUIGLOBALS.GLOBAL.EXML"
    template: str  # e.g. "cGcDebugOptions" (leading `c` required by NMS/MBINCompiler)
    properties: dict[str, str]


@dataclass(frozen=True)
class QolPackSpec:
    pack_id: str
    folder_name: str
    title: str
    subtitle: str
    description: str
    fixes: tuple[str, ...]
    files: tuple[ExmlPatchFile, ...]
    recommended_user_settings: dict[str, str] = field(default_factory=dict)
    recommended_graphics_settings: dict[str, str] = field(default_factory=dict)


QOL_PACK_SPECS: tuple[QolPackSpec, ...] = (
    QolPackSpec(
        pack_id="fast_start",
        folder_name="_OwlNMS_FastStart_NoGrind",
        title="Fast Start & Awakening Relief",
        subtitle="Skips intros, speeds loading, trims UI timers (optional tutorial skip)",
        description="Replaces the slow startup flow with a fast boot straight into the menu and optionally skips the tedious Awakenings tutorial loop on new saves.",
        fixes=(
            "Skips logo splash and intro animations (GCDEBUGOPTIONS.GLOBAL.EXML)",
            "Enables FastLoad and trims UI startup timers",
            "Optional SkipTutorial flag for new games (toggle below)",
            "Recommended companion: AllowWhiteScreenTransitions=false (removes blinding white flash)",
        ),
        files=(
            ExmlPatchFile(
                rel_path="GCDEBUGOPTIONS.GLOBAL.EXML",
                template="cGcDebugOptions",
                properties={
                    "SkipIntro": "true",
                    "SkipLogos": "true",
                    "FastLoad": "true",
                    "SkipUITimers": "true",
                },
            ),
        ),
        recommended_user_settings={
            "AllowWhiteScreenTransitions": "false",
            "InstantUIInputs": "true",
        },
    ),
    QolPackSpec(
        pack_id="instant_ui",
        folder_name="_OwlNMS_InstantUI_QuickMenu",
        title="Instant UI, Fast Text & Snappy Quick Menu",
        subtitle="Near-zero hold delays, faster dialog text, no sticky menu cursor",
        description="Removes sluggish hold-to-confirm waits, speeds up alien/terminal text printouts, disables sticky cursor slowdown, and makes the X Quick Menu snappy.",
        fixes=(
            "FrontendConfirmTime reduced to 0.05s (nearly instant clicks/holds)",
            "QuickMenuCloseTime=0.05s, QuickMenuHoldNavTime=0.10s, AlwaysCloseQuickMenu=true",
            "CursorHoverSlowFactor=1.0 (eliminates magnetic cursor drag over buttons)",
            "TextPrintoutMultiplier=4.0 and SkipShopIntro=true",
        ),
        files=(
            ExmlPatchFile(
                rel_path="GCUIGLOBALS.GLOBAL.EXML",
                template="cGcUIGlobals",
                properties={
                    "FrontendConfirmTime": "0.050000",
                    "FrontendConfirmTimeFast": "0.050000",
                    "FrontendConfirmTimeSlow": "0.150000",
                    "FrontendConfirmTimeMouseMultiplier": "0.100000",
                    "QuickMenuCloseTime": "0.050000",
                    "QuickMenuHoldNavTime": "0.100000",
                    "AlwaysCloseQuickMenu": "true",
                    "TextPrintoutMultiplier": "4.000000",
                    "TextPrintoutMultiplierAlien": "4.000000",
                    "SkipShopIntro": "true",
                    "CursorHoverSlowFactor": "1.000000",
                },
            ),
        ),
        recommended_user_settings={
            "InstantUIInputs": "true",
            "InstantUIDelete": "true",
            "MouseSpringSmoothing": "0",
        },
    ),
    QolPackSpec(
        pack_id="architect_build",
        folder_name="_OwlNMS_ArchitectBuildMenu",
        title="Architect Build Menu & Placement Overhaul",
        subtitle="Instant build menu nav, 0 popup delay, wide range, fast scale/rotate",
        description="Transforms the PC base-building experience with instant build menu navigation, zoomed-out build camera, faster scaling/rotation, and relaxed placement limits.",
        fixes=(
            "BuildMenuItemNavAnimTime=0.04s and BaseBuildingPartsGridPopupDelay=0.0s",
            "2x faster grid scroll & free rotation speed, 1.75x scale speed",
            "UseZoomedOutBuildCamRadius=120m and BuildingPlacementMaxDistance=150m",
            "BuildingPlacementMaxConnectionLength=400m and PowerlineSnapDistance=4m",
        ),
        files=(
            ExmlPatchFile(
                rel_path="GCUIGLOBALS.GLOBAL.EXML",
                template="cGcUIGlobals",
                properties={
                    "BuildMenuItemNavAnimTime": "0.040000",
                    "BuildMenuItemNextNavAnimTime": "0.040000",
                    "BuildMenuItemNextNavAnimWait": "0.000000",
                    "BaseBuildingPartsGridPopupDelay": "0.000000",
                    "BaseBuildingUIAdjustTime": "0.050000",
                    "BaseBuildingPartsGridScrollSpeed": "2.000000",
                    "BaseBuildingScaleSpeed": "1.750000",
                    "BaseBuildingMaxFreeRotateSpeed": "2.000000",
                    "UseZoomedOutBuildCamRadius": "120.000000",
                },
            ),
            ExmlPatchFile(
                rel_path="GCBUILDINGGLOBALS.GLOBAL.EXML",
                template="cGcBuildingGlobals",
                properties={
                    "BuildingPlacementMaxDistance": "150.000000",
                    "BuildingPlacementMaxConnectionLength": "400.000000",
                    "BuildingPlacementDefaultMinDistance": "0.500000",
                    "PowerlineSnapDistance": "4.000000",
                    "AllowBuildingUsingIntermediates": "true",
                    "BaseBuildingTerrainEditBoundsOverride": "true",
                },
            ),
        ),
        recommended_user_settings={
            "BaseComplexityLimitsEnabled": "false",
        },
        recommended_graphics_settings={
            "RemoveBaseBuildingRestrictions": "true",
        },
    ),
)

QOL_PACKS_BY_ID: dict[str, QolPackSpec] = {p.pack_id: p for p in QOL_PACK_SPECS}


def render_partial_exml(template: str, properties: dict[str, str]) -> str:
    """Render a minimal NMS 5.50+ partial .EXML override file."""
    tmpl = template if template.startswith("c") else f"c{template}"
    root = ET.Element("Data", {"template": tmpl})
    for key, val in properties.items():
        ET.SubElement(root, "Property", {"name": key, "value": str(val)})
    ET.indent(root, space="\t")
    return '<?xml version="1.0" encoding="utf-8"?>\n' + ET.tostring(root, encoding="unicode") + "\n"


def render_amumss_lua(pack: QolPackSpec, extra_overrides: dict[str, dict[str, str]] | None = None) -> str:
    """Generate an AMUMSS-compatible Lua recipe mirroring a built-in QoL pack."""
    lines = [
        f'-- Auto-generated by OwlNoManSky QoL Studio: {pack.title}',
        'NMS_MOD_DEFINITION_CONTAINER = {',
        f'  ["MOD_FILENAME"] = "{pack.folder_name}.pak",',
        '  ["MOD_AUTHOR"] = "OwlNoManSky",',
        f'  ["MOD_DESCRIPTION"] = "{pack.subtitle}",',
        '  ["MODIFICATIONS"] = {',
        '    {',
        '      ["MBIN_CHANGE_TABLE"] = {',
    ]
    for ef in pack.files:
        props = dict(ef.properties)
        if extra_overrides and ef.rel_path in extra_overrides:
            props.update(extra_overrides[ef.rel_path])
        mbin_name = ef.rel_path.replace(".EXML", ".MBIN").replace(".exml", ".MBIN")
        lines.append('        {')
        lines.append(f'          ["MBIN_FILE_SOURCE"] = "{mbin_name}",')
        lines.append('          ["MXML_CHANGE_TABLE"] = {')
        lines.append('            {')
        lines.append('              ["VALUE_CHANGE_TABLE"] = {')
        for k, v in props.items():
            lines.append(f'                {{"{k}", "{v}"}},')
        lines.append('              }')
        lines.append('            }')
        lines.append('          }')
        lines.append('        },')
    lines.extend([
        '      }',
        '    }',
        '  }',
        '}',
        '',
    ])
    return "\n".join(lines)


def build_pack_preview_text(pack_id: str, *, skip_tutorial: bool = False) -> str:
    pack = QOL_PACKS_BY_ID[pack_id]
    parts: list[str] = [f"# Pack: {pack.folder_name} ({pack.title})"]
    for ef in pack.files:
        props = dict(ef.properties)
        if pack_id == "fast_start" and skip_tutorial and ef.rel_path == "GCDEBUGOPTIONS.GLOBAL.EXML":
            props["SkipTutorial"] = "true"
        parts.append(f"\n--- {pack.folder_name}/{ef.rel_path} ---")
        parts.append(render_partial_exml(ef.template, props).rstrip())
    return "\n".join(parts)


def is_qol_pack_installed(game_dir: Path | str, pack_id: str) -> bool:
    pack = QOL_PACKS_BY_ID[pack_id]
    return (nms_mods_dir(game_dir) / pack.folder_name).is_dir()


def installed_qol_packs(game_dir: Path | str) -> list[str]:
    if not game_dir:
        return []
    return [p.pack_id for p in QOL_PACK_SPECS if is_qol_pack_installed(game_dir, p.pack_id)]


def _register_pack_in_mod_settings(game_dir: Path, folder_name: str, *, present: bool) -> None:
    ms_path = nms_mod_settings_mxml(game_dir)
    if not ms_path.parent.is_dir():
        return
    doc = read_mod_settings(ms_path)
    existing = [e for e in doc.entries if e.name.lower() != folder_name.lower()]
    if present:
        existing.append(ModSettingEntry(name=folder_name, author="OwlNoManSky", enabled=True, priority=len(existing)))
    doc.entries = existing
    write_mod_settings(ms_path, doc)


def install_qol_pack(
    game_dir: Path,
    pack_id: str,
    *,
    skip_tutorial: bool = False,
) -> Path:
    """Write a reversible loose .EXML QoL pack + AMUMSS Lua recipe into GAMEDATA/MODS/."""
    pack = QOL_PACKS_BY_ID[pack_id]
    ensure_game_closed(tr("Install QoL pack {name}", name=pack.title))
    mods_dir = nms_mods_dir(game_dir)
    target = mods_dir / pack.folder_name
    target.mkdir(parents=True, exist_ok=True)
    extra_lua: dict[str, dict[str, str]] = {}

    for ef in pack.files:
        props = dict(ef.properties)
        if pack_id == "fast_start" and skip_tutorial and ef.rel_path == "GCDEBUGOPTIONS.GLOBAL.EXML":
            props["SkipTutorial"] = "true"
            extra_lua[ef.rel_path] = {"SkipTutorial": "true"}
        out_file = target / ef.rel_path
        out_file.parent.mkdir(parents=True, exist_ok=True)
        out_file.write_text(render_partial_exml(ef.template, props), encoding="utf-8", newline="\n")

    meta_dir = target / "meta"
    meta_dir.mkdir(parents=True, exist_ok=True)
    (meta_dir / f"_AMUMSS_{pack.pack_id}.lua").write_text(
        render_amumss_lua(pack, extra_lua or None), encoding="utf-8", newline="\n"
    )
    _register_pack_in_mod_settings(game_dir, pack.folder_name, present=True)
    emit("OK", f"Installed QoL pack: {target}")
    return target


def remove_qol_pack(game_dir: Path, pack_id: str) -> bool:
    """Cleanly remove a built-in OwlNoManSky QoL pack and unregister it from GCMODSETTINGS.MXML."""
    pack = QOL_PACKS_BY_ID[pack_id]
    ensure_game_closed(tr("Remove QoL pack {name}", name=pack.title))
    mods_root = nms_mods_dir(game_dir).resolve()
    target = (nms_mods_dir(game_dir) / pack.folder_name).resolve()
    if not target.is_relative_to(mods_root):
        raise RuntimeError(f"Unsafe path: {target}")
    removed = False
    if target.is_dir():
        shutil.rmtree(target)
        removed = True
        emit("OK", f"Removed QoL pack: {pack.folder_name}")
    _register_pack_in_mod_settings(game_dir, pack.folder_name, present=False)
    return removed
