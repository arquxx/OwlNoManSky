"""Plain-language welcoming experience preset guides for OwlNoManSky."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class PresetGuide:
    preset_id: str
    icon: str
    title: str
    tagline: str
    good_for: str
    fixes: tuple[str, ...]
    featured: bool = False
    enable_bridge: bool = False
    qol_packs: tuple[str, ...] = field(default_factory=tuple)


PRESET_GUIDES: dict[str, PresetGuide] = {
    "welcoming_fast_start": PresetGuide(
        preset_id="welcoming_fast_start",
        icon="rocket",
        title="Welcoming Fast-Start",
        tagline="One-click best starting setup for new and returning explorers.",
        good_for="Most PC players who want fast boots, no blinding flashes, and crisp FPS.",
        fixes=(
            "Removes blinding white-screen transitions & motion blur",
            "Turns on Instant UI Inputs (no slow hold-to-confirm circles)",
            "Applies Balanced High v9 Vulkan graphics + 16x Anisotropy",
            "Installs reversible Fast Start & Instant UI .EXML QoL packs",
        ),
        featured=True,
        qol_packs=("fast_start", "instant_ui"),
    ),
    "quick_menu_keyboard_pro": PresetGuide(
        preset_id="quick_menu_keyboard_pro",
        icon="qol",
        title="PC Keyboard & Quick-Menu Fix",
        tagline="Makes the X Quick Menu and PC UI respond instantly to keyboard.",
        good_for="Keyboard-first players tired of mandatory mouse clicks and sticky menus.",
        fixes=(
            "Enables NMS-scoped X Quick-Menu Enter/Space -> LMB Confirm Bridge",
            "Sets MouseSpringSmoothing=0 and faster frontend cursor speed",
            "Eliminates hold-to-confirm timers and slow dialog text",
            "Installs Instant UI & Snappy Quick Menu .EXML pack",
        ),
        featured=True,
        enable_bridge=True,
        qol_packs=("instant_ui",),
    ),
    "master_architect_builder": PresetGuide(
        preset_id="master_architect_builder",
        icon="build",
        title="Master Architect (Build Menu)",
        tagline="Removes build lag, pop-up delays, and restrictive placement limits.",
        good_for="Base builders who want fast snapping, zoomed-out camera, and big bases.",
        fixes=(
            "Sets RemoveBaseBuildingRestrictions=true & BaseComplexityLimitsEnabled=false",
            "Boosts BaseQuality to Ultra for crisp distant structures",
            "Zero popup delay, 2x scroll/rotate speed, 150m placement reach",
            "Installs reversible Architect Build Menu .EXML pack",
        ),
        qol_packs=("architect_build",),
    ),
    "high_fps": PresetGuide(
        preset_id="high_fps",
        icon="spark",
        title="High FPS & Low Stutter",
        tagline="Cuts heavy GPU effects and tunes CPU threads for smooth planet entry.",
        good_for="Older GPUs, laptops, or high-refresh monitors chasing rock-solid frame pacing.",
        fixes=(
            "Auto-tunes NumHighThreads / NumLowThreads for your CPU core count",
            "Disables V-Sync, motion blur, and blinding white transitions",
            "Balances shadows/volumetrics while keeping textures sharp",
        ),
    ),
    "ultra_wide": PresetGuide(
        preset_id="ultra_wide",
        icon="atlas",
        title="Cosmic Ultra & Wide FOV",
        tagline="Cinema-grade visuals, wide 100° field of view, and crisp 16x filtering.",
        good_for="High-end desktop GPUs exploring planets in panoramic clarity.",
        fixes=(
            "Ultra textures, reflections, volumetrics, and planet detail",
            "Widens on-foot & ship FOV while keeping motion blur at 0",
            "Clean HUD scaling and Instant UI responsiveness",
        ),
    ),
    "steam_deck": PresetGuide(
        preset_id="steam_deck",
        icon="shield",
        title="Steam Deck / Handheld 45 FPS",
        tagline="Battery-friendly 45 FPS pacing with readable zoomed HUD.",
        good_for="Steam Deck, ROG Ally, Legion Go, and compact laptops.",
        fixes=(
            "Tunes resolution/detail for locked 45 FPS thermal stability",
            "Sets HUDZoom=105% and high-contrast mission prompts for small screens",
            "Pairs seamlessly with Linux/Proton launch options in Optimizers",
        ),
    ),
    "safe_recovery": PresetGuide(
        preset_id="safe_recovery",
        icon="check",
        title="Safe Vanilla Recovery",
        tagline="Resets risky graphics overrides back to conservative safe defaults.",
        good_for="Troubleshooting black screens, VRAM crashes, or driver resets.",
        fixes=(
            "Safe borderless windowed mode, low VRAM pressure, V-Sync On",
            "Turns off aggressive tessellation & frame generation",
            "Keeps your saves and mods untouched",
        ),
    ),
}


def guide_for_preset(preset_id: str) -> PresetGuide | None:
    return PRESET_GUIDES.get((preset_id or "").strip().lower())
