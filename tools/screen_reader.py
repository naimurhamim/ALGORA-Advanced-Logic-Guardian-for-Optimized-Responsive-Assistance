# -*- coding: utf-8 -*-
"""
Algora 2.0 — Screen Reader & Click Automation
- Free Local Tesseract OCR + fuzzy match click (0 API)
- Vision LLM screen analysis & clicking via unified LLMRouter (with failover)
- Accurate coordinate rescaling between resized Vision screenshot and native screen size
"""

import base64
import io
import os
import re
import time

from PIL import Image
import pyautogui
import pytesseract
from rapidfuzz import fuzz

from utils.logger import log

TESSERACT_PATH = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
if os.path.exists(TESSERACT_PATH):
    pytesseract.pytesseract.tesseract_cmd = TESSERACT_PATH


def _screenshot_to_base64(img: Image.Image, max_size: int = 1280) -> tuple[str, int, int, int, int]:
    """PIL Image -> (base64_jpeg, resized_w, resized_h, orig_w, orig_h)."""
    from core.desktop_engine import downscale_fast, encode_jpeg_fast

    resized, rw, rh, orig_w, orig_h = downscale_fast(img, max_edge=max_size)
    raw_bytes = encode_jpeg_fast(resized, quality=75)
    b64 = base64.b64encode(raw_bytes).decode("utf-8")
    return b64, rw, rh, orig_w, orig_h


def rescale_coordinates(x: int, y: int, resized_w: int, resized_h: int, orig_w: int, orig_h: int) -> tuple[int, int]:
    """Scale coordinates from resized Vision screenshot back to native screen coordinates, clamped safely."""
    if resized_w <= 0 or resized_h <= 0:
        return x, y
    sx = int(round(x * (orig_w / resized_w)))
    sy = int(round(y * (orig_h / resized_h)))
    sx = max(0, min(orig_w - 1, sx))
    sy = max(0, min(orig_h - 1, sy))
    return sx, sy


def _get_foreground_window_title() -> str:
    """Safely return the active non-ALGORA window title on Windows (enumerating top visible windows if needed)."""
    try:
        import win32gui

        ignored = {"", "program manager", "default ime", "msctfime ui"}

        def _is_valid_title(t: str) -> bool:
            tl = (t or "").strip().lower()
            if tl in ignored:
                return False
            if "a.l.g.o.r.a" in tl or "algora" in tl:
                return False
            return True

        hwnd = win32gui.GetForegroundWindow()
        title = (win32gui.GetWindowText(hwnd) or "").strip() if hwnd else ""
        if _is_valid_title(title):
            return title

        found: list[str] = []

        def _enum_cb(h, _extra):
            if found:
                return
            if win32gui.IsWindowVisible(h):
                t = (win32gui.GetWindowText(h) or "").strip()
                if _is_valid_title(t):
                    found.append(t)

        win32gui.EnumWindows(_enum_cb, None)
        return found[0] if found else ""
    except Exception:
        return ""


def _trim_incomplete_sentence(text: str) -> str:
    """Avoid returning cut-off trailing clauses when a vision reply stops mid-sentence."""
    s = (text or "").strip()
    if len(s) <= 80 or s.endswith((".", "!", "?", "।")):
        return s
    last_stop = max(s.rfind("."), s.rfind("!"), s.rfind("?"), s.rfind("।"))
    if last_stop >= int(len(s) * 0.45):
        return s[: last_stop + 1].strip()
    return s


def classify_vision_mode(question: str) -> str:
    """Classify the user's screen question into 'error', 'code', 'summarize', or 'general'."""
    low = (question or "").strip().lower()
    if any(
        w in low
        for w in (
            "এরর", "সমস্যা", "বাগ", "কাজ করছে না",
            "error", "bug", "fix", "traceback", "exception", "failed", "crash", "wrong",
        )
    ):
        return "error"
    if any(w in low for w in ("কোড", "প্রোগ্রাম", "ফাংশন", "code", "function", "script", "syntax")):
        return "code"
    if any(
        w in low
        for w in ("বুঝিয়ে", "বোঝাও", "সামারি", "সারাংশ", "চার্ট", "টেবিল", "explain", "summarize", "summary", "chart", "table")
    ):
        return "summarize"
    return "general"


def build_vision_prompt(question: str, lang: str = "bn", active_window: str = "") -> str:
    """Build a sharp, TTS-clean multimodal prompt tailored to the screen task and window context."""
    mode = classify_vision_mode(question)
    q_clean = (question or "").strip() or (
        "এই screen এ কী দেখছো? বাংলায় বলো।" if lang != "en" else "What is on my screen?"
    )
    win_line = f"Active Window: {active_window.strip()}\n" if (active_window and active_window.strip()) else ""

    mode_guide = {
        "error": (
            "Focus carefully on any visible error message, red underline, warning, terminal output, or stack trace. "
            "State the exact error clearly, its root cause, and the concrete fix in 2-4 concise sentences."
        ),
        "code": (
            "Inspect the visible code or editor carefully. Explain what it does or highlight any bug or syntax issue "
            "concisely in 2-4 sentences."
        ),
        "summarize": (
            "Read the visible chart, table, webpage, or document and summarize the key points clearly in 2-4 sentences."
        ),
        "general": (
            "Describe what is currently visible on the screen and directly answer the user's request in 2-4 concise sentences."
        ),
    }[mode]

    from core.app_settings import get_honorific
    bn_h = get_honorific("bn")
    en_h = get_honorific("en")
    lang_guide = (
        f"Reply in natural, clear Bangla addressing the user as '{bn_h}' (never 'বস' or 'Boss'). "
        "Keep the wording plain (no markdown tables, no bold asterisks, no raw URLs) so it sounds natural when spoken aloud."
        if lang != "en"
        else f"Reply in natural, concise English addressing the user as '{en_h}' (never 'Boss' or 'বস'). "
        "Avoid markdown symbols or raw URLs so it sounds clean when spoken aloud."
    )
    return f"{win_line}User question: {q_clean}\nTask: {mode_guide}\n{lang_guide}"


def _vision_query_with_dims(img: Image.Image, prompt_fn, max_tokens: int = 650) -> tuple[str, int, int, int, int]:
    """Capture base64 with dims, build prompt with actual resized dims, call unified Vision router."""
    b64, rw, rh, ow, oh = _screenshot_to_base64(img)
    prompt = prompt_fn(rw, rh)
    try:
        from core.llm_router import get_router

        txt = get_router().vision(b64, prompt, mime_type="image/jpeg", max_tokens=max_tokens)
        return txt, rw, rh, ow, oh
    except Exception as e:
        log(f"[Vision] error: {e}", "ERROR")
        return f"[Vision error] {e}", rw, rh, ow, oh


class ScreenReader:

    def __init__(self):
        self._last_screenshot = None
        self._last_data = None
        self.last_click_meta: dict | None = None

    def capture(self) -> Image.Image:
        """Full primary monitor capture using thread-local high-speed MSS engine."""
        from core.desktop_engine import capture_fast

        img = capture_fast()
        self._last_screenshot = img
        return img

    def read_screen(self, region=None) -> dict:
        """Run local Tesseract OCR with Windows UIA semantic fallback (0 API tokens)."""
        words: list[dict] = []
        full_text = ""
        ocr_error = ""

        if os.path.exists(TESSERACT_PATH):
            try:
                img = self.capture()
                if region:
                    x, y, w, h = region
                    img = img.crop((x, y, x + w, y + h))

                data = pytesseract.image_to_data(
                    img,
                    lang="eng+ben",
                    output_type=pytesseract.Output.DICT,
                    config="--psm 11",
                )

                n = len(data["text"])
                for i in range(n):
                    word = data["text"][i].strip()
                    conf = int(data["conf"][i])
                    if word and conf > 30:
                        wx = data["left"][i]
                        wy = data["top"][i]
                        ww = data["width"][i]
                        wh = data["height"][i]
                        if region:
                            wx += region[0]
                            wy += region[1]
                        words.append({
                            "word": word,
                            "x": wx,
                            "y": wy,
                            "w": ww,
                            "h": wh,
                            "cx": wx + ww // 2,
                            "cy": wy + wh // 2,
                            "conf": conf,
                        })

                full_text = " ".join(w["word"] for w in words)
                if words:
                    self._last_data = {"text": full_text, "words": words, "source": "ocr"}
                    log(f"[ScreenReader] OCR found {len(words)} words")
                    return self._last_data
            except Exception as e:
                ocr_error = str(e)
                log(f"[ScreenReader] OCR error: {e}", "ERROR")
        else:
            ocr_error = "Tesseract not installed"

        # 0-token Windows UIA semantic fallback when Tesseract is absent or returned 0 words
        if region is None:
            try:
                from core.desktop_engine import snapshot_foreground_uia

                snap = snapshot_foreground_uia()
                if snap.get("available") and snap.get("nodes"):
                    uia_words = [
                        {
                            "word": n["name"],
                            "x": n["x"],
                            "y": n["y"],
                            "w": n["w"],
                            "h": n["h"],
                            "cx": n["cx"],
                            "cy": n["cy"],
                            "conf": 99,
                        }
                        for n in snap["nodes"]
                        if n.get("name") and n["name"] != "[Protected Field]"
                    ]
                    uia_text = (snap.get("text") or "").strip() or " ".join(w["word"] for w in uia_words)
                    if uia_words or uia_text:
                        self._last_data = {"text": uia_text, "words": uia_words, "source": "uia"}
                        log(f"[ScreenReader] UIA semantic fallback extracted {len(uia_words)} nodes (0 API)")
                        return self._last_data
            except Exception as e:
                log(f"[ScreenReader] UIA fallback error: {e}", "DEBUG")

        return {"text": full_text, "words": words, "error": ocr_error or "No readable text found"}

    def find_and_click(self, query: str, threshold: int = 60) -> str:
        """Find text on screen via local OCR and click it (0 API)."""
        log(f"[ScreenReader] Looking for: '{query}'")
        data = self.read_screen()
        if not data["words"]:
            return "Screen এ কোনো text পাইনি।"

        groups = self._group_words(data["words"])
        best_match = None
        best_score = 0
        for group in groups:
            score = fuzz.partial_ratio(query.lower(), group["text"].lower())
            if score > best_score:
                best_score = score
                best_match = group

        if best_match and best_score >= threshold:
            cx, cy = best_match["cx"], best_match["cy"]
            log(f"[ScreenReader] Clicking at ({cx}, {cy})")
            pyautogui.click(cx, cy)
            return f"'{best_match['text']}' পেয়েছি, click করলাম!"
        return f"Screen এ '{query}' খুঁজে পাইনি। (best: {best_score}%)"

    def find_and_double_click(self, query: str, threshold: int = 60) -> str:
        data = self.read_screen()
        if not data["words"]:
            return "Screen এ কোনো text পাইনি।"
        groups = self._group_words(data["words"])
        best_match = None
        best_score = 0
        for group in groups:
            score = fuzz.partial_ratio(query.lower(), group["text"].lower())
            if score > best_score:
                best_score = score
                best_match = group
        if best_match and best_score >= threshold:
            pyautogui.doubleClick(best_match["cx"], best_match["cy"])
            return f"'{best_match['text']}' তে double-click করলাম!"
        return f"'{query}' খুঁজে পাইনি।"

    def click_youtube_video(self, query: str) -> str:
        """OCR fallback click for YouTube thumbnail above matched title."""
        data = self.read_screen()
        if not data["words"]:
            return "Screen এ কোনো text পাইনি।"
        groups = self._group_words(data["words"], max_gap=300)
        scored = []
        for group in groups:
            score = fuzz.partial_ratio(query.lower(), group["text"].lower())
            if score > 35:
                scored.append((score, group))
        scored.sort(key=lambda x: x[0], reverse=True)
        if not scored:
            return f"'{query}' screen এ পাইনি।"

        best_score, best_match = scored[0]
        if best_score >= 45:
            cx, cy = best_match["cx"], best_match["cy"]
            thumb_cy = cy - 120 if cy - 120 >= 50 else cy
            pyautogui.moveTo(cx, thumb_cy, duration=0.35)
            time.sleep(0.15)
            pyautogui.click(cx, thumb_cy)
            return f"'{best_match['text'][:40]}' video চালু করলাম! ({best_score}% match)"
        top3 = [f"'{s[1]['text'][:25]}' ({s[0]}%)" for s in scored[:3]]
        return f"Exact match পাইনি। কাছাকাছি পেয়েছি: {', '.join(top3)}"

    def _group_words(self, words: list, max_gap: int = 120) -> list:
        if not words:
            return []
        sorted_words = sorted(words, key=lambda w: (w["y"] // 20, w["x"]))
        groups = []
        current_group = [sorted_words[0]]
        for word in sorted_words[1:]:
            prev = current_group[-1]
            same_line = abs(word["y"] - prev["y"]) < 15
            close_x = word["x"] - (prev["x"] + prev["w"]) < max_gap
            if same_line and close_x:
                current_group.append(word)
            else:
                groups.append(self._merge_group(current_group))
                current_group = [word]
        if current_group:
            groups.append(self._merge_group(current_group))
        return groups

    def _merge_group(self, words: list) -> dict:
        text = " ".join(w["word"] for w in words)
        x1 = min(w["x"] for w in words)
        y1 = min(w["y"] for w in words)
        x2 = max(w["x"] + w["w"] for w in words)
        y2 = max(w["y"] + w["h"] for w in words)
        return {
            "text": text,
            "x": x1,
            "y": y1,
            "cx": (x1 + x2) // 2,
            "cy": (y1 + y2) // 2,
            "w": x2 - x1,
            "h": y2 - y1,
        }

    # ── Vision LLM methods (Unified Router + Rescaling) ───────────
    def analyze_screen(
        self,
        question: str = "এই screen এ কী দেখছো? বাংলায় বলো।",
        lang: str = "bn",
        active_window: str = "",
    ) -> str:
        img = self.capture()
        win_title = (active_window or _get_foreground_window_title()).strip()
        prompt = build_vision_prompt(question, lang=lang, active_window=win_title)
        log(f"[Vision] Analyzing screen (win='{win_title[:35]}'): '{question[:50]}'")
        txt, *_ = _vision_query_with_dims(img, lambda _w, _h: prompt, max_tokens=1024)
        if txt and not txt.startswith("[Vision error]"):
            from core.llm import strip_boss_addressing
            return strip_boss_addressing(_trim_incomplete_sentence(txt)) or _trim_incomplete_sentence(txt)

        # Graceful fallback: local Tesseract OCR + active text LLM, or crisp OCR excerpt
        ocr = self.read_screen()
        ocr_txt = (ocr.get("text") or "").strip()
        if ocr_txt:
            try:
                from core.app_settings import get_honorific, get_setting

                if get_setting("llm_provider", "auto") != "off":
                    from core.llm import strip_boss_addressing
                    from core.llm_router import get_router

                    bn_h = get_honorific("bn")
                    en_h = get_honorific("en")
                    fallback_prompt = (
                        f"Vision model was unavailable, so here is OCR text captured from the user's screen"
                        f"{f' ({win_title})' if win_title else ''}:\n"
                        f"{ocr_txt[:1800]}\n\n"
                        f"User question: {question}\n"
                        + (
                            f"Answer concisely in natural Bangla addressing the user as '{bn_h}'."
                            if lang != "en"
                            else f"Answer concisely in clear English addressing the user as '{en_h}'."
                        )
                    )
                    ans = get_router().complete([{"role": "user", "content": fallback_prompt}], max_tokens=320)
                    if ans and ans.strip():
                        return strip_boss_addressing(ans.strip()) or ans.strip()
            except Exception:
                pass
            if win_title and lang != "en":
                return f"স্ক্রিন থেকে পড়া লেখা ({win_title}): {ocr_txt[:350]}"
            return f"Screen OCR text: {ocr_txt[:350]}"

        return (
            "স্ক্রিন এখন বিশ্লেষণ করা যায়নি (কোনো Vision মডেল বা Tesseract OCR পাওয়া যায়নি)।"
            if lang != "en"
            else "Could not analyze the screen right now (no active Vision model or Tesseract OCR available)."
        )

    def list_youtube_videos(self) -> str:
        from core.app_settings import get_honorific
        h = get_honorific("bn")
        img = self.capture()
        prompt_fn = lambda _w, _h: (
            "This is a screenshot of YouTube. "
            "List all visible video titles numbered 1, 2, 3... with channel name if visible. "
            f"Reply in Bangla, addressing user as '{h}'."
        )
        txt, *_ = _vision_query_with_dims(img, prompt_fn)
        return txt

    def _parse_click_coords(self, result: str) -> tuple[int, int] | None:
        m = re.search(r"CLICK:\s*(\d+)\s*,\s*(\d+)", result or "")
        if not m:
            return None
        return int(m.group(1)), int(m.group(2))

    def _safe_capture_after(self, fallback_img: Image.Image) -> Image.Image:
        """Capture post-action frame gracefully (handling mocked single-frame capture in tests)."""
        try:
            return self.capture()
        except Exception:
            return fallback_img

    def _commit_grounded_click(
        self,
        *,
        clean_q: str,
        cx: int,
        cy: int,
        layer: str,
        label: str,
        confidence: float,
        before_img: Image.Image,
        digest: str,
        before_hwnd: int,
        bounds: tuple[int, int, int, int] | None = None,
        cache_key_query: str | None = None,
        reply_text: str = "ক্লিক করেছি।",
        skip_policy: bool = False,
    ) -> str:
        from core.desktop_engine import get_grounding_cache, verify_roi_changed
        from core.input_guard import tagged_click
        from core.policy_gate import evaluate_action
        from tools.window_manager import get_foreground_hwnd

        target_label = (label or clean_q).strip()
        if not skip_policy:
            verdict = evaluate_action(
                "screen_click",
                params={"query": clean_q},
                target_element={"name": target_label},
            )
            if verdict.decision == "confirm":
                self.last_click_meta = {
                    "query": clean_q,
                    "layer": layer,
                    "label": target_label,
                    "cx": int(cx),
                    "cy": int(cy),
                    "blocked": True,
                    "reason": verdict.reason,
                }
                return f"CONFIRM_ACTION:risky_click:{target_label}"

        tagged_click(int(cx), int(cy))
        after_img = self._safe_capture_after(before_img)
        after_hwnd = get_foreground_hwnd(exclude_algora=True)
        if bounds and len(bounds) == 4:
            roi = (
                max(0, int(bounds[0]) - 16),
                max(0, int(bounds[1]) - 16),
                int(bounds[2]) + 16,
                int(bounds[3]) + 16,
            )
        else:
            roi = (max(0, int(cx) - 80), max(0, int(cy) - 50), int(cx) + 80, int(cy) + 50)

        verification = verify_roi_changed(
            before_img,
            after_img,
            roi=roi,
            before_hwnd=before_hwnd,
            after_hwnd=after_hwnd,
        )

        cache_q = cache_key_query or clean_q
        if layer != "cache" or verification.get("verdict") != "unchanged":
            get_grounding_cache().put(
                digest,
                before_hwnd,
                cache_q,
                {
                    "cx": int(cx),
                    "cy": int(cy),
                    "label": target_label,
                    "layer": layer,
                    "bounds": bounds,
                },
            )

        self.last_click_meta = {
            "query": clean_q,
            "layer": layer,
            "label": target_label,
            "cx": int(cx),
            "cy": int(cy),
            "confidence": round(float(confidence), 3),
            "verification": verification,
            "hwnd": int(before_hwnd),
        }
        log(
            f"[ScreenClick] layer={layer} target='{target_label[:35]}' "
            f"({cx},{cy}) verify={verification.get('verdict')}"
        )
        return reply_text

    def find_and_click_vision(self, query: str, skip_policy: bool = False) -> str:
        """
        4-Layer DeskDive-Inspired Grounded Click Engine:
        1. GroundingCache hit (0ms, 0 API)
        2. Windows UIA accessibility tree lookup (0 API)
        3. Local Tesseract OCR / grouped text match (0 API)
        4. Compact Vision LLM with coordinate rescaling (fallback only)
        Followed by Tagged SendInput, PolicyGate guard, and 0-token ROI verification.
        """
        from core.desktop_engine import compute_frame_digest, find_uia_element, get_grounding_cache
        from tools.window_manager import get_foreground_hwnd

        clean_q = (query or "").strip()
        if not clean_q:
            return "কোনটা ক্লিক করব নাম বলুন।"

        self.last_click_meta = None
        before_img = self.capture()
        digest = compute_frame_digest(before_img)
        hwnd = get_foreground_hwnd(exclude_algora=True)
        cache = get_grounding_cache()

        # Layer 1: Frame-digest + HWND GroundingCache (0ms, 0 API)
        cached = cache.get(digest, hwnd, clean_q)
        if cached is not None:
            return self._commit_grounded_click(
                clean_q=clean_q,
                cx=int(cached["cx"]),
                cy=int(cached["cy"]),
                layer="cache",
                label=str(cached.get("label") or clean_q),
                confidence=1.0,
                before_img=before_img,
                digest=digest,
                before_hwnd=hwnd,
                bounds=cached.get("bounds"),
                skip_policy=skip_policy,
            )

        # Layer 2: Windows UIA accessibility tree (0 API)
        uia_hit = find_uia_element(clean_q, hwnd=hwnd)
        if uia_hit is not None:
            return self._commit_grounded_click(
                clean_q=clean_q,
                cx=int(uia_hit["cx"]),
                cy=int(uia_hit["cy"]),
                layer="uia",
                label=str(uia_hit.get("name") or clean_q),
                confidence=float(uia_hit.get("score", 90.0)) / 100.0,
                before_img=before_img,
                digest=digest,
                before_hwnd=hwnd,
                bounds=uia_hit.get("bounds"),
                skip_policy=skip_policy,
            )

        # Layer 3: Local OCR crisp fuzzy match before spending Vision tokens (0 API)
        ocr_data = self.read_screen()
        ocr_words = ocr_data.get("words") or []
        best_ocr = None
        best_ocr_score = 0
        if ocr_words:
            for grp in self._group_words(ocr_words):
                score = max(
                    fuzz.partial_ratio(clean_q.lower(), grp["text"].lower()),
                    int(fuzz.WRatio(clean_q.lower(), grp["text"].lower())),
                )
                if score > best_ocr_score:
                    best_ocr_score = score
                    best_ocr = grp
            if best_ocr and best_ocr_score >= 72:
                bounds = (
                    best_ocr["x"],
                    best_ocr["y"],
                    best_ocr["x"] + best_ocr["w"],
                    best_ocr["y"] + best_ocr["h"],
                )
                return self._commit_grounded_click(
                    clean_q=clean_q,
                    cx=best_ocr["cx"],
                    cy=best_ocr["cy"],
                    layer="ocr",
                    label=best_ocr["text"],
                    confidence=best_ocr_score / 100.0,
                    before_img=before_img,
                    digest=digest,
                    before_hwnd=hwnd,
                    bounds=bounds,
                    skip_policy=skip_policy,
                )

        # Layer 4: Compact Vision LLM fallback (1280px max, quality=75)
        result, rw, rh, ow, oh = _vision_query_with_dims(
            before_img,
            lambda w, h: (
                f"This is a screenshot ({w}x{h} pixels). "
                f"Find the UI element or text that best matches: '{clean_q}'. "
                f"Reply with ONLY: CLICK:x,y (center pixel coordinates in {w}x{h}). "
                f"If not found, reply: NOTFOUND"
            ),
        )
        log(f"[Vision] find result ({rw}x{rh} -> {ow}x{oh}): '{result}'")
        parsed = self._parse_click_coords(result)
        if parsed:
            cx, cy = rescale_coordinates(parsed[0], parsed[1], rw, rh, ow, oh)
            return self._commit_grounded_click(
                clean_q=clean_q,
                cx=cx,
                cy=cy,
                layer="vision",
                label=clean_q,
                confidence=0.85,
                before_img=before_img,
                digest=digest,
                before_hwnd=hwnd,
                skip_policy=skip_policy,
            )

        # Looser OCR retry before giving up
        if best_ocr and best_ocr_score >= 58:
            bounds = (
                best_ocr["x"],
                best_ocr["y"],
                best_ocr["x"] + best_ocr["w"],
                best_ocr["y"] + best_ocr["h"],
            )
            return self._commit_grounded_click(
                clean_q=clean_q,
                cx=best_ocr["cx"],
                cy=best_ocr["cy"],
                layer="ocr_loose",
                label=best_ocr["text"],
                confidence=best_ocr_score / 100.0,
                before_img=before_img,
                digest=digest,
                before_hwnd=hwnd,
                bounds=bounds,
                skip_policy=skip_policy,
            )
        return self.find_and_click(clean_q)

    def click_youtube_video_vision(self, query: str) -> str:
        """Grounded YouTube video click: GroundingCache -> UIA title link -> Vision -> OCR thumbnail offset."""
        from core.desktop_engine import compute_frame_digest, find_uia_element, get_grounding_cache
        from tools.window_manager import get_foreground_hwnd

        clean_q = (query or "").strip()
        if not clean_q:
            return "কোন ভিডিওটি চালাব বলুন।"

        self.last_click_meta = None
        before_img = self.capture()
        digest = compute_frame_digest(before_img)
        hwnd = get_foreground_hwnd(exclude_algora=True)
        yt_key = f"yt:{clean_q}"

        cached = get_grounding_cache().get(digest, hwnd, yt_key)
        if cached is not None:
            return self._commit_grounded_click(
                clean_q=clean_q,
                cx=int(cached["cx"]),
                cy=int(cached["cy"]),
                layer="cache",
                label=str(cached.get("label") or clean_q),
                confidence=1.0,
                before_img=before_img,
                digest=digest,
                before_hwnd=hwnd,
                bounds=cached.get("bounds"),
                cache_key_query=yt_key,
                reply_text="চালিয়ে দিয়েছি।",
                skip_policy=True,
            )

        uia_hit = find_uia_element(clean_q, hwnd=hwnd, threshold=75)
        if uia_hit is not None:
            return self._commit_grounded_click(
                clean_q=clean_q,
                cx=int(uia_hit["cx"]),
                cy=int(uia_hit["cy"]),
                layer="uia",
                label=str(uia_hit.get("name") or clean_q),
                confidence=float(uia_hit.get("score", 90.0)) / 100.0,
                before_img=before_img,
                digest=digest,
                before_hwnd=hwnd,
                bounds=uia_hit.get("bounds"),
                cache_key_query=yt_key,
                reply_text="চালিয়ে দিয়েছি।",
                skip_policy=True,
            )

        result, rw, rh, ow, oh = _vision_query_with_dims(
            before_img,
            lambda w, h: (
                f"This is a YouTube screenshot ({w}x{h} pixels). "
                f"Find the video thumbnail or title that best matches: '{clean_q}'. "
                f"Reply with ONLY: CLICK:x,y (center coordinates in {w}x{h}). "
                f"If not found, reply: NOTFOUND"
            ),
        )
        log(f"[Vision] YouTube click ({rw}x{rh} -> {ow}x{oh}): '{result}'")
        parsed = self._parse_click_coords(result)
        if parsed:
            cx, cy = rescale_coordinates(parsed[0], parsed[1], rw, rh, ow, oh)
            return self._commit_grounded_click(
                clean_q=clean_q,
                cx=cx,
                cy=cy,
                layer="vision",
                label=clean_q,
                confidence=0.85,
                before_img=before_img,
                digest=digest,
                before_hwnd=hwnd,
                cache_key_query=yt_key,
                reply_text="চালিয়ে দিয়েছি।",
                skip_policy=True,
            )
        return self.click_youtube_video(clean_q)

    def debug_screenshot(self, save_path: str = "debug_ocr.png") -> str:
        try:
            from PIL import ImageDraw

            img = self.capture().copy()
            draw = ImageDraw.Draw(img)
            data = self.read_screen()
            for w in data["words"]:
                draw.rectangle([w["x"], w["y"], w["x"] + w["w"], w["y"] + w["h"]], outline="red", width=1)
                draw.text((w["x"], w["y"] - 10), w["word"], fill="lime")
            img.save(save_path)
            return f"Debug image saved: {save_path}"
        except Exception as e:
            return f"Debug error: {e}"
