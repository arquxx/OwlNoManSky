"""No Man's Sky save folder discovery, timestamped ZIP backup, and safe restore."""

from __future__ import annotations

import datetime as _dt
import os
import re
import shutil
import time
import zipfile
from dataclasses import dataclass
from pathlib import Path

from .game_guard import ensure_game_closed
from .i18n import tr
from .linux_vulkan import proton_saves_dir
from .logger import emit
from .paths import get_appdata_local, get_appdata_roaming, get_save_backups_dir, safe_temp_dir

_MIN_ZIP_MTIME = 315532800


@dataclass(frozen=True)
class SaveLocation:
    label: str
    edition: str  # "steam" | "gog" | "gamepass" | "linux_proton"
    path: Path
    file_count: int
    total_bytes: int
    last_modified: float


@dataclass(frozen=True)
class SaveBackupInfo:
    path: Path
    name: str
    size_bytes: int
    created_ts: float
    source_label: str = ""


def _folder_stats(folder: Path) -> tuple[int, int, float]:
    count = 0
    total = 0
    latest = 0.0
    try:
        for f in folder.rglob("*"):
            if f.is_file():
                count += 1
                try:
                    st = f.stat()
                    total += st.st_size
                    latest = max(latest, st.st_mtime)
                except OSError:
                    pass
    except OSError:
        pass
    return count, total, latest


def discover_save_locations(game_dir: Path | None = None) -> list[SaveLocation]:
    """Find Steam, GOG, Xbox/Game Pass, and Linux Proton NMS save folders."""
    found: list[SaveLocation] = []
    seen: set[str] = set()

    def _add_root(nms_root: Path, base_edition: str) -> None:
        if not nms_root.is_dir():
            return
        try:
            children = sorted(nms_root.iterdir(), key=lambda p: p.name.lower())
        except OSError:
            return
        for child in children:
            if not child.is_dir():
                continue
            key = os.path.normcase(os.path.normpath(str(child)))
            if key in seen:
                continue
            seen.add(key)
            if child.name.startswith("st_"):
                label = f"Steam ({child.name[3:]})" if base_edition != "linux_proton" else f"Proton Steam ({child.name[3:]})"
                ed = base_edition
            elif child.name.lower() == "defaultuser":
                label = "GOG (DefaultUser)"
                ed = "gog"
            else:
                label = f"{base_edition.title()} ({child.name})"
                ed = base_edition
            cnt, sz, mt = _folder_stats(child)
            if cnt > 0:
                found.append(SaveLocation(label=label, edition=ed, path=child, file_count=cnt, total_bytes=sz, last_modified=mt))

    _add_root(get_appdata_roaming() / "HelloGames" / "NMS", "steam")

    # Xbox / Game Pass encrypted WGS containers
    wgs_dir = get_appdata_local() / "Packages" / "HelloGames.NoMansSky_bs190hzg1sesy" / "SystemAppData" / "wgs"
    if wgs_dir.is_dir():
        cnt, sz, mt = _folder_stats(wgs_dir)
        if cnt > 0:
            found.append(SaveLocation(label="Xbox / Game Pass (WGS)", edition="gamepass", path=wgs_dir, file_count=cnt, total_bytes=sz, last_modified=mt))

    if game_dir is not None:
        ps = proton_saves_dir(game_dir)
        if ps is not None:
            _add_root(ps, "linux_proton")

    found.sort(key=lambda s: s.last_modified, reverse=True)
    return found


def backup_saves(location: SaveLocation, *, backup_dir: Path | None = None, tag: str = "") -> Path:
    """Create a timestamped ZIP backup of a No Man's Sky save folder."""
    if not location.path.is_dir():
        raise FileNotFoundError(str(location.path))
    target_dir = backup_dir or get_save_backups_dir()
    target_dir.mkdir(parents=True, exist_ok=True)
    stamp = _dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_ed = re.sub(r"[^a-zA-Z0-9_-]+", "_", location.edition)
    safe_tag = f"_{re.sub(r'[^a-zA-Z0-9_-]+', '_', tag).strip('_')}" if tag.strip() else ""
    out_zip = target_dir / f"NMS_Save_{safe_ed}_{stamp}{safe_tag}.zip"
    n = 2
    while out_zip.exists():
        out_zip = target_dir / f"NMS_Save_{safe_ed}_{stamp}{safe_tag}_{n}.zip"
        n += 1

    with zipfile.ZipFile(out_zip, "w", zipfile.ZIP_DEFLATED, strict_timestamps=False) as zf:
        for f in sorted(location.path.rglob("*")):
            if f.is_file():
                rel = f.relative_to(location.path).as_posix()
                data = f.read_bytes()
                mt = max(int(f.stat().st_mtime), _MIN_ZIP_MTIME)
                info = zipfile.ZipInfo(rel, date_time=time.gmtime(mt)[:6])
                zf.writestr(info, data)
    emit("OK", f"Save backup created: {out_zip.name} ({out_zip.stat().st_size:,} B)")
    return out_zip


def list_save_backups(backup_dir: Path | None = None) -> list[SaveBackupInfo]:
    target_dir = backup_dir or get_save_backups_dir()
    if not target_dir.is_dir():
        return []
    out: list[SaveBackupInfo] = []
    for p in sorted(target_dir.glob("NMS_Save_*.zip"), key=lambda x: x.stat().st_mtime, reverse=True):
        try:
            st = p.stat()
        except OSError:
            continue
        out.append(SaveBackupInfo(path=p, name=p.name, size_bytes=st.st_size, created_ts=st.st_mtime))
    return out


def restore_save_backup(zip_path: Path, location: SaveLocation, *, backup_dir: Path | None = None) -> Path:
    """Safely restore a save ZIP after making a pre-restore safety backup of current saves."""
    ensure_game_closed(tr("Restore save backup"))
    if not zip_path.is_file():
        raise FileNotFoundError(str(zip_path))

    safety_zip = backup_saves(location, backup_dir=backup_dir, tag="pre_restore")
    with safe_temp_dir("nms_save_restore_") as tmp:
        tmp_root = tmp.resolve()
        with zipfile.ZipFile(zip_path, "r") as zf:
            for member in zf.infolist():
                dest = (tmp / member.filename).resolve()
                if not dest.is_relative_to(tmp_root):
                    raise RuntimeError(tr("Blocked unsafe path in save backup: {name}", name=member.filename))
            zf.extractall(tmp)
        location.path.mkdir(parents=True, exist_ok=True)
        for src in sorted(tmp.rglob("*")):
            if src.is_file():
                rel = src.relative_to(tmp)
                dst = location.path / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dst)
    emit("OK", f"Restored save backup {zip_path.name} -> {location.path} (safety backup: {safety_zip.name})")
    return safety_zip
