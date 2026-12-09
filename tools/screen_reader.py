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


def _screenshot_to_base64(img: Image.Image, max_size: int = 1440) -> tuple[str, int, int, int, int]:
    """PIL Image -> (base64_jpeg, resized_w, resized_h, orig_w, orig_h)."""
    orig_w, orig_h = img.size
    resized = img
    if orig_w > max_size or orig_h > max_size:
        ratio = min(max_size / orig_w, max_size / orig_h)
        resized = img.resize((max(1, int(orig_w * ratio)), max(1, int(orig_h * ratio))), Image.LANCZOS)
    rw, rh = resized.size
    buf = io.BytesIO()
    resized.save(buf, format="JPEG", quality=88)
    b64 = base64.b64encode(buf.getvalue()).decode("utf-8")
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

    def capture(self) -> Image.Image:
        """Full primary monitor capture."""
        try:
            import mss

            with mss.mss() as sct:
                monitor = sct.monitors[1]
                raw = sct.grab(monitor)
                img = Image.frombytes("RGB", raw.size, raw.bgra, "raw", "BGRX")
                self._last_screenshot = img
                return img
        except Exception as e:
            log(f"[ScreenReader] capture error: {e}", "ERROR")
            img = pyautogui.screenshot()
            self._last_screenshot = img
            return img

    def read_screen(self, region=None) -> dict:
        """Run local Tesseract OCR on current screen (0 API tokens)."""
        if not os.path.exists(TESSERACT_PATH):
            return {"text": "", "words": [], "error": "Tesseract not installed"}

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

            words = []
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
            self._last_data = {"text": full_text, "words": words}
            log(f"[ScreenReader] OCR found {len(words)} words")
            return self._last_data
        except Exception as e:
            log(f"[ScreenReader] OCR error: {e}", "ERROR")
            return {"text": "", "words": [], "error": str(e)}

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

    def find_and_click_vision(self, query: str) -> str:
        """Try local OCR first for crisp exact matches (0 tokens); else Vision with rescaling."""
        img = self.capture()
        result, rw, rh, ow, oh = _vision_query_with_dims(
            img,
            lambda w, h: (
                f"This is a screenshot ({w}x{h} pixels). "
                f"Find the UI element or text that best matches: '{query}'. "
                f"Reply with ONLY: CLICK:x,y (center pixel coordinates in {w}x{h}). "
                f"If not found, reply: NOTFOUND"
            ),
        )
        log(f"[Vision] find result ({rw}x{rh} -> {ow}x{oh}): '{result}'")
        parsed = self._parse_click_coords(result)
        if parsed:
            cx, cy = rescale_coordinates(parsed[0], parsed[1], rw, rh, ow, oh)
            log(f"[Vision] Clicking rescaled ({cx}, {cy})")
            pyautogui.moveTo(cx, cy, duration=0.35)
            time.sleep(0.15)
            pyautogui.click(cx, cy)
            return "ক্লিক করেছি।"
        return self.find_and_click(query)

    def click_youtube_video_vision(self, query: str) -> str:
        img = self.capture()
        result, rw, rh, ow, oh = _vision_query_with_dims(
            img,
            lambda w, h: (
                f"This is a YouTube screenshot ({w}x{h} pixels). "
                f"Find the video thumbnail or title that best matches: '{query}'. "
                f"Reply with ONLY: CLICK:x,y (center coordinates in {w}x{h}). "
                f"If not found, reply: NOTFOUND"
            ),
        )
        log(f"[Vision] YouTube click ({rw}x{rh} -> {ow}x{oh}): '{result}'")
        parsed = self._parse_click_coords(result)
        if parsed:
            cx, cy = rescale_coordinates(parsed[0], parsed[1], rw, rh, ow, oh)
            pyautogui.moveTo(cx, cy, duration=0.4)
            time.sleep(0.15)
            pyautogui.click(cx, cy)
            return "চালিয়ে দিয়েছি।"
        return self.click_youtube_video(query)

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
