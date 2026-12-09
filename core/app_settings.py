# -*- coding: utf-8 -*-
"""
Algora 2.0 — Thread-safe Persistent App Settings
Atomic writes to data/app_settings.json with an in-memory cache.
"""

import copy
import json
import os
import threading
import time
from threading import Lock

from config import DATA_DIR, TTS_VOICE

APP_SETTINGS_FILE = os.path.join(DATA_DIR, "app_settings.json")
_LEGACY_LLM_SETTINGS_FILE = os.path.join(DATA_DIR, "llm_settings.json")

_DEFAULT_SETTINGS = {
    "mic_device_index": None,
    "mic_device_name": "System Default",
    "stt_language": "auto",        # "auto" | "bn" | "en"
    "tts_voice": TTS_VOICE or "nabanita",
    "llm_provider": "auto",        # "auto" | "ollama" | "off" | specific provider name
    "llm_strict_provider": False,  # when True & specific provider selected, never cross-failover to other providers
    "llm_models": {},              # {provider: [model1, model2, ...]}
    "llm_discovered_models": {},   # {provider: [live_model_1, live_model_2, ...]}
    "stt_engine": "google",        # "google" | "groq_whisper"
    "reasoning_mode": "auto",      # "auto" | "fast" | "deep"
    "ollama_keep_alive": "5m",     # keep model warm in VRAM for 5m
    "ollama_num_ctx": 2048,        # High-speed GPU fit on RTX 3050 Ti 4 GB VRAM
    "ollama_reasoning_model": "qwen3:4b",
    "stt_phrase_limit": 25.0,      # continuous speech limit (seconds) before finalizing
    "stt_silence_sec": 1.6,        # pause patience before cutting off user speech
    "voice_barge_in": True,        # allow user speech to interrupt long TTS replies
    "streaming_tts": True,         # speak complete sentences as LLM streams output
    "ambient_wave_overlay": True,  # transparent fluid wave flow on desktop when outside ALGORA
    "minimize_to_tray": True,      # keep ALGORA alive in Windows System Tray on window close
    "quick_bar_hotkey": "Alt+Space",
    "disabled_plugins": [],
    "setup_completed": False,
    "startup_greeting_lang": "en", # "en" | "bn"
    "user_gender": "male",         # "male" -> Sir/স্যার | "female" -> Madam/ম্যাডাম
    "auto_check_updates": True,
    "auto_download_updates": True,
    "skipped_update_version": "",
    "last_notified_update_version": "",
}

_lock = Lock()
_cache: dict | None = None


def _atomic_write(path: str, payload: dict):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.{os.getpid()}.{threading.get_ident()}.tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2, ensure_ascii=False)
        replaced = False
        for attempt in range(8):
            try:
                os.replace(tmp, path)
                replaced = True
                break
            except PermissionError:
                time.sleep(0.02 * (attempt + 1))
        if not replaced:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(payload, f, indent=2, ensure_ascii=False)
    finally:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass


def _migrate_defaults() -> dict:
    base = copy.deepcopy(_DEFAULT_SETTINGS)
    # Migrate legacy provider choice if present
    if os.path.exists(_LEGACY_LLM_SETTINGS_FILE):
        try:
            with open(_LEGACY_LLM_SETTINGS_FILE, "r", encoding="utf-8") as f:
                old = json.load(f)
            if isinstance(old, dict) and old.get("provider"):
                base["llm_provider"] = old["provider"]
        except Exception:
            pass
    return base


def load_settings() -> dict:
    """Return a copy of persistent app settings."""
    global _cache
    with _lock:
        if _cache is not None:
            return copy.deepcopy(_cache)

        data = _migrate_defaults()
        if os.path.exists(APP_SETTINGS_FILE):
            try:
                with open(APP_SETTINGS_FILE, "r", encoding="utf-8") as f:
                    loaded = json.load(f)
                if isinstance(loaded, dict):
                    data.update(loaded)
            except Exception:
                pass
        else:
            try:
                _atomic_write(APP_SETTINGS_FILE, data)
            except Exception:
                pass

        _cache = data
        return copy.deepcopy(_cache)


def get_setting(key: str, default=None):
    """Get a single setting value cleanly."""
    s = load_settings()
    if key in s:
        return s[key]
    return default if default is not None else _DEFAULT_SETTINGS.get(key)


def set_setting(key: str, value):
    """Persist a single setting key atomically."""
    global _cache
    with _lock:
        if _cache is None:
            # Load without recursive lock acquisition
            data = _migrate_defaults()
            if os.path.exists(APP_SETTINGS_FILE):
                try:
                    with open(APP_SETTINGS_FILE, "r", encoding="utf-8") as f:
                        loaded = json.load(f)
                    if isinstance(loaded, dict):
                        data.update(loaded)
                except Exception:
                    pass
            _cache = data
        _cache[key] = value
        _atomic_write(APP_SETTINGS_FILE, _cache)


def update_settings(patch: dict):
    """Persist multiple setting keys atomically."""
    global _cache
    with _lock:
        if _cache is None:
            data = _migrate_defaults()
            if os.path.exists(APP_SETTINGS_FILE):
                try:
                    with open(APP_SETTINGS_FILE, "r", encoding="utf-8") as f:
                        loaded = json.load(f)
                    if isinstance(loaded, dict):
                        data.update(loaded)
                except Exception:
                    pass
            _cache = data
        _cache.update(patch)
        _atomic_write(APP_SETTINGS_FILE, _cache)


def _normalize_gender(gender: str) -> str:
    g = (gender or "").strip().lower()
    if g in ("female", "f", "madam", "ma'am", "woman", "girl", "ম্যাডাম", "মহিলা"):
        return "female"
    return "male"


def get_user_gender() -> str:
    """Return 'male' or 'female' for respectful Sir/Madam honorific addressing."""
    val = (get_setting("user_gender", "") or "").strip()
    if not val:
        try:
            from core.env_manager import get_env
            val = get_env("USER_GENDER", "male")
        except Exception:
            val = "male"
    return _normalize_gender(val)


def set_user_gender(gender: str) -> str:
    """Persist user gender cleanly across app_settings and .env."""
    norm = _normalize_gender(gender)
    set_setting("user_gender", norm)
    try:
        from core.env_manager import update_env
        update_env("USER_GENDER", norm)
    except Exception:
        pass
    return norm


def get_honorific(lang: str = "bn") -> str:
    """Return respectful 'Sir'/'স্যার' (male) or 'Madam'/'ম্যাডাম' (female)."""
    is_female = (get_user_gender() == "female")
    if lang == "en":
        return "Madam" if is_female else "Sir"
    return "ম্যাডাম" if is_female else "স্যার"
