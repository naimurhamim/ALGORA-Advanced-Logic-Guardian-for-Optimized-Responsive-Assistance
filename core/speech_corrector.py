# -*- coding: utf-8 -*-
"""
A.L.G.O.R.A 2.0 -- Bilingual Speech/Typo Corrector, Local Transformer Recovery & Word Predictor
100% Local-First (0 API Keys Required):
1. Bengali + Banglish + English phonetic folding & RapidFuzz command normalizer (0 LLM, ~1ms)
2. Context-anchored semantic STT fixes (e.g. 'বার খেতে' -> 'ভাত খেতে' without false positives)
3. Thread-safe SQLite self-learning correction cache (data/correction_cache.db)
4. Local Ollama Transformer command recovery for garbled STT (with destructive-action guard)
5. Zero-latency Word & Command Prediction list for UI QCompleter
(Zero Emojis)
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
import time
import unicodedata
from threading import Lock
from typing import Iterable

from rapidfuzz import fuzz

from config import DATA_DIR
from utils.logger import log

CORRECTION_CACHE_DB = os.path.join(DATA_DIR, "correction_cache.db")
_db_lock = Lock()

_BLOCKED_RECOVER_INTENTS = frozenset({
    "shutdown",
    "restart",
    "scheduled_shutdown",
    "sleep",
    "lock",
    "forget",
    "clear_notes",
    "empty_recycle_bin",
})

# Canonical non-destructive command vocabulary for safe phonetic/fuzzy normalization
_CANONICAL_EN = frozenset({
    "notepad",
    "calculator",
    "youtube",
    "facebook",
    "whatsapp",
    "github",
    "google",
    "chrome",
    "instagram",
    "gmail",
    "spotify",
    "discord",
    "telegram",
    "vscode",
    "chatgpt",
    "netflix",
    "wikipedia",
    "explorer",
    "settings",
    "terminal",
    "powershell",
    "volume",
    "brightness",
    "screenshot",
    "weather",
    "battery",
    "system",
    "status",
    "timers",
    "timer",
    "tasks",
    "notes",
    "plugins",
    "plugin",
    "screen",
    "error",
    "scroll",
    "playlist",
    "search",
    "translate",
    "minimize",
    "maximize",
    "refresh",
    "fullscreen",
    "downloads",
    "documents",
    "desktop",
    "pictures",
    "clipboard",
    "keyboard",
    "history",
    "diagnostics",
    "currency",
    "dollar",
    "taka",
    "alarm",
    "stopwatch",
    "password",
    "bmi",
    "wifi",
    "internet",
    "disk",
    "storage",
    "bluetooth",
    "recycle",
    "claude",
    "gemini",
    "notion",
    "canva",
    "daraz",
    "define",
})

_CANONICAL_BN = frozenset({
    "নোটপ্যাড",
    "ক্যালকুলেটর",
    "ইউটিউব",
    "ফেসবুক",
    "হোয়াটসঅ্যাপ",
    "গিটহাব",
    "গুগল",
    "ক্রোম",
    "ইনস্টাগ্রাম",
    "জিমেইল",
    "স্পটিফাই",
    "ডিসকর্ড",
    "টেলিগ্রাম",
    "ভলিউম",
    "ব্রাইটনেস",
    "স্ক্রিনশট",
    "স্ক্রিন",
    "স্ক্রল",
    "স্ক্রলিং",
    "স্ক্রোল",
    "স্লোলি",
    "মিউট",
    "ব্রেইন",
    "ব্রেন",
    "আবহাওয়া",
    "ব্যাটারি",
    "সিস্টেম",
    "স্ট্যাটাস",
    "টাইমার",
    "টাস্ক",
    "ডলার",
    "টাকা",
    "অ্যালার্ম",
    "স্টপওয়াচ",
    "পাসওয়ার্ড",
    "ডিস্ক",
    "স্টোরেজ",
    "ওয়াইফাই",
    "ইন্টারনেট",
    "ফাইল",
    "ডাউনলোড",
    "অর্থ",
    "বয়স",
    "বিএমআই",
    "নোট",
    "প্লাগইন",
    "প্লেলিস্ট",
    "ডাউনলোড",
    "ডকুমেন্টস",
    "ডেস্কটপ",
    "ক্লিপবোর্ড",
    "মিনিমাইজ",
    "ম্যাক্সিমাইজ",
    "রিফ্রেশ",
    "ফুলস্ক্রিন",
    "অবস্থা",
    "বাড়াও",
    "কমাও",
    "খোলো",
    "বন্ধ",
    "চালাও",
    "দেখাও",
    "শোনাও",
    "থামাও",
    "মুছো",
    "গুছাও",
    "খোঁজো",
    "অনুবাদ",
    "ক্লোজ",
    "সার্চ",
    "এরর",
})

# Words that must NEVER be replaced by token-level phonetic guessing
_PROTECTED_WORDS = frozenset({
    "guitar", "clock", "feedback", "display", "copyright", "school",
    "water", "watch", "music", "video", "videos", "song", "songs", "game", "games",
    "play", "pause", "stop", "back", "copy", "paste", "lock", "note", "todo",
    "task", "time", "date", "news", "name", "help", "python", "code", "file",
    "files", "folder", "open", "close", "show", "list", "free", "gpu", "vram",
    "clear", "mode", "work", "study", "chill", "night", "morning", "brief",
    "briefing", "sunset", "relaxing", "showcase", "zenith", "launch", "when",
    "what", "where", "which", "with", "from", "that", "this", "your", "have",
    "about", "tell", "make", "take", "send", "save", "read", "write", "type",
    "sort", "items", "track", "enjoy", "link", "site", "website", "tab", "tabs",
    "window", "windows", "pass", "word", "excel", "paint", "camera", "edge",
    "brave", "firefox", "reddit", "twitter", "linkedin", "lofi", "beats",
    # Common Banglish words
    "amar", "ami", "tumi", "apni", "bhai", "boss", "omuk", "koro", "kore",
    "khule", "kholo", "chalao", "chaliye", "banao", "rakho", "dekhao", "mucho",
    "thamo", "pathao", "dhuke", "giye", "theke", "kivabe", "korbo", "obostha",
    "bhalo", "valo", "achi", "ache", "chai", "lagche", "parchi", "hocche",
    "khabar", "bhat", "vaat", "bhul", "thik", "ekta", "ektu", "ajke", "kalke",
    "shokal", "dupur", "bikal", "raat", "rat", "mone", "rekho", "bole", "dako",
    "male", "female", "tarpor", "erpor", "ebong", "ar", "ey", "er", "ta", "ti",
    "ke", "ki", "ken", "keno", "kothay", "bolo", "bolbo", "kori", "korchi",
    # Common Bangla words
    "বার", "ভাত", "বই", "ভাই", "বাবা", "বাড়ি", "বাড়ি", "কাজ", "গান", "আজ",
    "আজকে", "কাল", "পরশু", "রাত", "সকাল", "দুপুর", "বিকাল", "সন্ধ্যা", "দিন",
    "সময়", "আমি", "আমার", "তুমি", "তোমার", "আপনি", "আপনার", "কেমন", "ভালো",
    "আছি", "আছে", "নেই", "নাই", "হবে", "করো", "করে", "খুলে", "গিয়ে", "নিয়ে",
    "থেকে", "দিয়ে", "বলো", "দেখাও", "রাখো", "পাঠাও", "বানিয়ে", "করতে", "হয়েছে",
    "করছি", "খাব", "খেতে", "চাই", "চাচ্ছি", "লাগছে", "পারছি", "হচ্ছে", "জানি",
    "মনে", "সবসময়", "একটা", "একটু", "তারপর", "এবং", "আর", "দুই", "তিন", "চার",
    "পাঁচ", "স্কুল", "বসন্ত", "বসে", "টাকা", "দাম", "বেশি", "কম", "কত", "কী", "কি",
}) | _CANONICAL_EN | _CANONICAL_BN

_ALL_PROTECTED_LOWER = frozenset(w.lower() for w in _PROTECTED_WORDS)

# Context-anchored semantic & common STT/typo fixes (compiled once, zero false positives)
_SEMANTIC_FIX_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    # Semantic ASR homophone errors anchored by context
    (re.compile(r"(?<![\w\u0980-\u09FF])(?:বার|বাত)\s+খেতে(?![\w\u0980-\u09FF])"), "ভাত খেতে"),
    (re.compile(r"(?<![\w\u0980-\u09FF])মাথা\s+(?:বেতা|ব্যাতা|বেথা)(?![\w\u0980-\u09FF])"), "মাথা ব্যথা"),
    (re.compile(r"\b(?:mata|matha)\s+(?:beta|betha|byatha)\b", re.IGNORECASE), "matha betha"),
    # Bengali app/site/system STT errors
    (re.compile(r"(?<![\w\u0980-\u09FF])(?:নোটপেট|নোটপ্যাট|নোট\s*পেট)(?![\w\u0980-\u09FF])"), "নোটপ্যাড"),
    (re.compile(r"(?<![\w\u0980-\u09FF])(?:ভলিয়ম|ভলিউন|ভোলিউম|বলিউম|ভলিয়্যুম|ভলিউ্যম|ভলিয়ুম)(?![\w\u0980-\u09FF]|টা|টি)"), "ভলিউম"),
    (re.compile(r"(?<![\w\u0980-\u09FF])(?:ভলিয়ম|ভলিউন|ভোলিউম|বলিউম|ভলিয়্যুম|ভলিউ্যম|ভলিয়ুম)(?=টা|টি)"), "ভলিউম"),
    (re.compile(r"(?<![\w\u0980-\u09FF])স্লিপ\s+ট্রেন(?![\w\u0980-\u09FF])"), "sleep train"),
    (re.compile(r"(?<![\w\u0980-\u09FF])স্লোলি\s+স্ক্রল\s+(?:অফ|আপ)(?![\w\u0980-\u09FF])"), "slowly scroll up"),
    (re.compile(r"(?<![\w\u0980-\u09FF])ব্রেন\s+(?:ট্রেন|ট্রেইন)(?![\w\u0980-\u09FF])"), "ব্রেইন ট্রেইন"),
    (re.compile(r"(?<![\w\u0980-\u09FF])(?:লোহার|লোয়ার)\s+দা\s+ভলিউম(?![\w\u0980-\u09FF])"), "lower the volume"),
    (re.compile(r"(?<![\w\u0980-\u09FF])(?:কামাও|কমাউ)(?![\w\u0980-\u09FF])"), "কমাও"),
    (re.compile(r"(?<![\w\u0980-\u09FF])(?:ইয়ুটিব|ইউটিব|ইয়ুটিউব|ইউটিউভ)(?![\w\u0980-\u09FF])"), "ইউটিউব"),
    (re.compile(r"(?<![\w\u0980-\u09FF])(?:আবহাওয়া|আবহওয়া|আবহাওআ|অবহাওয়া)\s*(?:কেমুন|কামন|কেমন)(?![\w\u0980-\u09FF])"), "আবহাওয়া কেমন"),
    (re.compile(r"(?<![\w\u0980-\u09FF])(?:কেমুন|কামন)(?![\w\u0980-\u09FF])"), "কেমন"),
    (re.compile(r"(?<![\w\u0980-\u09FF])(?:আবহওয়া|আবহাওআ|অবহাওয়া)(?![\w\u0980-\u09FF])"), "আবহাওয়া"),
    (re.compile(r"(?<![\w\u0980-\u09FF])(?:ক্যালকুলেটার|কেলকুলেটর)(?![\w\u0980-\u09FF])"), "ক্যালকুলেটর"),
    (re.compile(r"(?<![\w\u0980-\u09FF])(?:ফেসবক|ফেসবূক)(?![\w\u0980-\u09FF])"), "ফেসবুক"),
    # English / Banglish typos & STT distortions
    (re.compile(r"\b(?:calculater|kalkulator|calculetor|calcultor)\b", re.IGNORECASE), "calculator"),
    (re.compile(r"\b(?:notepet|notpad|notepd|notepade)\b", re.IGNORECASE), "notepad"),
    (re.compile(r"\b(?:youtib|yutube|utube|youtbe|youtub)\b", re.IGNORECASE), "youtube"),
    (re.compile(r"\b(?:faisbuk|fesbuk|facbook|facebok)\b", re.IGNORECASE), "facebook"),
    (re.compile(r"\b(?:watsap|whatsap|hoatsap|whatapp)\b", re.IGNORECASE), "whatsapp"),
    (re.compile(r"\b(?:githab|gitub|githb)\b", re.IGNORECASE), "github"),
    (re.compile(r"\b(?:volum|volium|boliyom|volyume)\b", re.IGNORECASE), "volume"),
    (re.compile(r"\b(?:brighness|braitnes|britness)\b", re.IGNORECASE), "brightness"),
    (re.compile(r"\b(?:skrinshot|screnshot|screensht)\b", re.IGNORECASE), "screenshot"),
    (re.compile(r"\b(?:skrin|scren|screeen)\b", re.IGNORECASE), "screen"),
    (re.compile(r"\b(?:eror|errror|errro)\b", re.IGNORECASE), "error"),
    (re.compile(r"\b(?:batari|bateri|battry|batery)\b", re.IGNORECASE), "battery"),
    (re.compile(r"\b(?:abohoa|abohawa|abohwa)\b", re.IGNORECASE), "আবহাওয়া"),
    # Banglish screen analysis phrasing
    (re.compile(r"\bscreen\s+dekhe\s+bolo\b", re.IGNORECASE), "স্ক্রিন দেখে বলো"),
)

_MEDIA_OR_APP_CUES = (
    "ইউটিউব", "নোটপ্যাড", "ফেসবুক", "হোয়াটসঅ্যাপ", "গিটহাব", "ক্রোম",
    "ক্যালকুলেটর", "স্পটিফাই", "ভিএস কোড", "গান", "মিউজিক", "প্লেলিস্ট", "ফোল্ডার",
    "youtube", "notepad", "calculator", "chrome", "vscode", "spotify",
    "facebook", "whatsapp", "github", "music", "song", "playlist",
)

_LEVEL_CUES = ("volume", "ভলিউম", "brightness", "ব্রাইটনেস", "sound", "আওয়াজ", "আলো")

_COMMAND_VERB_HINT_RE = re.compile(
    r"(?:\b(?:open|close|play|search|show|set|start|stop|volume|bright\w*|screen|timer|todo|note|khol\w*|chala\w*|bondho|dekho|koro|dao)\b"
    r"|খোল|খুলে|চাল|বন্ধ|দেখ|কর|দাও|মুছ|রাখ)",
    re.IGNORECASE,
)

_WH_QUESTION_RE = re.compile(
    r"^(?:what|who|where|when|why|how|explain|define|কী|কি|কে|কোথায়|কখন|কেন|কিভাবে|কীভাবে)\b",
    re.IGNORECASE,
)

_BN_QUESTION_END_RE = re.compile(
    r"(?:^|\s)(?:কে|কী|কি|কেন|কোথায়|কোথায়|কখন|কিভাবে|কীভাবে|কত|ke|ki|keno|kothay|kivabe|kemon)\s*[?？।]?$",
    re.IGNORECASE,
)


def _has_bn(s: str) -> bool:
    return any("\u0980" <= c <= "\u09FF" for c in s)


def _is_pure_ascii_word(s: str) -> bool:
    return s.isascii() and s.isalpha()


def _is_pure_bn_word(s: str) -> bool:
    return bool(s) and all("\u0980" <= c <= "\u09FF" for c in s)


def phonetic_key_bn(word: str) -> str:
    """Fold Bengali vowel lengths, sibilants, nukta variants, and aspirated stops into a phonetic key."""
    s = unicodedata.normalize("NFC", (word or "").strip())
    if not s:
        return ""
    # Order multi-codepoint nukta forms before single characters
    replacements = (
        ("ড়", "র"),
        ("ঢ়", "র"),
        ("য়", "জ"),
        ("য", "জ"),
        ("ী", "ি"),
        ("ূ", "ু"),
        ("ৈ", "ে"),
        ("ৌ", "ো"),
        ("ং", "ন"),
        ("ঙ", "ন"),
        ("ঁ", ""),
        ("ৎ", "ত"),
        ("শ", "স"),
        ("ষ", "স"),
        ("ণ", "ন"),
        ("ভ", "ব"),
        ("খ", "ক"),
        ("ঘ", "গ"),
        ("ছ", "চ"),
        ("ঝ", "জ"),
        ("ঠ", "ট"),
        ("ঢ", "ড"),
        ("থ", "ত"),
        ("ধ", "দ"),
        ("ফ", "প"),
        ("\u09bc", ""),
    )
    for src, dst in replacements:
        s = s.replace(src, dst)
    s = re.sub(r"(.)\1+", r"\1", s)
    return s


def phonetic_key_en(word: str) -> str:
    """Fold Banglish and English phonetic equivalents into a compact comparison key."""
    s = re.sub(r"[^a-z0-9]", "", (word or "").lower())
    if not s:
        return ""
    for src, dst in (
        ("ph", "f"),
        ("bh", "b"),
        ("kh", "k"),
        ("gh", "g"),
        ("sh", "s"),
        ("ch", "s"),
        ("th", "t"),
        ("dh", "d"),
        ("oo", "u"),
        ("ee", "i"),
        ("ck", "k"),
        ("qu", "k"),
    ):
        s = s.replace(src, dst)
    for src, dst in (
        ("v", "b"),
        ("w", "b"),
        ("z", "j"),
        ("q", "k"),
        ("c", "k"),
        ("y", "i"),
    ):
        s = s.replace(src, dst)
    s = re.sub(r"(.)\1+", r"\1", s)
    return s


def phonetic_similarity(a: str, b: str) -> float:
    """Return 0..100 phonetic + surface similarity score for same-script words."""
    al = (a or "").strip().lower()
    bl = (b or "").strip().lower()
    if not al or not bl:
        return 0.0
    if al == bl:
        return 100.0
    if _has_bn(al) or _has_bn(bl):
        ka, kb = phonetic_key_bn(al), phonetic_key_bn(bl)
    else:
        ka, kb = phonetic_key_en(al), phonetic_key_en(bl)
    surf = float(fuzz.ratio(al, bl))
    phon = float(fuzz.ratio(ka, kb)) if (ka and kb) else 0.0
    return round(0.60 * surf + 0.40 * phon, 2)


_BN_INFLECTION_SUFFIXES = ("ে", "য়", "তে", "কে", "টা", "টি", "র", "ের", "গুলো", "গুলি", "দের")


def _is_protected_inflection(clean: str) -> bool:
    low = clean.lower()
    if low in _ALL_PROTECTED_LOWER:
        return True
    if _is_pure_ascii_word(clean):
        if low.endswith("s") and low[:-1] in _ALL_PROTECTED_LOWER:
            return True
        if low.endswith("ing") and low[:-3] in _ALL_PROTECTED_LOWER:
            return True
        return False
    if _is_pure_bn_word(clean):
        for suf in _BN_INFLECTION_SUFFIXES:
            if clean.endswith(suf) and len(clean) > len(suf) + 2:
                stem = clean[:-len(suf)]
                if stem.lower() in _ALL_PROTECTED_LOWER:
                    return True
    return False


def _best_canonical_token(tok: str) -> str | None:
    """Match a single typo/ASR-corrupted token against canonical non-destructive vocabulary."""
    clean = unicodedata.normalize("NFC", tok.strip())
    low = clean.lower()
    if not clean or _is_protected_inflection(clean):
        return None
    if "." in clean or "/" in clean or ":" in clean or any(ch.isdigit() for ch in clean):
        return None

    if _is_pure_ascii_word(clean):
        if len(clean) < 4:
            return None
        vocab = _CANONICAL_EN
        key_fn = phonetic_key_en
    elif _is_pure_bn_word(clean):
        if len(clean) < 3:
            return None
        vocab = _CANONICAL_BN
        key_fn = phonetic_key_bn
    else:
        return None

    t_key = key_fn(clean)
    max_len_diff = 3 if len(clean) >= 7 else 2
    best_cand: str | None = None
    best_score = 0.0

    for cand in vocab:
        if abs(len(clean) - len(cand)) > max_len_diff:
            continue
        surf = float(fuzz.ratio(low, cand.lower()))
        c_key = key_fn(cand)
        phon_exact = bool(t_key and c_key and t_key == c_key)
        psim = 0.60 * surf + 0.40 * (float(fuzz.ratio(t_key, c_key)) if (t_key and c_key) else 0.0)
        if (psim >= 84.0 and surf >= 72.0) or (phon_exact and surf >= 66.0):
            if psim > best_score:
                best_score = psim
                best_cand = cand
    return best_cand


def _mask_quoted_segments(text: str) -> tuple[str, list[str]]:
    """Temporarily replace quoted substrings with placeholders so literals inside quotes are untouched."""
    saved: list[str] = []

    def _repl(m: re.Match[str]) -> str:
        idx = len(saved)
        saved.append(m.group(0))
        return f" __ALG_Q_{idx}__ "

    masked = re.sub(r"([\"'“”‘’])(?:(?=(\\?))\2.)*?\1", _repl, text)
    return masked, saved


def _unmask_quoted_segments(text: str, saved: list[str]) -> str:
    out = text
    for idx, val in enumerate(saved):
        out = out.replace(f"__ALG_Q_{idx}__", val)
    return re.sub(r"\s{2,}", " ", out).strip()


def normalize_fuzzy_command(text: str) -> tuple[str, bool]:
    """
    Apply safe context-anchored semantic/ASR fixes and conservative token-level phonetic matching.
    Returns (normalized_text, changed_bool). Runs locally in <1ms with 0 LLM tokens.
    """
    if not text or not text.strip():
        return text, False

    original_nfc = unicodedata.normalize("NFC", text.strip())
    out = original_nfc

    # 1. Context-anchored semantic & Banglish/Bengali regex fixes
    for pat, repl in _SEMANTIC_FIX_PATTERNS:
        if pat.search(out):
            out = pat.sub(repl, out)

    out_low = out.lower()
    if any(cue in out_low for cue in _LEVEL_CUES):
        out = re.sub(r"\b(?:kamao|komao)\b", "কমাও", out, flags=re.IGNORECASE)
        out = re.sub(r"\b(?:barao|badhao)\b", "বাড়াও", out, flags=re.IGNORECASE)

    # Trailing short verb completion ONLY when paired with an app/site/media cue
    if any(cue in out.lower() for cue in _MEDIA_OR_APP_CUES):
        out = re.sub(
            r"(?<![\w\u0980-\u09FF])খোল(?=[।.!?]*\s*$)",
            "খোলো",
            out,
        )
        out = re.sub(
            r"(?<![\w\u0980-\u09FF])চাল(?=[।.!?]*\s*$)",
            "চালাও",
            out,
        )

    # 2. Token-level conservative phonetic+fuzzy pass (skipping quoted literals & URLs)
    masked, saved_quotes = _mask_quoted_segments(out)
    tokens = masked.split()
    rebuilt: list[str] = []
    for tok in tokens:
        if tok.startswith("__ALG_Q_") or "://" in tok or tok.lower().startswith("www."):
            rebuilt.append(tok)
            continue
        m_tok = re.match(r"^([^\w\u0980-\u09FF]*)(.*?)([^\w\u0980-\u09FF]*)$", tok)
        if not m_tok:
            rebuilt.append(tok)
            continue
        lead, core, trail = m_tok.groups()
        repl = _best_canonical_token(core) if core else None
        rebuilt.append(f"{lead}{repl or core}{trail}")

    final = _unmask_quoted_segments(" ".join(rebuilt), saved_quotes)
    return final, (final != text.strip())


# ── Thread-Safe SQLite Correction Cache ──────────────────────────────────────
def _connect_cache(db_path: str | None = None) -> sqlite3.Connection:
    target = db_path or CORRECTION_CACHE_DB
    os.makedirs(os.path.dirname(target) or ".", exist_ok=True)
    conn = sqlite3.connect(target, timeout=10.0, check_same_thread=False)
    conn.execute("PRAGMA journal_mode = DELETE")
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS corrections (
            raw_key TEXT PRIMARY KEY,
            corrected TEXT NOT NULL,
            source TEXT NOT NULL DEFAULT 'llm',
            hits INTEGER NOT NULL DEFAULT 1,
            updated_at INTEGER NOT NULL
        )
        """
    )
    conn.commit()
    return conn


def _norm_cache_key(text: str) -> str:
    nfc = unicodedata.normalize("NFC", (text or "").strip().lower())
    return re.sub(r"\s+", " ", nfc)


def _is_sensitive(text: str) -> bool:
    try:
        from core.personal_knowledge import is_sensitive_text
        return bool(is_sensitive_text(text or ""))
    except Exception:
        return False


def lookup_cached_correction(raw_text: str, db_path: str | None = None) -> str | None:
    key = _norm_cache_key(raw_text)
    if not key or _is_sensitive(key):
        return None
    try:
        with _db_lock:
            conn = _connect_cache(db_path)
            try:
                row = conn.execute(
                    "SELECT corrected FROM corrections WHERE raw_key = ?",
                    (key,),
                ).fetchone()
                if not row:
                    return None
                corrected = str(row[0] or "").strip()
                conn.execute(
                    "UPDATE corrections SET hits = hits + 1, updated_at = ? WHERE raw_key = ?",
                    (int(time.time()), key),
                )
                conn.commit()
                return corrected or None
            finally:
                conn.close()
    except Exception:
        return None


def save_cached_correction(
    raw_text: str,
    corrected: str,
    source: str = "llm",
    db_path: str | None = None,
) -> bool:
    key = _norm_cache_key(raw_text)
    clean_corr = unicodedata.normalize("NFC", (corrected or "").strip())
    if not key or not clean_corr or key == clean_corr.lower():
        return False
    if _is_sensitive(key) or _is_sensitive(clean_corr):
        return False
    try:
        with _db_lock:
            conn = _connect_cache(db_path)
            try:
                conn.execute(
                    """
                    INSERT INTO corrections (raw_key, corrected, source, hits, updated_at)
                    VALUES (?, ?, ?, 1, ?)
                    ON CONFLICT(raw_key) DO UPDATE SET
                        corrected = excluded.corrected,
                        source = excluded.source,
                        hits = corrections.hits + 1,
                        updated_at = excluded.updated_at
                    """,
                    (key, clean_corr, (source or "llm").strip(), int(time.time())),
                )
                conn.commit()
                return True
            finally:
                conn.close()
    except Exception:
        return False


def clear_correction_cache(db_path: str | None = None):
    target = db_path or CORRECTION_CACHE_DB
    if not os.path.exists(target):
        return
    try:
        with _db_lock:
            conn = _connect_cache(target)
            try:
                conn.execute("DELETE FROM corrections")
                conn.commit()
            finally:
                conn.close()
    except Exception:
        pass


# ── Local Transformer Command Recovery ───────────────────────────────────────
def _resolves_to_safe_command(candidate: str) -> bool:
    """Return True if candidate resolves to a known non-destructive preset, rule plan, or NLU command."""
    from core.presets import match_preset
    from core.rule_engine import try_rule_plan
    from utils.nlp import detect_intent

    if match_preset(candidate) is not None:
        return True
    if try_rule_plan(candidate) is not None:
        return True
    intent = detect_intent(candidate)
    if intent in ("unknown", "factual_qa") or intent in _BLOCKED_RECOVER_INTENTS:
        return False
    return True


def _is_blocked_destructive(candidate: str) -> bool:
    from utils.nlp import detect_intent
    return detect_intent(candidate) in _BLOCKED_RECOVER_INTENTS


_NON_COMMAND_COMMON_WORDS = frozenset({
    "thats", "that", "this", "there", "their", "these", "those", "great", "good",
    "nice", "thanks", "thank", "please", "sorry", "really", "right", "okay", "hello",
    "write", "speak", "reply", "english", "bangla", "banglish", "words", "found",
    "other", "means", "meaning", "about", "think", "doing", "going",
})


def looks_like_garbled_command(text: str, alternatives: Iterable[str] | None = None) -> bool:
    """Heuristic gate: invoke local Transformer recovery ONLY for command-like or STT-alternative inputs."""
    clean = unicodedata.normalize("NFC", (text or "").strip())
    if not clean:
        return False
    words = clean.split()
    if len(words) < 2 or len(words) > 9:
        return False
    if _WH_QUESTION_RE.match(clean) or clean.endswith(("?", "？")) or _BN_QUESTION_END_RE.search(clean):
        return False

    if alternatives and any((a or "").strip() and (a or "").strip() != clean for a in alternatives):
        return True

    if _COMMAND_VERB_HINT_RE.search(clean):
        return True

    vocab = _CANONICAL_EN | _CANONICAL_BN
    for tok in words:
        t_clean = re.sub(r"^[^\w\u0980-\u09FF]+|[^\w\u0980-\u09FF]+$", "", tok)
        if len(t_clean) < 4 or t_clean.lower() in _NON_COMMAND_COMMON_WORDS:
            continue
        is_bn = _has_bn(t_clean)
        for cand in vocab:
            if _has_bn(cand) != is_bn:
                continue
            if abs(len(t_clean) - len(cand)) > 3:
                continue
            if phonetic_similarity(t_clean, cand) >= 78.0:
                return True
    return False


def recover_garbled_command(
    raw_text: str,
    alternatives: list[str] | None = None,
    lang: str = "auto",
    db_path: str | None = None,
) -> tuple[str | None, str]:
    """
    Attempt to recover a garbled Bangla/Banglish/English desktop command via:
    1. STT N-Best alternatives (0 LLM)
    2. Local SQLite correction cache (0 LLM)
    3. Local Ollama / active Transformer rewrite (fast think=False, only when command-like)
    Never allows recovery into destructive intents (shutdown/restart/sleep/lock/forget/clear_notes).
    """
    clean = unicodedata.normalize("NFC", (raw_text or "").strip())
    if not clean:
        return None, ""

    from core.rule_engine import correct_stt

    # 1. N-Best STT alternatives check (0 LLM)
    if alternatives:
        for alt in alternatives:
            alt_c = (alt or "").strip()
            if not alt_c:
                continue
            fixed = correct_stt(alt_c)
            if not _is_blocked_destructive(fixed) and _resolves_to_safe_command(fixed):
                return fixed, "nbest"

    # 2. SQLite learning cache check (0 LLM)
    cached = lookup_cached_correction(clean, db_path=db_path)
    if cached:
        fixed_cached = correct_stt(cached)
        if not _is_blocked_destructive(fixed_cached) and _resolves_to_safe_command(fixed_cached):
            return fixed_cached, "cache"

    # 3. Local Transformer rewrite (only if LLM enabled and input looks command-like)
    from core.app_settings import get_setting

    if get_setting("llm_provider", "auto") == "off":
        return None, ""
    if not looks_like_garbled_command(clean, alternatives=alternatives):
        return None, ""

    alt_block = ""
    if alternatives:
        uniq = [a.strip() for a in alternatives if a and a.strip() and a.strip() != clean][:3]
        if uniq:
            alt_block = "\nSTT alternatives: " + " | ".join(uniq)

    system_prompt = (
        "You repair noisy Bangla, Banglish, or English desktop voice/typing commands.\n"
        "Common commands: open/close apps (notepad, calculator, vscode, chrome, whatsapp, spotify, discord), "
        "sites (youtube, facebook, github, google, gmail), play song/playlist on youtube, "
        "volume up/down/mute, brightness up/down, screenshot, weather, system status, battery, timers, tasks, notes, look at screen.\n"
        "Output ONLY the corrected short command in the same language (1 line, no quotes, no explanation). "
        "If the text is normal conversation or already clear, output UNCHANGED."
    )
    user_prompt = f"Input: {clean}{alt_block}\nCorrected:"

    try:
        from core.llm_router import get_router

        rewritten = get_router().complete(
            messages=[{"role": "user", "content": user_prompt}],
            system=system_prompt,
            temperature=0.0,
            max_tokens=45,
            json_mode=False,
            think=False,
        )
    except Exception as exc:
        log(f"[speech_corrector] LLM rewrite skipped: {exc}", "DEBUG")
        return None, ""

    cand = (rewritten or "").strip().splitlines()[0].strip(" \"'`।")
    if (
        not cand
        or cand.upper() == "UNCHANGED"
        or len(cand) > (len(clean) * 2 + 30)
        or cand.lower() == clean.lower()
    ):
        return None, ""

    cand_fixed = correct_stt(cand)
    if _is_blocked_destructive(cand_fixed) or not _resolves_to_safe_command(cand_fixed):
        return None, ""

    save_cached_correction(clean, cand_fixed, source="llm", db_path=db_path)
    return cand_fixed, "llm"


# ── Zero-Latency Word & Command Prediction Suggestions ───────────────────────
_CURATED_SUGGESTIONS: tuple[str, ...] = (
    "open vscode",
    "open chrome",
    "open notepad",
    "open calculator",
    "open whatsapp",
    "open youtube",
    "open github",
    "coding mode",
    "study mode",
    "morning briefing",
    "free gpu",
    "volume up",
    "volume down",
    "mute",
    "screenshot",
    "system status",
    "disk space",
    "wifi status",
    "check internet",
    "pc specs",
    "battery status",
    "weather today",
    "dollar rate today",
    "london time",
    "generate password",
    "5 minute timer",
    "set alarm for 7 am",
    "start stopwatch",
    "list tasks",
    "organize downloads",
    "list plugins",
    "reload plugins",
    "export dataset",
    "আমার স্ক্রিন দেখে হেল্প করো",
    "স্ক্রিনে কী এরর আছে বলো",
    "আজকে কি কি টাস্ক আছে বাকি",
    "ইউটিউবে lofi গান চালাও",
    "ভলিউম বাড়াও",
    "ভলিউম ৫০% করো",
    "ভলিউম কমাও",
    "আবহাওয়া কেমন",
    "আজকের ডলার রেট কত",
    "লন্ডনে কয়টা বাজে",
    "ডিস্ক স্পেস কত আছে",
    "ওয়াইফাই সিগন্যাল কেমন",
    "ইন্টারনেট আছে কি",
    "শক্তিশালী পাসওয়ার্ড বানাও",
    "স্টপওয়াচ শুরু করো",
    "ডার্ক মোড চালু করো",
    "সিস্টেম স্ট্যাটাস",
    "কয়টা বাজে",
    "আজকের খবর",
    "নোটপ্যাড খোলো",
    "ক্যালকুলেটর খোলো",
    "স্ক্রিনশট নাও",
)


def get_command_suggestions(limit: int = 120) -> list[str]:
    """Collect deduplicated privacy-safe Bangla/Banglish/English predictions for QCompleter."""
    items: list[str] = list(_CURATED_SUGGESTIONS)

    try:
        from core.presets import list_all_presets
        for p in list_all_presets():
            for trig in (p.get("triggers") or [])[:2]:
                if trig:
                    items.append(str(trig))
    except Exception:
        pass

    try:
        from core.plugin_manager import get_plugin_manager
        for plug in get_plugin_manager().list_plugins():
            if not plug.get("enabled", True):
                continue
            for trig in (plug.get("triggers") or [])[:2]:
                if trig:
                    items.append(str(trig))
    except Exception:
        pass

    try:
        from core.learner import HISTORY_FILE
        if os.path.exists(HISTORY_FILE):
            with open(HISTORY_FILE, "r", encoding="utf-8") as fh:
                hist = json.load(fh)
            if isinstance(hist, list):
                for entry in reversed(hist[-120:]):
                    if isinstance(entry, dict):
                        txt = str(entry.get("text") or entry.get("input") or "").strip()
                        if txt:
                            items.append(txt)
    except Exception:
        pass

    seen: set[str] = set()
    out: list[str] = []
    for raw in items:
        clean = " ".join(str(raw).split()).strip()
        if not clean or len(clean) > 90 or "\n" in clean:
            continue
        if _is_sensitive(clean):
            continue
        key = clean.lower()
        if key in seen:
            continue
        seen.add(key)
        out.append(clean)
        if len(out) >= limit:
            break
    return out
