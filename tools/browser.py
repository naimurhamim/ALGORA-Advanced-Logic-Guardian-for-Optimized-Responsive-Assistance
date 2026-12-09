# -*- coding: utf-8 -*-
"""
Algora 2.0 — Browser Tool
Website open, direct YouTube play (URL extraction, no blind pixel clicks),
search helpers, YouTube controls, thread-safe continuous scroll.
"""

import os
import re
import subprocess
import threading
import time
import urllib.parse
import webbrowser

import httpx
import pyautogui

from config import BROWSER_PATH, CHROME_PROFILE
from core.env_manager import get_env

pyautogui.FAILSAFE = True


def _chrome_open(url: str):
    """Open URL in configured Chrome profile; safely fall back to system browser."""
    try:
        if BROWSER_PATH and os.path.exists(BROWSER_PATH):
            subprocess.Popen(
                [BROWSER_PATH, f"--profile-directory={CHROME_PROFILE}", url],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            return
    except Exception:
        pass
    webbrowser.open(url)


# ── Website URL map ───────────────────────────────────────────────
SITES = {
    "facebook": "https://www.facebook.com",
    "fb": "https://www.facebook.com",
    "youtube": "https://www.youtube.com",
    "yt": "https://www.youtube.com",
    "whatsapp": "https://web.whatsapp.com",
    "google": "https://www.google.com",
    "instagram": "https://www.instagram.com",
    "gmail": "https://mail.google.com",
    "twitter": "https://x.com",
    "x": "https://x.com",
    "github": "https://github.com",
    "reddit": "https://www.reddit.com",
    "linkedin": "https://www.linkedin.com",
    "amazon": "https://www.amazon.com",
    "wikipedia": "https://www.wikipedia.org",
    "chatgpt": "https://chat.openai.com",
    "netflix": "https://www.netflix.com",
    "stackoverflow": "https://stackoverflow.com",
    "maps": "https://maps.google.com",
    "translate": "https://translate.google.com",
    "youtube_music": "https://music.youtube.com",
    "claude": "https://claude.ai",
    "gemini": "https://gemini.google.com",
    "notion": "https://www.notion.so",
    "canva": "https://www.canva.com",
    "drive": "https://drive.google.com",
    "docs": "https://docs.google.com",
    "sheets": "https://sheets.google.com",
    "slides": "https://slides.google.com",
    "calendar": "https://calendar.google.com",
    "meet": "https://meet.google.com",
    "zoom": "https://zoom.us",
    "figma": "https://www.figma.com",
    "daraz": "https://www.daraz.com.bd",
    "coursera": "https://www.coursera.org",
    "kaggle": "https://www.kaggle.com",
    "huggingface": "https://huggingface.co",
    "leetcode": "https://leetcode.com",
    # Personal links resolved dynamically via .env (MY_WEBSITE / MY_GITHUB)
    "portfolio": "",
    "my_website": "",
    "my_github": "",
}

# ── Thread-safe Continuous scroll state ───────────────────────────
_scroll_lock = threading.Lock()
_scroll_thread: threading.Thread | None = None
_scroll_running = False
_scroll_gen = 0
_scroll_direction = ""


def _extract_first_youtube_watch_url(query: str) -> str | None:
    """Fetch YouTube search HTML and return direct watch URL of first video result."""
    try:
        resp = httpx.get(
            "https://www.youtube.com/results",
            params={"search_query": query},
            headers={
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36"
                ),
                "Accept-Language": "en-US,en;q=0.9",
            },
            timeout=6.0,
            follow_redirects=True,
        )
        if resp.status_code != 200:
            return None
        matches = re.findall(r'"videoId":"([A-Za-z0-9_-]{11})"', resp.text)
        if matches:
            return f"https://www.youtube.com/watch?v={matches[0]}"
    except Exception:
        pass
    return None


def _extract_first_youtube_playlist_url(query: str) -> str | None:
    """Extract an autoplayable YouTube playlist URL (watch?v=VID&list=PID) or full playlist mix."""
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36"
        ),
        "Accept-Language": "en-US,en;q=0.9",
    }
    try:
        resp = httpx.get(
            "https://www.youtube.com/results",
            params={"search_query": f"{query} playlist"},
            headers=headers,
            timeout=6.0,
            follow_redirects=True,
        )
        if resp.status_code == 200:
            html = resp.text
            pair = re.search(
                r'"videoId":"([A-Za-z0-9_-]{11})".{0,350}?"playlistId":"((?:PL|OLAK5uy_|RD)[A-Za-z0-9_-]+)"',
                html,
            )
            if pair:
                return f"https://www.youtube.com/watch?v={pair.group(1)}&list={pair.group(2)}"
            pair_rev = re.search(
                r'"playlistId":"((?:PL|OLAK5uy_|RD)[A-Za-z0-9_-]+)".{0,350}?"videoId":"([A-Za-z0-9_-]{11})"',
                html,
            )
            if pair_rev:
                return f"https://www.youtube.com/watch?v={pair_rev.group(2)}&list={pair_rev.group(1)}"

            pids = re.findall(r'"playlistId":"((?:PL|OLAK5uy_)[A-Za-z0-9_-]+)"', html)
            if pids:
                pid = pids[0]
                pl_resp = httpx.get(
                    "https://www.youtube.com/playlist",
                    params={"list": pid},
                    headers=headers,
                    timeout=4.5,
                    follow_redirects=True,
                )
                if pl_resp.status_code == 200:
                    vids = re.findall(r'"videoId":"([A-Za-z0-9_-]{11})"', pl_resp.text)
                    if vids:
                        return f"https://www.youtube.com/watch?v={vids[0]}&list={pid}"
    except Exception:
        pass
    return _extract_first_youtube_watch_url(f"{query} full playlist")


class Browser:

    # ── Open sites ────────────────────────────────────────────────
    def open_site(self, site_name: str, lang: str = "bn") -> str:
        from core.app_settings import get_honorific
        key = site_name.lower().strip()
        h = get_honorific("en" if lang == "en" else "bn")
        if key in ("my_website", "portfolio"):
            personal_url = (get_env("MY_WEBSITE", "") or os.getenv("MY_WEBSITE", "")).strip()
            if not personal_url:
                if lang == "en":
                    return f"Your website URL isn't configured yet, {h}. Set MY_WEBSITE in Settings -> Setup Wizard."
                return f"আপনার ওয়েবসাইট লিংক এখনো সেট করা হয়নি, {h}। Settings -> Setup Wizard থেকে MY_WEBSITE যোগ করুন।"
            if not personal_url.startswith(("http://", "https://")):
                personal_url = f"https://{personal_url}"
            _chrome_open(personal_url)
            return "Opened." if lang == "en" else "খুলে দিয়েছি।"

        if key in ("github", "my_github"):
            gh_url = (get_env("MY_GITHUB", "") or os.getenv("MY_GITHUB", "")).strip() or "https://github.com"
            if not gh_url.startswith(("http://", "https://")):
                gh_url = f"https://{gh_url}"
            _chrome_open(gh_url)
            return "Opened." if lang == "en" else "খুলে দিয়েছি।"

        url = SITES.get(key)
        if url:
            _chrome_open(url)
            return "Opened." if lang == "en" else "খুলে দিয়েছি।"
        if "." in key:
            target = site_name.strip() if site_name.strip().startswith(("http://", "https://")) else f"https://{key}"
            _chrome_open(target)
            return "Opened." if lang == "en" else "খুলে দিয়েছি।"
        return f"Couldn't recognize '{site_name}'." if lang == "en" else f"'{site_name}' চিনতে পারিনি।"

    def open_url(self, url: str) -> str:
        """Open an exact case-preserved URL in the user's browser."""
        clean = (url or "").strip()
        if not clean:
            return "কোনো বৈধ লিংক পাওয়া যায়নি।"
        if not clean.startswith(("http://", "https://")):
            clean = f"https://{clean}"
        _chrome_open(clean)
        return "খুলে দিয়েছি।"

    def open_chrome(self) -> str:
        try:
            if BROWSER_PATH and os.path.exists(BROWSER_PATH):
                subprocess.Popen(
                    [BROWSER_PATH, f"--profile-directory={CHROME_PROFILE}"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                return "Browser খোলা হয়েছে।"
        except Exception:
            pass
        _chrome_open("https://www.google.com")
        return "Browser খোলা হয়েছে।"

    def open_incognito(self) -> str:
        pyautogui.hotkey("ctrl", "shift", "n")
        return "Incognito window খোলা হয়েছে।"

    def goto_url(self, url: str) -> str:
        """Navigate to a URL — collapse spelled-out domains and open in browser."""
        if not url:
            return "URL missing."
        url = url.strip()
        if " " in url and not url.startswith(("http://", "https://")):
            parts = url.split()
            if all(len(p) <= 2 for p in parts if p != "."):
                url = "".join(parts)
        if not url.startswith(("http://", "https://")):
            url = "https://" + url.lstrip("/")
        _chrome_open(url)
        return f"Opened: {url}"

    def url_search(self, query: str) -> str:
        """If query looks like URL → open it, else Google search."""
        if not query:
            return "Query missing."
        q = query.strip()
        clean = q.replace(" ", "")
        looks_like_url = (
            "." in clean
            and "/" not in clean[:8]
            and not q.lower().startswith(("how ", "what ", "why ", "who "))
            and len(clean.split(".")) >= 2
            and all(p for p in clean.split("."))
            and len(clean) < 60
        )
        if looks_like_url:
            return self.goto_url(clean)
        return self.search_google(q)

    # ── Search ────────────────────────────────────────────────────
    def search_google(self, query: str) -> str:
        if not query:
            return "কী সার্চ করব বলুন।"
        q = urllib.parse.quote_plus(query)
        _chrome_open(f"https://www.google.com/search?q={q}")
        return f"Google এ '{query}' সার্চ করা হয়েছে।"

    def search_youtube(self, query: str) -> str:
        if not query:
            return "কী সার্চ করব বলুন।"
        q = urllib.parse.quote_plus(query)
        _chrome_open(f"https://www.youtube.com/results?search_query={q}")
        return f"YouTube এ '{query}' সার্চ করা হয়েছে।"

    def play_on_youtube(self, query: str) -> str:
        """Extract top YouTube video ID and open its watch URL directly (0 pixel-click)."""
        if not query:
            return "কী চালাব বলুন।"
        watch_url = _extract_first_youtube_watch_url(query)
        if watch_url:
            _chrome_open(watch_url)
            return f"YouTube এ '{query}' চালু করছি!"
        # Network fallback: open search page cleanly
        q = urllib.parse.quote_plus(query)
        _chrome_open(f"https://www.youtube.com/results?search_query={q}")
        return f"YouTube এ '{query}' সার্চ পেজ খুলে দিলাম!"

    def play_playlist_on_youtube(self, query: str) -> str:
        """Extract an autoplayable YouTube playlist URL and launch it directly."""
        q_clean = (query or "").strip() or "bangla song"
        pl_url = _extract_first_youtube_playlist_url(q_clean)
        if pl_url:
            _chrome_open(pl_url)
            return f"YouTube এ '{q_clean}' প্লেলিস্ট চালু করছি!"
        q = urllib.parse.quote_plus(f"{q_clean} playlist")
        _chrome_open(f"https://www.youtube.com/results?search_query={q}&sp=EgIQAw%3D%3D")
        return f"YouTube এ '{q_clean}' প্লেলিস্ট সার্চ খুলে দিলাম!"

    def search_facebook(self, query: str) -> str:
        if not query:
            return "কী খুঁজব বলুন।"
        q = urllib.parse.quote_plus(query)
        _chrome_open(f"https://www.facebook.com/search/top?q={q}")
        return f"Facebook এ '{query}' খোঁজা হচ্ছে।"

    def search_wikipedia(self, query: str) -> str:
        if not query:
            return "Wikipedia এ কী খুঁজব বলুন।"
        has_bn = any("\u0980" <= c <= "\u09FF" for c in query)
        sub = "bn" if has_bn else "en"
        q = urllib.parse.quote_plus(query)
        _chrome_open(f"https://{sub}.wikipedia.org/wiki/Special:Search?search={q}")
        return f"Wikipedia এ '{query}' খোলা হয়েছে।"

    def search_maps(self, query: str) -> str:
        if not query:
            return "কোথায় খুঁজব বলুন।"
        q = urllib.parse.quote_plus(query)
        _chrome_open(f"https://www.google.com/maps/search/?api=1&query={q}")
        return f"Google Maps এ '{query}' দেখাচ্ছি।"

    def search_github(self, query: str) -> str:
        if not query:
            _chrome_open(SITES["github"])
            return "GitHub খোলা হয়েছে।"
        q = urllib.parse.quote_plus(query)
        _chrome_open(f"https://github.com/search?q={q}")
        return f"GitHub এ '{query}' সার্চ করা হয়েছে।"

    def search_translate(self, query: str, target_lang: str = "") -> str:
        if not query:
            _chrome_open(SITES["translate"])
            return "Google Translate খোলা হয়েছে।"
        has_bn = any("\u0980" <= c <= "\u09FF" for c in query)
        tl = target_lang or ("en" if has_bn else "bn")
        q = urllib.parse.quote_plus(query)
        _chrome_open(f"https://translate.google.com/?sl=auto&tl={tl}&text={q}&op=translate")
        return f"Google Translate এ '{query[:40]}' অনুবাদ দেখাচ্ছি।"

    def search_stackoverflow(self, query: str) -> str:
        if not query:
            _chrome_open(SITES["stackoverflow"])
            return "StackOverflow খোলা হয়েছে।"
        q = urllib.parse.quote_plus(query)
        _chrome_open(f"https://stackoverflow.com/search?q={q}")
        return f"StackOverflow-এ '{query}' খোঁজা হচ্ছে।"

    def search_scholar(self, query: str) -> str:
        if not query:
            _chrome_open("https://scholar.google.com")
            return "Google Scholar খোলা হয়েছে।"
        q = urllib.parse.quote_plus(query)
        _chrome_open(f"https://scholar.google.com/scholar?q={q}")
        return f"Google Scholar-এ '{query}' খোঁজা হচ্ছে।"

    def search_images(self, query: str) -> str:
        if not query:
            _chrome_open("https://images.google.com")
            return "Google Images খোলা হয়েছে।"
        q = urllib.parse.quote_plus(query)
        _chrome_open(f"https://www.google.com/search?tbm=isch&q={q}")
        return f"Google Images-এ '{query}' খোঁজা হচ্ছে।"

    def search_shopping(self, query: str, site: str = "daraz") -> str:
        s = (site or "daraz").lower().strip()
        if not query:
            _chrome_open(SITES.get(s, SITES["daraz"]))
            return f"{s.title()} খোলা হয়েছে।"
        q = urllib.parse.quote_plus(query)
        if s == "amazon":
            _chrome_open(f"https://www.amazon.com/s?k={q}")
        else:
            _chrome_open(f"https://www.daraz.com.bd/catalog/?q={q}")
        return f"{s.title()}-এ '{query}' খোঁজা হচ্ছে।"

    def search_spotify(self, query: str) -> str:
        if not query:
            _chrome_open("https://open.spotify.com")
            return "Spotify খোলা হয়েছে।"
        q = urllib.parse.quote(query)
        _chrome_open(f"https://open.spotify.com/search/{q}")
        return f"Spotify-এ '{query}' খোঁজা হচ্ছে।"

    def compose_email(self, to: str = "", subject: str = "", body: str = "") -> str:
        """Open Gmail compose window prefilled with recipient/subject/body."""
        params: dict[str, str] = {"view": "cm", "fs": "1"}
        if to:
            params["to"] = to.strip()
        if subject:
            params["su"] = subject.strip()
        if body:
            params["body"] = body.strip()
        qs = urllib.parse.urlencode(params)
        _chrome_open(f"https://mail.google.com/mail/?{qs}")
        return "Gmail compose খোলা হয়েছে।"

    # ── Continuous Scroll (Thread-safe, single active thread) ─────
    def _start_scroll(self, delta: int, interval_sec: float = 0.16) -> str:
        global _scroll_thread, _scroll_running, _scroll_gen, _scroll_direction
        with _scroll_lock:
            _scroll_gen += 1
            my_gen = _scroll_gen
            _scroll_running = True
            _scroll_direction = "up" if delta > 0 else "down"

        step_delay = max(0.05, float(interval_sec))

        def _loop():
            while True:
                with _scroll_lock:
                    if not _scroll_running or my_gen != _scroll_gen:
                        break
                try:
                    pyautogui.scroll(delta)
                except Exception:
                    break
                time.sleep(step_delay)

        t = threading.Thread(target=_loop, daemon=True)
        with _scroll_lock:
            _scroll_thread = t
        t.start()
        return "Scroll শুরু হয়েছে।"

    def start_scroll_down(self, speed: int = 3, slow: bool = False) -> str:
        px = 55 if slow else max(45, abs(int(speed)) * 35)
        interval = 0.24 if slow else 0.16
        self._start_scroll(-px, interval_sec=interval)
        return "ধীরে ধীরে নিচে scroll করছি। থামাতে বলুন 'থামো'।"

    def start_scroll_up(self, speed: int = 3, slow: bool = False) -> str:
        px = 55 if slow else max(45, abs(int(speed)) * 35)
        interval = 0.24 if slow else 0.16
        self._start_scroll(px, interval_sec=interval)
        return "ধীরে ধীরে উপরে scroll করছি। থামাতে বলুন 'থামো'।"

    def stop_scroll(self) -> str:
        global _scroll_running, _scroll_gen, _scroll_direction
        with _scroll_lock:
            _scroll_running = False
            _scroll_gen += 1
            _scroll_direction = ""
        return "Scroll থামানো হয়েছে।"

    def is_scrolling(self) -> bool:
        with _scroll_lock:
            return _scroll_running

    def get_scroll_direction(self) -> str:
        with _scroll_lock:
            return _scroll_direction

    # ── Single scroll ─────────────────────────────────────────────
    def scroll_up(self, amount: int = 5):
        pyautogui.scroll(amount * 80)

    def scroll_down(self, amount: int = 5):
        pyautogui.scroll(-amount * 80)

    def scroll_top(self):
        self.stop_scroll()
        pyautogui.hotkey("ctrl", "Home")

    def scroll_bottom(self):
        self.stop_scroll()
        pyautogui.hotkey("ctrl", "End")

    # ── YouTube keyboard controls ─────────────────────────────────
    def yt_play_pause(self) -> str:
        pyautogui.press("k")
        return "Play/Pause!"

    def yt_mute(self) -> str:
        pyautogui.press("m")
        return "Mute!"

    def yt_fullscreen(self) -> str:
        pyautogui.press("f")
        return "Fullscreen!"

    def yt_forward(self, seconds: int = 10) -> str:
        pyautogui.press("l")
        return f"{seconds} সেকেন্ড এগিয়ে গেলাম!"

    def yt_backward(self, seconds: int = 10) -> str:
        pyautogui.press("j")
        return f"{seconds} সেকেন্ড পিছিয়ে গেলাম!"

    def yt_next(self) -> str:
        pyautogui.hotkey("shift", "n")
        return "পরের ভিডিও!"

    def yt_prev(self) -> str:
        pyautogui.hotkey("shift", "p")
        return "আগের ভিডিও!"

    def yt_speed_up(self) -> str:
        pyautogui.hotkey("shift", ".")
        return "Speed বাড়ানো হয়েছে!"

    def yt_speed_down(self) -> str:
        pyautogui.hotkey("shift", ",")
        return "Speed কমানো হয়েছে!"

    def yt_speed_normal(self) -> str:
        for _ in range(4):
            pyautogui.hotkey("shift", ",")
            time.sleep(0.1)
        return "Speed normal করা হয়েছে!"

    # ── Tab controls ──────────────────────────────────────────────
    def new_tab(self):
        pyautogui.hotkey("ctrl", "t")

    def close_tab(self):
        pyautogui.hotkey("ctrl", "w")

    def reopen_closed_tab(self) -> str:
        pyautogui.hotkey("ctrl", "shift", "t")
        return "আগের বন্ধ করা ট্যাব খোলা হয়েছে!"

    def close_window(self):
        pyautogui.hotkey("ctrl", "shift", "w")

    def goto_tab_by_name(self, name: str) -> str:
        if not name:
            return "Tab name missing."
        pyautogui.hotkey("ctrl", "shift", "a")
        time.sleep(0.5)
        pyautogui.typewrite(name, interval=0.04)
        time.sleep(0.4)
        pyautogui.press("enter")
        return f"Switched to tab: {name}"

    def tab_by_number(self, n: int) -> str:
        if 1 <= n <= 8:
            pyautogui.hotkey("ctrl", str(n))
            return f"Tab {n}."
        if n >= 9:
            pyautogui.hotkey("ctrl", "9")
            return "Last tab."
        return "Invalid tab number."

    def next_tab(self):
        pyautogui.hotkey("ctrl", "tab")

    def prev_tab(self):
        pyautogui.hotkey("ctrl", "shift", "tab")

    def refresh(self):
        pyautogui.hotkey("ctrl", "r")

    def go_back(self):
        pyautogui.hotkey("alt", "left")

    def go_forward(self):
        pyautogui.hotkey("alt", "right")

    def fullscreen(self):
        pyautogui.press("f11")

    def zoom_in(self):
        pyautogui.hotkey("ctrl", "+")

    def zoom_out(self):
        pyautogui.hotkey("ctrl", "-")

    def zoom_reset(self):
        pyautogui.hotkey("ctrl", "0")

    def open_browser_history(self):
        pyautogui.hotkey("ctrl", "h")

    def open_browser_downloads(self):
        pyautogui.hotkey("ctrl", "j")

    def bookmark_page(self):
        pyautogui.hotkey("ctrl", "d")
