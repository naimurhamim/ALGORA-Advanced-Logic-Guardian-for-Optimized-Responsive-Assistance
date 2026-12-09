# -*- coding: utf-8 -*-
"""
Algora 2.0 — Thread-safe Short-Term Conversation Memory
Filters out error/fallback strings so failed responses don't pollute LLM context.
"""

import json
import os
import threading
import time
from threading import Lock

from config import MEMORY_FILE

_ERROR_PREFIXES = (
    "দুঃখিত বস, কোনো LLM provider কাজ করছে না",
    "দুঃখিত বস, এই মুহূর্তে উত্তর দিতে পারছি না",
    "Sorry Boss, no LLM provider is working",
    "কোনো LLM provider কাজ করছে না",
    "এই মুহূর্তে উত্তর দিতে পারছি না",
    "No LLM provider responded right now",
    "LLM Error:",
    "All LLMs failed",
    "All providers failed",
)


def _is_error_message(content: str) -> bool:
    if not content or not isinstance(content, str):
        return True
    s = content.strip()
    return any(p in s for p in _ERROR_PREFIXES)


class Memory:
    """Short-term conversation memory (last N turns)."""

    MAX_TURNS = 10

    def __init__(self):
        self._lock = Lock()
        os.makedirs(os.path.dirname(MEMORY_FILE), exist_ok=True)
        self.history = self._load()

    def _load(self) -> list:
        if os.path.exists(MEMORY_FILE):
            try:
                with open(MEMORY_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, list):
                    return [m for m in data if isinstance(m, dict) and not _is_error_message(m.get("content", ""))]
            except Exception:
                pass
        return []

    def _save_unlocked(self):
        os.makedirs(os.path.dirname(MEMORY_FILE), exist_ok=True)
        tmp = f"{MEMORY_FILE}.{os.getpid()}.{threading.get_ident()}.tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.history, f, indent=2, ensure_ascii=False)
            replaced = False
            for attempt in range(8):
                try:
                    os.replace(tmp, MEMORY_FILE)
                    replaced = True
                    break
                except PermissionError:
                    time.sleep(0.02 * (attempt + 1))
            if not replaced:
                with open(MEMORY_FILE, "w", encoding="utf-8") as f:
                    json.dump(self.history, f, indent=2, ensure_ascii=False)
        finally:
            if os.path.exists(tmp):
                try:
                    os.remove(tmp)
                except OSError:
                    pass

    def add(self, role: str, content: str, now: float | None = None):
        """Append turn with timestamp unless assistant message is an error fallback."""
        if role == "assistant" and _is_error_message(content):
            return
        if not content or not str(content).strip():
            return
        ts_val = round(float(time.time() if now is None else now), 2)
        with self._lock:
            self.history.append({"role": role, "content": str(content), "ts": ts_val})
            if len(self.history) > self.MAX_TURNS * 2:
                self.history = self.history[-(self.MAX_TURNS * 2):]
            self._save_unlocked()

    def get_history(self) -> list:
        with self._lock:
            return list(self.history)

    def clear(self):
        with self._lock:
            self.history = []
            self._save_unlocked()
