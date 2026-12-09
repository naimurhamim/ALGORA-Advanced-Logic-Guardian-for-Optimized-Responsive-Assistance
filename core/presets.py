# -*- coding: utf-8 -*-
"""
A.L.G.O.R.A 2.0 — Zero-Token Preset Routines & Custom Macro Engine
Provides 16 built-in multi-step desktop routines + user-defined custom presets stored in data/presets.json.
Every preset executes locally with 0 LLM API tokens.
"""

import json
import os
import re
import time
from threading import Lock

from config import DATA_DIR

PRESETS_FILE = os.path.join(DATA_DIR, "presets.json")
_lock = Lock()

# 16 Built-in Zero-Token Routines (Zero Unicode Emojis — uses SVG icon names)
BUILTIN_PRESETS: list[dict] = [
    {
        "id": "coding_mode",
        "name": "Coding Mode",
        "icon": "code",
        "builtin": True,
        "triggers": ["coding mode", "start coding", "code mode", "কোডিং মোড", "কোডিং শুরু"],
        "description": "Opens VS Code & GitHub, plays lofi coding playlist on YouTube, and minimizes browser.",
        "steps": [
            {"step": 1, "tool": "open_app", "description": "Open VS Code", "parameters": {"app_name": "vscode"}, "critical": False},
            {"step": 2, "tool": "open_site", "description": "Open GitHub", "parameters": {"site": "github"}, "critical": False},
            {"step": 3, "tool": "youtube_playlist", "description": "Play Lofi Coding Beats", "parameters": {"query": "lofi coding beats"}, "critical": False},
            {"step": 4, "tool": "wait", "description": "Wait for browser", "parameters": {"seconds": 2.2}, "critical": False},
            {"step": 5, "tool": "window_action", "description": "Minimize browser", "parameters": {"action": "minimize", "target": "browser"}, "critical": False},
        ],
        "reply_bn": "হয়েছে।",
        "reply_en": "Done.",
    },
    {
        "id": "study_mode",
        "name": "Study Mode",
        "icon": "book-open",
        "builtin": True,
        "triggers": ["study mode", "focus mode", "deep work", "স্টাডি মোড", "পড়ার মোড", "ফোকাস মোড"],
        "description": "Closes Discord, opens Documents, sets a 25-min Pomodoro timer, and plays calm study music.",
        "steps": [
            {"step": 1, "tool": "close_app", "description": "Close Discord", "parameters": {"app_name": "discord"}, "critical": False},
            {"step": 2, "tool": "open_folder", "description": "Open Documents", "parameters": {"folder": "documents"}, "critical": False},
            {"step": 3, "tool": "set_timer", "description": "Set 25m Pomodoro timer", "parameters": {"seconds": 1500, "label": "Pomodoro Study Session"}, "critical": False},
            {"step": 4, "tool": "youtube_playlist", "description": "Play calm study music", "parameters": {"query": "calm focus study music"}, "critical": False},
            {"step": 5, "tool": "wait", "description": "Wait for browser", "parameters": {"seconds": 2.2}, "critical": False},
            {"step": 6, "tool": "window_action", "description": "Minimize browser", "parameters": {"action": "minimize", "target": "browser"}, "critical": False},
        ],
        "reply_bn": "হয়েছে।",
        "reply_en": "Done.",
    },
    {
        "id": "morning_brief",
        "name": "Morning Brief",
        "icon": "cloud-sun",
        "builtin": True,
        "triggers": ["morning brief", "daily briefing", "morning update", "মর্নিং ব্রিফ", "সকালের আপডেট", "আজকের ব্রিফিং"],
        "description": "Zero-API daily summary: time, date, Dhaka weather, pending To-Dos, and top headlines.",
        "dynamic": "morning_brief",
    },
    {
        "id": "chill_mode",
        "name": "Chill Playlist",
        "icon": "audio-lines",
        "builtin": True,
        "triggers": ["chill mode", "relax mode", "music mode", "চিল মোড", "রিল্যাক্স মোড", "গান শোনার মোড"],
        "description": "Autoplays Bangla acoustic hit playlist on YouTube and raises volume slightly.",
        "steps": [
            {"step": 1, "tool": "youtube_playlist", "description": "Play Bangla acoustic playlist", "parameters": {"query": "bangla acoustic hit songs"}, "critical": False},
            {"step": 2, "tool": "volume", "description": "Raise volume", "parameters": {"direction": "up"}, "critical": False},
        ],
        "reply_bn": "চালিয়ে দিয়েছি।",
        "reply_en": "Playing.",
    },
    {
        "id": "meeting_mode",
        "name": "Meeting Mode",
        "icon": "mic-off",
        "builtin": True,
        "triggers": ["meeting mode", "call mode", "মিটিং মোড"],
        "description": "Mutes system audio, opens Notepad for meeting notes, and opens Chrome.",
        "steps": [
            {"step": 1, "tool": "volume", "description": "Mute system audio", "parameters": {"direction": "mute"}, "critical": False},
            {"step": 2, "tool": "open_app", "description": "Open Notepad", "parameters": {"app_name": "notepad"}, "critical": False},
            {"step": 3, "tool": "open_app", "description": "Open Chrome", "parameters": {"app_name": "chrome"}, "critical": False},
        ],
        "reply_bn": "হয়েছে।",
        "reply_en": "Done.",
    },
    {
        "id": "cleanup_mode",
        "name": "Cleanup Mode",
        "icon": "layers",
        "builtin": True,
        "triggers": ["cleanup mode", "clean workspace", "ক্লিনআপ মোড", "পিসি গুছাও"],
        "description": "Organizes Desktop files neatly into folders and clears clipboard.",
        "dynamic": "cleanup_mode",
    },
    {
        "id": "night_mode",
        "name": "Night Mode",
        "icon": "moon",
        "builtin": True,
        "triggers": ["night mode", "low light mode", "নাইট মোড", "রাতের মোড"],
        "description": "Dims display brightness to 25 percent and lowers system volume.",
        "steps": [
            {"step": 1, "tool": "brightness", "description": "Dim screen to 25%", "parameters": {"direction": "down", "level": 25}, "critical": False},
            {"step": 2, "tool": "volume", "description": "Lower volume", "parameters": {"direction": "down"}, "critical": False},
        ],
        "reply_bn": "হয়েছে।",
        "reply_en": "Done.",
    },
    {
        "id": "Health_check".lower(),
        "name": "Health Check",
        "icon": "activity",
        "builtin": True,
        "triggers": ["health check", "pc health", "full system check", "সিস্টেম চেকআপ", "পিসি চেকআপ"],
        "description": "Instant CPU, RAM, Disk, Battery, and IP diagnostic report (0 tokens).",
        "dynamic": "health_check",
    },
    {
        "id": "presentation_mode",
        "name": "Presentation Mode",
        "icon": "monitor",
        "builtin": True,
        "triggers": ["presentation mode", "প্রেজেন্টেশন মোড"],
        "description": "Sets screen brightness to 85 percent, mutes distractions, and opens Downloads.",
        "steps": [
            {"step": 1, "tool": "brightness", "description": "Set brightness 85%", "parameters": {"direction": "up", "level": 85}, "critical": False},
            {"step": 2, "tool": "volume", "description": "Mute audio", "parameters": {"direction": "mute"}, "critical": False},
            {"step": 3, "tool": "open_folder", "description": "Open Downloads", "parameters": {"folder": "downloads"}, "critical": False},
        ],
        "reply_bn": "হয়েছে।",
        "reply_en": "Done.",
    },
    {
        "id": "save_clipboard_note",
        "name": "Clipboard to Note",
        "icon": "file-text",
        "builtin": True,
        "triggers": ["save clipboard", "clipboard to note", "ক্লিপবোর্ড নোট করো", "ক্লিপবোর্ড সেভ করো"],
        "description": "Reads copied text from clipboard and saves it into your Notes.",
        "dynamic": "save_clipboard_note",
    },
    {
        "id": "social_mode",
        "name": "Social Hub",
        "icon": "globe",
        "builtin": True,
        "triggers": ["social mode", "সোশ্যাল মোড"],
        "description": "Opens Facebook and WhatsApp for quick messaging.",
        "steps": [
            {"step": 1, "tool": "open_site", "description": "Open Facebook", "parameters": {"site": "facebook"}, "critical": False},
            {"step": 2, "tool": "open_app", "description": "Open WhatsApp", "parameters": {"app_name": "WhatsApp"}, "critical": False},
        ],
        "reply_bn": "খুলে দিয়েছি।",
        "reply_en": "Opened.",
    },
    {
        "id": "work_wrapup",
        "name": "Wrap Up Work",
        "icon": "check-circle",
        "builtin": True,
        "triggers": ["wrap up work", "end work mode", "কাজ শেষ মোড", "ছুটির মোড"],
        "description": "Closes VS Code & Notepad and reads out remaining To-Do items.",
        "dynamic": "work_wrapup",
    },
    {
        "id": "gaming_mode",
        "name": "Gaming Mode",
        "icon": "zap",
        "builtin": True,
        "triggers": ["gaming mode", "game mode", "গেমিং মোড", "গেম মোড"],
        "description": "Unloads local AI GPU models for max FPS, sets 90% brightness, and opens Discord.",
        "steps": [
            {"step": 1, "tool": "free_gpu", "description": "Free GPU VRAM", "parameters": {}, "critical": False},
            {"step": 2, "tool": "brightness", "description": "Set brightness 90%", "parameters": {"direction": "up", "level": 90}, "critical": False},
            {"step": 3, "tool": "open_app", "description": "Open Discord", "parameters": {"app_name": "discord"}, "critical": False},
        ],
        "reply_bn": "গেমিং মোড চালু হয়েছে।",
        "reply_en": "Gaming mode ready.",
    },
    {
        "id": "break_mode",
        "name": "Break Timer",
        "icon": "clock",
        "builtin": True,
        "triggers": ["break mode", "take a break", "ব্রেক মোড", "বিরতি মোড", "একটু বিরতি"],
        "description": "Sets a 10-minute rest timer and minimizes clutter to show Desktop.",
        "steps": [
            {"step": 1, "tool": "set_timer", "description": "Set 10m break timer", "parameters": {"seconds": 600, "label": "Break Time"}, "critical": False},
            {"step": 2, "tool": "window_action", "description": "Show Desktop", "parameters": {"action": "show_desktop"}, "critical": False},
        ],
        "reply_bn": "১০ মিনিটের ব্রেক সেট করেছি।",
        "reply_en": "10-minute break started.",
    },
    {
        "id": "research_mode",
        "name": "Research Mode",
        "icon": "compass",
        "builtin": True,
        "triggers": ["research mode", "রিসার্চ মোড", "গবেষণা মোড"],
        "description": "Opens ChatGPT, GitHub, and Notepad together for deep research.",
        "steps": [
            {"step": 1, "tool": "open_site", "description": "Open ChatGPT", "parameters": {"site": "chatgpt"}, "critical": False},
            {"step": 2, "tool": "open_site", "description": "Open GitHub", "parameters": {"site": "github"}, "critical": False},
            {"step": 3, "tool": "open_app", "description": "Open Notepad", "parameters": {"app_name": "notepad"}, "critical": False},
        ],
        "reply_bn": "রিসার্চ মোড চালু হয়েছে।",
        "reply_en": "Research mode ready.",
    },
    {
        "id": "privacy_mode",
        "name": "Privacy Shield",
        "icon": "shield",
        "builtin": True,
        "triggers": ["privacy mode", "panic mode", "boss key", "প্রাইভেসি মোড", "লুকাও সব"],
        "description": "Immediately clears clipboard, mutes audio, and hides windows to Desktop.",
        "dynamic": "privacy_mode",
    },
]


def _load_custom() -> list[dict]:
    if not os.path.exists(PRESETS_FILE):
        return []
    try:
        with open(PRESETS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, list) else []
    except Exception:
        return []


def _save_custom_unlocked(items: list[dict]):
    os.makedirs(DATA_DIR, exist_ok=True)
    tmp = f"{PRESETS_FILE}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(items, f, indent=2, ensure_ascii=False)
    os.replace(tmp, PRESETS_FILE)


def list_all_presets() -> list[dict]:
    """Return all built-in presets followed by user-created custom presets."""
    with _lock:
        custom = _load_custom()
    return list(BUILTIN_PRESETS) + custom


def add_custom_preset(name: str, triggers_csv: str, commands_text: str) -> dict:
    """Create or update a custom Zero-Token macro preset."""
    clean_name = (name or "").strip()
    clean_cmds = (commands_text or "").strip()
    if not clean_name or not clean_cmds:
        raise ValueError("Preset name and linked commands are required.")

    raw_triggers = [t.strip().lower() for t in re.split(r"[,|]+", triggers_csv or clean_name) if t.strip()]
    if clean_name.lower() not in raw_triggers:
        raw_triggers.insert(0, clean_name.lower())

    slug = re.sub(r"[^a-z0-9\u0980-\u09FF]+", "_", clean_name.lower()).strip("_")[:28]
    pid = f"custom_{slug or int(time.time())}"

    entry = {
        "id": pid,
        "name": clean_name,
        "icon": "zap",
        "builtin": False,
        "triggers": raw_triggers,
        "description": clean_cmds[:90],
        "commands_text": clean_cmds,
    }
    with _lock:
        items = [it for it in _load_custom() if it.get("id") != pid]
        items.append(entry)
        _save_custom_unlocked(items)
    return entry


def delete_custom_preset(preset_id: str) -> bool:
    with _lock:
        items = _load_custom()
        filtered = [it for it in items if it.get("id") != preset_id]
        if len(filtered) == len(items):
            return False
        _save_custom_unlocked(filtered)
    return True


def match_preset(text: str) -> dict | None:
    """Match input command against custom presets first, then built-in presets (0 tokens)."""
    t = (text or "").strip().lower()
    if not t:
        return None
    # Strip polite prefixes/suffixes like "activate coding mode", "coding mode chalu koro"
    stripped = re.sub(
        r"^(?:activate|start|enable|run|turn on|launch)\s+|\s+(?:চালু করো|অন করো|শুরু করো|করো|দাও|on koro|chalu koro|start koro|please)$",
        "",
        t,
        flags=re.IGNORECASE,
    ).strip(" .।!?")

    with _lock:
        candidates = _load_custom() + list(BUILTIN_PRESETS)

    for preset in candidates:
        for trig in preset.get("triggers", []):
            tl = trig.strip().lower()
            if not tl:
                continue
            if t == tl or stripped == tl:
                return preset
    return None


def run_dynamic_preset(key: str, brain, lang: str = "bn") -> str:
    """Execute dynamic zero-token info/maintenance presets using Brain's existing tools."""
    is_en = (lang == "en")
    if key == "morning_brief":
        from tools.news import get_news
        from tools.productivity import list_todos
        from tools.web_qa import get_weather

        t_str = brain.system.get_time(lang="en" if is_en else "bn")
        d_str = brain.system.get_date(lang="en" if is_en else "bn")
        w_str = get_weather("Dhaka", lang="en" if is_en else "bn")
        todos = list_todos(lang="en" if is_en else "bn")
        headlines = get_news("bangladesh", 3)
        news_part = ""
        if headlines:
            titles = [h.get("title", "").strip() for h in headlines[:3] if h.get("title")]
            if titles:
                hdr = "Top News:" if is_en else "প্রধান খবর:"
                news_part = "\n" + hdr + " " + " ; ".join(titles)
        from core.app_settings import get_honorific
        h = get_honorific("en" if is_en else "bn")
        prefix = f"Good morning, {h}! Here is your briefing:" if is_en else f"শুভ সকাল, {h}! আজকের মর্নিং ব্রিফিং:"
        return f"{prefix}\n{t_str} | {d_str}\n{w_str}\n{todos}{news_part}"

    if key == "cleanup_mode":
        brain.files.organize_desktop()
        brain.system.clear_clipboard(lang="en" if is_en else "bn")
        return "Done." if is_en else "হয়েছে।"

    if key == "health_check":
        stat = brain.system.get_system_status(lang="en" if is_en else "bn")
        bat = brain.system.get_battery(lang="en" if is_en else "bn")
        ip = brain.system.get_ip_info(lang="en" if is_en else "bn")
        return f"{stat}\n{bat}\n{ip}"

    if key == "save_clipboard_note":
        import pyperclip
        from tools.productivity import add_note

        txt = (pyperclip.paste() or "").strip()
        if not txt:
            return "Clipboard is empty." if is_en else "ক্লিপবোর্ড খালি।"
        return add_note(txt[:400], lang="en" if is_en else "bn")

    if key == "work_wrapup":
        from tools.productivity import list_todos

        brain.system.close_app("vscode")
        brain.system.close_app("notepad")
        todos = list_todos(lang="en" if is_en else "bn")
        msg = "Done." if is_en else "হয়েছে।"
        return f"{msg}\n{todos}"

    if key == "privacy_mode":
        brain.system.clear_clipboard(lang="en" if is_en else "bn")
        brain.system.mute()
        brain.system.show_desktop()
        return "Privacy shield active." if is_en else "প্রাইভেসি মোড চালু হয়েছে।"

    return "Done." if is_en else "হয়েছে।"
