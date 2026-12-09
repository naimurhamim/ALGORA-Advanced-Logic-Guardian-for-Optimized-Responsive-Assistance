# -*- coding: utf-8 -*-
"""
A.L.G.O.R.A 2.0 -- Pure NumPy Neural RL Brain & Experience Replay Engine (0 VRAM)
Architecture:
- Student Policy: 2-layer pure NumPy MLP (384 -> 64 ReLU -> K) + cosine centroid OOD guard
- Context Encoder: deterministic CRC32 char 3/4-grams + token 1/2-grams + time + active window
- Contextual Bandit: Online Q-Value learning for choice points (e.g. music player Spotify vs YouTube)
- Teacher Skill Distillation: Promotes safe multi-step Teacher plans into 0-LLM local skills
- Dual-phase Reward/Penalty + LLM Energy Tax (-2) + Min-3-Success & Safety Blocklist guards
- Debounced Background Sleep Training with stratified holdout validation & rollback protection
(Zero Emojis)
"""

from __future__ import annotations

from dataclasses import dataclass
import datetime
import json
import math
import os
import re
import sqlite3
import threading
import time
from typing import Any
import unicodedata
import zlib

import numpy as np
from rapidfuzz import fuzz

from config import DATA_DIR

RL_DB_PATH = os.path.join(DATA_DIR, "rl_brain.db")
RL_WEIGHTS_PATH = os.path.join(DATA_DIR, "rl_policy.npz")

FEATURE_DIM = 384
TEXT_DIM = 368
CHAR_DIM = 256
WORD_DIM = 112
HIDDEN_DIM = 64

CONFIDENCE_THRESHOLD = 0.85
MIN_SUCCESS_TO_EXECUTE = 3
CHAT_NEEDS_LLM = "chat_needs_llm"

REWARD_PROVISIONAL_OK = 3.0
REWARD_MATURITY_BONUS = 7.0   # +3 + 7 = +10.0 after quiet window without complaint
REWARD_PRAISE_BONUS = 5.0     # explicit good feedback adds +5 bonus
PENALTY_MISTAKE = -15.0       # mistake, tool error, wrong feedback, or rapid repeat
LLM_ENERGY_TAX = -2.0         # encourages transitioning tasks to 0-LLM student policy

QUIET_MATURITY_SEC = 10.0
REPEAT_PENALTY_WINDOW_SEC = 8.0
FEEDBACK_LOOKBACK_SEC = 600.0

GROWTH_STAGES: tuple[tuple[int, str, int, int | None], ...] = (
    (1, "Infant", 0, 200),
    (2, "Toddler", 200, 1000),
    (3, "Explorer", 1000, 3000),
    (4, "Autonomous", 3000, None),
)

TIME_BUCKETS: tuple[str, ...] = ("morning", "afternoon", "evening", "night")
APP_CATEGORIES: tuple[str, ...] = (
    "vscode",
    "chrome",
    "spotify",
    "youtube",
    "terminal",
    "office",
    "algora",
    "other",
)

# Never auto-execute destructive, delete, or meta-feedback actions via RL Policy
BLOCKED_RL_ACTIONS: frozenset[str] = frozenset({
    "intent:shutdown",
    "intent:restart",
    "intent:scheduled_shutdown",
    "intent:sleep",
    "intent:lock",
    "intent:forget",
    "intent:clear_notes",
    "intent:delete_note",
    "intent:delete_todo",
    "intent:empty_recycle_bin",
    "intent:clear_completed_todos",
    "intent:flag_missed_command",
    "intent:diagnostics_report",
    "intent:rl_status",
    "intent:rl_sleep_train",
    "intent:rl_feedback_good",
    "intent:rl_feedback_wrong",
    "intent:rl_teach",
    "intent:rl_reset",
})

# Never distill destructive or outbound messaging agent tools into automatic 0-LLM skills
BLOCKED_SKILL_TOOLS: frozenset[str] = frozenset({
    "system_power",
    "delete_file",
    "empty_recycle_bin",
    "whatsapp_send_text",
    "whatsapp_send_file",
    "run_command",
    "shell",
    "clear_notes",
    "delete_todo",
    "llm_answer",
})

# Parameterized intents requiring a non-empty extracted target to avoid empty executions
TARGET_REQUIRED_INTENTS: frozenset[str] = frozenset({
    "open_app_generic",
    "close_app_generic",
    "search_google",
    "search_youtube",
    "search_facebook",
    "search_spotify",
    "search_wikipedia",
    "search_maps",
    "search_github",
    "search_stackoverflow",
    "search_scholar",
    "search_images",
    "search_shopping",
    "translate_text",
    "add_note",
    "add_todo",
    "complete_todo",
    "find_file",
    "create_folder",
    "define_word",
    "goto_url",
    "remember",
    "set_timer",
    "set_alarm",
    "volume_set",
    "brightness_set",
})

# Rapidly repeated incremental actions are intentional and should not incur repeat penalty
NON_REPEAT_PENALTY_ACTIONS: frozenset[str] = frozenset({
    "intent:volume_up",
    "intent:volume_down",
    "intent:brightness_up",
    "intent:brightness_down",
    "intent:scroll_up",
    "intent:scroll_down",
    "intent:next_tab",
    "intent:prev_tab",
    "intent:zoom_in",
    "intent:zoom_out",
})

META_RECORD_INTENTS: frozenset[str] = frozenset({
    "rl_feedback_good",
    "rl_feedback_wrong",
    "rl_status",
    "rl_sleep_train",
    "rl_teach",
    "rl_reset",
    "flag_missed_command",
    "diagnostics_report",
})

# Safe executable intents and presets that Teacher LLM is allowed to trigger (NEVER destructive)
TEACHER_ALLOWED_INTENTS: frozenset[str] = frozenset({
    "volume_up",
    "volume_down",
    "volume_set",
    "mute",
    "brightness_up",
    "brightness_down",
    "brightness_set",
    "media_next",
    "media_prev",
    "play_pause",
    "play_on_youtube",
    "play_playlist_youtube",
    "search_spotify",
    "open_spotify",
    "open_youtube",
    "open_chrome",
    "open_vscode",
    "open_notepad",
    "open_calculator",
    "open_camera",
    "open_file_explorer",
    "open_settings",
    "open_task_manager",
    "open_cmd",
    "open_powershell",
    "open_discord",
    "open_telegram",
    "open_whatsapp",
    "open_facebook",
    "open_github",
    "open_google",
    "open_gmail",
    "open_chatgpt",
    "open_claude",
    "open_gemini",
    "open_app_generic",
    "close_app_generic",
    "screenshot",
    "weather",
    "system_status",
    "battery_status",
    "disk_space",
    "wifi_info",
    "check_internet",
    "tell_time",
    "tell_date",
    "set_timer",
    "list_timers",
    "cancel_timers",
    "list_notes",
    "list_todos",
    "add_note",
    "add_todo",
    "scroll_up",
    "scroll_down",
    "new_tab",
    "close_tab",
    "next_tab",
    "prev_tab",
    "refresh",
    "fullscreen",
    "zoom_in",
    "zoom_out",
    "set_dark_mode",
    "set_light_mode",
    "free_gpu",
    "preset:coding_mode",
    "preset:study_mode",
    "preset:gaming_mode",
    "preset:privacy_mode",
    "preset:break_mode",
    "preset:research_mode",
    "preset:social_mode",
    "preset:work_wrapup",
    "preset:save_clipboard_note",
    "preset:chill_mode",
    "preset:meeting_mode",
    "preset:night_mode",
    "preset:morning_brief",
    "preset:cleanup_mode",
    "preset:health_check",
    "preset:presentation_mode",
})

_REFUSAL_CUES: tuple[str, ...] = (
    "বুঝতে পারিনি",
    "বুঝতে পারছি না",
    "একটা সমস্যা হয়েছে",
    "করতে পারি না",
    "উত্তর দিতে পারছি না",
    "couldn't complete the task",
    "couldn't make a plan",
    "কাজটি সম্পন্ন করা যায়নি",
    "[vision error]",
    "টেক্সট-ভিত্তিক এআই",
    "ক্ষমতা নেই",
    "সুবিধা নেই",
    "নিয়ন্ত্রণ করার",
    "চ্যাট মোডে থাকায়",
    "হিসাব করতে পারিনি",
    "zero-llm মোড চালু আছে",
    "zero-llm mode is active",
    "[voice stt alternatives]",
    "cannot execute pc actions",
    "text-based ai",
    "cannot control",
    "no llm provider responded",
    "কোনো llm provider কাজ করছে না",
)

_CHAT_PREFIX_RE = re.compile(
    r"^(?:tell me|suggest|write|explain|summarize|what is|who is|why|how does|can you explain|define)\b",
    re.IGNORECASE,
)

_ACTION_NOUN_EN_RE = re.compile(
    r"\b(?:volume|volum|sound|saound|audio|speaker|spikar|mute|brightness|screen|screenshot|"
    r"tab|window|youtube|spotify|music|song|gaan|pause|resume|timer|alarm|note|todo|task|"
    r"weather|battery|wifi|disk|folder|file|notepad|calculator|vscode|chrome|discord|"
    r"whatsapp|github|facebook|gmail|scroll|zoom|awaj|awaaz|aawaz|koding|namai|komao|komiye|"
    r"barao|bariye|kholo|khule|chalao|bondho|thamao)\b"
    r"|\b(?:coding|study|gaming|dark|light|night)\s*(?:mode|theme)\b",
    re.IGNORECASE,
)

_ACTION_CUES_BN: tuple[str, ...] = (
    "ভলিউম", "ভলিয়্যুম", "ভলিয়ুম", "সাউন্ড", "আওয়াজ", "আওয়াজ", "স্পিকার", "অডিও",
    "মিউট", "ব্রাইটনেস", "আলো", "স্ক্রিন", "ট্যাব", "উইন্ডো", "গান", "মিউজিক",
    "টাইমার", "অ্যালার্ম", "নোট", "টাস্ক", "আবহাওয়া", "ব্যাটারি", "ওয়াইফাই",
    "ফোল্ডার", "ফাইল", "কোডিং", "স্টাডি", "নাইট", "ডার্ক", "স্ক্রল",
    "নামায়া", "নামাও", "কমিয়ে", "বাড়িয়ে", "কমাও", "বাড়াও",
)


def looks_like_desktop_action(text: str, alternatives: list[str] | None = None) -> bool:
    """Return True if input (or top STT alternatives) looks like a PC action rather than open chat."""
    clean = unicodedata.normalize("NFC", (text or "").strip())
    if not clean:
        return False
    words = clean.split()
    if len(words) > 14 or _CHAT_PREFIX_RE.match(clean):
        return False

    candidates = [clean]
    if alternatives:
        candidates.extend(
            unicodedata.normalize("NFC", str(a).strip())
            for a in alternatives[:3]
            if str(a).strip()
        )
    for cand in candidates:
        low = cand.lower()
        if _ACTION_NOUN_EN_RE.search(low) or any(cue in low for cue in _ACTION_CUES_BN):
            return True
    return False


def classify_with_teacher_llm(
    text: str,
    alternatives: list[str] | None = None,
) -> tuple[str, str] | None:
    """Ask Teacher LLM (Cloud API or Local Ollama) to map an unseen command to a safe tool/preset."""
    clean = unicodedata.normalize("NFC", (text or "").strip())
    if not clean or not looks_like_desktop_action(clean, alternatives):
        return None
    try:
        from core.app_settings import get_setting
        if get_setting("llm_provider", "auto") == "off":
            return None
    except Exception:
        return None

    allowed_list = ", ".join(sorted(TEACHER_ALLOWED_INTENTS))
    teacher_sys = (
        "You are Teacher intent router for desktop assistant ALGORA (Bangla, Banglish, English). "
        "Output ONLY valid JSON: {\"intent\":\"<allowed_or_chat>\",\"target\":\"<optional_param>\"}. "
        "Rules: If user wants a PC/app/media/volume/brightness/preset action, pick the best intent from ALLOWED and set short target "
        "(for volume_set/brightness_set put integer 0..100 as target; for open_app_generic/close_app_generic put app name; else empty \"\"). "
        "If user is merely complaining something didn't work (e.g. 'volume didn't go down'), asking a general question, or chatting, return {\"intent\":\"chat\",\"target\":\"\"}.\n"
        f"ALLOWED: {allowed_list}"
    )

    alt_block = ""
    if alternatives:
        uniq = [str(a).strip() for a in alternatives[:3] if str(a).strip() and str(a).strip() != clean]
        if uniq:
            alt_block = "\nSTT alternatives: " + " | ".join(uniq)
    user_prompt = f"User input: {clean}{alt_block}"

    try:
        from core.llm_router import get_router
        raw = get_router().complete(
            messages=[{"role": "user", "content": user_prompt}],
            system=teacher_sys,
            temperature=0.0,
            max_tokens=65,
            json_mode=True,
            think=False,
        )
    except Exception:
        return None

    raw_s = (raw or "").strip()
    if not raw_s:
        return None
    raw_s = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw_s, flags=re.IGNORECASE).strip()
    data = None
    try:
        data = json.loads(raw_s)
    except Exception:
        m = re.search(r"\{.*\}", raw_s, re.DOTALL)
        if m:
            try:
                data = json.loads(m.group(0))
            except Exception:
                data = None
    if not isinstance(data, dict):
        return None

    t_intent = str(data.get("intent") or "").strip()
    if t_intent not in TEACHER_ALLOWED_INTENTS:
        return None
    t_target = str(data.get("target") or "").strip()
    if t_intent in ("volume_set", "brightness_set"):
        m_num = re.search(r"\b(\d{1,3})\b", t_target)
        t_target = str(max(0, min(100, int(m_num.group(1))))) if m_num else ""
    return (t_intent, t_target[:120])

_TOKEN_RE = re.compile(r"[\w\u0980-\u09FF]+")
_SINGLETON_LOCK = threading.Lock()
_RL_INSTANCE: RLBrain | None = None


@dataclass
class PolicyPrediction:
    action: str
    confidence: float
    raw_confidence: float
    centroid_sim: float
    eligible: bool
    is_chat: bool
    reason: str
    top3: list[tuple[str, float]]
    latency_ms: float


def _is_sensitive(text: str) -> bool:
    try:
        from core.personal_knowledge import is_sensitive_text
        return bool(is_sensitive_text(text or ""))
    except Exception:
        return False


def get_time_bucket(hour: int | None = None) -> str:
    h = datetime.datetime.now().hour if hour is None else int(hour) % 24
    if 5 <= h < 12:
        return "morning"
    if 12 <= h < 17:
        return "afternoon"
    if 17 <= h < 22:
        return "evening"
    return "night"


def get_active_app_category() -> str:
    """Detect foreground window app category safely on Windows (never raises)."""
    try:
        import ctypes

        user32 = ctypes.windll.user32
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return "other"
        length = user32.GetWindowTextLengthW(hwnd)
        if length <= 0:
            return "other"
        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buf, length + 1)
        title = (buf.value or "").lower()
    except Exception:
        return "other"

    if not title:
        return "other"
    if "algora" in title:
        return "algora"
    if any(k in title for k in ("visual studio code", "vscode", "cursor", "pycharm", "intellij")):
        return "vscode"
    if "youtube" in title:
        return "youtube"
    if "spotify" in title:
        return "spotify"
    if any(k in title for k in ("chrome", "edge", "firefox", "brave", "opera")):
        return "chrome"
    if any(k in title for k in ("powershell", "command prompt", "cmd.exe", "terminal", "windows terminal")):
        return "terminal"
    if any(k in title for k in ("word", "excel", "powerpoint", "notion", "obsidian", "notepad")):
        return "office"
    return "other"


def _crc_slot_sign(key: str, buckets: int) -> tuple[int, float]:
    h = zlib.crc32(key.encode("utf-8")) & 0xFFFFFFFF
    slot = h % buckets
    sign = 1.0 if ((h >> 31) & 1) == 0 else -1.0
    return slot, sign


def encode_features(
    text: str,
    hour: int | None = None,
    weekday: int | None = None,
    active_app: str | None = None,
) -> tuple[np.ndarray, np.ndarray]:
    """Deterministically encode text + time + foreground app into a 384-dim float32 vector."""
    now = datetime.datetime.now()
    h = now.hour if hour is None else int(hour) % 24
    wd = now.weekday() if weekday is None else int(weekday) % 7
    app = (active_app or get_active_app_category() or "other").strip().lower()
    if app not in APP_CATEGORIES:
        app = "other"

    norm = unicodedata.normalize("NFC", (text or "").strip().lower())
    norm = re.sub(r"\s+", " ", norm)

    text_vec = np.zeros(TEXT_DIM, dtype=np.float32)
    if norm:
        padded = f" {norm} "
        for n in (3, 4):
            if len(padded) >= n:
                w_n = 1.0 if n == 3 else 1.25
                for i in range(len(padded) - n + 1):
                    gram = padded[i : i + n]
                    slot, sgn = _crc_slot_sign(f"c{n}:{gram}", CHAR_DIM)
                    text_vec[slot] += sgn * w_n

        tokens = _TOKEN_RE.findall(norm)
        for idx, tok in enumerate(tokens):
            slot, sgn = _crc_slot_sign(f"w1:{tok}", WORD_DIM)
            text_vec[CHAR_DIM + slot] += sgn * 1.8
            if idx + 1 < len(tokens):
                bg = f"{tok}_{tokens[idx + 1]}"
                slot2, sgn2 = _crc_slot_sign(f"w2:{bg}", WORD_DIM)
                text_vec[CHAR_DIM + slot2] += sgn2 * 1.4

        norm_t = float(np.linalg.norm(text_vec))
        if norm_t > 1e-8:
            text_vec /= norm_t

    full = np.zeros(FEATURE_DIM, dtype=np.float32)
    full[:TEXT_DIM] = text_vec

    # Scaled cyclical time & context features so semantics dominate while time/app disambiguate
    hr_rad = (2.0 * math.pi * h) / 24.0
    wd_rad = (2.0 * math.pi * wd) / 7.0
    full[TEXT_DIM + 0] = 0.25 * math.sin(hr_rad)
    full[TEXT_DIM + 1] = 0.25 * math.cos(hr_rad)
    full[TEXT_DIM + 2] = 0.20 * math.sin(wd_rad)
    full[TEXT_DIM + 3] = 0.20 * math.cos(wd_rad)

    tb_idx = TIME_BUCKETS.index(get_time_bucket(h))
    full[TEXT_DIM + 4 + tb_idx] = 0.35

    app_idx = APP_CATEGORIES.index(app)
    full[TEXT_DIM + 8 + app_idx] = 0.35

    return full, text_vec


def compute_stage_info(xp: float) -> dict[str, Any]:
    """Return stage number, label, thresholds, and progress % for a given XP score."""
    val = max(0.0, float(xp))
    for stage_num, name, low, high in GROWTH_STAGES:
        if high is None or val < high:
            if high is None:
                pct = 100
                next_xp = None
            else:
                span = max(1, high - low)
                pct = int(min(100, max(0, round(((val - low) / span) * 100))))
                next_xp = high
            return {
                "stage_num": stage_num,
                "stage_name": name,
                "xp": round(val, 1),
                "stage_floor_xp": low,
                "next_stage_xp": next_xp,
                "stage_progress_pct": pct,
            }
    return {
        "stage_num": 4,
        "stage_name": "Autonomous",
        "xp": round(val, 1),
        "stage_floor_xp": 3000,
        "next_stage_xp": None,
        "stage_progress_pct": 100,
    }


def _softmax(logits: np.ndarray) -> np.ndarray:
    shifted = logits - np.max(logits)
    exps = np.exp(np.clip(shifted, -40.0, 40.0))
    denom = float(np.sum(exps))
    if denom <= 0.0:
        return np.ones_like(logits) / max(1, len(logits))
    return exps / denom


def _is_trainable_action(action: str) -> bool:
    if not action:
        return False
    if action in BLOCKED_RL_ACTIONS:
        return False
    return (
        action == CHAT_NEEDS_LLM
        or action.startswith("preset:")
        or action.startswith("intent:")
    )


def _slugify(text: str) -> str:
    clean = unicodedata.normalize("NFC", (text or "").strip().lower())
    clean = re.sub(r"[^\w\u0980-\u09FF]+", "_", clean).strip("_")
    digest = format(zlib.crc32(clean.encode("utf-8")) & 0xFFFFFFFF, "08x")
    prefix = clean[:32] if clean else "skill"
    return f"skill:{prefix}_{digest[:6]}"


class RLBrain:
    """Thread-safe pure NumPy RL Student Policy + Contextual Bandit + Experience Replay."""

    def __init__(
        self,
        db_path: str | None = None,
        weights_path: str | None = None,
        auto_sleep_enabled: bool = True,
    ):
        self.db_path = db_path or RL_DB_PATH
        self.weights_path = weights_path or RL_WEIGHTS_PATH
        self.auto_sleep_enabled = bool(auto_sleep_enabled)
        self._lock = threading.RLock()
        self._sleep_timer: threading.Timer | None = None
        self._policy: dict[str, Any] | None = None

        self._init_db()
        self._load_weights()

    # ── SQLite Helpers ─────────────────────────────────────────────
    def _connect(self) -> sqlite3.Connection:
        os.makedirs(os.path.dirname(self.db_path) or ".", exist_ok=True)
        conn = sqlite3.connect(self.db_path, timeout=5.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=NORMAL")
        return conn

    def _init_db(self):
        with self._lock:
            conn = self._connect()
            try:
                conn.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS experiences (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        ts REAL NOT NULL,
                        text TEXT NOT NULL,
                        hour INTEGER NOT NULL,
                        weekday INTEGER NOT NULL,
                        active_app TEXT NOT NULL,
                        action TEXT NOT NULL,
                        target TEXT DEFAULT '',
                        route TEXT DEFAULT 'nlu',
                        used_llm INTEGER DEFAULT 0,
                        reward REAL DEFAULT 0.0,
                        settled INTEGER DEFAULT 0,
                        feedback TEXT DEFAULT 'auto_ok',
                        confidence REAL DEFAULT 0.0,
                        choice_group TEXT DEFAULT '',
                        choice_arm TEXT DEFAULT '',
                        is_positive INTEGER DEFAULT 1
                    );
                    CREATE INDEX IF NOT EXISTS idx_exp_ts ON experiences(ts);
                    CREATE INDEX IF NOT EXISTS idx_exp_settled ON experiences(settled, ts);

                    CREATE TABLE IF NOT EXISTS bandit_q (
                        choice_group TEXT NOT NULL,
                        context_bucket TEXT NOT NULL,
                        arm TEXT NOT NULL,
                        q_value REAL NOT NULL,
                        pulls INTEGER DEFAULT 0,
                        wins INTEGER DEFAULT 0,
                        losses INTEGER DEFAULT 0,
                        updated_at REAL NOT NULL,
                        PRIMARY KEY (choice_group, context_bucket, arm)
                    );

                    CREATE TABLE IF NOT EXISTS action_stats (
                        action TEXT PRIMARY KEY,
                        success_count INTEGER DEFAULT 0,
                        fail_count INTEGER DEFAULT 0,
                        last_reward REAL DEFAULT 0.0,
                        updated_at REAL NOT NULL
                    );

                    CREATE TABLE IF NOT EXISTS distilled_skills (
                        skill_id TEXT PRIMARY KEY,
                        trigger_text TEXT NOT NULL,
                        steps_json TEXT NOT NULL,
                        reply_hint TEXT DEFAULT '',
                        success_count INTEGER DEFAULT 1,
                        fail_count INTEGER DEFAULT 0,
                        enabled INTEGER DEFAULT 1,
                        updated_at REAL NOT NULL
                    );

                    CREATE TABLE IF NOT EXISTS brain_meta (
                        key TEXT PRIMARY KEY,
                        value TEXT NOT NULL
                    );
                    """
                )
                defaults = {
                    "xp": "0.0",
                    "total_turns": "0",
                    "zero_llm_turns": "0",
                    "rl_handled_turns": "0",
                    "llm_turns": "0",
                    "wins": "0",
                    "mistakes": "0",
                    "sleep_train_count": "0",
                    "last_sleep_train_ts": "0",
                    "policy_val_acc": "0.0",
                    "policy_classes": "0",
                    "pending_train_samples": "0",
                }
                for k, v in defaults.items():
                    conn.execute(
                        "INSERT OR IGNORE INTO brain_meta(key, value) VALUES (?, ?)",
                        (k, v),
                    )
                conn.commit()
            finally:
                conn.close()

    def _get_meta_float(self, conn: sqlite3.Connection, key: str, default: float = 0.0) -> float:
        row = conn.execute("SELECT value FROM brain_meta WHERE key = ?", (key,)).fetchone()
        if not row:
            return default
        try:
            return float(row["value"])
        except (TypeError, ValueError):
            return default

    def _get_meta_int(self, conn: sqlite3.Connection, key: str, default: int = 0) -> int:
        row = conn.execute("SELECT value FROM brain_meta WHERE key = ?", (key,)).fetchone()
        if not row:
            return default
        try:
            return int(float(row["value"]))
        except (TypeError, ValueError):
            return default

    def _set_meta(self, conn: sqlite3.Connection, key: str, value: Any):
        conn.execute(
            "INSERT INTO brain_meta(key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, str(value)),
        )

    def _add_xp_unlocked(self, conn: sqlite3.Connection, delta: float) -> float:
        cur = self._get_meta_float(conn, "xp", 0.0)
        nxt = max(0.0, round(cur + float(delta), 2))
        self._set_meta(conn, "xp", nxt)
        return nxt

    # ── Weight Persistence ─────────────────────────────────────────
    def _load_weights(self):
        with self._lock:
            if not os.path.exists(self.weights_path):
                self._policy = None
                return
            try:
                with np.load(self.weights_path, allow_pickle=False) as data:
                    W1 = np.array(data["W1"], dtype=np.float32)
                    b1 = np.array(data["b1"], dtype=np.float32)
                    W2 = np.array(data["W2"], dtype=np.float32)
                    b2 = np.array(data["b2"], dtype=np.float32)
                    centroids = np.array(data["centroids"], dtype=np.float32)
                    actions = [str(a) for a in data["actions"].tolist()]
                    val_acc = float(data["val_acc"][0]) if "val_acc" in data else 0.0
                if (
                    W1.shape[0] != FEATURE_DIM
                    or len(actions) < 2
                    or W2.shape[1] != len(actions)
                    or centroids.shape != (len(actions), TEXT_DIM)
                ):
                    self._policy = None
                    return
                self._policy = {
                    "W1": W1,
                    "b1": b1,
                    "W2": W2,
                    "b2": b2,
                    "centroids": centroids,
                    "actions": actions,
                    "val_acc": val_acc,
                }
            except Exception:
                self._policy = None

    def _save_weights_unlocked(self, policy: dict[str, Any]):
        os.makedirs(os.path.dirname(self.weights_path) or ".", exist_ok=True)
        tmp = f"{self.weights_path}.{os.getpid()}.{threading.get_ident()}.tmp"
        try:
            with open(tmp, "wb") as f:
                np.savez(
                    f,
                    W1=np.asarray(policy["W1"], dtype=np.float32),
                    b1=np.asarray(policy["b1"], dtype=np.float32),
                    W2=np.asarray(policy["W2"], dtype=np.float32),
                    b2=np.asarray(policy["b2"], dtype=np.float32),
                    centroids=np.asarray(policy["centroids"], dtype=np.float32),
                    actions=np.asarray(policy["actions"], dtype=np.str_),
                    val_acc=np.asarray([float(policy.get("val_acc", 0.0))], dtype=np.float32),
                )
            replaced = False
            for attempt in range(8):
                try:
                    os.replace(tmp, self.weights_path)
                    replaced = True
                    break
                except PermissionError:
                    time.sleep(0.02 * (attempt + 1))
            if not replaced:
                with open(self.weights_path, "wb") as f:
                    with open(tmp, "rb") as src:
                        f.write(src.read())
        finally:
            if os.path.exists(tmp):
                try:
                    os.remove(tmp)
                except OSError:
                    pass

    # ── Student Neural Policy Inference ────────────────────────────
    def _get_action_stat(self, action: str) -> tuple[int, int]:
        conn = self._connect()
        try:
            row = conn.execute(
                "SELECT success_count, fail_count FROM action_stats WHERE action = ?",
                (action,),
            ).fetchone()
            if not row:
                return 0, 0
            return int(row["success_count"] or 0), int(row["fail_count"] or 0)
        finally:
            conn.close()

    def predict(
        self,
        text: str,
        hour: int | None = None,
        weekday: int | None = None,
        active_app: str | None = None,
    ) -> PolicyPrediction:
        t0 = time.perf_counter()
        if not text or not text.strip():
            return PolicyPrediction("", 0.0, 0.0, 0.0, False, False, "empty_input", [], 0.0)

        with self._lock:
            pol = self._policy

        if pol is None:
            dt = (time.perf_counter() - t0) * 1000.0
            return PolicyPrediction("", 0.0, 0.0, 0.0, False, False, "untrained", [], round(dt, 3))

        x, text_vec = encode_features(text, hour=hour, weekday=weekday, active_app=active_app)
        hidden = np.maximum(0.0, x @ pol["W1"] + pol["b1"])
        logits = hidden @ pol["W2"] + pol["b2"]
        probs = _softmax(logits)

        actions = pol["actions"]
        top_indices = np.argsort(probs)[::-1][:3]
        top3 = [(actions[int(i)], round(float(probs[int(i)]), 4)) for i in top_indices]

        pred_idx = int(top_indices[0])
        action = actions[pred_idx]
        raw_conf = float(probs[pred_idx])
        centroid = pol["centroids"][pred_idx]
        sim = float(max(0.0, float(np.dot(text_vec, centroid))))

        if sim < 0.25:
            conf = min(raw_conf * (sim / 0.35), 0.45)
        else:
            conf = raw_conf * min(1.0, sim / 0.35)
        conf = max(0.0, min(1.0, float(conf)))

        eligible = False
        is_chat = False
        reason = "low_confidence"

        if action == CHAT_NEEDS_LLM:
            is_chat = conf >= 0.70
            reason = "chat_class"
        elif action in BLOCKED_RL_ACTIONS:
            reason = "blocked_safety"
        elif conf < CONFIDENCE_THRESHOLD:
            reason = "low_confidence"
        else:
            succ, fail = self._get_action_stat(action)
            if succ < MIN_SUCCESS_TO_EXECUTE or succ <= fail:
                reason = "min_success_guard"
            else:
                eligible = True
                reason = "ok"

        dt = (time.perf_counter() - t0) * 1000.0
        return PolicyPrediction(
            action=action,
            confidence=round(conf, 4),
            raw_confidence=round(raw_conf, 4),
            centroid_sim=round(sim, 4),
            eligible=eligible,
            is_chat=is_chat,
            reason=reason,
            top3=top3,
            latency_ms=round(dt, 3),
        )

    # ── Reward Settlement, Repeat Penalty & Turn Logging ───────────
    def settle_pending_rewards(self, now: float | None = None) -> int:
        """Promote unsettled positive commands after quiet period (+7 -> +10 total 0-LLM)."""
        cur_now = time.time() if now is None else float(now)
        cutoff = cur_now - QUIET_MATURITY_SEC
        count = 0
        with self._lock:
            conn = self._connect()
            try:
                rows = conn.execute(
                    "SELECT id, reward, choice_group, choice_arm, hour, active_app "
                    "FROM experiences "
                    "WHERE settled = 0 AND is_positive = 1 AND feedback = 'auto_ok' AND ts <= ?",
                    (cutoff,),
                ).fetchall()
                for row in rows:
                    new_rew = round(float(row["reward"]) + REWARD_MATURITY_BONUS, 2)
                    conn.execute(
                        "UPDATE experiences SET reward = ?, settled = 1, feedback = 'matured_ok' WHERE id = ?",
                        (new_rew, row["id"]),
                    )
                    self._add_xp_unlocked(conn, REWARD_MATURITY_BONUS)
                    if row["choice_group"] and row["choice_arm"]:
                        self._update_bandit_unlocked(
                            conn,
                            row["choice_group"],
                            row["choice_arm"],
                            new_rew,
                            hour=int(row["hour"]),
                            active_app=str(row["active_app"]),
                            now=cur_now,
                        )
                    count += 1
                if count:
                    conn.commit()
            finally:
                conn.close()
        return count

    def check_implicit_signals(self, text: str, now: float | None = None) -> dict[str, Any]:
        """Settle mature turns and detect quick repeated commands as implicit mistake penalty (-15)."""
        cur_now = time.time() if now is None else float(now)
        norm_new = unicodedata.normalize("NFC", (text or "").strip().lower())
        with self._lock:
            settled = self.settle_pending_rewards(now=cur_now)
            penalized_id: int | None = None
            penalized_action = ""

            if not norm_new:
                return {"settled": settled, "repeat_penalized": False}

            conn = self._connect()
            try:
                prev = conn.execute(
                    "SELECT * FROM experiences ORDER BY id DESC LIMIT 1"
                ).fetchone()
                if prev is not None:
                    dt = cur_now - float(prev["ts"])
                    prev_act = str(prev["action"] or "")
                    prev_txt = unicodedata.normalize("NFC", str(prev["text"] or "").strip().lower())
                    if (
                        0.0 <= dt <= REPEAT_PENALTY_WINDOW_SEC
                        and prev["feedback"] == "auto_ok"
                        and int(prev["settled"] or 0) == 0
                        and prev_act not in NON_REPEAT_PENALTY_ACTIONS
                        and prev_txt
                        and fuzz.ratio(norm_new, prev_txt) >= 78.0
                    ):
                        old_rew = float(prev["reward"] or 0.0)
                        target_rew = PENALTY_MISTAKE + (LLM_ENERGY_TAX if int(prev["used_llm"] or 0) else 0.0)
                        xp_delta = min(0.0, target_rew - max(0.0, old_rew))
                        conn.execute(
                            "UPDATE experiences SET reward = ?, settled = 1, feedback = 'repeat_penalty', is_positive = 0 WHERE id = ?",
                            (round(target_rew, 2), prev["id"]),
                        )
                        self._adjust_action_stat_unlocked(conn, prev_act, success=False, reward=target_rew, revert_prev_win=True, now=cur_now)
                        self._add_xp_unlocked(conn, xp_delta)
                        wins = self._get_meta_int(conn, "wins", 0)
                        if wins > 0:
                            self._set_meta(conn, "wins", wins - 1)
                        self._set_meta(conn, "mistakes", self._get_meta_int(conn, "mistakes", 0) + 1)
                        if prev["choice_group"] and prev["choice_arm"]:
                            self._update_bandit_unlocked(
                                conn,
                                prev["choice_group"],
                                prev["choice_arm"],
                                target_rew,
                                hour=int(prev["hour"]),
                                active_app=str(prev["active_app"]),
                                now=cur_now,
                                strong=True,
                            )
                        conn.commit()
                        penalized_id = int(prev["id"])
                        penalized_action = prev_act
            finally:
                conn.close()

            return {
                "settled": settled,
                "repeat_penalized": penalized_id is not None,
                "exp_id": penalized_id,
                "action": penalized_action,
            }

    def _adjust_action_stat_unlocked(
        self,
        conn: sqlite3.Connection,
        action: str,
        success: bool,
        reward: float,
        revert_prev_win: bool = False,
        revert_prev_fail: bool = False,
        now: float | None = None,
    ):
        cur_now = time.time() if now is None else float(now)
        row = conn.execute(
            "SELECT success_count, fail_count FROM action_stats WHERE action = ?",
            (action,),
        ).fetchone()
        s_cnt = int(row["success_count"] or 0) if row else 0
        f_cnt = int(row["fail_count"] or 0) if row else 0
        if revert_prev_win and s_cnt > 0:
            s_cnt -= 1
        if revert_prev_fail and f_cnt > 0:
            f_cnt -= 1
        if success:
            s_cnt += 1
        else:
            f_cnt += 1
        conn.execute(
            "INSERT INTO action_stats(action, success_count, fail_count, last_reward, updated_at) "
            "VALUES (?, ?, ?, ?, ?) "
            "ON CONFLICT(action) DO UPDATE SET "
            "success_count = excluded.success_count, fail_count = excluded.fail_count, "
            "last_reward = excluded.last_reward, updated_at = excluded.updated_at",
            (action, s_cnt, f_cnt, round(float(reward), 2), cur_now),
        )

    def record_turn(
        self,
        text: str,
        action: str,
        target: str = "",
        route: str = "nlu",
        used_llm: bool = False,
        success: bool = True,
        confidence: float = 0.0,
        choice_group: str = "",
        choice_arm: str = "",
        hour: int | None = None,
        weekday: int | None = None,
        active_app: str | None = None,
        now: float | None = None,
    ) -> dict[str, Any] | None:
        clean = (text or "").strip()
        if not clean or _is_sensitive(clean):
            return None

        act_name = (action or "").strip()
        if not act_name:
            return None
        bare_intent = act_name.split(":", 1)[1] if act_name.startswith("intent:") else act_name
        if bare_intent in META_RECORD_INTENTS:
            return None

        cur_now = time.time() if now is None else float(now)
        dt_now = datetime.datetime.now()
        h = dt_now.hour if hour is None else int(hour) % 24
        wd = dt_now.weekday() if weekday is None else int(weekday) % 7
        app = (active_app or get_active_app_category() or "other").strip().lower()
        if app not in APP_CATEGORIES:
            app = "other"

        llm_flag = 1 if used_llm else 0
        tax = LLM_ENERGY_TAX if used_llm else 0.0
        if success:
            init_rew = round(REWARD_PROVISIONAL_OK + tax, 2)
            fb = "auto_ok"
            is_pos = 1
            settled = 0
        else:
            init_rew = round(PENALTY_MISTAKE + tax, 2)
            fb = "tool_fail"
            is_pos = 0
            settled = 1

        pending_samples = 0
        exp_id = 0
        with self._lock:
            conn = self._connect()
            try:
                cur = conn.execute(
                    "INSERT INTO experiences "
                    "(ts, text, hour, weekday, active_app, action, target, route, used_llm, "
                    "reward, settled, feedback, confidence, choice_group, choice_arm, is_positive) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        cur_now,
                        clean[:300],
                        h,
                        wd,
                        app,
                        act_name,
                        (target or "")[:120],
                        (route or "nlu").strip(),
                        llm_flag,
                        init_rew,
                        settled,
                        fb,
                        round(float(confidence or 0.0), 4),
                        (choice_group or "").strip(),
                        (choice_arm or "").strip(),
                        is_pos,
                    ),
                )
                exp_id = int(cur.lastrowid or 0)
                self._adjust_action_stat_unlocked(conn, act_name, success=success, reward=init_rew, now=cur_now)

                self._set_meta(conn, "total_turns", self._get_meta_int(conn, "total_turns", 0) + 1)
                if used_llm:
                    self._set_meta(conn, "llm_turns", self._get_meta_int(conn, "llm_turns", 0) + 1)
                else:
                    self._set_meta(conn, "zero_llm_turns", self._get_meta_int(conn, "zero_llm_turns", 0) + 1)
                if route in ("rl_policy", "rl_skill"):
                    self._set_meta(conn, "rl_handled_turns", self._get_meta_int(conn, "rl_handled_turns", 0) + 1)

                if success:
                    self._set_meta(conn, "wins", self._get_meta_int(conn, "wins", 0) + 1)
                    xp = self._add_xp_unlocked(conn, max(0.0, init_rew))
                else:
                    self._set_meta(conn, "mistakes", self._get_meta_int(conn, "mistakes", 0) + 1)
                    xp = self._add_xp_unlocked(conn, init_rew)

                if choice_group and choice_arm:
                    self._update_bandit_unlocked(
                        conn,
                        choice_group,
                        choice_arm,
                        init_rew,
                        hour=h,
                        active_app=app,
                        now=cur_now,
                    )

                pending_samples = self._get_meta_int(conn, "pending_train_samples", 0) + 1
                self._set_meta(conn, "pending_train_samples", pending_samples)
                conn.commit()
            finally:
                conn.close()

            if self.auto_sleep_enabled and pending_samples >= 6:
                self.schedule_idle_sleep_train(delay_sec=45.0)

        return {
            "exp_id": exp_id,
            "action": act_name,
            "reward": init_rew,
            "xp": xp,
            "used_llm": used_llm,
        }

    def record_user_feedback(
        self,
        rating: str,
        note: str = "",
        now: float | None = None,
    ) -> dict[str, Any]:
        """Apply explicit user praise ('good' -> +5 bonus) or rejection ('wrong' -> -15 penalty)."""
        r_kind = (rating or "").strip().lower()
        if r_kind not in ("good", "wrong"):
            return {"ok": False, "error": "invalid_rating"}

        cur_now = time.time() if now is None else float(now)
        with self._lock:
            conn = self._connect()
            try:
                row = conn.execute(
                    "SELECT * FROM experiences WHERE ts >= ? ORDER BY id DESC LIMIT 1",
                    (cur_now - FEEDBACK_LOOKBACK_SEC,),
                ).fetchone()
                if row is None:
                    return {"ok": False, "reason": "no_recent_turn"}

                exp_id = int(row["id"])
                act = str(row["action"])
                prev_fb = str(row["feedback"] or "")
                old_rew = float(row["reward"] or 0.0)
                was_settled = int(row["settled"] or 0) == 1
                used_llm = int(row["used_llm"] or 0) == 1
                tax = LLM_ENERGY_TAX if used_llm else 0.0

                if prev_fb == r_kind:
                    xp_now = self._get_meta_float(conn, "xp", 0.0)
                    stage = compute_stage_info(xp_now)
                    return {
                        "ok": True,
                        "idempotent": True,
                        "exp_id": exp_id,
                        "action": act,
                        "delta": 0.0,
                        "new_reward": old_rew,
                        "xp": xp_now,
                        "stage_name": stage["stage_name"],
                        "choice_group": row["choice_group"] or "",
                        "choice_arm": row["choice_arm"] or "",
                    }

                if r_kind == "good":
                    if prev_fb in ("wrong", "repeat_penalty", "tool_fail"):
                        target_rew = REWARD_PROVISIONAL_OK + REWARD_MATURITY_BONUS + REWARD_PRAISE_BONUS + tax
                        delta = round(target_rew - old_rew, 2)
                        xp_delta = target_rew
                        self._adjust_action_stat_unlocked(
                            conn, act, success=True, reward=target_rew, revert_prev_fail=True, now=cur_now
                        )
                        mistakes = self._get_meta_int(conn, "mistakes", 0)
                        if mistakes > 0:
                            self._set_meta(conn, "mistakes", mistakes - 1)
                        self._set_meta(conn, "wins", self._get_meta_int(conn, "wins", 0) + 1)
                    else:
                        delta = round((0.0 if was_settled else REWARD_MATURITY_BONUS) + REWARD_PRAISE_BONUS, 2)
                        target_rew = round(old_rew + delta, 2)
                        xp_delta = delta
                        self._adjust_action_stat_unlocked(
                            conn, act, success=True, reward=target_rew, revert_prev_win=True, now=cur_now
                        )

                    conn.execute(
                        "UPDATE experiences SET reward = ?, settled = 1, feedback = 'good', is_positive = 1 WHERE id = ?",
                        (target_rew, exp_id),
                    )
                    xp_now = self._add_xp_unlocked(conn, xp_delta)
                else:
                    target_rew = round(PENALTY_MISTAKE + tax, 2)
                    delta = round(target_rew - old_rew, 2)
                    xp_delta = -max(0.0, old_rew) - abs(PENALTY_MISTAKE) * 0.5
                    was_pos = int(row["is_positive"] or 0) == 1
                    conn.execute(
                        "UPDATE experiences SET reward = ?, settled = 1, feedback = 'wrong', is_positive = 0 WHERE id = ?",
                        (target_rew, exp_id),
                    )
                    if prev_fb != "wrong":
                        self._adjust_action_stat_unlocked(
                            conn, act, success=False, reward=target_rew, revert_prev_win=was_pos, now=cur_now
                        )
                        if was_pos:
                            wins = self._get_meta_int(conn, "wins", 0)
                            if wins > 0:
                                self._set_meta(conn, "wins", wins - 1)
                        self._set_meta(conn, "mistakes", self._get_meta_int(conn, "mistakes", 0) + 1)
                    xp_now = self._add_xp_unlocked(conn, xp_delta)

                    if row["route"] == "rl_skill" and act.startswith("skill:"):
                        self._penalize_skill_unlocked(conn, act, cur_now)

                if row["choice_group"] and row["choice_arm"]:
                    self._update_bandit_unlocked(
                        conn,
                        row["choice_group"],
                        row["choice_arm"],
                        target_rew,
                        hour=int(row["hour"]),
                        active_app=str(row["active_app"]),
                        now=cur_now,
                        strong=True,
                    )

                self._set_meta(conn, "pending_train_samples", self._get_meta_int(conn, "pending_train_samples", 0) + 1)
                conn.commit()
                stage = compute_stage_info(xp_now)
                return {
                    "ok": True,
                    "exp_id": exp_id,
                    "action": act,
                    "delta": delta,
                    "new_reward": target_rew,
                    "xp": xp_now,
                    "stage_name": stage["stage_name"],
                    "choice_group": row["choice_group"] or "",
                    "choice_arm": row["choice_arm"] or "",
                }
            finally:
                conn.close()

    # ── Contextual Bandit / Q-Value Preferences ────────────────────
    def _bandit_utility(self, reward: float) -> float:
        r = float(reward)
        if r >= 10.0:
            return 1.0
        if r > 0.0:
            return 0.5 + min(0.5, r / 20.0)
        if r <= -10.0:
            return 0.0
        return max(0.0, 0.5 + r / 30.0)

    def _update_bandit_unlocked(
        self,
        conn: sqlite3.Connection,
        choice_group: str,
        arm: str,
        reward: float,
        hour: int | None = None,
        active_app: str | None = None,
        now: float | None = None,
        strong: bool = False,
    ):
        cur_now = time.time() if now is None else float(now)
        tb = get_time_bucket(hour)
        app = (active_app or "other").strip().lower()
        u = self._bandit_utility(reward)
        alpha = 0.35 if strong else 0.16
        is_win = reward > 0.0

        buckets: list[tuple[str, float]] = [
            (tb, alpha),
            ("global", alpha * 0.65),
        ]
        if app not in ("other", "algora"):
            buckets.append((f"app:{app}", alpha * 0.85))

        for ctx_bucket, step_lr in buckets:
            row = conn.execute(
                "SELECT q_value, pulls, wins, losses FROM bandit_q "
                "WHERE choice_group = ? AND context_bucket = ? AND arm = ?",
                (choice_group, ctx_bucket, arm),
            ).fetchone()
            old_q = float(row["q_value"]) if row else 0.50
            pulls = (int(row["pulls"]) if row else 0) + 1
            wins = (int(row["wins"]) if row else 0) + (1 if is_win else 0)
            losses = (int(row["losses"]) if row else 0) + (0 if is_win else 1)
            new_q = max(0.05, min(0.99, round(old_q + step_lr * (u - old_q), 4)))
            conn.execute(
                "INSERT INTO bandit_q(choice_group, context_bucket, arm, q_value, pulls, wins, losses, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(choice_group, context_bucket, arm) DO UPDATE SET "
                "q_value = excluded.q_value, pulls = excluded.pulls, "
                "wins = excluded.wins, losses = excluded.losses, updated_at = excluded.updated_at",
                (choice_group, ctx_bucket, arm, new_q, pulls, wins, losses, cur_now),
            )

    def update_bandit_q(
        self,
        choice_group: str,
        arm: str,
        reward: float,
        hour: int | None = None,
        active_app: str | None = None,
        strong: bool = False,
    ):
        with self._lock:
            conn = self._connect()
            try:
                self._update_bandit_unlocked(
                    conn,
                    choice_group,
                    arm,
                    reward,
                    hour=hour,
                    active_app=active_app or get_active_app_category(),
                    strong=strong,
                )
                conn.commit()
            finally:
                conn.close()

    def get_bandit_scores(
        self,
        choice_group: str,
        arms: list[str],
        hour: int | None = None,
        active_app: str | None = None,
    ) -> dict[str, float]:
        tb = get_time_bucket(hour)
        app = (active_app or get_active_app_category() or "other").strip().lower()
        app_bucket = f"app:{app}"

        conn = self._connect()
        try:
            rows = conn.execute(
                "SELECT context_bucket, arm, q_value, pulls FROM bandit_q WHERE choice_group = ?",
                (choice_group,),
            ).fetchall()
        finally:
            conn.close()

        lookup: dict[tuple[str, str], tuple[float, int]] = {
            (str(r["context_bucket"]), str(r["arm"])): (float(r["q_value"]), int(r["pulls"] or 0))
            for r in rows
        }
        scores: dict[str, float] = {}
        for arm in arms:
            q_tb, p_tb = lookup.get((tb, arm), (0.50, 0))
            q_gl, p_gl = lookup.get(("global", arm), (0.50, 0))
            q_app, p_app = lookup.get((app_bucket, arm), (0.50, 0))

            weights: list[tuple[float, float]] = []
            if p_app > 0:
                weights.append((0.35, q_app))
            if p_tb > 0:
                weights.append((0.45, q_tb))
            if p_gl > 0:
                weights.append((0.20, q_gl))

            if not weights:
                scores[arm] = 0.50
            else:
                w_sum = sum(w for w, _ in weights)
                scores[arm] = round(sum(w * q for w, q in weights) / w_sum, 4)
        return scores

    def choose_bandit_arm(
        self,
        choice_group: str,
        arms: list[str],
        default_arm: str | None = None,
        min_margin: float = 0.05,
        hour: int | None = None,
        active_app: str | None = None,
    ) -> str:
        if not arms:
            return default_arm or ""
        scores = self.get_bandit_scores(choice_group, arms, hour=hour, active_app=active_app)
        best_arm = max(arms, key=lambda a: scores.get(a, 0.50))
        if default_arm and default_arm in arms:
            def_score = scores.get(default_arm, 0.50)
            if scores.get(best_arm, 0.50) <= def_score + min_margin:
                return default_arm
        return best_arm

    # ── Teacher Skill Distillation ─────────────────────────────────
    def distill_skill(
        self,
        trigger_text: str,
        steps: list[dict[str, Any]],
        reply_hint: str = "",
        min_initial_success: int = 1,
    ) -> str | None:
        clean = (trigger_text or "").strip()
        if not clean or not steps or _is_sensitive(clean):
            return None

        cleaned_steps: list[dict[str, Any]] = []
        for idx, s in enumerate(steps, 1):
            tool = str(s.get("tool") or "").strip()
            if not tool or tool in BLOCKED_SKILL_TOOLS:
                return None
            cleaned_steps.append({
                "step": idx,
                "tool": tool,
                "description": str(s.get("description") or tool)[:120],
                "parameters": dict(s.get("parameters") or {}),
                "critical": bool(s.get("critical", True)),
            })

        sid = _slugify(clean)
        cur_now = time.time()
        with self._lock:
            conn = self._connect()
            try:
                existing = conn.execute(
                    "SELECT success_count FROM distilled_skills WHERE skill_id = ?",
                    (sid,),
                ).fetchone()
                succ = (int(existing["success_count"]) + 1) if existing else int(min_initial_success)
                conn.execute(
                    "INSERT INTO distilled_skills(skill_id, trigger_text, steps_json, reply_hint, success_count, fail_count, enabled, updated_at) "
                    "VALUES (?, ?, ?, ?, ?, 0, 1, ?) "
                    "ON CONFLICT(skill_id) DO UPDATE SET "
                    "steps_json = excluded.steps_json, reply_hint = excluded.reply_hint, "
                    "success_count = excluded.success_count, enabled = 1, updated_at = excluded.updated_at",
                    (
                        sid,
                        clean[:240],
                        json.dumps(cleaned_steps, ensure_ascii=False),
                        (reply_hint or "")[:180],
                        succ,
                        cur_now,
                    ),
                )
                conn.commit()
            finally:
                conn.close()
        return sid

    def _penalize_skill_unlocked(self, conn: sqlite3.Connection, skill_id: str, now: float):
        row = conn.execute(
            "SELECT success_count, fail_count FROM distilled_skills WHERE skill_id = ?",
            (skill_id,),
        ).fetchone()
        if not row:
            return
        succ = int(row["success_count"] or 0)
        fail = int(row["fail_count"] or 0) + 1
        enabled = 0 if (fail >= 2 and fail >= succ) else 1
        conn.execute(
            "UPDATE distilled_skills SET fail_count = ?, enabled = ?, updated_at = ? WHERE skill_id = ?",
            (fail, enabled, now, skill_id),
        )

    def match_distilled_skill(
        self,
        text: str,
        min_score: float = 84.0,
        min_success: int = 2,
    ) -> dict[str, Any] | None:
        clean = unicodedata.normalize("NFC", (text or "").strip().lower())
        if not clean or _is_sensitive(clean):
            return None

        conn = self._connect()
        try:
            rows = conn.execute(
                "SELECT skill_id, trigger_text, steps_json, reply_hint, success_count, fail_count "
                "FROM distilled_skills WHERE enabled = 1 AND success_count >= ? AND success_count > fail_count",
                (int(min_success),),
            ).fetchall()
        finally:
            conn.close()

        best: dict[str, Any] | None = None
        best_score = 0.0
        for r in rows:
            trig = unicodedata.normalize("NFC", str(r["trigger_text"] or "").strip().lower())
            if not trig:
                continue
            sc = float(fuzz.token_sort_ratio(clean, trig))
            if clean == trig:
                sc = 100.0
            if sc >= min_score and sc > best_score:
                try:
                    steps = json.loads(r["steps_json"])
                except Exception:
                    continue
                if not isinstance(steps, list) or not steps:
                    continue
                if any((st.get("tool") or "") in BLOCKED_SKILL_TOOLS for st in steps):
                    continue
                best_score = sc
                best = {
                    "skill_id": str(r["skill_id"]),
                    "trigger_text": str(r["trigger_text"]),
                    "steps": steps,
                    "reply_hint": str(r["reply_hint"] or ""),
                    "score": round(sc, 1),
                }
        return best

    # ── Sleep Training (Pure NumPy MLP + Centroids + Rollback) ─────
    def sleep_train(
        self,
        force: bool = False,
        min_samples: int = 6,
        epochs: int = 160,
        lr: float = 0.09,
        l2: float = 1e-3,
    ) -> dict[str, Any]:
        with self._lock:
            self.settle_pending_rewards()
            conn = self._connect()
            try:
                recent_pos = conn.execute(
                    "SELECT text, hour, weekday, active_app, action, reward FROM experiences "
                    "WHERE is_positive = 1 AND reward > 0 ORDER BY id DESC LIMIT 250"
                ).fetchall()
                older_pos = conn.execute(
                    "SELECT text, hour, weekday, active_app, action, reward FROM experiences "
                    "WHERE is_positive = 1 AND reward > 0 ORDER BY id ASC LIMIT 250"
                ).fetchall()
                neg_rows = conn.execute(
                    "SELECT text, hour, weekday, active_app, action, reward FROM experiences "
                    "WHERE is_positive = 0 AND reward <= -10.0 ORDER BY id DESC LIMIT 120"
                ).fetchall()
                prev_val_acc = self._get_meta_float(conn, "policy_val_acc", 0.0)
                train_count = self._get_meta_int(conn, "sleep_train_count", 0)
            finally:
                conn.close()

            pos_rows = list(recent_pos) + list(older_pos[len(recent_pos):] if len(recent_pos) == 250 else [])
            if len(pos_rows) < (4 if force else int(min_samples)):
                return {
                    "trained": False,
                    "reason": "insufficient_samples",
                    "samples": len(pos_rows),
                }

            pos_samples: list[tuple[np.ndarray, np.ndarray, str, float]] = []
            for r in pos_rows:
                act = str(r["action"] or "")
                if not _is_trainable_action(act):
                    continue
                x, tvec = encode_features(
                    str(r["text"]),
                    hour=int(r["hour"]),
                    weekday=int(r["weekday"]),
                    active_app=str(r["active_app"]),
                )
                w = max(0.3, min(2.0, float(r["reward"]) / 10.0))
                pos_samples.append((x, tvec, act, w))

            actions = sorted({s[2] for s in pos_samples})
            if len(actions) < 2:
                return {
                    "trained": False,
                    "reason": "need_at_least_2_classes",
                    "samples": len(pos_samples),
                    "classes": len(actions),
                }

            act_to_idx = {a: i for i, a in enumerate(actions)}
            num_cls = len(actions)

            # Stratified holdout split when enough per-class samples exist
            by_cls: dict[int, list[int]] = {i: [] for i in range(num_cls)}
            for idx, s in enumerate(pos_samples):
                by_cls[act_to_idx[s[2]]].append(idx)

            can_split = len(pos_samples) >= 12 and all(len(v) >= 2 for v in by_cls.values())
            train_idx: list[int] = []
            val_idx: list[int] = []
            if can_split:
                for cls_i, idxs in by_cls.items():
                    n_val = max(1, len(idxs) // 5)
                    val_idx.extend(idxs[:n_val])
                    train_idx.extend(idxs[n_val:])
            else:
                train_idx = list(range(len(pos_samples)))
                val_idx = list(range(len(pos_samples)))

            X_tr = np.stack([pos_samples[i][0] for i in train_idx]).astype(np.float32)
            y_tr = np.asarray([act_to_idx[pos_samples[i][2]] for i in train_idx], dtype=np.int64)
            sw_tr = np.asarray([pos_samples[i][3] for i in train_idx], dtype=np.float32)
            sw_tr = sw_tr / float(np.mean(sw_tr))

            X_val = np.stack([pos_samples[i][0] for i in val_idx]).astype(np.float32)
            y_val = np.asarray([act_to_idx[pos_samples[i][2]] for i in val_idx], dtype=np.int64)

            neg_items: list[tuple[np.ndarray, int]] = []
            for nr in neg_rows:
                n_act = str(nr["action"] or "")
                if n_act in act_to_idx:
                    nx, _ = encode_features(
                        str(nr["text"]),
                        hour=int(nr["hour"]),
                        weekday=int(nr["weekday"]),
                        active_app=str(nr["active_app"]),
                    )
                    neg_items.append((nx, act_to_idx[n_act]))
            has_neg = bool(neg_items)
            if has_neg:
                X_neg = np.stack([it[0] for it in neg_items]).astype(np.float32)
                y_neg = np.asarray([it[1] for it in neg_items], dtype=np.int64)

            rng = np.random.default_rng(20261209 + len(pos_samples))
            W1 = (rng.normal(0.0, 0.08, size=(FEATURE_DIM, HIDDEN_DIM))).astype(np.float32)
            b1 = np.zeros(HIDDEN_DIM, dtype=np.float32)
            W2 = (rng.normal(0.0, 0.08, size=(HIDDEN_DIM, num_cls))).astype(np.float32)
            b2 = np.zeros(num_cls, dtype=np.float32)

            vW1 = np.zeros_like(W1)
            vb1 = np.zeros_like(b1)
            vW2 = np.zeros_like(W2)
            vb2 = np.zeros_like(b2)
            momentum = 0.85
            n_tr = float(len(X_tr))

            for _ in range(max(40, int(epochs))):
                z1 = X_tr @ W1 + b1
                h1 = np.maximum(0.0, z1)
                logits = h1 @ W2 + b2
                shifted = logits - np.max(logits, axis=1, keepdims=True)
                exp_l = np.exp(np.clip(shifted, -40.0, 40.0))
                probs = exp_l / np.sum(exp_l, axis=1, keepdims=True)

                d_logits = probs.copy()
                d_logits[np.arange(len(y_tr)), y_tr] -= 1.0
                d_logits *= (sw_tr[:, None] / n_tr)

                gW2 = h1.T @ d_logits + l2 * W2
                gb2 = np.sum(d_logits, axis=0)
                dh1 = d_logits @ W2.T
                dz1 = dh1 * (z1 > 0.0)
                gW1 = X_tr.T @ dz1 + l2 * W1
                gb1 = np.sum(dz1, axis=0)

                if has_neg:
                    nz1 = X_neg @ W1 + b1
                    nh1 = np.maximum(0.0, nz1)
                    nlog = nh1 @ W2 + b2
                    nsh = nlog - np.max(nlog, axis=1, keepdims=True)
                    nexp = np.exp(np.clip(nsh, -40.0, 40.0))
                    nprobs = nexp / np.sum(nexp, axis=1, keepdims=True)
                    ntarget = nprobs.copy()
                    ntarget[np.arange(len(y_neg)), y_neg] *= 0.05
                    ntarget /= np.sum(ntarget, axis=1, keepdims=True)
                    nd_log = (nprobs - ntarget) * (0.45 / float(len(X_neg)))
                    gW2 += nh1.T @ nd_log
                    gb2 += np.sum(nd_log, axis=0)
                    ndh1 = nd_log @ W2.T
                    ndz1 = ndh1 * (nz1 > 0.0)
                    gW1 += X_neg.T @ ndz1
                    gb1 += np.sum(ndz1, axis=0)

                vW1 = momentum * vW1 - lr * gW1
                vb1 = momentum * vb1 - lr * gb1
                vW2 = momentum * vW2 - lr * gW2
                vb2 = momentum * vb2 - lr * gb2
                W1 += vW1
                b1 += vb1
                W2 += vW2
                b2 += vb2

            # Evaluate validation accuracy
            vh1 = np.maximum(0.0, X_val @ W1 + b1)
            vlogits = vh1 @ W2 + b2
            vpreds = np.argmax(vlogits, axis=1)
            val_acc = float(np.mean(vpreds == y_val))

            # Rollback protection only when comparing the same class vocabulary
            if (
                self._policy is not None
                and set(self._policy["actions"]) == set(actions)
                and prev_val_acc > 0.0
                and val_acc < (prev_val_acc - 0.08)
            ):
                return {
                    "trained": False,
                    "rolled_back": True,
                    "prev_val_acc": round(prev_val_acc, 4),
                    "new_val_acc": round(val_acc, 4),
                    "classes": num_cls,
                    "samples": len(pos_samples),
                }

            # Compute normalized text centroids per class for OOD guard
            centroids = np.zeros((num_cls, TEXT_DIM), dtype=np.float32)
            for idx, s in enumerate(pos_samples):
                c_i = act_to_idx[s[2]]
                centroids[c_i] += s[1] * s[3]
            for c_i in range(num_cls):
                cn = float(np.linalg.norm(centroids[c_i]))
                if cn > 1e-8:
                    centroids[c_i] /= cn

            new_policy = {
                "W1": W1,
                "b1": b1,
                "W2": W2,
                "b2": b2,
                "centroids": centroids,
                "actions": actions,
                "val_acc": round(val_acc, 4),
            }
            self._policy = new_policy
            self._save_weights_unlocked(new_policy)

            cur_now = time.time()
            conn = self._connect()
            try:
                self._set_meta(conn, "sleep_train_count", train_count + 1)
                self._set_meta(conn, "last_sleep_train_ts", cur_now)
                self._set_meta(conn, "policy_val_acc", round(val_acc, 4))
                self._set_meta(conn, "policy_classes", num_cls)
                self._set_meta(conn, "pending_train_samples", 0)
                conn.commit()
            finally:
                conn.close()

            return {
                "trained": True,
                "rolled_back": False,
                "samples": len(pos_samples),
                "neg_samples": len(neg_items),
                "classes": num_cls,
                "val_acc": round(val_acc, 4),
                "sleep_train_count": train_count + 1,
            }

    def schedule_idle_sleep_train(self, delay_sec: float = 45.0):
        """Schedule debounced background sleep training without touching UI thread."""
        with self._lock:
            if self._sleep_timer is not None:
                try:
                    self._sleep_timer.cancel()
                except Exception:
                    pass
                self._sleep_timer = None

            def _bg():
                try:
                    self.sleep_train(force=False)
                except Exception:
                    pass

            t = threading.Timer(max(0.5, float(delay_sec)), _bg)
            t.daemon = True
            t.start()
            self._sleep_timer = t

    # ── Status & Growth Dashboard Summary ──────────────────────────
    def get_growth_summary(self, recent_limit: int = 8) -> dict[str, Any]:
        with self._lock:
            conn = self._connect()
            try:
                xp = self._get_meta_float(conn, "xp", 0.0)
                total = self._get_meta_int(conn, "total_turns", 0)
                zero_llm = self._get_meta_int(conn, "zero_llm_turns", 0)
                rl_turns = self._get_meta_int(conn, "rl_handled_turns", 0)
                llm_turns = self._get_meta_int(conn, "llm_turns", 0)
                wins = self._get_meta_int(conn, "wins", 0)
                mistakes = self._get_meta_int(conn, "mistakes", 0)
                train_count = self._get_meta_int(conn, "sleep_train_count", 0)
                val_acc = self._get_meta_float(conn, "policy_val_acc", 0.0)
                cls_cnt = self._get_meta_int(conn, "policy_classes", 0)

                skills_cnt = int(
                    conn.execute("SELECT COUNT(*) FROM distilled_skills WHERE enabled = 1").fetchone()[0]
                )
                exp_cnt = int(conn.execute("SELECT COUNT(*) FROM experiences").fetchone()[0])

                bandit_rows = conn.execute(
                    "SELECT choice_group, context_bucket, arm, q_value, pulls "
                    "FROM bandit_q WHERE context_bucket = 'global' "
                    "ORDER BY choice_group, q_value DESC"
                ).fetchall()
                recent_rows = conn.execute(
                    "SELECT ts, text, action, route, reward, feedback, used_llm "
                    "FROM experiences ORDER BY id DESC LIMIT ?",
                    (max(1, int(recent_limit)),),
                ).fetchall()
            finally:
                conn.close()

        stage = compute_stage_info(xp)
        auto_pct = round((zero_llm / total) * 100.0, 1) if total > 0 else 0.0
        rl_share_pct = round((rl_turns / total) * 100.0, 1) if total > 0 else 0.0
        bandit_prefs = [
            {
                "group": str(r["choice_group"]),
                "arm": str(r["arm"]),
                "q_value": round(float(r["q_value"]), 3),
                "pulls": int(r["pulls"] or 0),
            }
            for r in bandit_rows
        ]
        recent_events = [
            {
                "ts": float(r["ts"]),
                "text": str(r["text"]),
                "action": str(r["action"]),
                "route": str(r["route"]),
                "reward": float(r["reward"]),
                "feedback": str(r["feedback"]),
                "used_llm": bool(r["used_llm"]),
            }
            for r in recent_rows
        ]
        return {
            **stage,
            "total_turns": total,
            "zero_llm_turns": zero_llm,
            "rl_handled_turns": rl_turns,
            "llm_turns": llm_turns,
            "autonomy_rate_pct": auto_pct,
            "rl_share_pct": rl_share_pct,
            "wins": wins,
            "mistakes": mistakes,
            "sleep_train_count": train_count,
            "policy_classes": cls_cnt,
            "policy_val_acc": val_acc,
            "distilled_skills_count": skills_cnt,
            "experience_count": exp_cnt,
            "bandit_preferences": bandit_prefs,
            "recent_events": recent_events,
        }

    def format_status_report(self, lang: str = "bn") -> str:
        s = self.get_growth_summary(recent_limit=5)
        nxt = f" / {s['next_stage_xp']}" if s["next_stage_xp"] is not None else " (MAX)"
        if lang == "en":
            return (
                f"RL Brain Stage {s['stage_num']} - {s['stage_name']} | XP: {s['xp']}{nxt} ({s['stage_progress_pct']}%)\n"
                f"Autonomy: {s['autonomy_rate_pct']}% 0-LLM ({s['zero_llm_turns']}/{s['total_turns']} turns, RL handled: {s['rl_handled_turns']})\n"
                f"Wins: {s['wins']} | Mistakes: {s['mistakes']} | Policy Classes: {s['policy_classes']} | Skills: {s['distilled_skills_count']} | Sleep Runs: {s['sleep_train_count']}"
            )
        return (
            f"RL ব্রেইন লেভেল: Stage {s['stage_num']} - {s['stage_name']} | XP: {s['xp']}{nxt} ({s['stage_progress_pct']}%)\n"
            f"অটোনমি রেট: {s['autonomy_rate_pct']}% ০-LLM ({s['zero_llm_turns']}/{s['total_turns']} কাজ, RL চালিয়েছে: {s['rl_handled_turns']}টি)\n"
            f"সফল: {s['wins']} | ভুল: {s['mistakes']} | শেখা ক্লাস: {s['policy_classes']} | স্কিল: {s['distilled_skills_count']} | স্লিপ ট্রেইন: {s['sleep_train_count']} বার"
        )

    def teach_phrase(self, phrase: str, action: str, target: str = "") -> dict[str, Any]:
        """Directly teach a custom phrase -> safe action (seeds 3 settled wins + Sleep Train)."""
        clean = (phrase or "").strip()
        act_name = (action or "").strip()
        if not clean or _is_sensitive(clean):
            return {"ok": False, "reason": "invalid_or_sensitive_phrase"}
        if act_name in BLOCKED_RL_ACTIONS or not _is_trainable_action(act_name) or act_name == CHAT_NEEDS_LLM:
            return {"ok": False, "reason": "blocked_or_non_trainable_action"}

        cur_now = time.time()
        dt_now = datetime.datetime.now()
        h = dt_now.hour
        wd = dt_now.weekday()
        app = get_active_app_category() or "other"
        if app not in APP_CATEGORIES:
            app = "other"

        with self._lock:
            conn = self._connect()
            try:
                for i in range(3):
                    conn.execute(
                        "INSERT INTO experiences "
                        "(ts, text, hour, weekday, active_app, action, target, route, used_llm, "
                        "reward, settled, feedback, confidence, choice_group, choice_arm, is_positive) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?, 'taught', 0, 10.0, 1, 'taught', 1.0, '', '', 1)",
                        (cur_now - (2 - i), clean[:300], h, wd, app, act_name, (target or "")[:120]),
                    )
                    self._adjust_action_stat_unlocked(conn, act_name, success=True, reward=10.0, now=cur_now)
                self._add_xp_unlocked(conn, 10.0)
                self._set_meta(conn, "wins", self._get_meta_int(conn, "wins", 0) + 1)
                self._set_meta(conn, "pending_train_samples", self._get_meta_int(conn, "pending_train_samples", 0) + 3)
                conn.commit()
            finally:
                conn.close()

            tr = self.sleep_train(force=True)
            return {
                "ok": True,
                "phrase": clean,
                "action": act_name,
                "trained": bool(tr.get("trained")),
                "train_info": tr,
            }

    def reset_all(self) -> dict[str, Any]:
        """Wipe all RL Replay experiences, Q-values, skills, and saved MLP weights cleanly."""
        with self._lock:
            if self._sleep_timer is not None:
                try:
                    self._sleep_timer.cancel()
                except Exception:
                    pass
                self._sleep_timer = None

            conn = self._connect()
            try:
                for tbl in ("experiences", "bandit_q", "action_stats", "distilled_skills"):
                    conn.execute(f"DELETE FROM {tbl}")
                defaults = {
                    "xp": "0.0",
                    "total_turns": "0",
                    "zero_llm_turns": "0",
                    "rl_handled_turns": "0",
                    "llm_turns": "0",
                    "wins": "0",
                    "mistakes": "0",
                    "sleep_train_count": "0",
                    "last_sleep_train_ts": "0",
                    "policy_val_acc": "0.0",
                    "policy_classes": "0",
                    "pending_train_samples": "0",
                }
                for k, v in defaults.items():
                    self._set_meta(conn, k, v)
                conn.commit()
            finally:
                conn.close()

            self._policy = None
            if os.path.exists(self.weights_path):
                try:
                    os.remove(self.weights_path)
                except OSError:
                    pass
        return {"ok": True}

    def close(self):
        with self._lock:
            if self._sleep_timer is not None:
                try:
                    self._sleep_timer.cancel()
                except Exception:
                    pass
                self._sleep_timer = None


def get_rl_brain() -> RLBrain:
    global _RL_INSTANCE
    with _SINGLETON_LOCK:
        if (
            _RL_INSTANCE is None
            or os.path.abspath(_RL_INSTANCE.db_path) != os.path.abspath(RL_DB_PATH)
            or os.path.abspath(_RL_INSTANCE.weights_path) != os.path.abspath(RL_WEIGHTS_PATH)
        ):
            if _RL_INSTANCE is not None:
                _RL_INSTANCE.close()
            _RL_INSTANCE = RLBrain(db_path=RL_DB_PATH, weights_path=RL_WEIGHTS_PATH)
        return _RL_INSTANCE


def reset_rl_brain_singleton():
    global _RL_INSTANCE
    with _SINGLETON_LOCK:
        if _RL_INSTANCE is not None:
            _RL_INSTANCE.close()
            _RL_INSTANCE = None
