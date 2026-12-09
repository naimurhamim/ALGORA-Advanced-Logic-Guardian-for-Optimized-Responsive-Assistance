# -*- coding: utf-8 -*-
"""
Algora 2.0 — Zero-LLM Rule Engine & Linked Multi-Step Workflow Parser
Handles STT phonetic/typo normalization, regex memory extraction,
complex multi-app linked workflows in Bangla, Banglish, and English
(YouTube Playlist -> Window Minimize -> Folder File Search -> WhatsApp File/Text Send,
App+Type, Site+Scroll, Chained clauses), and Zero-LLM conversational replies.
"""

import random
import re
import time

from tools.calculator import _normalize_expression
from tools.productivity import parse_timer_command
from utils.logger import log
from utils.nlp import detect_intent, extract_target

_SHORT_ACKS: dict[str, tuple[str, str]] = {
    "open": ("খুলে দিয়েছি।", "Opened."),
    "close": ("বন্ধ করেছি।", "Closed."),
    "play": ("চালিয়ে দিয়েছি।", "Playing."),
    "search": ("খুঁজে দিয়েছি।", "Searching."),
    "done": ("করেছি।", "Done."),
    "ok": ("হয়েছে।", "Done."),
    "saved": ("সেভ করেছি।", "Saved."),
    "set": ("সেট করেছি।", "Set."),
    "deleted": ("মুছে দিয়েছি।", "Deleted."),
    "cancelled": ("বাতিল করেছি।", "Cancelled."),
    "stopped": ("থামিয়েছি।", "Stopped."),
    "remembered": ("মনে রেখেছি।", "Noted."),
    "reloaded": ("রিলোড করেছি।", "Reloaded."),
}


def short_ack(kind: str, lang: str = "bn") -> str:
    """Return an ultra-concise natural Bangla/English action confirmation without repeating the command."""
    bn, en = _SHORT_ACKS.get(kind, _SHORT_ACKS["done"])
    return en if lang == "en" else bn


# ── STT Phonetic & Common Typo Fixes (0 tokens) ───────────────────
_PHONETIC_FIXES = [
    ("স্কুল বন্ধ করো", "scroll বন্ধ করো"),
    ("স্কুল বন্ধ", "scroll বন্ধ"),
    ("স্কুল করো", "scroll করো"),
    ("স্ক্রল বন্ধ", "scroll বন্ধ"),
    ("গুড়", "গুগল"),
    ("বিপ্লব", "github"),
    ("লোভী মিউজিক", "lofi music"),
    ("লফি মিউজিক", "lofi music"),
    ("লোফি মিউজিক", "lofi music"),
    ("অ্যালগোরা", "আলগোরা"),
    ("এলগোরা", "আলগোরা"),
    ("আলগরা", "আলগোরা"),
    ("palylist", "playlist"),
    ("paly list", "playlist"),
    ("play list", "playlist"),
    ("প্লে লিস্ট", "প্লেলিস্ট"),
    ("মিনিমাইস", "মিনিমাইজ"),
    ("হোয়াটস আপ", "হোয়াটসঅ্যাপ"),
    ("হোয়াটসঅ্যাপ এ", "হোয়াটসঅ্যাপে"),
    ("ডাউনলোডস", "ডাউনলোড"),
    ("মাই গিটার", "my github"),
    ("গিটার লিংক", "গিটহাব লিংক"),
    ("গীতা লিংক", "গিটহাব লিংক"),
    ("টেপটা ক্লোজ", "ট্যাবটা ক্লোজ"),
    ("টেপ ক্লোজ", "ট্যাব ক্লোজ"),
    ("টেপটা বন্ধ", "ট্যাবটা বন্ধ"),
    ("ডাস্ট রিমুভ", "টাস্ক রিমুভ"),
    ("টেক্সট রিমুভ", "টাস্ক রিমুভ"),
]

_REGEX_PHONETIC_FIXES = [
    (re.compile(r"\bmy\s+guitar\b", re.IGNORECASE), "my github"),
    (re.compile(r"\bopen\s+(?:my\s+)?guitar(?:\s+link)?\b", re.IGNORECASE), "open my github"),
]

_APP_ALIASES = {
    "নোটপ্যাড": "notepad", "নোট প্যাড": "notepad", "notepad": "notepad", "notepd": "notepad",
    "ক্যালকুলেটর": "calculator", "calculator": "calculator", "calc": "calculator",
    "হোয়াটসঅ্যাপ": "WhatsApp", "whatsapp": "WhatsApp", "wp": "WhatsApp",
    "স্পটিফাই": "spotify", "spotify": "spotify",
    "ভিএস কোড": "vscode", "vs code": "vscode", "vscode": "vscode",
    "ডিসকর্ড": "discord", "discord": "discord",
    "টেলিগ্রাম": "telegram", "telegram": "telegram",
    "পেইন্ট": "paint", "paint": "paint",
    "ওয়ার্ড": "word", "word": "word",
    "এক্সেল": "excel", "excel": "excel",
    "ক্রোম": "chrome", "chrome": "chrome",
}

_SITE_ALIASES = {
    "ফেসবুক": "facebook", "ফেসবুকে": "facebook", "facebook": "facebook", "fb": "facebook",
    "ইউটিউব": "youtube", "ইউটিউবে": "youtube", "youtube": "youtube", "yt": "youtube",
    "ইনস্টাগ্রাম": "instagram", "instagram": "instagram",
    "জিমেইল": "gmail", "gmail": "gmail",
    "গুগল": "google", "গুগলে": "google", "google": "google",
    "হোয়াটসঅ্যাপ": "whatsapp", "whatsapp": "whatsapp",
    "গিটহাব": "github", "github": "github",
}

_GARBAGE_MEM_WORDS = {"আমার", "তুমি", "সাথে", "আমি", "কি", "কী", "me", "you", "my", "it", "this"}


def correct_stt(text: str) -> str:
    """Apply deterministic STT phonetic & typo normalization BEFORE routing/intent detection."""
    if not text:
        return text
    out = text
    for wrong, right in _PHONETIC_FIXES:
        pattern = re.compile(re.escape(wrong), re.IGNORECASE)
        if pattern.search(out):
            out = pattern.sub(right, out)
            log(f"[STT fix] '{wrong}' -> '{right}'", "DEBUG")
    for pat, repl in _REGEX_PHONETIC_FIXES:
        if pat.search(out):
            out = pat.sub(repl, out)
            log(f"[STT fix] regex -> '{repl}'", "DEBUG")
    try:
        from core.speech_corrector import normalize_fuzzy_command
        norm_out, changed = normalize_fuzzy_command(out)
        if changed and norm_out:
            log(f"[STT fuzzy] '{out}' -> '{norm_out}'", "DEBUG")
            out = norm_out
    except Exception:
        pass
    return out


# ── Zero-LLM Regex Memory Extractor ───────────────────────────────
def _slug(s: str) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")
    return cleaned[:24] or f"item_{int(time.time()) % 10000}"


def parse_memory_fact(content: str) -> tuple[str, str, str] | None:
    """Extract (category, key, value) locally via regex without any LLM call."""
    raw = (content or "").strip()
    if not raw or raw in _GARBAGE_MEM_WORDS:
        return None

    m = re.match(r"^(?:আমার নাম|my name is|i am called|i'm|call me)\s+(.+)$", raw, re.IGNORECASE)
    if m:
        val = m.group(1).strip(" .।")
        if val and val.lower() not in _GARBAGE_MEM_WORDS:
            return ("identity", "name", val)

    m = re.match(r"^(?:আমার বয়স|my age is|i am)\s+(\d+(?:\s*years?)?)", raw, re.IGNORECASE)
    if m:
        return ("identity", "age", m.group(1).strip())

    m = re.match(r"^(?:আমি|i live in|my city is|আমার বাড়ি)\s+(.+?)\s*(?:এ থাকি|তে থাকি|থাকি)?$", raw, re.IGNORECASE)
    if m and ("থাকি" in raw or "live in" in raw.lower() or "city" in raw.lower() or "বাড়ি" in raw):
        val = m.group(1).strip(" .।")
        if val and val.lower() not in _GARBAGE_MEM_WORDS:
            return ("identity", "city", val)

    m = re.match(r"^(?:আমি)\s+(.+?)\s+(?:এ পড়ি|তে পড়ি|এ কাজ করি|তে কাজ করি)$", raw)
    if m:
        val = m.group(1).strip(" .।")
        if val:
            cat = "projects" if "কাজ" in raw else "identity"
            key = "work" if "কাজ" in raw else "school"
            return (cat, key, val)

    m = re.match(r"^(?:আমি|i am working on|my project is)\s+(.+?)\s*(?:প্রজেক্টে কাজ করছি|project এ কাজ করছি|নিয়ে কাজ করছি)?$", raw, re.IGNORECASE)
    if m and ("প্রজেক্ট" in raw or "project" in raw.lower() or "working on" in raw.lower()):
        val = m.group(1).strip(" .।")
        if val and val.lower() not in _GARBAGE_MEM_WORDS:
            return ("projects", "current", val)

    m = re.match(r"^(?:আমার প্রিয়|my fav(?:orite|ourite)?)\s+(.+?)\s+(?:হলো|is|:)\s+(.+)$", raw, re.IGNORECASE)
    if m:
        item, val = m.group(1).strip(), m.group(2).strip(" .।")
        if item and val and val.lower() not in _GARBAGE_MEM_WORDS:
            return ("preferences", f"favorite_{_slug(item)}", val)

    m = re.match(r"^(?:আমি|i)\s+(.+?)\s+(?:পছন্দ করি|ভালোবাসি|খুব পছন্দ করি)$", raw, re.IGNORECASE)
    if not m:
        m = re.match(r"^(?:i (?:really )?(?:like|love|enjoy|prefer))\s+(.+)$", raw, re.IGNORECASE)
    if m:
        val = m.group(1).strip(" .।")
        if val and val.lower() not in _GARBAGE_MEM_WORDS:
            return ("preferences", f"like_{_slug(val)}", val)

    url_m = re.search(r"https?://[^\s\"'<>)\]]+", raw, re.IGNORECASE)
    if url_m:
        url = url_m.group(0).rstrip(".,;\"'")
        rem = (raw[:url_m.start()] + " " + raw[url_m.end():]).strip()
        rem = re.sub(r"^(?:eta|এটা)\s+", "", rem, flags=re.IGNORECASE)
        m_lbl = re.search(
            r"(?:eta|এটা|called|named)\s+([a-zA-Z0-9\u0980-\u09FF][a-zA-Z0-9\u0980-\u09FF\s_-]{1,40}?)"
            r"(?:\s+(?:project|প্রজেক্ট|er|এর|website|ওয়েবসাইট|site|সাইট|link|url)|$)",
            rem,
            flags=re.IGNORECASE,
        )
        if not m_lbl:
            m_lbl = re.search(
                r"\bfor\s+([a-zA-Z0-9\u0980-\u09FF][a-zA-Z0-9\u0980-\u09FF\s_-]{1,35}?)(?:\s+(?:website|site|link)|$)",
                rem,
                flags=re.IGNORECASE,
            )
        label = (m_lbl.group(1) if m_lbl else "").strip(" :,-\"'।")
        if not label:
            host = re.sub(r"^https?://(?:www\.)?", "", url, flags=re.IGNORECASE).split("/")[0]
            label = host.split(".")[0].title() if host else "Saved Site"
        return ("bookmarks", _slug(label), f"{label} | {url}")

    return ("notes", f"note_{int(time.time()) % 100000}", raw[:200])


# ── Multi-Step Rule-Based Plan Parser (0 LLM Tokens!) ─────────────
def _step(num: int, tool: str, desc: str, params: dict, critical: bool = True) -> dict:
    return {
        "step": num,
        "tool": tool,
        "description": desc,
        "parameters": params,
        "critical": critical,
    }


def _extract_folder_hint(text: str) -> str:
    tl = (text or "").lower()
    checks = [
        (("downloads", "download", "ডাউনলোড"), "downloads"),
        (("documents", "document", "docs", "ডকুমেন্টস", "ডকুমেন্ট"), "documents"),
        (("desktop", "ডেস্কটপ"), "desktop"),
        (("screenshots", "screenshot", "স্ক্রিনশট"), "screenshots"),
        (("pictures", "picture", "photos", "পিকচার্স", "ছবি"), "pictures"),
        (("music", "মিউজিক"), "music"),
        (("videos", "video", "ভিডিও"), "videos"),
    ]
    for keys, norm in checks:
        if any(k in tl for k in keys):
            return norm
    return "downloads"


def _clean_filename_query(raw_part: str) -> str:
    """Extract clean filename query from a Bangla/Banglish/English file phrase."""
    s = (raw_part or "").strip()
    if not s:
        return ""

    # 1. Explicit quoted filename wins immediately: omuk "report" file ta -> report
    qm = re.search(r"[\"'“”‘’]([^\"'“”‘’]{1,120})[\"'“”‘’]", s)
    if qm:
        return qm.group(1).strip()

    # 2. Strip leading folder/navigation clause
    s = re.sub(
        r"^.*?(?:downloads?|ডাউনলোড|documents?|ডকুমেন্টস?|desktop|ডেস্কটপ|pictures?|পিকচার্স|screenshots?|স্ক্রিনশট|music|videos?)"
        r"\s*(?:folder|ফোল্ডারে|ফোল্ডার)?\s*(?:এ\s*ঢুকে|তে\s*ঢুকে|ঢুকে|ey\s*dhuke|e\s*dhuke|dhuke|theke|থেকে|হতে|গিয়ে|giye|খুলে|khule|open\s*kore)?\s*",
        "",
        s,
        flags=re.IGNORECASE,
    ).strip()

    # 3. Strip leading filler determiners ("amar", "omuk", "the", "my", etc.)
    changed = True
    while changed:
        changed = False
        new_s = re.sub(
            r"^(?:amar|আমার|my|the|a|an|omuk|অমুক|oi|ঐ|সেই|এই|named|নামের)\s+",
            "",
            s,
            flags=re.IGNORECASE,
        ).strip()
        if new_s != s:
            s = new_s
            changed = True

    # 4. Strip trailing file nouns ("file ta", "ফাইলটা", "নামের ফাইল", etc.)
    s = re.sub(
        r"\s*(?:নামের\s*)?(?:file\s*ta|file\s*ti|files?|ফাইলটা|ফাইলটি|ফাইল|document|ডকুমেন্ট)\s*$",
        "",
        s,
        flags=re.IGNORECASE,
    ).strip(" ,।.?!\"'“”‘’")

    return s


def _clean_contact_name(raw_contact: str) -> str:
    c = (raw_contact or "").strip(" ,।.?!\"'“”‘’")
    c = re.sub(
        r"^(?:whatsapp|হোয়াটসঅ্যাপে|হোয়াটসঅ্যাপ|wp)?\s*(?:খুলে|khule|open\s+kore|ওপেন\s+করে|এ|তে|ey|e|on|in|to)?\s*",
        "",
        c,
        flags=re.IGNORECASE,
    ).strip()
    c = re.sub(r"(?:\s+কে|কে|\s+ke)$", "", c, flags=re.IGNORECASE).strip(" ,")
    return c


_FILE_INDICATORS = (
    "file", "ফাইল", "ফাইলটা", "ফাইলটি", "folder", "ফোল্ডার", "ফোল্ডারে",
    "download", "downloads", "ডাউনলোড", "document", "documents", "ডকুমেন্ট",
    "desktop", "ডেস্কটপ", "picture", "pictures", "ছবি",
    ".pdf", ".doc", ".docx", ".png", ".jpg", ".jpeg", ".zip", ".pptx", ".xlsx", ".txt", ".csv", ".mp4", ".mp3",
)


def _try_whatsapp_file_clause(text: str, lang: str = "bn", step_num: int = 1) -> tuple[list[dict], str] | None:
    """Parse Bangla, Banglish, or English WhatsApp file-sending clause (0 LLM tokens)."""
    t = (text or "").strip()
    tl = t.lower()
    if not any(w in tl for w in ("whatsapp", "হোয়াটসঅ্যাপ", "wp")):
        return None
    if not any(ind in tl for ind in _FILE_INDICATORS):
        return None
    if not any(v in tl for v in ("send", "share", "attach", "pathao", "pathiye", "পাঠাও", "পাঠিয়ে", "পাঠা", "সেন্ড")):
        return None

    folder = _extract_folder_hint(t)
    filename = ""
    contact = ""

    # Order 1 (English): "send assignment.pdf from downloads to Karim on whatsapp"
    m_en = re.match(
        r"^(?:open\s+whatsapp\s+(?:and\s+)?)?(?:send|share|attach)\s+(.+?)\s+"
        r"(?:from\s+(?:my\s+|the\s+)?([a-zA-Z]+(?:\s+folder)?)\s+)?to\s+(.+?)"
        r"(?:\s+(?:on|in|via)\s+(?:whatsapp|wp))?\s*[.!?]*$",
        t,
        flags=re.IGNORECASE,
    )
    if m_en:
        filename = _clean_filename_query(m_en.group(1))
        if m_en.group(2):
            folder = _extract_folder_hint(m_en.group(2))
        contact = _clean_contact_name(m_en.group(3))

    # Order 2 (Banglish / Bangla — Folder & File BEFORE WhatsApp + Contact):
    # e.g. "amar download folder ey dhuke omuk 'report' file ta whatsapp khule Alex ke send koro"
    # e.g. "ডাউনলোড ফোল্ডার থেকে cv ফাইলটা হোয়াটসঅ্যাপে রহিমকে পাঠাও"
    if not (filename and contact):
        m_bf = re.match(
            r"^(.*?)(?:whatsapp|হোয়াটসঅ্যাপে|হোয়াটসঅ্যাপ|wp)\s*"
            r"(?:খুলে|khule|open\s+kore|ওপেন\s+করে|এ|তে|ey|e|on|in)?\s*"
            r"(.+?)(?:\s+কে|কে|\s+ke)\s*(?:ফাইলটা\s+|ফাইল\s+|file\s+ta\s+|file\s+)?"
            r"(?:send\s*koro|send\s*kore\s*dao|pathiye\s*dao|pathao|পাঠিয়ে\s*দাও|পাঠাও|পাঠা|সেন্ড\s*করো|send)\s*[.।!]*$",
            t,
            flags=re.IGNORECASE,
        )
        if m_bf and m_bf.group(1).strip():
            filename = _clean_filename_query(m_bf.group(1))
            contact = _clean_contact_name(m_bf.group(2))

    # Order 3 (Banglish / Bangla — WhatsApp + Contact BEFORE Folder & File):
    # e.g. "হোয়াটসঅ্যাপে রহিমকে ডাউনলোড ফোল্ডার থেকে cv ফাইলটা পাঠাও"
    if not (filename and contact):
        m_wf = re.match(
            r"^(?:whatsapp|হোয়াটসঅ্যাপে|হোয়াটসঅ্যাপ|wp)\s*"
            r"(?:খুলে|khule|open\s+kore|ওপেন\s+করে|এ|তে|ey|e|on|in)?\s*"
            r"(.+?)(?:\s+কে|কে|\s+ke)\s+(.+?)\s*"
            r"(?:send\s*koro|send\s*kore\s*dao|pathiye\s*dao|pathao|পাঠিয়ে\s*দাও|পাঠাও|পাঠা|সেন্ড\s*করো|send)\s*[.।!]*$",
            t,
            flags=re.IGNORECASE,
        )
        if m_wf:
            contact = _clean_contact_name(m_wf.group(1))
            filename = _clean_filename_query(m_wf.group(2))

    if not filename or not contact:
        return None

    step_obj = _step(
        step_num,
        "whatsapp_send_file",
        f"Send '{filename}' from {folder} to {contact} on WhatsApp",
        {"contact": contact, "filename": filename, "folder": folder},
    )
    reply = short_ack("done", "en" if lang == "en" else "bn")
    return [step_obj], reply


def _try_whatsapp_plan(text: str, lang: str) -> tuple[list[dict], str] | None:
    if _try_whatsapp_file_clause(text, lang) is not None:
        return None

    t = text.strip()
    tl = t.lower()
    if not any(w in tl for w in ("whatsapp", "হোয়াটসঅ্যাপ", "wp")):
        return None
    if not any(w in tl for w in ("মেসেজ", "message", "msg", "পাঠাও", "পাঠা", "লিখে", "send", "say")):
        return None

    contact = ""
    message = ""

    m = re.search(
        r"(?:whatsapp|হোয়াটসঅ্যাপে|হোয়াটসঅ্যাপ|wp)\s*(?:এ|তে|on)?\s*(.+?)\s*(?:কে|to)\s+(.+?)\s*(?:লিখে\s*)?(?:মেসেজ\s*পাঠাও|message\s*পাঠাও|মেসেজ\s*দাও|পাঠাও|পাঠা|বলো)$",
        t,
        flags=re.IGNORECASE,
    )
    if m:
        contact = m.group(1).strip(" ,")
        message = m.group(2).strip(" \"'“”")
    else:
        m2 = re.search(
            r"(?:send\s+(?:a\s+)?(?:whatsapp\s+)?message\s+to|message)\s+(.+?)\s+(?:on\s+whatsapp\s+)?(?:saying|that|:)\s+(.+)$",
            t,
            flags=re.IGNORECASE,
        )
        if m2:
            contact = m2.group(1).strip(" ,")
            message = m2.group(2).strip(" \"'“”")

    if not contact or not message:
        return None

    steps = [
        _step(1, "open_app", "Opening WhatsApp", {"app_name": "WhatsApp"}),
        _step(2, "wait", "Waiting for WhatsApp", {"seconds": 2.5}, critical=False),
        _step(3, "hotkey", "Focus search", {"keys": "ctrl+f"}),
        _step(4, "wait", "Search ready", {"seconds": 0.5}, critical=False),
        _step(5, "type_text", f"Search {contact}", {"text": contact}),
        _step(6, "wait", "Wait results", {"seconds": 1.0}, critical=False),
        _step(7, "press_key", "Open chat", {"key": "enter"}),
        _step(8, "wait", "Chat ready", {"seconds": 0.7}, critical=False),
        _step(9, "type_text", "Type message", {"text": message}),
        _step(10, "press_key", "Send message", {"key": "enter"}),
    ]
    return steps, short_ack("done", "en" if lang == "en" else "bn")


def _try_open_app_and_type_plan(text: str, lang: str) -> tuple[list[dict], str] | None:
    t = text.strip()
    m = re.match(
        r"^(.+?)\s+(?:খুলে|ওপেন করে|চালু করে|open kore|khule)\s+(?:তারপর\s+|এবার\s+|তাতে\s+)?(.+?)\s*(?:লিখো|লিখ|লেখো|টাইপ করো|টাইপ কর|type koro|likho)$",
        t,
        flags=re.IGNORECASE,
    )
    if not m:
        m = re.match(
            r"^(?:open|launch|start)\s+(.+?)\s+(?:and\s+(?:then\s+)?(?:type|write))\s+(.+)$",
            t,
            flags=re.IGNORECASE,
        )
    if not m:
        return None

    app_raw = m.group(1).strip().lower()
    payload = m.group(2).strip(" \"'“”")
    app_name = None
    for alias, norm in _APP_ALIASES.items():
        if alias in app_raw:
            app_name = norm
            break
    if not app_name or not payload:
        return None

    is_calc = app_name.lower() in ("calculator", "calc")
    typed_text = _normalize_expression(payload) if is_calc else payload
    if is_calc and not typed_text:
        typed_text = payload

    steps = [
        _step(1, "open_app", f"Opening {app_name}", {"app_name": app_name}),
        _step(2, "wait", f"{app_name} ready", {"seconds": 1.2}, critical=False),
        _step(3, "type_text", f"Typing into {app_name}", {"text": typed_text}),
    ]
    if is_calc:
        steps.append(_step(4, "press_key", "Calculate", {"key": "enter"}, critical=False))

    return steps, short_ack("ok", "en" if lang == "en" else "bn")


def _try_site_scroll_plan(text: str, lang: str) -> tuple[list[dict], str] | None:
    t = text.strip()
    tl = t.lower()
    if not any(w in tl for w in ("scroll", "স্ক্রল")):
        return None

    site = None
    for alias, norm in _SITE_ALIASES.items():
        if alias in tl:
            site = norm
            break
    if not site:
        return None

    direction = "up" if any(w in tl for w in ("উপরে", "up")) else "down"

    t_num = tl.translate(str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789"))
    sec_m = re.search(r"(\d+(?:\.\d+)?)\s*(?:সেকেন্ড|sec|second|seconds|s)\b", t_num)
    duration = min(20.0, float(sec_m.group(1))) if sec_m else None

    use_open = bool(duration is not None or any(w in tl for w in ("খুলে", "open", "গিয়ে", "এ গিয়ে", "তে গিয়ে")))
    steps = []
    idx = 1
    if use_open and any(w in tl for w in ("খুলে", "open")) or duration is not None:
        steps.append(_step(idx, "open_site", f"Opening {site}", {"site": site}))
        idx += 1
        steps.append(_step(idx, "wait", "Page load", {"seconds": 2.5}, critical=False))
        idx += 1
    else:
        steps.append(_step(idx, "switch_tab", f"Switch to {site}", {"name": site}))
        idx += 1
        steps.append(_step(idx, "wait", "Tab focus", {"seconds": 0.5}, critical=False))
        idx += 1

    steps.append(_step(idx, "scroll_continuous", f"Scroll {direction}", {"direction": direction}))
    idx += 1

    if duration is not None:
        steps.append(_step(idx, "wait", f"Wait {duration}s", {"seconds": duration}, critical=False))
        idx += 1
        steps.append(_step(idx, "scroll_stop", "Stop scroll", {}))
    return steps, short_ack("done", "en" if lang == "en" else "bn")


def _normalize_banglish_clause(clause: str) -> str:
    """Normalize common Banglish action verbs inside a single clause so detect_intent matches cleanly."""
    c = clause.strip()
    cl = c.lower()
    if re.fullmatch(r"(?:window\s+)?minimize(?:\s+kore|\s+koro)?|মিনিমাইজ(?:\s+করে|\s+করো)?", cl):
        return "minimize window"
    if re.fullmatch(r"(?:window\s+)?maximize(?:\s+kore|\s+koro)?|ম্যাক্সিমাইজ(?:\s+করে|\s+করো)?", cl):
        return "maximize window"
    c = re.sub(r"\b(?:bondho\s+koro|bondho\s+kore|close\s+kore|close\s+koro)\b", "বন্ধ করো", c, flags=re.IGNORECASE)
    c = re.sub(r"\b(?:open\s+koro|open\s+kore|khulo| চালু করো|চালু করে)\b", "খোলো", c, flags=re.IGNORECASE)
    return c


def _clause_to_steps(clause: str, step_num: int, lang: str = "bn", prev_tool: str = "") -> list[dict] | None:
    """Convert one clause (simple or sub-workflow) into 1+ agent tool steps (0 LLM)."""
    c = clause.strip()
    if not c:
        return None

    # 1. Sub-workflow clauses (WhatsApp file send, WhatsApp text, App+Type, Site+Scroll)
    wf_file = _try_whatsapp_file_clause(c, lang, step_num=step_num)
    if wf_file is not None:
        return wf_file[0]

    wf_text = _try_whatsapp_plan(c, lang)
    if wf_text is not None:
        renum = []
        for offset, s in enumerate(wf_text[0]):
            sc = dict(s)
            sc["step"] = step_num + offset
            renum.append(sc)
        return renum

    wf_type = _try_open_app_and_type_plan(c, lang)
    if wf_type is not None:
        renum = []
        for offset, s in enumerate(wf_type[0]):
            sc = dict(s)
            sc["step"] = step_num + offset
            renum.append(sc)
        return renum

    wf_scroll = _try_site_scroll_plan(c, lang)
    if wf_scroll is not None:
        renum = []
        for offset, s in enumerate(wf_scroll[0]):
            sc = dict(s)
            sc["step"] = step_num + offset
            renum.append(sc)
        return renum

    # 2. Wait clause ("wait 2 seconds", "২ সেকেন্ড অপেক্ষা করো")
    c_num = c.lower().translate(str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789"))
    wm = re.search(r"(?:wait|অপেক্ষা)\s*(\d+(?:\.\d+)?)\s*(?:সেকেন্ড|sec|seconds?|s)?", c_num)
    if wm:
        return [_step(step_num, "wait", "Wait", {"seconds": min(20.0, float(wm.group(1)))}, critical=False)]

    # 3. Timer clause ("25 min timer", "৫ মিনিটের টাইমার দাও")
    if any(w in c_num for w in ("timer", "টাইমার", "remind", "মনে করিয়ে")):
        parsed_t = parse_timer_command(c)
        if parsed_t:
            secs, lbl = parsed_t
            return [_step(step_num, "set_timer", f"Set timer ({secs}s)", {"seconds": secs, "label": lbl})]

    # 4. Standard + Banglish intent detection
    intent = detect_intent(c)
    norm_c = c
    if intent == "unknown":
        norm_c = _normalize_banglish_clause(c)
        intent = detect_intent(norm_c)
    target = extract_target(c if intent == "play_playlist_youtube" else norm_c, intent)

    if intent == "play_playlist_youtube":
        return [_step(step_num, "youtube_playlist", f"Play '{target}' playlist on YouTube", {"query": target or "bangla song"})]

    if intent == "minimize_window":
        win_target = "browser" if prev_tool in ("youtube_playlist", "youtube_play", "open_site", "web_search", "youtube_search") else ""
        return [_step(step_num, "window_action", "Minimize window", {"action": "minimize", "target": win_target})]

    if intent == "maximize_window":
        win_target = "browser" if prev_tool in ("youtube_playlist", "youtube_play", "open_site", "web_search", "youtube_search") else ""
        return [_step(step_num, "window_action", "Maximize window", {"action": "maximize", "target": win_target})]

    if intent == "show_desktop":
        return [_step(step_num, "window_action", "Show desktop", {"action": "show_desktop"})]

    if intent == "open_folder":
        return [_step(step_num, "open_folder", f"Open {target or 'downloads'} folder", {"folder": target or "downloads"})]

    site_map = {
        "open_facebook": "facebook",
        "open_youtube": "youtube",
        "open_youtube_music": "youtube_music",
        "open_whatsapp": "whatsapp",
        "open_google": "google",
        "open_instagram": "instagram",
        "open_gmail": "gmail",
        "open_github": "github",
        "open_claude": "claude",
        "open_gemini": "gemini",
        "open_notion": "notion",
        "open_canva": "canva",
        "open_drive": "drive",
        "open_docs": "docs",
        "open_calendar": "calendar",
        "open_meet": "meet",
        "open_zoom": "zoom",
        "open_figma": "figma",
        "open_stackoverflow": "stackoverflow",
        "open_daraz": "daraz",
        "open_amazon": "amazon",
        "open_my_website": "my_website",
    }
    if intent in site_map:
        return [_step(step_num, "open_site", f"Open {site_map[intent]}", {"site": site_map[intent]})]

    app_map = {
        "open_notepad": "notepad",
        "open_calculator": "calculator",
        "open_vscode": "vscode",
        "open_spotify": "spotify",
        "open_camera": "camera",
        "open_file_explorer": "file_explorer",
        "open_settings": "settings",
        "open_task_manager": "task_manager",
        "open_cmd": "cmd",
        "open_paint": "paint",
        "open_discord": "discord",
        "open_telegram": "telegram",
    }
    if intent in app_map:
        return [_step(step_num, "open_app", f"Open {app_map[intent]}", {"app_name": app_map[intent]})]
    if intent == "open_app_generic" and target:
        return [_step(step_num, "open_app", f"Open {target}", {"app_name": target})]
    if intent == "close_app_generic" and target:
        return [_step(step_num, "close_app", f"Close {target}", {"app_name": target})]
    if intent == "play_on_youtube":
        return [_step(step_num, "youtube_play", f"Play {target or 'music'}", {"query": target or "music"})]
    if intent == "search_google" and target:
        return [_step(step_num, "web_search", f"Search {target}", {"query": target})]
    if intent == "search_youtube" and target:
        return [_step(step_num, "youtube_search", f"Search YouTube {target}", {"query": target})]
    if intent == "type_text" and target:
        return [_step(step_num, "type_text", f"Type {target[:25]}", {"text": target})]
    if intent == "press_enter":
        return [_step(step_num, "press_key", "Press Enter", {"key": "enter"})]
    if intent == "screenshot":
        return [_step(step_num, "screenshot", "Screenshot", {})]
    if intent == "volume_up":
        return [_step(step_num, "volume", "Volume up", {"direction": "up"})]
    if intent == "volume_down":
        return [_step(step_num, "volume", "Volume down", {"direction": "down"})]
    if intent == "volume_set":
        lvl = int(target) if (target and target.isdigit()) else 50
        return [_step(step_num, "set_volume", f"Set volume {lvl}%", {"level": lvl})]
    if intent == "mute":
        return [_step(step_num, "volume", "Mute", {"direction": "mute"})]
    if intent == "brightness_up":
        return [_step(step_num, "brightness", "Brightness up", {"direction": "up"})]
    if intent == "brightness_down":
        return [_step(step_num, "brightness", "Brightness down", {"direction": "down"})]
    if intent == "brightness_set":
        lvl = int(target) if (target and target.isdigit()) else 50
        return [_step(step_num, "brightness", f"Set brightness {lvl}%", {"direction": "up", "level": lvl})]
    if intent == "snap_window_left":
        return [_step(step_num, "snap_window", "Snap window left", {"side": "left"})]
    if intent == "snap_window_right":
        return [_step(step_num, "snap_window", "Snap window right", {"side": "right"})]
    if intent == "focus_window" and target:
        return [_step(step_num, "focus_app", f"Focus {target}", {"name": target})]
    if intent == "new_virtual_desktop":
        return [_step(step_num, "virtual_desktop", "New virtual desktop", {"action": "new"})]
    if intent == "set_dark_mode":
        return [_step(step_num, "windows_theme", "Enable Windows dark mode", {"mode": "dark"})]
    if intent == "set_light_mode":
        return [_step(step_num, "windows_theme", "Enable Windows light mode", {"mode": "light"})]
    if intent == "free_gpu":
        return [_step(step_num, "free_gpu", "Free GPU VRAM", {})]
    if intent == "organize_desktop":
        return [_step(step_num, "file_organize", "Organize desktop", {})]
    if intent == "add_note" and target:
        return [_step(step_num, "add_note", f"Add note: {target[:24]}", {"text": target})]
    if intent == "add_todo" and target:
        return [_step(step_num, "add_todo", f"Add todo: {target[:24]}", {"text": target})]
    if intent == "scroll_down":
        return [_step(step_num, "scroll", "Scroll down", {"direction": "down"})]
    if intent == "scroll_up":
        return [_step(step_num, "scroll", "Scroll up", {"direction": "up"})]
    if intent == "scroll_down_cont":
        return [_step(step_num, "scroll_continuous", "Auto scroll down", {"direction": "down"})]
    if intent == "scroll_up_cont":
        return [_step(step_num, "scroll_continuous", "Auto scroll up", {"direction": "up"})]
    if intent == "scroll_stop":
        return [_step(step_num, "scroll_stop", "Stop scroll", {})]
    if intent == "new_tab":
        return [_step(step_num, "new_tab", "New tab", {})]
    if intent == "close_tab":
        return [_step(step_num, "close_tab", "Close tab", {})]
    if intent == "calculate" and target:
        return [_step(step_num, "calculate", f"Calculate {target}", {"expression": target})]
    return None


def _subsplit_participial_segment(seg: str) -> list[str]:
    """Split a Bangla/Banglish/English segment at sequential participial boundaries while keeping atomic clauses intact."""
    out: list[str] = []
    rem = seg.strip()
    safety = 0
    while rem and safety < 10:
        safety += 1
        # Keep pure WhatsApp file-send clause atomic if it doesn't start with YouTube/minimize/maximize
        rem_low = rem.lower()
        if (
            not any(k in rem_low for k in ("youtube", "ইউটিউব", "minimize", "মিনিমাইজ", "maximize", "ম্যাক্সিমাইজ"))
            and _try_whatsapp_file_clause(rem, "bn") is not None
        ):
            out.append(rem)
            rem = ""
            break

        # 1. Split right after YouTube/playlist/song playback participle ("... playlist on kore ...", "... প্লেলিস্ট চালিয়ে ...")
        m_play = re.match(
            r"^((?:.*?(?:youtube|ইউটিউবে|ইউটিউব|playlist|প্লেলিস্ট|song|গান|music|মিউজিক|video|ভিডিও).*?)"
            r"(?:\bon\s+kore\b|\bplay\s+kore\b|\bchaliye\b|\bchalaye\b|চালিয়ে|অন\s+করে|প্লে\s+করে|চালু\s+করে))\s+(.+)$",
            rem,
            flags=re.IGNORECASE,
        )
        if m_play:
            out.append(m_play.group(1).strip())
            rem = m_play.group(2).strip()
            continue

        # 2. Split right after minimize/maximize participle ("minimize kore ...", "মিনিমাইজ করে ...")
        m_win = re.match(
            r"^(.*?(?:\bminimize\s+kore\b|\bmaximize\s+kore\b|মিনিমাইজ\s+করে|ম্যাক্সিমাইজ\s+করে))\s+(.+)$",
            rem,
            flags=re.IGNORECASE,
        )
        if m_win:
            out.append(m_win.group(1).strip())
            rem = m_win.group(2).strip()
            continue

        # 3. Split English "and <action_verb>" EXCEPT atomic compounds ("open youtube and play...", "open whatsapp and send...", "open X and type...")
        m_and = re.match(
            r"^(.+?)\s+and\s+((?:open|close|minimize|maximize|send|message|set|mute|lock|sleep|organize|take|play|search)\b.+)$",
            rem,
            flags=re.IGNORECASE,
        )
        if m_and:
            left, right = m_and.group(1).strip(), m_and.group(2).strip()
            ll, rl = left.lower(), right.lower()
            is_yt_compound = re.match(r"^(?:open|launch|start)\s+youtube$", ll) and rl.startswith(("play ", "search "))
            is_wp_compound = re.match(r"^(?:open|launch|start)\s+whatsapp$", ll) and rl.startswith(("send ", "message "))
            is_type_compound = re.match(r"^(?:open|launch|start)\s+\w+$", ll) and rl.startswith(("type ", "write "))
            if not (is_yt_compound or is_wp_compound or is_type_compound):
                out.append(left)
                rem = right
                continue

        out.append(rem)
        break
    return [x for x in out if x]


def _split_into_clauses(text: str) -> list[str]:
    stage1 = re.split(
        r"\s*(?:;|&&|\band\s+then\b|\bthen\b|\bafter\s+that\b|এবং\s+তারপর|তারপর|তার\s+পরে|এরপর|এর\s+পরে|\btarpor\b|\berpor\b)\s*",
        text.strip(),
        flags=re.IGNORECASE,
    )
    clauses: list[str] = []
    for seg in stage1:
        if seg and seg.strip():
            clauses.extend(_subsplit_participial_segment(seg.strip()))
    return clauses


def _coalesce_steps(raw_steps: list[dict]) -> list[dict]:
    """Merge redundant adjacent steps (e.g. open_site(youtube) + youtube_playlist -> youtube_playlist) and renumber."""
    merged: list[dict] = []
    i = 0
    while i < len(raw_steps):
        cur = dict(raw_steps[i])
        nxt = raw_steps[i + 1] if i + 1 < len(raw_steps) else None

        # Merge open_site(youtube) followed immediately by youtube_play / youtube_playlist / youtube_search
        if (
            cur.get("tool") == "open_site"
            and cur.get("parameters", {}).get("site") == "youtube"
            and nxt is not None
            and nxt.get("tool") in ("youtube_play", "youtube_playlist", "youtube_search")
        ):
            i += 1
            continue

        # Merge open_folder(X) followed immediately by whatsapp_send_file(..., folder=X) so Explorer doesn't steal focus
        if (
            cur.get("tool") == "open_folder"
            and nxt is not None
            and nxt.get("tool") == "whatsapp_send_file"
        ):
            i += 1
            continue

        merged.append(cur)

        # Insert smart stabilization waits between window-launching steps and subsequent actions
        if nxt is not None and nxt.get("tool") != "wait":
            if cur.get("tool") in ("youtube_play", "youtube_playlist", "open_site", "web_search", "youtube_search"):
                wait_s = 2.5 if nxt.get("tool") == "window_action" else 1.5
                merged.append(_step(0, "wait", "Wait for browser", {"seconds": wait_s}, critical=False))
            elif cur.get("tool") == "open_app":
                merged.append(_step(0, "wait", "Wait for window", {"seconds": 1.2}, critical=False))

        i += 1

    for idx, st in enumerate(merged, 1):
        st["step"] = idx
    return merged


def _try_chained_clauses(text: str, lang: str) -> tuple[list[dict], str] | None:
    clauses = _split_into_clauses(text)
    if len(clauses) < 2:
        return None

    collected: list[dict] = []
    prev_tool = ""
    for clause in clauses:
        sub_steps = _clause_to_steps(clause, len(collected) + 1, lang=lang, prev_tool=prev_tool)
        if sub_steps is None:
            return None  # Fall back to agent only if an unknown clause appears
        collected.extend(sub_steps)
        prev_tool = sub_steps[-1]["tool"]

    final_steps = _coalesce_steps(collected)
    return final_steps, short_ack("ok", "en" if lang == "en" else "bn")


def try_rule_plan(text: str, lang: str = "bn") -> tuple[list[dict], str] | None:
    """Attempt deterministic multi-step planning (linked chains + specialized workflows) with 0 LLM tokens."""
    # 1. Multi-clause linked chains FIRST so compound workflows aren't truncated by single-clause matchers
    chained = _try_chained_clauses(text, lang)
    if chained is not None:
        return chained

    # 2. Single-clause multi-step workflows
    for parser in (_try_whatsapp_file_clause, _try_whatsapp_plan, _try_open_app_and_type_plan, _try_site_scroll_plan):
        res = parser(text, lang)
        if res is not None:
            return res
    return None


# ── Zero-LLM Conversational Responses ─────────────────────────────
def zero_llm_reply(intent: str, lang: str = "bn") -> str:
    from config import BOT_FULL_NAME, BOT_NAME, CREATOR_NAME

    if intent == "creator_info":
        if lang == "en":
            return f"I am {BOT_NAME} ({BOT_FULL_NAME}), created and developed by {CREATOR_NAME}."
        return f"আমাকে তৈরি ও ডেভেলপ করেছেন {CREATOR_NAME}। আমার নাম {BOT_NAME} ({BOT_FULL_NAME})।"
    if intent == "bot_identity":
        if lang == "en":
            return (
                f"My name is {BOT_NAME}, which stands for {BOT_FULL_NAME} — "
                f"also known as Algorithmic Oral or Algorithmic Voice. I was created by {CREATOR_NAME}."
            )
        return (
            f"আমার নাম {BOT_NAME} — যার পূর্ণরূপ {BOT_FULL_NAME}, এবং অন্য অর্থে "
            f"Algorithmic Oral বা Algorithmic Voice। আমাকে তৈরি করেছেন {CREATOR_NAME}।"
        )
    if intent == "capabilities":
        if lang == "en":
            return (
                "I'm ALGORA! Without any API credits I can run Preset Routines (Coding, Study, Gaming, Privacy modes), "
                "execute linked multi-app workflows, send Downloads files on WhatsApp, find files, organize Desktop/Downloads, "
                "check weather, currency FX, world time, date math, dictionary, BMI, disk, Wi-Fi, CPU/RAM, alarms, stopwatch, timers, passwords, and scientific math! "
                f"Created by {CREATOR_NAME}."
            )
        return (
            "আমি ALGORA! কোনো API ছাড়াই আমি প্রিসেট রুটিন (Coding, Study, Gaming, Privacy মোড), একসাথে যুক্ত একাধিক কাজ "
            "(YouTube প্লেলিস্ট, Downloads থেকে WhatsApp-এ ফাইল পাঠানো), ফাইল খোঁজা ও গুছানো, আবহাওয়া, কারেন্সি রেট, ওয়ার্ল্ড টাইম, তারিখ/বয়স, ডিকশনারি, BMI, "
            "ডিস্ক ও Wi-Fi তথ্য, অ্যালার্ম, স্টপওয়াচ, পাসওয়ার্ড ও বাংলা গণিত করতে পারি! "
            f"আমাকে তৈরি করেছেন {CREATOR_NAME}।"
        )
    if intent == "goodbye":
        from core.app_settings import get_honorific
        h = get_honorific("en" if lang == "en" else "bn")
        return f"Goodbye, {h}!" if lang == "en" else f"বিদায়, {h}! প্রয়োজনে আবার ডাকবেন।"
    return ""
