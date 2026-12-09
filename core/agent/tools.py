# -*- coding: utf-8 -*-
"""
Algora 2.0 — Agent Tools Registry (Singleton tools + Safety guard + Tool Pruning)
"""

import os
import time
from typing import Callable
from utils.logger import log

# Lazy-initialized singletons so state/locks are shared and zero overhead per step
_sc = None
_br = None
_fm = None
_sr = None
_timer_setter: Callable[[int, str], str] | None = None


def register_timer_setter(fn: Callable[[int, str], str] | None):
    """Allow Brain to hook its live TimerManager into agent/preset tool execution."""
    global _timer_setter
    _timer_setter = fn


def _get_sc():
    global _sc
    if _sc is None:
        from tools.system_control import SystemControl
        _sc = SystemControl()
    return _sc


def _get_br():
    global _br
    if _br is None:
        from tools.browser import Browser
        _br = Browser()
    return _br


def _get_fm():
    global _fm
    if _fm is None:
        from tools.file_manager import FileManager
        _fm = FileManager()
    return _fm


def _get_sr():
    global _sr
    if _sr is None:
        from tools.screen_reader import ScreenReader
        _sr = ScreenReader()
    return _sr


# ─────────────────────────────────────────────────────────────────
# Window focus helpers
# ─────────────────────────────────────────────────────────────────
def _ensure_algora_minimized():
    try:
        from tools.window_manager import find_window, get_active_window_title, minimize_window
        active = get_active_window_title().lower()
        if "algora" in active:
            w = find_window("Algora")
            if w:
                minimize_window(w)
                time.sleep(0.35)
    except Exception:
        pass


def _focus_browser() -> bool:
    try:
        from tools.window_manager import focus_window
        for b in ["Chrome", "Edge", "Firefox", "Brave", "Opera"]:
            if focus_window(b):
                return True
    except Exception:
        pass
    return False


# ─────────────────────────────────────────────────────────────────
# Tool Implementations
# ─────────────────────────────────────────────────────────────────
def _open_app(params: dict) -> str:
    name = params.get("app_name", "")
    if not name:
        return "App name missing."
    _ensure_algora_minimized()
    return _get_sc().open_app(name)


def _close_app(params: dict) -> str:
    name = params.get("app_name", "")
    if not name:
        return "App name missing for close."
    return _get_sc().close_app(name)


def _focus_app(params: dict) -> str:
    from tools.window_manager import focus_window
    name = params.get("name") or params.get("app_name", "")
    if not name:
        return "Name missing."
    return f"Focused: {name}" if focus_window(name) else f"Window not found: {name}"


def _open_site(params: dict) -> str:
    site = params.get("site", "") or params.get("name", "") or params.get("url", "")
    if not site:
        return "Site missing."
    result = _get_br().open_site(site)
    time.sleep(2.0)
    _focus_browser()
    time.sleep(0.4)
    return result


def _goto_url(params: dict) -> str:
    url = params.get("url", "")
    if not url:
        return "URL missing."
    return _get_br().goto_url(url)


def _smart_search(params: dict) -> str:
    q = params.get("query", "")
    if not q:
        return "Query missing."
    return _get_br().url_search(q)


def _web_search(params: dict) -> str:
    q = params.get("query", "")
    if not q:
        return "Query missing."
    return _get_br().search_google(q)


def _youtube_search(params: dict) -> str:
    q = params.get("query", "")
    if not q:
        return "Query missing."
    return _get_br().search_youtube(q)


def _youtube_play(params: dict) -> str:
    q = params.get("query", "")
    if not q:
        return "Query missing."
    return _get_br().play_on_youtube(q)


def _youtube_playlist(params: dict) -> str:
    q = params.get("query", "") or "bangla song"
    return _get_br().play_playlist_on_youtube(q)


def _window_action(params: dict) -> str:
    from tools.window_manager import (
        focus_window,
        maximize_target_or_active,
        minimize_target_or_active,
    )

    action = (params.get("action") or "minimize").strip().lower()
    target = (params.get("target") or "").strip()
    if action == "minimize":
        return minimize_target_or_active(target)
    if action == "maximize":
        return maximize_target_or_active(target)
    if action == "show_desktop":
        return _get_sc().show_desktop()
    if action == "switch":
        return _get_sc().switch_window()
    if action == "focus" and target:
        return f"Focused {target}" if focus_window(target) else f"Window not found: {target}"
    return minimize_target_or_active(target)


def _open_folder(params: dict) -> str:
    from tools.file_manager import resolve_folder_path

    folder = (params.get("folder") or "downloads").strip()
    path = resolve_folder_path(folder)
    if os.path.isdir(path):
        os.startfile(path)
        return f"Opened folder: {os.path.basename(path) or path}"
    return _get_sc().open_folder(folder)


def _find_and_copy_file(params: dict) -> str:
    filename = (params.get("filename") or params.get("query") or "").strip()
    folder = (params.get("folder") or "downloads").strip()
    reveal = bool(params.get("reveal", False))
    if not filename:
        raise ValueError("Filename missing.")
    fm = _get_fm()
    found = fm.find_file(filename, folder=folder)
    if not found:
        raise FileNotFoundError(f"'{filename}' ফাইলটি {folder} ফোল্ডারে খুঁজে পাওয়া যায়নি।")
    if not fm.copy_file_to_clipboard(found):
        raise RuntimeError(f"'{os.path.basename(found)}' ক্লিপবোর্ডে কপি করা যায়নি।")
    if reveal:
        fm.select_file_in_explorer(found)
    return f"Copied file to clipboard: {os.path.basename(found)}"


def _prepare_whatsapp_chat(contact: str) -> bool:
    """Open & focus WhatsApp Desktop (or Web fallback) and open chat with `contact`."""
    import pyautogui
    from tools.window_manager import focus_window, wait_for_window

    _ensure_algora_minimized()
    sc = _get_sc()
    sc.open_app("WhatsApp")
    w = wait_for_window("WhatsApp", timeout=5.5)
    if w is not None:
        focus_window(w)
        time.sleep(0.45)
        pyautogui.hotkey("ctrl", "f")
        time.sleep(0.45)
        pyautogui.hotkey("ctrl", "a")
        pyautogui.press("backspace")
        time.sleep(0.15)
        sc.type_text(contact)
        time.sleep(1.1)
        pyautogui.press("enter")
        time.sleep(0.8)
        return True

    # Fallback: WhatsApp Web in Chrome
    _get_br().open_site("whatsapp")
    time.sleep(4.5)
    _focus_browser()
    time.sleep(0.5)
    pyautogui.hotkey("ctrl", "alt", "/")
    time.sleep(0.45)
    sc.type_text(contact)
    time.sleep(1.2)
    pyautogui.press("enter")
    time.sleep(0.8)
    return True


def _whatsapp_send_text(params: dict) -> str:
    import pyautogui

    contact = (params.get("contact") or "").strip()
    message = (params.get("message") or "").strip()
    if not contact or not message:
        raise ValueError("Contact or message missing for WhatsApp.")
    _prepare_whatsapp_chat(contact)
    _get_sc().type_text(message)
    time.sleep(0.25)
    pyautogui.press("enter")
    return f"WhatsApp এ {contact}-কে মেসেজ পাঠানো হয়েছে!"


def _whatsapp_send_file(params: dict) -> str:
    import pyautogui

    contact = (params.get("contact") or "").strip()
    filename = (params.get("filename") or "").strip()
    folder = (params.get("folder") or "downloads").strip()
    caption = (params.get("caption") or "").strip()
    if not contact or not filename:
        raise ValueError("Contact or filename missing for WhatsApp file send.")

    # 1. Verify file exists BEFORE opening WhatsApp (fail fast & safe!)
    fm = _get_fm()
    found_path = fm.find_file(filename, folder=folder)
    if not found_path:
        raise FileNotFoundError(f"'{filename}' ফাইলটি {folder} ফোল্ডারে খুঁজে পাওয়া যায়নি।")

    # 2. Open WhatsApp and navigate to contact chat
    _prepare_whatsapp_chat(contact)

    # 3. Place CF_HDROP file object onto clipboard AFTER contact search (so pyperclip text didn't overwrite it)
    if not fm.copy_file_to_clipboard(found_path):
        raise RuntimeError(f"'{os.path.basename(found_path)}' ফাইলটি ক্লিপবোর্ডে কপি করা যায়নি।")
    time.sleep(0.25)

    # 4. Paste attachment and send
    pyautogui.hotkey("ctrl", "v")
    time.sleep(1.8)
    if caption:
        _get_sc().type_text(caption)
        time.sleep(0.3)
    pyautogui.press("enter")
    return f"WhatsApp এ {contact}-কে '{os.path.basename(found_path)}' ফাইল পাঠানো হয়েছে!"


def _set_timer_tool(params: dict) -> str:
    secs = int(float(params.get("seconds", 60)))
    label = (params.get("label") or "").strip()
    if _timer_setter is not None:
        return _timer_setter(secs, label)
    from tools.productivity import TimerManager

    return TimerManager().set_timer(secs, label)


def _add_note_tool(params: dict) -> str:
    from tools.productivity import add_note

    return add_note(params.get("text", ""))


def _add_todo_tool(params: dict) -> str:
    from tools.productivity import add_todo

    return add_todo(params.get("text", ""))


def _brightness_tool(params: dict) -> str:
    direction = (params.get("direction") or "up").strip().lower()
    level = params.get("level")
    if level is not None:
        return _get_sc().set_brightness(absolute=int(level))
    return _get_sc().set_brightness(+15 if direction == "up" else -15)


def _weather_tool(params: dict) -> str:
    from tools.web_qa import get_weather

    city = (params.get("city") or "Dhaka").strip()
    return get_weather(city)


def _system_status_tool(params: dict) -> str:
    return _get_sc().get_system_status()


def _new_tab(params: dict) -> str:
    if not _focus_browser():
        return "Browser not open."
    time.sleep(0.25)
    b = _get_br()
    b.new_tab()
    url = params.get("url", "")
    if url:
        time.sleep(0.35)
        return b.goto_url(url)
    return "New tab opened."


def _close_tab(params: dict) -> str:
    if not _focus_browser():
        return "Browser not focused."
    time.sleep(0.25)
    _get_br().close_tab()
    return "Tab closed."


def _switch_tab(params: dict) -> str:
    if not _focus_browser():
        return "Browser not open."
    time.sleep(0.25)
    name = params.get("name", "")
    n = params.get("number")
    b = _get_br()
    if name:
        return b.goto_tab_by_name(name)
    if n is not None:
        return b.tab_by_number(int(n))
    b.next_tab()
    return "Next tab."


def _type_text(params: dict) -> str:
    text = params.get("text", "")
    if not text:
        return "Text missing."
    _ensure_algora_minimized()
    time.sleep(0.35)
    return _get_sc().type_text(text)


def _press_key(params: dict) -> str:
    key = params.get("key", "enter").lower()
    _ensure_algora_minimized()
    time.sleep(0.2)
    sc = _get_sc()
    if key in ("enter", "return"):
        sc.press_enter()
    elif key in ("backspace", "back"):
        sc.press_backspace()
    else:
        import pyautogui
        pyautogui.press(key)
    return f"Pressed {key}."


def _hotkey(params: dict) -> str:
    import pyautogui
    keys = params.get("keys", "")
    if not keys:
        return "Keys missing."
    _ensure_algora_minimized()
    time.sleep(0.2)
    parts = [k.strip() for k in keys.split("+")]
    pyautogui.hotkey(*parts)
    return f"Hotkey: {keys}"


def _scroll(params: dict) -> str:
    _focus_browser() or _ensure_algora_minimized()
    time.sleep(0.25)
    direction = params.get("direction", "down").lower()
    amount = int(params.get("amount", 5))
    b = _get_br()
    if direction == "up":
        b.scroll_up(amount)
    elif direction == "top":
        b.scroll_top()
    elif direction == "bottom":
        b.scroll_bottom()
    else:
        b.scroll_down(amount)
    return f"Scrolled {direction}."


def _scroll_continuous(params: dict) -> str:
    _focus_browser() or _ensure_algora_minimized()
    time.sleep(0.25)
    direction = params.get("direction", "down").lower()
    b = _get_br()
    return b.start_scroll_up() if direction == "up" else b.start_scroll_down()


def _scroll_stop(params: dict) -> str:
    return _get_br().stop_scroll()


def _screenshot(params: dict) -> str:
    return _get_sc().screenshot()


def _screen_click(params: dict) -> str:
    query = params.get("query", "") or params.get("text", "")
    if not query:
        return "Query missing."
    _ensure_algora_minimized()
    time.sleep(0.45)
    return _get_sr().find_and_click_vision(query)


def _calculate(params: dict) -> str:
    from tools.calculator import calculate
    expr = params.get("expression", "") or params.get("query", "")
    if not expr:
        return "Expression missing."
    return calculate(expr)


def _volume(params: dict) -> str:
    sc = _get_sc()
    direction = params.get("direction", "up").lower()
    if direction == "up":
        sc.volume_up()
    elif direction == "down":
        sc.volume_down()
    elif direction == "mute":
        sc.mute()
    return f"Volume {direction}."


def _media_control(params: dict) -> str:
    _focus_browser()
    time.sleep(0.2)
    b = _get_br()
    action = params.get("action", "play_pause").lower()
    map_ = {
        "play_pause": b.yt_play_pause, "play": b.yt_play_pause, "pause": b.yt_play_pause,
        "next": b.yt_next, "previous": b.yt_prev,
        "forward": b.yt_forward, "backward": b.yt_backward,
        "speed_up": b.yt_speed_up, "speed_down": b.yt_speed_down,
        "fullscreen": b.yt_fullscreen, "mute": b.yt_mute,
    }
    return map_.get(action, b.yt_play_pause)()


def _file_organize(params: dict) -> str:
    return _get_fm().organize_desktop()


def _file_restore(params: dict) -> str:
    return _get_fm().restore_desktop()


def _system_power(params: dict) -> str:
    """SAFETY GUARD: Never execute shutdown/restart unconfirmed from the agent."""
    action = params.get("action", "lock").lower().strip()
    if action in ("shutdown", "restart"):
        log(f"[agent] Blocked unconfirmed power action: {action}", "WARN")
        return f"CONFIRM_POWER:{action}"
    sc = _get_sc()
    if action == "sleep":
        return sc.sleep()
    return sc.lock()


def _news(params: dict) -> str:
    from tools.news import format_news_response, get_news
    topic = params.get("topic", "bangladesh")
    return format_news_response(get_news(topic, 5), topic)


def _tell_time(params: dict) -> str:
    return _get_sc().get_time()


def _tell_date(params: dict) -> str:
    return _get_sc().get_date()


def _wait(params: dict) -> str:
    seconds = min(float(params.get("seconds", 1)), 30.0)
    time.sleep(seconds)
    return f"Waited {seconds}s."


def _remember(params: dict) -> str:
    from core.long_memory import remember
    cat = params.get("category", "notes")
    key = params.get("key", "info")
    val = params.get("value", "")
    return remember(cat, key, val) if val else "Value missing."


def _llm_answer(params: dict) -> str:
    from core.llm import chat
    question = params.get("question", "") or params.get("query", "")
    lang = params.get("language", "auto")
    if not question:
        return "Question missing."
    return chat(question, history=[], language=lang)


def _set_volume_tool(params: dict) -> str:
    lvl = int(float(params.get("level", params.get("percent", 50))))
    return _get_sc().set_volume_percent(lvl)


def _snap_window_tool(params: dict) -> str:
    side = (params.get("side") or "left").strip().lower()
    return _get_sc().snap_window(side=side)


def _disk_space_tool(params: dict) -> str:
    return _get_sc().get_disk_space()


def _wifi_info_tool(params: dict) -> str:
    return _get_sc().get_wifi_info()


def _currency_convert_tool(params: dict) -> str:
    from tools.utilities import convert_currency
    q = (params.get("query") or "").strip()
    return convert_currency(q)


def _world_time_tool(params: dict) -> str:
    from tools.utilities import get_world_time
    city = (params.get("city") or params.get("query") or "London").strip()
    return get_world_time(city)


def _generate_password_tool(params: dict) -> str:
    from tools.utilities import generate_password
    n = int(float(params.get("length", 16)))
    return generate_password(length=n, copy=True)


def _find_local_file_tool(params: dict) -> str:
    q = (params.get("query") or params.get("filename") or "").strip()
    folder = (params.get("folder") or "").strip() or None
    if not q:
        return "Filename query missing."
    items = _get_fm().search_files_across_folders(q, folder=folder, limit=5)
    if not items:
        return f"File '{q}' not found."
    return "\n".join(f"{i}. {it['name']} [{it['folder']}] — {it['path']}" for i, it in enumerate(items, 1))


def _free_gpu_tool(params: dict) -> str:
    from core.ollama_manager import unload_all_models
    ok, msg = unload_all_models()
    return msg if ok else f"Could not free GPU: {msg}"


def _windows_theme_tool(params: dict) -> str:
    mode = (params.get("mode") or "dark").strip().lower()
    return _get_sc().set_windows_theme(mode=mode)


def _compose_email_tool(params: dict) -> str:
    return _get_br().compose_email(
        to=str(params.get("to") or ""),
        subject=str(params.get("subject") or ""),
        body=str(params.get("body") or ""),
    )


def _virtual_desktop_tool(params: dict) -> str:
    act = (params.get("action") or "new").strip().lower()
    sc = _get_sc()
    if act == "close":
        return sc.close_virtual_desktop()
    if act in ("next", "prev", "previous"):
        return sc.switch_virtual_desktop(act)
    return sc.new_virtual_desktop()


# ─────────────────────────────────────────────────────────────────
# TOOLS REGISTRY (with category tags for dynamic tool pruning)
# ─────────────────────────────────────────────────────────────────
TOOLS = {
    "open_app": {"fn": _open_app, "cat": "app", "desc": "Open Windows app", "params": {"app_name": "str"}},
    "close_app": {"fn": _close_app, "cat": "app", "desc": "Close app by name", "params": {"app_name": "str"}},
    "focus_app": {"fn": _focus_app, "cat": "app", "desc": "Focus open window", "params": {"name": "str"}},
    "open_site": {"fn": _open_site, "cat": "browser", "desc": "Open site (facebook/youtube/gmail/github/etc.)", "params": {"site": "str"}},
    "goto_url": {"fn": _goto_url, "cat": "browser", "desc": "Open URL", "params": {"url": "str"}},
    "smart_search": {"fn": _smart_search, "cat": "browser", "desc": "Open URL or Google search", "params": {"query": "str"}},
    "web_search": {"fn": _web_search, "cat": "browser", "desc": "Google search", "params": {"query": "str"}},
    "youtube_search": {"fn": _youtube_search, "cat": "browser", "desc": "YouTube search", "params": {"query": "str"}},
    "youtube_play": {"fn": _youtube_play, "cat": "browser", "desc": "Play top YouTube result", "params": {"query": "str"}},
    "youtube_playlist": {"fn": _youtube_playlist, "cat": "browser", "desc": "Autoplay YouTube playlist", "params": {"query": "str"}},
    "window_action": {"fn": _window_action, "cat": "app", "desc": "Window minimize|maximize|show_desktop|switch|focus", "params": {"action": "str", "target": "str?"}},
    "open_folder": {"fn": _open_folder, "cat": "file", "desc": "Open folder (downloads|documents|desktop|pictures)", "params": {"folder": "str"}},
    "find_and_copy_file": {"fn": _find_and_copy_file, "cat": "file", "desc": "Fuzzy-find file in folder & copy to clipboard", "params": {"filename": "str", "folder": "str?"}},
    "whatsapp_send_text": {"fn": _whatsapp_send_text, "cat": "app", "desc": "Send WhatsApp text message to contact", "params": {"contact": "str", "message": "str"}},
    "whatsapp_send_file": {"fn": _whatsapp_send_file, "cat": "file", "desc": "Find file in folder & send to WhatsApp contact", "params": {"contact": "str", "filename": "str", "folder": "str?", "caption": "str?"}},
    "new_tab": {"fn": _new_tab, "cat": "tab", "desc": "New browser tab", "params": {"url": "str?"}},
    "close_tab": {"fn": _close_tab, "cat": "tab", "desc": "Close current tab", "params": {}},
    "switch_tab": {"fn": _switch_tab, "cat": "tab", "desc": "Switch tab by name or number", "params": {"name": "str?", "number": "int?"}},
    "type_text": {"fn": _type_text, "cat": "keyboard", "desc": "Type into focused window (Bangla ok)", "params": {"text": "str"}},
    "press_key": {"fn": _press_key, "cat": "keyboard", "desc": "Press key (enter/backspace/tab/esc)", "params": {"key": "str"}},
    "hotkey": {"fn": _hotkey, "cat": "keyboard", "desc": "Key combo e.g. 'ctrl+f', 'alt+f4'", "params": {"keys": "str"}},
    "scroll": {"fn": _scroll, "cat": "scroll", "desc": "Scroll up|down|top|bottom", "params": {"direction": "str", "amount": "int?"}},
    "scroll_continuous": {"fn": _scroll_continuous, "cat": "scroll", "desc": "Continuous auto-scroll", "params": {"direction": "str"}},
    "scroll_stop": {"fn": _scroll_stop, "cat": "scroll", "desc": "Stop auto-scroll", "params": {}},
    "screenshot": {"fn": _screenshot, "cat": "screen", "desc": "Save screenshot", "params": {}},
    "screen_click": {"fn": _screen_click, "cat": "screen", "desc": "Find UI text/element on screen & click", "params": {"query": "str"}},
    "calculate": {"fn": _calculate, "cat": "system", "desc": "Calculate math/units", "params": {"expression": "str"}},
    "volume": {"fn": _volume, "cat": "media", "desc": "Volume up|down|mute", "params": {"direction": "str"}},
    "media_control": {"fn": _media_control, "cat": "media", "desc": "YT play_pause|next|previous|forward|backward|speed_up|speed_down|fullscreen|mute", "params": {"action": "str"}},
    "file_organize": {"fn": _file_organize, "cat": "system", "desc": "Organize desktop files", "params": {}},
    "file_restore": {"fn": _file_restore, "cat": "system", "desc": "Restore desktop files", "params": {}},
    "system_power": {"fn": _system_power, "cat": "system", "desc": "Power lock|sleep (shutdown requires confirmation)", "params": {"action": "str"}},
    "news": {"fn": _news, "cat": "info", "desc": "Latest news (bangladesh|tech|world|sports)", "params": {"topic": "str"}},
    "tell_time": {"fn": _tell_time, "cat": "info", "desc": "Current time", "params": {}},
    "tell_date": {"fn": _tell_date, "cat": "info", "desc": "Current date", "params": {}},
    "set_timer": {"fn": _set_timer_tool, "cat": "info", "desc": "Set countdown timer", "params": {"seconds": "int", "label": "str?"}},
    "add_note": {"fn": _add_note_tool, "cat": "info", "desc": "Save note", "params": {"text": "str"}},
    "add_todo": {"fn": _add_todo_tool, "cat": "info", "desc": "Add todo item", "params": {"text": "str"}},
    "brightness": {"fn": _brightness_tool, "cat": "system", "desc": "Screen brightness up|down or level", "params": {"direction": "str", "level": "int?"}},
    "weather_report": {"fn": _weather_tool, "cat": "info", "desc": "Weather for city", "params": {"city": "str?"}},
    "system_status": {"fn": _system_status_tool, "cat": "system", "desc": "CPU/RAM/Disk status", "params": {}},
    "disk_space": {"fn": _disk_space_tool, "cat": "system", "desc": "Free storage per drive", "params": {}},
    "wifi_info": {"fn": _wifi_info_tool, "cat": "system", "desc": "Connected Wi-Fi SSID & signal", "params": {}},
    "free_gpu": {"fn": _free_gpu_tool, "cat": "system", "desc": "Unload Ollama GPU VRAM", "params": {}},
    "windows_theme": {"fn": _windows_theme_tool, "cat": "system", "desc": "Set Windows dark|light theme", "params": {"mode": "str"}},
    "set_volume": {"fn": _set_volume_tool, "cat": "media", "desc": "Set exact master volume 0-100%", "params": {"level": "int"}},
    "snap_window": {"fn": _snap_window_tool, "cat": "app", "desc": "Snap active window left|right", "params": {"side": "str"}},
    "virtual_desktop": {"fn": _virtual_desktop_tool, "cat": "app", "desc": "Virtual desktop new|close|next|prev", "params": {"action": "str"}},
    "find_local_file": {"fn": _find_local_file_tool, "cat": "file", "desc": "Search files across user folders", "params": {"query": "str", "folder": "str?"}},
    "currency_convert": {"fn": _currency_convert_tool, "cat": "info", "desc": "Live currency conversion", "params": {"query": "str"}},
    "world_time": {"fn": _world_time_tool, "cat": "info", "desc": "Local time for world city", "params": {"city": "str"}},
    "generate_password": {"fn": _generate_password_tool, "cat": "info", "desc": "Generate strong random password", "params": {"length": "int?"}},
    "compose_email": {"fn": _compose_email_tool, "cat": "browser", "desc": "Open Gmail compose draft", "params": {"to": "str?", "subject": "str?", "body": "str?"}},
    "wait": {"fn": _wait, "cat": "core", "desc": "Wait seconds (max 30)", "params": {"seconds": "float"}},
    "remember": {"fn": _remember, "cat": "info", "desc": "Save user fact", "params": {"category": "str", "key": "str", "value": "str"}},
    "llm_answer": {"fn": _llm_answer, "cat": "core", "desc": "Answer general question", "params": {"question": "str"}},
}


def call_tool(tool_name: str, parameters: dict) -> str:
    if tool_name not in TOOLS:
        log(f"[agent] Unknown tool: {tool_name}", "ERROR")
        return f"Unknown tool: {tool_name}"
    try:
        return TOOLS[tool_name]["fn"](parameters or {})
    except Exception as e:
        log(f"[agent] Tool {tool_name} failed: {e}", "ERROR")
        raise


def select_tools_for_goal(goal: str) -> str:
    """Dynamic tool pruning: emit ONLY compact schemas for categories relevant to `goal`."""
    g = (goal or "").lower()
    cats = {"core"}

    if any(w in g for w in ("app", "open", "close", "বন্ধ", "খোলো", "খুলে", "notepad", "calc", "whatsapp", "spotify", "vscode", "code", "word", "excel", "discord", "telegram", "window", "focus")):
        cats.update({"app", "keyboard"})
    if any(w in g for w in ("site", "web", "url", ".com", ".dev", ".org", "google", "youtube", "yt", "facebook", "fb", "search", "খোঁজো", "সার্চ", "play", "চালাও", "github", "gmail", "insta")):
        cats.add("browser")
    if any(w in g for w in ("tab", "ট্যাব")):
        cats.add("tab")
    if any(w in g for w in ("type", "write", "লিখো", "লেখো", "টাইপ", "message", "মেসেজ", "enter", "copy", "paste", "hotkey", "ctrl", "alt", "press")):
        cats.add("keyboard")
    if any(w in g for w in ("scroll", "স্ক্রল")):
        cats.update({"scroll", "tab", "browser"})
    if any(w in g for w in ("click", "ক্লিক", "screen", "স্ক্রিন", "screenshot")):
        cats.add("screen")
    if any(w in g for w in ("volume", "ভলিউম", "mute", "pause", "speed", "next", "video", "গান", "সাউন্ড")):
        cats.update({"media", "browser"})
    if any(w in g for w in ("calc", "হিসাব", "desktop", "ডেস্কটপ", "lock", "sleep", "power", "news", "খবর", "time", "date", "remember", "মনে রাখো", "timer", "টাইমার", "note", "নোট", "todo", "brightness", "weather", "আবহাওয়া", "disk", "ডিস্ক", "wifi", "currency", "usd", "bdt", "password", "gpu", "theme", "dark", "light")):
        cats.update({"system", "info"})
    if any(w in g for w in ("file", "ফাইল", "folder", "ফোল্ডার", "download", "ডাউনলোড", "document", "ডকুমেন্ট", "send", "পাঠাও", "attach", "pdf", "doc", "whatsapp", "হোয়াটসঅ্যাপ", "find", "খুঁজো")):
        cats.update({"file", "app"})
    if any(w in g for w in ("email", "mail", "gmail", "ইমেইল", "মেইল")):
        cats.add("browser")

    # If goal was vague and only 'core' matched, add compact app/browser/keyboard basics
    if cats == {"core"}:
        cats.update({"app", "browser", "keyboard"})

    lines = []
    for name, info in TOOLS.items():
        if info["cat"] not in cats:
            continue
        pstr = ", ".join(f"{k}:{v}" for k, v in info["params"].items())
        lines.append(f"- {name}({pstr}): {info['desc']}")
    return "\n".join(lines)


def tools_for_prompt() -> str:
    lines = []
    for name, info in TOOLS.items():
        pstr = ", ".join(f"{k}:{v}" for k, v in info["params"].items())
        lines.append(f"- {name}({pstr}): {info['desc']}")
    return "\n".join(lines)
