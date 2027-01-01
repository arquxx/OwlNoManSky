"""Linux Proton / Vulkan playthrough helpers for No Man's Sky (AppID 275850)."""

from __future__ import annotations

from pathlib import Path

STEAM_APP_ID = "275850"
GOG_GAME_ID = "1446213994"

PROTON_LAUNCH_DESKTOP = "gamemoderun mangohud %command%"
PROTON_LAUNCH_DECK = "MANGOHUD=1 gamemoderun %command%"
PROTON_LAUNCH_AMD_VK = "AMD_VULKAN_ICD=RADV gamemoderun mangohud %command%"

# OPTIONAL ONLY — never executed automatically.
SPLIT_LOCK_CMD = (
    "echo 'kernel.split_lock_mitigate=0' | sudo tee /etc/sysctl.d/99-nms-splitlockmitigate.conf "
    "&& sudo sysctl --system"
)
SPLIT_LOCK_REVERT = (
    "sudo rm -f /etc/sysctl.d/99-nms-splitlockmitigate.conf && sudo sysctl -w kernel.split_lock_mitigate=1"
)

STEAM_DECK_GRAPHICS_PRESET: dict[str, str] = {
    "FullScreen": "false",
    "Borderless": "true",
    "ResolutionWidth": "1280",
    "ResolutionHeight": "800",
    "VsyncEx": "Off",
    "MaxframeRate": "45",
    "AntiAliasing": "FFXSR2",
    "FFXSR2Quality": "Balanced",
    "MotionBlurStrength": "0.000000",
    "ShadowDetail": "Standard",
    "TextureDetail": "Enhanced",
    "GenerationDetail": "Standard",
    "ReflectionsQuality": "Standard",
    "AnisotropyLevel": "8",
}


def proton_prefix_from_game_dir(game_dir: Path) -> Path | None:
    """Resolve Steam Proton compatdata prefix from .../steamapps/common/No Man's Sky."""
    try:
        steamapps = game_dir.parents[1]
    except IndexError:
        return None
    candidate = steamapps / "compatdata" / STEAM_APP_ID / "pfx"
    return candidate if candidate.is_dir() else candidate


def proton_screenshots_dir(game_dir: Path) -> Path | None:
    pfx = proton_prefix_from_game_dir(game_dir)
    if pfx is None:
        return None
    return pfx / "drive_c" / "users" / "steamuser" / "Pictures" / "No Man's Sky"


def proton_saves_dir(game_dir: Path) -> Path | None:
    pfx = proton_prefix_from_game_dir(game_dir)
    if pfx is None:
        return None
    return pfx / "drive_c" / "users" / "steamuser" / "AppData" / "Roaming" / "HelloGames" / "NMS"
