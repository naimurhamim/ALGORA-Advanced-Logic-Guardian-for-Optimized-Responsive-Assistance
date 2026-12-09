# -*- coding: utf-8 -*-
"""
A.L.G.O.R.A 2.0 Plugin -- Daily Briefing (Zero Emojis, Zero LLM Tokens)
Combines local date/time, optional live weather, and top pending tasks into
a concise spoken/chat briefing.
"""

from __future__ import annotations

from datetime import datetime

from core.env_manager import get_env
from tools.productivity import format_due_label, get_todos
import tools.web_qa as _web_qa

PLUGIN_INFO = {
    "id": "morning_briefing",
    "name": "Daily Briefing",
    "version": "1.0.0",
    "author": "A.L.G.O.R.A Community",
    "description": "Combines current time, live weather, and pending tasks in one zero-API briefing.",
    "triggers": [
        "morning briefing",
        "daily briefing",
        "my briefing",
        "ajker briefing",
        "morning update",
        "আজকের ব্রিফিং",
        "সকালের ব্রিফিং",
        "আমার দিনটা কেমন",
    ],
}


def _build_weather_segment(city: str, lang: str) -> str:
    try:
        info = _web_qa.get_weather_info(city)
    except Exception:
        info = None
    if not info:
        return ""
    if lang == "en":
        return f"Weather in {info['city']}: {info['temp_c']} C, {info['desc']}."
    return f"{info['city']}-এর আবহাওয়া {info['temp_c']} ডিগ্রি, {info['desc']}।"


def handle(text: str, lang: str = "bn", context: dict | None = None) -> str:
    """Return a concise zero-API daily briefing."""
    from core.app_settings import get_honorific

    now = datetime.now()
    h_en = get_honorific("en")
    h_bn = get_honorific("bn")
    user_name = (get_env("USER_NAME", "") or "").strip() or h_en
    city = (get_env("DEFAULT_CITY", "Dhaka") or "Dhaka").strip() or "Dhaka"

    todos = get_todos()
    pending = [t for t in todos if not t.get("done")]
    weather_part = _build_weather_segment(city, lang)

    if lang == "en":
        time_str = now.strftime("%I:%M %p, %A %d %b").lstrip("0")
        parts = [f"Daily Briefing for {user_name} ({time_str})."]
        if weather_part:
            parts.append(weather_part)
        if not pending:
            parts.append("No pending tasks right now.")
        else:
            top = []
            for t in pending[:3]:
                due = format_due_label(t, lang="en")
                top.append(f"{t.get('title', '')} ({due})" if due else str(t.get("title", "")))
            parts.append(f"Pending tasks ({len(pending)}): " + "; ".join(top) + ".")
        return " ".join(parts)

    time_str = now.strftime("%I:%M %p, %d %b").lstrip("0")
    parts = [f"{h_bn}, এখন সময় {time_str}।"]
    if weather_part:
        parts.append(weather_part)
    if not pending:
        parts.append("আপনার কোনো বাকি টাস্ক নেই।")
    else:
        top = []
        for t in pending[:3]:
            due = format_due_label(t, lang="bn")
            top.append(f"{t.get('title', '')} ({due})" if due else str(t.get("title", "")))
        parts.append(f"বাকি টাস্ক ({len(pending)}টি): " + ", ".join(top) + "।")
    return " ".join(parts)
