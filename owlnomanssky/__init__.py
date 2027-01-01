"""OwlNoManSky - No Man's Sky Mod Manager, MXML Studio, Save Guard & Vulkan Suite."""

__version__ = "1.0.0"
APP_NAME = "OwlNoManSky"
GITHUB_REPO = "arquxx/OwlNoManSky"


def display_version(version: str = __version__) -> str:
    """Return the user-facing version label."""
    v = version.lstrip("v")
    return f"v{v}"


VERSION_NAME = display_version(__version__)
