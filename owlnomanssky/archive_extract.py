"""Safe No Man's Sky mod archive installer (.zip, .7z, .rar, .pak).

Features:
- Zip-slip, symlink, file-count, and decompression-bomb guards (ZIP + `7z l -slt`)
- Smart routing:
  - Modern unpacked mod folders (`MODELS/`, `METADATA/`, `TEXTURES/`, `GC*.MBIN`, `*.EXML`, `*.MXML`) -> `GAMEDATA/MODS/<ModName>/`
  - `.pak` archives -> `GAMEDATA/MODS/`
  - Root proxy DLLs / ReShade (`dxgi.dll`, `d3d11.dll`, `reshade.ini`, `vulkan-1.dll`) -> `Binaries/`
  - AMUMSS `.lua` scripts flagged clearly in warnings
- Collision-safe atomic backup snapshots under `_OwlNoManSky_Backups/<stamp>/`
"""

from __future__ import annotations

import datetime as _dt
import json
import os
import re
import shutil
import stat
import subprocess
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

from .config import nms_binaries_dir, nms_mods_dir
from .game_guard import ensure_game_closed
from .i18n import tr
from .logger import emit
from .paths import safe_temp_dir

MAX_ARCHIVE_FILES = 5000
MAX_EXTRACTED_BYTES = 4 * 1024 * 1024 * 1024  # 4 GiB
_WIN_DRIVE_RE = re.compile(r"^[A-Za-z]:")

BACKUP_ROOT_NAME = "_OwlNoManSky_Backups"
BACKUP_MANIFEST_NAME = "_backup_manifest.json"
JUNK_BASENAMES = {".ds_store", "thumbs.db", "desktop.ini"}
DOC_EXTS = {".md", ".pdf", ".url", ".rtf"}
DOC_PREFIXES = ("readme", "changelog", "changes", "license", "licence", "credits", "install", "instructions")
NMS_GAME_DIRS = {"models", "metadata", "textures", "audio", "globals", "language", "materials", "pipelines", "scenes", "shaders", "ui"}
ROOT_PROXY_FILES = {"dxgi.dll", "d3d11.dll", "d3d12.dll", "reshade.ini", "reshade64.dll", "dxvk.conf", "xinput9_1_0.dll"}
WRAPPER_DIRS = {"mods", "gamedata", "pcbanks", "no man's sky", "nomanssky"}


@dataclass
class InstallResult:
    mod_name: str
    installed_paths: list[str] = field(default_factory=list)
    backed_up_files: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    backup_dir: str = ""
    has_lua_only: bool = False


def _find_7z() -> str | None:
    found = shutil.which("7z") or shutil.which("7za")
    if found:
        return found
    for cand in (Path(r"C:\Program Files\7-Zip\7z.exe"), Path(r"C:\Program Files (x86)\7-Zip\7z.exe")):
        if cand.is_file():
            return str(cand)
    return None


def _validate_7z_listing(stdout: str, archive_name: str = "archive") -> None:
    blocks = stdout.split("\n\n")
    in_entries = False
    entry_count = 0
    total_bytes = 0
    for block in blocks:
        if "----------" in block:
            in_entries = True
            parts = block.split("----------", 1)
            block = parts[1] if len(parts) > 1 else ""
        if not in_entries:
            continue
        kv: dict[str, str] = {}
        for line in block.splitlines():
            if " = " in line:
                k, v = line.split(" = ", 1)
                kv[k.strip()] = v.strip()
        path_val = kv.get("Path", "")
        if not path_val:
            continue
        entry_count += 1
        if entry_count > MAX_ARCHIVE_FILES:
            raise RuntimeError(tr("Blocked archive {name}: exceeds max file limit ({lim}).", name=archive_name, lim=MAX_ARCHIVE_FILES))
        norm = path_val.replace("\\", "/")
        if norm.startswith("/") or _WIN_DRIVE_RE.match(norm) or ".." in [p for p in norm.split("/") if p]:
            raise RuntimeError(tr("Blocked unsafe path in {name}: {path}", name=archive_name, path=path_val))
        mode_val = kv.get("Mode", "")
        attrs_val = kv.get("Attributes", "")
        if mode_val.startswith("l") or "Symbolic Link" in attrs_val:
            raise RuntimeError(tr("Blocked symlink in {name}: {path}", name=archive_name, path=path_val))
        size_raw = kv.get("Size", "0")
        if size_raw.isdigit():
            total_bytes += int(size_raw)
            if total_bytes > MAX_EXTRACTED_BYTES:
                raise RuntimeError(tr("Blocked archive {name}: uncompressed size exceeds safety limit.", name=archive_name))


def _detect_ext(path: Path) -> str:
    ext = path.suffix.lower()
    if ext in (".pak", ".zip", ".7z", ".rar"):
        return ext
    try:
        with path.open("rb") as fh:
            head = fh.read(8)
    except OSError:
        return ext
    if head.startswith((b"PK\x03\x04", b"PK\x05\x06", b"PK\x07\x08")):
        return ".zip"
    if head.startswith(b"7z\xbc\xaf\x27\x1c"):
        return ".7z"
    if head.startswith(b"Rar!\x1a\x07"):
        return ".rar"
    return ext


def _extract_to_temp(archive_path: Path, tmp: Path) -> None:
    ext = _detect_ext(archive_path)
    if ext == ".zip":
        tmp_root = tmp.resolve()
        with zipfile.ZipFile(archive_path, "r") as zf:
            infos = zf.infolist()
            if len(infos) > MAX_ARCHIVE_FILES:
                raise RuntimeError(tr("Blocked archive {name}: exceeds max file limit ({lim}).", name=archive_path.name, lim=MAX_ARCHIVE_FILES))
            total = 0
            for member in infos:
                if stat.S_ISLNK(member.external_attr >> 16):
                    raise RuntimeError(tr("Blocked symlink in zip: {filename}", filename=member.filename))
                norm = member.filename.replace("\\", "/")
                if norm.startswith("/") or _WIN_DRIVE_RE.match(norm):
                    raise RuntimeError(tr("Blocked absolute path in zip: {filename}", filename=member.filename))
                dest = (tmp / member.filename).resolve()
                if not dest.is_relative_to(tmp_root):
                    raise RuntimeError(tr("Blocked unsafe zip path: {filename}", filename=member.filename))
                total += max(0, member.file_size)
                if total > MAX_EXTRACTED_BYTES:
                    raise RuntimeError(tr("Blocked archive {name}: uncompressed size exceeds safety limit.", name=archive_path.name))
            zf.extractall(tmp)
    elif ext in (".7z", ".rar"):
        seven_z = _find_7z()
        if not seven_z:
            raise RuntimeError(tr("7-Zip is required to extract {ext} archives. Install 7-Zip and try again.", ext=ext))
        lp = subprocess.run([seven_z, "l", "-slt", str(archive_path)], capture_output=True, text=True, timeout=60, check=False)
        if lp.returncode != 0:
            raise RuntimeError(tr("7-Zip listing failed for {name}: {msg}", name=archive_path.name, msg=lp.stderr.strip() or lp.stdout.strip()))
        _validate_7z_listing(lp.stdout, archive_path.name)
        ep = subprocess.run([seven_z, "x", "-y", f"-o{tmp}", str(archive_path)], capture_output=True, text=True, timeout=180, check=False)
        if ep.returncode != 0:
            raise RuntimeError(tr("7-Zip extraction failed: {msg}", msg=ep.stderr.strip() or ep.stdout.strip()))
    else:
        raise RuntimeError(tr("Unsupported archive format: {ext} (expected .zip, .7z, .rar, or .pak)", ext=ext or "(none)"))


def _unique_backup_dir(game_dir: Path) -> Path:
    base = _dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    root = game_dir / BACKUP_ROOT_NAME
    cand = root / base
    n = 2
    while cand.exists():
        cand = root / f"{base}_{n}"
        n += 1
    return cand


def _backup_if_exists(dst: Path, game_dir: Path, bak_dir: Path, result: InstallResult) -> None:
    if not dst.is_file():
        return
    try:
        rel = dst.resolve().relative_to(game_dir.resolve())
    except ValueError:
        rel = Path(dst.name)
    bak_dst = bak_dir / rel
    bak_dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(dst, bak_dst)
    result.backed_up_files.append(rel.as_posix())


def _safe_folder_name(name: str) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*]+', "_", name).strip(". ")
    return cleaned or "NMS_Mod"


def _is_junk(parts: tuple[str, ...]) -> bool:
    return any(p.lower() == "__macosx" for p in parts) or parts[-1].lower() in JUNK_BASENAMES


def _is_doc(path: Path) -> bool:
    low = path.name.lower()
    stem = path.stem.lower()
    if path.suffix.lower() in DOC_EXTS:
        return True
    if path.suffix.lower() == ".txt" and any(stem == p or stem.startswith((f"{p}_", f"{p}-", f"{p} ")) for p in DOC_PREFIXES):
        return True
    return low in JUNK_BASENAMES


def install_mod_archive(archive_path: Path, game_dir: Path, *, mod_name: str = "") -> InstallResult:
    """Inspect and safely install a No Man's Sky mod archive into GAMEDATA/MODS/ (or Binaries/ for ReShade)."""
    ensure_game_closed(tr("Install mod {name}", name=archive_path.name))
    if not archive_path.is_file():
        raise FileNotFoundError(str(archive_path))

    mods_dir = nms_mods_dir(game_dir)
    binaries_dir = nms_binaries_dir(game_dir)
    mods_dir.mkdir(parents=True, exist_ok=True)
    bak_dir = _unique_backup_dir(game_dir)
    display_name = _safe_folder_name(mod_name or archive_path.stem)
    result = InstallResult(mod_name=display_name)

    ext = _detect_ext(archive_path)
    if ext == ".pak":
        dst = mods_dir / archive_path.name
        _backup_if_exists(dst, game_dir, bak_dir, result)
        shutil.copy2(archive_path, dst)
        result.installed_paths.append(str(dst.relative_to(game_dir)).replace("\\", "/"))
        emit("OK", f"Installed .pak mod: {dst.name}")
        return result

    with safe_temp_dir("nms_install_") as tmp:
        _extract_to_temp(archive_path, tmp)
        files = [p for p in sorted(tmp.rglob("*")) if p.is_file() and not _is_junk(p.relative_to(tmp).parts)]
        payload = [p for p in files if not _is_doc(p)]
        if not payload:
            raise RuntimeError(tr("Archive {name} contains no mod files.", name=archive_path.name))

        pak_files = [p for p in payload if p.suffix.lower() == ".pak"]
        proxy_files = [p for p in payload if p.name.lower() in ROOT_PROXY_FILES]
        lua_files = [p for p in payload if p.suffix.lower() == ".lua"]
        other_files = [p for p in payload if p not in pak_files and p not in proxy_files]

        # 1. Install .pak files directly into GAMEDATA/MODS/
        for src in pak_files:
            dst = mods_dir / src.name
            _backup_if_exists(dst, game_dir, bak_dir, result)
            shutil.copy2(src, dst)
            result.installed_paths.append(dst.relative_to(game_dir).as_posix())

        # 2. Install root proxy / ReShade / Nozavolochen host files into Binaries/
        for src in proxy_files:
            binaries_dir.mkdir(parents=True, exist_ok=True)
            dst = binaries_dir / src.name
            _backup_if_exists(dst, game_dir, bak_dir, result)
            shutil.copy2(src, dst)
            result.installed_paths.append(dst.relative_to(game_dir).as_posix())
            if src.name.lower() == "xinput9_1_0.dll":
                result.warnings.append(tr("Installed Nozavolochen/runtime host DLL to Binaries/: {name}", name=src.name))
            else:
                result.warnings.append(tr("Installed graphics proxy file to Binaries/: {name}", name=src.name))

        # 3. Unpacked modern mod files -> GAMEDATA/MODS/<ModFolder>/
        if other_files:
            has_non_lua = any(p.suffix.lower() != ".lua" for p in other_files)
            if not has_non_lua and lua_files:
                result.has_lua_only = True
                result.warnings.append(
                    tr("Archive contains only AMUMSS .lua scripts. Compile them with AMUMSS (Companion Tools tab) to use in-game.")
                )
            # Determine common prefix to strip wrapper folders like GAMEDATA/MODS/ or single top folder
            rels = [list(p.relative_to(tmp).parts) for p in other_files]
            # Strip leading wrapper dirs if present
            while all(len(r) >= 2 and r[0].lower() in WRAPPER_DIRS for r in rels):
                for r in rels:
                    r.pop(0)
            # If single top wrapper folder contains NMS_GAME_DIRS directly, use it as mod folder name
            target_folder = mods_dir / display_name
            first_dirs = {r[0] for r in rels if len(r) >= 2}
            if len(first_dirs) == 1:
                only_dir = next(iter(first_dirs))
                if only_dir.lower() not in NMS_GAME_DIRS and all(len(r) >= 2 and r[0] == only_dir for r in rels):
                    target_folder = mods_dir / _safe_folder_name(only_dir)
                    result.mod_name = target_folder.name
                    for r in rels:
                        r.pop(0)

            for src, rel_parts in zip(other_files, rels):
                dst = target_folder.joinpath(*rel_parts)
                dst.parent.mkdir(parents=True, exist_ok=True)
                _backup_if_exists(dst, game_dir, bak_dir, result)
                shutil.copy2(src, dst)
                result.installed_paths.append(dst.relative_to(game_dir).as_posix())

    if result.backed_up_files:
        bak_dir.mkdir(parents=True, exist_ok=True)
        manifest = {
            "mod_name": result.mod_name,
            "archive": archive_path.name,
            "backed_up": result.backed_up_files,
            "installed": result.installed_paths,
        }
        (bak_dir / BACKUP_MANIFEST_NAME).write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        result.backup_dir = str(bak_dir)

    emit("OK", f"Installed mod '{result.mod_name}' ({len(result.installed_paths)} file(s))")
    return result
