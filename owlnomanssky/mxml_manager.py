"""No Man's Sky MXML configuration engine (TKGRAPHICSSETTINGS.MXML & GCMODSETTINGS.MXML).

Supports modern NMS 5.x/6.x nested `<Property name="GraphicsDetail" value="TkGraphicsDetailPreset">`
and `TkGraphicsDetailTypes` (`GraphicDetail` child property) via dot-separated schema keys
(e.g. `GraphicsDetail.TextureQuality.GraphicDetail`), preserving full original XML structure.
"""

from __future__ import annotations

import datetime as _dt
import difflib
import json
import os
import shutil
import stat
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

from .game_guard import ensure_game_closed
from .i18n import tr
from .logger import emit
from .paths import get_mxml_backups_dir
from .text_encoding import decode_text


class MxmlError(RuntimeError):
    """Raised when an MXML file cannot be parsed or safely updated."""


QUALITY_LEVELS = ("Low", "Medium", "Standard", "Enhanced", "High", "Ultra")
VSYNC_OPTIONS = ("Off", "On", "Adaptive")
AA_OPTIONS = ("None", "FXAA", "TAA", "TAA_Low", "DLSS", "FFXSR2", "XeSS")
DLSS_QUALITY_OPTIONS = ("UltraQuality", "MaxQuality", "Quality", "Balanced", "Performance", "UltraPerformance")
DLSS_FG_OPTIONS = ("Off", "On", "Auto")
REFLEX_OPTIONS = ("Off", "On", "OnWithBoost")
FSR_QUALITY_OPTIONS = ("NativeAA", "Quality", "Balanced", "Performance", "UltraPerformance")
AO_OPTIONS = ("Off", "GTAO_Low", "GTAO_Medium", "GTAO_High", "GTAO_Ultra", "HBAO")
HDR_OPTIONS = ("Off", "HDR400", "HDR600", "HDR1000")
TEXTURE_STREAMING_OPTIONS = ("Auto", "Off", "On")
ANISOTROPY_OPTIONS = ("1", "2", "4", "8", "16")


@dataclass(frozen=True)
class SettingMeta:
    key: str  # dot-path relative to <Data> (e.g. "Borderless" or "GraphicsDetail.TextureQuality.GraphicDetail")
    label: str
    category: str
    kind: str  # "bool" | "int" | "float" | "enum"
    description: str
    choices: tuple[str, ...] = ()
    minimum: float = 0
    maximum: float = 10000
    default: str = ""


GRAPHICS_SCHEMA: tuple[SettingMeta, ...] = (
    # Display
    SettingMeta("FullScreen", "Fullscreen", "Display", "bool", "Exclusive fullscreen mode (false recommended with Borderless).", default="false"),
    SettingMeta("Borderless", "Borderless Window", "Display", "bool", "Recommended for fast Alt-Tab and smooth Vulkan frame pacing.", default="true"),
    SettingMeta("ResolutionWidth", "Resolution Width", "Display", "int", "Horizontal pixel resolution.", minimum=640, maximum=15360, default="1920"),
    SettingMeta("ResolutionHeight", "Resolution Height", "Display", "int", "Vertical pixel resolution.", minimum=480, maximum=8640, default="1080"),
    SettingMeta("ResolutionScale", "Resolution Scale", "Display", "float", "Internal render scale (0.5 – 2.0).", minimum=0.5, maximum=2.0, default="1.000000"),
    SettingMeta("HDRMode", "HDR Mode", "Display", "enum", "High Dynamic Range output preset.", choices=HDR_OPTIONS, default="Off"),
    # Frame Pacing & Latency
    SettingMeta("VsyncEx", "V-Sync", "Frame Pacing", "enum", "Off reduces micro-stutter; pair with VRR/driver limiter.", choices=VSYNC_OPTIONS, default="Off"),
    SettingMeta("MaxframeRate", "Max Frame Rate", "Frame Pacing", "int", "Internal FPS cap (match monitor Hz or 0 uncapped).", minimum=0, maximum=500, default="144"),
    SettingMeta("GraphicsDetail.NVIDIAReflexLowLatency", "NVIDIA Reflex", "Frame Pacing", "enum", "Low-latency input mode on NVIDIA GPUs.", choices=REFLEX_OPTIONS, default="OnWithBoost"),
    SettingMeta("GraphicsDetail.DLSSFrameGeneration", "DLSS Frame Generation", "Frame Pacing", "enum", "Frame generation on supported RTX GPUs.", choices=DLSS_FG_OPTIONS, default="Off"),
    # CPU Threads & Streaming
    SettingMeta("NumHighThreads", "High-Priority CPU Threads", "CPU Threads", "int", "Main job scheduler threads. Tune to avoid planet-entry stutter.", minimum=1, maximum=128, default="8"),
    SettingMeta("NumLowThreads", "Low-Priority CPU Threads", "CPU Threads", "int", "Background streaming/terrain threads (often 2–4).", minimum=0, maximum=128, default="2"),
    SettingMeta("TextureStreamingVk", "Vulkan Texture Streaming", "CPU Threads", "enum", "Dynamic Vulkan texture streaming mode.", choices=TEXTURE_STREAMING_OPTIONS, default="Auto"),
    SettingMeta("UseTerrainTextureCache", "Terrain Texture Cache", "CPU Threads", "bool", "Experimental terrain texture caching.", default="false"),
    # Nested GraphicsDetail Quality Presets
    SettingMeta("GraphicsDetail.TextureQuality.GraphicDetail", "Texture Quality", "Quality", "enum", "Texture resolution (VRAM heavy).", choices=QUALITY_LEVELS, default="High"),
    SettingMeta("GraphicsDetail.ShadowQuality.GraphicDetail", "Shadow Quality", "Quality", "enum", "Shadow map resolution (high GPU cost).", choices=QUALITY_LEVELS, default="High"),
    SettingMeta("GraphicsDetail.ReflectionsQuality.GraphicDetail", "Reflections Quality", "Quality", "enum", "Reflection fidelity on water and stations.", choices=QUALITY_LEVELS, default="High"),
    SettingMeta("GraphicsDetail.VolumetricsQuality.GraphicDetail", "Volumetrics Quality", "Quality", "enum", "Clouds, atmosphere & fog quality.", choices=QUALITY_LEVELS, default="High"),
    SettingMeta("GraphicsDetail.PlanetQuality.GraphicDetail", "Planet Quality", "Quality", "enum", "Procedural flora/terrain draw density.", choices=QUALITY_LEVELS, default="High"),
    SettingMeta("GraphicsDetail.TerrainTessellation.GraphicDetail", "Terrain Tessellation", "Quality", "enum", "Geometric detail on planet surfaces.", choices=QUALITY_LEVELS, default="Medium"),
    SettingMeta("GraphicsDetail.WaterQuality.GraphicDetail", "Water Quality", "Quality", "enum", "Ocean simulation and wave detail.", choices=QUALITY_LEVELS, default="Medium"),
    SettingMeta("GraphicsDetail.BaseQuality.GraphicDetail", "Base Quality", "Quality", "enum", "Player base draw complexity & LOD.", choices=QUALITY_LEVELS, default="High"),
    SettingMeta("GraphicsDetail.PostProcessingEffects.GraphicDetail", "Post-Processing", "Quality", "enum", "Bloom, flares & screen effects.", choices=QUALITY_LEVELS, default="High"),
    SettingMeta("GraphicsDetail.AnimationQuality.GraphicDetail", "Animation Quality", "Quality", "enum", "Character & creature animation rate.", choices=QUALITY_LEVELS, default="High"),
    SettingMeta("GraphicsDetail.AmbientOcclusion", "Ambient Occlusion", "Quality", "enum", "Contact shadow quality.", choices=AO_OPTIONS, default="GTAO_Medium"),
    SettingMeta("GraphicsDetail.AnisotropyLevel", "Anisotropic Filtering", "Quality", "enum", "Texture sharpness at shallow angles (16x nearly free).", choices=ANISOTROPY_OPTIONS, default="16"),
    # Upscaling
    SettingMeta("GraphicsDetail.AntiAliasing", "Anti-Aliasing / Upscaler", "Upscaling", "enum", "Native AA or DLSS / FSR 2 / XeSS.", choices=AA_OPTIONS, default="TAA"),
    SettingMeta("GraphicsDetail.DLSSQuality", "DLSS Quality", "Upscaling", "enum", "Used when AntiAliasing is DLSS.", choices=DLSS_QUALITY_OPTIONS, default="Quality"),
    SettingMeta("GraphicsDetail.FFXSR2Quality", "FSR 2 Quality", "Upscaling", "enum", "Used when AntiAliasing is FFXSR2.", choices=FSR_QUALITY_OPTIONS, default="Balanced"),
    SettingMeta("GraphicsDetail.FFXSR4Quality", "FSR 4 Quality", "Upscaling", "enum", "Used on supported AMD RDNA4 GPUs.", choices=FSR_QUALITY_OPTIONS, default="Balanced"),
    SettingMeta("GraphicsDetail.XESSQuality", "XeSS Quality", "Upscaling", "enum", "Used when AntiAliasing is XeSS.", choices=FSR_QUALITY_OPTIONS, default="Balanced"),
    # Camera & Gameplay
    SettingMeta("FoVOnFoot", "FOV On Foot (3rd Person)", "Camera & Gameplay", "float", "Wider field of view while walking.", minimum=60.0, maximum=140.0, default="95.000000"),
    SettingMeta("FoVInShip", "FOV In Ship (3rd Person)", "Camera & Gameplay", "float", "Wider flight field of view.", minimum=60.0, maximum=140.0, default="90.000000"),
    SettingMeta("FoVOnFootFP", "FOV On Foot (1st Person)", "Camera & Gameplay", "float", "First-person walking FOV.", minimum=60.0, maximum=140.0, default="85.000000"),
    SettingMeta("FoVInShipFP", "FOV In Ship (1st Person)", "Camera & Gameplay", "float", "Cockpit FOV.", minimum=60.0, maximum=140.0, default="85.000000"),
    SettingMeta("MotionBlurStrength", "Motion Blur Strength", "Camera & Gameplay", "float", "0.0 disables blur completely.", minimum=0.0, maximum=1.0, default="0.000000"),
    SettingMeta("VignetteAndScanlines", "Vignette & Scanlines", "Camera & Gameplay", "bool", "Subtle visor edge darkening & CRT scanlines.", default="true"),
    SettingMeta("Brightness", "Brightness", "Camera & Gameplay", "int", "Display brightness (50 default in v9).", minimum=0, maximum=100, default="50"),
    SettingMeta("RemoveBaseBuildingRestrictions", "Remove Base Build Limits", "Camera & Gameplay", "bool", "Relax base complexity limits locally.", default="false"),
    SettingMeta("ShowRequirementsWarnings", "Show Requirement Warnings", "Camera & Gameplay", "bool", "Display startup hardware warning banners.", default="false"),
)

GRAPHICS_SCHEMA_BY_KEY: dict[str, SettingMeta] = {m.key: m for m in GRAPHICS_SCHEMA}


def recommend_cpu_threads(logical_cpus: int | None = None) -> tuple[int, int]:
    total = logical_cpus or os.cpu_count() or 4
    if total <= 4:
        return (max(1, total - 1), 1)
    if total <= 6:
        return (4, 2)
    if total <= 8:
        return (6, 2)
    if total <= 12:
        return (8, 3)
    if total <= 16:
        return (10, 4)
    return (min(16, max(12, total // 2)), 4)


def _format_xml(root: ET.Element) -> str:
    ET.indent(root, space="\t")
    body = ET.tostring(root, encoding="unicode")
    return '<?xml version="1.0" encoding="utf-8"?>\n' + body + "\n"


def read_mxml_text(path: Path) -> str:
    if not path.is_file():
        raise FileNotFoundError(str(path))
    text, _ = decode_text(path.read_bytes())
    return text


def parse_mxml_root(text: str, source_name: str = "MXML") -> ET.Element:
    try:
        return ET.fromstring(text.lstrip("\ufeff").strip())
    except ET.ParseError as exc:
        raise MxmlError(tr("Invalid XML in {name}: {exc}", name=source_name, exc=exc)) from exc


def validate_mxml_file(path: Path) -> tuple[bool, str]:
    if not path.is_file():
        return False, tr("File not found: {path}", path=path)
    try:
        root = parse_mxml_root(read_mxml_text(path), path.name)
        return True, root.attrib.get("template", root.tag)
    except Exception as exc:
        return False, str(exc)


def backup_mxml(path: Path, backup_dir: Path | None = None) -> Path | None:
    if not path.is_file():
        return None
    target_dir = backup_dir or get_mxml_backups_dir()
    target_dir.mkdir(parents=True, exist_ok=True)
    stamp = _dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    bak = target_dir / f"{path.stem}_{stamp}{path.suffix}"
    n = 2
    while bak.exists():
        bak = target_dir / f"{path.stem}_{stamp}_{n}{path.suffix}"
        n += 1
    shutil.copy2(path, bak)
    return bak


def _clear_readonly(path: Path) -> None:
    if not path.exists():
        return
    try:
        mode = path.stat().st_mode
        if not (mode & stat.S_IWRITE):
            os.chmod(path, mode | stat.S_IWRITE)
    except OSError:
        pass


def is_readonly(path: Path) -> bool:
    if not path.is_file():
        return False
    try:
        return not bool(path.stat().st_mode & stat.S_IWRITE)
    except OSError:
        return False


def set_readonly(path: Path, readonly: bool) -> None:
    if not path.is_file():
        raise FileNotFoundError(str(path))
    mode = path.stat().st_mode
    os.chmod(path, (mode & ~stat.S_IWRITE) if readonly else (mode | stat.S_IWRITE))


def atomic_write_text(path: Path, content: str, *, allow_readonly_override: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    was_ro = is_readonly(path)
    if was_ro and not allow_readonly_override:
        raise PermissionError(tr("{name} is set to Read-Only. Turn off Read-Only before saving.", name=path.name))
    if was_ro:
        _clear_readonly(path)
    tmp = path.with_name(f".{path.name}.owl_tmp")
    tmp.write_text(content, encoding="utf-8", newline="\n")
    os.replace(tmp, path)
    if was_ro:
        try:
            set_readonly(path, True)
        except OSError:
            pass


def _get_nested_prop(root: ET.Element, dot_key: str) -> str | None:
    cur = root
    for part in dot_key.split("."):
        nxt = next((c for c in cur if c.tag == "Property" and c.attrib.get("name") == part), None)
        if nxt is None:
            return None
        cur = nxt
    return cur.attrib.get("value")


def _set_nested_prop(root: ET.Element, dot_key: str, value: str) -> None:
    parts = dot_key.split(".")
    cur = root
    for idx, part in enumerate(parts):
        nxt = next((c for c in cur if c.tag == "Property" and c.attrib.get("name") == part), None)
        if nxt is None:
            attrs = {"name": part}
            if idx == len(parts) - 1:
                attrs["value"] = str(value)
            elif part == "GraphicsDetail":
                attrs["value"] = "TkGraphicsDetailPreset"
            elif parts[idx - 1] == "GraphicsDetail" and len(parts) - idx == 2:
                attrs["value"] = "TkGraphicsDetailTypes"
            nxt = ET.SubElement(cur, "Property", attrs)
        elif idx == len(parts) - 1:
            nxt.set("value", str(value))
        cur = nxt


def _flatten_props(node: ET.Element, prefix: str, out: dict[str, str]) -> None:
    for child in node:
        if child.tag != "Property" or "name" not in child.attrib:
            continue
        key = f"{prefix}.{child.attrib['name']}" if prefix else child.attrib["name"]
        if len(child) > 0:
            _flatten_props(child, key, out)
        elif "value" in child.attrib:
            out[key] = child.attrib["value"]


def read_graphics_properties(path: Path) -> tuple[dict[str, str], ET.Element]:
    """Read both flat and nested MXML properties using dot-separated keys."""
    root = parse_mxml_root(read_mxml_text(path), path.name)
    props: dict[str, str] = {}
    _flatten_props(root, "", props)
    return props, root


def build_updated_graphics_xml(root: ET.Element, updates: dict[str, str]) -> str:
    clone = ET.fromstring(ET.tostring(root, encoding="unicode"))
    for key, val in updates.items():
        _set_nested_prop(clone, key, str(val))
    return _format_xml(clone)


def write_graphics_properties(
    path: Path,
    updates: dict[str, str],
    *,
    allow_readonly_override: bool = False,
) -> Path | None:
    ensure_game_closed(tr("Save TKGRAPHICSSETTINGS.MXML"))
    if path.is_file():
        _, root = read_graphics_properties(path)
        bak = backup_mxml(path)
    else:
        root = ET.Element("Data", {"template": "TkGraphicsSettings"})
        bak = None
    content = build_updated_graphics_xml(root, updates)
    atomic_write_text(path, content, allow_readonly_override=allow_readonly_override)
    emit("OK", f"Saved {path.name} ({len(updates)} setting(s) updated)")
    return bak


def unified_diff_text(before: str, after: str, name: str = "TKGRAPHICSSETTINGS.MXML") -> str:
    lines = difflib.unified_diff(
        before.splitlines(),
        after.splitlines(),
        fromfile=f"{name} (current)",
        tofile=f"{name} (proposed)",
        lineterm="",
    )
    return "\n".join(lines)


def list_mxml_backups(backup_dir: Path | None = None) -> list[Path]:
    target = backup_dir or get_mxml_backups_dir()
    if not target.is_dir():
        return []
    return sorted((p for p in target.glob("*.MXML") if p.is_file()), key=lambda p: p.stat().st_mtime, reverse=True)


def load_preset_files(presets_dir: Path) -> list[dict]:
    if not presets_dir.is_dir():
        return []
    out: list[dict] = []
    for p in sorted(presets_dir.glob("*.json")):
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(data, dict) and isinstance(data.get("values"), dict):
                data["_file"] = str(p)
                out.append(data)
        except (OSError, json.JSONDecodeError):
            continue
    return out


# ── GCMODSETTINGS.MXML (NMS 5.50+ Worlds Part II mod manager config) ────────


@dataclass
class ModSettingEntry:
    name: str
    author: str = ""
    enabled: bool = True
    priority: int = 0
    raw_elem: ET.Element | None = None


@dataclass
class ModSettingsDoc:
    disable_all_mods: bool = False
    entries: list[ModSettingEntry] = field(default_factory=list)
    root: ET.Element | None = None


def default_mod_settings_xml() -> str:
    root = ET.Element("Data", {"template": "GcModSettings"})
    ET.SubElement(root, "Property", {"name": "DisableAllMods", "value": "false"})
    ET.SubElement(root, "Property", {"name": "Data"})
    return _format_xml(root)


def read_mod_settings(path: Path) -> ModSettingsDoc:
    if not path.is_file():
        return ModSettingsDoc(disable_all_mods=False, entries=[], root=parse_mxml_root(default_mod_settings_xml()))
    root = parse_mxml_root(read_mxml_text(path), path.name)
    disable_all = False
    entries: list[ModSettingEntry] = []
    for child in root:
        if child.tag != "Property":
            continue
        pname = child.attrib.get("name", "")
        if pname == "DisableAllMods":
            disable_all = child.attrib.get("value", "false").lower() == "true"
        elif pname == "Data":
            for idx, item in enumerate(child):
                name_val = ""
                author_val = ""
                enabled_val = True
                priority_val = idx
                for prop in item:
                    if prop.tag != "Property":
                        continue
                    k = prop.attrib.get("name", "")
                    v = prop.attrib.get("value", "")
                    if k in ("Name", "ModName"):
                        name_val = v
                    elif k == "Author":
                        author_val = v
                    elif k == "Enabled":
                        enabled_val = v.lower() == "true"
                    elif k in ("Priority", "ModPriority"):
                        try:
                            priority_val = int(v)
                        except ValueError:
                            priority_val = idx
                if name_val:
                    entries.append(
                        ModSettingEntry(name=name_val, author=author_val, enabled=enabled_val, priority=priority_val, raw_elem=item)
                    )
    entries.sort(key=lambda e: (e.priority, e.name.lower()))
    return ModSettingsDoc(disable_all_mods=disable_all, entries=entries, root=root)


def write_mod_settings(path: Path, doc: ModSettingsDoc) -> Path | None:
    ensure_game_closed(tr("Save GCMODSETTINGS.MXML"))
    bak = backup_mxml(path) if path.is_file() else None
    root = ET.Element("Data", {"template": "GcModSettings"})
    ET.SubElement(root, "Property", {"name": "DisableAllMods", "value": "true" if doc.disable_all_mods else "false"})
    data_node = ET.SubElement(root, "Property", {"name": "Data"})
    for idx, entry in enumerate(doc.entries):
        item = ET.SubElement(data_node, "Property", {"name": "Data", "value": "GcModSettingsInfo", "_index": str(idx)})
        ET.SubElement(item, "Property", {"name": "Name", "value": entry.name})
        ET.SubElement(item, "Property", {"name": "Author", "value": entry.author})
        ET.SubElement(item, "Property", {"name": "ID", "value": "0"})
        ET.SubElement(item, "Property", {"name": "AuthorID", "value": "0"})
        ET.SubElement(item, "Property", {"name": "LastUpdated", "value": "0"})
        ET.SubElement(item, "Property", {"name": "ModPriority", "value": str(idx)})
        ET.SubElement(item, "Property", {"name": "Enabled", "value": "true" if entry.enabled else "false"})
    atomic_write_text(path, _format_xml(root), allow_readonly_override=False)
    emit("OK", f"Saved {path.name} (DisableAllMods={doc.disable_all_mods}, mods={len(doc.entries)})")
    return bak


# ── GCUSERSETTINGSDATA.MXML (UI, Quick-Menu, Comfort & Build Limits) ────────

USER_SETTINGS_SCHEMA: tuple[SettingMeta, ...] = (
    SettingMeta("InstantUIInputs", "Instant UI Inputs", "UI & Responsiveness", "bool", "Eliminates hold-to-confirm circle delay on supported menus and interactions.", default="false"),
    SettingMeta("InstantUIDelete", "Instant UI Delete", "UI & Responsiveness", "bool", "Instant discard/delete confirmation without a long hold.", default="true"),
    SettingMeta("AllowWhiteScreenTransitions", "White Screen Transitions", "UI & Responsiveness", "bool", "Set false to disable blinding white flash transitions during boot, warps, and awakening.", default="true"),
    SettingMeta("CursorSensitivityMode1", "Menu Cursor Speed", "UI & Responsiveness", "int", "Frontend menu cursor speed (higher feels snappier).", minimum=1, maximum=100, default="15"),
    SettingMeta("MouseSpringSmoothing", "Mouse Spring Smoothing", "UI & Responsiveness", "int", "Menu/look smoothing (0 = raw direct input).", minimum=0, maximum=100, default="10"),
    SettingMeta("QuickMenuBuildMenuSwap", "Swap Quick / Build Menu", "UI & Responsiveness", "bool", "Swap Quick Menu and Build Menu trigger behavior.", default="false"),
    SettingMeta("BaseComplexityLimitsEnabled", "Base Complexity Limits", "Build Menu", "bool", "Set false to remove local base-building complexity limits.", default="true"),
    SettingMeta("BaseBuildingShowOptionsFromVision", "Build Options From Vision", "Build Menu", "bool", "Target build parts directly from look direction while building.", default="true"),
    SettingMeta("HUDMinimal", "Minimal Visor HUD", "HUD & Comfort", "bool", "Clean minimal visor HUD.", default="false"),
    SettingMeta("HUDZoom", "HUD Zoom (%)", "HUD & Comfort", "float", "HUD scale percentage.", minimum=50.0, maximum=130.0, default="90.000000"),
    SettingMeta("FrontendZoom", "Menu / Inventory Zoom (%)", "HUD & Comfort", "float", "Menu and inventory UI zoom scale.", minimum=50.0, maximum=130.0, default="100.000000"),
    SettingMeta("HeadBob", "Head Bob", "HUD & Comfort", "bool", "First-person walking head bob.", default="true"),
    SettingMeta("CamerShakeStrength", "Camera Shake Strength", "HUD & Comfort", "int", "Screen shake intensity (NMS internal key spelling is CamerShakeStrength).", minimum=0, maximum=100, default="10"),
    SettingMeta("AutoScanDiscoveries", "Auto-Scan Discoveries", "Accessibility", "bool", "Automatically scan flora/fauna/minerals while aiming visor.", default="false"),
    SettingMeta("IncreaseMissionTextContrast", "High-Contrast Mission Text", "Accessibility", "bool", "Increase contrast of mission and tutorial prompts.", default="false"),
    SettingMeta("EnableModdingConsole", "Enable Modding Console", "Developer", "bool", "Enable NMS built-in modding console output.", default="false"),
)

USER_SETTINGS_SCHEMA_BY_KEY: dict[str, SettingMeta] = {m.key: m for m in USER_SETTINGS_SCHEMA}


def read_user_settings_properties(path: Path) -> tuple[dict[str, str], ET.Element]:
    """Read top-level scalar properties from GCUSERSETTINGSDATA.MXML while preserving full XML tree."""
    root = parse_mxml_root(read_mxml_text(path), path.name)
    props: dict[str, str] = {}
    for child in root:
        if child.tag == "Property" and len(child) == 0 and "name" in child.attrib and "value" in child.attrib:
            props[child.attrib["name"]] = child.attrib["value"]
    return props, root


def build_updated_user_settings_xml(root: ET.Element, updates: dict[str, str]) -> str:
    """Clone GCUSERSETTINGSDATA.MXML tree and update only targeted top-level scalar properties."""
    clone = ET.fromstring(ET.tostring(root, encoding="unicode"))
    for key, val in updates.items():
        if not key or "." in key:
            continue
        existing = next((c for c in clone if c.tag == "Property" and c.attrib.get("name") == key), None)
        if existing is not None:
            if len(existing) == 0:
                existing.set("value", str(val))
        else:
            ET.SubElement(clone, "Property", {"name": key, "value": str(val)})
    return _format_xml(clone)


def write_user_settings_properties(
    path: Path,
    updates: dict[str, str],
    *,
    allow_readonly_override: bool = False,
) -> Path | None:
    """Backup and safely update GCUSERSETTINGSDATA.MXML scalar properties without touching nested lists."""
    ensure_game_closed(tr("Save GCUSERSETTINGSDATA.MXML"))
    if path.is_file():
        _, root = read_user_settings_properties(path)
        bak = backup_mxml(path)
    else:
        root = ET.Element("Data", {"template": "GcUserSettingsData"})
        bak = None
    content = build_updated_user_settings_xml(root, updates)
    atomic_write_text(path, content, allow_readonly_override=allow_readonly_override)
    emit("OK", f"Saved {path.name} ({len(updates)} user setting(s) updated)")
    return bak


# ── TKGAMESETTINGS.MXML PC Keybinding Unlocker ──────────────────────────────

TK_INPUT_KEYS: dict[str, int] = {
    "Space": 0x20,
    "KeyC": 0x43,
    "KeyE": 0x45,
    "KeyF": 0x46,
    "KeyQ": 0x51,
    "KeyR": 0x52,
    "KeyX": 0x58,
    "KeyZ": 0x5A,
    "Escape": 0x100,
    "Enter": 0x101,
    "Tab": 0x116,
    "Mouse1": 0x127,
    "Mouse2": 0x128,
    "Mouse3": 0x129,
    "Mouse4": 0x12A,
    "Mouse5": 0x12B,
}

TK_INPUT_KEY_LABELS: dict[int, str] = {v: k for k, v in TK_INPUT_KEYS.items()}

KEYBIND_ACTIONS: tuple[tuple[str, str, str], ...] = (
    ("Quick_Action", "Quick Menu: Confirm / Action", "Primary confirm action inside the X Quick Menu."),
    ("Quick_Back", "Quick Menu: Back / Close", "Cancel or step back in the X Quick Menu."),
    ("Quick_Left", "Quick Menu: Previous Item", "Cycle left in the X Quick Menu."),
    ("Quick_Right", "Quick Menu: Next Item", "Cycle right in the X Quick Menu."),
    ("Fe_Select", "Frontend UI: Select", "Primary menu confirm action."),
    ("Fe_AltSelect", "Frontend UI: Alternate Select", "Secondary menu confirm action."),
    ("Fe_MsgSkip", "Frontend UI: Skip Message", "Skip dialog/message prompt."),
    ("Fe_Back", "Frontend UI: Back", "Step back in frontend menus."),
    ("Build_Place", "Build Menu: Place Part", "Place selected base part."),
)


def default_game_settings_xml() -> str:
    root = ET.Element("Data", {"template": "TkGameSettings"})
    ET.SubElement(root, "Property", {"name": "KeyMapping"})
    ET.SubElement(root, "Property", {"name": "KeyMapping2"})
    pad = ET.SubElement(root, "Property", {"name": "LastKnownPadType", "value": "TkPadEnum"})
    ET.SubElement(pad, "Property", {"name": "Pad", "value": "XBoxOne"})
    return _format_xml(root)


def read_keybindings(path: Path) -> dict[str, int]:
    """Read custom RemappedKey codes from TKGAMESETTINGS.MXML KeyMapping section."""
    if not path.is_file():
        return {}
    root = parse_mxml_root(read_mxml_text(path), path.name)
    km = next((c for c in root if c.tag == "Property" and c.attrib.get("name") == "KeyMapping"), None)
    if km is None:
        return {}
    out: dict[str, int] = {}
    for entry in km:
        if entry.tag != "Property":
            continue
        action = entry.attrib.get("name", "")
        if not action:
            continue
        rk = next((p for p in entry if p.tag == "Property" and p.attrib.get("name") == "RemappedKey"), None)
        if rk is not None:
            try:
                out[action] = int(rk.attrib.get("value", "0"))
            except ValueError:
                continue
    return out


def build_updated_keybindings_xml(root: ET.Element, bindings: dict[str, int | None]) -> str:
    """Clone TkGameSettings XML and safely update/remove KeyMapping entries without corrupting KeyMapping2."""
    clone = ET.fromstring(ET.tostring(root, encoding="unicode"))
    km = next((c for c in clone if c.tag == "Property" and c.attrib.get("name") == "KeyMapping"), None)
    if km is None:
        km = ET.Element("Property", {"name": "KeyMapping"})
        clone.insert(0, km)

    for action, code in bindings.items():
        if not action:
            continue
        existing = next((c for c in km if c.tag == "Property" and c.attrib.get("name") == action), None)
        if code is None:
            if existing is not None:
                km.remove(existing)
            continue
        if existing is None:
            existing = ET.SubElement(km, "Property", {"name": action, "value": "GcInputActionMapping"})
        else:
            existing.set("value", existing.attrib.get("value") or "GcInputActionMapping")
        rk = next((p for p in existing if p.tag == "Property" and p.attrib.get("name") == "RemappedKey"), None)
        if rk is None:
            rk = ET.SubElement(existing, "Property", {"name": "RemappedKey", "value": str(int(code))})
        else:
            rk.set("value", str(int(code)))
        rp = next((p for p in existing if p.tag == "Property" and p.attrib.get("name") == "RemappedPad"), None)
        if rp is None:
            ET.SubElement(existing, "Property", {"name": "RemappedPad", "value": "0"})
    return _format_xml(clone)


def write_keybindings(path: Path, bindings: dict[str, int | None]) -> Path | None:
    """Backup and safely write RemappedKey overrides into TKGAMESETTINGS.MXML."""
    ensure_game_closed(tr("Save TKGAMESETTINGS.MXML"))
    if path.is_file():
        root = parse_mxml_root(read_mxml_text(path), path.name)
        bak = backup_mxml(path)
    else:
        root = parse_mxml_root(default_game_settings_xml(), path.name)
        bak = None
    content = build_updated_keybindings_xml(root, bindings)
    atomic_write_text(path, content, allow_readonly_override=False)
    emit("OK", f"Saved {path.name} ({len(bindings)} keybinding override(s))")
    return bak
