"""Managed No Man's Sky companion tools: check, download, verify SHA-256, extract, and launch.

Live-verified GitHub Releases:
- MBINCompiler (monkeyman192/MBINCompiler)
- AMUMSS (HolterPhylo/AMUMSS)
- NomNom Save Editor (zencq/NomNom)
- NVIDIA RTX Mobile 210 MHz Fix (SimphiweGithub/Nvidia-RTX-Mobile-210MHz-Fix)
- NVIDIA Profile Inspector (Orbmu2k/nvidiaProfileInspector)
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tarfile
import threading
import uuid
import zipfile
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Callable

from . import net
from .archive_extract import _find_7z, _validate_7z_listing
from .i18n import tr
from .logger import emit
from .net import NetError
from .paths import get_tools_dir, get_tools_state_file, safe_temp_dir

MAX_TOOL_DOWNLOAD_BYTES = 250 * 1024 * 1024
MAX_TOOL_EXTRACTED_BYTES = 512 * 1024 * 1024
MAX_TOOL_FILES = 5000
_SHA256_RE = re.compile(r"^[0-9a-fA-F]{64}$")
_WIN_DRIVE_RE = re.compile(r"^[A-Za-z]:[\\/]")
_GITHUB_API_BASE = "https://api.github.com"


class ToolError(RuntimeError):
    pass


@dataclass(frozen=True)
class AssetPattern:
    pattern: str
    exclude: str = ""
    sidecar_names: tuple[str, ...] = ()


@dataclass(frozen=True)
class ToolSpec:
    tool_id: str
    name: str
    repo: str
    license_name: str
    category: str
    description: str
    safety_note: str
    platforms: tuple[str, ...]
    allow_prerelease: bool
    assets_by_platform: dict[str, tuple[AssetPattern, ...]]
    launch_candidates: dict[str, tuple[str, ...]]
    needs_admin: bool = False
    requires_7z: bool = False

    @property
    def github_url(self) -> str:
        return f"https://github.com/{self.repo}"

    @property
    def releases_url(self) -> str:
        return f"https://github.com/{self.repo}/releases"

    def supports_platform(self, platform: str = sys.platform) -> bool:
        norm = "win32" if platform.startswith("win") else ("linux" if platform.startswith("linux") else platform)
        return norm in self.platforms


@dataclass(frozen=True)
class RemoteReleaseInfo:
    tool_id: str
    version_tag: str
    release_name: str
    published_at: str
    prerelease: bool
    asset_name: str
    asset_url: str
    asset_size: int
    expected_sha256: str = ""
    checksum_url: str = ""
    html_url: str = ""


@dataclass
class InstalledToolState:
    tool_id: str
    version_tag: str = ""
    asset_name: str = ""
    sha256: str = ""
    install_dir: str = ""
    executable_rel: str = ""


@dataclass(frozen=True)
class ToolUpdateStatus:
    spec: ToolSpec
    installed: InstalledToolState | None = None
    remote: RemoteReleaseInfo | None = None
    update_available: bool = False
    supported: bool = True
    error: str = ""


TOOL_SPECS: tuple[ToolSpec, ...] = (
    ToolSpec(
        tool_id="mbin_compiler",
        name="MBINCompiler",
        repo="monkeyman192/MBINCompiler",
        license_name="MIT",
        category="Modding & Assets",
        description="Official community compiler converting No Man's Sky .MBIN files to/from human-readable .MXML/.EXML.",
        safety_note="Standalone CLI binary (drag-and-drop .MBIN/.EXML files onto it).",
        platforms=("win32", "linux"),
        allow_prerelease=True,
        assets_by_platform={
            "win32": (AssetPattern(r"^MBINCompiler\.exe$"), AssetPattern(r"^MBINCompiler-dotnet10\.exe$")),
            "linux": (AssetPattern(r"^MBINCompiler-linux$"), AssetPattern(r"^MBINCompiler-linux-dotnet10$")),
        },
        launch_candidates={
            "win32": ("MBINCompiler.exe", "MBINCompiler-dotnet10.exe"),
            "linux": ("MBINCompiler-linux", "MBINCompiler-linux-dotnet10"),
        },
    ),
    ToolSpec(
        tool_id="amumss",
        name="AMUMSS (Auto Mod Builder)",
        repo="HolterPhylo/AMUMSS",
        license_name="Open Source",
        category="Modding & Assets",
        description="Build and update compatible No Man's Sky mods from Lua scripts automatically after game updates.",
        safety_note="Requires 7-Zip (7z) to unpack FULL.7z releases.",
        platforms=("win32",),
        allow_prerelease=False,
        assets_by_platform={
            "win32": (AssetPattern(r"^UPDATE\.-.*\.FULL\.7z$"), AssetPattern(r"\.7z$")),
        },
        launch_candidates={
            "win32": ("BUILDMOD.bat", "AMUMSS.bat"),
        },
        requires_7z=True,
    ),
    ToolSpec(
        tool_id="nomnom",
        name="NomNom Save Editor",
        repo="zencq/NomNom",
        license_name="GPL-3.0",
        category="Saves & Backups",
        description="Modern portable save editor for No Man's Sky (ships, exosuit, bases, freighters, expeditions). Always back up saves first!",
        safety_note="Portable ZIP edition. Create a backup in the Save Backups tab before editing saves.",
        platforms=("win32",),
        allow_prerelease=False,
        assets_by_platform={
            "win32": (AssetPattern(r"^NomNom-win-x64-stable-Portable\.zip$"), AssetPattern(r"Portable\.zip$")),
        },
        launch_candidates={
            "win32": ("NomNom.exe",),
        },
    ),
    ToolSpec(
        tool_id="rtx_210mhz_fix",
        name="NVIDIA RTX Mobile 210 MHz Fix",
        repo="SimphiweGithub/Nvidia-RTX-Mobile-210MHz-Fix",
        license_name="GPL-3.0",
        category="GPU & Performance",
        description="Reversible in-memory VBIOS override fixing laptop RTX 40/30/20 & GTX 16 GPUs stuck at 210 MHz.",
        safety_note="Does not flash SPI VBIOS. Windows requires Administrator rights.",
        platforms=("win32", "linux"),
        allow_prerelease=False,
        assets_by_platform={
            "win32": (AssetPattern(r"^nv-210mhz-toolkit-.*-win64\.zip$", sidecar_names=("SHA256SUMS-win64.txt", "SHA256SUMS.txt")),),
            "linux": (AssetPattern(r"^rtx-mobile-210mhz-fix-linux-.*\.tar\.gz$", sidecar_names=("SHA256SUMS.txt",)),),
        },
        launch_candidates={
            "win32": ("nv-210mhz-gui.exe", "nv-210mhz-fix.exe"),
            "linux": ("nv-210mhz-gui", "nv-210mhz-fix"),
        },
        needs_admin=True,
    ),
    ToolSpec(
        tool_id="nozavolochen_framework",
        name="Nozavolochen Runtime Framework",
        repo="Nozavolochen/framework",
        license_name="MIT",
        category="Runtime Hooks & Plugins",
        description="Shared open-source xinput9_1_0.dll host for spec-driven NMS runtime mods (Intro Skip, Mod Warning Skip, Update Notes Skip, Warp Skip, live ` overlay).",
        safety_note="Installs xinput9_1_0.dll into Binaries/. On Linux/Proton set WINEDLLOVERRIDES=\"xinput9_1_0=n,b\" %command%.",
        platforms=("win32", "linux"),
        allow_prerelease=False,
        assets_by_platform={
            "win32": (AssetPattern(r"^Nozavolochen\.Framework\..*\.zip$"), AssetPattern(r"\.zip$")),
            "linux": (AssetPattern(r"^Nozavolochen\.Framework\..*\.zip$"), AssetPattern(r"\.zip$")),
        },
        launch_candidates={
            "win32": ("xinput9_1_0.dll",),
            "linux": ("xinput9_1_0.dll",),
        },
    ),
    ToolSpec(
        tool_id="nvidia_profile_inspector",
        name="NVIDIA Profile Inspector",
        repo="Orbmu2k/nvidiaProfileInspector",
        license_name="MIT",
        category="GPU & Performance",
        description="Inspect and edit NVIDIA driver profile flags (FPS cap, VRR, anisotropic filtering, ReBAR).",
        safety_note="Interactive companion build for Windows NVIDIA GPUs.",
        platforms=("win32",),
        allow_prerelease=True,
        assets_by_platform={"win32": (AssetPattern(r"^nvidiaProfileInspector.*\.zip$"),)},
        launch_candidates={"win32": ("nvidiaProfileInspector.exe",)},
    ),
)

TOOL_SPECS_BY_ID: dict[str, ToolSpec] = {s.tool_id: s for s in TOOL_SPECS}

REFERENCE_LINKS: tuple[tuple[str, str, str], ...] = (
    ("NMSSaveEditor (goatfungus)", "https://github.com/goatfungus/NMSSaveEditor", "Classic Java save editor (distributed directly from repo master branch)."),
    ("No Man's Sky Modding Wiki", "https://nomanssky.fandom.com/wiki/Mods", "Community reference for NMS modding tools and conventions."),
    ("Nexus Mods — No Man's Sky", "https://www.nexusmods.com/nomanssky", "Browse NMS mods and collections directly on Nexus Mods."),
)


def _norm_platform(platform: str = sys.platform) -> str:
    return "win32" if platform.startswith("win") else ("linux" if platform.startswith("linux") else platform)


def parse_sha256_sums(text: str, filename: str) -> str:
    target_low = Path(filename).name.lower()
    for line in (text or "").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split(None, 1)
        if len(parts) == 2:
            d, f = parts[0].strip().lower(), parts[1].strip().lstrip("*").strip()
            if _SHA256_RE.match(d) and Path(f).name.lower() == target_low:
                return d
    return ""


def _extract_digest(asset: dict[str, Any]) -> str:
    raw = str(asset.get("digest") or "").strip()
    if raw.lower().startswith("sha256:"):
        raw = raw.split(":", 1)[1].strip()
    return raw.lower() if _SHA256_RE.match(raw) else ""


def select_release_asset(spec: ToolSpec, releases: list[dict[str, Any]], *, platform: str = sys.platform, include_prereleases: bool | None = None) -> RemoteReleaseInfo:
    plat = _norm_platform(platform)
    if not spec.supports_platform(plat):
        raise ToolError(tr("{name} is not available for this operating system.", name=spec.name))
    patterns = spec.assets_by_platform.get(plat) or ()
    allow_pre = spec.allow_prerelease if include_prereleases is None else (spec.allow_prerelease and include_prereleases)
    for pre_flag in ((allow_pre,) if allow_pre else (False, True)):
        for rel in releases:
            if rel.get("draft") or (rel.get("prerelease") and not pre_flag):
                continue
            assets = [a for a in (rel.get("assets") or []) if isinstance(a, dict)]
            for pat in patterns:
                rx = re.compile(pat.pattern, re.IGNORECASE)
                ex = re.compile(pat.exclude, re.IGNORECASE) if pat.exclude else None
                for asset in assets:
                    name = str(asset.get("name") or "")
                    url = str(asset.get("browser_download_url") or "")
                    if not name or not url or (ex and ex.search(name)) or not rx.search(name):
                        continue
                    checksum_url = ""
                    for sname in (*pat.sidecar_names, f"{name}.sha256"):
                        hit = next((a for a in assets if str(a.get("name") or "").lower() == sname.lower()), None)
                        if hit and hit.get("browser_download_url"):
                            checksum_url = str(hit["browser_download_url"])
                            break
                    return RemoteReleaseInfo(
                        tool_id=spec.tool_id,
                        version_tag=str(rel.get("tag_name") or "").strip(),
                        release_name=str(rel.get("name") or rel.get("tag_name") or "").strip(),
                        published_at=str(rel.get("published_at") or "").strip(),
                        prerelease=bool(rel.get("prerelease")),
                        asset_name=name,
                        asset_url=url,
                        asset_size=int(asset.get("size") or 0),
                        expected_sha256=_extract_digest(asset),
                        checksum_url=checksum_url,
                        html_url=str(rel.get("html_url") or spec.releases_url),
                    )
    raise ToolError(tr("No compatible release asset found for {name} on {platform}.", name=spec.name, platform=plat))


def fetch_github_releases(repo: str, *, per_page: int = 10) -> list[dict[str, Any]]:
    headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
    tok = os.getenv("GITHUB_TOKEN", "").strip()
    if tok:
        headers["Authorization"] = f"Bearer {tok}"
    try:
        data = net.request(f"{_GITHUB_API_BASE}/repos/{repo}/releases?per_page={max(1, min(20, per_page))}", headers=headers, timeout=20.0).json()
    except NetError as exc:
        raise ToolError(f"Could not check releases for {repo}: {exc}") from exc
    if not isinstance(data, list):
        raise ToolError(f"Unexpected GitHub releases response for {repo}.")
    return [r for r in data if isinstance(r, dict)]


def load_tools_state() -> dict[str, InstalledToolState]:
    sf = get_tools_state_file()
    if not sf.is_file():
        return {}
    try:
        raw = json.loads(sf.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    if not isinstance(raw, dict):
        return {}
    return {
        str(tid): InstalledToolState(
            tool_id=str(tid),
            version_tag=str(v.get("version_tag") or ""),
            asset_name=str(v.get("asset_name") or ""),
            sha256=str(v.get("sha256") or ""),
            install_dir=str(v.get("install_dir") or ""),
            executable_rel=str(v.get("executable_rel") or ""),
        )
        for tid, v in raw.items()
        if isinstance(v, dict)
    }


def save_tools_state(state: dict[str, InstalledToolState]) -> None:
    sf = get_tools_state_file()
    sf.parent.mkdir(parents=True, exist_ok=True)
    tmp = sf.with_suffix(".json.tmp")
    tmp.write_text(json.dumps({k: asdict(v) for k, v in sorted(state.items())}, indent=2), encoding="utf-8")
    os.replace(tmp, sf)


def check_tool_update(tool_id: str, *, include_prereleases: bool = True) -> ToolUpdateStatus:
    spec = TOOL_SPECS_BY_ID[tool_id]
    installed = load_tools_state().get(tool_id)
    if not spec.supports_platform():
        return ToolUpdateStatus(spec=spec, installed=installed, supported=False)
    try:
        remote = select_release_asset(spec, fetch_github_releases(spec.repo), include_prereleases=include_prereleases)
    except Exception as exc:
        return ToolUpdateStatus(spec=spec, installed=installed, supported=True, error=str(exc))
    avail = bool(installed and remote.version_tag and remote.version_tag != installed.version_tag)
    return ToolUpdateStatus(spec=spec, installed=installed, remote=remote, update_available=avail, supported=True)


def check_all_tool_updates(*, include_prereleases: bool = True) -> list[ToolUpdateStatus]:
    return [check_tool_update(s.tool_id, include_prereleases=include_prereleases) for s in TOOL_SPECS]


def _extract_archive(archive_path: Path, dest_dir: Path, asset_name: str) -> None:
    dest_dir.mkdir(parents=True, exist_ok=True)
    low = asset_name.lower()
    if low.endswith(".zip"):
        root = dest_dir.resolve()
        with zipfile.ZipFile(archive_path, "r") as zf:
            if len(zf.infolist()) > MAX_TOOL_FILES:
                raise ToolError("Too many files in archive.")
            total = 0
            for info in zf.infolist():
                if stat.S_ISLNK(info.external_attr >> 16):
                    raise ToolError(f"Blocked symlink: {info.filename}")
                if not (dest_dir / info.filename).resolve().is_relative_to(root):
                    raise ToolError(f"Blocked unsafe path: {info.filename}")
                total += max(0, info.file_size)
                if total > MAX_TOOL_EXTRACTED_BYTES:
                    raise ToolError("Archive exceeds safety size limit.")
            zf.extractall(dest_dir)
    elif low.endswith((".tar.gz", ".tgz")):
        root = dest_dir.resolve()
        with tarfile.open(archive_path, "r:*") as tf:
            for m in tf.getmembers():
                if m.issym() or m.islnk() or m.isdev():
                    raise ToolError(f"Blocked link/device: {m.name}")
                if not (dest_dir / m.name).resolve().is_relative_to(root):
                    raise ToolError(f"Blocked unsafe path: {m.name}")
            tf.extractall(dest_dir)
    elif low.endswith(".7z"):
        sz = _find_7z()
        if not sz:
            raise ToolError(tr("7-Zip is required to unpack {name}.", name=asset_name))
        lp = subprocess.run([sz, "l", "-slt", str(archive_path)], capture_output=True, text=True, timeout=60, check=False)
        if lp.returncode != 0:
            raise ToolError(lp.stderr.strip() or lp.stdout.strip())
        _validate_7z_listing(lp.stdout, asset_name)
        ep = subprocess.run([sz, "x", "-y", f"-o{dest_dir}", str(archive_path)], capture_output=True, text=True, timeout=180, check=False)
        if ep.returncode != 0:
            raise ToolError(ep.stderr.strip() or ep.stdout.strip())
    else:
        # Standalone executable (e.g. MBINCompiler.exe / MBINCompiler-linux)
        target = dest_dir / asset_name
        shutil.copy2(archive_path, target)
        if os.name != "nt":
            os.chmod(target, 0o755)


def install_or_update_tool(tool_id: str, release: RemoteReleaseInfo | None = None, *, include_prereleases: bool = True, progress: Callable[[int, str], None] | None = None) -> InstalledToolState:
    spec = TOOL_SPECS_BY_ID[tool_id]
    if release is None:
        release = select_release_asset(spec, fetch_github_releases(spec.repo), include_prereleases=include_prereleases)
    expected = release.expected_sha256
    if release.checksum_url:
        try:
            body = net.request(release.checksum_url, timeout=15.0, max_bytes=256 * 1024).body.decode("utf-8", errors="replace")
            parsed = parse_sha256_sums(body, release.asset_name)
            if parsed:
                if expected and expected != parsed:
                    raise ToolError("Checksum conflict between GitHub digest and sidecar.")
                expected = parsed
        except NetError:
            pass

    tools_dir = get_tools_dir()
    tools_dir.mkdir(parents=True, exist_ok=True)
    target_dir = tools_dir / spec.tool_id
    stage_dir = tools_dir / f".stage_{spec.tool_id}_{uuid.uuid4().hex[:8]}"

    try:
        with safe_temp_dir(f"tool_{spec.tool_id}_") as tmp:
            arc = tmp / release.asset_name
            h = hashlib.sha256()
            done = 0
            if progress:
                progress(10, tr("Downloading {name}...", name=release.asset_name))
            with net.open_stream(release.asset_url, timeout=30.0) as stream, arc.open("wb") as fh:
                total = stream.size or release.asset_size
                for chunk in stream:
                    done += len(chunk)
                    if done > MAX_TOOL_DOWNLOAD_BYTES:
                        raise ToolError("Download exceeds size limit.")
                    h.update(chunk)
                    fh.write(chunk)
                    if progress and total > 0:
                        progress(10 + int(65 * min(1.0, done / total)), tr("Downloading {name}...", name=release.asset_name))
            digest = h.hexdigest().lower()
            if expected and digest != expected:
                raise ToolError(tr("SHA-256 verification failed for {name}.", name=release.asset_name))
            if progress:
                progress(80, tr("Extracting {name}...", name=release.asset_name))
            _extract_archive(arc, stage_dir, release.asset_name)

        if target_dir.exists():
            shutil.rmtree(target_dir, ignore_errors=True)
        stage_dir.rename(target_dir)

        plat = _norm_platform()
        exe_rel = ""
        for cand in spec.launch_candidates.get(plat) or ():
            hits = list(target_dir.rglob(cand))
            if hits:
                exe_rel = hits[0].relative_to(target_dir).as_posix()
                break

        entry = InstalledToolState(
            tool_id=spec.tool_id,
            version_tag=release.version_tag,
            asset_name=release.asset_name,
            sha256=digest,
            install_dir=str(target_dir),
            executable_rel=exe_rel,
        )
        state = load_tools_state()
        state[spec.tool_id] = entry
        save_tools_state(state)
        emit("OK", f"Installed tool {spec.name} {release.version_tag}")
        return entry
    finally:
        if stage_dir.exists():
            shutil.rmtree(stage_dir, ignore_errors=True)
