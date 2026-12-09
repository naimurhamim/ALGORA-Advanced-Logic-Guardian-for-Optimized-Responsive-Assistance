# -*- coding: utf-8 -*-
"""
A.L.G.O.R.A 2.0 Plugin -- Pomodoro Focus Session (Zero Emojis, Zero LLM Tokens)
Starts a 25-minute (or custom minutes) Pomodoro focus timer via TimerManager.
"""

from __future__ import annotations

import re

PLUGIN_INFO = {
    "id": "pomodoro_focus",
    "name": "Pomodoro Focus",
    "version": "1.0.0",
    "author": "A.L.G.O.R.A Community",
    "description": "Starts a 25-minute (or custom duration) deep focus session timer.",
    "triggers": [
        "pomodoro",
        "focus session",
        "start focus",
        "পমোডোরো",
        "পোমোডোরো",
        "ফোকাস সেশন",
        "ফোকাস টাইমার",
    ],
}

_BN_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")


def _extract_minutes(text: str) -> int:
    normalized = (text or "").translate(_BN_DIGITS)
    m = re.search(r"\b(\d{1,3})\b", normalized)
    if not m:
        return 25
    mins = int(m.group(1))
    return max(1, min(180, mins))


def handle(text: str, lang: str = "bn", context: dict | None = None) -> str:
    """Start a Pomodoro focus timer and confirm concisely."""
    mins = _extract_minutes(text)
    timers = (context or {}).get("timers")
    label = f"Pomodoro Focus ({mins} min)"
    if timers is not None and hasattr(timers, "set_timer"):
        timers.set_timer(mins * 60, label)

    if lang == "en":
        return "Timer set."
    return "সেট করেছি।"
