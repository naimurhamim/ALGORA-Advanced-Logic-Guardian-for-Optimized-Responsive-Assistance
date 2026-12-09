# -*- coding: utf-8 -*-
"""
A.L.G.O.R.A — Speech-to-Text Engine
Real-time PyAudio RMS level telemetry + Adaptive ambient floor + Parallel Dual-STT + Optional Groq Whisper (Zero Emojis).
"""

from collections import deque
from concurrent.futures import ThreadPoolExecutor
import io
import re
import threading
import time
import unicodedata

import httpx
import numpy as np
from rapidfuzz import fuzz
import speech_recognition as sr

from config import STT_PHRASE_LIMIT
from core.app_settings import get_setting, set_setting
from core.env_manager import get_env_list
from utils.logger import log

_recognizer = sr.Recognizer()
_recognizer.pause_threshold = 1.5
_recognizer.energy_threshold = 150
_recognizer.dynamic_energy_threshold = False
_recognizer.dynamic_energy_adjustment_damping = 0.15
_recognizer.dynamic_energy_ratio = 1.5

# Load persisted mic & language settings on import
_mic_device_index = get_setting("mic_device_index", None)
_mic_device_name = get_setting("mic_device_name", "System Default")
_stt_language = get_setting("stt_language", "auto")
if _stt_language not in ("auto", "bn", "en"):
    _stt_language = "auto"

_stt_alt_lock = threading.Lock()
_last_stt_alternatives: list[str] = []
_last_stt_ts: float = 0.0


def _set_recent_stt_alternatives(alts: list[str]):
    global _last_stt_alternatives, _last_stt_ts
    cleaned = [a.strip() for a in (alts or []) if a and a.strip()][:5]
    with _stt_alt_lock:
        _last_stt_alternatives = cleaned
        _last_stt_ts = time.monotonic() if cleaned else 0.0


def get_recent_stt_alternatives(max_age_sec: float = 12.0, consume: bool = False) -> list[str]:
    global _last_stt_alternatives, _last_stt_ts
    now = time.monotonic()
    with _stt_alt_lock:
        if not _last_stt_alternatives or (now - _last_stt_ts) > max_age_sec:
            if consume:
                _last_stt_alternatives = []
                _last_stt_ts = 0.0
            return []
        out = list(_last_stt_alternatives)
        if consume:
            _last_stt_alternatives = []
            _last_stt_ts = 0.0
        return out


def clear_recent_stt_alternatives():
    global _last_stt_alternatives, _last_stt_ts
    with _stt_alt_lock:
        _last_stt_alternatives = []
        _last_stt_ts = 0.0

_BAD_DEVICE_SUBSTRINGS = (
    "pc speaker", "stereo mix", "sound mapper", "loopback", "what u hear",
)
_BAD_HOST_APIS = ("wdm-ks",)


def get_mic_device() -> int | None:
    return _mic_device_index


def get_mic_device_name() -> str:
    return _mic_device_name or "System Default"


def get_mic_list() -> list[tuple[int, str]]:
    """Return clean [(index, 'Name [HostAPI]'), ...] filtering out broken WDM-KS/virtual loopback devices."""
    mics: list[tuple[int, str, int]] = []  # (idx, label, priority)
    try:
        import pyaudio

        pa = pyaudio.PyAudio()
        host_apis: dict[int, str] = {}
        for h in range(pa.get_host_api_count()):
            try:
                host_apis[h] = pa.get_host_api_info_by_index(h).get("name", "")
            except Exception:
                pass

        for i in range(pa.get_device_count()):
            info = pa.get_device_info_by_index(i)
            if info.get("maxInputChannels", 0) <= 0:
                continue
            name = info.get("name", f"Device #{i}").strip()
            name_l = name.lower()
            if any(b in name_l for b in _BAD_DEVICE_SUBSTRINGS):
                continue

            host_idx = info.get("hostApi", -1)
            host_name = host_apis.get(host_idx, "")
            host_l = host_name.lower()
            if any(bh in host_l for bh in _BAD_HOST_APIS):
                continue

            short_host = host_name.replace("Windows ", "").strip()
            label = f"{name} [{short_host}]" if short_host else name
            prio = 0 if "directsound" in host_l else (1 if "mme" in host_l else 2)
            mics.append((i, label, prio))
        pa.terminate()
        mics.sort(key=lambda x: (x[2], x[0]))
        if mics:
            return [(i, lbl) for i, lbl, _ in mics]
    except Exception as e:
        log(f"[STT] mic list error: {e}", "DEBUG")

    try:
        names = sr.Microphone.list_microphone_names()
        return [(i, n) for i, n in enumerate(names)]
    except Exception:
        return []


def set_mic_device(index) -> str:
    """Persist & activate microphone by device index (None = System Default)."""
    global _mic_device_index, _mic_device_name
    _mic_device_index = index
    if index is None:
        _mic_device_name = "System Default"
        set_setting("mic_device_index", None)
        set_setting("mic_device_name", _mic_device_name)
        return "Mic: System Default"

    label = f"Device #{index}"
    try:
        import pyaudio

        pa = pyaudio.PyAudio()
        info = pa.get_device_info_by_index(index)
        pa.terminate()
        label = info.get("name", label).strip()
    except Exception:
        pass

    _mic_device_name = label
    set_setting("mic_device_index", index)
    set_setting("mic_device_name", label)
    return f"Mic: {label}"


def _try_google_nbest(audio, lang: str, max_alts: int = 5) -> list[tuple[str, float]]:
    """Query Google Web Speech with show_all=True and return [(transcript, confidence), ...]."""
    try:
        raw = _recognizer.recognize_google(audio, language=lang, show_all=True)
    except sr.UnknownValueError:
        return []
    except sr.RequestError as e:
        log(f"[STT] {lang} request error: {e}", "DEBUG")
        return []
    except Exception as e:
        log(f"[STT] {lang}: {e}", "DEBUG")
        return []

    if isinstance(raw, str):
        txt = raw.strip()
        return [(txt, 0.80)] if txt else []

    alt_list = []
    if isinstance(raw, dict):
        alt_list = raw.get("alternative") or []
    elif isinstance(raw, list):
        alt_list = raw

    out: list[tuple[str, float]] = []
    seen: set[str] = set()
    for idx, item in enumerate(alt_list):
        if isinstance(item, str):
            txt = item.strip()
            conf = 0.84 if idx == 0 else max(0.45, 0.78 - 0.04 * idx)
        elif isinstance(item, dict):
            txt = str(item.get("transcript") or "").strip()
            raw_conf = item.get("confidence")
            if raw_conf is not None:
                try:
                    conf = max(0.05, min(1.0, float(raw_conf)))
                except Exception:
                    conf = 0.84 if idx == 0 else max(0.45, 0.78 - 0.04 * idx)
            else:
                conf = 0.84 if idx == 0 else max(0.45, 0.78 - 0.04 * idx)
        else:
            continue
        if not txt:
            continue
        key = txt.lower()
        if key in seen:
            continue
        seen.add(key)
        out.append((txt, conf))
        if len(out) >= max_alts:
            break
    return out


def _try_google(audio, lang: str) -> str | None:
    cands = _try_google_nbest(audio, lang, max_alts=1)
    return cands[0][0] if cands else None


_BN_WORD_RE = re.compile(r"[\u0980-\u09FF]+")
_EN_WORD_RE = re.compile(r"[a-zA-Z']+")
_BN_NATIVE_SUFFIXES = ("গুলো", "গুলা", "খানা", "খানি", "দের", "ের", "টাকে", "গুলোকে", "টার")

# English grammar/function/speech words transliterated into Bangla that never
# belong in genuine native Bangla speech.
_EN_FUNC_TRANSLIT_IN_BN: frozenset[str] = frozenset(
    unicodedata.normalize("NFC", w)
    for w in (
        "হোয়াট", "হোয়াট", "হোয়াটস", "ইজ", "দা", "দ্য", "দি", "অ্যান্ড", "এন্ড",
        "টু", "ইন", "অন", "অফ", "ফর", "ফ্রম", "উইথ", "এবাউট", "নাউ", "নাও",
        "টুডে", "টুমরো", "হিয়ার", "দেয়ার", "হাউ", "আর", "ইউ", "আই",
        "মাই", "মি", "ইউর", "ইওর", "ইট", "ইটস", "দিস", "দ্যাট",
        "ক্যান", "কুড", "উইল", "উড", "ডু", "ডাজ", "ডিড", "হ্যাভ", "হ্যাজ",
        "সেড", "ইংলিশ", "স্পিক", "স্পিকিং", "টক",
        "প্লিজ", "ওকে", "ওকেই", "হাই", "হ্যালো", "হেই", "ইয়েস", "নো", "নট",
        "গুড", "নাইস", "গ্রেট", "রং", "রাইট", "থ্যাংক", "থ্যাংকস", "সরি", "বাই",
        "ওপেন", "ক্লোজ", "স্টার্ট", "স্টপ", "প্লে", "পজ", "নেক্সট", "প্রিভিয়াস",
        "আপ", "ডাউন", "লোয়ার", "রেইজ", "ইনক্রিজ", "ডিক্রিজ", "শো", "টেল",
        "চেক", "টিচ", "ইকুয়ালস", "ইকুয়াল", "মিনস", "রিসেট", "ট্রেইন", "ট্রেন",
        "স্লিপ", "জব", "ওয়েল", "ডান", "হোয়ার", "হু", "হোয়াই", "হোয়েন",
        "ইফ", "বাট", "সো", "জাস্ট", "ভেরি", "মোস্ট", "মোর", "লেস",
        "ফাস্ট", "ফাস্টার", "স্লো", "স্লোলি", "টার্ন", "সুইচ", "চেঞ্জ", "গিভ", "মেক", "টেক",
        "রিড", "রিমাইন্ড", "ক্রিয়েট", "ডিলিট", "ক্লিয়ার", "সেন্ড", "ফাইন্ড",
    )
)

# Full set of phonetic English words (function words + tech/app loanwords) transliterated into Bangla script
_EN_TRANSLIT_IN_BN: frozenset[str] = _EN_FUNC_TRANSLIT_IN_BN | frozenset(
    unicodedata.normalize("NFC", w)
    for w in (
        "মিউট", "আনমিউট", "ভলিউম", "সাউন্ড", "ব্রাইটনেস", "সেট", "সার্চ",
        "টাইম", "ডেট", "ওয়েদার", "নিউজ", "মিউজিক", "সং", "ভিডিও",
        "ক্রোম", "ইউটিউব", "স্পটিফাই", "গুগল", "নোটপ্যাড", "ক্যালকুলেটর",
        "টার্মিনাল", "কোড", "কোডিং", "স্টাডি", "গেমিং", "মোড", "স্ক্রিন",
        "স্ক্রিনশট", "ফোল্ডার", "ফাইল", "টাস্ক", "নোট", "রিমাইন্ডার",
        "অ্যালার্ম", "টাইমার", "ব্রেন", "ব্রেইন", "স্ট্যাটাস", "লেভেল",
        "সাইলেন্ট", "বাটন", "কমান্ড", "হেল্প", "কুইট", "এক্সিট", "লক",
        "শাটডাউন", "রিস্টার্ট", "ভয়েস", "ল্যাঙ্গুয়েজ", "সেটিংস",
        "অ্যালগোরা", "অ্যালগরা", "ফ্ল্যাগ", "লাস্ট", "অ্যানসার",
        "কপি", "পেস্ট", "সেভ", "কল", "টেক্সট", "মেসেজ", "ব্যাটারি",
        "ওয়াইফাই", "ব্লুটুথ", "ডার্ক", "লাইট", "গিটহাব", "হোয়াটসঅ্যাপ",
        "ফেসবুক", "গিটার", "অটোনমি", "রেট", "স্ক্রল", "স্ক্রলিং", "স্ক্রোল", "অটো",
    )
)

# Strictly disjoint unambiguous native Bengali words (zero English homophones like নাও/সে/কে/হল/বল)
_NATIVE_BN_WORDS: frozenset[str] = frozenset(
    unicodedata.normalize("NFC", w)
    for w in (
        "আমি", "আমার", "আমাকে", "তুমি", "তোমার", "তোমাকে", "আপনি", "আপনার",
        "আপনাকে", "আমরা", "আমাদের", "এটা", "ওটা", "এইটা", "সেটা",
        "এই", "ওই", "কোন", "কোনটা", "কী", "কেন", "কেমন", "কোথায়",
        "কখন", "কত", "কয়টা", "কটা", "কিছু", "সব", "একটু", "একটা", "একটি",
        "দুটো", "আরেকটা", "আচ্ছা", "ঠিক", "আছে", "নাই", "নেই", "হয়",
        "হয়েছে", "হইছে", "হবে", "হলো", "করো", "করুন", "করে",
        "করছি", "করছো", "করতে", "করব", "করবো", "দাও", "দিন", "দিয়ে",
        "দিয়েছি", "নিয়ে", "আসো", "যাও", "চলো",
        "বলো", "বলুন", "বলে", "দেখো", "দেখাও", "শোনো", "শুনো",
        "খোলো", "খুলে", "বন্ধ", "চালাও", "চালা", "থামাও", "কমাও",
        "কমিয়ে", "বাড়াও", "বাড়িয়ে", "বাড়ায়া", "নামাও", "নামিয়ে", "নামাইয়া",
        "রাখো", "রেখো", "ভুলে", "শিখে", "শেখো", "লিখো", "লেখো",
        "পড়ো", "খুঁজো", "খুঁজে", "পাঠাও", "বানাও", "মুছে", "বদলাও",
        "এখন", "আজ", "আজকে", "গতকাল", "সকালে", "রাতে", "পরে", "আগে",
        "তাহলে", "কিন্তু", "এবং", "অথবা", "যদি", "নাকি", "যেন",
        "থেকে", "জন্য", "সাথে", "মধ্যে", "উপরে", "নিচে", "ভিতরে", "বাইরে",
        "কাছে", "পাশে", "ভালো", "ভাল", "খারাপ", "ভুল", "সঠিক", "বেশি",
        "বড়", "ছোট", "নতুন", "পুরানো", "দরকার", "লাগবে", "চাই", "পারো",
        "পারবে", "পারব", "জানো", "জানি", "বুঝেছো", "বুঝছো", "ভাই", "ভাইয়া",
        "দোস্ত", "আওয়াজ", "আওয়াজটা", "ভলিউমটা", "সাউন্ডটা",
        "শব্দ", "গান", "খবর", "সময়", "তারিখ", "আবহাওয়া", "গল্প", "কবিতা",
        "কৌতুক", "কাজ", "কথা", "মানে", "হ্যাঁ", "হ্যা", "না", "নাহ",
        "ধন্যবাদ", "রাজধানী", "বাংলাদেশ", "বাংলাদেশের",
    )
)

# Romanized Banglish tokens that should never beat genuine Bengali transcripts
_BANGLISH_IN_EN_MARKERS: frozenset[str] = frozenset(
    {
        "dost", "bhai", "bhaiya", "koro", "korbo", "komao", "barao",
        "namai", "namao", "ekto", "ektu", "awaj", "awaz", "ajke", "kemon",
        "acho", "achho", "aache", "kothay", "koto", "kobe", "keno",
        "ami", "tumi", "apni", "amar", "tomar", "eta", "ota", "khulo",
        "kholo", "bondho", "chalao", "thamao", "bolo", "dekho", "shono",
        "vul", "bhalo", "valo", "hoyeche", "hoiche", "bujhecho", "shikhe",
        "mone", "rakho", "gaan", "khobor", "somoy", "shomoy", "tarikh",
        "taka", "rajdhani", "parbo", "parbe", "lagbe", "dorkar", "jani", "jano",
        "kire", "ekhon", "takhon", "kintu", "tobe", "accha", "achha",
        "thik", "ase", "nai", "nei", "hobe", "holo", "korchi", "korcho",
        "korbe", "dibe", "dao", "niye", "aso", "jao", "khao", "lekho",
        "likho", "dekhao", "shuno", "kotha", "kaj", "baje", "sokal",
        "bikal", "dupur", "khub", "onek", "cholo", "khabar", "bari",
        "dhaka", "bangla", "bangladesh",
    }
)

_COMMON_EN_WORDS: frozenset[str] = frozenset(
    {
        "what", "what's", "is", "the", "brain", "status", "now", "okay", "ok",
        "teach", "my", "silent", "button", "mute", "unmute", "volume", "up",
        "down", "to", "set", "sleep", "train", "open", "close", "play",
        "pause", "stop", "next", "previous", "hello", "hi", "hey", "how",
        "are", "you", "can", "could", "please", "thank", "thanks", "good",
        "great", "nice", "job", "well", "done", "wrong", "not", "that",
        "yes", "no", "check", "show", "tell", "me", "time", "date",
        "weather", "news", "search", "find", "music", "song", "video",
        "chrome", "youtube", "spotify", "google", "github", "notepad",
        "calculator", "code", "coding", "study", "gaming", "mode", "screen",
        "screenshot", "task", "tasks", "note", "notes", "reminder", "alarm",
        "timer", "reset", "level", "xp", "autonomy", "rate", "equals",
        "equal", "means", "lower", "raise", "increase", "decrease",
        "brightness", "battery", "wifi", "bluetooth", "dark", "light",
        "folder", "file", "files", "help", "quit", "exit", "lock", "voice",
        "language", "settings", "algora", "who", "where", "why", "when",
        "about", "from", "with", "for", "and", "or", "but", "this", "in",
        "on", "of", "at", "by", "a", "an", "i", "we", "they", "it",
        "your", "our", "do", "does", "did", "have", "has", "will", "would",
        "turn", "switch", "change", "give", "make", "take", "write", "read",
        "remind", "create", "delete", "clear", "copy", "paste", "save",
        "send", "call", "message", "today", "tomorrow", "said", "english",
        "speak", "speaking", "talk", "explain", "briefly", "slowly", "slower",
        "faster", "scroll", "scrolling", "auto",
    }
)

_BN_LATIN_MAP: dict[str, str] = {
    "অ": "a", "আ": "a", "ই": "i", "ঈ": "i", "উ": "u", "ঊ": "u", "ঋ": "ri",
    "এ": "e", "ঐ": "oi", "ও": "o", "ঔ": "ou",
    "া": "a", "ি": "i", "ী": "i", "ু": "u", "ূ": "u", "ৃ": "ri",
    "ে": "e", "ৈ": "oi", "ো": "o", "ৌ": "ou", "্": "", "ং": "ng", "ঃ": "h",
    "ক": "k", "খ": "k", "গ": "g", "ঘ": "g", "ঙ": "ng",
    "চ": "c", "ছ": "c", "জ": "j", "ঝ": "j", "ঞ": "n",
    "ট": "t", "ঠ": "t", "ড": "d", "ঢ": "d", "ণ": "n",
    "ত": "t", "থ": "t", "দ": "d", "ধ": "d", "ন": "n",
    "প": "p", "ফ": "f", "ব": "b", "ভ": "b", "ম": "m",
    "য": "j", "র": "r", "ল": "l", "শ": "s", "ষ": "s", "স": "s", "হ": "h",
    "ড়": "r", "ঢ়": "r", "য়": "i", "ৎ": "t", "ঁ": "", "়": "",
    "০": "0", "১": "1", "২": "2", "৩": "3", "৪": "4",
    "৫": "5", "৬": "6", "৭": "7", "৮": "8", "৯": "9",
}


def _bn_to_latin_phonetic(text: str) -> str:
    norm = unicodedata.normalize("NFC", text or "")
    out: list[str] = []
    for ch in norm:
        if ch in _BN_LATIN_MAP:
            out.append(_BN_LATIN_MAP[ch])
        elif ch.isascii() and (ch.isalnum() or ch.isspace()):
            out.append(ch.lower())
        elif ch.isspace():
            out.append(" ")
    return " ".join("".join(out).split())


def _phonetic_norm_en(text: str) -> str:
    s = re.sub(r"[^a-z0-9 ]+", " ", (text or "").lower())
    s = (
        s.replace("tch", "ch")
        .replace("ph", "f")
        .replace("th", "d")
        .replace("sh", "s")
        .replace("wh", "h")
        .replace("ow", "o")
        .replace("ck", "k")
        .replace("qu", "kw")
        .replace("x", "ks")
        .replace("ch", "c")
    )
    s = re.sub(r"c(?=[eiy])", "s", s)
    s = s.replace("c", "k").replace("w", "h").replace("y", "i").replace("z", "j").replace("v", "b")
    s = re.sub(r"(.)\1+", r"\1", s)
    return " ".join(s.split())


def _is_phonetic_translit_of_en(bn_text: str, en_texts: list[str]) -> bool:
    """Detect out-of-vocabulary English phrases transliterated phonetically into Bangla script."""
    bn_lat = _phonetic_norm_en(_bn_to_latin_phonetic(bn_text))
    if len(bn_lat) < 4:
        return False
    for en_t in en_texts:
        en_words = [w.lower() for w in _EN_WORD_RE.findall(en_t)]
        if not en_words:
            continue
        if any(w in _BANGLISH_IN_EN_MARKERS for w in en_words):
            continue
        common_hits = sum(1 for w in en_words if w in _COMMON_EN_WORDS)
        is_single_en = len(en_words) == 1 and len(en_words[0]) >= 4
        if not is_single_en and common_hits < 1 and len(en_words) < 3:
            continue
        en_lat = _phonetic_norm_en(en_t)
        if len(en_lat) < 4:
            continue
        min_ratio = 80.0 if is_single_en else 72.0
        if fuzz.ratio(bn_lat, en_lat) >= min_ratio:
            return True
    return False


def _score_bilingual_fit(
    text: str,
    src_lang: str,
    has_both_langs: bool,
    en_texts: list[str] | None = None,
) -> float:
    """
    Score script/vocabulary authenticity when both bn-BD and en-US candidates compete:
    - Penalize English speech phonetically transliterated into Bangla script.
    - Boost genuine native Bengali vocabulary so it beats English hallucinations.
    - Give a modest coherence bonus to genuine English phrases.
    """
    if not has_both_langs:
        return 3.0 if (src_lang == "bn" and _looks_bangla(text)) else 0.0

    if src_lang == "bn" and _looks_bangla(text):
        bn_words = [unicodedata.normalize("NFC", w) for w in _BN_WORD_RE.findall(text)]
        if not bn_words:
            return 0.0
        native_hits = sum(
            1
            for w in bn_words
            if (w in _NATIVE_BN_WORDS)
            or (w not in _EN_TRANSLIT_IN_BN and len(w) >= 5 and w.endswith(("টা", *_BN_NATIVE_SUFFIXES)))
            or (w not in _EN_TRANSLIT_IN_BN and len(w) >= 4 and w.endswith(_BN_NATIVE_SUFFIXES))
        )
        func_hits = sum(1 for w in bn_words if w in _EN_FUNC_TRANSLIT_IN_BN)
        translit_hits = sum(1 for w in bn_words if w in _EN_TRANSLIT_IN_BN)
        translit_ratio = translit_hits / len(bn_words)
        if translit_hits >= 1 and translit_ratio >= 0.50 and (
            native_hits == 0 or (func_hits >= 2 and translit_hits >= 2 * native_hits)
        ):
            return -22.0
        if native_hits == 0 and en_texts and _is_phonetic_translit_of_en(text, en_texts):
            return -22.0
        if native_hits >= 3:
            return 14.0
        if native_hits == 2:
            return 11.0
        if native_hits == 1:
            return 7.0
        return 2.0

    if src_lang == "en":
        en_words = [w.lower() for w in _EN_WORD_RE.findall(text)]
        if not en_words:
            return 0.0
        banglish_hits = sum(1 for w in en_words if w in _BANGLISH_IN_EN_MARKERS)
        if banglish_hits >= 1:
            return -8.0 * min(2, banglish_hits)
        common_hits = sum(1 for w in en_words if w in _COMMON_EN_WORDS)
        if len(en_words) >= 2 and (common_hits / len(en_words)) >= 0.55:
            return 5.0
        return 0.0

    return 0.0


def select_best_stt_candidate(
    bn_cands: list[tuple[str, float]],
    en_cands: list[tuple[str, float]],
) -> tuple[str, list[str]]:
    """
    Rescore Bangla and English N-best STT candidates using acoustic confidence,
    Zero-LLM command/preset/rule recognition bonus, and bilingual authenticity scoring.
    Returns (best_transcript, other_unique_alternatives).
    """
    blocked_intents = {"shutdown", "restart", "sleep", "lock", "forget", "clear_notes"}
    generic_intents = {"open_app_generic", "close_app_generic"}
    has_both_langs = bool(bn_cands and en_cands)
    en_texts = [t for t, _ in (en_cands or []) if t]
    scored: list[tuple[float, str]] = []

    def _eval(cands: list[tuple[str, float]], src_lang: str):
        for raw_txt, conf in (cands or []):
            t = " ".join((raw_txt or "").strip().split())
            if not t:
                continue
            score = float(conf) * 100.0
            try:
                from core.presets import match_preset
                from core.rule_engine import correct_stt, try_rule_plan
                from utils.nlp import INTENT_MAP, _match_kw, detect_intent

                fixed = correct_stt(t)
                intent = detect_intent(fixed)
                if intent not in blocked_intents:
                    if match_preset(fixed) is not None or try_rule_plan(fixed) is not None:
                        score += 22.0
                    elif intent not in ("unknown", "factual_qa", *generic_intents):
                        fl = fixed.lower()
                        exact_kw = any(
                            _match_kw(fl, kw.lower().strip())
                            for kw in INTENT_MAP.get(intent, ())
                            if kw.strip()
                        )
                        score += 22.0 if exact_kw else 12.0
                    elif intent in generic_intents:
                        score += 6.0
            except Exception:
                pass
            score += _score_bilingual_fit(t, src_lang, has_both_langs, en_texts=en_texts)
            scored.append((score, t))

    _eval(bn_cands, "bn")
    _eval(en_cands, "en")

    if not scored:
        return "", []

    scored.sort(key=lambda pair: pair[0], reverse=True)
    best_txt = scored[0][1]
    best_low = best_txt.lower()
    alts: list[str] = []
    seen = {best_low}
    for _sc, cand in scored[1:]:
        cl = cand.lower()
        if cl in seen:
            continue
        seen.add(cl)
        alts.append(cand)
        if len(alts) >= 5:
            break
    return best_txt, alts


def _try_groq_whisper(audio, lang_hint: str | None = None) -> str | None:
    """Optional fast Groq Whisper STT (free tier) when stt_engine == 'groq_whisper'."""
    keys = get_env_list("GROQ_API_KEY")
    if not keys:
        return None
    try:
        wav_bytes = audio.get_wav_data()
        files = {"file": ("speech.wav", io.BytesIO(wav_bytes), "audio/wav")}
        data = {
            "model": "whisper-large-v3-turbo",
            "prompt": "Algora Bangla English assistant: ইউটিউব, নোটপ্যাড, গিটহাব, হোয়াটসঅ্যাপ, ভলিউম, স্ক্রিনশট, ক্যালকুলেটর, টাস্ক, আবহাওয়া।",
        }
        if lang_hint in ("bn", "en"):
            data["language"] = lang_hint
        resp = httpx.post(
            "https://api.groq.com/openai/v1/audio/transcriptions",
            headers={"Authorization": f"Bearer {keys[0]}"},
            data=data,
            files=files,
            timeout=10.0,
        )
        if resp.status_code == 200:
            txt = (resp.json().get("text") or "").strip()
            return txt or None
    except Exception as e:
        log(f"[STT] Groq Whisper fallback: {e}", "DEBUG")
    return None


def _looks_bangla(text: str) -> bool:
    return any("\u0980" <= c <= "\u09FF" for c in text)


def set_stt_language(mode: str):
    """Persist & set STT language mode: 'auto' | 'bn' | 'en'."""
    global _stt_language
    if mode in ("auto", "bn", "en"):
        _stt_language = mode
        set_setting("stt_language", mode)


def get_stt_language() -> str:
    return _stt_language


def _emit_level(cb, level: float):
    if cb is not None:
        try:
            cb(max(0.0, min(1.0, float(level))))
        except Exception:
            pass


def _emit_state(cb, state: str):
    if cb is not None:
        try:
            cb(state)
        except Exception:
            pass


def _open_pyaudio_input_stream(pa, chunk_samples: int = 1024):
    """Open the configured PyAudio input stream using best-fit sample rate and channels."""
    if _mic_device_index is not None:
        dev_info = pa.get_device_info_by_index(_mic_device_index)
    else:
        dev_info = pa.get_default_input_device_info()

    dev_rate = int(dev_info.get("defaultSampleRate", 16000) or 16000)
    max_ch = max(1, int(dev_info.get("maxInputChannels", 1) or 1))
    ch_candidates = [1] if max_ch == 1 else [1, min(2, max_ch)]
    rate_candidates = [16000] if dev_rate == 16000 else [16000, dev_rate, 44100]

    for r in rate_candidates:
        for ch in ch_candidates:
            try:
                import pyaudio
                stream = pa.open(
                    format=pyaudio.paInt16,
                    channels=ch,
                    rate=r,
                    input=True,
                    input_device_index=_mic_device_index,
                    frames_per_buffer=chunk_samples,
                )
                return stream, r, ch
            except Exception:
                pass
    return None, 16000, 1


def _pcm_rms_and_level(raw: bytes, channels: int) -> tuple[bytes, float, float]:
    """Convert raw PCM int16 bytes into mono PCM, RMS amplitude, and normalized [0..1] level."""
    arr = np.frombuffer(raw, dtype=np.int16)
    if channels > 1 and arr.size >= channels:
        mono = arr.reshape(-1, channels).mean(axis=1).astype(np.int16)
        mono_bytes = mono.tobytes()
        rms = float(np.sqrt(np.mean(mono.astype(np.float32) ** 2)))
    else:
        mono_bytes = raw
        rms = float(np.sqrt(np.mean(arr.astype(np.float32) ** 2))) if arr.size else 0.0
    level = min(1.0, (rms / 2800.0) ** 0.7) if rms >= 12.0 else 0.0
    return mono_bytes, rms, level


def _close_pyaudio_resources(stream, pa):
    if stream is not None:
        try:
            stream.stop_stream()
        except Exception:
            pass
        try:
            stream.close()
        except Exception:
            pass
    if pa is not None:
        try:
            pa.terminate()
        except Exception:
            pass


def _record_with_levels(
    timeout: float = 8.0,
    phrase_limit: float = 25.0,
    silence_sec: float = 1.6,
    min_speech_sec: float = 0.25,
    on_level=None,
    on_state=None,
    should_abort=None,
    stats_out: dict | None = None,
) -> tuple[sr.AudioData | None, bool]:
    """Stream PyAudio PCM chunks with hysteresis speech continuation and live RMS telemetry."""
    try:
        import pyaudio
    except Exception:
        return None, False

    pa = None
    stream = None
    chunk_samples = 1024
    opened_rate = 16000
    opened_channels = 1

    try:
        pa = pyaudio.PyAudio()
        stream, opened_rate, opened_channels = _open_pyaudio_input_stream(pa, chunk_samples)
        if stream is None:
            return None, False

        chunk_sec = chunk_samples / float(opened_rate)
        settle_chunks = max(3, int(round(0.25 / chunk_sec)))
        cal_chunks = max(2, int(round(0.25 / chunk_sec)))
        pre_buf: deque[bytes] = deque(maxlen=max(4, int(round(0.45 / chunk_sec))))
        bg_samples: list[float] = []
        frames: list[bytes] = []

        audio_t = 0.0
        chunk_idx = 0
        speech_started = False
        speech_start_t = 0.0
        last_voice_t = 0.0
        voiced_sec = 0.0
        speech_thresh = 160.0
        keep_thresh = 90.0
        peak_rms = 0.0
        peak_level = 0.0

        while True:
            if should_abort is not None and should_abort():
                if stats_out is not None:
                    stats_out["peak_rms"] = peak_rms
                    stats_out["peak_pct"] = int(round(peak_level * 100))
                return None, True

            try:
                raw = stream.read(chunk_samples, exception_on_overflow=False)
            except EOFError:
                break
            if not raw:
                break

            chunk_idx += 1
            if chunk_idx <= settle_chunks:
                continue

            audio_t += chunk_sec
            mono_bytes, rms, level = _pcm_rms_and_level(raw, opened_channels)
            peak_rms = max(peak_rms, rms)
            peak_level = max(peak_level, level)
            _emit_level(on_level, level)

            # Calibrate ambient noise floor using median after hardware settle
            if not speech_started and len(bg_samples) < cal_chunks:
                bg_samples.append(rms)
                pre_buf.append(mono_bytes)
                if len(bg_samples) == cal_chunks:
                    s_bg = sorted(bg_samples)
                    avg_bg = s_bg[len(s_bg) // 2]
                    speech_thresh = max(110.0, min(450.0, avg_bg * 2.1 + 65.0))
                    keep_thresh = min(speech_thresh * 0.65, max(75.0, avg_bg * 1.45 + 25.0))
                continue

            if not speech_started:
                pre_buf.append(mono_bytes)
                if rms >= speech_thresh:
                    speech_started = True
                    speech_start_t = audio_t
                    last_voice_t = audio_t
                    voiced_sec = chunk_sec
                    frames = list(pre_buf)
                    _emit_state(on_state, "VOICE_DETECTED")
                elif audio_t >= timeout:
                    if stats_out is not None:
                        stats_out["peak_rms"] = peak_rms
                        stats_out["peak_pct"] = int(round(peak_level * 100))
                    return None, True
            else:
                frames.append(mono_bytes)
                if rms >= keep_thresh:
                    last_voice_t = audio_t
                    voiced_sec += chunk_sec
                if (audio_t - last_voice_t) >= silence_sec:
                    if voiced_sec < min_speech_sec and audio_t < timeout:
                        # Ignore transient single-chunk click/pop and keep listening
                        speech_started = False
                        frames = []
                        voiced_sec = 0.0
                        _emit_state(on_state, "LISTENING")
                        continue
                    break
                if (audio_t - speech_start_t) >= phrase_limit:
                    break

        if stats_out is not None:
            stats_out["peak_rms"] = peak_rms
            stats_out["peak_pct"] = int(round(peak_level * 100))

        pcm = b"".join(frames)
        if not pcm or voiced_sec < min_speech_sec:
            return None, True
        _emit_state(on_state, "RECOGNIZING")
        return sr.AudioData(pcm, opened_rate, 2), True

    except Exception as e:
        log(f"[STT] stream capture error: {e}", "DEBUG")
        return None, False
    finally:
        _emit_level(on_level, 0.0)
        _close_pyaudio_resources(stream, pa)


def _capture_barge_in_audio(
    stream,
    opened_rate: int,
    opened_channels: int,
    chunk_samples: int,
    is_speaking_fn,
    on_interrupt=None,
    on_level=None,
    on_state=None,
    should_abort=None,
    phrase_limit: float = 25.0,
    silence_sec: float = 1.6,
    is_audio_playing_fn=None,
) -> tuple[bool, sr.AudioData | None]:
    """Monitor mic while TTS speaks; trigger on_interrupt and record the interrupting utterance."""
    playing_fn = is_audio_playing_fn or is_speaking_fn
    chunk_sec = chunk_samples / float(opened_rate)
    grace_chunks = max(4, int(round(0.30 / chunk_sec)))
    cal_chunks = max(3, int(round(0.30 / chunk_sec)))
    confirm_chunks = max(2, int(round(0.19 / chunk_sec)))
    pre_buf: deque[bytes] = deque(maxlen=max(6, int(round(0.55 / chunk_sec))))

    audio_t = 0.0
    chunk_idx = 0
    speaker_samples: list[float] = []
    speaker_floor = 160.0
    surge_chunks = 0

    interrupted = False
    frames: list[bytes] = []
    speech_start_t = 0.0
    last_voice_t = 0.0
    keep_thresh = 130.0

    def _activate_interrupt(thresh_used: float):
        nonlocal interrupted, frames, speech_start_t, last_voice_t, keep_thresh
        interrupted = True
        if on_interrupt is not None:
            try:
                on_interrupt()
            except Exception:
                pass
        _emit_state(on_state, "VOICE_DETECTED")
        frames = list(pre_buf)
        speech_start_t = audio_t
        last_voice_t = audio_t
        keep_thresh = max(110.0, min(280.0, thresh_used * 0.45))

    while True:
        if should_abort is not None and should_abort():
            if not interrupted:
                return False, None
            break

        if not interrupted and not is_speaking_fn():
            return False, None

        try:
            raw = stream.read(chunk_samples, exception_on_overflow=False)
        except EOFError:
            break
        if not raw:
            break

        chunk_idx += 1
        audio_t += chunk_sec
        mono_bytes, rms, level = _pcm_rms_and_level(raw, opened_channels)
        _emit_level(on_level, level)

        if not interrupted:
            pre_buf.append(mono_bytes)
            if chunk_idx <= grace_chunks:
                continue

            if len(speaker_samples) < cal_chunks:
                if playing_fn():
                    speaker_samples.append(rms)
                    if len(speaker_samples) == cal_chunks:
                        s_sorted = sorted(speaker_samples)
                        speaker_floor = s_sorted[len(s_sorted) // 2]
                    continue

                # Pre-playback (MP3 download/generation): catch immediate user speech before playback
                pre_thresh = 320.0
                if rms >= pre_thresh:
                    surge_chunks += 1
                    if surge_chunks >= confirm_chunks:
                        _activate_interrupt(pre_thresh)
                else:
                    surge_chunks = max(0, surge_chunks - 1)
                continue

            barge_thresh = max(230.0, min(950.0, speaker_floor * 1.65 + 115.0))
            if rms >= barge_thresh:
                surge_chunks += 1
                if surge_chunks >= confirm_chunks:
                    _activate_interrupt(barge_thresh)
            else:
                surge_chunks = max(0, surge_chunks - 1)
                if playing_fn():
                    speaker_floor = 0.96 * speaker_floor + 0.04 * rms
        else:
            frames.append(mono_bytes)
            if rms >= keep_thresh:
                last_voice_t = audio_t
            if (audio_t - last_voice_t) >= silence_sec or (audio_t - speech_start_t) >= phrase_limit:
                break

    if not interrupted or not frames:
        return False, None

    _emit_state(on_state, "RECOGNIZING")
    return True, sr.AudioData(b"".join(frames), opened_rate, 2)


def listen_barge_in(
    is_speaking_fn,
    on_interrupt=None,
    on_level=None,
    on_state=None,
    should_abort=None,
    phrase_limit: float | None = None,
    silence_sec: float | None = None,
    is_audio_playing_fn=None,
) -> tuple[bool, str]:
    """Listen for user speech interrupting TTS; returns (interrupted, recognized_text)."""
    if should_abort is not None and should_abort():
        return False, ""

    try:
        import pyaudio
    except Exception:
        return False, ""

    eff_phrase = max(20.0, float(phrase_limit or get_setting("stt_phrase_limit", STT_PHRASE_LIMIT) or 25.0))
    eff_silence = max(1.0, float(silence_sec or get_setting("stt_silence_sec", 1.6) or 1.6))

    pa = None
    stream = None
    chunk_samples = 1024
    try:
        pa = pyaudio.PyAudio()
        stream, opened_rate, opened_channels = _open_pyaudio_input_stream(pa, chunk_samples)
        if stream is None:
            return False, ""

        interrupted, audio = _capture_barge_in_audio(
            stream=stream,
            opened_rate=opened_rate,
            opened_channels=opened_channels,
            chunk_samples=chunk_samples,
            is_speaking_fn=is_speaking_fn,
            on_interrupt=on_interrupt,
            on_level=on_level,
            on_state=on_state,
            should_abort=should_abort,
            phrase_limit=eff_phrase,
            silence_sec=eff_silence,
            is_audio_playing_fn=is_audio_playing_fn,
        )
    except Exception as e:
        log(f"[STT] barge-in monitor error: {e}", "DEBUG")
        return False, ""
    finally:
        _emit_level(on_level, 0.0)
        _close_pyaudio_resources(stream, pa)

    if not interrupted or audio is None:
        return False, ""
    if should_abort is not None and should_abort():
        return True, ""

    return True, _recognize_audio(audio)


def _recognize_audio(audio: sr.AudioData) -> str:
    """Run configured STT engine (Groq Whisper optional, or Smart N-Best Google bn-BD + en-US)."""
    if get_setting("stt_engine", "google") == "groq_whisper":
        hint = _stt_language if _stt_language in ("bn", "en") else None
        w_res = _try_groq_whisper(audio, hint)
        if w_res:
            clear_recent_stt_alternatives()
            log(f"[STT] whisper: '{w_res}'")
            return w_res

    if _stt_language == "bn":
        bn_cands = _try_google_nbest(audio, "bn-BD")
        best, alts = select_best_stt_candidate(bn_cands, [])
        _set_recent_stt_alternatives(alts)
        if best:
            log(f"[STT] bn: '{best}'" + (f" (alts={len(alts)})" if alts else ""))
        return best

    if _stt_language == "en":
        en_cands = _try_google_nbest(audio, "en-US") or _try_google_nbest(audio, "en-IN")
        best, alts = select_best_stt_candidate([], en_cands)
        _set_recent_stt_alternatives(alts)
        if best:
            log(f"[STT] en: '{best}'" + (f" (alts={len(alts)})" if alts else ""))
        return best

    with ThreadPoolExecutor(max_workers=2) as pool:
        f_bn = pool.submit(_try_google_nbest, audio, "bn-BD")
        f_en = pool.submit(_try_google_nbest, audio, "en-US")
        bn_cands = f_bn.result()
        en_cands = f_en.result()

    if not en_cands:
        en_cands = _try_google_nbest(audio, "en-IN")
    log(
        f"[STT auto] bn={bn_cands[0] if bn_cands else None} | en={en_cands[0] if en_cands else None}",
        "DEBUG",
    )

    best, alts = select_best_stt_candidate(bn_cands, en_cands)
    _set_recent_stt_alternatives(alts)
    if best:
        tag = "bn" if _looks_bangla(best) else "en"
        log(f"[STT] {tag}: '{best}'" + (f" (alts={len(alts)})" if alts else ""))
    return best


def listen(prompt: bool = True, on_level=None, on_state=None, should_abort=None) -> str:
    """Listen and recognize speech with live audio-level callbacks and parallel auto-detect."""
    if prompt:
        mode_label = {"bn": "BN", "en": "EN", "auto": "AUTO"}.get(_stt_language, "AUTO")
        print(f"Listening [{mode_label}]...")

    if should_abort is not None and should_abort():
        return ""

    eff_phrase = max(20.0, float(get_setting("stt_phrase_limit", STT_PHRASE_LIMIT) or 25.0))
    eff_silence = max(1.0, float(get_setting("stt_silence_sec", 1.6) or 1.6))

    audio, stream_ok = _record_with_levels(
        timeout=8.0,
        phrase_limit=eff_phrase,
        silence_sec=eff_silence,
        on_level=on_level,
        on_state=on_state,
        should_abort=should_abort,
    )

    if should_abort is not None and should_abort():
        return ""

    if not stream_ok:
        try:
            mic = sr.Microphone(device_index=_mic_device_index, sample_rate=16000)
            with mic as source:
                audio = _recognizer.listen(source, timeout=8, phrase_time_limit=eff_phrase)
        except sr.WaitTimeoutError:
            return ""
        except Exception as e:
            log(f"[STT] mic error: {e}", "ERROR")
            return ""

    if audio is None:
        return ""

    return _recognize_audio(audio)


def test_mic_live(duration_sec: float = 3.5, on_level=None, on_state=None) -> dict:
    """Interactive microphone diagnostic returning peak signal percentage and recognized speech."""
    stats: dict = {"peak_rms": 0.0, "peak_pct": 0}
    audio, stream_ok = _record_with_levels(
        timeout=max(2.0, float(duration_sec)),
        phrase_limit=max(2.5, float(duration_sec)),
        silence_sec=0.9,
        on_level=on_level,
        on_state=on_state,
        stats_out=stats,
    )
    peak_pct = int(stats.get("peak_pct", 0))

    if not stream_ok:
        return {
            "ok": False,
            "peak_pct": 0,
            "text": "",
            "message": f"Mic stream open failed ({get_mic_device_name()}). Check Windows mic permissions.",
        }

    if audio is None:
        if peak_pct < 5:
            return {
                "ok": False,
                "peak_pct": peak_pct,
                "text": "",
                "message": f"Silent ({peak_pct}% signal on {get_mic_device_name()}). Check muted switch / mic selection.",
            }
        return {
            "ok": False,
            "peak_pct": peak_pct,
            "text": "",
            "message": f"Mic active ({peak_pct}% signal), speak a bit louder or closer.",
        }

    text = _recognize_audio(audio)
    if text:
        return {
            "ok": True,
            "peak_pct": peak_pct,
            "text": text,
            "message": f"Mic OK ({peak_pct}% signal) — Heard: \"{text}\"",
        }
    return {
        "ok": peak_pct >= 12,
        "peak_pct": peak_pct,
        "text": "",
        "message": f"Audio received ({peak_pct}% signal), speech could not be transcribed clearly.",
    }
