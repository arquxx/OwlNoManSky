"""Windows 0.5 ms timer helper while No Man's Sky runs."""

from __future__ import annotations

import ctypes
import os
import sys
from pathlib import Path

from .win_elevate import run_elevated

_UNITS_PER_MS = 10_000
_WANTED = 5_000
_KEY = r"SYSTEM\CurrentControlSet\Control\Session Manager\kernel"
_VALUE = "GlobalTimerResolutionRequests"
_BUILD_PER_PROGRAM = 19041
_BUILD_SHARED_SWITCH = 20348


class _PowerThrottling(ctypes.Structure):
    _fields_ = [("Version", ctypes.c_uint32), ("ControlMask", ctypes.c_uint32), ("StateMask", ctypes.c_uint32)]


def reach(build: int | None = None) -> str:
    if build is None:
        if sys.platform != "win32":
            return "none"
        build = sys.getwindowsversion().build
    if build < _BUILD_PER_PROGRAM:
        return "all"
    return "switch" if build >= _BUILD_SHARED_SWITCH else "self"


def current_ms() -> float:
    c, f, cur = ctypes.c_ulong(), ctypes.c_ulong(), ctypes.c_ulong()
    ctypes.WinDLL("ntdll").NtQueryTimerResolution(ctypes.byref(c), ctypes.byref(f), ctypes.byref(cur))
    return cur.value / _UNITS_PER_MS


class TimerRequest:
    def __init__(self) -> None:
        self.active = False

    def set(self, on: bool) -> None:
        if on == self.active:
            return
        if on:
            k32 = ctypes.WinDLL("kernel32")
            k32.GetCurrentProcess.restype = ctypes.c_void_p
            k32.SetProcessInformation.argtypes = (ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32)
            st = _PowerThrottling(1, 0x4, 0)
            k32.SetProcessInformation(k32.GetCurrentProcess(), 4, ctypes.byref(st), ctypes.sizeof(st))
        cur = ctypes.c_ulong()
        status = ctypes.WinDLL("ntdll").NtSetTimerResolution(ctypes.c_ulong(_WANTED), ctypes.c_ubyte(on), ctypes.byref(cur))
        if on and status != 0:
            raise OSError(f"NtSetTimerResolution failed: 0x{status & 0xFFFFFFFF:08X}")
        self.active = on


def shared_requests_on() -> bool:
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, _KEY) as key:
            return winreg.QueryValueEx(key, _VALUE)[0] == 1
    except OSError:
        return False


def set_shared_requests(on: bool) -> None:
    if on == shared_requests_on():
        return
    reg = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "reg.exe"
    args = ["add", rf"HKLM\{_KEY}", "/v", _VALUE, "/t", "REG_DWORD", "/d", "1", "/f"] if on else ["delete", rf"HKLM\{_KEY}", "/v", _VALUE, "/f"]
    code = run_elevated(reg, args)
    if code != 0 or shared_requests_on() != on:
        raise OSError(f"reg.exe ended with code {code}")
