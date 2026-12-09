# -*- coding: utf-8 -*-
"""
Algora 2.0 — Learning System (Thread-safe + Atomic Persistence)
Tracks command frequency, hourly/daily patterns, and interaction history.
"""

import datetime
import json
import os
from threading import Lock

from config import DATA_DIR

LEARN_FILE = os.path.join(DATA_DIR, "learning.json")
HISTORY_FILE = os.path.join(DATA_DIR, "history.json")


class Learner:

    def __init__(self):
        self._lock = Lock()
        os.makedirs(DATA_DIR, exist_ok=True)
        self.data = self._load(LEARN_FILE, {
            "command_freq": {},
            "hourly_pattern": {},
            "daily_pattern": {},
            "last_commands": [],
            "total_sessions": 0,
            "favorite_sites": {},
            "mood_log": [],
        })
        self.history = self._load(HISTORY_FILE, [])

    def _load(self, path: str, default):
        if os.path.exists(path):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                pass
        return default

    def _atomic_save(self, path: str, payload):
        tmp = f"{path}.tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2, ensure_ascii=False)
        os.replace(tmp, path)

    def _save_data_unlocked(self):
        self._atomic_save(LEARN_FILE, self.data)

    def _save_history_unlocked(self):
        self.history = self.history[-500:]
        self._atomic_save(HISTORY_FILE, self.history)

    # ── Record a command ─────────────────────────────────────────
    def record(self, intent: str, text: str, response: str):
        now = datetime.datetime.now()
        hour = now.strftime("%H")
        day = str(now.weekday())

        with self._lock:
            freq = self.data.setdefault("command_freq", {})
            freq[intent] = freq.get(intent, 0) + 1

            hp = self.data.setdefault("hourly_pattern", {})
            hp.setdefault(hour, {})
            hp[hour][intent] = hp[hour].get(intent, 0) + 1

            dp = self.data.setdefault("daily_pattern", {})
            dp.setdefault(day, {})
            dp[day][intent] = dp[day].get(intent, 0) + 1

            lc = self.data.setdefault("last_commands", [])
            lc.append(intent)
            self.data["last_commands"] = lc[-20:]

            self.history.append({
                "time": now.isoformat(),
                "intent": intent,
                "text": text,
                "response": response,
            })

            self._save_data_unlocked()
            self._save_history_unlocked()

    def new_session(self):
        with self._lock:
            self.data["total_sessions"] = self.data.get("total_sessions", 0) + 1
            self._save_data_unlocked()

    # ── Suggestions ──────────────────────────────────────────────
    def get_suggestion(self) -> str:
        """Suggest common activity for current hour."""
        now = datetime.datetime.now()
        hour = now.strftime("%H")
        with self._lock:
            hp = self.data.get("hourly_pattern", {})
            hour_map = dict(hp.get(hour, {}))

        if hour_map:
            top = max(hour_map, key=hour_map.get)
            intent_labels = {
                "open_youtube": "ইউটিউব দেখা",
                "open_facebook": "ফেসবুক চেক করা",
                "open_gmail": "Gmail চেক করা",
                "search_google": "Google সার্চ",
                "play_on_youtube": "YouTube এ কিছু চালানো",
                "open_spotify": "গান শোনা",
                "open_vscode": "কোডিং করা",
                "news_general": "নিউজ পড়া",
            }
            label = intent_labels.get(top, top)
            from core.app_settings import get_honorific
            h_bn = get_honorific("bn")
            return f"{h_bn}, এই সময়ে আপনি সাধারণত {label} করেন। করব?"
        return ""

    def get_top_commands(self, n: int = 5) -> list:
        with self._lock:
            freq = dict(self.data.get("command_freq", {}))
        return sorted(freq.items(), key=lambda x: x[1], reverse=True)[:n]

    def get_stats(self) -> dict:
        with self._lock:
            total_sessions = self.data.get("total_sessions", 0)
            freq = dict(self.data.get("command_freq", {}))
            hist_len = len(self.history)
        top = sorted(freq.items(), key=lambda x: x[1], reverse=True)[:5]
        return {
            "total_sessions": total_sessions,
            "total_commands": sum(freq.values()),
            "top_commands": top,
            "history_count": hist_len,
        }
