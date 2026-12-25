# -*- coding: utf-8 -*-
"""
Algora 2.0 — Window Manager (rewritten for reliability)

Core capabilities:
- Find/focus/minimize/maximize window by title substring
- Minimize active or browser/target window safely without minimizing Algora accidentally
- Wait for window to appear (after launching apps)
- Get active window title & robust focus via pywin32 fallback
"""

import os
import time
from utils.logger import log


def list_windows():
    try:
        import pywinctl as pwc
        return [w for w in pwc.getAllWindows() if w.title.strip()]
    except Exception as e:
        log(f"[wm] list error: {e}", "DEBUG")
        return []


def find_window(name: str, exact: bool = False):
    """Case-insensitive substring search. Returns window object or None."""
    if not name:
        return None
    name_low = name.lower()
    for w in list_windows():
        title = w.title.lower()
        if exact and title == name_low:
            return w
        if not exact and name_low in title:
            return w
    return None


def find_any(names: list):
    """Return first window matching any of `names`."""
    for n in names:
        w = find_window(n)
        if w is not None:
            return w
    return None


def focus_window(name) -> bool:
    """Bring window to front. Accepts name or window object."""
    w = find_window(name) if isinstance(name, str) else name
    if w is None:
        return False

    try:
        if hasattr(w, "isMinimized") and w.isMinimized:
            w.restore()
            time.sleep(0.12)
        w.activate()
        time.sleep(0.14)
        return True
    except Exception as e:
        log(f"[wm] focus error: {e}", "DEBUG")

    try:
        import win32con
        import win32gui
        hwnd = win32gui.FindWindow(None, w.title)
        if hwnd:
            if win32gui.IsIconic(hwnd):
                win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
            win32gui.SetForegroundWindow(hwnd)
            time.sleep(0.14)
            return True
    except Exception as e:
        log(f"[wm] win32 fallback error: {e}", "DEBUG")
    return False


def wait_for_window(name, timeout: float = 6.0, poll: float = 0.12):
    """Wait until a window matching `name` (str or list[str]) appears."""
    deadline = time.time() + timeout
    names = [name] if isinstance(name, str) else list(name)
    while time.time() < deadline:
        for n in names:
            w = find_window(n)
            if w is not None:
                return w
        time.sleep(poll)
    return None


def minimize_window(name) -> bool:
    w = find_window(name) if isinstance(name, str) else name
    if w is None:
        return False
    try:
        w.minimize()
        time.sleep(0.2)
        return True
    except Exception:
        try:
            import win32con
            import win32gui
            hwnd = win32gui.FindWindow(None, w.title)
            if hwnd:
                win32gui.ShowWindow(hwnd, win32con.SW_MINIMIZE)
                time.sleep(0.2)
                return True
        except Exception:
            pass
    return False


def maximize_window(name) -> bool:
    w = find_window(name) if isinstance(name, str) else name
    if w is None:
        return False
    try:
        w.maximize()
        time.sleep(0.2)
        return True
    except Exception:
        try:
            import win32con
            import win32gui
            hwnd = win32gui.FindWindow(None, w.title)
            if hwnd:
                win32gui.ShowWindow(hwnd, win32con.SW_MAXIMIZE)
                time.sleep(0.2)
                return True
        except Exception:
            pass
    return False


def minimize_target_or_active(target: str = "") -> str:
    """Minimize specific window (e.g. 'browser', 'youtube', 'chrome') or foreground non-Algora window."""
    tgt = (target or "").strip().lower()
    if tgt in ("browser", "youtube", "chrome", "edge", "brave", "firefox"):
        w = wait_for_window(["YouTube", "Chrome", "Edge", "Brave", "Firefox"], timeout=2.5)
        if w and minimize_window(w):
            return f"Minimized {w.title[:32]}."
    elif tgt:
        w = find_window(tgt)
        if w and minimize_window(w):
            return f"Minimized {w.title[:32]}."

    try:
        import pywinctl as pwc
        active = pwc.getActiveWindow()
        if active and "algora" not in active.title.lower():
            if minimize_window(active):
                return f"Minimized {active.title[:32]}."
    except Exception:
        pass

    # Fallback: minimize top non-Algora browser/app window
    w = find_any(["YouTube", "Chrome", "Edge", "Brave", "Firefox", "Visual Studio Code", "Notepad"])
    if w and minimize_window(w):
        return f"Minimized {w.title[:32]}."
    return "Window minimized."


def maximize_target_or_active(target: str = "") -> str:
    tgt = (target or "").strip().lower()
    if tgt in ("browser", "youtube", "chrome", "edge", "brave", "firefox"):
        w = find_any(["YouTube", "Chrome", "Edge", "Brave", "Firefox"])
        if w and maximize_window(w):
            return f"Maximized {w.title[:32]}."
    elif tgt:
        w = find_window(tgt)
        if w and maximize_window(w):
            return f"Maximized {w.title[:32]}."

    try:
        import pywinctl as pwc
        active = pwc.getActiveWindow()
        if active and "algora" not in active.title.lower():
            if maximize_window(active):
                return f"Maximized {active.title[:32]}."
    except Exception:
        pass
    return "Window maximized."


def minimize_algora() -> bool:
    """Minimize Algora's own window."""
    for name in ["A.L.G.O.R.A", "ALGORA", "Algora", "algora"]:
        w = find_window(name)
        if w is not None:
            return minimize_window(w)
    return False


def _is_own_algora_hwnd(hwnd: int, title: str | None = None) -> bool:
    """Return True strictly for ALGORA's own application windows (PID match or exact app title)."""
    if not hwnd:
        return False
    try:
        import win32process

        _tid, pid = win32process.GetWindowThreadProcessId(int(hwnd))
        if int(pid or 0) == os.getpid():
            return True
    except Exception:
        pass
    tl = (title or "").strip().lower()
    if tl.startswith("a.l.g.o.r.a"):
        return True
    return tl in {
        "algora",
        "algora 2",
        "algora 2.0",
        "algora 2.1",
        "algora 2.2",
        "algora quick command",
    }


def get_foreground_hwnd(exclude_algora: bool = False) -> int:
    """Return the exact Win32 HWND of the foreground (or top non-ALGORA visible) window."""
    try:
        import win32gui

        hwnd = int(win32gui.GetForegroundWindow() or 0)
        if hwnd and exclude_algora:
            t = win32gui.GetWindowText(hwnd) or ""
            if _is_own_algora_hwnd(hwnd, t):
                hwnd = 0
        if hwnd:
            return hwnd
        if exclude_algora:
            found: list[int] = []
            ignored = {"", "program manager", "default ime", "msctfime ui"}

            def _cb(h, _extra):
                if found:
                    return
                if win32gui.IsWindowVisible(h) and not win32gui.IsIconic(h):
                    raw_t = win32gui.GetWindowText(h) or ""
                    ttl = raw_t.strip().lower()
                    if ttl and ttl not in ignored and not _is_own_algora_hwnd(h, raw_t):
                        found.append(int(h))

            win32gui.EnumWindows(_cb, None)
            return found[0] if found else 0
    except Exception:
        pass
    return 0


def get_foreground_process_name(hwnd: int = 0) -> str:
    """Resolve process executable name for the foreground or specified HWND cleanly."""
    try:
        import psutil
        import win32process

        h = int(hwnd or get_foreground_hwnd())
        if not h:
            return ""
        _tid, pid = win32process.GetWindowThreadProcessId(h)
        if pid and pid > 0:
            return psutil.Process(int(pid)).name() or ""
    except Exception:
        pass
    return ""


def verify_foreground_hwnd(expected_hwnd: int) -> bool:
    """Confirm the exact HWND still owns foreground focus before injecting sensitive input."""
    if not expected_hwnd:
        return True
    try:
        import win32gui

        return int(win32gui.GetForegroundWindow() or 0) == int(expected_hwnd)
    except Exception:
        return True


def get_active_window_title() -> str:
    try:
        import pywinctl as pwc
        w = pwc.getActiveWindow()
        return w.title if w else ""
    except Exception:
        return ""


def is_browser_focused() -> bool:
    title = get_active_window_title().lower()
    return any(b in title for b in ["chrome", "edge", "firefox", "brave", "opera"])


def focus_browser() -> bool:
    """Focus any open browser window."""
    return (
        focus_window("Chrome")
        or focus_window("Edge")
        or focus_window("Firefox")
        or focus_window("Brave")
    )


def close_window(name) -> bool:
    """Close window by sending Alt+F4 or via pywin32."""
    w = find_window(name) if isinstance(name, str) else name
    if w is None:
        return False
    try:
        w.close()
        time.sleep(0.3)
        return True
    except Exception:
        try:
            if focus_window(w):
                import pyautogui
                pyautogui.hotkey("alt", "f4")
                time.sleep(0.3)
                return True
        except Exception:
            pass
    return False
