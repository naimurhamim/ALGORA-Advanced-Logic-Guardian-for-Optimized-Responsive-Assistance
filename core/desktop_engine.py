# -*- coding: utf-8 -*-
"""
A.L.G.O.R.A 2.2 -- High-Speed Desktop Capture, FrameGate, GroundingCache,
0-Token ROI Verifier, Windows UI Automation (UIA), and Display Capture Exclusion.
DeskDive-inspired pure-local computer-use engine built for Windows 10/11 (0 CUDA / 0 API).
(Zero Emojis)
"""

from __future__ import annotations

from collections import OrderedDict, deque
import ctypes
from ctypes import wintypes
import hashlib
import io
import os
import re
import threading
import time
from typing import Any

from PIL import Image, ImageChops, ImageStat
from rapidfuzz import fuzz

from config import DATA_DIR
from utils.logger import log

# Prevent comtypes from trying to write generated typelib wrappers into frozen read-only Program Files
_COMTYPES_GEN_DIR = os.path.join(DATA_DIR, "comtypes_gen")
_uia_init_lock = threading.Lock()
_uia_mod_cache: Any = None
_uia_tls = threading.local()
_mss_tls = threading.local()

_WDA_EXCLUDEFROMCAPTURE = 0x11

_PROTECTED_FIELD_TOKENS = (
    "password",
    "passcode",
    "passphrase",
    "pin code",
    "pin number",
    "atm pin",
    "cvv",
    "cvc",
    "secret",
    "api key",
    "token",
    "পাসওয়ার্ড",
    "পাসওয়ার্ড",
    "পিন নম্বর",
)

# UI Automation ControlType IDs (WinUser / UIAutomationClient.h)
_UIA_CONTROL_ROLE_NAMES: dict[int, str] = {
    50000: "Button",
    50001: "Calendar",
    50002: "CheckBox",
    50003: "ComboBox",
    50004: "Edit",
    50005: "Hyperlink",
    50006: "Image",
    50007: "ListItem",
    50008: "List",
    50009: "Menu",
    50010: "MenuBar",
    50011: "MenuItem",
    50012: "ProgressBar",
    50013: "RadioButton",
    50014: "ScrollBar",
    50015: "Slider",
    50016: "Spinner",
    50017: "StatusBar",
    50018: "Tab",
    50019: "TabItem",
    50020: "Text",
    50021: "ToolBar",
    50022: "ToolTip",
    50023: "Tree",
    50024: "TreeItem",
    50025: "Custom",
    50026: "Group",
    50027: "Thumb",
    50028: "DataGrid",
    50029: "DataItem",
    50030: "Document",
    50031: "SplitButton",
    50032: "Window",
    50033: "Pane",
    50034: "Header",
    50035: "HeaderItem",
    50036: "Table",
    50037: "TitleBar",
    50038: "Separator",
}

_UIA_CLICKABLE_TYPES = {
    50000,  # Button
    50002,  # CheckBox
    50003,  # ComboBox
    50004,  # Edit
    50005,  # Hyperlink
    50007,  # ListItem
    50011,  # MenuItem
    50013,  # RadioButton
    50018,  # Tab
    50019,  # TabItem
    50024,  # TreeItem
    50029,  # DataItem
    50031,  # SplitButton
}


def capture_fast() -> Image.Image:
    """Sub-15ms primary monitor capture reusing thread-local mss handle cleanly."""
    try:
        import mss

        sct = getattr(_mss_tls, "sct", None)
        if sct is None:
            sct = mss.mss()
            _mss_tls.sct = sct
        mon_idx = 1 if len(sct.monitors) > 1 else 0
        raw = sct.grab(sct.monitors[mon_idx])
        return Image.frombytes("RGB", raw.size, raw.bgra, "raw", "BGRX")
    except Exception:
        # Reset potentially stale mss handle and fall back cleanly
        _mss_tls.sct = None
        try:
            import mss

            with mss.mss() as fresh_sct:
                mon_idx = 1 if len(fresh_sct.monitors) > 1 else 0
                raw = fresh_sct.grab(fresh_sct.monitors[mon_idx])
                return Image.frombytes("RGB", raw.size, raw.bgra, "raw", "BGRX")
        except Exception as e:
            log(f"[DesktopEngine] mss capture fallback ({e})", "DEBUG")
            import pyautogui

            return pyautogui.screenshot()


def downscale_fast(img: Image.Image, max_edge: int = 1280) -> tuple[Image.Image, int, int, int, int]:
    """Fast aspect-preserving downscale returning (resized_img, rw, rh, ow, oh)."""
    ow, oh = img.size
    if ow <= max_edge and oh <= max_edge:
        return img, ow, oh, ow, oh
    scale = min(max_edge / max(1, ow), max_edge / max(1, oh))
    rw = max(1, int(round(ow * scale)))
    rh = max(1, int(round(oh * scale)))
    resized = img.resize((rw, rh), Image.Resampling.BILINEAR)
    return resized, rw, rh, ow, oh


def encode_jpeg_fast(img: Image.Image, quality: int = 75) -> bytes:
    """Encode PIL Image into compact RGB JPEG bytes for transport."""
    if img.mode != "RGB":
        img = img.convert("RGB")
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=int(quality), optimize=False)
    return buf.getvalue()


def compute_frame_digest(img: Image.Image) -> str:
    """Fast 16-char content digest over downscaled 96x60 grayscale thumbnail (0ms overhead)."""
    thumb = img.convert("L").resize((96, 60), Image.Resampling.BILINEAR)
    return hashlib.blake2b(thumb.tobytes(), digest_size=8).hexdigest()


class FrameGate:
    """
    96x60 grayscale visual change gate: skips redundant identical frames
    while guaranteeing a fresh heartbeat frame every `heartbeat_s` seconds.
    """

    THUMB_SIZE = (96, 60)

    def __init__(self, threshold: float = 1.5, heartbeat_s: float = 2.0):
        self.threshold = float(threshold)
        self.heartbeat_s = float(heartbeat_s)
        self.last_thumb: Image.Image | None = None
        self.last_kept_t: float | None = None
        self.last_digest: str = ""

    def check(self, img: Image.Image, now: float | None = None) -> tuple[bool, bool, float, str]:
        """Return (keep, changed, diff_score, digest)."""
        t = time.monotonic() if now is None else float(now)
        thumb = img.convert("L").resize(self.THUMB_SIZE, Image.Resampling.BILINEAR)
        digest = hashlib.blake2b(thumb.tobytes(), digest_size=8).hexdigest()
        if self.last_thumb is None:
            score = 255.0
        else:
            score = float(ImageStat.Stat(ImageChops.difference(self.last_thumb, thumb)).mean[0])
        changed = score >= self.threshold
        heartbeat = self.last_kept_t is None or (t - self.last_kept_t) >= self.heartbeat_s
        keep = changed or heartbeat
        if keep:
            self.last_thumb = thumb
            self.last_kept_t = t
            self.last_digest = digest
        return keep, changed, round(score, 3), digest

    def reset(self):
        self.last_thumb = None
        self.last_kept_t = None
        self.last_digest = ""


def verify_roi_changed(
    before_img: Image.Image | None,
    after_img: Image.Image | None,
    roi: tuple[int, int, int, int] | None = None,
    threshold: float = 1.8,
    before_hwnd: int = 0,
    after_hwnd: int = 0,
) -> dict[str, Any]:
    """
    Zero-token post-action verifier: checks whether foreground window changed OR target ROI changed pixels.
    roi is (x1, y1, x2, y2).
    """
    if before_hwnd and after_hwnd and before_hwnd != after_hwnd:
        return {"verdict": "confirmed", "reason": "foreground_window_changed", "diff_score": 255.0}

    if before_img is None or after_img is None:
        return {"verdict": "uncertain", "reason": "missing_frame", "diff_score": 0.0}

    try:
        b = before_img.convert("L")
        a = after_img.convert("L")
        if roi is not None and len(roi) == 4:
            x1, y1, x2, y2 = [int(v) for v in roi]
            bw, bh = b.size
            cw1, ch1 = max(0, min(bw - 1, x1)), max(0, min(bh - 1, y1))
            cw2, ch2 = max(cw1 + 1, min(bw, x2)), max(ch1 + 1, min(bh, y2))
            b = b.crop((cw1, ch1, cw2, ch2))
            a = a.crop((cw1, ch1, min(a.size[0], cw2), min(a.size[1], ch2)))
        if b.size != a.size:
            a = a.resize(b.size, Image.Resampling.BILINEAR)
        score = float(ImageStat.Stat(ImageChops.difference(b, a)).mean[0])
        if score >= float(threshold):
            return {"verdict": "confirmed", "reason": "roi_pixels_changed", "diff_score": round(score, 2)}
        return {"verdict": "unchanged", "reason": "roi_static", "diff_score": round(score, 2)}
    except Exception as e:
        return {"verdict": "uncertain", "reason": str(e), "diff_score": 0.0}


class GroundingCache:
    """Thread-safe LRU cache mapping (frame_digest, hwnd, normalized_query) -> resolved UI target."""

    def __init__(self, capacity: int = 32, ttl_sec: float = 60.0):
        self.capacity = max(4, int(capacity))
        self.ttl_sec = max(1.0, float(ttl_sec))
        self._lock = threading.Lock()
        self._items: OrderedDict[tuple[str, int, str], dict[str, Any]] = OrderedDict()
        self._hits = 0
        self._misses = 0

    @staticmethod
    def _norm_query(q: str) -> str:
        return re.sub(r"\s+", " ", (q or "").strip().lower())

    def get(self, frame_digest: str, hwnd: int, query: str, now: float | None = None) -> dict[str, Any] | None:
        key = (str(frame_digest or ""), int(hwnd or 0), self._norm_query(query))
        if not key[0] or not key[2]:
            with self._lock:
                self._misses += 1
            return None
        t = time.monotonic() if now is None else float(now)
        with self._lock:
            entry = self._items.get(key)
            if entry is None:
                self._misses += 1
                return None
            if (t - float(entry.get("ts", 0.0))) > self.ttl_sec:
                self._items.pop(key, None)
                self._misses += 1
                return None
            self._items.move_to_end(key)
            self._hits += 1
            return dict(entry["value"])

    def put(self, frame_digest: str, hwnd: int, query: str, value: dict[str, Any], now: float | None = None):
        key = (str(frame_digest or ""), int(hwnd or 0), self._norm_query(query))
        if not key[0] or not key[2]:
            return
        t = time.monotonic() if now is None else float(now)
        with self._lock:
            self._items[key] = {"value": dict(value), "ts": t}
            self._items.move_to_end(key)
            while len(self._items) > self.capacity:
                self._items.popitem(last=False)

    def clear(self):
        with self._lock:
            self._items.clear()
            self._hits = 0
            self._misses = 0

    def stats(self) -> dict[str, Any]:
        with self._lock:
            total = self._hits + self._misses
            rate = round((self._hits / total) * 100.0, 1) if total > 0 else 0.0
            return {
                "size": len(self._items),
                "capacity": self.capacity,
                "hits": self._hits,
                "misses": self._misses,
                "hit_rate_pct": rate,
            }


_GROUNDING_CACHE_SINGLETON: GroundingCache | None = None
_GROUNDING_CACHE_LOCK = threading.Lock()


def get_grounding_cache() -> GroundingCache:
    global _GROUNDING_CACHE_SINGLETON
    with _GROUNDING_CACHE_LOCK:
        if _GROUNDING_CACHE_SINGLETON is None:
            _GROUNDING_CACHE_SINGLETON = GroundingCache()
        return _GROUNDING_CACHE_SINGLETON


def is_protected_field_hint(name: str, is_password: bool = False) -> bool:
    """Return True when UIA metadata indicates a password, PIN, OTP, CVV, or secret field."""
    if is_password:
        return True
    low = (name or "").strip().lower()
    if not low:
        return False
    return any(tok in low for tok in _PROTECTED_FIELD_TOKENS)


def _get_uia_client():
    """Return thread-safe IUIAutomation instance on Windows without touching read-only app bundles."""
    global _uia_mod_cache
    if os.name != "nt":
        return None
    inst = getattr(_uia_tls, "client", None)
    if inst is not None:
        return inst
    try:
        import comtypes
        import comtypes.client

        try:
            comtypes.CoInitialize()
        except Exception:
            pass

        with _uia_init_lock:
            if _uia_mod_cache is None:
                os.makedirs(_COMTYPES_GEN_DIR, exist_ok=True)
                comtypes.client.gen_dir = _COMTYPES_GEN_DIR
                try:
                    import comtypes.gen as _cg

                    if hasattr(_cg, "__path__") and _COMTYPES_GEN_DIR not in _cg.__path__:
                        _cg.__path__.insert(0, _COMTYPES_GEN_DIR)
                except Exception:
                    pass
                _uia_mod_cache = comtypes.client.GetModule("UIAutomationCore.dll")

        client = comtypes.client.CreateObject(
            "{ff48dba4-60ef-4201-aa87-54103eef594e}",
            interface=_uia_mod_cache.IUIAutomation,
        )
        _uia_tls.client = client
        return client
    except Exception as e:
        log(f"[DesktopEngine] UIA unavailable ({e})", "DEBUG")
        return None


def _process_name_for_pid(pid: int) -> str:
    if not pid or pid <= 0:
        return ""
    try:
        import psutil

        return psutil.Process(int(pid)).name() or ""
    except Exception:
        return ""


def get_focused_entry() -> dict[str, Any]:
    """
    Inspect the currently focused OS element via Windows UIA.
    Explicitly separates `protected` (password/OTP/PIN) from `available=False` (Unavailable).
    """
    out = {
        "available": False,
        "name": "",
        "role": "",
        "control_type": 0,
        "is_password": False,
        "protected": False,
        "hwnd": 0,
        "process_name": "",
        "reason": "unavailable",
    }
    uia = _get_uia_client()
    if uia is None:
        return out
    try:
        el = uia.GetFocusedElement()
        if el is None:
            return out
        name = str(getattr(el, "CurrentName", "") or "").strip()
        ctype = int(getattr(el, "CurrentControlType", 0) or 0)
        is_pwd = bool(getattr(el, "CurrentIsPassword", 0))
        pid = int(getattr(el, "CurrentProcessId", 0) or 0)
        try:
            import win32gui

            hwnd = int(win32gui.GetForegroundWindow() or 0)
        except Exception:
            hwnd = 0
        prot = is_protected_field_hint(name, is_password=is_pwd)
        out.update({
            "available": True,
            "name": name,
            "role": _UIA_CONTROL_ROLE_NAMES.get(ctype, f"Control({ctype})"),
            "control_type": ctype,
            "is_password": is_pwd,
            "protected": prot,
            "hwnd": hwnd,
            "process_name": _process_name_for_pid(pid),
            "reason": "protected_field" if prot else "ok",
        })
        return out
    except Exception as e:
        out["reason"] = f"uia_error:{str(e)[:60]}"
        return out


def _virtual_screen_bounds() -> tuple[int, int, int, int]:
    if os.name != "nt":
        return (0, 0, 1920, 1080)
    try:
        user32 = ctypes.windll.user32
        vx = int(user32.GetSystemMetrics(76))
        vy = int(user32.GetSystemMetrics(77))
        vw = int(user32.GetSystemMetrics(78)) or 1920
        vh = int(user32.GetSystemMetrics(79)) or 1080
        return (vx, vy, vx + vw, vy + vh)
    except Exception:
        return (0, 0, 3840, 2160)


def snapshot_foreground_uia(
    hwnd: int | None = None,
    max_nodes: int = 120,
    max_depth: int = 10,
    timeout_sec: float = 0.65,
) -> dict[str, Any]:
    """
    Bounded Windows UIA semantic BFS snapshot of the active non-ALGORA window (0 API tokens).
    Never reads text values out of password/protected fields and filters off-screen ghost rects.
    """
    t0 = time.monotonic()
    res: dict[str, Any] = {
        "available": False,
        "hwnd": 0,
        "window_title": "",
        "nodes": [],
        "text": "",
        "elapsed_ms": 0.0,
    }
    uia = _get_uia_client()
    if uia is None:
        return res

    target_hwnd = int(hwnd or 0)
    win_title = ""
    if not target_hwnd:
        try:
            from tools.window_manager import get_foreground_hwnd
            import win32gui

            fg = get_foreground_hwnd(exclude_algora=True)
            if fg:
                target_hwnd = fg
                win_title = (win32gui.GetWindowText(fg) or "").strip()
        except Exception:
            pass
    elif os.name == "nt":
        try:
            import win32gui

            win_title = (win32gui.GetWindowText(target_hwnd) or "").strip()
        except Exception:
            pass

    if not target_hwnd:
        return res

    try:
        root_el = uia.ElementFromHandle(target_hwnd)
    except Exception:
        root_el = None
    if root_el is None:
        return res

    vx1, vy1, vx2, vy2 = _virtual_screen_bounds()
    walker = uia.ControlViewWalker
    deadline = t0 + max(0.1, float(timeout_sec))
    queue: deque[tuple[Any, int]] = deque([(root_el, 0)])
    nodes: list[dict[str, Any]] = []
    seen_labels: list[str] = []

    while queue and len(nodes) < max_nodes and time.monotonic() < deadline:
        el, depth = queue.popleft()
        if depth > max_depth:
            continue
        offscreen = False
        try:
            offscreen = bool(getattr(el, "CurrentIsOffscreen", 0))
            if (not offscreen) or depth <= 3:
                ctype = int(getattr(el, "CurrentControlType", 0) or 0)
                name = str(getattr(el, "CurrentName", "") or "").strip()
                is_pwd = bool(getattr(el, "CurrentIsPassword", 0))
                prot = is_protected_field_hint(name, is_password=is_pwd)
                rect = el.CurrentBoundingRectangle
                left, top, right, bottom = int(rect.left), int(rect.top), int(rect.right), int(rect.bottom)
                w, h = right - left, bottom - top
                on_screen = (
                    (not offscreen)
                    and w > 4
                    and h > 4
                    and right > vx1
                    and bottom > vy1
                    and left < vx2
                    and top < vy2
                )
                if depth > 0 and on_screen and (name or ctype in _UIA_CLICKABLE_TYPES):
                    safe_name = "[Protected Field]" if is_pwd else name
                    if safe_name:
                        nodes.append({
                            "name": safe_name,
                            "role": _UIA_CONTROL_ROLE_NAMES.get(ctype, f"Control({ctype})"),
                            "control_type": ctype,
                            "clickable": ctype in _UIA_CLICKABLE_TYPES,
                            "protected": prot,
                            "x": left,
                            "y": top,
                            "w": w,
                            "h": h,
                            "cx": left + w // 2,
                            "cy": top + h // 2,
                            "bounds": (left, top, right, bottom),
                        })
                        if safe_name not in seen_labels:
                            seen_labels.append(safe_name)
        except Exception:
            continue

        if depth < max_depth and ((not offscreen) or depth <= 3):
            try:
                ch = walker.GetFirstChildElement(el)
                hop = 0
                while ch is not None and hop < 60 and time.monotonic() < deadline:
                    queue.append((ch, depth + 1))
                    ch = walker.GetNextSiblingElement(ch)
                    hop += 1
            except Exception:
                pass

    res.update({
        "available": True,
        "hwnd": target_hwnd,
        "window_title": win_title,
        "nodes": nodes,
        "text": " | ".join(seen_labels[:60]),
        "elapsed_ms": round((time.monotonic() - t0) * 1000.0, 2),
    })
    return res


def find_uia_element(
    query: str,
    hwnd: int | None = None,
    threshold: int = 62,
    snapshot: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    """Resolve a visible clickable/named UI element via Windows UIA at 0 API tokens."""
    q_clean = re.sub(r"\s+", " ", (query or "").strip().lower())
    if not q_clean:
        return None
    snap = snapshot if snapshot is not None else snapshot_foreground_uia(hwnd=hwnd)
    nodes = list((snap or {}).get("nodes") or [])
    if not nodes:
        return None

    best_score = 0.0
    best_node: dict[str, Any] | None = None
    for node in nodes:
        label = str(node.get("name") or "").strip().lower()
        if not label or label == "[protected field]":
            continue
        if label == q_clean:
            score = 100.0
        elif label.startswith(q_clean) or q_clean in label:
            score = float(max(86, fuzz.WRatio(q_clean, label)))
        else:
            score = float(max(fuzz.partial_ratio(q_clean, label), fuzz.token_set_ratio(q_clean, label) * 0.94))

        if node.get("clickable"):
            score += 6.0
        if score > best_score:
            best_score = score
            best_node = node

    if best_node is None or best_score < float(threshold):
        return None
    out = dict(best_node)
    out["score"] = round(min(100.0, best_score), 1)
    out["hwnd"] = int((snap or {}).get("hwnd") or 0)
    return out


def exclude_window_from_capture(hwnd: int) -> bool:
    """
    Use Windows 10/11 SetWindowDisplayAffinity(WDA_EXCLUDEFROMCAPTURE) so ALGORA's
    floating overlay and quick bar do not pollute screenshots.
    """
    if os.name != "nt" or not hwnd:
        return False
    try:
        user32 = ctypes.windll.user32
        ok = bool(user32.SetWindowDisplayAffinity(wintypes.HWND(int(hwnd)), wintypes.DWORD(_WDA_EXCLUDEFROMCAPTURE)))
        if not ok:
            return False
        affinity = wintypes.DWORD(0)
        if user32.GetWindowDisplayAffinity(wintypes.HWND(int(hwnd)), ctypes.byref(affinity)):
            return int(affinity.value) == _WDA_EXCLUDEFROMCAPTURE
        return True
    except Exception:
        return False


def run_self_diagnostics() -> dict[str, Any]:
    """Run local zero-API capture, UIA, GroundingCache, and router readiness diagnostics."""
    t_cap0 = time.perf_counter()
    cap_ok = False
    cap_size = (0, 0)
    digest = ""
    try:
        img = capture_fast()
        cap_size = img.size
        digest = compute_frame_digest(img)
        cap_ok = True
    except Exception:
        pass
    cap_ms = round((time.perf_counter() - t_cap0) * 1000.0, 2)

    t_uia0 = time.perf_counter()
    focused = get_focused_entry()
    snap = snapshot_foreground_uia(timeout_sec=0.55)
    uia_ms = round((time.perf_counter() - t_uia0) * 1000.0, 2)

    cache_stats = get_grounding_cache().stats()
    mode = "auto"
    try:
        from core.llm import get_provider

        mode = get_provider()
    except Exception:
        pass

    return {
        "capture_ok": cap_ok,
        "capture_ms": cap_ms,
        "screen_size": cap_size,
        "frame_digest": digest,
        "uia_available": bool(snap.get("available")),
        "uia_ms": uia_ms,
        "uia_nodes": len(snap.get("nodes") or []),
        "uia_window": str(snap.get("window_title") or ""),
        "focused_reason": str(focused.get("reason") or "unavailable"),
        "focused_protected": bool(focused.get("protected")),
        "grounding_cache": cache_stats,
        "llm_mode": mode,
    }


def format_self_diagnostics(lang: str = "bn") -> str:
    """Format crisp zero-API self-check summary for chat and voice."""
    d = run_self_diagnostics()
    w, h = d["screen_size"]
    gc = d["grounding_cache"]
    uia_txt = (
        f"OK ({d['uia_nodes']} nodes, {d['uia_ms']}ms)"
        if d["uia_available"]
        else f"Limited ({d['focused_reason']})"
    )
    if lang == "en":
        return (
            f"ALGORA Self-Check OK -- Screen capture {w}x{h} in {d['capture_ms']}ms | "
            f"Windows UIA {uia_txt} | Grounding cache {gc['size']}/{gc['capacity']} "
            f"({gc['hit_rate_pct']}% hits) | Engine: {d['llm_mode']}."
        )
    return (
        f"ALGORA সিস্টেম চেক ঠিক আছে -- স্ক্রিন ক্যাপচার {w}x{h} ({d['capture_ms']}ms), "
        f"Windows UIA {uia_txt}, ক্যাশ {gc['size']}/{gc['capacity']} ({gc['hit_rate_pct']}% হিট), মোড {d['llm_mode']}।"
    )
