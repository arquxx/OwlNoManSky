"""NMS-window-scoped X Quick-Menu Keyboard Confirm Bridge (Enter/Space -> Left Mouse Click).

Addresses the hardcoded No Man's Sky Quick Menu UX issue where keyboard users navigate
with arrow keys / A / D / Q / E but certain confirmation prompts require a physical LMB click.

Design invariants:
- ZERO DLL injection, ZERO memory patching, ZERO multiplayer anti-cheat surface.
- Fires ONLY when the active foreground window belongs to `NMS.exe`.
- Smart `X` Quick-Menu state machine prevents disrupting chat or normal jumping/walking.
- Clean injectable callbacks allow deterministic cross-platform unit testing.
"""

from __future__ import annotations

import os
import sys
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass

from .logger import emit

VK_LBUTTON = 0x01
VK_RBUTTON = 0x02
VK_RETURN = 0x0D
VK_SHIFT = 0x10
VK_CONTROL = 0x11
VK_ESCAPE = 0x1B
VK_SPACE = 0x20
VK_X = 0x58

PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
INPUT_MOUSE = 0
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004


def is_bridge_supported() -> bool:
    return sys.platform == "win32"


def linux_bridge_hint() -> str:
    return (
        "On Linux / Steam Deck, open Steam Input for No Man's Sky (AppID 275850) -> "
        "Action Sets -> Quick Menu -> bind Return/Space to Left Mouse Click."
    )


def _win_is_nms_foreground() -> bool:
    if sys.platform != "win32":
        return False
    try:
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return False
        pid = wintypes.DWORD(0)
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if not pid.value:
            return False
        handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
        if not handle:
            return False
        try:
            buf = ctypes.create_unicode_buffer(1024)
            size = wintypes.DWORD(len(buf))
            if not kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
                return False
            exe_name = os.path.basename(buf.value).lower()
            return exe_name == "nms.exe"
        finally:
            kernel32.CloseHandle(handle)
    except Exception:
        return False


def _win_is_key_down(vk_code: int) -> bool:
    if sys.platform != "win32":
        return False
    try:
        import ctypes

        return bool(ctypes.windll.user32.GetAsyncKeyState(int(vk_code)) & 0x8000)
    except Exception:
        return False


def _win_send_left_click() -> None:
    if sys.platform != "win32":
        return
    try:
        import ctypes
        from ctypes import wintypes

        class _MOUSEINPUT(ctypes.Structure):
            _fields_ = [
                ("dx", wintypes.LONG),
                ("dy", wintypes.LONG),
                ("mouseData", wintypes.DWORD),
                ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD),
                ("dwExtraInfo", ctypes.c_size_t),
            ]

        class _INPUTUNION(ctypes.Union):
            _fields_ = [("mi", _MOUSEINPUT)]

        class _INPUT(ctypes.Structure):
            _fields_ = [("type", wintypes.DWORD), ("union", _INPUTUNION)]

        down = _INPUT(type=INPUT_MOUSE, union=_INPUTUNION(mi=_MOUSEINPUT(0, 0, 0, MOUSEEVENTF_LEFTDOWN, 0, 0)))
        up = _INPUT(type=INPUT_MOUSE, union=_INPUTUNION(mi=_MOUSEINPUT(0, 0, 0, MOUSEEVENTF_LEFTUP, 0, 0)))
        user32 = ctypes.windll.user32
        user32.SendInput(1, ctypes.byref(down), ctypes.sizeof(_INPUT))
        time.sleep(0.025)
        user32.SendInput(1, ctypes.byref(up), ctypes.sizeof(_INPUT))
    except Exception:
        pass


def is_nms_foreground() -> bool:
    return _win_is_nms_foreground()


@dataclass
class BridgeState:
    quick_menu_open: bool = False
    quick_menu_expires_at: float = 0.0
    chat_typing_active: bool = False
    chat_expires_at: float = 0.0


class QuickMenuInputBridge:
    """Thread-safe NMS-scoped Enter/Space -> Left-Mouse-Click bridge with smart X state machine."""

    QUICK_MENU_TIMEOUT_S = 15.0
    CHAT_GUARD_TIMEOUT_S = 10.0

    def __init__(
        self,
        *,
        mode: str = "smart_x",
        keys: str = "enter_space",
        fg_checker: Callable[[], bool] | None = None,
        key_state_fn: Callable[[int], bool] | None = None,
        click_sender: Callable[[], None] | None = None,
        clock_fn: Callable[[], float] | None = None,
        on_toggle_hotkey: Callable[[bool], None] | None = None,
    ) -> None:
        self.mode = mode if mode in ("smart_x", "enter_always") else "smart_x"
        self.keys = keys if keys in ("enter_space", "enter_only", "space_only") else "enter_space"
        self._fg_checker = fg_checker or _win_is_nms_foreground
        self._key_state_fn = key_state_fn or _win_is_key_down
        self._click_sender = click_sender or _win_send_left_click
        self._clock_fn = clock_fn or time.monotonic
        self._on_toggle_hotkey = on_toggle_hotkey

        self.state = BridgeState()
        self._prev_keys: dict[int, bool] = {}
        self._stop_evt = threading.Event()
        self._thread: threading.Thread | None = None
        self._paused_by_hotkey = False
        self.clicks_sent = 0

    @property
    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def configure(self, *, mode: str | None = None, keys: str | None = None) -> None:
        if mode in ("smart_x", "enter_always"):
            self.mode = mode
        if keys in ("enter_space", "enter_only", "space_only"):
            self.keys = keys

    def _edge_pressed(self, vk: int) -> bool:
        cur = bool(self._key_state_fn(vk))
        prev = self._prev_keys.get(vk, False)
        self._prev_keys[vk] = cur
        return cur and not prev

    def step_once(self) -> bool:
        """Execute one deterministic poll step. Returns True if a click was dispatched."""
        now = self._clock_fn()
        if not self._fg_checker():
            self.state.quick_menu_open = False
            self.state.chat_typing_active = False
            # Keep edge tracking clean when unfocused
            for vk in (VK_X, VK_RETURN, VK_SPACE, VK_ESCAPE, VK_RBUTTON):
                self._prev_keys[vk] = bool(self._key_state_fn(vk))
            return False

        # Sample edges
        ctrl = bool(self._key_state_fn(VK_CONTROL))
        shift = bool(self._key_state_fn(VK_SHIFT))
        x_edge = self._edge_pressed(VK_X)
        enter_edge = self._edge_pressed(VK_RETURN)
        space_edge = self._edge_pressed(VK_SPACE)
        esc_edge = self._edge_pressed(VK_ESCAPE)
        rmb_edge = self._edge_pressed(VK_RBUTTON)

        # Emergency hotkey: Ctrl+Shift+X toggles active/paused state
        if x_edge and ctrl and shift:
            self._paused_by_hotkey = not self._paused_by_hotkey
            self.state.quick_menu_open = False
            if self._on_toggle_hotkey is not None:
                self._on_toggle_hotkey(not self._paused_by_hotkey)
            return False

        if self._paused_by_hotkey:
            return False

        # Expire timers
        if self.state.quick_menu_open and now >= self.state.quick_menu_expires_at:
            self.state.quick_menu_open = False
        if self.state.chat_typing_active and now >= self.state.chat_expires_at:
            self.state.chat_typing_active = False

        if esc_edge or rmb_edge:
            self.state.quick_menu_open = False
            self.state.chat_typing_active = False
            return False

        if self.mode == "enter_always":
            allow_space = self.keys in ("enter_space", "space_only")
            allow_enter = self.keys in ("enter_space", "enter_only")
            if (allow_enter and enter_edge) or (allow_space and space_edge):
                self._click_sender()
                self.clicks_sent += 1
                return True
            return False

        # smart_x mode: arm only after plain X while not typing chat
        if x_edge and not ctrl and not shift and not self.state.chat_typing_active:
            self.state.quick_menu_open = True
            self.state.quick_menu_expires_at = now + self.QUICK_MENU_TIMEOUT_S
            return False

        if self.state.quick_menu_open:
            allow_enter = self.keys in ("enter_space", "enter_only")
            allow_space = self.keys in ("enter_space", "space_only")
            if (allow_enter and enter_edge) or (allow_space and space_edge):
                self._click_sender()
                self.clicks_sent += 1
                # Refresh window briefly so submenu clicks continue seamlessly
                self.state.quick_menu_expires_at = now + self.QUICK_MENU_TIMEOUT_S
                return True
            return False

        # Not in Quick Menu: Enter starts/ends chat guard so typing X in chat doesn't arm click bridge
        if enter_edge:
            if self.state.chat_typing_active:
                self.state.chat_typing_active = False
            else:
                self.state.chat_typing_active = True
                self.state.chat_expires_at = now + self.CHAT_GUARD_TIMEOUT_S
        return False

    def _run_loop(self) -> None:
        while not self._stop_evt.is_set():
            try:
                self.step_once()
            except Exception:
                pass
            self._stop_evt.wait(0.012)

    def start(self) -> bool:
        if self.is_running:
            return True
        if sys.platform != "win32" and self._fg_checker is _win_is_nms_foreground:
            emit("INFO", linux_bridge_hint())
            return False
        self._paused_by_hotkey = False
        self._stop_evt.clear()
        self._thread = threading.Thread(target=self._run_loop, name="OwlNMS-QuickMenuBridge", daemon=True)
        self._thread.start()
        emit("OK", f"Started Quick-Menu Confirm Bridge (mode={self.mode}, keys={self.keys})")
        return True

    def stop(self) -> None:
        self._stop_evt.set()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=0.5)
        self._thread = None
        self.state.quick_menu_open = False
        self.state.chat_typing_active = False
        emit("INFO", "Stopped Quick-Menu Confirm Bridge.")
