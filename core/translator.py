# -*- coding: utf-8 -*-
"""
Algora 2.0 — Translation Layer (Unified Router + Persistent SQLite Cache)
Used only when explicit translation is needed (no longer auto-called on every agent command).
"""

import os
import re
import sqlite3
from threading import Lock

from config import DATA_DIR
from core.llm_router import get_router
from utils.logger import log

CACHE_DB = os.path.join(DATA_DIR, "translation_cache.db")
_db_lock = Lock()


def _init_db():
    os.makedirs(DATA_DIR, exist_ok=True)
    with _db_lock:
        conn = sqlite3.connect(CACHE_DB)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS cache (
                key   TEXT PRIMARY KEY,
                value TEXT NOT NULL,
                ts    INTEGER NOT NULL
            )
        """)
        conn.commit()
        conn.close()


_init_db()


def _cache_get(key: str) -> str | None:
    try:
        with _db_lock:
            conn = sqlite3.connect(CACHE_DB)
            row = conn.execute("SELECT value FROM cache WHERE key = ?", (key,)).fetchone()
            conn.close()
            return row[0] if row else None
    except Exception:
        return None


def _cache_set(key: str, value: str):
    try:
        import time
        with _db_lock:
            conn = sqlite3.connect(CACHE_DB)
            conn.execute(
                "INSERT OR REPLACE INTO cache (key, value, ts) VALUES (?, ?, ?)",
                (key, value, int(time.time())),
            )
            conn.commit()
            conn.close()
    except Exception:
        pass


# ─────────────────────────────────────────────────────────────────
# Language detection
# ─────────────────────────────────────────────────────────────────
_BANGLISH_UNAMBIGUOUS = frozenset({
    "amar", "ami", "tumi", "tomar", "apni", "apnar", "amake", "tomake", "amader", "tomader",
    "koro", "kore", "korbo", "korchi", "korce", "korche", "kholo", "khule", "khulbo",
    "chalao", "chala", "bondho", "dekho", "dekhao", "bolo", "bolbo", "bollam", "bolini",
    "bujhbo", "bujhte", "bujhi", "bhalo", "valo", "kharap", "kemon", "kemun", "keno",
    "kivabe", "kothay", "kothai", "koto", "matha", "betha", "khete", "vaat", "bhat",
    "lagche", "lagce", "hocche", "hoche", "hobe", "ache", "achi", "acche", "nai",
    "ekhon", "akhon", "ajke", "aajke", "ekta", "ektu", "onek", "khub", "kichu", "kono",
    "shomoy", "erpor", "tarpor", "theke", "niye", "diye", "jonno", "kintu", "ebong",
    "dao", "nao", "jao", "thako", "thaki", "parbo", "parchi", "paro", "kina",
    "mone", "rakho", "rekho", "shesh", "mucho", "barao", "komao", "kamao", "uttor",
    "bhai", "bondhu", "dorkar", "pochondo", "chacchi", "chacche", "shudhu", "sudhu",
    "ekhane", "okhane", "eta", "ota", "sheta", "seta", "mane",
})
_BANGLISH_SECONDARY = frozenset({
    "ki", "ke", "na", "ta", "er", "ey", "je", "to", "ba", "kaj", "nam", "chai", "pari", "kori", "karo",
})


def detect_language(text: str) -> str:
    """Returns 'bn' | 'en' | 'mix'."""
    if not text:
        return "en"
    bangla = sum(1 for c in text if "\u0980" <= c <= "\u09FF")
    ascii_letters = sum(1 for c in text if c.isalpha() and ord(c) < 128)

    if bangla == 0:
        words = re.findall(r"[a-z]+", text.lower())
        strong = sum(1 for w in words if w in _BANGLISH_UNAMBIGUOUS)
        sec = sum(1 for w in words if w in _BANGLISH_SECONDARY)
        if strong >= 2 or (strong >= 1 and (len(words) <= 8 or sec >= 1)):
            return "mix"
        return "en"
    if ascii_letters == 0:
        return "bn"
    total = bangla + ascii_letters
    bn_ratio = bangla / total
    if bn_ratio > 0.7:
        return "bn"
    if bn_ratio < 0.3:
        return "en"
    return "mix"


TRANSLATE_TO_EN_PROMPT = (
    "Translate this Bangla/mixed message to clear concise English.\n"
    "Output ONLY the translation. Preserve names/URLs as-is."
)


def to_english(text: str) -> str:
    """Translate Bangla/mixed text to English with SQLite cache."""
    if not text or len(text.strip()) < 3:
        return text
    if detect_language(text) == "en":
        return text

    cache_key = f"toen:{text}"
    cached = _cache_get(cache_key)
    if cached:
        log(f"[translate] cache hit: '{text[:30]}'", "DEBUG")
        return cached

    try:
        result = get_router().complete(
            messages=[{"role": "user", "content": f"{TRANSLATE_TO_EN_PROMPT}\n{text}"}],
            system="",
            temperature=0.1,
            max_tokens=120,
        )
        if result and result.strip() and result != text:
            _cache_set(cache_key, result.strip())
            return result.strip()
    except Exception as e:
        log(f"[translate] failed: {e}", "WARN")

    return text


def translate_text(text: str, target_lang: str = "auto") -> str:
    """Translate text to Bangla or English using cache + router."""
    if not text or not text.strip():
        return "কী অনুবাদ করব?"
    src_lang = detect_language(text)
    if target_lang == "auto":
        target_lang = "en" if src_lang in ("bn", "mix") else "bn"

    cache_key = f"tr:{target_lang}:{text}"
    cached = _cache_get(cache_key)
    if cached:
        return cached

    lang_label = "Bangla (Bengali script)" if target_lang == "bn" else "natural English"
    try:
        result = get_router().complete(
            messages=[{"role": "user", "content": f"Translate into {lang_label}. Output ONLY the translation:\n{text}"}],
            system="",
            temperature=0.1,
            max_tokens=200,
        )
        if result and result.strip():
            _cache_set(cache_key, result.strip())
            return result.strip()
    except Exception:
        pass
    return ""
