"""System integration, async worker pool, auto-startup, elevation, RAM cleaner & live sensors."""

from __future__ import annotations

import ctypes
import datetime as _dt
import gc
import os
import re
import shutil
import subprocess
import sys
import threading
import urllib.parse
import webbrowser
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from .logger import emit

_AUTOSTART_REG_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
_AUTOSTART_VALUE_NAME = "OwlNoManSky"
_AUTOSTART_DESKTOP_NAME = "owlnomanssky.desktop"
_SAFE_URL_SCHEMES = frozenset({"https", "http", "steam", "goggalaxy"})

_ACTIVE_WORKERS: set[Any] = set()
_ACTIVE_WORKERS_LOCK = threading.Lock()
_LAST_CPU_TIMES: tuple[int, int] | None = None


@dataclass(frozen=True)
class RamFreeResult:
    before_used_mb: int
    after_used_mb: int
    freed_mb: int
    total_mb: int
    processes_trimmed: int
    note: str = ""


@dataclass(frozen=True)
class SensorSnapshot:
    timestamp: str
    cpu_percent: float
    ram_used_mb: int
    ram_total_mb: int
    ram_percent: float
    gpu_name: str = ""
    gpu_temp_c: int | None = None
    gpu_util_percent: int | None = None
    gpu_power_w: float | None = None
    cpu_temp_c: float | None = None
    warning: str = ""


@dataclass(frozen=True)
class DiskUsageAlert:
    drive: str
    total_gb: float
    free_gb: float
    used_percent: float


def check_disk_usage_alerts(threshold_percent: float = 80.0, extra_paths: list[Path] | None = None) -> list[DiskUsageAlert]:
    thr = max(1.0, min(99.9, float(threshold_percent)))
    alerts: list[DiskUsageAlert] = []
    seen_roots: set[str] = set()

    if sys.platform == "win32":
        DRIVE_FIXED = 3
        get_drive_type = ctypes.windll.kernel32.GetDriveTypeW
        for code in range(ord("A"), ord("Z") + 1):
            letter = chr(code)
            if letter == "K":
                continue  # Never touch active EFI System Partition K:
            root = f"{letter}:\\"
            try:
                if get_drive_type(root) != DRIVE_FIXED:
                    continue
                usage = shutil.disk_usage(root)
            except OSError:
                continue
            if usage.total <= 0:
                continue
            used_pct = round(((usage.total - usage.free) / usage.total) * 100.0, 1)
            if used_pct >= thr:
                alerts.append(DiskUsageAlert(f"{letter}:", round(usage.total / (1024**3), 1), round(usage.free / (1024**3), 1), used_pct))
    else:
        for p in [Path("/"), Path.home(), *(extra_paths or [])]:
            if not p.exists():
                continue
            try:
                st = os.stat(p)
                dev_key = str(st.st_dev)
                if dev_key in seen_roots:
                    continue
                seen_roots.add(dev_key)
                usage = shutil.disk_usage(p)
            except OSError:
                continue
            if usage.total <= 0:
                continue
            used_pct = round(((usage.total - usage.free) / usage.total) * 100.0, 1)
            if used_pct >= thr:
                alerts.append(DiskUsageAlert(str(p), round(usage.total / (1024**3), 1), round(usage.free / (1024**3), 1), used_pct))
    alerts.sort(key=lambda a: a.used_percent, reverse=True)
    return alerts


def safe_open_url(url: str) -> bool:
    raw = (url or "").strip()
    if not raw:
        return False
    parsed = urllib.parse.urlparse(raw)
    if parsed.scheme.lower() not in _SAFE_URL_SCHEMES:
        emit("WARN", f"Blocked unsafe URL scheme: {parsed.scheme!r}")
        return False
    if parsed.scheme.lower() in ("http", "https") and not parsed.hostname:
        return False
    try:
        return bool(webbrowser.open(raw))
    except Exception as exc:
        emit("WARN", f"Failed to open URL {raw!r}: {exc}")
        return False


def run_async(fn: Callable[[], Any], on_done: Callable[[Any], None] | None = None, on_err: Callable[[Exception], None] | None = None) -> Any:
    from PyQt6.QtCore import QObject, QRunnable, QThreadPool, pyqtSignal

    class _Signals(QObject):
        done = pyqtSignal(object)
        err = pyqtSignal(object)

    class _AsyncWorker(QRunnable):
        def __init__(self) -> None:
            super().__init__()
            self.signals = _Signals()
            self.setAutoDelete(False)

        def run(self) -> None:
            try:
                res = fn()
            except Exception as exc:
                self.signals.err.emit(exc)
            else:
                self.signals.done.emit(res)

    worker = _AsyncWorker()

    def _cleanup() -> None:
        with _ACTIVE_WORKERS_LOCK:
            _ACTIVE_WORKERS.discard(worker)

    def _handle_done(res: Any) -> None:
        try:
            if on_done is not None:
                on_done(res)
        except RuntimeError:
            pass
        finally:
            _cleanup()

    def _handle_err(exc: Exception) -> None:
        try:
            if on_err is not None:
                on_err(exc)
        except RuntimeError:
            pass
        finally:
            _cleanup()

    worker.signals.done.connect(_handle_done)
    worker.signals.err.connect(_handle_err)
    with _ACTIVE_WORKERS_LOCK:
        _ACTIVE_WORKERS.add(worker)
    QThreadPool.globalInstance().start(worker)
    return worker


def _launch_command_parts() -> list[str]:
    if getattr(sys, "frozen", False):
        return [str(Path(sys.executable).resolve()), "--minimized"]
    main_py = Path(__file__).resolve().parent.parent / "main.py"
    exe = Path(sys.executable).resolve()
    if sys.platform == "win32":
        pyw = exe.with_name("pythonw.exe")
        if pyw.is_file():
            exe = pyw
    return [str(exe), str(main_py), "--minimized"]


def _linux_autostart_path() -> Path:
    xdg = os.getenv("XDG_CONFIG_HOME", "").strip()
    return (Path(xdg) if xdg else Path.home() / ".config") / "autostart" / _AUTOSTART_DESKTOP_NAME


def is_autostart_enabled() -> bool:
    if sys.platform == "win32":
        try:
            import winreg

            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _AUTOSTART_REG_KEY) as k:
                val, _ = winreg.QueryValueEx(k, _AUTOSTART_VALUE_NAME)
                return bool(str(val).strip())
        except OSError:
            return False
    return _linux_autostart_path().is_file()


def set_autostart(enabled: bool) -> Path | str:
    if sys.platform == "win32":
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _AUTOSTART_REG_KEY, 0, winreg.KEY_SET_VALUE) as k:
            if enabled:
                cmd = subprocess.list2cmdline(_launch_command_parts())
                winreg.SetValueEx(k, _AUTOSTART_VALUE_NAME, 0, winreg.REG_SZ, cmd)
                emit("INFO", f"Enabled Windows auto-startup: {cmd}")
                return cmd
            try:
                winreg.DeleteValue(k, _AUTOSTART_VALUE_NAME)
            except FileNotFoundError:
                pass
            emit("INFO", "Disabled Windows auto-startup.")
            return ""
    desktop = _linux_autostart_path()
    if enabled:
        exec_line = " ".join(f'"{p}"' if " " in p else p for p in _launch_command_parts())
        desktop.parent.mkdir(parents=True, exist_ok=True)
        desktop.write_text(
            "[Desktop Entry]\n"
            "Type=Application\n"
            "Name=OwlNoManSky\n"
            "Comment=No Man's Sky Mod Manager & Vulkan Suite\n"
            f"Exec={exec_line}\n"
            "Terminal=false\n"
            "X-GNOME-Autostart-enabled=true\n",
            encoding="utf-8",
            newline="\n",
        )
    else:
        desktop.unlink(missing_ok=True)
    return desktop


def is_process_elevated() -> bool:
    if sys.platform == "win32":
        try:
            return bool(ctypes.windll.shell32.IsUserAnAdmin())
        except Exception:
            return False
    return hasattr(os, "geteuid") and os.geteuid() == 0


def relaunch_as_admin(extra_args: list[str] | None = None) -> bool:
    if sys.platform != "win32":
        return False
    args = list(sys.argv[1:])
    for arg in extra_args or ():
        if arg not in args:
            args.append(arg)
    if getattr(sys, "frozen", False):
        exe = str(Path(sys.executable).resolve())
        params = subprocess.list2cmdline(args)
        cwd = str(Path(sys.executable).resolve().parent)
    else:
        main_py = Path(__file__).resolve().parent.parent / "main.py"
        exe = str(Path(sys.executable).resolve())
        params = subprocess.list2cmdline([str(main_py), *args])
        cwd = str(main_py.parent)

    try:
        rc = ctypes.windll.shell32.ShellExecuteW(None, "runas", exe, params, cwd, 1)
        if rc > 32:
            emit("INFO", "Launched elevated OwlNoManSky instance via ShellExecuteW.")
            return True
        if rc in (5, 1223):
            emit("WARN", f"Elevation cancelled or denied (rc={rc}).")
            return False
    except Exception as exc:
        emit("WARN", f"ShellExecuteW elevation failed: {exc}")
    return False


def _read_memory_status() -> tuple[int, int, float]:
    if sys.platform == "win32":
        class _MS(ctypes.Structure):
            _fields_ = [
                ("dwLength", ctypes.c_uint32), ("dwMemoryLoad", ctypes.c_uint32),
                ("ullTotalPhys", ctypes.c_uint64), ("ullAvailPhys", ctypes.c_uint64),
                ("ullTotalPageFile", ctypes.c_uint64), ("ullAvailPageFile", ctypes.c_uint64),
                ("ullTotalVirtual", ctypes.c_uint64), ("ullAvailVirtual", ctypes.c_uint64),
                ("ullAvailExtendedVirtual", ctypes.c_uint64),
            ]
        ms = _MS(dwLength=ctypes.sizeof(_MS))
        if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(ms)):
            return (0, 0, 0.0)
        tot = int(ms.ullTotalPhys // (1024 * 1024))
        avl = int(ms.ullAvailPhys // (1024 * 1024))
        return (max(0, tot - avl), tot, float(ms.dwMemoryLoad))
    try:
        text = Path("/proc/meminfo").read_text(encoding="utf-8", errors="replace")
        mt = re.search(r"^MemTotal:\s*(\d+)\s*kB", text, flags=re.MULTILINE)
        ma = re.search(r"^MemAvailable:\s*(\d+)\s*kB", text, flags=re.MULTILINE)
        if not mt:
            return (0, 0, 0.0)
        tot = int(mt.group(1)) // 1024
        avl = (int(ma.group(1)) // 1024) if ma else 0
        used = max(0, tot - avl)
        return (used, tot, round(used * 100.0 / tot, 1) if tot > 0 else 0.0)
    except OSError:
        return (0, 0, 0.0)


def free_ram() -> RamFreeResult:
    before, total, _ = _read_memory_status()
    gc.collect()
    trimmed = 0
    note = ""
    if sys.platform == "win32":
        k32, psapi = ctypes.windll.kernel32, ctypes.windll.psapi
        class _PE(ctypes.Structure):
            _fields_ = [
                ("dwSize", ctypes.c_uint32), ("cntUsage", ctypes.c_uint32),
                ("th32ProcessID", ctypes.c_uint32), ("th32DefaultHeapID", ctypes.c_void_p),
                ("th32ModuleID", ctypes.c_uint32), ("cntThreads", ctypes.c_uint32),
                ("th32ParentProcessID", ctypes.c_uint32), ("pcPriClassBase", ctypes.c_long),
                ("dwFlags", ctypes.c_uint32), ("szExeFile", ctypes.c_wchar * 260),
            ]
        snap = k32.CreateToolhelp32Snapshot(2, 0)
        if snap and snap != ctypes.c_void_p(-1).value:
            try:
                pe = _PE(dwSize=ctypes.sizeof(_PE))
                ok = k32.Process32FirstW(snap, ctypes.byref(pe))
                while ok:
                    if pe.th32ProcessID > 4:
                        h = k32.OpenProcess(0x0100 | 0x1000, False, pe.th32ProcessID)
                        if h:
                            try:
                                if psapi.EmptyWorkingSet(h):
                                    trimmed += 1
                            finally:
                                k32.CloseHandle(h)
                    ok = k32.Process32NextW(snap, ctypes.byref(pe))
            finally:
                k32.CloseHandle(snap)
        note = f"Trimmed {trimmed} process working set(s)."
    else:
        note = "Python GC complete (non-root)."
    after, _, _ = _read_memory_status()
    return RamFreeResult(before, after, max(0, before - after), total, trimmed, note)


def probe_system_sensors() -> SensorSnapshot:
    global _LAST_CPU_TIMES
    ram_used, ram_total, ram_pct = _read_memory_status()
    cpu_pct = 0.0
    if sys.platform == "win32":
        class _FT(ctypes.Structure):
            _fields_ = [("lo", ctypes.c_uint32), ("hi", ctypes.c_uint32)]
        idl, kn, usr = _FT(), _FT(), _FT()
        if ctypes.windll.kernel32.GetSystemTimes(ctypes.byref(idl), ctypes.byref(kn), ctypes.byref(usr)):
            idle = (idl.hi << 32) | idl.lo
            tot = ((kn.hi << 32) | kn.lo) + ((usr.hi << 32) | usr.lo)
            prev = _LAST_CPU_TIMES
            _LAST_CPU_TIMES = (idle, tot)
            if prev and tot > prev[1]:
                cpu_pct = round(max(0.0, min(100.0, (1.0 - (idle - prev[0]) / (tot - prev[1])) * 100.0)), 1)
    else:
        try:
            nums = [int(x) for x in Path("/proc/stat").read_text().splitlines()[0].split()[1:]]
            idle = nums[3] + (nums[4] if len(nums) > 4 else 0)
            tot = sum(nums)
            prev = _LAST_CPU_TIMES
            _LAST_CPU_TIMES = (idle, tot)
            if prev and tot > prev[1]:
                cpu_pct = round(max(0.0, min(100.0, (1.0 - (idle - prev[0]) / (tot - prev[1])) * 100.0)), 1)
        except Exception:
            pass
    g_name, g_temp, g_util, g_pow = "", None, None, None
    try:
        kw: dict[str, Any] = {"capture_output": True, "text": True, "timeout": 1.5}
        if sys.platform == "win32":
            kw["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        p = subprocess.run(["nvidia-smi", "--query-gpu=name,temperature.gpu,utilization.gpu,power.draw", "--format=csv,noheader,nounits"], **kw)
        if p.returncode == 0 and p.stdout.strip():
            parts = [x.strip() for x in p.stdout.strip().splitlines()[0].split(",")]
            if len(parts) >= 4:
                g_name = parts[0]
                g_temp = int(float(parts[1])) if parts[1] else None
                g_util = int(float(parts[2])) if parts[2] else None
                g_pow = round(float(parts[3]), 1) if parts[3] else None
    except Exception:
        pass
    return SensorSnapshot(_dt.datetime.now().strftime("%H:%M:%S"), cpu_pct, ram_used, ram_total, ram_pct, g_name, g_temp, g_util, g_pow)
