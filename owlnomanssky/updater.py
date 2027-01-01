"""GitHub Releases update checker for OwlNoManSky (no third-party server required)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from . import GITHUB_REPO, __version__, net
from .logger import emit
from .net import NetError

RELEASES_API_URL = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
RELEASES_HTML_URL = f"https://github.com/{GITHUB_REPO}/releases"


@dataclass(frozen=True)
class UpdateCheckResult:
    current_version: str
    latest_version: str
    update_available: bool
    html_url: str
    release_name: str = ""
    notes: str = ""
    error: str = ""


def _parse_semver(raw: str) -> tuple[int, int, int] | None:
    m = re.match(r"^\s*v?(\d+)\.(\d+)(?:\.(\d+))?", raw or "")
    if not m:
        return None
    return (int(m.group(1)), int(m.group(2)), int(m.group(3) or 0))


def is_newer_version(current: str, candidate: str) -> bool:
    c = _parse_semver(current)
    r = _parse_semver(candidate)
    if c is None or r is None:
        return False
    return r > c


def check_for_updates(current_version: str = __version__, *, url: str = RELEASES_API_URL) -> UpdateCheckResult:
    try:
        resp = net.request(
            url,
            headers={"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"},
            timeout=15.0,
        )
        data: Any = resp.json()
        if not isinstance(data, dict):
            return UpdateCheckResult(current_version, current_version, False, RELEASES_HTML_URL, error="Unexpected response")
        tag = str(data.get("tag_name") or "").lstrip("v")
        html_url = str(data.get("html_url") or RELEASES_HTML_URL)
        newer = is_newer_version(current_version, tag)
        emit("INFO", f"Update check via GitHub Releases: current={current_version}, remote={tag}, newer={newer}")
        return UpdateCheckResult(
            current_version=current_version,
            latest_version=tag or current_version,
            update_available=newer,
            html_url=html_url,
            release_name=str(data.get("name") or tag),
            notes=str(data.get("body") or "")[:1200],
        )
    except NetError as exc:
        emit("DEBUG", f"Update check failed: {exc}")
        return UpdateCheckResult(current_version, current_version, False, RELEASES_HTML_URL, error=str(exc))
