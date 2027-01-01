"""No Man's Sky mod scanner, conflict detector, legacy PCBANKS migrator & GCMODSETTINGS sync.

Modern NMS (5.50+ Worlds Part II):
- Active mods live under `<GameDir>/GAMEDATA/MODS/` (either unpacked folders or `.pak` files).
- Global toggle & per-mod Enabled/Priority live in `<GameDir>/Binaries/SETTINGS/GCMODSETTINGS.MXML`.
- Legacy `<GameDir>/GAMEDATA/PCBANKS/MODS/` and `DISABLEMODS.TXT` are deprecated/ignored by modern NMS.
"""

from __future__ import annotations

import datetime as _dt
import json
import os
import shutil
from collections import defaultdict
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .config import nms_disablemods_file, nms_legacy_mods_dir, nms_mod_settings_mxml, nms_mods_dir
from .game_guard import ensure_game_closed
from .i18n import tr
from .logger import emit
from .mxml_manager import ModSettingEntry, ModSettingsDoc, read_mod_settings, write_mod_settings
from .paths import get_mod_registry_file

GAME_ASSET_EXTS = frozenset({".mbin", ".exml", ".mxml", ".dds", ".bin", ".json", ".wem", ".bnk", ".glsl", ".spv"})


@dataclass
class InstalledModInfo:
    name: str
    path: Path
    kind: str  # "folder" | "pak"
    enabled: bool = True
    priority: int = 0
    file_count: int = 0
    size_bytes: int = 0
    has_lua_scripts: bool = False
    has_game_files: bool = False
    has_hook_toml: bool = False
    has_pymhf_scripts: bool = False
    conflicts_with: list[str] = field(default_factory=list)
    internal_paths: list[str] = field(default_factory=list)
    issues: list[str] = field(default_factory=list)


@dataclass
class ModAuditSummary:
    mods_dir: Path
    disable_all_mods: bool = False
    mods: list[InstalledModInfo] = field(default_factory=list)
    legacy_pak_files: list[Path] = field(default_factory=list)
    has_obsolete_disablemods: bool = False
    conflict_pairs: list[tuple[str, str, int]] = field(default_factory=list)  # (modA, modB, shared_count)


@dataclass
class RegistryRecord:
    name: str
    nexus_mod_id: int = 0
    nexus_file_id: int = 0
    version: str = ""
    archive_name: str = ""
    installed_at: str = ""
    installed_paths: list[str] = field(default_factory=list)
    game_dir: str = ""


def load_mod_registry(registry_path: Path | None = None) -> list[RegistryRecord]:
    p = registry_path or get_mod_registry_file()
    if not p.is_file():
        return []
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    if not isinstance(raw, list):
        return []
    out: list[RegistryRecord] = []
    for item in raw:
        if not isinstance(item, dict) or not item.get("name"):
            continue
        out.append(
            RegistryRecord(
                name=str(item["name"]),
                nexus_mod_id=int(item.get("nexus_mod_id") or 0),
                nexus_file_id=int(item.get("nexus_file_id") or 0),
                version=str(item.get("version") or ""),
                archive_name=str(item.get("archive_name") or ""),
                installed_at=str(item.get("installed_at") or ""),
                installed_paths=[str(x) for x in (item.get("installed_paths") or []) if isinstance(x, str)],
                game_dir=str(item.get("game_dir") or ""),
            )
        )
    return out


def save_mod_registry(records: list[RegistryRecord], registry_path: Path | None = None) -> Path:
    p = registry_path or get_mod_registry_file()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".json.tmp")
    tmp.write_text(json.dumps([asdict(r) for r in records], indent=2), encoding="utf-8")
    os.replace(tmp, p)
    return p


def record_installed_mod(
    name: str,
    installed_paths: list[str],
    game_dir: str,
    *,
    nexus_mod_id: int = 0,
    nexus_file_id: int = 0,
    version: str = "",
    archive_name: str = "",
    registry_path: Path | None = None,
) -> None:
    recs = load_mod_registry(registry_path)
    recs = [r for r in recs if not (r.name.lower() == name.lower() and os.path.normcase(r.game_dir) == os.path.normcase(game_dir))]
    recs.append(
        RegistryRecord(
            name=name,
            nexus_mod_id=nexus_mod_id,
            nexus_file_id=nexus_file_id,
            version=version,
            archive_name=archive_name,
            installed_at=_dt.datetime.now().isoformat(timespec="seconds"),
            installed_paths=installed_paths,
            game_dir=game_dir,
        )
    )
    save_mod_registry(recs, registry_path)


def _scan_mod_folder(folder: Path) -> tuple[int, int, bool, bool, bool, bool, list[str], list[str]]:
    file_count = 0
    total_bytes = 0
    has_lua = False
    has_game_files = False
    has_hook_toml = (folder / "mod.toml").is_file()
    has_pymhf = (folder / "pymhf.toml").is_file()
    internal: list[str] = []
    issues: list[str] = []
    try:
        for f in folder.rglob("*"):
            if not f.is_file():
                continue
            file_count += 1
            try:
                total_bytes += f.stat().st_size
            except OSError:
                pass
            ext = f.suffix.lower()
            if ext == ".lua":
                has_lua = True
            elif ext == ".py":
                has_pymhf = True
            if ext in GAME_ASSET_EXTS:
                has_game_files = True
                rel = f.relative_to(folder).as_posix().lower()
                internal.append(rel)
    except OSError as exc:
        issues.append(str(exc))

    if file_count == 0:
        issues.append(tr("Empty mod folder"))
    elif has_hook_toml:
        pass  # Valid Nozavolochen runtime hook spec mod
    elif has_pymhf:
        if not has_game_files:
            issues.append(tr("pyMHF / NMS.py Python runtime hook mod"))
    elif has_lua and not has_game_files:
        issues.append(tr("Contains only AMUMSS .lua scripts (not a compiled mod)"))
    elif not has_game_files:
        try:
            has_nested_pak = any(p.suffix.lower() == ".pak" for p in folder.rglob("*") if p.is_file())
        except OSError:
            has_nested_pak = False
        if has_nested_pak:
            issues.append(tr("Nested .pak file inside subfolder (move .pak directly to GAMEDATA/MODS)"))
        else:
            issues.append(tr("No recognizable .MBIN/.EXML/.MXML/.DDS files found"))
    return file_count, total_bytes, has_lua, has_game_files, has_hook_toml, has_pymhf, internal, issues


def scan_nms_mods(game_dir: Path) -> ModAuditSummary:
    mods_dir = nms_mods_dir(game_dir)
    legacy_dir = nms_legacy_mods_dir(game_dir)
    disable_file = nms_disablemods_file(game_dir)
    mod_settings_path = nms_mod_settings_mxml(game_dir)

    summary = ModAuditSummary(
        mods_dir=mods_dir,
        has_obsolete_disablemods=disable_file.is_file(),
    )

    if legacy_dir.is_dir():
        try:
            summary.legacy_pak_files = sorted(
                (p for p in legacy_dir.iterdir() if p.is_file() and p.suffix.lower() == ".pak"),
                key=lambda p: p.name.lower(),
            )
        except OSError:
            pass

    settings_by_name: dict[str, ModSettingEntry] = {}
    if mod_settings_path.is_file():
        try:
            doc = read_mod_settings(mod_settings_path)
            summary.disable_all_mods = doc.disable_all_mods
            for idx, entry in enumerate(doc.entries):
                entry.priority = idx
                settings_by_name[entry.name.lower()] = entry
        except Exception as exc:
            emit("WARN", f"Could not parse GCMODSETTINGS.MXML: {exc}")

    discovered: list[InstalledModInfo] = []
    if mods_dir.is_dir():
        try:
            children = sorted(mods_dir.iterdir(), key=lambda p: p.name.lower())
        except OSError:
            children = []
        for child in children:
            if child.name.startswith(".") or child.name.startswith("_OwlNoManSky"):
                continue
            if child.is_dir():
                fc, sz, has_lua, has_gf, has_hook, has_pymhf, internal, issues = _scan_mod_folder(child)
                cfg_entry = settings_by_name.get(child.name.lower())
                kind = "hook" if has_hook else ("pymhf" if has_pymhf and not has_gf else "folder")
                discovered.append(
                    InstalledModInfo(
                        name=child.name,
                        path=child,
                        kind=kind,
                        enabled=cfg_entry.enabled if cfg_entry else True,
                        priority=cfg_entry.priority if cfg_entry else 10000,
                        file_count=fc,
                        size_bytes=sz,
                        has_lua_scripts=has_lua,
                        has_game_files=has_gf,
                        has_hook_toml=has_hook,
                        has_pymhf_scripts=has_pymhf,
                        internal_paths=internal,
                        issues=issues,
                    )
                )
            elif child.is_file() and child.suffix.lower() == ".pak":
                try:
                    sz = child.stat().st_size
                except OSError:
                    sz = 0
                cfg_entry = settings_by_name.get(child.name.lower()) or settings_by_name.get(child.stem.lower())
                discovered.append(
                    InstalledModInfo(
                        name=child.name,
                        path=child,
                        kind="pak",
                        enabled=cfg_entry.enabled if cfg_entry else True,
                        priority=cfg_entry.priority if cfg_entry else 10000,
                        file_count=1,
                        size_bytes=sz,
                        has_game_files=True,
                        issues=[tr("Legacy .pak format (consider unpacked folder mods for NMS 5.5+)")],
                    )
                )

    discovered.sort(key=lambda m: (m.priority, m.name.lower()))
    for idx, mod in enumerate(discovered):
        mod.priority = idx

    # Detect file-level conflicts between enabled unpacked folder mods
    owner_map: dict[str, list[str]] = defaultdict(list)
    for mod in discovered:
        if mod.enabled and mod.internal_paths:
            for rel in mod.internal_paths:
                owner_map[rel].append(mod.name)

    pair_counts: dict[tuple[str, str], int] = defaultdict(int)
    for owners in owner_map.values():
        if len(owners) > 1:
            uniq = sorted(set(owners))
            for i in range(len(uniq)):
                for j in range(i + 1, len(uniq)):
                    pair_counts[(uniq[i], uniq[j])] += 1

    conflicts_by_mod: dict[str, set[str]] = defaultdict(set)
    for (a, b), count in sorted(pair_counts.items(), key=lambda kv: (-kv[1], kv[0])):
        summary.conflict_pairs.append((a, b, count))
        conflicts_by_mod[a].add(b)
        conflicts_by_mod[b].add(a)
    for mod in discovered:
        mod.conflicts_with = sorted(conflicts_by_mod.get(mod.name, set()))

    summary.mods = discovered
    return summary


def sync_and_save_mod_settings(
    game_dir: Path,
    mods: list[InstalledModInfo],
    *,
    disable_all_mods: bool = False,
) -> Path | None:
    """Persist global toggle, enabled flags, and priority order into GCMODSETTINGS.MXML."""
    doc = ModSettingsDoc(
        disable_all_mods=disable_all_mods,
        entries=[
            ModSettingEntry(name=m.name, enabled=m.enabled, priority=idx)
            for idx, m in enumerate(mods)
        ],
    )
    return write_mod_settings(nms_mod_settings_mxml(game_dir), doc)


def migrate_legacy_mods(game_dir: Path, *, remove_disablemods: bool = True) -> tuple[list[str], bool]:
    """Safely move legacy `.pak` files from GAMEDATA/PCBANKS/MODS to GAMEDATA/MODS and remove DISABLEMODS.TXT."""
    ensure_game_closed(tr("Migrate legacy PCBANKS/MODS"))
    legacy_dir = nms_legacy_mods_dir(game_dir)
    modern_dir = nms_mods_dir(game_dir)
    moved: list[str] = []
    if legacy_dir.is_dir():
        modern_dir.mkdir(parents=True, exist_ok=True)
        for p in sorted(legacy_dir.iterdir(), key=lambda x: x.name.lower()):
            if p.is_file() and p.suffix.lower() == ".pak":
                dst = modern_dir / p.name
                n = 2
                while dst.exists():
                    dst = modern_dir / f"{p.stem}_{n}{p.suffix}"
                    n += 1
                shutil.move(str(p), str(dst))
                moved.append(dst.name)
                emit("INFO", f"Migrated legacy mod: {p} -> {dst}")

    removed_dm = False
    if remove_disablemods:
        dm = nms_disablemods_file(game_dir)
        if dm.is_file():
            dm.unlink()
            removed_dm = True
            emit("INFO", f"Removed obsolete {dm}")
    return moved, removed_dm


def remove_installed_mod(game_dir: Path, mod: InstalledModInfo) -> None:
    """Safely remove a mod folder or .pak file from GAMEDATA/MODS/."""
    ensure_game_closed(tr("Remove mod {name}", name=mod.name))
    mods_root = nms_mods_dir(game_dir).resolve()
    target = mod.path.resolve()
    if not target.is_relative_to(mods_root) or target == mods_root:
        raise RuntimeError(tr("Refusing to remove path outside GAMEDATA/MODS: {path}", path=target))
    if target.is_dir():
        shutil.rmtree(target)
    elif target.is_file():
        target.unlink()
    emit("OK", f"Removed mod: {mod.name}")
