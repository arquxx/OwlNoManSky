"""Runtime Hook & Native Plugin Hub for No Man's Sky (Nozavolochen + pyMHF / NMS.py).

Nozavolochen (MIT) is NMS's shared xinput9_1_0.dll runtime patch loader (conceptually
analogous to xScal in Fallout 76). Mods live in GAMEDATA/MODS/<Mod>/mod.toml and
declare masked PE .text patterns plus optional live overlay settings and native plugins.
"""

from __future__ import annotations

import datetime as _dt
import importlib.util
import re
import shutil
import struct
import sys
import tomllib
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .config import nms_binaries_dir, nms_mods_dir
from .game_guard import ensure_game_closed
from .i18n import tr
from .logger import emit

PROTON_NOZAVOLOCHEN_ENV = 'WINEDLLOVERRIDES="xinput9_1_0=n,b" %command%'


@dataclass(frozen=True)
class HookCatalogItem:
    slug: str
    mod_id: int
    name: str
    repo: str
    raw_toml_url: str
    summary: str
    category: str
    direct_toml_install: bool = True

    @property
    def nexus_url(self) -> str:
        return f"https://www.nexusmods.com/nomanssky/mods/{self.mod_id}"

    @property
    def github_url(self) -> str:
        return f"https://github.com/{self.repo}"


NOZAVOLOCHEN_CATALOG: tuple[HookCatalogItem, ...] = (
    HookCatalogItem(
        slug="intro_skip",
        mod_id=4706,
        name="Intro Skip",
        repo="SavageCore/nms-intro-skip",
        raw_toml_url="https://raw.githubusercontent.com/SavageCore/nms-intro-skip/main/mod.toml",
        summary="Skips the No Man's Sky startup logo textures and splash wait branch.",
        category="Startup",
        direct_toml_install=True,
    ),
    HookCatalogItem(
        slug="mod_warning_skip",
        mod_id=4707,
        name="Mod Warning Skip",
        repo="SavageCore/nms-mod-warning-skip",
        raw_toml_url="https://raw.githubusercontent.com/SavageCore/nms-mod-warning-skip/main/mod.toml",
        summary="Auto-dismisses the startup 'mods detected' warning dialog.",
        category="Startup",
        direct_toml_install=True,
    ),
    HookCatalogItem(
        slug="update_notes_skip",
        mod_id=4721,
        name="Update Notes Skip",
        repo="SavageCore/nms-update-notes-skip",
        raw_toml_url="https://raw.githubusercontent.com/SavageCore/nms-update-notes-skip/main/mod.toml",
        summary="Skips the auto-opening update notes page on startup (manual open still works).",
        category="Startup",
        direct_toml_install=True,
    ),
    HookCatalogItem(
        slug="nearby_warp_skip",
        mod_id=4741,
        name="Nearby Warp Countdown Skip",
        repo="SavageCore/nms-nearby-warp-skip",
        raw_toml_url="https://raw.githubusercontent.com/SavageCore/nms-nearby-warp-skip/main/mod.toml",
        summary="Skips the hardcoded 10s Initiating Warp countdown on nearby-system warps.",
        category="Gameplay",
        direct_toml_install=True,
    ),
    HookCatalogItem(
        slug="bigger_item_grids",
        mod_id=4697,
        name="Bigger Item Grids and Smaller Inventory Slots",
        repo="SavageCore/bigger-item-grids-and-smaller-inventory-slots",
        raw_toml_url="https://raw.githubusercontent.com/SavageCore/bigger-item-grids-and-smaller-inventory-slots/main/mod.toml",
        summary="More inventory/transfer popup slots on screen (requires matching UI MBINs from Nexus archive).",
        category="UI",
        direct_toml_install=False,
    ),
)


@dataclass
class HookSetting:
    setting_id: str
    kind: str
    label: str
    description: str
    default: Any
    value: Any
    minimum: float | None = None
    maximum: float | None = None
    step: float | None = None
    choices: list[str] = field(default_factory=list)


@dataclass
class HookModInfo:
    folder_name: str
    folder_path: Path
    toml_path: Path
    mod_id: str
    version: str
    label: str
    description: str
    enabled: bool
    plugin: str = ""
    settings: list[HookSetting] = field(default_factory=list)
    patches: list[dict[str, Any]] = field(default_factory=list)
    parse_error: str = ""
    verify_status: str = ""
    verify_detail: str = ""


@dataclass(frozen=True)
class PatchCheckResult:
    patch_id: str
    op: str
    matched: bool
    hits: int
    detail: str


@dataclass(frozen=True)
class HookVerifyResult:
    status: str  # "VERIFIED" | "PARTIAL" | "INCOMPATIBLE" | "NO_PATCHES" | "NO_EXE"
    matched_count: int
    total_count: int
    details: tuple[PatchCheckResult, ...] = ()

    @property
    def badge_text(self) -> str:
        if self.status == "VERIFIED":
            return f"VERIFIED ({self.matched_count}/{self.total_count})"
        if self.status == "PARTIAL":
            return f"PARTIAL ({self.matched_count}/{self.total_count})"
        if self.status == "INCOMPATIBLE":
            return f"SHIFTED (0/{self.total_count})"
        if self.status == "NO_PATCHES":
            return "DATA / PLUGIN"
        return "NO NMS.exe"


@dataclass(frozen=True)
class NozavolochenStatus:
    dll_installed: bool
    dll_path: Path
    dll_size: int
    log_exists: bool
    log_tail: tuple[str, ...]
    mods_count: int
    proton_env: str = PROTON_NOZAVOLOCHEN_ENV


@dataclass(frozen=True)
class PyMhfStatus:
    python_exe: str
    pymhf_installed: bool
    nmspy_installed: bool
    discovered_mods: tuple[str, ...]


def is_nozavolochen_installed(game_dir: Path | str) -> bool:
    if not game_dir:
        return False
    return (nms_binaries_dir(game_dir) / "xinput9_1_0.dll").is_file()


def get_nozavolochen_status(game_dir: Path | str) -> NozavolochenStatus:
    gd = Path(game_dir) if game_dir else Path(".")
    dll = nms_binaries_dir(gd) / "xinput9_1_0.dll"
    log_p = nms_binaries_dir(gd) / "nozavolochen.log"
    tail: list[str] = []
    if log_p.is_file():
        try:
            tail = log_p.read_text(encoding="utf-8", errors="replace").splitlines()[-80:]
        except OSError:
            tail = []
    mods_count = len(scan_hook_mods(gd)) if game_dir else 0
    return NozavolochenStatus(
        dll_installed=dll.is_file(),
        dll_path=dll,
        dll_size=dll.stat().st_size if dll.is_file() else 0,
        log_exists=log_p.is_file(),
        log_tail=tuple(tail),
        mods_count=mods_count,
    )


def _localized_override(entries: Any, lang: str) -> dict[str, str]:
    if not isinstance(entries, list):
        return {}
    short = (lang or "en").lower().split("-")[0]
    exact: dict[str, str] | None = None
    fallback: dict[str, str] | None = None
    for row in entries:
        if not isinstance(row, dict):
            continue
        rlang = str(row.get("lang", "")).lower()
        if rlang == (lang or "en").lower():
            exact = row
            break
        if rlang == short and fallback is None:
            fallback = row
    chosen = exact or fallback or {}
    return {
        "label": str(chosen.get("label", "") or ""),
        "description": str(chosen.get("description", "") or ""),
    }


def parse_mod_toml(toml_path: Path, *, lang: str = "en") -> HookModInfo:
    folder = toml_path.parent
    try:
        data = tomllib.loads(toml_path.read_text(encoding="utf-8"))
    except Exception as exc:
        return HookModInfo(
            folder_name=folder.name,
            folder_path=folder,
            toml_path=toml_path,
            mod_id=folder.name,
            version="",
            label=folder.name,
            description="",
            enabled=False,
            parse_error=str(exc),
        )

    mod_tbl = data.get("mod") if isinstance(data.get("mod"), dict) else {}
    mod_loc = _localized_override(mod_tbl.get("text"), lang)
    label = mod_loc.get("label") or str(mod_tbl.get("label") or mod_tbl.get("id") or folder.name)
    desc = mod_loc.get("description") or str(mod_tbl.get("description") or "")
    enabled = bool(mod_tbl.get("enabled", True))
    settings: list[HookSetting] = []
    for s in data.get("setting") or []:
        if not isinstance(s, dict) or not s.get("id"):
            continue
        sloc = _localized_override(s.get("text"), lang)
        default_v = s.get("default")
        cur_v = s.get("value", default_v)
        settings.append(
            HookSetting(
                setting_id=str(s["id"]),
                kind=str(s.get("kind") or "bool"),
                label=sloc.get("label") or str(s.get("label") or s["id"]),
                description=sloc.get("description") or str(s.get("description") or ""),
                default=default_v,
                value=cur_v,
                minimum=float(s["min"]) if "min" in s else None,
                maximum=float(s["max"]) if "max" in s else None,
                step=float(s["step"]) if "step" in s else None,
                choices=[str(c) for c in (s.get("choices") or [])],
            )
        )
    patches = [p for p in (data.get("patch") or []) if isinstance(p, dict)]
    return HookModInfo(
        folder_name=folder.name,
        folder_path=folder,
        toml_path=toml_path,
        mod_id=str(mod_tbl.get("id") or folder.name),
        version=str(mod_tbl.get("version") or ""),
        label=label,
        description=desc,
        enabled=enabled,
        plugin=str(mod_tbl.get("plugin") or ""),
        settings=settings,
        patches=patches,
    )


def scan_hook_mods(game_dir: Path | str, *, lang: str = "en") -> list[HookModInfo]:
    mods_dir = nms_mods_dir(game_dir)
    if not mods_dir.is_dir():
        return []
    out: list[HookModInfo] = []
    for child in sorted(mods_dir.iterdir(), key=lambda p: p.name.lower()):
        if not child.is_dir() or child.name.startswith((".", "_OwlNoManSky")):
            continue
        toml_p = child / "mod.toml"
        if toml_p.is_file():
            out.append(parse_mod_toml(toml_p, lang=lang))
    return out


def _format_toml_value(val: Any) -> str:
    if isinstance(val, bool):
        return "true" if val else "false"
    if isinstance(val, int):
        return str(val)
    if isinstance(val, float):
        return f"{val:.6g}"
    esc = str(val).replace("\\", "\\\\").replace('"', '\\"')
    return f'"{esc}"'


def set_hook_mod_enabled(toml_path: Path, enabled: bool) -> None:
    """Surgically toggle enabled = true/false under [mod] without clobbering comments or localization."""
    text = toml_path.read_text(encoding="utf-8")
    lines = text.splitlines(keepends=True)
    new_val = "true" if enabled else "false"
    in_mod = False
    mod_header_idx = -1
    updated = False
    out: list[str] = []
    for idx, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith("["):
            if in_mod and not updated:
                out.append(f"enabled = {new_val}\n")
                updated = True
            in_mod = stripped == "[mod]"
            if in_mod:
                mod_header_idx = len(out)
            out.append(line)
            continue
        if in_mod and re.match(r"^enabled\s*=", stripped):
            eol = "\r\n" if line.endswith("\r\n") else ("\n" if line.endswith("\n") else "\n")
            out.append(f"enabled = {new_val}{eol}")
            updated = True
            continue
        out.append(line)
    if in_mod and not updated:
        out.append(f"enabled = {new_val}\n")
        updated = True
    if not updated and mod_header_idx < 0:
        out.insert(0, f"[mod]\nenabled = {new_val}\n\n")
    toml_path.write_text("".join(out), encoding="utf-8")
    emit("INFO", f"Updated {toml_path.parent.name}/mod.toml enabled={new_val}")


def update_hook_mod_setting(toml_path: Path, setting_id: str, value: Any) -> bool:
    """Surgically set value = ... inside the matching [[setting]] block in mod.toml."""
    text = toml_path.read_text(encoding="utf-8")
    lines = text.splitlines(keepends=True)
    val_str = _format_toml_value(value)

    blocks: list[tuple[int, int, str]] = []
    i = 0
    while i < len(lines):
        if lines[i].strip() == "[[setting]]":
            start = i
            j = i + 1
            sid = ""
            while j < len(lines) and not lines[j].strip().startswith("["):
                m = re.match(r'^id\s*=\s*["\']([^"\']+)["\']', lines[j].strip())
                if m:
                    sid = m.group(1)
                j += 1
            blocks.append((start, j, sid))
            i = j
        else:
            i += 1

    for start, end, sid in blocks:
        if sid != setting_id:
            continue
        for k in range(start + 1, end):
            if re.match(r"^value\s*=", lines[k].strip()):
                eol = "\r\n" if lines[k].endswith("\r\n") else "\n"
                lines[k] = f"value = {val_str}{eol}"
                toml_path.write_text("".join(lines), encoding="utf-8")
                return True
        insert_at = end
        while insert_at > start + 1 and not lines[insert_at - 1].strip():
            insert_at -= 1
        lines.insert(insert_at, f"value = {val_str}\n")
        toml_path.write_text("".join(lines), encoding="utf-8")
        return True
    return False


# ── Read-Only PE32+ .text Pattern Verifier ───────────────────────────────────


def _parse_pe_text_section(data: bytes) -> tuple[int, bytes]:
    if len(data) < 0x100 or data[0:2] != b"MZ":
        raise ValueError("Not a valid PE executable (missing MZ header).")
    lf = struct.unpack_from("<I", data, 0x3C)[0]
    if lf + 26 > len(data) or data[lf : lf + 4] != b"PE\x00\x00":
        raise ValueError("Invalid PE header.")
    magic = struct.unpack_from("<H", data, lf + 24)[0]
    if magic != 0x20B:
        raise ValueError("Not a PE32+ (64-bit) image.")
    nsec = struct.unpack_from("<H", data, lf + 6)[0]
    opt_size = struct.unpack_from("<H", data, lf + 20)[0]
    sec_off = lf + 24 + opt_size
    for i in range(nsec):
        o = sec_off + i * 40
        if o + 40 > len(data):
            break
        name = data[o : o + 8]
        rva = struct.unpack_from("<I", data, o + 12)[0]
        size = struct.unpack_from("<I", data, o + 16)[0]
        raw = struct.unpack_from("<I", data, o + 20)[0]
        chars = struct.unpack_from("<I", data, o + 36)[0]
        if name == b".text\x00\x00\x00" and (chars & 0x20000000):
            return rva, data[raw : raw + size]
    raise ValueError("Executable .text section not found.")


def _compile_pattern(pattern_str: str) -> re.Pattern[bytes]:
    tokens = pattern_str.strip().split()
    if not tokens:
        raise ValueError("Empty hex pattern.")
    parts: list[bytes] = []
    for tok in tokens:
        if tok in ("??", "?"):
            parts.append(b".")
        else:
            parts.append(re.escape(bytes.fromhex(tok)))
    return re.compile(b"".join(parts), flags=re.DOTALL)


def _find_all_hits(rx: re.Pattern[bytes], blob: bytes, limit: int = 128) -> list[int]:
    hits: list[int] = []
    pos = 0
    while len(hits) < limit:
        m = rx.search(blob, pos)
        if not m:
            break
        hits.append(m.start())
        pos = m.start() + 1
    return hits


def _verify_retarget_jmp(blob: bytes, hit: int, offset: int) -> bool:
    pos = hit + offset
    if pos + 5 > len(blob) or blob[pos] != 0xE9:
        return False
    rel = struct.unpack_from("<i", blob, pos + 1)[0]
    target = pos + 5 + rel
    # Only backward jump into a `test al, al` (84 C0) + je check
    if not (0 <= target < pos and target + 8 <= len(blob)):
        return False
    return blob[target : target + 2] == b"\x84\xc0" and (blob[target + 2] == 0x74 or blob[target + 2 : target + 4] == b"\x0f\x84")


def verify_mod_toml_against_exe(exe_path: Path, toml_data: dict[str, Any] | HookModInfo) -> HookVerifyResult:
    """Read-only verification of mod.toml [[patch]] entries against NMS.exe."""
    if not exe_path.is_file():
        return HookVerifyResult("NO_EXE", 0, 0)
    patches = toml_data.patches if isinstance(toml_data, HookModInfo) else [p for p in (toml_data.get("patch") or []) if isinstance(p, dict)]
    if not patches:
        return HookVerifyResult("NO_PATCHES", 0, 0)
    try:
        raw_exe = exe_path.read_bytes()
        _, text_blob = _parse_pe_text_section(raw_exe)
    except Exception as exc:
        return HookVerifyResult("INCOMPATIBLE", 0, len(patches), (PatchCheckResult("pe", "parse", False, 0, str(exc)),))

    results: list[PatchCheckResult] = []
    matched = 0
    for patch in patches:
        pid = str(patch.get("id") or "patch")
        op = str(patch.get("op") or "write-bytes")
        try:
            if op == "page-size-override":
                anchors = [
                    str(patch.get("transfer_anchor") or "TRANSFER_RECEIVE_DESC"),
                    str(patch.get("craft_anchor") or "PRODUCTS_ALL"),
                    str(patch.get("slot_format") or "SLOT%02d"),
                ]
                missing = [a for a in anchors if (a.encode("ascii") + b"\x00") not in raw_exe]
                ok = not missing
                detail = "All anchors found." if ok else f"Missing anchor(s): {', '.join(missing)}"
                hits_n = len(anchors) - len(missing)
            else:
                pat = str(patch.get("pattern") or "")
                offset = int(patch.get("offset") or 0)
                expect_hex = str(patch.get("expect") or "").strip()
                rx = _compile_pattern(pat)
                hits = _find_all_hits(rx, text_blob)
                if op == "retarget-jmp":
                    survivors = [h for h in hits if _verify_retarget_jmp(text_blob, h, offset)]
                    ok = len(survivors) == 1
                    hits_n = len(survivors)
                    detail = "Unique jmp survivor matched." if ok else f"{len(survivors)} retarget-jmp survivor(s) (from {len(hits)} raw hit(s))."
                else:
                    ok = len(hits) == 1
                    hits_n = len(hits)
                    if ok and expect_hex:
                        exp_bytes = bytes.fromhex(expect_hex)
                        site = hits[0] + offset
                        actual = text_blob[site : site + len(exp_bytes)]
                        if actual != exp_bytes:
                            ok = False
                            detail = f"Precondition mismatch at offset +{offset} (expected {expect_hex}, got {actual.hex(' ')})."
                        else:
                            detail = "Unique pattern + expect bytes matched."
                    elif ok:
                        detail = "Unique pattern matched."
                    else:
                        detail = f"Expected 1 hit in .text, found {len(hits)}."
        except Exception as exc:
            ok = False
            hits_n = 0
            detail = str(exc)
        if ok:
            matched += 1
        results.append(PatchCheckResult(pid, op, ok, hits_n, detail))

    if matched == len(patches):
        status = "VERIFIED"
    elif matched > 0:
        status = "PARTIAL"
    else:
        status = "INCOMPATIBLE"
    return HookVerifyResult(status, matched, len(patches), tuple(results))


def install_nozavolochen_to_game(game_dir: Path, source_dll: Path) -> Path:
    """Copy verified Nozavolochen xinput9_1_0.dll into Binaries/ with timestamped backup."""
    ensure_game_closed(tr("Install Nozavolochen Framework"))
    if not source_dll.is_file():
        raise FileNotFoundError(str(source_dll))
    bin_dir = nms_binaries_dir(game_dir)
    bin_dir.mkdir(parents=True, exist_ok=True)
    dst = bin_dir / "xinput9_1_0.dll"
    if dst.is_file():
        stamp = _dt.datetime.now().strftime("%Y%m%d_%H%M%S")
        bak = game_dir / "_OwlNoManSky_Backups" / f"nozavolochen_{stamp}" / "xinput9_1_0.dll"
        bak.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(dst, bak)
    shutil.copy2(source_dll, dst)
    emit("OK", f"Installed Nozavolochen host DLL -> {dst}")
    return dst


def install_catalog_hook_toml(item: HookCatalogItem, game_dir: Path, *, timeout: int = 20) -> Path:
    """Download an open-source MIT mod.toml from GitHub into GAMEDATA/MODS/<Name>/mod.toml."""
    if not item.direct_toml_install:
        raise ValueError(tr("{name} requires UI assets from Nexus Mods — click 'Open on Nexus'.", name=item.name))
    ensure_game_closed(tr("Install hook plugin {name}", name=item.name))
    req = urllib.request.Request(item.raw_toml_url, headers={"User-Agent": "OwlNoManSky/1.1"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read().decode("utf-8")
    # Validate TOML before writing to disk
    tomllib.loads(raw)
    folder = nms_mods_dir(game_dir) / item.name
    folder.mkdir(parents=True, exist_ok=True)
    dst = folder / "mod.toml"
    dst.write_text(raw, encoding="utf-8")
    emit("OK", f"Installed hook plugin spec: {dst}")
    return dst


# ── pyMHF / NMS.py Detection ─────────────────────────────────────────────────


def probe_pymhf_status(game_dir: Path | None = None) -> PyMhfStatus:
    pymhf_ok = importlib.util.find_spec("pymhf") is not None
    nmspy_ok = importlib.util.find_spec("nmspy") is not None
    found_mods: list[str] = []
    if game_dir:
        mods_dir = nms_mods_dir(game_dir)
        if mods_dir.is_dir():
            for child in sorted(mods_dir.iterdir(), key=lambda p: p.name.lower()):
                if child.is_dir():
                    if (child / "pymhf.toml").is_file() or any(child.glob("*.py")):
                        found_mods.append(child.name)
                elif child.is_file() and child.suffix.lower() == ".py":
                    found_mods.append(child.name)
    return PyMhfStatus(
        python_exe=sys.executable,
        pymhf_installed=pymhf_ok,
        nmspy_installed=nmspy_ok,
        discovered_mods=tuple(found_mods),
    )
