"""Verified community mod packs and portable .owlnms.json OwlPack import/export."""

from __future__ import annotations

import datetime as _dt
import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

OWLPACK_SCHEMA_VERSION = "1.0.0"


@dataclass(frozen=True)
class CuratedModEntry:
    mod_id: int
    name: str
    author: str
    summary: str
    kind: str = "nexus"  # "nexus" | "hook"

    @property
    def nexus_url(self) -> str:
        return f"https://www.nexusmods.com/nomanssky/mods/{self.mod_id}"


@dataclass(frozen=True)
class CommunityPack:
    pack_id: str
    title: str
    tagline: str
    icon: str
    mods: tuple[CuratedModEntry, ...]


# Every mod_id below was live-verified against Nexus Mods `nomanssky` GraphQL API.
COMMUNITY_PACKS: tuple[CommunityPack, ...] = (
    CommunityPack(
        pack_id="startup_skip_grind",
        title="Startup & Skip-Grind Essentials",
        tagline="Kill logos, mod warning popups, update notes, warp waits, and nag messages.",
        icon="rocket",
        mods=(
            CuratedModEntry(4700, "Nozavolochen Framework", "SavageCore", "Shared xinput9_1_0.dll host for spec-driven runtime hook mods.", "hook"),
            CuratedModEntry(4706, "Intro Skip", "SavageCore", "Skips Hello Games startup logo splash.", "hook"),
            CuratedModEntry(4707, "Mod Warning Skip", "SavageCore", "Auto-dismisses the 'mods detected' warning dialog.", "hook"),
            CuratedModEntry(4721, "Update Notes Skip", "SavageCore", "Skips the auto-opening update notes page on launch.", "hook"),
            CuratedModEntry(4741, "Nearby Warp Countdown Skip", "SavageCore", "Removes the 10s Initiating Warp countdown.", "hook"),
            CuratedModEntry(2935, "Delay Tutorial Messages", "gh0stwizard", "Delays intrusive chart & tutorial HUD notifications up to 2 hours."),
        ),
    ),
    CommunityPack(
        pack_id="ui_quickmenu_pack",
        title="UI, Quick-Menu & Instant Actions",
        tagline="Make every menu, dialog, inventory popup, and quick-menu icon feel crisp.",
        icon="qol",
        mods=(
            CuratedModEntry(1081, "Fast Actions 7.1", "Lo2k", "Faster or instant clicks and key-pressed actions across menus."),
            CuratedModEntry(1766, "Fast Text View", "AndiPro66", "Near-instant NPC dialog and communication text display."),
            CuratedModEntry(4697, "Bigger Item Grids and Smaller Inventory Slots", "SavageCore", "See more items on screen in inventory and transfer popups.", "hook"),
            CuratedModEntry(1198, "Exosolar's and Babs' Quick Scan with Range Boost", "Exosolar & Babscoole", "Faster scan speed, recharge, and wider visor range."),
            CuratedModEntry(3799, "OLED THEME (dark mode UI)", "dgtlSLUSH", "Pitch-black dark mode UI and transparent menus."),
            CuratedModEntry(2220, "Quick-menu Icons Replacement", "lMonk", "Unified crisp white icons for the Quick Menu."),
        ),
    ),
    CommunityPack(
        pack_id="builder_menu_pack",
        title="Base Building & Build Menu Overhaul",
        tagline="Cleaner categories, looser snapping, and huge expansion of buildable parts.",
        icon="build",
        mods=(
            CuratedModEntry(1096, "Exosolar's and Babs' Beyond Base Building", "Exosolar & Babscoole", "Extreme freedom and flexibility for vanilla base-building parts."),
            CuratedModEntry(2197, "BuildFrame RecTUM", "WinderTP & Babscoole", "Recategorizes and condenses vanilla Build Menu groups."),
            CuratedModEntry(2318, "Easy Build 1.8", "Lo2k", "Reduces minimum snapping distance for tighter layouts."),
            CuratedModEntry(367, "Eucli-ea", "WinderTP & Kibbles", "Over 1000 extra decorative & structural base objects."),
            CuratedModEntry(1214, "Ultra Base Building", "Mjjstral & Babscoole", "Unlocks hundreds of additional buildable decoration items."),
        ),
    ),
    CommunityPack(
        pack_id="exploration_perf_pack",
        title="Exploration, Clouds & Performance",
        tagline="Cleaner visuals, better LOD draw distance, and less repetitive grinding.",
        icon="nexus",
        mods=(
            CuratedModEntry(1316, "Fine LOD", "Prof Orazio Alfagiani", "Fixes ground textures, faster spawn, farther LOD transitions."),
            CuratedModEntry(1083, "No Whipped Cream Clouds 2.4", "Lo2k", "More natural atmospheric clouds across planets."),
            CuratedModEntry(50, "Reduced Launch Cost 4.1", "Lex & Lo2k", "Lower starship launch thruster fuel cost (0%, 5%, or 10%)."),
            CuratedModEntry(1460, "Better Rewards", "MrTrack", "Boosted currency, faster word learning, better resource yields."),
            CuratedModEntry(2062, "Consumerism", "WinderTP", "Unlocks Expedition, Twitch, and Community rewards in Quicksilver shop."),
        ),
    ),
)


@dataclass
class OwlPackBundle:
    schema_version: str = OWLPACK_SCHEMA_VERSION
    name: str = "My OwlNoManSky Setup"
    author: str = "Community Explorer"
    description: str = ""
    created_at: str = ""
    theme: str = "atlas"
    graphics_overrides: dict[str, str] = field(default_factory=dict)
    user_settings_overrides: dict[str, str] = field(default_factory=dict)
    keybindings: dict[str, int] = field(default_factory=dict)
    enabled_qol_packs: list[str] = field(default_factory=list)
    recommended_mods: list[dict[str, Any]] = field(default_factory=list)


def export_owlpack(
    dest_path: Path,
    *,
    name: str,
    author: str = "Explorer",
    description: str = "",
    theme: str = "atlas",
    graphics_overrides: dict[str, str] | None = None,
    user_settings_overrides: dict[str, str] | None = None,
    keybindings: dict[str, int] | None = None,
    enabled_qol_packs: list[str] | None = None,
    recommended_mods: list[dict[str, Any]] | None = None,
) -> Path:
    bundle = OwlPackBundle(
        name=name.strip() or "OwlNoManSky Pack",
        author=author.strip() or "Explorer",
        description=description.strip(),
        created_at=_dt.datetime.now().isoformat(timespec="seconds"),
        theme=theme or "atlas",
        graphics_overrides=dict(graphics_overrides or {}),
        user_settings_overrides=dict(user_settings_overrides or {}),
        keybindings={str(k): int(v) for k, v in (keybindings or {}).items()},
        enabled_qol_packs=list(enabled_qol_packs or []),
        recommended_mods=list(recommended_mods or []),
    )
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    dest_path.write_text(json.dumps(asdict(bundle), indent=2, ensure_ascii=False), encoding="utf-8")
    return dest_path


def import_owlpack(pack_path: Path) -> OwlPackBundle:
    raw = json.loads(pack_path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("Invalid OwlPack file: expected JSON object.")
    schema = str(raw.get("schema_version") or "")
    if schema and schema != OWLPACK_SCHEMA_VERSION:
        raise ValueError(f"Unsupported OwlPack schema version: {schema}")
    return OwlPackBundle(
        schema_version=schema or OWLPACK_SCHEMA_VERSION,
        name=str(raw.get("name") or pack_path.stem),
        author=str(raw.get("author") or "Unknown"),
        description=str(raw.get("description") or ""),
        created_at=str(raw.get("created_at") or ""),
        theme=str(raw.get("theme") or "atlas"),
        graphics_overrides={str(k): str(v) for k, v in (raw.get("graphics_overrides") or {}).items()},
        user_settings_overrides={str(k): str(v) for k, v in (raw.get("user_settings_overrides") or {}).items()},
        keybindings={str(k): int(v) for k, v in (raw.get("keybindings") or {}).items() if isinstance(v, int)},
        enabled_qol_packs=[str(x) for x in (raw.get("enabled_qol_packs") or []) if isinstance(x, str)],
        recommended_mods=[m for m in (raw.get("recommended_mods") or []) if isinstance(m, dict)],
    )


def summarize_owlpack(bundle: OwlPackBundle) -> str:
    lines = [
        f"Pack: {bundle.name} (by {bundle.author})",
        f"Theme: {bundle.theme}",
        f"Graphics overrides: {len(bundle.graphics_overrides)}",
        f"User settings overrides: {len(bundle.user_settings_overrides)}",
        f"Keybinding overrides: {len(bundle.keybindings)}",
        f"QoL .EXML packs: {', '.join(bundle.enabled_qol_packs) or '(none)'}",
        f"Recommended mods: {len(bundle.recommended_mods)}",
    ]
    if bundle.description:
        lines.insert(1, f"Notes: {bundle.description}")
    return "\n".join(lines)
