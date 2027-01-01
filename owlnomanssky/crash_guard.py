"""Thin Python IPC bridge for assets/tools/OwlNoManSky.VulkanCrashGuard.ps1."""

from __future__ import annotations

import atexit
import json
import os
import shutil
import subprocess
import sys
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from .i18n import tr
from .logger import emit
from .paths import get_crash_guard_rollback_file

SCHEMA_VERSION = "1.0.0"
SCRIPT_REL_PATH = Path("assets") / "tools" / "OwlNoManSky.VulkanCrashGuard.ps1"

_ACTIVE_WATCHES: set[subprocess.Popen[str]] = set()
_WATCH_LOCK = threading.Lock()


def _terminate_proc(proc: subprocess.Popen[str]) -> None:
    try:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=1.5)
            except subprocess.TimeoutExpired:
                proc.kill()
    except OSError:
        pass


@atexit.register
def _cleanup_watches() -> None:
    with _WATCH_LOCK:
        procs = list(_ACTIVE_WATCHES)
        _ACTIVE_WATCHES.clear()
    for p in procs:
        _terminate_proc(p)


class CrashGuardError(RuntimeError):
    pass


def resolve_script_path() -> Path:
    bundled = getattr(sys, "_MEIPASS", None)
    base = Path(bundled) if bundled else Path(__file__).resolve().parent.parent
    cand = base / SCRIPT_REL_PATH
    if cand.is_file():
        return cand
    raise CrashGuardError(tr("Missing Crash Guard script: {path}", path=cand))


def find_powershell() -> Path:
    for name in ("pwsh", "powershell"):
        found = shutil.which(name)
        if found:
            return Path(found)
    raise CrashGuardError(tr("Neither pwsh.exe nor powershell.exe was found on this system."))


@dataclass
class AuditTraceEntry:
    ts: str = ""
    step: str = ""
    status: str = ""
    detail: str = ""


@dataclass
class CrashGuardEnvelope:
    ok: bool
    action: str
    is_admin: bool
    error: str
    data: dict[str, Any] = field(default_factory=dict)
    audit_trace: list[AuditTraceEntry] = field(default_factory=list)


def parse_envelope(stdout: str) -> CrashGuardEnvelope:
    raw_text = (stdout or "").strip()
    # Ignore any stray non-JSON banner lines before the JSON object
    start = raw_text.find("{")
    if start < 0:
        raise CrashGuardError(tr("Crash Guard returned non-JSON output."))
    try:
        obj = json.loads(raw_text[start:])
    except json.JSONDecodeError as exc:
        raise CrashGuardError(tr("Failed to parse Crash Guard JSON: {exc}", exc=exc)) from exc
    if not isinstance(obj, dict):
        raise CrashGuardError(tr("Invalid Crash Guard envelope type."))
    if obj.get("schemaVersion") != SCHEMA_VERSION:
        raise CrashGuardError(tr("Unsupported Crash Guard schema version: {v}", v=obj.get("schemaVersion")))
    trace = [
        AuditTraceEntry(
            ts=str(t.get("ts") or ""),
            step=str(t.get("step") or ""),
            status=str(t.get("status") or ""),
            detail=str(t.get("detail") or ""),
        )
        for t in (obj.get("auditTrace") or [])
        if isinstance(t, dict)
    ]
    data = obj.get("data") if isinstance(obj.get("data"), dict) else {}
    return CrashGuardEnvelope(
        ok=bool(obj.get("ok")),
        action=str(obj.get("action") or ""),
        is_admin=bool(obj.get("isAdmin")),
        error=str(obj.get("error") or ""),
        data=data,
        audit_trace=trace,
    )


def parse_ndjson_event(line: str) -> dict[str, Any] | None:
    text = (line or "").strip()
    if not text.startswith("{"):
        return None
    try:
        obj = json.loads(text)
        if isinstance(obj, dict) and obj.get("schemaVersion") == SCHEMA_VERSION and obj.get("event"):
            return obj
    except json.JSONDecodeError:
        pass
    return None


def run_action(
    action: str,
    game_dir: str,
    *,
    dry_run: bool = False,
    mod_mode: str = "",
    target_mod: str = "",
    output_path: str = "",
    timeout_sec: float = 60.0,
) -> CrashGuardEnvelope:
    if sys.platform != "win32":
        raise CrashGuardError(tr("Vulkan Crash Guard PowerShell diagnostics run on Windows. On Linux use the Linux Optimizer tab."))
    ps = find_powershell()
    script = resolve_script_path()
    cmd = [
        str(ps),
        "-NoProfile",
        "-NonInteractive",
        "-ExecutionPolicy",
        "Bypass",
        "-File",
        str(script),
        "-Action",
        action,
        "-GamePath",
        game_dir,
        "-RollbackStatePath",
        str(get_crash_guard_rollback_file()),
        "-Json",
    ]
    if dry_run:
        cmd.append("-DryRun")
    if mod_mode:
        cmd.extend(["-ModMode", mod_mode])
    if target_mod:
        cmd.extend(["-TargetMod", target_mod])
    if output_path:
        cmd.extend(["-OutputPath", output_path])

    kwargs: dict[str, Any] = {
        "capture_output": True,
        "text": True,
        "encoding": "utf-8",
        "errors": "replace",
        "timeout": timeout_sec,
        "creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0),
    }
    proc = subprocess.run(cmd, **kwargs)
    env = parse_envelope(proc.stdout)
    for t in env.audit_trace:
        emit("DEBUG", f"[CrashGuard:{t.step}] {t.status} - {t.detail}")
    if not env.ok:
        raise CrashGuardError(env.error or f"Crash Guard action {action} failed.")
    return env


class WatchStreamHandle:
    def __init__(self, proc: subprocess.Popen[str]) -> None:
        self._proc = proc
        self._cancelled = False

    def cancel(self) -> None:
        self._cancelled = True
        _terminate_proc(self._proc)

    @property
    def cancelled(self) -> bool:
        return self._cancelled


def start_watch_stream(
    game_dir: str,
    on_event: Callable[[dict[str, Any]], None],
    *,
    timeout_seconds: int = 300,
    on_done: Callable[[], None] | None = None,
) -> WatchStreamHandle:
    if sys.platform != "win32":
        raise CrashGuardError(tr("Live WatchStream is supported on Windows only."))
    ps = find_powershell()
    script = resolve_script_path()
    cmd = [
        str(ps),
        "-NoProfile",
        "-NonInteractive",
        "-ExecutionPolicy",
        "Bypass",
        "-File",
        str(script),
        "-Action",
        "WatchStream",
        "-GamePath",
        game_dir,
        "-WatchTimeoutSeconds",
        str(timeout_seconds),
    ]
    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    with _WATCH_LOCK:
        _ACTIVE_WATCHES.add(proc)
    handle = WatchStreamHandle(proc)

    def _reader() -> None:
        try:
            assert proc.stdout is not None
            for line in proc.stdout:
                if handle.cancelled:
                    break
                ev = parse_ndjson_event(line)
                if ev is not None:
                    on_event(ev)
        finally:
            _terminate_proc(proc)
            with _WATCH_LOCK:
                _ACTIVE_WATCHES.discard(proc)
            if on_done is not None:
                on_done()

    threading.Thread(target=_reader, name="crash-watch", daemon=True).start()
    return handle
