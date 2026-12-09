# -*- coding: utf-8 -*-
"""
Algora 2.0 — Productivity Tool (Zero-LLM Timers, Reminders, Notes & Todos)
Thread-safe persistent notes/todos (data/notes.json) + background threading.Timer manager.
"""

from datetime import datetime, timedelta
import json
import os
import re
from threading import Lock, Timer
from typing import Callable

from config import DATA_DIR

NOTES_FILE = os.path.join(DATA_DIR, "notes.json")

_store_lock = Lock()
_BN_DIGIT_TRANS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")

_BOUNDARY_L = r"(?<![a-zA-Z0-9_\u0980-\u09FF])"
_BOUNDARY_R = r"(?![a-zA-Z0-9_\u0980-\u09FF])"

_TASK_DATE_RE = re.compile(
    rf"{_BOUNDARY_L}"
    r"(?:"
    r"(?P<d2>আগামী\s+পরশুর?|পরশুর|পরশু|day\s+after\s+tomorrow|porshu)"
    r"|(?P<d1>আগামীকালের|আগামীকাল|কালকের|কালকে|কাল|tomorrow's|tomorrow|kalker|kalke|kal)"
    r"|(?P<d0>আজকের|আজকে|আজ|today's|todays|today|ajker|ajke|aj)"
    r")"
    rf"{_BOUNDARY_R}",
    re.IGNORECASE,
)

_TASK_PERIOD_RE = re.compile(
    rf"{_BOUNDARY_L}"
    r"(?:"
    r"(?P<am>ভোরের|ভোরে|ভোর|সকালের|সকালে|সকাল|morning|sokale?)"
    r"|(?P<pm_noon>দুপুরের|দুপুরে|দুপুর|noon|afternoon|dupure?)"
    r"|(?P<pm>বিকালের|বিকালে|বিকাল|বিকেলের|বিকেলে|বিকেল|সন্ধ্যায়|সন্ধ্যায়|সন্ধ্যার|সন্ধ্যা|evening|bikale?|sh?ondha)"
    r"|(?P<night>রাতের|রাতে|রাত|tonight|night|rat(?:er|e)?)"
    r")"
    rf"{_BOUNDARY_R}",
    re.IGNORECASE,
)

_BN_TIME_SUFFIX = rf"(?:টার\s+দিকে|এর\s+দিকে|টার\s+সময়|টার\s+সময়|টায়|টায়|টা|বাজে|এ|তে){_BOUNDARY_R}"
_BN_CLOCK_UNAMBIGUOUS = rf"(?:টার\s+দিকে|টার\s+সময়|টার\s+সময়|টায়|টায়|বাজে){_BOUNDARY_R}(?:\s+(?:এ|তে){_BOUNDARY_R})?"
_BN_PERIOD_WORD = r"(?:ভোরের|ভোরে|ভোর|সকালের|সকালে|সকাল|দুপুরের|দুপুরে|দুপুর|বিকালের|বিকালে|বিকাল|বিকেলের|বিকেলে|বিকেল|সন্ধ্যায়|সন্ধ্যায়|সন্ধ্যার|সন্ধ্যা|রাতের|রাতে|রাত)"

_TIME_HHMM_RE = re.compile(
    rf"(?<![0-9a-zA-Z\u0980-\u09FF])(?:at\s+)?([0-2]?\d)\s*:\s*([0-5]\d)"
    rf"(?:\s*(am|pm|a\.m\.|p\.m\.){_BOUNDARY_R})?"
    rf"(?:\s*{_BN_TIME_SUFFIX})?(?![0-9a-zA-Z])",
    re.IGNORECASE,
)
_TIME_SARE_RE = re.compile(
    rf"{_BOUNDARY_L}সা[ড়ড়]ে\s+([0-1]?\d)(?:\s*{_BN_TIME_SUFFIX})?(?![0-9])",
    re.IGNORECASE,
)
_TIME_AMPM_RE = re.compile(
    rf"{_BOUNDARY_L}(?:at\s+)?([0-1]?\d)\s*(am|pm|a\.m\.|p\.m\.){_BOUNDARY_R}",
    re.IGNORECASE,
)
_TIME_AT_H_RE = re.compile(
    r"(?<![a-zA-Z0-9_])at\s+([0-2]?\d)"
    r"(?![a-zA-Z0-9_\u0980-\u09FF]|\s*(?:min|minute|minutes|sec|second|seconds|hour|hours|hr|hrs|day|days|task|tasks|item|items|book|books|file|files|page|pages|%|percent))",
    re.IGNORECASE,
)
_TIME_PERIOD_BN_RE = re.compile(
    rf"{_BOUNDARY_L}{_BN_PERIOD_WORD}\s+([0-1]?\d)\s*{_BN_TIME_SUFFIX}(?![0-9])",
    re.IGNORECASE,
)
_TIME_BN_SUFFIX_RE = re.compile(
    rf"(?<![0-9a-zA-Z\u0980-\u09FF])([0-2]?\d)\s*{_BN_CLOCK_UNAMBIGUOUS}(?![0-9])",
    re.IGNORECASE,
)

_TASK_INTRO_RE = re.compile(
    r"(?:টাস্ক|টাক্স|টেক্সট|টেক্স|শিডিউল|সিডিউল|কাজ)(?:\s*টা|\s*টি|টা|টি)?\s+(?:হচ্ছে|হলো|হল|হবে|:)\s*(?:(?:যে|লাইক)\s+)*(.+)",
    re.IGNORECASE,
)
_TASK_CMD_RE = re.compile(
    r"(?:"
    r"(?:এটার\s+|এটা\s+)?(?:একটা|একটি|নতুন)?\s*(?:টাস্ক|টাক্স|টেক্সট|টেক্স|শিডিউল|সিডিউল|todo|কাজ)(?:\s*টা|\s*টি|\s*এ|ে|\s+তে)?\s*"
    r"(?:মেক\s+করো|মেক\s+কর|মেক|বানাও|বানিয়ে\s+দাও|তৈরি\s+করো|তৈরি|যোগ\s+করো|যোগ|অ্যাড\s+করো|অ্যাড|এড\s+করো|এড|সেট\s+করো|সেট|রাখো|লেখো|দাও|করো|তে\s+রাখো|তে\s+যোগ\s+করো)"
    r"|(?:এটা|এটার)?\s*(?:মেক\s+করো|বানাও|তৈরি\s+করো|সেট\s+করো|সেভ\s+করো|যোগ\s+করো)"
    r"|(?:please\s+)?(?:add|make|create|set|new)\s+(?:a\s+|an\s+)?(?:todo|to\s+do|task|schedule)(?:\s*:\s*|\s+(?:for|to|about|that)\b)?"
    r"|(?:ekta\s+)?(?:task|schedule)\s+(?:make\s+koro|banao|add\s+koro|set\s+koro|make|add)"
    r"|(?:todo|task|schedule)\s*:"
    r")",
    re.IGNORECASE,
)


def _load_store() -> dict:
    if os.path.exists(NOTES_FILE):
        try:
            with open(NOTES_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                data.setdefault("notes", [])
                data.setdefault("todos", [])
                return data
        except Exception:
            pass
    return {"notes": [], "todos": []}


def _save_store_unlocked(data: dict):
    os.makedirs(DATA_DIR, exist_ok=True)
    tmp = f"{NOTES_FILE}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    os.replace(tmp, NOTES_FILE)


def _normalize_todo(item: dict, fallback_id: int) -> dict:
    if not isinstance(item, dict):
        title = str(item or "").strip()
        return {
            "id": fallback_id,
            "title": title,
            "text": title,
            "due_date": None,
            "due_time": None,
            "due_at": None,
            "done": False,
            "reminded": False,
            "time": datetime.now().strftime("%Y-%m-%d %H:%M"),
        }
    title = str(item.get("title") or item.get("text") or "").strip()
    due_date = item.get("due_date") or None
    due_time = item.get("due_time") or None
    due_at = item.get("due_at") or (f"{due_date} {due_time}" if due_date and due_time else None)
    return {
        "id": int(item.get("id") or fallback_id),
        "title": title,
        "text": title,
        "due_date": due_date,
        "due_time": due_time,
        "due_at": due_at,
        "done": bool(item.get("done", False)),
        "reminded": bool(item.get("reminded", False)),
        "time": str(item.get("time") or datetime.now().strftime("%Y-%m-%d %H:%M")),
    }


def _ensure_normalized_unlocked(data: dict) -> list[dict]:
    raw_todos = data.get("todos", [])
    used_ids = {int(t["id"]) for t in raw_todos if isinstance(t, dict) and t.get("id")}
    nxt = max(used_ids, default=0) + 1
    normalized: list[dict] = []
    for t in raw_todos:
        if isinstance(t, dict) and t.get("id"):
            normalized.append(_normalize_todo(t, int(t["id"])))
        else:
            normalized.append(_normalize_todo(t, nxt))
            nxt += 1
    data["todos"] = normalized
    return normalized


def format_due_label(item: dict, lang: str = "bn", now: datetime | None = None) -> str:
    """Format a task's due_date / due_time into a concise human label."""
    due_date = item.get("due_date")
    due_time = item.get("due_time")
    if not due_date and not due_time:
        return ""
    now = now or datetime.now()
    today_s = now.strftime("%Y-%m-%d")
    tmrw_s = (now + timedelta(days=1)).strftime("%Y-%m-%d")

    date_lbl = ""
    if due_date == today_s:
        date_lbl = "Today" if lang == "en" else "আজ"
    elif due_date == tmrw_s:
        date_lbl = "Tomorrow" if lang == "en" else "কাল"
    elif due_date:
        date_lbl = due_date

    time_lbl = ""
    if due_time:
        try:
            dt_t = datetime.strptime(due_time, "%H:%M")
            time_lbl = dt_t.strftime("%I:%M %p").lstrip("0")
        except ValueError:
            time_lbl = due_time

    if date_lbl and time_lbl:
        return f"{date_lbl} {time_lbl}"
    return date_lbl or time_lbl


def _remove_spans(text: str, spans: list[tuple[int, int]]) -> str:
    if not spans:
        return text
    merged: list[tuple[int, int]] = []
    for s, e in sorted(spans):
        if s < e:
            if merged and s <= merged[-1][1]:
                merged[-1] = (merged[-1][0], max(merged[-1][1], e))
            else:
                merged.append((s, e))
    parts: list[str] = []
    cur = 0
    for s, e in merged:
        if cur < s:
            parts.append(text[cur:s])
        parts.append(" ")
        cur = e
    if cur < len(text):
        parts.append(text[cur:])
    return "".join(parts)


def parse_task_command(raw_text: str, now: datetime | None = None) -> dict:
    """Parse structured task title, due_date, due_time, and due_at from Bangla/Banglish/English text."""
    now = now or datetime.now()
    try:
        from utils.nlp import strip_leading_interrupt_prefix
        work = strip_leading_interrupt_prefix(raw_text)
    except Exception:
        work = (raw_text or "").strip()
    work = " ".join((work or "").split())
    if not work:
        return {"title": "", "due_date": None, "due_time": None, "due_at": None, "due_display": ""}

    norm = work.translate(_BN_DIGIT_TRANS)

    offset_days: int | None = None
    date_spans: list[tuple[int, int]] = []
    m_date = _TASK_DATE_RE.search(norm)
    if m_date:
        if m_date.group("d2"):
            offset_days = 2
        elif m_date.group("d1"):
            offset_days = 1
        else:
            offset_days = 0
        date_spans.append((m_date.start(), m_date.end()))

    period: str | None = None
    period_spans: list[tuple[int, int]] = []
    m_per = _TASK_PERIOD_RE.search(norm)
    if m_per:
        for key in ("am", "pm_noon", "pm", "night"):
            if m_per.group(key):
                period = key
                break
        period_spans.append((m_per.start(), m_per.end()))

    hour: int | None = None
    minute: int = 0
    ampm: str | None = None
    time_spans: list[tuple[int, int]] = []

    for pat, kind in (
        (_TIME_HHMM_RE, "hhmm"),
        (_TIME_SARE_RE, "sare"),
        (_TIME_AMPM_RE, "ampm"),
        (_TIME_AT_H_RE, "at_h"),
        (_TIME_PERIOD_BN_RE, "period_bn"),
        (_TIME_BN_SUFFIX_RE, "bn_suf"),
    ):
        m_t = pat.search(norm)
        if not m_t:
            continue
        h_cand = int(m_t.group(1))
        m_cand = 30 if kind == "sare" else (int(m_t.group(2)) if kind == "hhmm" else 0)
        ap_cand = None
        if kind == "hhmm" and m_t.group(3):
            ap_cand = m_t.group(3).replace(".", "").lower()
        elif kind == "ampm":
            ap_cand = m_t.group(2).replace(".", "").lower()

        limit_h = 12 if kind in ("sare", "ampm", "period_bn") or ap_cand else 23
        if 0 <= h_cand <= limit_h and 0 <= m_cand <= 59 and not (ap_cand and h_cand == 0):
            hour, minute, ampm = h_cand, m_cand, ap_cand
            time_spans.append((m_t.start(), m_t.end()))
            break

    due_date: str | None = None
    due_time: str | None = None
    due_at: str | None = None

    if hour is not None:
        resolved_offset = offset_days
        if ampm == "am":
            hour = 0 if hour == 12 else hour
        elif ampm == "pm":
            hour = 12 if hour == 12 else (hour + 12)
        elif hour >= 13:
            pass
        elif period == "am":
            hour = 0 if hour == 12 else hour
        elif period == "pm_noon":
            hour = 12 if hour == 12 else (hour + 12 if 1 <= hour <= 5 else hour)
        elif period == "pm":
            hour = 12 if hour == 12 else (hour + 12 if 1 <= hour <= 11 else hour)
        elif period == "night":
            if 5 <= hour <= 11:
                hour += 12
            elif hour == 12:
                hour = 0
            if resolved_offset is None and hour in (0, 1, 2, 3, 4) and now.hour >= 12:
                resolved_offset = 1
        else:
            # Ambiguous 1..12 without am/pm or Bangla period hint
            if resolved_offset is None or resolved_offset == 0:
                base_day = now.date()
                h_am = hour % 12
                h_pm = h_am + 12
                cand_am = datetime.combine(base_day, datetime.min.time()).replace(hour=h_am, minute=minute)
                cand_pm = datetime.combine(base_day, datetime.min.time()).replace(hour=h_pm, minute=minute)
                if cand_am > now:
                    hour = h_am
                elif cand_pm > now:
                    hour = h_pm
                elif resolved_offset is None:
                    hour = h_am
                    resolved_offset = 1
                else:
                    hour = h_pm
            else:
                hour = (hour + 12) if 1 <= hour <= 6 else (12 if hour == 12 else hour)

        if resolved_offset is None:
            resolved_offset = 0
            cand_dt = datetime.combine(now.date(), datetime.min.time()).replace(hour=hour, minute=minute)
            if cand_dt <= now:
                resolved_offset = 1

        target_date = now.date() + timedelta(days=resolved_offset)
        due_date = target_date.strftime("%Y-%m-%d")
        due_time = f"{hour:02d}:{minute:02d}"
        due_at = f"{due_date} {due_time}"
    elif offset_days is not None:
        due_date = (now.date() + timedelta(days=offset_days)).strftime("%Y-%m-%d")

    # Clean title extraction while leaving counts/phrases without clock time intact
    spans_to_strip = list(date_spans) + list(time_spans)
    if hour is not None:
        spans_to_strip.extend(period_spans)
    cleaned = _remove_spans(work, spans_to_strip)
    cleaned = " ".join(cleaned.split())

    m_intro = _TASK_INTRO_RE.search(cleaned)
    if m_intro:
        cleaned = m_intro.group(1).strip()

    cleaned = _TASK_CMD_RE.sub(" ", cleaned)
    cleaned = " ".join(cleaned.split())

    dangling = (
        "এখন", "যে", "লাইক", "এটার", "এটা", "এর দিকে", "দিকে", "এর", "এ", "তে",
        "for", "to", "about", "that", "at", "on", "and", "please",
    )
    changed = True
    while changed and cleaned:
        changed = False
        cleaned = cleaned.strip(" ,।.?:-—!")
        low = cleaned.lower()
        for tok in sorted(dangling, key=len, reverse=True):
            if low == tok or low.startswith(tok + " "):
                cleaned = cleaned[len(tok):].strip()
                changed = True
                break
        low = cleaned.lower()
        for tok in sorted(dangling, key=len, reverse=True):
            if low == tok or low.endswith(" " + tok):
                cleaned = cleaned[:-len(tok)].strip()
                changed = True
                break

    title = " ".join(cleaned.strip(" ,।.?:-—!").split())
    due_display = format_due_label({"due_date": due_date, "due_time": due_time}, lang="bn", now=now)
    return {
        "title": title,
        "due_date": due_date,
        "due_time": due_time,
        "due_at": due_at,
        "due_display": due_display,
    }


# ── Notes & Todos ─────────────────────────────────────────────────
def add_note(text: str, lang: str = "bn") -> str:
    content = (text or "").strip()
    if not content:
        return "কী নোট লিখব?" if lang != "en" else "What should I note?"
    with _store_lock:
        data = _load_store()
        data["notes"].append({
            "text": content,
            "time": datetime.now().strftime("%Y-%m-%d %H:%M"),
        })
        data["notes"] = data["notes"][-50:]
        _save_store_unlocked(data)
    return "সেভ করেছি।" if lang != "en" else "Saved."


def list_notes(lang: str = "bn") -> str:
    with _store_lock:
        notes = list(_load_store().get("notes", []))
    if not notes:
        return "কোনো নোট সেভ করা নেই।" if lang != "en" else "No saved notes."
    header = "সেভ করা নোটসমূহ:" if lang != "en" else "Saved notes:"
    lines = [header]
    for idx, item in enumerate(notes[-10:], 1):
        lines.append(f"{idx}. {item.get('text', '')} ({item.get('time', '')})")
    return "\n".join(lines)


def clear_notes(lang: str = "bn") -> str:
    with _store_lock:
        data = _load_store()
        data["notes"] = []
        _save_store_unlocked(data)
    return "মুছে দিয়েছি।" if lang != "en" else "Cleared."


def delete_note(index_or_text: str, lang: str = "bn") -> str:
    """Delete one saved note by 1-based index, 'last'/'শেষ', or matching substring."""
    with _store_lock:
        data = _load_store()
        notes = list(data.get("notes", []))
        if not notes:
            return "কোনো নোট সেভ করা নেই।" if lang != "en" else "No saved notes."

        q = (index_or_text or "").translate(_BN_DIGIT_TRANS).strip().lower()
        del_idx: int | None = None
        if not q or q in ("last", "latest", "শেষ", "শেষের", "শেষেরটা", "শেষটা"):
            del_idx = len(notes) - 1
        elif q.isdigit():
            idx = int(q) - 1
            if 0 <= idx < len(notes):
                del_idx = idx
        else:
            for idx in range(len(notes) - 1, -1, -1):
                if q in str(notes[idx].get("text", "")).lower():
                    del_idx = idx
                    break

        if del_idx is None:
            return "মিলে এমন কোনো নোট পাওয়া যায়নি।" if lang != "en" else "No matching note found."

        removed = notes.pop(del_idx)
        data["notes"] = notes
        _save_store_unlocked(data)

    txt = str(removed.get("text", ""))[:40]
    return f"নোট মুছে দিয়েছি: {txt}" if lang != "en" else f"Deleted note: {txt}"


def get_todos() -> list[dict]:
    """Return normalized list of stored todos safely."""
    with _store_lock:
        data = _load_store()
        return [_normalize_todo(t, idx + 1) for idx, t in enumerate(data.get("todos", []))]


def add_todo_structured(
    text: str,
    lang: str = "bn",
    due_date: str | None = None,
    due_time: str | None = None,
    now: datetime | None = None,
) -> tuple[str, dict | None]:
    """Parse task title/due date/time cleanly, persist it, and return (reply, task_dict)."""
    ref_now = now or datetime.now()
    parsed = parse_task_command(text, now=ref_now)
    title = parsed["title"]
    if not title:
        msg = "কোন কাজটা যোগ করব?" if lang != "en" else "What task should I add?"
        return msg, None

    eff_date = due_date if due_date is not None else parsed["due_date"]
    eff_time = due_time if due_time is not None else parsed["due_time"]
    if eff_time and not eff_date:
        eff_date = ref_now.date().strftime("%Y-%m-%d")
    eff_at = f"{eff_date} {eff_time}" if (eff_date and eff_time) else None

    with _store_lock:
        data = _load_store()
        todos = _ensure_normalized_unlocked(data)
        next_id = max((int(t.get("id", 0)) for t in todos), default=0) + 1
        task = {
            "id": next_id,
            "title": title,
            "text": title,
            "due_date": eff_date,
            "due_time": eff_time,
            "due_at": eff_at,
            "done": False,
            "reminded": False,
            "time": ref_now.strftime("%Y-%m-%d %H:%M"),
        }
        todos.append(task)
        data["todos"] = todos[-50:]
        _save_store_unlocked(data)

    if lang == "en":
        return "Saved.", task
    return "সেভ করেছি।", task


def add_todo(
    text: str,
    lang: str = "bn",
    due_date: str | None = None,
    due_time: str | None = None,
    now: datetime | None = None,
) -> str:
    reply, _ = add_todo_structured(text, lang=lang, due_date=due_date, due_time=due_time, now=now)
    return reply


def list_todos(lang: str = "bn", pending_only: bool = False) -> str:
    todos = get_todos()
    if pending_only:
        todos = [t for t in todos if not t.get("done")]
        if not todos:
            return "বাকি কোনো টাস্ক নেই! সব শেষ হয়েছে।" if lang != "en" else "No pending tasks left."
        header = "আপনার বাকি টাস্কসমূহ:" if lang != "en" else "Your pending tasks:"
    else:
        if not todos:
            return "টাস্ক লিস্ট খালি।" if lang != "en" else "Your todo list is empty."
        header = "আপনার টাস্ক লিস্ট:" if lang != "en" else "Your Todo list:"
    lines = [header]
    for idx, item in enumerate(todos[-12:], 1):
        mark = "✓" if item.get("done") else "○"
        lbl = format_due_label(item, lang=lang)
        due_part = f" ({lbl})" if lbl else ""
        lines.append(f"{idx}. {mark} {item.get('title', '')}{due_part}")
    return "\n".join(lines)


def complete_todo_with_id(index_or_text: str, lang: str = "bn") -> tuple[str, int | None]:
    q = (index_or_text or "").translate(_BN_DIGIT_TRANS).strip().lower()
    with _store_lock:
        data = _load_store()
        todos = _ensure_normalized_unlocked(data)
        if not todos:
            msg = "কোনো টাস্ক নেই।" if lang != "en" else "No todos found."
            return msg, None
        if q.isdigit():
            idx = int(q) - 1
            if 0 <= idx < len(todos):
                todos[idx]["done"] = True
                _save_store_unlocked(data)
                tid = int(todos[idx]["id"])
                msg = "Done." if lang == "en" else "করেছি।"
                return msg, tid
        for item in reversed(todos):
            if not item.get("done") and (not q or q in item.get("title", "").lower()):
                item["done"] = True
                _save_store_unlocked(data)
                tid = int(item["id"])
                msg = "Done." if lang == "en" else "করেছি।"
                return msg, tid
    msg = "মিলে এমন কোনো পেন্ডিং টাস্ক পাইনি।" if lang != "en" else "No matching pending todo found."
    return msg, None


def complete_todo(index_or_text: str, lang: str = "bn") -> str:
    reply, _ = complete_todo_with_id(index_or_text, lang=lang)
    return reply


def toggle_todo(task_id_or_index: int, by_id: bool = True) -> bool:
    """Toggle a todo's done status cleanly by id (default) or 1-based index."""
    with _store_lock:
        data = _load_store()
        todos = _ensure_normalized_unlocked(data)
        target = None
        if by_id:
            for item in todos:
                if int(item["id"]) == int(task_id_or_index):
                    target = item
                    break
        else:
            idx = int(task_id_or_index) - 1
            if 0 <= idx < len(todos):
                target = todos[idx]
        if target is None:
            return False
        target["done"] = not bool(target.get("done"))
        _save_store_unlocked(data)
        return True


def delete_todo(index_or_text: str | int, lang: str = "bn", by_id: bool = False) -> tuple[str, int | None]:
    """Delete a todo by task id, 1-based index, or matching title substring."""
    with _store_lock:
        data = _load_store()
        todos = _ensure_normalized_unlocked(data)
        if not todos:
            return ("কোনো টাস্ক নেই।" if lang != "en" else "No todos found."), None
        del_idx: int | None = None
        if by_id:
            tid_q = int(index_or_text)
            for idx, item in enumerate(todos):
                if int(item["id"]) == tid_q:
                    del_idx = idx
                    break
        else:
            q = str(index_or_text or "").translate(_BN_DIGIT_TRANS).strip().lower()
            if q.isdigit():
                cand = int(q) - 1
                if 0 <= cand < len(todos):
                    del_idx = cand
            elif q:
                for idx in range(len(todos) - 1, -1, -1):
                    if q in todos[idx].get("title", "").lower():
                        del_idx = idx
                        break
                if del_idx is None and len(q) >= 4:
                    q_trim = q.rstrip("র").strip()
                    for idx in range(len(todos) - 1, -1, -1):
                        t_low = todos[idx].get("title", "").lower()
                        if (q_trim and q_trim in t_low) or any(
                            tok in t_low for tok in q_trim.split() if len(tok) >= 4
                        ):
                            del_idx = idx
                            break
        if del_idx is None:
            msg = "মুছে ফেলার মতো কোনো টাস্ক পাইনি।" if lang != "en" else "No matching task found to delete."
            return msg, None
        removed = todos.pop(del_idx)
        data["todos"] = todos
        _save_store_unlocked(data)
        tid = int(removed["id"])
        msg = "Deleted." if lang == "en" else "মুছে দিয়েছি।"
        return msg, tid


def delete_todo_by_id(task_id: int) -> bool:
    _, tid = delete_todo(task_id, by_id=True)
    return tid is not None


def clear_completed_todos(lang: str = "bn") -> str:
    """Remove all completed todos."""
    with _store_lock:
        data = _load_store()
        todos = _ensure_normalized_unlocked(data)
        kept = [t for t in todos if not t.get("done")]
        removed = len(todos) - len(kept)
        if removed == 0:
            return "সম্পন্ন হওয়া কোনো টাস্ক নেই।" if lang != "en" else "No completed tasks to clear."
        data["todos"] = kept
        _save_store_unlocked(data)
    return "মুছে দিয়েছি।" if lang != "en" else "Cleared."


def _mark_task_reminded(task_id: int) -> bool:
    """Mark task as reminded if it still exists and is still pending; return True if should notify."""
    with _store_lock:
        data = _load_store()
        todos = _ensure_normalized_unlocked(data)
        for item in todos:
            if int(item["id"]) == int(task_id):
                if item.get("done") or item.get("reminded"):
                    return False
                item["reminded"] = True
                _save_store_unlocked(data)
                return True
    return False


# ── Timer / Reminder Parsing & Manager ────────────────────────────
_BN_NUM_WORDS = {
    "এক": 1, "দুই": 2, "তিন": 3, "চার": 4, "পাঁচ": 5,
    "ছয়": 6, "ছয়": 6, "সাত": 7, "আট": 8, "নয়": 9, "নয়": 9,
    "দশ": 10, "পনেরো": 15, "বিশ": 20, "ত্রিশ": 30, "চল্লিশ": 40, "পঞ্চাশ": 50,
}


def parse_timer_command(text: str) -> tuple[int, str] | None:
    """Parse duration in seconds and optional reminder label from Bangla/English text."""
    t = (text or "").translate(_BN_DIGIT_TRANS).lower().strip()
    for word, val in _BN_NUM_WORDS.items():
        t = re.sub(rf"(?<!\w){re.escape(word)}(?!\w)", str(val), t)

    m = re.search(
        r"(\d+)\s*(?:(hour|hours|hr|hrs|ঘণ্টা|ঘন্টা)|(minute|minutes|min|mins|মিনিট|মিনিটের)|(second|seconds|sec|secs|সেকেন্ড|সেকেন্ডের))",
        t,
    )
    if not m:
        return None

    num = int(m.group(1))
    if num <= 0:
        return None
    if m.group(2):
        seconds = num * 3600
    elif m.group(3):
        seconds = num * 60
    else:
        seconds = num

    # Extract optional label after "for" / "to" / "পর মনে করিয়ে দিও"
    label = ""
    after = t[m.end():].strip()
    after = re.sub(
        r"^(?:(?:এর|ের|পর|পরে|timer|টাইমার|set করো|সেট করো|দাও|করো|লাগাও|মনে করিয়ে দিও|মনে করিয়ে দাও|remind me to|remind me|for|to)\s*)+",
        "",
        after,
    ).strip()
    if after and after not in ("timer", "টাইমার", "সেট করো", "set", "লাগাও", "দাও"):
        label = after

    return seconds, label


def parse_alarm_time(raw_text: str, now: datetime | None = None) -> tuple[int, str, str] | None:
    """Parse clock alarm phrases using structured date/time parser -> (delay_seconds, display_clock, label)."""
    ref_now = now or datetime.now()
    parsed = parse_task_command(raw_text, now=ref_now)
    due_at = parsed.get("due_at")
    if not due_at:
        return None
    try:
        due_dt = datetime.strptime(due_at, "%Y-%m-%d %H:%M")
    except ValueError:
        return None
    delay = max(1, int((due_dt - ref_now).total_seconds()))
    display_clock = due_dt.strftime("%I:%M %p").lstrip("0")

    lbl = (parsed.get("title") or "").strip()
    lbl = re.sub(
        r"\b(?:set\s+an?\s+alarm|set\s+alarm|wake\s+me\s+up|alarm|remind\s+me|for|to|at)\b|"
        r"(?:অ্যালার্ম|এলার্ম|অ্যালারম|সেট\s+করো|সেট|দাও|বাজাও|লাগাও|ডেকো|জন্য|টা|টি)",
        " ",
        lbl,
        flags=re.IGNORECASE,
    )
    lbl = " ".join(lbl.split()).strip(" ,।.?:-!")
    full_label = f"Alarm ({display_clock})" + (f" - {lbl}" if lbl else "")
    return delay, display_clock, full_label


class TimerManager:
    """Manages active background timers/reminders and scheduled task notifications."""

    def __init__(self, on_done: Callable[[str], None] | None = None):
        self._lock = Lock()
        self._timers: dict[int, dict] = {}
        self._task_timers: dict[int, Timer] = {}
        self._next_id = 1
        self.on_done = on_done

    def schedule_due_task(self, task_id: int, title: str, due_at: str, lang: str = "bn") -> bool:
        """Schedule a one-shot background voice reminder for a due task (1s..48h ahead)."""
        try:
            due_dt = datetime.strptime(due_at, "%Y-%m-%d %H:%M")
        except Exception:
            return False
        delay = (due_dt - datetime.now()).total_seconds()
        if not (1.0 <= delay <= 48 * 3600):
            return False

        def _fire_task():
            with self._lock:
                self._task_timers.pop(int(task_id), None)
            if not _mark_task_reminded(int(task_id)):
                return
            from core.app_settings import get_honorific
            h = get_honorific("en" if lang == "en" else "bn")
            msg = (
                f"Task reminder, {h}: {title}"
                if lang == "en"
                else f"মনে করিয়ে দিচ্ছি, {h}, এখন আপনার টাস্কের সময় হয়েছে: {title}"
            )
            if self.on_done:
                try:
                    self.on_done(msg)
                except Exception:
                    pass

        with self._lock:
            prev = self._task_timers.pop(int(task_id), None)
            if prev is not None:
                prev.cancel()
            timer = Timer(delay, _fire_task)
            timer.daemon = True
            self._task_timers[int(task_id)] = timer
            timer.start()
        return True

    def cancel_task_reminder(self, task_id: int):
        """Cancel any scheduled reminder timer for task_id."""
        with self._lock:
            prev = self._task_timers.pop(int(task_id), None)
        if prev is not None:
            prev.cancel()

    def restore_task_reminders(self, lang: str = "bn") -> int:
        """Restore upcoming background reminders for pending tasks persisted in notes.json."""
        count = 0
        for item in get_todos():
            if item.get("done") or item.get("reminded") or not item.get("due_at"):
                continue
            if self.schedule_due_task(int(item["id"]), item.get("title", ""), item["due_at"], lang=lang):
                count += 1
        return count

    def set_timer(self, seconds: int, label: str = "", lang: str = "bn") -> str:
        seconds = max(1, min(int(seconds), 24 * 3600))
        with self._lock:
            tid = self._next_id
            self._next_id += 1
            fire_at = datetime.now().timestamp() + seconds

            def _fire():
                with self._lock:
                    self._timers.pop(tid, None)
                from core.app_settings import get_honorific
                h = get_honorific("en" if lang == "en" else "bn")
                msg = (
                    f"Reminder, {h}: {label}" if (label and lang == "en")
                    else (f"মনে করিয়ে দিচ্ছি, {h}: {label}" if label
                          else (f"Timer finished, {h}!" if lang == "en" else f"টাইমার শেষ হয়েছে, {h}!"))
                )
                if self.on_done:
                    try:
                        self.on_done(msg)
                    except Exception:
                        pass

            timer = Timer(seconds, _fire)
            timer.daemon = True
            self._timers[tid] = {
                "id": tid,
                "timer": timer,
                "label": label or f"Timer #{tid}",
                "fire_at": fire_at,
            }
            timer.start()

        if lang == "en":
            return "Timer set."
        return "সেট করেছি।"

    def list_timers(self, lang: str = "bn") -> str:
        now = datetime.now().timestamp()
        with self._lock:
            active = list(self._timers.values())
        if not active:
            return "No active timers." if lang == "en" else "কোনো চালু টাইমার নেই।"
        lines = ["Active timers:" if lang == "en" else "চালু টাইমার:"]
        for item in active:
            rem = max(0, int(item["fire_at"] - now))
            lines.append(f"• {item['label']} — {self._fmt_duration(rem, lang)}")
        return "\n".join(lines)

    def cancel_all(self, lang: str = "bn") -> str:
        with self._lock:
            count = len(self._timers)
            for item in self._timers.values():
                item["timer"].cancel()
            self._timers.clear()
        if count == 0:
            return "No active timers." if lang == "en" else "কোনো চালু টাইমার নেই।"
        return "Cancelled." if lang == "en" else "বাতিল করেছি।"

    def _fmt_duration(self, seconds: int, lang: str) -> str:
        if seconds >= 3600:
            h, rem = divmod(seconds, 3600)
            m = rem // 60
            if lang == "en":
                return f"{h}h {m}m" if m else f"{h}h"
            return f"{h} ঘণ্টা {m} মিনিট" if m else f"{h} ঘণ্টা"
        if seconds >= 60:
            m, s = divmod(seconds, 60)
            if lang == "en":
                return f"{m}m {s}s" if s else f"{m}m"
            return f"{m} মিনিট {s} সেকেন্ড" if s else f"{m} মিনিট"
        return f"{seconds}s" if lang == "en" else f"{seconds} সেকেন্ড"
