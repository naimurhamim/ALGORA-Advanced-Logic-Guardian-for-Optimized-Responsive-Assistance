# -*- coding: utf-8 -*-
"""
A.L.G.O.R.A 2.2 -- Physical Input Takeover Guard, Double-Esc Killswitch & Tagged SendInput
Inspired by DeskDive: stamps synthetic ALGORA mouse/keyboard events with `ALGORA_INPUT_TAG`
(`dwExtraInfo`) so listen-only WH_MOUSE_LL / WH_KEYBOARD_LL hooks distinguish human physical input
from agent input, pausing automation the instant the user moves the mouse or double-taps Esc.
(Zero Emojis)
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import os
import threading
import time
from typing import Callable

from utils.logger import log

ALGORA_INPUT_TAG = 0x414C4752  # "ALGR"

_WH_KEYBOARD_LL = 13
_WH_MOUSE_LL = 14
_WM_QUIT = 0x0012
_WM_KEYDOWN = 0x0100
_WM_SYSKEYDOWN = 0x0104
_WM_MOUSEMOVE = 0x0200
_WM_LBUTTONDOWN = 0x0201
_WM_RBUTTONDOWN = 0x0204
_WM_MBUTTONDOWN = 0x0207
_WM_MOUSEWHEEL = 0x020A
_VK_ESCAPE = 0x1B

_LLMHF_INJECTED = 0x00000001
_LLMHF_LOWER_IL_INJECTED = 0x00000002
_LLKHF_INJECTED = 0x00000010
_LLKHF_LOWER_IL_INJECTED = 0x00000002

_INPUT_MOUSE = 0
_MOUSEEVENTF_MOVE = 0x0001
_MOUSEEVENTF_LEFTDOWN = 0x0002
_MOUSEEVENTF_LEFTUP = 0x0004
_MOUSEEVENTF_RIGHTDOWN = 0x0008
_MOUSEEVENTF_RIGHTUP = 0x0010
_MOUSEEVENTF_ABSOLUTE = 0x8000
_MOUSEEVENTF_VIRTUALDESK = 0x4000

_SM_XVIRTUALSCREEN = 76
_SM_YVIRTUALSCREEN = 77
_SM_CXVIRTUALSCREEN = 78
_SM_CYVIRTUALSCREEN = 79


def is_physical_input(flags: int, extra_info: int, injected_mask: int) -> bool:
    """Return True strictly for non-synthetic physical human hardware input."""
    if int(extra_info) == ALGORA_INPUT_TAG:
        return False
    if int(flags) & int(injected_mask):
        return False
    return True


class TakeoverState:
    """
    Pure state machine tracking physical mouse deadband, keyboard presses,
    and Double-Esc killswitch while ignoring synthetic agent events.
    """

    def __init__(self, mouse_deadband_px: int = 28, double_esc_window_sec: float = 0.75):
        self.mouse_deadband_px = max(4, int(mouse_deadband_px))
        self.double_esc_window_sec = max(0.15, float(double_esc_window_sec))
        self._lock = threading.Lock()
        self._baseline: tuple[int, int] | None = None
        self._last_esc_ts: float = -1.0
        self.triggered = False
        self.reason = ""
        self.killswitch = False

    def reset(self):
        with self._lock:
            self._baseline = None
            self._last_esc_ts = -1.0
            self.triggered = False
            self.reason = ""
            self.killswitch = False

    def on_mouse_move(self, x: int, y: int, *, physical: bool) -> bool:
        with self._lock:
            if not physical:
                # Synthetic pointer jumps update baseline cleanly without triggering takeover
                self._baseline = (int(x), int(y))
                return False
            if self._baseline is None:
                self._baseline = (int(x), int(y))
                return False
            bx, by = self._baseline
            dist_sq = (int(x) - bx) ** 2 + (int(y) - by) ** 2
            if dist_sq >= (self.mouse_deadband_px ** 2):
                if not self.triggered:
                    self.triggered = True
                    self.reason = "physical_mouse_move"
                return True
            return False

    def on_mouse_click(self, *, physical: bool) -> bool:
        if not physical:
            return False
        with self._lock:
            if not self.triggered:
                self.triggered = True
                self.reason = "physical_mouse_click"
            return True

    def on_key_down(self, vk_code: int, *, physical: bool, now: float | None = None) -> bool:
        if not physical:
            return False
        t = time.monotonic() if now is None else float(now)
        with self._lock:
            if int(vk_code) == _VK_ESCAPE:
                if self._last_esc_ts > 0 and (t - self._last_esc_ts) <= self.double_esc_window_sec:
                    self.triggered = True
                    self.killswitch = True
                    self.reason = "double_escape"
                    return True
                self._last_esc_ts = t
                self.triggered = True
                self.reason = "physical_escape"
                return True
            if not self.triggered:
                self.triggered = True
                self.reason = "physical_key"
            return True


class _MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class _KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class _HARDWAREINPUT(ctypes.Structure):
    _fields_ = [
        ("uMsg", wintypes.DWORD),
        ("wParamL", wintypes.WORD),
        ("wParamH", wintypes.WORD),
    ]


class _INPUT_UNION(ctypes.Union):
    _fields_ = [("mi", _MOUSEINPUT), ("ki", _KEYBDINPUT), ("hi", _HARDWAREINPUT)]


class _INPUT(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [("type", wintypes.DWORD), ("u", _INPUT_UNION)]


def _to_abs_virtual_coords(x: int, y: int) -> tuple[int, int]:
    user32 = ctypes.windll.user32
    vx = int(user32.GetSystemMetrics(_SM_XVIRTUALSCREEN))
    vy = int(user32.GetSystemMetrics(_SM_YVIRTUALSCREEN))
    vw = max(1, int(user32.GetSystemMetrics(_SM_CXVIRTUALSCREEN)))
    vh = max(1, int(user32.GetSystemMetrics(_SM_CYVIRTUALSCREEN)))
    nx = int(round(((int(x) - vx) * 65535) / max(1, vw - 1)))
    ny = int(round(((int(y) - vy) * 65535) / max(1, vh - 1)))
    return max(0, min(65535, nx)), max(0, min(65535, ny))


def tagged_click(x: int, y: int, button: str = "left", clicks: int = 1) -> bool:
    """
    Move & click at screen coordinates (x, y) stamping `ALGORA_INPUT_TAG` into `dwExtraInfo`
    so the active TakeoverMonitor knows the event came from ALGORA, not the physical user.
    """
    btn = (button or "left").strip().lower()
    if os.name == "nt":
        try:
            nx, ny = _to_abs_virtual_coords(x, y)
            down_f = _MOUSEEVENTF_RIGHTDOWN if btn == "right" else _MOUSEEVENTF_LEFTDOWN
            up_f = _MOUSEEVENTF_RIGHTUP if btn == "right" else _MOUSEEVENTF_LEFTUP
            move_f = _MOUSEEVENTF_MOVE | _MOUSEEVENTF_ABSOLUTE | _MOUSEEVENTF_VIRTUALDESK

            events: list[_INPUT] = []
            mv = _INPUT()
            mv.type = _INPUT_MOUSE
            mv.mi = _MOUSEINPUT(nx, ny, 0, move_f, 0, ALGORA_INPUT_TAG)
            events.append(mv)
            for _ in range(max(1, int(clicks))):
                dn = _INPUT()
                dn.type = _INPUT_MOUSE
                dn.mi = _MOUSEINPUT(nx, ny, 0, down_f | _MOUSEEVENTF_ABSOLUTE | _MOUSEEVENTF_VIRTUALDESK, 0, ALGORA_INPUT_TAG)
                up = _INPUT()
                up.type = _INPUT_MOUSE
                up.mi = _MOUSEINPUT(nx, ny, 0, up_f | _MOUSEEVENTF_ABSOLUTE | _MOUSEEVENTF_VIRTUALDESK, 0, ALGORA_INPUT_TAG)
                events.extend((dn, up))

            arr = (_INPUT * len(events))(*events)
            sent = ctypes.windll.user32.SendInput(len(events), arr, ctypes.sizeof(_INPUT))
            if sent == len(events):
                return True
        except Exception as e:
            log(f"[InputGuard] SendInput click fallback ({e})", "DEBUG")

    try:
        import pyautogui

        pyautogui.click(int(x), int(y), clicks=max(1, int(clicks)), button=btn)
        return True
    except Exception:
        return False


def tagged_double_click(x: int, y: int) -> bool:
    return tagged_click(x, y, button="left", clicks=2)


def _is_headless_qt() -> bool:
    plat = (os.getenv("QT_QPA_PLATFORM", "") or "").strip().lower()
    return plat in ("offscreen", "minimal")


class _KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [
        ("vkCode", wintypes.DWORD),
        ("scanCode", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class _MSLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [
        ("pt", wintypes.POINT),
        ("mouseData", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class TakeoverMonitor:
    """
    Scoped context manager attaching listen-only Win32 low-level mouse/keyboard hooks while
    multi-step UI automation runs. Automatically disables in headless/non-Windows tests.
    """

    def __init__(
        self,
        enabled: bool = True,
        mouse_deadband_px: int = 28,
        on_takeover: Callable[[str], None] | None = None,
    ):
        self.enabled = bool(enabled) and (os.name == "nt") and (not _is_headless_qt())
        self.state = TakeoverState(mouse_deadband_px=mouse_deadband_px)
        self._on_takeover = on_takeover
        self._thread: threading.Thread | None = None
        self._thread_id: int = 0
        self._ready = threading.Event()
        self._stop_req = threading.Event()
        self._fired_cb = False

    @property
    def triggered(self) -> bool:
        return self.state.triggered

    @property
    def reason(self) -> str:
        return self.state.reason

    def _notify_once(self):
        if not self._fired_cb and self.state.triggered and callable(self._on_takeover):
            self._fired_cb = True
            try:
                self._on_takeover(self.state.reason)
            except Exception:
                pass

    def _hook_loop(self):
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        self._thread_id = int(kernel32.GetCurrentThreadId())

        LRESULT = ctypes.c_ssize_t
        HOOKPROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)

        def _kb_proc(n_code, w_param, l_param):
            if n_code >= 0 and w_param in (_WM_KEYDOWN, _WM_SYSKEYDOWN) and l_param:
                st = ctypes.cast(l_param, ctypes.POINTER(_KBDLLHOOKSTRUCT)).contents
                phys = is_physical_input(st.flags, st.dwExtraInfo, _LLKHF_INJECTED | _LLKHF_LOWER_IL_INJECTED)
                if self.state.on_key_down(st.vkCode, physical=phys):
                    self._notify_once()
            return user32.CallNextHookEx(None, n_code, w_param, l_param)

        def _ms_proc(n_code, w_param, l_param):
            if n_code >= 0 and l_param:
                st = ctypes.cast(l_param, ctypes.POINTER(_MSLLHOOKSTRUCT)).contents
                phys = is_physical_input(st.flags, st.dwExtraInfo, _LLMHF_INJECTED | _LLMHF_LOWER_IL_INJECTED)
                if w_param == _WM_MOUSEMOVE:
                    if self.state.on_mouse_move(st.pt.x, st.pt.y, physical=phys):
                        self._notify_once()
                elif w_param in (_WM_LBUTTONDOWN, _WM_RBUTTONDOWN, _WM_MBUTTONDOWN, _WM_MOUSEWHEEL):
                    if self.state.on_mouse_click(physical=phys):
                        self._notify_once()
            return user32.CallNextHookEx(None, n_code, w_param, l_param)

        cb_kb = HOOKPROC(_kb_proc)
        cb_ms = HOOKPROC(_ms_proc)
        h_kb = user32.SetWindowsHookExW(_WH_KEYBOARD_LL, cb_kb, None, 0)
        h_ms = user32.SetWindowsHookExW(_WH_MOUSE_LL, cb_ms, None, 0)
        self._ready.set()

        msg = wintypes.MSG()
        try:
            while not self._stop_req.is_set():
                gm = user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
                if gm <= 0:
                    break
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))
        finally:
            if h_kb:
                user32.UnhookWindowsHookEx(h_kb)
            if h_ms:
                user32.UnhookWindowsHookEx(h_ms)

    def start(self):
        if not self.enabled:
            return self
        self.state.reset()
        self._fired_cb = False
        self._stop_req.clear()
        self._ready.clear()
        self._thread = threading.Thread(target=self._hook_loop, daemon=True)
        self._thread.start()
        self._ready.wait(timeout=0.35)
        return self

    def stop(self):
        self._stop_req.set()
        if os.name == "nt" and self._thread_id:
            try:
                ctypes.windll.user32.PostThreadMessageW(wintypes.DWORD(self._thread_id), _WM_QUIT, 0, 0)
            except Exception:
                pass
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=0.4)
        self._thread = None
        self._thread_id = 0

    def __enter__(self) -> "TakeoverMonitor":
        return self.start()

    def __exit__(self, *_args):
        self.stop()
