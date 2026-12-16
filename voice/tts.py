# -*- coding: utf-8 -*-
"""
A.L.G.O.R.A 2.0 — Thread-Safe TTS Engine
- Parses all 302+ voices from voice_engine/voices.txt (search & select any ShortName or alias)
- Independent English (default: en-US-AnaNeural) & Bangla (default: bn-IN-TanishaaNeural) voice slots
- Per-voice cooldown isolation + Bangla neural failover + Google MP3 & pyttsx3 fallback
(Zero Emojis)
"""

import asyncio
from concurrent.futures import ThreadPoolExecutor
import hashlib
import io
import json
import os
import queue
import re
import tempfile
import threading
import time

import httpx
import pygame

from config import DATA_DIR, VOICES_TXT_PATH
from core.app_settings import get_setting, set_setting
from utils.logger import log

TTS_CACHE_DIR = os.path.join(DATA_DIR, "tts_cache")
_MAX_CACHE_FILES = 80
_MAX_CACHE_CHARS = 80
_MIN_VALID_MP3_BYTES = 500
_VOICE_COOLDOWN_SEC = 25.0

DEFAULT_EN_VOICE = "en-US-AnaNeural"
DEFAULT_BN_VOICE = "bn-IN-TanishaaNeural"
_BN_FEMALE_BACKUPS = ("bn-IN-TanishaaNeural", "bn-BD-NabanitaNeural")
_BN_MALE_BACKUPS = ("bn-BD-PradeepNeural", "bn-IN-BashkarNeural")
_EN_FEMALE_BACKUPS = ("en-US-AnaNeural", "en-US-AriaNeural", "en-US-JennyNeural")
_EN_MALE_BACKUPS = ("en-US-RogerNeural", "en-US-GuyNeural", "en-GB-RyanNeural")
_BN_BACKUP_VOICES = _BN_FEMALE_BACKUPS

VOICE_PROFILES = {
    # ── Bangla ────────────────────────────────────────────────────
    "nabanita": {
        "name": "bn-BD-NabanitaNeural",
        "label": "Nabanita (BD) — Bangla Female",
        "rate": "+0%", "pitch": "+0Hz", "volume": "+0%",
        "lang": "bn", "gender": "female", "tl": "bn",
    },
    "pradeep": {
        "name": "bn-BD-PradeepNeural",
        "label": "Pradeep (BD) — Bangla Male",
        "rate": "+0%", "pitch": "+0Hz", "volume": "+0%",
        "lang": "bn", "gender": "male", "tl": "bn",
    },
    "tanishaa": {
        "name": "bn-IN-TanishaaNeural",
        "label": "Tanishaa (IN) — Bangla Bright Female (Ana-Tuned)",
        "rate": "+7%", "pitch": "+22Hz", "volume": "+0%",
        "lang": "bn", "gender": "female", "tl": "bn",
    },
    "bashkar": {
        "name": "bn-IN-BashkarNeural",
        "label": "Bashkar (IN) — Bangla Male",
        "rate": "+0%", "pitch": "+0Hz", "volume": "+0%",
        "lang": "bn", "gender": "male", "tl": "bn",
    },
    # ── English — US ──────────────────────────────────────────────
    "ana": {
        "name": "en-US-AnaNeural",
        "label": "Ana (US) — Cute / Friendly Female",
        "rate": "+0%", "pitch": "+0Hz", "volume": "+0%",
        "lang": "en", "gender": "female", "tl": "en",
    },
    "aria": {
        "name": "en-US-AriaNeural",
        "label": "Aria (US) — Confident Female",
        "rate": "+0%", "pitch": "+0Hz", "volume": "+0%",
        "lang": "en", "gender": "female", "tl": "en",
    },
    "jenny": {
        "name": "en-US-JennyNeural",
        "label": "Jenny (US) — Warm Female",
        "rate": "+0%", "pitch": "+0Hz", "volume": "+0%",
        "lang": "en", "gender": "female", "tl": "en",
    },
    "michelle": {
        "name": "en-US-MichelleNeural",
        "label": "Michelle (US) — Deep Female",
        "rate": "+0%", "pitch": "+0Hz", "volume": "+0%",
        "lang": "en", "gender": "female", "tl": "en",
    },
    "roger": {
        "name": "en-US-RogerNeural",
        "label": "Roger (US) — Professional Male",
        "rate": "+0%", "pitch": "+0Hz", "volume": "+0%",
        "lang": "en", "gender": "male", "tl": "en",
    },
    # ── English — UK & International ──────────────────────────────
    "sonia": {
        "name": "en-GB-SoniaNeural",
        "label": "Sonia (UK) — British Female",
        "rate": "+0%", "pitch": "+0Hz", "volume": "+0%",
        "lang": "en", "gender": "female", "tl": "en-GB",
    },
    "libby": {
        "name": "en-GB-LibbyNeural",
        "label": "Libby (UK) — Crisp British Female",
        "rate": "+0%", "pitch": "+0Hz", "volume": "+0%",
        "lang": "en", "gender": "female", "tl": "en-GB",
    },
    "natasha": {
        "name": "en-AU-NatashaNeural",
        "label": "Natasha (AU) — Australian Female",
        "rate": "+0%", "pitch": "+0Hz", "volume": "+0%",
        "lang": "en", "gender": "female", "tl": "en-AU",
    },
    "neerja": {
        "name": "en-IN-NeerjaNeural",
        "label": "Neerja (IN) — Indian English Female",
        "rate": "+0%", "pitch": "+0Hz", "volume": "+0%",
        "lang": "en", "gender": "female", "tl": "en-IN",
    },
}


def _prosody_for_voice(voice_id: str, fallback_profile: dict | None = None) -> tuple[str, str, str]:
    for meta in VOICE_PROFILES.values():
        if meta.get("name") == voice_id:
            return (
                str(meta.get("rate", "+0%") or "+0%"),
                str(meta.get("pitch", "+0Hz") or "+0Hz"),
                str(meta.get("volume", "+0%") or "+0%"),
            )
    if fallback_profile and fallback_profile.get("name") == voice_id:
        return (
            str(fallback_profile.get("rate", "+0%") or "+0%"),
            str(fallback_profile.get("pitch", "+0Hz") or "+0Hz"),
            str(fallback_profile.get("volume", "+0%") or "+0%"),
        )
    return ("+0%", "+0Hz", "+0%")


def _is_neutral_prosody(rate: str, pitch: str, volume: str) -> bool:
    return (
        rate in ("+0%", "0%", "")
        and pitch in ("+0Hz", "0Hz", "")
        and volume in ("+0%", "0%", "")
    )


def _cache_tag_for(voice_id: str, rate: str, pitch: str, volume: str) -> str:
    if _is_neutral_prosody(rate, pitch, volume):
        return voice_id
    return f"{voice_id}|{rate}|{pitch}|{volume}"

_CATALOG_LOCK = threading.Lock()
_CATALOG_CACHE: list[dict] | None = None
_CATALOG_MAP: dict[str, dict] = {}


def load_voice_catalog() -> list[dict]:
    """Parse voice_engine/voices.txt into structured voice dicts (cached)."""
    global _CATALOG_CACHE, _CATALOG_MAP
    with _CATALOG_LOCK:
        if _CATALOG_CACHE is not None:
            return _CATALOG_CACHE

        entries: list[dict] = []
        if os.path.exists(VOICES_TXT_PATH):
            try:
                with open(VOICES_TXT_PATH, "r", encoding="utf-8", errors="ignore") as f:
                    cur: dict = {}
                    for raw_line in f:
                        s = raw_line.strip()
                        if s.startswith("ShortName:"):
                            if cur.get("short_name"):
                                entries.append(cur)
                            sn = s.split(":", 1)[1].strip()
                            loc = "-".join(sn.split("-")[:2]) if "-" in sn else "en-US"
                            cur = {"short_name": sn, "gender": "Female", "locale": loc}
                        elif s.startswith("Gender:") and cur:
                            cur["gender"] = s.split(":", 1)[1].strip()
                        elif s.startswith("Locale:") and cur:
                            cur["locale"] = s.split(":", 1)[1].strip()
                    if cur.get("short_name"):
                        entries.append(cur)
            except Exception as e:
                log(f"[TTS] Failed reading voices.txt: {e}", "WARN")

        if not entries:
            for meta in VOICE_PROFILES.values():
                sn = meta["name"]
                loc = "-".join(sn.split("-")[:2])
                entries.append({
                    "short_name": sn,
                    "gender": meta.get("gender", "female").title(),
                    "locale": loc,
                })

        seen: set[str] = set()
        catalog: list[dict] = []
        vmap: dict[str, dict] = {}
        for item in entries:
            sn = item["short_name"]
            if sn in seen:
                continue
            seen.add(sn)
            loc = item.get("locale") or "-".join(sn.split("-")[:2])
            gender = item.get("gender") or "Female"
            lang = "bn" if loc.lower().startswith("bn-") else ("en" if loc.lower().startswith("en-") else loc.split("-")[0].lower())
            tl = "bn" if lang == "bn" else (loc if loc in ("en-GB", "en-AU", "en-IN") else ("en" if lang == "en" else lang))
            c_rate, c_pitch, c_vol = _prosody_for_voice(sn)
            rec = {
                "short_name": sn,
                "name": sn,
                "gender": gender.lower(),
                "locale": loc,
                "lang": lang,
                "tl": tl,
                "rate": c_rate,
                "pitch": c_pitch,
                "volume": c_vol,
                "label": f"{sn} — {gender} ({loc})",
            }
            catalog.append(rec)
            vmap[sn] = rec

        # Sort Bangla + English near top for snappy UX while preserving all voices
        def _sort_key(d: dict) -> tuple[int, str]:
            sn = d["short_name"]
            if sn == DEFAULT_EN_VOICE:
                return (0, sn)
            if sn == DEFAULT_BN_VOICE:
                return (1, sn)
            if d["locale"].startswith("bn-"):
                return (2, sn)
            if d["locale"].startswith("en-US"):
                return (3, sn)
            if d["locale"].startswith("en-"):
                return (4, sn)
            return (5, sn)

        catalog.sort(key=_sort_key)
        _CATALOG_CACHE = catalog
        _CATALOG_MAP = vmap
        return _CATALOG_CACHE


def _normalize_voice_id(voice_or_alias: str | None, fallback: str) -> str:
    raw = (voice_or_alias or "").strip()
    if not raw:
        return fallback
    low = raw.lower()
    if low in VOICE_PROFILES:
        return VOICE_PROFILES[low]["name"]
    load_voice_catalog()
    if raw in _CATALOG_MAP:
        return raw
    for sn in _CATALOG_MAP:
        if sn.lower() == low:
            return sn
    if "-" in raw and "Neural" in raw:
        return raw
    return fallback


def _profile_for_id(voice_id: str) -> dict:
    load_voice_catalog()
    if voice_id in _CATALOG_MAP:
        return _CATALOG_MAP[voice_id]
    loc = "-".join(voice_id.split("-")[:2]) if "-" in voice_id else "en-US"
    lang = "bn" if loc.lower().startswith("bn-") else ("en" if loc.lower().startswith("en-") else loc.split("-")[0].lower())
    return {
        "short_name": voice_id,
        "name": voice_id,
        "gender": "female",
        "locale": loc,
        "lang": lang,
        "tl": "bn" if lang == "bn" else "en",
        "label": voice_id,
    }


# Initialize persisted dual English + Bangla defaults
_init_en = _normalize_voice_id(get_setting("tts_voice_en", DEFAULT_EN_VOICE), DEFAULT_EN_VOICE)
_init_bn = _normalize_voice_id(get_setting("tts_voice_bn", DEFAULT_BN_VOICE), DEFAULT_BN_VOICE)
if _init_bn == "bn-BD-NabanitaNeural" and not os.path.exists(os.path.join(TTS_CACHE_DIR, ".user_picked_bn")):
    # Prefer TanishaaNeural when old Nabanita default was inherited implicitly
    _init_bn = DEFAULT_BN_VOICE

_en_voice_id: str = _init_en
_bn_voice_id: str = _init_bn

_legacy_saved = get_setting("tts_voice", "")
_current_voice = _legacy_saved if (_legacy_saved in VOICE_PROFILES or _legacy_saved in _CATALOG_MAP) else _en_voice_id

_is_speaking = False
_speaking_active = False
_was_interrupted = False
_tts_shutdown = False
_stop_gen = 0
_stop_event = threading.Event()
_speak_lock = threading.Lock()
_mixer_lock = threading.Lock()
_pyttsx3_lock = threading.Lock()
_active_pyttsx3_engine = None
_active_stream_lock = threading.Lock()
_active_stream_speaker = None
_speech_level_cb = None
_subtitle_cb = None
_mixer_ready = False
_voice_cooldowns: dict[str, float] = {}
_mp3_timings_lock = threading.Lock()
_mp3_timings: dict[str, list[tuple[float, float, str]]] = {}
_mp3_spoken_texts: dict[str, str] = {}
_spoken_text_tls = threading.local()
_MAX_TIMING_ENTRIES = 64


def set_speech_level_callback(cb):
    """Register (or clear with None) a real-time normalized TTS amplitude callback (0.0..1.0)."""
    global _speech_level_cb
    _speech_level_cb = cb


def set_subtitle_callback(cb):
    """Register (or clear with None) a real-time synchronized subtitle callback (text, word_index, words)."""
    global _subtitle_cb
    _subtitle_cb = cb


def _emit_subtitle(text: str, word_index: int, words: list[str]):
    cb = _subtitle_cb
    if cb is None:
        return
    try:
        cb(text, int(word_index), list(words))
    except Exception:
        pass


def _mp3_digest(mp3_bytes: bytes) -> str:
    return hashlib.sha1(mp3_bytes).hexdigest()[:20]


def _record_mp3_timings(mp3_bytes: bytes, timings: list[tuple[float, float, str]]):
    if not mp3_bytes or not timings:
        return
    key = _mp3_digest(mp3_bytes)
    with _mp3_timings_lock:
        if key in _mp3_timings:
            del _mp3_timings[key]
        elif len(_mp3_timings) >= _MAX_TIMING_ENTRIES:
            _mp3_timings.pop(next(iter(_mp3_timings)))
        _mp3_timings[key] = list(timings)


def _lookup_mp3_timings(mp3_bytes: bytes) -> list[tuple[float, float, str]]:
    if not mp3_bytes:
        return []
    key = _mp3_digest(mp3_bytes)
    with _mp3_timings_lock:
        return list(_mp3_timings.get(key, ()))


def _record_mp3_spoken_text(mp3_bytes: bytes, spoken_text: str):
    clean = (spoken_text or "").strip()
    if not mp3_bytes or not clean:
        return
    key = _mp3_digest(mp3_bytes)
    with _mp3_timings_lock:
        if key in _mp3_spoken_texts:
            del _mp3_spoken_texts[key]
        elif len(_mp3_spoken_texts) >= _MAX_TIMING_ENTRIES:
            _mp3_spoken_texts.pop(next(iter(_mp3_spoken_texts)))
        _mp3_spoken_texts[key] = clean


def _lookup_mp3_spoken_text(mp3_bytes: bytes) -> str:
    if not mp3_bytes:
        return ""
    key = _mp3_digest(mp3_bytes)
    with _mp3_timings_lock:
        return _mp3_spoken_texts.get(key, "")


def _words_cache_path(mp3_cache_path: str) -> str:
    base, _ext = os.path.splitext(mp3_cache_path)
    return f"{base}.words.json"


def _norm_align_tok(tok: str) -> str:
    return re.sub(r"[^\w\u0980-\u09FF]+", "", (tok or "").lower())


def _estimate_word_timings(words: list[str], duration_sec: float) -> list[tuple[float, float]]:
    """Proportional duration weights across words when exact WordBoundary timestamps are absent."""
    n = len(words)
    if n == 0:
        return []
    dur = max(0.35, float(duration_sec or 0.0))
    t0 = dur * 0.03
    t1 = dur * 0.96
    span = max(0.25, t1 - t0)

    weights: list[float] = []
    for w in words:
        core = len(_norm_align_tok(w)) or len(w.strip()) or 1
        wt = float(max(2, core))
        stripped = w.strip()
        if stripped.endswith((",", ";", ":", "—", "–")):
            wt += 2.0
        elif stripped.endswith((".", "।", "?", "!")):
            wt += 3.5
        weights.append(wt)

    total = sum(weights) or float(n)
    out: list[tuple[float, float]] = []
    cur = t0
    for wt in weights:
        wlen = span * (wt / total)
        out.append((cur, max(cur + 0.04, cur + wlen)))
        cur += wlen
    return out


def _align_word_timings(
    spoken_text: str,
    raw_timings: list[tuple[float, float, str]],
    duration_sec: float,
) -> tuple[list[str], list[tuple[float, float]]]:
    """Align Edge WordBoundary timestamps monotonically onto exact spoken_text display words."""
    display_words = (spoken_text or "").split()
    if not display_words and raw_timings:
        display_words = [w for _a, _b, w in raw_timings if str(w).strip()]
    if not display_words:
        return ([], [])

    if not raw_timings:
        return (display_words, _estimate_word_timings(display_words, duration_sec))

    n = len(display_words)
    raw_norms = [_norm_align_tok(w) for _a, _b, w in raw_timings]
    disp_norms = [_norm_align_tok(w) for w in display_words]

    matched: list[tuple[float, float] | None] = [None] * n
    j = 0
    for i, dtok in enumerate(disp_norms):
        if j >= len(raw_timings) or not dtok:
            continue
        for k in range(j, min(len(raw_timings), j + 4)):
            rtok = raw_norms[k]
            if not rtok:
                continue
            if dtok == rtok or (min(len(dtok), len(rtok)) >= 2 and (rtok in dtok or dtok in rtok)):
                matched[i] = (float(raw_timings[k][0]), float(raw_timings[k][1]))
                j = k + 1
                break

    if sum(1 for m in matched if m is not None) == 0:
        if len(raw_timings) == n:
            matched = [(float(a), float(b)) for a, b, _w in raw_timings]
        else:
            last_end = max(float(duration_sec or 0.0), float(raw_timings[-1][1]))
            return (display_words, _estimate_word_timings(display_words, last_end))

    end_floor = max(float(duration_sec or 0.0), float(raw_timings[-1][1])) * 0.96
    spans: list[tuple[float, float]] = [(0.0, 0.0)] * n
    i = 0
    while i < n:
        if matched[i] is not None:
            s, e = matched[i]  # type: ignore[misc]
            if i > 0:
                s = max(s, spans[i - 1][0])
            spans[i] = (s, max(s + 0.04, e))
            i += 1
            continue

        run_start = i
        while i < n and matched[i] is None:
            i += 1
        run_end = i - 1
        t_left = max(0.0, spans[run_start - 1][1]) if run_start > 0 else max(0.0, float(raw_timings[0][0]) * 0.5)
        t_right = float(matched[run_end + 1][0]) if run_end + 1 < n and matched[run_end + 1] is not None else max(t_left + 0.2, end_floor)
        t_right = max(t_left, t_right)

        sub_spans = _estimate_word_timings(display_words[run_start : run_end + 1], max(0.35, t_right - t_left))
        sub_min = sub_spans[0][0]
        sub_max = max(sub_min + 1e-6, sub_spans[-1][1])
        scale = (t_right - t_left) / (sub_max - sub_min) if t_right > t_left else 0.0
        for off_idx, (sa, sb) in enumerate(sub_spans):
            a = t_left + (sa - sub_min) * scale
            b = max(a + 0.04, t_left + (sb - sub_min) * scale)
            spans[run_start + off_idx] = (a, b)

    return (display_words, spans)


def _emit_speech_level(level: float):
    cb = _speech_level_cb
    if cb is None:
        return
    try:
        cb(max(0.0, min(1.0, float(level))))
    except Exception:
        pass


def _ensure_mixer() -> bool:
    global _mixer_ready
    if _mixer_ready and pygame.mixer.get_init():
        return True
    with _mixer_lock:
        if _mixer_ready and pygame.mixer.get_init():
            return True
        try:
            pygame.mixer.init(frequency=24000, size=-16, channels=2, buffer=512)
            _mixer_ready = True
            return True
        except Exception as e:
            log(f"[TTS] mixer init failed: {e}", "ERROR")
            return False


def get_english_voice() -> str:
    return _en_voice_id


def get_bangla_voice() -> str:
    return _bn_voice_id


def set_english_voice(voice_or_alias: str) -> str:
    global _en_voice_id, _current_voice
    vid = _normalize_voice_id(voice_or_alias, DEFAULT_EN_VOICE)
    _en_voice_id = vid
    _current_voice = vid
    _voice_cooldowns.pop(vid, None)
    set_setting("tts_voice_en", vid)
    set_setting("tts_voice", vid)
    return f"English TTS Voice set: {vid}"


def set_bangla_voice(voice_or_alias: str) -> str:
    global _bn_voice_id
    vid = _normalize_voice_id(voice_or_alias, DEFAULT_BN_VOICE)
    _bn_voice_id = vid
    _voice_cooldowns.pop(vid, None)
    set_setting("tts_voice_bn", vid)
    return f"Bangla TTS Voice set: {vid}"


def get_voice() -> str:
    return _en_voice_id or _current_voice


def set_voice(profile_or_short_name: str) -> str:
    """Set voice from either VOICE_PROFILES alias or voice_engine/voices.txt ShortName."""
    global _current_voice
    raw = (profile_or_short_name or "").strip()
    low = raw.lower()
    load_voice_catalog()

    if low in VOICE_PROFILES:
        meta = VOICE_PROFILES[low]
        _current_voice = low
        set_setting("tts_voice", low)
        if meta.get("lang") == "bn":
            return set_bangla_voice(meta["name"])
        msg = set_english_voice(meta["name"])
        _current_voice = low
        set_setting("tts_voice", low)
        return msg

    vid = _normalize_voice_id(raw, "")
    if vid and (vid in _CATALOG_MAP or "-" in vid):
        prof = _profile_for_id(vid)
        _current_voice = vid
        if prof.get("lang") == "bn":
            return set_bangla_voice(vid)
        return set_english_voice(vid)

    available = ", ".join(VOICE_PROFILES.keys())
    return f"Voice not found. Try a voice_engine ShortName (e.g. en-US-AnaNeural) or alias: {available}"


def get_voice_list() -> str:
    cat = load_voice_catalog()
    lines = [
        f"Active English: {_en_voice_id}",
        f"Active Bangla:  {_bn_voice_id}",
        f"Catalog voices: {len(cat)} (from voice_engine/voices.txt)",
        "",
        "Quick aliases:",
    ]
    for key, v in VOICE_PROFILES.items():
        marker = " [ACTIVE]" if v["name"] in (_en_voice_id, _bn_voice_id) else ""
        lines.append(f"  {key}: {v['label']} ({v['name']}){marker}")
    return "\n".join(lines)


def is_speaking() -> bool:
    return bool(_speaking_active or _is_speaking)


def is_audio_playing() -> bool:
    """Return True strictly while audio is actively playing through pygame mixer."""
    return bool(_is_speaking)


def was_interrupted() -> bool:
    return bool(_was_interrupted)


def reset_interrupt_flag():
    """Clear stale interruption state before starting a new command turn."""
    global _was_interrupted
    _was_interrupted = False
    _stop_event.clear()


def stop_speaking():
    """Interrupt any active TTS playback, pyttsx3 engine, or StreamingSpeaker queue immediately."""
    global _is_speaking, _speaking_active, _was_interrupted, _stop_gen
    _stop_gen += 1
    _was_interrupted = True
    _stop_event.set()
    with _active_stream_lock:
        active_stream = _active_stream_speaker
    if active_stream is not None:
        try:
            active_stream._abort_queue()
        except Exception:
            pass
    try:
        if pygame.mixer.get_init():
            pygame.mixer.music.stop()
    except Exception:
        pass
    with _pyttsx3_lock:
        eng = _active_pyttsx3_engine
    if eng is not None:
        try:
            eng.stop()
        except Exception:
            pass
    _is_speaking = False
    _speaking_active = False
    _emit_speech_level(0.0)


def shutdown_tts():
    """Permanently silence TTS, block new playback, and tear down pygame mixer on app exit."""
    global _tts_shutdown, _mixer_ready, _speech_level_cb, _subtitle_cb
    _tts_shutdown = True
    _speech_level_cb = None
    _subtitle_cb = None
    stop_speaking()
    with _mixer_lock:
        try:
            if pygame.mixer.get_init():
                pygame.mixer.music.stop()
                pygame.mixer.music.unload()
                pygame.mixer.quit()
        except Exception:
            pass
        _mixer_ready = False


def reset_tts_shutdown():
    """Re-enable TTS playback cleanly (intended for automated tests after shutdown_tts)."""
    global _tts_shutdown
    _tts_shutdown = False
    _stop_event.clear()


def _has_bangla(text: str) -> bool:
    return any("\u0980" <= c <= "\u09FF" for c in (text or ""))


def _resolve_profile(text: str, active_key: str | None = None, explicit_override: bool = False) -> dict:
    """Pick exact explicit override if requested, else route Bangla text -> _bn_voice_id, English -> _en_voice_id."""
    if explicit_override and active_key:
        vid = _normalize_voice_id(active_key, _en_voice_id)
        return _profile_for_id(vid)

    if _has_bangla(text):
        return _profile_for_id(_bn_voice_id or DEFAULT_BN_VOICE)

    if active_key:
        vid = _normalize_voice_id(active_key, "")
        if vid:
            prof = _profile_for_id(vid)
            if prof.get("lang") != "bn":
                return prof
    return _profile_for_id(_en_voice_id or DEFAULT_EN_VOICE)


def _split_sentences(text: str) -> list[str]:
    cleaned = re.sub(r"\s+", " ", text).strip()
    if len(cleaned) <= 100:
        return [cleaned]
    parts = [p.strip() for p in re.split(r"(?<=[।.!?])\s+", cleaned) if p.strip()]
    return parts or [cleaned]


def _chunk_text_for_google(text: str, max_len: int = 175) -> list[str]:
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) <= max_len:
        return [text] if text else []
    chunks: list[str] = []
    cur = ""
    for word in text.split(" "):
        if len(word) > max_len:
            if cur:
                chunks.append(cur)
                cur = ""
            for i in range(0, len(word), max_len):
                chunks.append(word[i:i + max_len])
        elif not cur:
            cur = word
        elif len(cur) + 1 + len(word) <= max_len:
            cur = f"{cur} {word}"
        else:
            chunks.append(cur)
            cur = word
    if cur:
        chunks.append(cur)
    return chunks


def _cache_path(voice_tag: str, text: str) -> str:
    digest = hashlib.sha1(f"{voice_tag}|{text}".encode("utf-8")).hexdigest()[:20]
    return os.path.join(TTS_CACHE_DIR, f"{digest}.mp3")


def _prune_cache():
    try:
        if not os.path.isdir(TTS_CACHE_DIR):
            return
        files = []
        for f in os.listdir(TTS_CACHE_DIR):
            if not f.endswith(".mp3"):
                continue
            full = os.path.join(TTS_CACHE_DIR, f)
            try:
                if os.path.getsize(full) < _MIN_VALID_MP3_BYTES:
                    os.remove(full)
                    wcp = _words_cache_path(full)
                    if os.path.exists(wcp):
                        os.remove(wcp)
                else:
                    files.append(full)
            except Exception:
                pass
        if len(files) <= _MAX_CACHE_FILES:
            return
        files.sort(key=lambda p: os.path.getmtime(p))
        for old in files[: len(files) - _MAX_CACHE_FILES]:
            try:
                os.remove(old)
                wcp = _words_cache_path(old)
                if os.path.exists(wcp):
                    os.remove(wcp)
            except Exception:
                pass
    except Exception:
        pass


async def _generate_audio(text: str, voice: str, rate: str = "+0%", pitch: str = "+0Hz", volume: str = "+0%") -> bytes:
    import edge_tts

    neutral = (
        rate in ("+0%", "0%", "")
        and pitch in ("+0Hz", "0Hz", "")
        and volume in ("+0%", "0%", "")
    )
    # Use clean default Communicate(text, voice) when prosody is neutral so strict voices never reject params
    try:
        if neutral:
            communicate = edge_tts.Communicate(text=text, voice=voice, boundary="WordBoundary")
        else:
            communicate = edge_tts.Communicate(
                text=text,
                voice=voice,
                rate=rate,
                pitch=pitch,
                volume=volume,
                boundary="WordBoundary",
            )
    except TypeError:
        if neutral:
            communicate = edge_tts.Communicate(text=text, voice=voice)
        else:
            communicate = edge_tts.Communicate(
                text=text,
                voice=voice,
                rate=rate,
                pitch=pitch,
                volume=volume,
            )

    buf = io.BytesIO()
    timings: list[tuple[float, float, str]] = []
    async for chunk in communicate.stream():
        ctype = chunk.get("type")
        if ctype == "audio":
            buf.write(chunk["data"])
        elif ctype == "WordBoundary":
            wtxt = str(chunk.get("text", "") or "").strip()
            if wtxt:
                off = float(chunk.get("offset", 0) or 0) / 10_000_000.0
                dur = float(chunk.get("duration", 0) or 0) / 10_000_000.0
                timings.append((off, max(off + 0.04, off + dur), wtxt))
    data = buf.getvalue()
    if timings and len(data) >= _MIN_VALID_MP3_BYTES:
        _record_mp3_timings(data, timings)
    return data


def _generate_google_tts(text: str, profile: dict) -> bytes:
    """Tier 2 MP3 TTS via Google Translate endpoint (supports Bangla & English cleanly)."""
    tl = "bn" if _has_bangla(text) or profile.get("lang") == "bn" else profile.get("tl", "en")
    out = io.BytesIO()
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
    for chunk in _chunk_text_for_google(text, max_len=175):
        resp = httpx.get(
            "https://translate.google.com/translate_tts",
            params={"ie": "UTF-8", "tl": tl, "client": "tw-ob", "q": chunk},
            headers=headers,
            timeout=8.0,
        )
        if resp.status_code != 200 or len(resp.content) < _MIN_VALID_MP3_BYTES:
            raise RuntimeError(f"Google TTS HTTP {resp.status_code} ({len(resp.content)}B)")
        out.write(resp.content)
    return out.getvalue()


def _read_cached_mp3(cp: str) -> bytes | None:
    if not os.path.exists(cp):
        return None
    try:
        with open(cp, "rb") as f:
            data = f.read()
        if len(data) >= _MIN_VALID_MP3_BYTES:
            wcp = _words_cache_path(cp)
            if os.path.exists(wcp):
                try:
                    with open(wcp, "r", encoding="utf-8") as wf:
                        rows = json.load(wf)
                    if isinstance(rows, list) and rows:
                        _record_mp3_timings(
                            data,
                            [
                                (float(r[0]), float(r[1]), str(r[2]))
                                for r in rows
                                if isinstance(r, (list, tuple)) and len(r) >= 3
                            ],
                        )
                except Exception:
                    pass
            return data
        os.remove(cp)
    except Exception:
        pass
    return None


def _get_or_generate_mp3(text: str, profile: dict) -> bytes:
    voice_id = profile["name"]
    is_bn = _has_bangla(text) or profile.get("lang") == "bn"
    tl = "bn" if is_bn else profile.get("tl", "en")
    gender = str(profile.get("gender", "female") or "female").strip().lower()
    use_cache = len(text) <= _MAX_CACHE_CHARS
    now = time.monotonic()

    # Strict gender-locked Tier 1 Edge candidates (never cross female <-> male)
    candidates = [voice_id]
    if is_bn:
        pool_voices = _BN_MALE_BACKUPS if gender == "male" else _BN_FEMALE_BACKUPS
    elif profile.get("lang") == "en":
        pool_voices = _EN_MALE_BACKUPS if gender == "male" else _EN_FEMALE_BACKUPS
    else:
        pool_voices = ()
    for bk in pool_voices:
        if bk not in candidates:
            candidates.append(bk)

    cand_specs = [
        (cand, *_prosody_for_voice(cand, profile))
        for cand in candidates
    ]
    cand_tags = [
        _cache_tag_for(cand, c_rate, c_pitch, c_vol)
        for cand, c_rate, c_pitch, c_vol in cand_specs
    ]

    # Primary-first cache lookup: never let a stale backup cache override a healthy primary voice
    if use_cache and cand_tags:
        hit = _read_cached_mp3(_cache_path(cand_tags[0], text))
        if hit is not None:
            return hit
        primary_on_cooldown = now < _voice_cooldowns.get(voice_id, 0.0)
        if primary_on_cooldown:
            for tag in cand_tags[1:]:
                hit = _read_cached_mp3(_cache_path(tag, text))
                if hit is not None:
                    return hit
            if all(now < _voice_cooldowns.get(c, 0.0) for c in candidates):
                hit = _read_cached_mp3(_cache_path(f"gtts:{tl}", text))
                if hit is not None:
                    return hit

    mp3_bytes = b""
    used_tag = cand_tags[0] if cand_tags else voice_id
    now = time.monotonic()

    # Tier 1: Edge Neural TTS with per-voice cooldown (strictly gender-locked)
    for (cand, c_rate, c_pitch, c_vol), c_tag in zip(cand_specs, cand_tags):
        if now < _voice_cooldowns.get(cand, 0.0):
            continue
        try:
            mp3_bytes = asyncio.run(
                _generate_audio(
                    text=text,
                    voice=cand,
                    rate=c_rate,
                    pitch=c_pitch,
                    volume=c_vol,
                )
            )
            if len(mp3_bytes) >= _MIN_VALID_MP3_BYTES:
                used_tag = c_tag
                break
            raise RuntimeError("Empty audio from edge-tts")
        except Exception as e:
            if not _is_neutral_prosody(c_rate, c_pitch, c_vol):
                try:
                    mp3_bytes = asyncio.run(_generate_audio(text=text, voice=cand))
                    if len(mp3_bytes) >= _MIN_VALID_MP3_BYTES:
                        used_tag = cand
                        break
                except Exception:
                    mp3_bytes = b""
            elif cand == voice_id and not _stop_event.is_set():
                try:
                    time.sleep(0.1)
                    mp3_bytes = asyncio.run(_generate_audio(text=text, voice=cand))
                    if len(mp3_bytes) >= _MIN_VALID_MP3_BYTES:
                        used_tag = c_tag
                        break
                except Exception:
                    mp3_bytes = b""
            _voice_cooldowns[cand] = time.monotonic() + _VOICE_COOLDOWN_SEC
            log(f"[TTS] Edge voice {cand} unavailable ({e}); trying next fallback", "DEBUG")
            mp3_bytes = b""

    # Tier 2: Google TTS MP3 failover (reliable Bangla & English audio even if Microsoft rejects WS)
    if len(mp3_bytes) < _MIN_VALID_MP3_BYTES:
        mp3_bytes = _generate_google_tts(text, profile)
        used_tag = f"gtts:{tl}"

    if use_cache and len(mp3_bytes) >= _MIN_VALID_MP3_BYTES:
        try:
            os.makedirs(TTS_CACHE_DIR, exist_ok=True)
            cp = _cache_path(used_tag, text)
            with open(cp, "wb") as f:
                f.write(mp3_bytes)
            timings = _lookup_mp3_timings(mp3_bytes)
            if timings:
                wcp = _words_cache_path(cp)
                with open(wcp, "w", encoding="utf-8") as wf:
                    json.dump([[round(a, 4), round(b, 4), w] for a, b, w in timings], wf, ensure_ascii=False)
            _prune_cache()
        except Exception:
            pass

    return mp3_bytes


def _extract_mp3_envelope(mp3_bytes: bytes, fps: int = 30) -> list[float]:
    """Extract a normalized 30-FPS RMS amplitude envelope from MP3 audio bytes."""
    if not mp3_bytes or len(mp3_bytes) < _MIN_VALID_MP3_BYTES:
        return []
    if not _ensure_mixer():
        return []
    try:
        import numpy as np

        snd = pygame.mixer.Sound(file=io.BytesIO(mp3_bytes))
        dur = max(0.05, float(snd.get_length()))
        pcm = np.frombuffer(snd.get_raw(), dtype=np.int16).astype(np.float32)
        if pcm.size == 0:
            return []
        n_frames = max(1, int(round(dur * fps)))
        step = max(1, int(pcm.size // n_frames))
        trimmed = pcm[: (pcm.size // step) * step]
        if trimmed.size == 0:
            return []
        blocks = trimmed.reshape(-1, step)
        rms = np.sqrt(np.mean(blocks * blocks, axis=1))
        if rms.size == 0:
            return []
        ref = max(float(np.percentile(rms, 92)), 1.0)
        return [round(min(1.0, max(0.0, (float(v) / ref) ** 0.80)), 3) for v in rms]
    except Exception:
        return []


def _play_mp3_bytes(mp3_bytes: bytes, spoken_text: str = ""):
    global _is_speaking
    tls_text = getattr(_spoken_text_tls, "value", "")
    if tls_text:
        _spoken_text_tls.value = ""
    if not spoken_text:
        spoken_text = tls_text or _lookup_mp3_spoken_text(mp3_bytes)
    if not mp3_bytes or len(mp3_bytes) < _MIN_VALID_MP3_BYTES or _stop_event.is_set() or _tts_shutdown:
        return
    if not _ensure_mixer():
        return

    env = _extract_mp3_envelope(mp3_bytes, fps=30) if _speech_level_cb is not None else []
    words: list[str] = []
    spans: list[tuple[float, float]] = []
    last_word_idx = -1
    if _subtitle_cb is not None:
        raw_timings = _lookup_mp3_timings(mp3_bytes)
        audio_dur = 0.0
        if raw_timings:
            audio_dur = float(raw_timings[-1][1]) + 0.1
        if audio_dur <= 0.0:
            try:
                audio_dur = max(0.05, float(pygame.mixer.Sound(file=io.BytesIO(mp3_bytes)).get_length()))
            except Exception:
                audio_dur = 0.0
        if audio_dur <= 0.0:
            audio_dur = max(0.4, len((spoken_text or "").split()) * 0.34)
        words, spans = _align_word_timings(spoken_text, raw_timings, audio_dur)

    tmp_path = None
    try:
        _is_speaking = True
        try:
            pygame.mixer.music.load(io.BytesIO(mp3_bytes), "mp3")
        except Exception:
            tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".mp3")
            tmp.write(mp3_bytes)
            tmp.close()
            tmp_path = tmp.name
            pygame.mixer.music.load(tmp_path)

        pygame.mixer.music.play()
        if words and _subtitle_cb is not None:
            last_word_idx = 0
            _emit_subtitle(spoken_text or " ".join(words), 0, words)

        t_start = time.monotonic()
        while pygame.mixer.music.get_busy():
            if _stop_event.is_set() or _tts_shutdown:
                pygame.mixer.music.stop()
                break
            pos_ms = -1.0
            if env or words:
                pos_ms = float(pygame.mixer.music.get_pos())
                if pos_ms < 0:
                    pos_ms = (time.monotonic() - t_start) * 1000.0
            if env:
                idx = min(len(env) - 1, max(0, int(pos_ms * 30.0 / 1000.0)))
                _emit_speech_level(env[idx])
            if words and _subtitle_cb is not None and spans:
                pos_sec = pos_ms / 1000.0
                w_idx = last_word_idx if last_word_idx >= 0 else 0
                while w_idx + 1 < len(spans) and spans[w_idx + 1][0] <= pos_sec + 0.035:
                    w_idx += 1
                if w_idx != last_word_idx:
                    last_word_idx = w_idx
                    _emit_subtitle(spoken_text or " ".join(words), w_idx, words)
            time.sleep(0.03)

        try:
            pygame.mixer.music.unload()
        except Exception:
            pass
    finally:
        _is_speaking = False
        _emit_speech_level(0.0)
        if tmp_path:
            try:
                os.remove(tmp_path)
            except Exception:
                pass


def _sanitize_for_speech(text: str) -> str:
    """Clean URLs, slashes, pipes, brackets, and visual markup so TTS speaks naturally."""
    if not text:
        return ""
    s = text.strip()

    # Keep markdown link labels, discard raw URLs so TTS never spells https://... part by part
    s = re.sub(r"\[([^\]]+)\]\((?:https?://|www\.)[^)]+\)", r"\1", s)
    s = re.sub(r"https?://[^\s)\]>\"']+", " ", s, flags=re.IGNORECASE)
    s = re.sub(r"\bwww\.[^\s)\]>\"']+", " ", s, flags=re.IGNORECASE)

    # Numeric ratios (e.g. "12.2/15.7" -> "12.2 out of 15.7")
    s = re.sub(r"(\d+(?:\.\d+)?)\s*/\s*(\d+(?:\.\d+)?)", r"\1 out of \2", s)

    # Natural word-slash phrases before general word/word -> comma separation
    for pat, rep in (
        (r"\bopen\s*/\s*close\b", "open and close"),
        (r"\bplay\s*/\s*pause\b", "play or pause"),
        (r"\bon\s*/\s*off\b", "on or off"),
        (r"\byes\s*/\s*no\b", "yes or no"),
        (r"\bbangla\s*/\s*english\b", "Bangla or English"),
    ):
        s = re.sub(pat, rep, s, flags=re.IGNORECASE)

    s = re.sub(r"(?<=[\w\u0980-\u09FF])\s*/\s*(?=[\w\u0980-\u09FF])", ", ", s)
    s = s.replace("/", " ")

    # Visual formatting delimiters -> natural speech pauses
    s = re.sub(r"\s*(?:\||•|○|→|—|–|={2,})\s*", ", ", s)
    s = re.sub(r"\[(?:OK|FAIL|STEP\s*\d+|TTS|WARN|INFO|DEBUG|ERROR|MIC[^\]]*)\]", " ", s, flags=re.IGNORECASE)
    # Strip Ollama model tags/quantization suffixes so TTS never spells them out
    s = re.sub(r":(?:latest|\d+(?:\.\d+)?b(?:-[a-z0-9_.-]+)?)\b", "", s, flags=re.IGNORECASE)
    s = re.sub(r"\b(?:q4_k_m|q8_0|instruct-2507)\b", "", s, flags=re.IGNORECASE)
    s = re.sub(r"[*_`~#\"]+", "", s)
    s = re.sub(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]", "", s)

    # Clean punctuation runs left behind by stripped URLs or symbols
    s = re.sub(r"\s*,\s*(?:,\s*)+", ", ", s)
    s = re.sub(r"\s+([।?!.,])", r"\1", s)
    s = re.sub(r":\s*$", "", s)
    s = re.sub(r"\s{2,}", " ", s)
    return s.strip(" ,;:")


def speak(text: str, profile_override: str | None = None):
    """Thread-safe 3-Tier TTS with dual English/Bangla voices and Edge/Google/pyttsx3 failover."""
    global _is_speaking, _speaking_active, _was_interrupted
    if _tts_shutdown or not text or not text.strip():
        return
    clean = text.strip()
    print(f"[TTS] Algora: {clean}")
    spoken = _sanitize_for_speech(clean)
    if not spoken:
        return

    with _speak_lock:
        if _tts_shutdown:
            return
        _speaking_active = True
        _was_interrupted = False
        _stop_event.clear()
        explicit = bool(profile_override)
        sentences = _split_sentences(spoken)

        try:
            if len(sentences) == 1:
                if _stop_event.is_set():
                    return
                prof = _resolve_profile(sentences[0], profile_override, explicit_override=explicit)
                mp3 = _get_or_generate_mp3(sentences[0], prof)
                if not _stop_event.is_set():
                    _record_mp3_spoken_text(mp3, sentences[0])
                    _spoken_text_tls.value = sentences[0]
                    try:
                        _play_mp3_bytes(mp3)
                    finally:
                        _spoken_text_tls.value = ""
                return

            pool = ThreadPoolExecutor(max_workers=1)
            try:
                prof0 = _resolve_profile(sentences[0], profile_override, explicit_override=explicit)
                cur_future = pool.submit(_get_or_generate_mp3, sentences[0], prof0)
                for idx in range(len(sentences)):
                    if _stop_event.is_set():
                        break
                    mp3 = _await_future_or_stop(cur_future, None)
                    if mp3 is None or _stop_event.is_set():
                        break
                    if idx + 1 < len(sentences) and not _stop_event.is_set():
                        profn = _resolve_profile(sentences[idx + 1], profile_override, explicit_override=explicit)
                        cur_future = pool.submit(_get_or_generate_mp3, sentences[idx + 1], profn)
                    if not _stop_event.is_set():
                        _record_mp3_spoken_text(mp3, sentences[idx])
                        _spoken_text_tls.value = sentences[idx]
                        try:
                            _play_mp3_bytes(mp3)
                        finally:
                            _spoken_text_tls.value = ""
            finally:
                pool.shutdown(wait=False, cancel_futures=True)
        except Exception as e:
            _is_speaking = False
            if not _stop_event.is_set():
                log(f"[TTS] Online TTS failed ({e}); using offline pyttsx3", "WARN")
                fb_prof = _resolve_profile(spoken, profile_override, explicit_override=explicit)
                _speak_pyttsx3(spoken, gender=str(fb_prof.get("gender", "female") or "female"))
        finally:
            _speaking_active = False
            _is_speaking = False


def preview_voice(voice_or_alias: str):
    """Play a short live sample using any ShortName from voice_engine/voices.txt or alias."""
    if _tts_shutdown:
        return
    vid = _normalize_voice_id(voice_or_alias, _en_voice_id)
    prof = _profile_for_id(vid)
    short_label = vid.split("-")[-1].replace("Neural", "")
    from core.app_settings import get_honorific
    hon_bn = get_honorific("bn")
    hon_en = get_honorific("en")
    sample = (
        f"হ্যালো, {hon_bn}, আমি আলগোরা। আপনার বাংলা ভয়েস এখন প্রস্তুত।"
        if prof.get("lang") == "bn"
        else f"Hello {hon_en}, I am Algora speaking with {short_label}."
    )
    speak(sample, profile_override=vid)


def _await_future_or_stop(fut, cancelled_fn) -> bytes | None:
    """Wait briefly in 20ms slices for an MP3 synthesis future, returning None if interrupted."""
    while not fut.done():
        if _stop_event.is_set() or (cancelled_fn is not None and cancelled_fn()):
            return None
        time.sleep(0.02)
    if _stop_event.is_set() or (cancelled_fn is not None and cancelled_fn()):
        return None
    return fut.result()


_CLOSERS = ('"', "'", ")", "]", "\u201d", "\u2019")


def _pop_ready_sentences(buf: str, min_chars: int = 22) -> tuple[list[str], str]:
    """Extract complete spoken sentences from a streaming buffer without breaking decimals, quotes, or URLs."""
    ready: list[str] = []
    pos = 0
    cand_start = 0
    n = len(buf)

    while pos < n:
        ch = buf[pos]
        split_end = -1
        next_start = pos + 1
        is_newline = False

        if ch == "\n":
            j = pos + 1
            while j < n and buf[j] == "\n":
                j += 1
            split_end = pos
            next_start = j
            is_newline = True
        elif ch in ("।", "!", "?", "."):
            prev_ch = buf[pos - 1] if pos > 0 else ""
            if not (ch == "." and prev_ch.isdigit()):
                k = pos + 1
                while k < n and buf[k] in _CLOSERS + (ch,):
                    k += 1
                if k < n and buf[k].isspace():
                    token = buf[cand_start : pos + 1].rsplit(None, 1)[-1].lower()
                    if not any(u in token for u in ("http://", "https://", "www.")):
                        while k < n and buf[k].isspace() and buf[k] != "\n":
                            k += 1
                        split_end = pos + 1
                        # Include adjacent closing quote/punct in the spoken sentence
                        while split_end < n and buf[split_end] in _CLOSERS:
                            split_end += 1
                        next_start = k

        if split_end >= 0:
            candidate = buf[cand_start:split_end].strip()
            min_len = 10 if is_newline else min_chars
            if len(candidate) >= min_len:
                ready.append(candidate)
                cand_start = next_start
                pos = next_start
                continue
            elif is_newline and not candidate:
                cand_start = next_start
                pos = next_start
                continue
        pos += 1

    return ready, buf[cand_start:]


class StreamingSpeaker:
    """Sentence-level TTS consumer that speaks completed sentences while LLM output streams."""

    def __init__(self, on_sentence_start=None, on_first_audio=None, profile_override: str | None = None):
        self._on_sentence_start = on_sentence_start
        self._on_first_audio = on_first_audio
        self._profile_override = profile_override
        self._buf = ""
        self._buf_lock = threading.Lock()
        self._q: queue.Queue[str | None] = queue.Queue()
        self._init_gen = _stop_gen
        self._cancelled = False
        self._has_activity = False
        self._worker_started = False
        self._worker_thread: threading.Thread | None = None
        self._first_audio_fired = False
        self._first_finish = True

    def _ensure_worker_started(self):
        if self._worker_started:
            return
        self._worker_started = True
        self._worker_thread = threading.Thread(target=self._worker, daemon=True)
        self._worker_thread.start()

    def _enqueue_sentence(self, text: str):
        cleaned = _sanitize_for_speech(text)
        if not cleaned or self._cancelled or _tts_shutdown or (_stop_gen != self._init_gen):
            return
        self._has_activity = True
        self._ensure_worker_started()
        self._q.put(cleaned)

    def _abort_queue(self):
        self._cancelled = True
        with self._buf_lock:
            self._buf = ""
        while True:
            try:
                self._q.get_nowait()
            except queue.Empty:
                break
        if self._worker_started:
            self._q.put(None)

    def feed(self, delta: str):
        """Append streamed LLM text and enqueue any newly completed sentences immediately."""
        if not delta or self._cancelled or _tts_shutdown or (_stop_gen != self._init_gen):
            return
        with self._buf_lock:
            self._buf += delta
            sentences, rem = _pop_ready_sentences(self._buf)
            self._buf = rem
        for s in sentences:
            if self._cancelled or _tts_shutdown or (_stop_gen != self._init_gen):
                break
            self._enqueue_sentence(s)

    def _fetch_next_non_blocking(self):
        try:
            nxt = self._q.get_nowait()
        except queue.Empty:
            return None, False
        if nxt is None:
            return None, True
        return nxt, False

    def _worker(self):
        global _is_speaking, _speaking_active, _was_interrupted, _active_stream_speaker
        explicit = bool(self._profile_override)

        with _speak_lock:
            if self._cancelled or _tts_shutdown or (_stop_gen != self._init_gen):
                return
            with _active_stream_lock:
                _active_stream_speaker = self
            _speaking_active = True
            _was_interrupted = False
            _stop_event.clear()

            pool = ThreadPoolExecutor(max_workers=1)
            prefetched_text = None
            prefetched_fut = None
            saw_sentinel = False

            try:
                while not self._cancelled and not _tts_shutdown and not _stop_event.is_set():
                    if prefetched_fut is not None:
                        cur_text, cur_fut = prefetched_text, prefetched_fut
                        prefetched_text, prefetched_fut = None, None
                    else:
                        if saw_sentinel:
                            break
                        cur_text = None
                        while not self._cancelled and not _tts_shutdown and not _stop_event.is_set():
                            try:
                                cur_text = self._q.get(timeout=0.08)
                                break
                            except queue.Empty:
                                continue
                        if cur_text is None or self._cancelled or _stop_event.is_set():
                            break
                        prof = _resolve_profile(cur_text, self._profile_override, explicit_override=explicit)
                        cur_fut = pool.submit(_get_or_generate_mp3, cur_text, prof)

                    try:
                        mp3 = _await_future_or_stop(cur_fut, lambda: self._cancelled)
                    except Exception as e:
                        log(f"[TTS] stream synth failed ({e}); using offline pyttsx3", "WARN")
                        if not self._cancelled and not _stop_event.is_set():
                            fb_prof = _resolve_profile(cur_text, self._profile_override, explicit_override=explicit)
                            _speak_pyttsx3(cur_text, gender=str(fb_prof.get("gender", "female") or "female"))
                        continue

                    if mp3 is None or self._cancelled or _stop_event.is_set():
                        break

                    if not saw_sentinel and prefetched_fut is None:
                        nxt, got_end = self._fetch_next_non_blocking()
                        if got_end:
                            saw_sentinel = True
                        elif nxt and not self._cancelled and not _stop_event.is_set():
                            profn = _resolve_profile(nxt, self._profile_override, explicit_override=explicit)
                            prefetched_text = nxt
                            prefetched_fut = pool.submit(_get_or_generate_mp3, nxt, profn)

                    if self._on_sentence_start is not None:
                        try:
                            self._on_sentence_start(cur_text)
                        except Exception:
                            pass
                    if not self._first_audio_fired:
                        self._first_audio_fired = True
                        if self._on_first_audio is not None:
                            try:
                                self._on_first_audio(cur_text)
                            except Exception:
                                pass

                    _record_mp3_spoken_text(mp3, cur_text)
                    _spoken_text_tls.value = cur_text
                    try:
                        _play_mp3_bytes(mp3)
                    finally:
                        _spoken_text_tls.value = ""
            finally:
                pool.shutdown(wait=False, cancel_futures=True)
                with _active_stream_lock:
                    if _active_stream_speaker is self:
                        _active_stream_speaker = None
                _speaking_active = False
                _is_speaking = False

    def finish(self, wait: bool = True):
        """Flush any trailing text fragment and optionally wait until queued speech ends."""
        with self._buf_lock:
            tail = self._buf.strip()
            self._buf = ""
        if tail and not self._cancelled and not _tts_shutdown and (_stop_gen == self._init_gen):
            self._enqueue_sentence(tail)
        if self._worker_started:
            if self._first_finish:
                self._first_finish = False
                self._q.put(None)
            if wait and self._worker_thread is not None:
                self._worker_thread.join()

    def cancel(self):
        """Stop playback and drop any queued or buffered sentences immediately."""
        self._abort_queue()
        stop_speaking()

    def has_activity(self) -> bool:
        return self._has_activity

    def was_cancelled(self) -> bool:
        return bool(self._cancelled or _was_interrupted)


def _speak_pyttsx3(text: str, gender: str = "female"):
    global _is_speaking, _active_pyttsx3_engine
    if _tts_shutdown:
        return
    if _has_bangla(text):
        log("[TTS] Offline pyttsx3 lacks Bangla voice; skipping Bangla synthesis while offline.", "WARN")
    try:
        import pyttsx3

        _is_speaking = True
        engine = pyttsx3.init()
        want_male = str(gender or "female").strip().lower() == "male"
        female_tokens = ("zira", "hazel", "eva", "susan", "female", "woman")
        male_tokens = ("david", "mark", "george", "richard", "male")
        targets = male_tokens if want_male else female_tokens
        try:
            voices = engine.getProperty("voices") or []
            for v in voices:
                blob = f"{getattr(v, 'name', '')} {getattr(v, 'id', '')} {getattr(v, 'gender', '')}".lower()
                if any(tok in blob for tok in targets):
                    engine.setProperty("voice", v.id)
                    break
        except Exception:
            pass
        engine.setProperty("rate", 175)
        engine.setProperty("volume", 1.0)
        with _pyttsx3_lock:
            _active_pyttsx3_engine = engine
        if not _tts_shutdown:
            engine.say(text)
            engine.runAndWait()
    except Exception as e:
        log(f"[pyttsx3 Error] {e}", "ERROR")
    finally:
        with _pyttsx3_lock:
            _active_pyttsx3_engine = None
        _is_speaking = False
