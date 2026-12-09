# -*- coding: utf-8 -*-
"""
Algora 2.0 — Daily Utilities (Zero-LLM, Zero Emojis)
Live currency FX (open.er-api.com), UTC-offset world clock (with DST rules),
offline date/age math, dictionary lookup (dictionaryapi.dev), BMI calculator,
secure password/UUID generators, coin/dice/random tools, clipboard text utilities,
curated bilingual motivational quotes, and a thread-safe stopwatch.
"""

from __future__ import annotations

import base64
from datetime import datetime, timedelta, timezone
import re
import secrets
import string
from threading import Lock
import time
import urllib.parse

import httpx

_HEADERS = {"User-Agent": "AlgoraDesktopAssistant/2.0 (https://localhost)"}
_BN_DIGIT_TRANS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")

_FX_LOCK = Lock()
_FX_CACHE: dict[str, object] = {"ts": 0.0, "rates": None}
_FX_TTL_SECONDS = 6 * 3600

_DAYS_BN = [
    "সোমবার", "মঙ্গলবার", "বুধবার", "বৃহস্পতিবার",
    "শুক্রবার", "শনিবার", "রবিবার",
]

_MONTHS_MAP: dict[str, int] = {
    "jan": 1, "january": 1, "জানুয়ারি": 1, "জানুয়ারি": 1, "জানুয়ারী": 1, "জানুয়ারী": 1,
    "feb": 2, "february": 2, "ফেব্রুয়ারি": 2, "ফেব্রুয়ারি": 2,
    "mar": 3, "march": 3, "মার্চ": 3,
    "apr": 4, "april": 4, "এপ্রিল": 4,
    "may": 5, "মে": 5,
    "jun": 6, "june": 6, "জুন": 6,
    "jul": 7, "july": 7, "জুলাই": 7,
    "aug": 8, "august": 8, "আগস্ট": 8, "অগাস্ট": 8,
    "sep": 9, "sept": 9, "september": 9, "সেপ্টেম্বর": 9,
    "oct": 10, "october": 10, "অক্টোবর": 10,
    "nov": 11, "november": 11, "নভেম্বর": 11,
    "dec": 12, "december": 12, "ডিসেম্বর": 12,
}

_CURRENCY_ALIASES: list[tuple[str, str]] = sorted([
    ("us dollar", "USD"), ("u.s. dollar", "USD"), ("মার্কিন ডলার", "USD"), ("ইউএস ডলার", "USD"),
    ("dollars", "USD"), ("dollar", "USD"), ("ডলার", "USD"), ("usd", "USD"), ("$", "USD"),
    ("bangladeshi taka", "BDT"), ("বাংলাদেশি টাকা", "BDT"), ("taka", "BDT"), ("টাকা", "BDT"),
    ("bdt", "BDT"), ("বিডিটি", "BDT"), ("tk", "BDT"), ("৳", "BDT"),
    ("euros", "EUR"), ("euro", "EUR"), ("ইউরো", "EUR"), ("eur", "EUR"), ("€", "EUR"),
    ("british pound", "GBP"), ("pounds", "GBP"), ("pound", "GBP"), ("sterling", "GBP"),
    ("পাউন্ড", "GBP"), ("gbp", "GBP"), ("£", "GBP"),
    ("indian rupee", "INR"), ("ভারতীয় রুপি", "INR"), ("ইন্ডিয়ান রুপি", "INR"),
    ("rupees", "INR"), ("rupee", "INR"), ("রুপি", "INR"), ("inr", "INR"), ("₹", "INR"),
    ("saudi riyal", "SAR"), ("সৌদি রিয়াল", "SAR"), ("riyals", "SAR"), ("riyal", "SAR"),
    ("রিয়াল", "SAR"), ("sar", "SAR"),
    ("uae dirham", "AED"), ("dirhams", "AED"), ("dirham", "AED"), ("দিরহাম", "AED"), ("aed", "AED"),
    ("canadian dollar", "CAD"), ("কানাডিয়ান ডলার", "CAD"), ("cad", "CAD"),
    ("australian dollar", "AUD"), ("অস্ট্রেলিয়ান ডলার", "AUD"), ("aud", "AUD"),
    ("singapore dollar", "SGD"), ("সিঙ্গাপুর ডলার", "SGD"), ("sgd", "SGD"),
    ("japanese yen", "JPY"), ("yen", "JPY"), ("ইয়েন", "JPY"), ("jpy", "JPY"), ("¥", "JPY"),
    ("chinese yuan", "CNY"), ("yuan", "CNY"), ("rmb", "CNY"), ("ইউয়ান", "CNY"), ("cny", "CNY"),
    ("malaysian ringgit", "MYR"), ("ringgit", "MYR"), ("রিঙ্গিত", "MYR"), ("myr", "MYR"),
    ("kuwaiti dinar", "KWD"), ("কুয়েতি দিনার", "KWD"), ("dinar", "KWD"), ("দিনার", "KWD"), ("kwd", "KWD"),
    ("qatari riyal", "QAR"), ("কাতারি রিয়াল", "QAR"), ("qar", "QAR"),
    ("omani rial", "OMR"), ("ওমানি রিয়াল", "OMR"), ("omr", "OMR"),
    ("pakistani rupee", "PKR"), ("পাকিস্তানি রুপি", "PKR"), ("pkr", "PKR"),
    ("turkish lira", "TRY"), ("লিরা", "TRY"), ("lira", "TRY"), ("try", "TRY"),
], key=lambda item: len(item[0]), reverse=True)

_BN_SCALE_WORDS: list[tuple[str, float]] = [
    ("কোটি", 10_000_000.0),
    ("লাখ", 100_000.0),
    ("লক্ষ", 100_000.0),
    ("হাজার", 1_000.0),
    ("একশো", 100.0),
    ("একশ", 100.0),
    ("শত", 100.0),
]

_BN_SIMPLE_NUMS: dict[str, int] = {
    "শূন্য": 0, "এক": 1, "দুই": 2, "তিন": 3, "চার": 4, "পাঁচ": 5,
    "ছয়": 6, "ছয়": 6, "সাত": 7, "আট": 8, "নয়": 9, "নয়": 9, "দশ": 10,
    "পনেরো": 15, "বিশ": 20, "পঁচিশ": 25, "ত্রিশ": 30, "চল্লিশ": 40,
    "পঞ্চাশ": 50, "ষাট": 60, "সত্তর": 70, "আশি": 80, "নব্বই": 90,
}

# (canonical_city_name, utc_offset_minutes, dst_rule, tuple_of_aliases)
_WORLD_CITIES: tuple[tuple[str, int, str, tuple[str, ...]], ...] = (
    ("Dhaka", 360, "none", ("dhaka", "ঢাকা", "bangladesh", "বাংলাদেশ", "chittagong", "চট্টগ্রাম", "sylhet", "সিলেট")),
    ("Kolkata", 330, "none", ("kolkata", "কলকাতা", "calcutta", "india", "ভারত", "delhi", "দিল্লি", "new delhi", "mumbai", "মুম্বাই", "bangalore", "bengaluru")),
    ("Karachi", 300, "none", ("karachi", "করাচি", "lahore", "লাহোর", "islamabad", "ইসলামাবাদ", "pakistan", "পাকিস্তান")),
    ("Kathmandu", 345, "none", ("kathmandu", "কাঠমান্ডু", "nepal", "নেপাল")),
    ("Colombo", 330, "none", ("colombo", "কলম্বো", "sri lanka", "শ্রীলঙ্কা")),
    ("Riyadh", 180, "none", ("riyadh", "রিয়াদ", "mecca", "মক্কা", "makkah", "medina", "মদিনা", "jeddah", "জেদ্দা", "saudi", "saudi arabia", "সৌদি", "সৌদি আরব")),
    ("Dubai", 240, "none", ("dubai", "দুবাই", "abu dhabi", "আবুধাবি", "uae", "emirates", "আমিরাত")),
    ("Doha", 180, "none", ("doha", "দোহা", "qatar", "কাতার")),
    ("Kuwait City", 180, "none", ("kuwait", "কুয়েত")),
    ("Muscat", 240, "none", ("muscat", "মাস্কাট", "oman", "ওমান")),
    ("Singapore", 480, "none", ("singapore", "সিঙ্গাপুর")),
    ("Kuala Lumpur", 480, "none", ("kuala lumpur", "কুয়ালালামপুর", "malaysia", "মালয়েশিয়া")),
    ("Bangkok", 420, "none", ("bangkok", "ব্যাংকক", "thailand", "থাইল্যান্ড")),
    ("Jakarta", 420, "none", ("jakarta", "জাকার্তা", "indonesia", "ইন্দোনেশিয়া")),
    ("Tokyo", 540, "none", ("tokyo", "টোকিও", "osaka", "japan", "জাপান")),
    ("Seoul", 540, "none", ("seoul", "সিউল", "korea", "south korea", "কোরিয়া")),
    ("Beijing", 480, "none", ("beijing", "বেইজিং", "shanghai", "সাংহাই", "china", "চীন")),
    ("Hong Kong", 480, "none", ("hong kong", "হংকং")),
    ("Sydney", 600, "au", ("sydney", "সিডনি", "melbourne", "মেলবোর্ন", "australia", "অস্ট্রেলিয়া", "canberra")),
    ("Auckland", 720, "au", ("auckland", "অকল্যান্ড", "new zealand", "নিউজিল্যান্ড")),
    ("London", 0, "eu", ("london", "লন্ডন", "uk", "england", "britain", "যুক্তরাজ্য", "ব্রিটেন", "manchester")),
    ("Paris", 60, "eu", ("paris", "প্যারিস", "france", "ফ্রান্স")),
    ("Berlin", 60, "eu", ("berlin", "বার্লিন", "munich", "germany", "জার্মানি")),
    ("Rome", 60, "eu", ("rome", "রোম", "milan", "italy", "ইতালি")),
    ("Madrid", 60, "eu", ("madrid", "মাদ্রিদ", "barcelona", "spain", "স্পেন")),
    ("Amsterdam", 60, "eu", ("amsterdam", "আমস্টারডাম", "netherlands", "নেদারল্যান্ডস")),
    ("Zurich", 60, "eu", ("zurich", "জুরিখ", "geneva", "switzerland", "সুইজারল্যান্ড")),
    ("Istanbul", 180, "none", ("istanbul", "ইস্তাম্বুল", "ankara", "turkey", "তুরস্ক")),
    ("Cairo", 120, "none", ("cairo", "কায়রো", "egypt", "মিশর")),
    ("Moscow", 180, "none", ("moscow", "মস্কো", "russia", "রাশিয়া")),
    ("New York", -300, "us", ("new york", "নিউইয়র্ক", "নিউ ইয়র্ক", "nyc", "washington", "boston", "miami", "toronto", "টরন্টো", "canada", "কানাডা", "usa", "us", "america", "আমেরিকা")),
    ("Chicago", -360, "us", ("chicago", "শিকাগো", "dallas", "houston")),
    ("Los Angeles", -480, "us", ("los angeles", "লস অ্যাঞ্জেলেস", "san francisco", "california", "seattle", "vancouver")),
    ("UTC / GMT", 0, "none", ("utc", "gmt", "greenwich")),
)

_QUOTES_BN: tuple[str, ...] = (
    "প্রতিদিন ছোট ছোট অগ্রগতিই একসময় বড় সাফল্যের জন্ম দেয়।",
    "কঠিন কাজ শুরু করার সেরা সময় হলো এখনই।",
    "ব্যর্থতা মানে থেমে যাওয়া নয়, বরং নতুনভাবে আরও বুদ্ধিমত্তার সাথে শুরু করা।",
    "মনোযোগ আর ধারাবাহিকতা প্রতিভাকেও ছাড়িয়ে যেতে পারে।",
    "নিজের ওপর বিশ্বাস রাখো—তোমার শেখার ক্ষমতাই তোমার সবচেয়ে বড় শক্তি।",
    "আজকের পরিশ্রমই আগামীকালের আত্মবিশ্বাস তৈরি করে।",
    "বড় লক্ষ্য অর্জনের জন্য প্রতিটি ঘণ্টার ছোট চেষ্টা মূল্যবান।",
    "ভুল থেকে ভয় পেয়ো না; প্রতিটি ভুল তোমাকে আরও দক্ষ করে তোলে।",
    "শান্ত মন দিয়ে ভাবলে জটিল সমস্যারও সহজ সমাধান পাওয়া যায়।",
    "সময়কে সম্মান করলে সময়ই তোমাকে সাফল্য এনে দেবে।",
    "অন্যের সাথে নয়, গতকালের নিজের সাথে প্রতিযোগিতা করো।",
    "একটু ধৈর্য আর নিয়মিত চর্চা যেকোনো কঠিন দক্ষতাকে সহজ করে দেয়।",
)

_QUOTES_EN: tuple[str, ...] = (
    "Small consistent steps every day build extraordinary results over time.",
    "Focus on progress, not perfection, and keep shipping forward.",
    "Discipline is choosing what you want most over what you want right now.",
    "Every complex problem breaks down cleanly when tackled one piece at a time.",
    "Consistency beats intensity when building skills that last.",
    "Your future self will thank you for the effort you put in today.",
    "Clarity comes from action, not overthinking.",
    "Stay curious, keep learning, and adapt faster than yesterday.",
    "Protect your focus—where attention goes, energy flows.",
    "Great engineering is simple design executed with patience.",
    "Turn obstacles into feedback, and feedback into momentum.",
    "Start where you are, use what you have, and improve one step daily.",
)


# ─────────────────────────────────────────────────────────────────
# Live Currency Converter (0 LLM)
# ─────────────────────────────────────────────────────────────────
def _fetch_usd_rates() -> dict[str, float] | None:
    now = time.time()
    with _FX_LOCK:
        cached = _FX_CACHE.get("rates")
        ts = float(_FX_CACHE.get("ts") or 0.0)
        if isinstance(cached, dict) and (now - ts) < _FX_TTL_SECONDS:
            return cached

    try:
        resp = httpx.get("https://open.er-api.com/v6/latest/USD", headers=_HEADERS, timeout=4.5)
        resp.raise_for_status()
        data = resp.json()
        rates = data.get("rates")
        if isinstance(rates, dict) and "USD" in rates:
            with _FX_LOCK:
                _FX_CACHE["ts"] = now
                _FX_CACHE["rates"] = rates
            return rates
    except Exception:
        pass

    with _FX_LOCK:
        cached = _FX_CACHE.get("rates")
        return cached if isinstance(cached, dict) else None


def _extract_currency_amount(text_norm: str) -> float:
    t = text_norm
    for w, num in _BN_SIMPLE_NUMS.items():
        t = re.sub(rf"(?<![a-zA-Z\u0980-\u09FF]){re.escape(w)}(?![a-zA-Z\u0980-\u09FF])", str(num), t)

    for word, mult in _BN_SCALE_WORDS:
        m = re.search(rf"(\d+(?:\.\d+)?)\s*{re.escape(word)}", t)
        if m:
            return float(m.group(1)) * mult
        if re.search(rf"(?<![0-9\u0980-\u09FF]){re.escape(word)}(?![\u0980-\u09FF])", t):
            return mult

    m_k = re.search(r"(\d+(?:\.\d+)?)\s*k\b", t, re.IGNORECASE)
    if m_k:
        return float(m_k.group(1)) * 1000.0

    m_num = re.search(r"(\d+(?:,\d{3})*(?:\.\d+)?)", t)
    if m_num:
        return float(m_num.group(1).replace(",", ""))
    return 1.0


def _find_currencies_in_order(text: str) -> list[str]:
    low = (text or "").lower()
    raw_orig = text or ""
    hits: list[tuple[int, str]] = []
    occupied: list[tuple[int, int]] = []

    for alias, code in _CURRENCY_ALIASES:
        # Guard bare 'try' so English verb 'try to...' does not match Turkish Lira unless numeric or explicit TRY
        if alias == "try":
            if "TRY" not in raw_orig and not re.search(r"(?:\d|\bto|\bin)\s+try\b|\btry\s+(?:to|in)\b", low):
                continue
        if alias in ("$", "€", "£", "₹", "৳", "¥"):
            for m in re.finditer(re.escape(alias), low):
                s, e = m.span()
                if not any(s < oe and e > os_ for os_, oe in occupied):
                    occupied.append((s, e))
                    hits.append((s, code))
        elif alias.isascii():
            for m in re.finditer(rf"\b{re.escape(alias)}\b", low):
                s, e = m.span()
                if not any(s < oe and e > os_ for os_, oe in occupied):
                    occupied.append((s, e))
                    hits.append((s, code))
        else:
            for m in re.finditer(rf"(?<![\u0980-\u09FFa-zA-Z]){re.escape(alias)}(?![\u0980-\u09FFa-zA-Z])", low):
                s, e = m.span()
                if not any(s < oe and e > os_ for os_, oe in occupied):
                    occupied.append((s, e))
                    hits.append((s, code))

    hits.sort(key=lambda x: x[0])
    ordered: list[str] = []
    for _, code in hits:
        if code not in ordered:
            ordered.append(code)
    return ordered


def convert_currency(text: str, lang: str = "bn") -> str:
    """Convert currencies or fetch today's FX rate using live no-key open.er-api.com."""
    norm = (text or "").translate(_BN_DIGIT_TRANS).strip()
    codes = _find_currencies_in_order(norm)
    if not codes:
        return (
            "কোন মুদ্রা রূপান্তর করব? যেমন: 100 USD to BDT।"
            if lang != "en"
            else "Specify currencies to convert, e.g. 100 USD to BDT."
        )

    src = codes[0]
    dst = codes[1] if len(codes) >= 2 else ("USD" if src == "BDT" else "BDT")
    amount = _extract_currency_amount(norm)

    rates = _fetch_usd_rates()
    if not rates or src not in rates or dst not in rates:
        return (
            "এই মুহূর্তে লাইভ কারেন্সি রেট আনা যায়নি। ইন্টারনেট সংযোগ পরীক্ষা করুন।"
            if lang != "en"
            else "Could not fetch live exchange rates right now. Please check your connection."
        )

    rate_src_to_dst = float(rates[dst]) / float(rates[src])
    converted = amount * rate_src_to_dst
    amt_str = f"{amount:g}"
    if abs(amount - round(amount)) < 1e-9 and amount >= 1000:
        amt_str = f"{int(round(amount)):,}"

    if lang == "en":
        return f"{amt_str} {src} = {converted:,.2f} {dst} (1 {src} = {rate_src_to_dst:,.2f} {dst})."
    return f"{amt_str} {src} = {converted:,.2f} {dst} (১ {src} = {rate_src_to_dst:,.2f} {dst})।"


# ─────────────────────────────────────────────────────────────────
# World Clock (Pure stdlib UTC + DST Rules, Windows-safe)
# ─────────────────────────────────────────────────────────────────
def _nth_weekday_of_month(year: int, month: int, weekday: int, nth: int) -> int:
    """Return day-of-month (1-based) for nth occurrence (weekday: Mon=0..Sun=6)."""
    first_wd = datetime(year, month, 1).weekday()
    offset = (weekday - first_wd) % 7
    return 1 + offset + (nth - 1) * 7


def _last_weekday_of_month(year: int, month: int, weekday: int) -> int:
    if month == 12:
        nxt = datetime(year + 1, 1, 1)
    else:
        nxt = datetime(year, month + 1, 1)
    last_day = nxt - timedelta(days=1)
    back = (last_day.weekday() - weekday) % 7
    return last_day.day - back


def _dst_offset_minutes(rule: str, utc_dt: datetime) -> int:
    y = utc_dt.year
    if rule == "eu":
        start_d = _last_weekday_of_month(y, 3, 6)
        end_d = _last_weekday_of_month(y, 10, 6)
        start = datetime(y, 3, start_d, 1, 0, tzinfo=timezone.utc)
        end = datetime(y, 10, end_d, 1, 0, tzinfo=timezone.utc)
        return 60 if start <= utc_dt < end else 0
    if rule == "us":
        start_d = _nth_weekday_of_month(y, 3, 6, 2)
        end_d = _nth_weekday_of_month(y, 11, 6, 1)
        start = datetime(y, 3, start_d, 7, 0, tzinfo=timezone.utc)
        end = datetime(y, 11, end_d, 6, 0, tzinfo=timezone.utc)
        return 60 if start <= utc_dt < end else 0
    if rule == "au":
        end_d = _nth_weekday_of_month(y, 4, 6, 1)
        start_d = _nth_weekday_of_month(y, 10, 6, 1)
        end_apr = datetime(y, 4, end_d, 2, 0, tzinfo=timezone.utc)
        start_oct = datetime(y, 10, start_d, 2, 0, tzinfo=timezone.utc)
        return 60 if (utc_dt < end_apr or utc_dt >= start_oct) else 0
    return 0


def _match_world_city(query: str) -> tuple[str, int, str] | None:
    q = (query or "").lower().strip()
    if not q:
        return None
    best: tuple[int, str, int, str] | None = None
    for name, base_min, rule, aliases in _WORLD_CITIES:
        for alias in aliases:
            al = alias.lower()
            matched = False
            if al.isascii():
                matched = bool(re.search(rf"\b{re.escape(al)}\b", q))
            else:
                matched = al in q
            if matched:
                if best is None or len(al) > best[0]:
                    best = (len(al), name, base_min, rule)
    if best:
        return best[1], best[2], best[3]
    return None


def get_world_time(city_query: str, lang: str = "bn", utc_now: datetime | None = None) -> str:
    """Return accurate local time for major cities worldwide without tzdata dependency."""
    match = _match_world_city(city_query)
    if match is None:
        return (
            "কোন শহরের সময় জানতে চান? যেমন: লন্ডন, নিউইয়র্ক, টোকিও বা দুবাই।"
            if lang != "en"
            else "Which city would you like the time for? e.g. London, New York, or Tokyo."
        )
    city_name, base_min, dst_rule = match
    now_utc = utc_now or datetime.now(timezone.utc)
    if now_utc.tzinfo is None:
        now_utc = now_utc.replace(tzinfo=timezone.utc)

    total_min = base_min + _dst_offset_minutes(dst_rule, now_utc)
    local_dt = now_utc + timedelta(minutes=total_min)
    sign = "+" if total_min >= 0 else "-"
    ah, am = divmod(abs(total_min), 60)
    offset_str = f"UTC{sign}{ah:02d}:{am:02d}"
    time_str = local_dt.strftime("%I:%M %p").lstrip("0")

    if lang == "en":
        day_str = local_dt.strftime("%A, %d %b %Y")
        return f"{city_name} time: {time_str} ({day_str}, {offset_str})."
    day_bn = _DAYS_BN[local_dt.weekday()]
    return f"{city_name}-এ এখন {time_str}, {day_bn}, {local_dt.strftime('%d/%m/%Y')} ({offset_str})।"


# ─────────────────────────────────────────────────────────────────
# Offline Date, Countdown, Day-of-Week & Age Calculator (0 LLM)
# ─────────────────────────────────────────────────────────────────
def _parse_explicit_date(text_norm: str, ref_now: datetime) -> datetime | None:
    low = text_norm.lower()

    # ISO YYYY-MM-DD or YYYY/MM/DD
    m_iso = re.search(r"\b(1[89]\d{2}|20\d{2}|21\d{2})[-/](\d{1,2})[-/](\d{1,2})\b", low)
    if m_iso:
        try:
            return datetime(int(m_iso.group(1)), int(m_iso.group(2)), int(m_iso.group(3)))
        except ValueError:
            pass

    # DD/MM/YYYY or DD-MM-YYYY
    m_dmy = re.search(r"\b(\d{1,2})[-/](\d{1,2})[-/](1[89]\d{2}|20\d{2}|21\d{2})\b", low)
    if m_dmy:
        try:
            return datetime(int(m_dmy.group(3)), int(m_dmy.group(2)), int(m_dmy.group(1)))
        except ValueError:
            pass

    # "15 august 1947" or "25 december" or "16 ডিসেম্বর ১৯৭১"
    month_pat = "|".join(sorted((re.escape(k) for k in _MONTHS_MAP), key=len, reverse=True))
    m_dm = re.search(rf"(\d{{1,2}})\s*({month_pat})(?:\s*(?:,)?\s*(1[89]\d{{2}}|20\d{{2}}|21\d{{2}}))?", low)
    if m_dm:
        day = int(m_dm.group(1))
        month = _MONTHS_MAP[m_dm.group(2)]
        year = int(m_dm.group(3)) if m_dm.group(3) else ref_now.year
        try:
            cand = datetime(year, month, day)
            if not m_dm.group(3) and cand.date() < ref_now.date():
                cand = datetime(ref_now.year + 1, month, day)
            return cand
        except ValueError:
            pass

    # "august 15, 2026" or "december 25"
    m_md = re.search(rf"({month_pat})\s*(\d{{1,2}})(?:\s*(?:,)?\s*(1[89]\d{{2}}|20\d{{2}}|21\d{{2}}))?", low)
    if m_md:
        month = _MONTHS_MAP[m_md.group(1)]
        day = int(m_md.group(2))
        year = int(m_md.group(3)) if m_md.group(3) else ref_now.year
        try:
            cand = datetime(year, month, day)
            if not m_md.group(3) and cand.date() < ref_now.date():
                cand = datetime(ref_now.year + 1, month, day)
            return cand
        except ValueError:
            pass

    return None


def _exact_age(dob: datetime, ref_now: datetime) -> tuple[int, int, int]:
    y = ref_now.year - dob.year
    m = ref_now.month - dob.month
    d = ref_now.day - dob.day
    if d < 0:
        prev_month_last = ref_now.replace(day=1) - timedelta(days=1)
        d += prev_month_last.day
        m -= 1
    if m < 0:
        m += 12
        y -= 1
    return max(0, y), max(0, m), max(0, d)


def calculate_date_info(text: str, lang: str = "bn", now: datetime | None = None) -> str:
    """Compute date offsets, day-of-week, age, or day countdowns completely offline."""
    ref = now or datetime.now()
    norm = (text or "").translate(_BN_DIGIT_TRANS).strip()
    low = norm.lower()

    # 1. Age calculation
    if any(w in low for w in ("age", "born", "birth", "dob", "বয়স", "বয়স", "জন্ম")):
        dob = _parse_explicit_date(norm, ref)
        if dob is not None and dob.date() <= ref.date():
            yy, mm, dd = _exact_age(dob, ref)
            if lang == "en":
                return f"Age for {dob.strftime('%d %b %Y')}: {yy} years, {mm} months, {dd} days."
            return f"জন্ম {dob.strftime('%d/%m/%Y')} হলে বয়স: {yy} বছর {mm} মাস {dd} দিন।"
        m_yr = re.search(r"\b(19\d{2}|20[0-2]\d)\b", low)
        if m_yr:
            yr = int(m_yr.group(1))
            if yr <= ref.year:
                years = ref.year - yr
                if lang == "en":
                    return f"If born in {yr}, approximate age in {ref.year} is {years} years."
                return f"{yr} সালে জন্ম হলে {ref.year} সালে বয়স প্রায় {years} বছর।"

    # 2. Relative date offset ("in 45 days", "45 দিন পর", "30 দিন আগে", "2 weeks ago")
    m_off = re.search(
        r"(?:(in|after|before)\s+)?(\d+)\s*(days?|weeks?|months?|years?|দিন|সপ্তাহ|মাস|বছর)(?:\s*(?:(পর|পরে|after|from now|later)|(আগে|ago|before|back))(?![a-zA-Z\u0980-\u09FF]))?",
        low,
    )
    has_rel_direction = any(
        w in low for w in ("পর", "পরে", "আগে", "after", "ago", "before", "from now", "later")
    ) or bool(re.search(r"\bin\s+\d+\s*(?:days?|weeks?|months?|years?)\b", low))
    if m_off and has_rel_direction and not any(w in low for w in ("until", "left", "বাকি")):
        n_val = int(m_off.group(2))
        unit = m_off.group(3)
        is_past = bool(
            (m_off.group(1) and m_off.group(1).lower() == "before")
            or m_off.group(5)
            or any(w in low for w in ("আগে", "ago", "before"))
        )
        sign = -1 if is_past else 1

        if unit.startswith(("week", "সপ্তাহ")):
            target_dt = ref + timedelta(days=sign * n_val * 7)
        elif unit.startswith(("month", "মাস")):
            target_dt = ref + timedelta(days=sign * n_val * 30)
        elif unit.startswith(("year", "বছর")):
            try:
                target_dt = ref.replace(year=ref.year + sign * n_val)
            except ValueError:
                target_dt = ref + timedelta(days=sign * n_val * 365)
        else:
            target_dt = ref + timedelta(days=sign * n_val)

        if lang == "en":
            return f"Date: {target_dt.strftime('%A, %d %B %Y')}."
        return f"তারিখটি হবে {_DAYS_BN[target_dt.weekday()]}, {target_dt.strftime('%d/%m/%Y')}।"

    # 3. Remaining days in current year/month
    if ("this year" in low or "এই বছর" in low) and any(w in low for w in ("left", "remaining", "days", "বাকি", "কত দিন")):
        end_yr = datetime(ref.year, 12, 31).date()
        days_left = (end_yr - ref.date()).days
        if lang == "en":
            return f"There are {days_left} days left in {ref.year}."
        return f"{ref.year} সালে আর {days_left} দিন বাকি আছে।"

    if ("this month" in low or "এই মাসে" in low or "এই মাস" in low) and any(w in low for w in ("left", "remaining", "days", "বাকি", "কত দিন")):
        if ref.month == 12:
            end_m = datetime(ref.year, 12, 31).date()
        else:
            end_m = (datetime(ref.year, ref.month + 1, 1) - timedelta(days=1)).date()
        days_left = (end_m - ref.date()).days
        if lang == "en":
            return f"There are {days_left} days left in this month."
        return f"এই মাসে আর {days_left} দিন বাকি আছে।"

    # 4. Countdown to explicit date or year ("until 2027", "until 25 december", "25 ডিসেম্বর কত দিন বাকি")
    target_date = _parse_explicit_date(norm, ref)
    if target_date is None:
        m_year_only = re.search(r"\b(20\d{2}|21\d{2})\b", low)
        if m_year_only and any(w in low for w in ("until", "till", "to", "left", "বাকি", "পর্যন্ত", "কত দিন")):
            target_date = datetime(int(m_year_only.group(1)), 1, 1)

    if target_date is not None:
        # Day-of-week query
        if any(w in low for w in ("what day", "which day", "কী বার", "কি বার", "কোন বার")):
            if lang == "en":
                return f"{target_date.strftime('%d %B %Y')} is/was a {target_date.strftime('%A')}."
            return f"{target_date.strftime('%d/%m/%Y')} হলো {_DAYS_BN[target_date.weekday()]}।"

        diff = (target_date.date() - ref.date()).days
        if diff >= 0:
            if lang == "en":
                return f"{diff} days until {target_date.strftime('%d %B %Y')}."
            return f"{target_date.strftime('%d/%m/%Y')} পর্যন্ত আর {diff} দিন বাকি আছে।"
        ago = abs(diff)
        if lang == "en":
            return f"{target_date.strftime('%d %B %Y')} was {ago} days ago."
        return f"{target_date.strftime('%d/%m/%Y')} ছিল {ago} দিন আগে।"

    return (
        "তারিখটি স্পষ্ট করে বলুন (যেমন: 45 দিন পর কী তারিখ বা how many days until 2027)।"
        if lang != "en"
        else "Please specify a date or offset (e.g. 'what date in 30 days' or 'days until 2027')."
    )


# ─────────────────────────────────────────────────────────────────
# Dictionary Lookup (Free dictionaryapi.dev, 0 LLM)
# ─────────────────────────────────────────────────────────────────
def _extract_dictionary_word(raw_text: str) -> str:
    s = (raw_text or "").strip(" \"'“”‘’?!।.,")
    s = re.sub(
        r"^(?:define|definition\s+of|meaning\s+of|what\s+does|what\s+is\s+the\s+meaning\s+of|dictionary)\s+",
        "",
        s,
        flags=re.IGNORECASE,
    ).strip()
    s = re.sub(
        r"\s*(?:mean|means|meaning|শব্দের\s+অর্থ\s+কী|শব্দের\s+অর্থ\s+কি|শব্দের\s+মানে\s+কী|শব্দের\s+মানে\s+কি|"
        r"অর্থ\s+কী|অর্থ\s+কি|মানে\s+কী|মানে\s+কি|শব্দের\s+অর্থ|এর\s+অর্থ)\s*$",
        "",
        s,
        flags=re.IGNORECASE,
    ).strip(" \"'“”‘’?!।.,")
    # Pick single ASCII English word if phrase has wrapper tokens
    m = re.fullmatch(r"[A-Za-z][A-Za-z\-]{0,40}", s)
    if m:
        return m.group(0)
    words = re.findall(r"\b[A-Za-z][A-Za-z\-]{1,35}\b", s)
    return words[-1] if len(words) == 1 else ""


def define_word(word_or_text: str, lang: str = "bn") -> str | None:
    """Look up English word definition via free dictionaryapi.dev; return None if unavailable."""
    word = _extract_dictionary_word(word_or_text)
    if not word:
        return None
    try:
        url = f"https://api.dictionaryapi.dev/api/v2/entries/en/{urllib.parse.quote(word.lower())}"
        resp = httpx.get(url, headers=_HEADERS, timeout=4.5)
        if resp.status_code != 200:
            return None
        payload = resp.json()
        if not isinstance(payload, list) or not payload:
            return None

        entry = payload[0]
        phonetic = (entry.get("phonetic") or "").strip()
        meanings = entry.get("meanings") or []
        if not meanings:
            return None

        m0 = meanings[0]
        pos = (m0.get("partOfSpeech") or "").strip()
        defs = m0.get("definitions") or []
        if not defs:
            return None
        defn = (defs[0].get("definition") or "").strip()
        example = (defs[0].get("example") or "").strip()
        syns = [str(s) for s in (m0.get("synonyms") or defs[0].get("synonyms") or [])[:4] if s]

        bn_meaning = ""
        if lang != "en":
            try:
                from core.app_settings import get_setting
                if get_setting("llm_provider", "auto") != "off":
                    from core.translator import translate_text
                    tr = translate_text(word, target_lang="bn")
                    if tr and tr.strip().lower() != word.lower() and not tr.startswith("["):
                        bn_meaning = tr.strip()
            except Exception:
                pass

        head = word
        if phonetic:
            head += f" ({phonetic})"
        if pos:
            head += f" [{pos}]"

        lines = [f"{head}: {defn}"]
        if bn_meaning:
            lines.append(f"বাংলা অর্থ: {bn_meaning}")
        if example and len(example) <= 120:
            lines.append(f"Example: \"{example}\"")
        if syns:
            lines.append(f"Synonyms: {', '.join(syns)}")
        return "\n".join(lines)
    except Exception:
        return None


# ─────────────────────────────────────────────────────────────────
# BMI Calculator (0 LLM)
# ─────────────────────────────────────────────────────────────────
def calculate_bmi(text: str, lang: str = "bn") -> str:
    """Compute BMI and WHO classification from Bangla/English weight & height."""
    norm = (text or "").translate(_BN_DIGIT_TRANS).lower().strip()

    weight_kg: float | None = None
    m_kg = re.search(r"(\d+(?:\.\d+)?)\s*(?:kg|kgs|kilogram|kilograms|কেজি)(?![a-zA-Z\u0980-\u09FF])", norm)
    if m_kg:
        weight_kg = float(m_kg.group(1))
    else:
        m_lb = re.search(r"(\d+(?:\.\d+)?)\s*(?:lb|lbs|pound|pounds|পাউন্ড)(?![a-zA-Z\u0980-\u09FF])", norm)
        if m_lb:
            weight_kg = float(m_lb.group(1)) * 0.45359237
        else:
            m_w = re.search(r"(?:weight|ওজন)\s*(?:is|হলো|হল|:)?\s*(\d+(?:\.\d+)?)", norm)
            if m_w:
                weight_kg = float(m_w.group(1))

    height_m: float | None = None
    m_ft_in = re.search(
        r"(\d+)\s*(?:ft|feet|foot|ফুট|')\s*(\d+(?:\.\d+)?)?\s*(?:in|inch|inches|ইঞ্চি|\")?",
        norm,
    )
    m_cm = re.search(r"(\d+(?:\.\d+)?)\s*(?:cm|সেমি|সেন্টিমিটার)(?![a-zA-Z\u0980-\u09FF])", norm)
    m_m = re.search(r"(\d+(?:\.\d+)?)\s*(?:(?<![a-z])m|meter|meters|মিটার)(?![a-zA-Z\u0980-\u09FF])", norm)

    if m_cm:
        height_m = float(m_cm.group(1)) / 100.0
    elif m_ft_in:
        ft = int(m_ft_in.group(1))
        inch = float(m_ft_in.group(2) or 0.0)
        height_m = (ft * 12.0 + inch) * 0.0254
    elif m_m:
        height_m = float(m_m.group(1))

    if not weight_kg or not height_m or weight_kg <= 0 or not (0.4 <= height_m <= 2.8):
        return (
            "BMI হিসাব করতে ওজন ও উচ্চতা দিন (যেমন: ওজন ৭০ কেজি উচ্চতা ৫ ফুট ৮ ইঞ্চি)।"
            if lang != "en"
            else "Provide weight and height to calculate BMI, e.g. BMI weight 70 kg height 5 ft 8 in."
        )

    bmi = weight_kg / (height_m ** 2)
    if bmi < 18.5:
        cat_en, cat_bn = "Underweight", "কম ওজন"
    elif bmi < 25.0:
        cat_en, cat_bn = "Normal weight", "স্বাভাবিক ওজন"
    elif bmi < 30.0:
        cat_en, cat_bn = "Overweight", "অতিরিক্ত ওজন"
    else:
        cat_en, cat_bn = "Obese", "স্থূলতা"

    if lang == "en":
        return f"Your BMI is {bmi:.1f} ({cat_en}) for {weight_kg:.1f} kg and {height_m:.2f} m."
    return f"আপনার BMI হলো {bmi:.1f} ({cat_bn}) — ওজন {weight_kg:.1f} কেজি, উচ্চতা {height_m:.2f} মিটার।"


# ─────────────────────────────────────────────────────────────────
# Security, Random, Quotes & Text Tools (0 LLM)
# ─────────────────────────────────────────────────────────────────
def generate_password(length: int = 16, copy: bool = True, lang: str = "bn") -> str:
    """Generate a cryptographically strong password and optionally copy it to clipboard."""
    n = max(8, min(64, int(length)))
    upper = string.ascii_uppercase
    lower = string.ascii_lowercase
    digits = string.digits
    symbols = "!@#$%&*_-+=?"
    all_chars = upper + lower + digits + symbols

    chars = [
        secrets.choice(upper),
        secrets.choice(lower),
        secrets.choice(digits),
        secrets.choice(symbols),
    ] + [secrets.choice(all_chars) for _ in range(n - 4)]

    # Fisher-Yates shuffle using secrets.randbelow
    for i in range(len(chars) - 1, 0, -1):
        j = secrets.randbelow(i + 1)
        chars[i], chars[j] = chars[j], chars[i]
    pwd = "".join(chars)

    copied = False
    if copy:
        try:
            import pyperclip
            pyperclip.copy(pwd)
            copied = True
        except Exception:
            copied = False

    if lang == "en":
        clip_note = " (copied to clipboard)" if copied else ""
        return f"Generated {n}-char password{clip_note}: {pwd}"
    clip_bn = " (ক্লিপবোর্ডে কপি করা হয়েছে)" if copied else ""
    return f"{n} অক্ষরের শক্তিশালী পাসওয়ার্ড তৈরি হয়েছে{clip_bn}: {pwd}"


def generate_uuid(copy: bool = True, lang: str = "bn") -> str:
    import uuid
    val = str(uuid.uuid4())
    copied = False
    if copy:
        try:
            import pyperclip
            pyperclip.copy(val)
            copied = True
        except Exception:
            copied = False
    if lang == "en":
        return f"UUID{' (copied)' if copied else ''}: {val}"
    return f"UUID{' (ক্লিপবোর্ডে কপি হয়েছে)' if copied else ''}: {val}"


def flip_coin(lang: str = "bn") -> str:
    heads = secrets.randbelow(2) == 0
    if lang == "en":
        return "Coin flip: Heads!" if heads else "Coin flip: Tails!"
    return "কয়েন টস: হেড (Heads)!" if heads else "কয়েন টস: টেইল (Tails)!"


def roll_dice(text: str = "", lang: str = "bn") -> str:
    norm = (text or "").translate(_BN_DIGIT_TRANS).lower()
    sides = 6
    m = re.search(r"\b(\d{1,3})\b", norm)
    if m:
        cand = int(m.group(1))
        if 2 <= cand <= 100:
            sides = cand
    val = secrets.randbelow(sides) + 1
    if lang == "en":
        return f"Dice roll (d{sides}): {val}."
    return f"ছক্কা চালানো হয়েছে (d{sides}): {val} উঠেছে।"


def random_number(text: str = "", lang: str = "bn") -> str:
    norm = (text or "").translate(_BN_DIGIT_TRANS)
    nums = [int(n) for n in re.findall(r"-?\d+", norm)]
    lo, hi = 1, 100
    if len(nums) >= 2:
        lo, hi = min(nums[0], nums[1]), max(nums[0], nums[1])
    elif len(nums) == 1:
        hi = max(1, abs(nums[0]))
    if lo == hi:
        val = lo
    else:
        val = lo + secrets.randbelow(hi - lo + 1)
    if lang == "en":
        return f"Random number ({lo} to {hi}): {val}."
    return f"{lo} থেকে {hi}-এর মধ্যে র‍্যান্ডম সংখ্যা: {val}।"


def get_motivational_quote(lang: str = "bn") -> str:
    pool = _QUOTES_EN if lang == "en" else _QUOTES_BN
    return pool[secrets.randbelow(len(pool))]


def count_words_text(text: str = "", from_clipboard: bool = False, lang: str = "bn") -> str:
    src = (text or "").strip()
    if from_clipboard or not src:
        try:
            import pyperclip
            src = pyperclip.paste() or ""
        except Exception:
            src = src or ""
    if not src.strip():
        return "Clipboard is empty." if lang == "en" else "ক্লিপবোর্ড খালি আছে।"

    words = len(src.split())
    chars = len(src)
    chars_no_sp = len(re.sub(r"\s+", "", src))
    lines = len(src.splitlines()) or 1
    if lang == "en":
        return f"Count: {words} words, {chars} chars ({chars_no_sp} without spaces), {lines} lines."
    return f"হিসাব: {words}টি শব্দ, {chars}টি অক্ষর (স্পেস ছাড়া {chars_no_sp}টি), {lines} লাইন।"


def transform_clipboard(mode: str, inline_text: str = "", lang: str = "bn") -> str:
    """Transform clipboard (or inline) text cleanly and copy result back to clipboard."""
    src = (inline_text or "").strip()
    if not src:
        try:
            import pyperclip
            src = pyperclip.paste() or ""
        except Exception:
            src = ""
    if not src:
        return "Clipboard is empty." if lang == "en" else "ক্লিপবোর্ড খালি আছে।"

    m = (mode or "upper").strip().lower()
    try:
        if m == "upper":
            out = src.upper()
        elif m == "lower":
            out = src.lower()
        elif m == "title":
            out = src.title()
        elif m == "reverse":
            out = src[::-1]
        elif m == "base64_encode":
            out = base64.b64encode(src.encode("utf-8")).decode("ascii")
        elif m == "base64_decode":
            out = base64.b64decode(src.strip().encode("ascii"), validate=True).decode("utf-8")
        else:
            return "Unknown text mode." if lang == "en" else "অজানা টেক্সট রূপান্তর মোড।"
    except Exception:
        return "Could not transform text." if lang == "en" else "টেক্সট রূপান্তর করা যায়নি।"

    try:
        import pyperclip
        pyperclip.copy(out)
    except Exception:
        pass

    preview = out[:140] + ("..." if len(out) > 140 else "")
    if lang == "en":
        return f"Copied transformed text: {preview}"
    return f"রূপান্তরিত টেক্সট ক্লিপবোর্ডে কপি হয়েছে: {preview}"


# ─────────────────────────────────────────────────────────────────
# Thread-safe Stopwatch Manager (0 LLM)
# ─────────────────────────────────────────────────────────────────
class StopwatchManager:
    """Simple thread-safe stopwatch supporting start, lap, status, and stop."""

    def __init__(self):
        self._lock = Lock()
        self._running = False
        self._start_t = 0.0
        self._laps: list[float] = []

    @staticmethod
    def _fmt(seconds: float) -> str:
        s_tot = max(0.0, seconds)
        mins, rem = divmod(s_tot, 60.0)
        hrs, mins = divmod(int(mins), 60)
        if hrs > 0:
            return f"{hrs:02d}:{mins:02d}:{rem:05.2f}"
        return f"{mins:02d}:{rem:05.2f}"

    def start(self, lang: str = "bn") -> str:
        with self._lock:
            self._start_t = time.monotonic()
            self._running = True
            self._laps = []
        return "Stopwatch started." if lang == "en" else "স্টপওয়াচ শুরু হয়েছে।"

    def lap(self, lang: str = "bn") -> str:
        with self._lock:
            if not self._running:
                return "Stopwatch is not running." if lang == "en" else "স্টপওয়াচ চালু নেই।"
            elapsed = time.monotonic() - self._start_t
            self._laps.append(elapsed)
            lap_no = len(self._laps)
        formatted = self._fmt(elapsed)
        if lang == "en":
            return f"Lap {lap_no}: {formatted}."
        return f"ল্যাপ {lap_no}: {formatted}।"

    def status(self, lang: str = "bn") -> str:
        with self._lock:
            if not self._running:
                return "Stopwatch is not running." if lang == "en" else "স্টপওয়াচ চালু নেই।"
            elapsed = time.monotonic() - self._start_t
        formatted = self._fmt(elapsed)
        if lang == "en":
            return f"Stopwatch elapsed: {formatted}."
        return f"স্টপওয়াচ চলছে: {formatted}।"

    def stop(self, lang: str = "bn") -> str:
        with self._lock:
            if not self._running:
                return "Stopwatch is not running." if lang == "en" else "স্টপওয়াচ চালু নেই।"
            elapsed = time.monotonic() - self._start_t
            laps_count = len(self._laps)
            self._running = False
            self._laps = []
        formatted = self._fmt(elapsed)
        if lang == "en":
            lap_part = f" ({laps_count} laps)" if laps_count else ""
            return f"Stopwatch stopped at {formatted}{lap_part}."
        lap_bn = f" ({laps_count}টি ল্যাপ)" if laps_count else ""
        return f"স্টপওয়াচ থামানো হয়েছে: {formatted}{lap_bn}।"
