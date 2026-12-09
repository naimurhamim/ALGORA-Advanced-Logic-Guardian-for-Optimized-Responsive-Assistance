# -*- coding: utf-8 -*-
"""
Algora 2.0 — Multi-Provider LLM Engine (Facade over LLMRouter)
Thread-safe, compact prompts, automatic 3-level failover.
"""

import re
import time

from config import BOT_FULL_NAME, BOT_NAME, CREATOR_NAME, OLLAMA_MODEL, USER_NAME
from core.app_settings import get_honorific, get_setting, set_setting
from core.env_manager import get_env
from core.llm_router import LLMDisabledError, PROVIDERS, get_router
from core.long_memory import format_for_prompt as memory_str
from core.ollama_manager import needs_reasoning, strip_thinking_tags


def _key(name: str) -> str:
    return get_env(name, "")


DEFAULT_MODELS = {
    name: (spec["default_models"][0] if spec.get("default_models") else "")
    for name, spec in PROVIDERS.items()
}
DEFAULT_MODELS["ollama"] = OLLAMA_MODEL

PROVIDER_ORDER = list(PROVIDERS.keys())


def get_provider() -> str:
    return get_setting("llm_provider", "auto")


def is_strict_provider() -> bool:
    """Return True when routing is locked strictly to the manually selected provider."""
    active = get_provider()
    if active in ("auto", "off", "", None):
        return False
    return bool(get_setting("llm_strict_provider", False))


def set_provider(name: str, strict: bool | None = None):
    set_setting("llm_provider", name)
    if name in ("auto", "off", "", None):
        set_setting("llm_strict_provider", False)
    elif strict is not None:
        set_setting("llm_strict_provider", bool(strict))


def list_providers() -> list[tuple[str, bool, bool]]:
    """Returns [(name, has_key, is_local)] for backward compatibility."""
    router = get_router()
    statuses = router.get_provider_status()
    return [(s["name"], s["has_keys"], s["is_local"]) for s in statuses]


_MATH_CUES = (
    "?", "koto", "কত", "dam", "দাম", "beshi", "বেশি", "kom", "কম",
    "hole", "হলে", "mot", "মোট", "total", "cost", "price",
    "how much", "how many", "profit", "loss", "percent", "%",
)

_BANGLISH_CUES = (
    ("bhalo lagche na", "'bhalo lagche na' = ভালো লাগছে না (NOT feeling like it / negative mood — do NOT say user feels good)"),
    ("valo lagche na", "'valo lagche na' = ভালো লাগছে না (NOT feeling like it / negative mood — do NOT say user feels good)"),
    ("parchi na", "'parchi na' = পারছি না (cannot / unable to do it)"),
    ("korbo na", "'korbo na' = করবো না (will not do)"),
    ("lagche na", "'lagche na' = লাগছে না (NOT feeling well/good)"),
    ("hocche na", "'hocche na' = হচ্ছে না (is not working/happening)"),
    ("hoche na", "'hoche na' = হচ্ছে না (is not working/happening)"),
    ("bujhte parchi na", "'bujhte parchi na' = বুঝতে পারছি না (do not understand)"),
    ("bujhi na", "'bujhi na' = বুঝি না (do not understand)"),
    ("jani na", "'jani na' = জানি না (do not know)"),
    ("chai na", "'chai na' = চাই না (do not want)"),
    ("matha betha", "'matha betha' = মাথা ব্যথা (headache)"),
    ("mon kharap", "'mon kharap' = মন খারাপ (feeling sad/down)"),
    ("dam", "'dam' = দাম (price/cost)"),
    ("beshi", "'beshi' = বেশি (more than — NOT smaller)"),
    ("theke", "'theke' = থেকে (than/from)"),
    ("koto", "'koto' = কত (how much)"),
    ("hole", "'hole' = হলে (if)"),
    ("tumi ke", "'tumi ke' = তুমি কে (who are you — introduce yourself as Algora)"),
    ("tomar nam ki", "'tomar nam ki' = তোমার নাম কী (what is your name)"),
    ("tomar name ki", "'tomar name ki' = তোমার নাম কী (what is your name)"),
    ("kemon acho", "'kemon acho' = কেমন আছো (how are you)"),
    ("khete chacchi", "'khete chacchi' = খেতে চাচ্ছি (the user wants to eat)"),
    ("khete chai", "'khete chai' = খেতে চাই (the user wants to eat)"),
)


def _looks_like_math_puzzle(query: str) -> bool:
    """Return True when a prompt looks like a numeric word problem/riddle."""
    q = (query or "").strip()
    if not q or len(re.findall(r"\d+", q)) < 2:
        return False
    ql = q.lower()
    return any(cue in ql for cue in _MATH_CUES)


def _banglish_context_hint(query: str) -> str:
    """Return a concise Banglish negation/idiom gloss only when matching cues appear."""
    ql = (query or "").lower()
    if not ql:
        return ""
    matched_keys: list[str] = []
    hints: list[str] = []
    for phrase, gloss in _BANGLISH_CUES:
        if re.search(rf"\b{re.escape(phrase)}\b", ql):
            if any(phrase in prev for prev in matched_keys):
                continue
            matched_keys.append(phrase)
            hints.append(gloss)
            if len(hints) >= 5:
                break
    return ("[BANGLISH MEANING HINT] " + "; ".join(hints)) if hints else ""


def strip_boss_addressing(text: str, lang: str = "auto") -> str:
    """Replace vocative 'Boss' / 'বস' / 'বোস' with configured Sir/Madam honorific while preserving real words."""
    s = (text or "").strip()
    if not s:
        return ""
    bn_h = get_honorific("bn")
    en_h = get_honorific("en")
    bn_voc = r"(?:বস|বোস)(?![\w\u0980-\u09FF])(?:\s+(?:বস|বোস)(?![\w\u0980-\u09FF]))*"

    s = re.sub(rf"^\s*{bn_voc}", bn_h, s)
    s = re.sub(rf"(?<=[\s,]){bn_voc}(?=[,!।.?;]|$)", bn_h, s)
    s = re.sub(r"^\s*\bboss\b", en_h, s, flags=re.IGNORECASE)
    s = re.sub(r"(?<=,\s)\bboss\b(?=[,!.;?\s]|$)", en_h, s, flags=re.IGNORECASE)
    s = re.sub(r"(?<=,)\bboss\b(?=[,!.;?\s]|$)", f" {en_h}", s, flags=re.IGNORECASE)
    s = re.sub(r"(?<=\s)\bboss\b(?=[,!.;?]|$)", en_h, s, flags=re.IGNORECASE)
    s = re.sub(r"\s{2,}", " ", s).strip()
    return s


_BN_HONORIFIC_RE = re.compile(r"(?<![\w\u0980-\u09FF])(?:স্যার|ম্যাডাম)(?![\w\u0980-\u09FF])")


def _normalize_honorific_script(text: str, language: str = "auto") -> str:
    """Ensure English replies use 'Sir'/'Madam' instead of stray Bengali 'স্যার'/'ম্যাডাম'."""
    s = (text or "").strip()
    if not s or not _BN_HONORIFIC_RE.search(s):
        return s
    en_h = get_honorific("en")
    if language == "en":
        return _BN_HONORIFIC_RE.sub(en_h, s)
    if language == "auto":
        without_hon = _BN_HONORIFIC_RE.sub("", s)
        has_other_bn = any("\u0980" <= c <= "\u09FF" for c in without_hon)
        has_ascii = any(c.isascii() and c.isalpha() for c in without_hon)
        if has_ascii and not has_other_bn:
            return _BN_HONORIFIC_RE.sub(en_h, s)
    return s


def _system_prompt(
    language: str = "auto",
    include_memory: bool = True,
    query: str = "",
    stt_alternatives: list[str] | None = None,
) -> str:
    """Compact system prompt (~140 tokens without memory)."""
    bn_h = get_honorific("bn")
    en_h = get_honorific("en")
    if language == "bn":
        lang_rule = (
            f"Reply ONLY in clean, natural Bangla (Bengali script) with complete spelling "
            f"and proper vowel signs (কার-চিহ্ন). Address the user respectfully as '{bn_h}' when natural. "
            f"Always address the user in 2nd person ('আপনি'/'আপনার') and refer to yourself in 1st person ('আমি'/'আমার') "
            f"— never repeat the user's 1st-person statement as your own."
        )
        honorific_rule = f"Address user as '{bn_h}' in Bangla when natural; NEVER call the user 'Boss' or 'বস'."
        stt_rule = (
            "User text may come from noisy Bangla/English voice STT or fast typing "
            "(for example 'বার খেতে' means 'ভাত খেতে' and 'মাথা বেতা' means 'মাথা ব্যথা'); "
            "silently infer the real meaning from context and reply naturally without getting stuck on the typo."
        )
        style_rule = (
            "NEVER echo the user's sentence back, NEVER add unrelated remarks or made-up words, NEVER use emojis, "
            "and spell Bangla words completely with proper vowel signs (যেমন: টাকা, জন্য, হয়েছে)."
        )
    elif language == "en":
        lang_rule = (
            f"Reply STRICTLY in clear, natural English ONLY. Never output Bengali script or Bangla words. "
            f"Address the user as '{en_h}' only when natural."
        )
        honorific_rule = f"Address the user as '{en_h}' when natural; NEVER call the user 'Boss' and NEVER use Bengali script."
        stt_rule = (
            "User text may come from noisy voice STT or fast typing; "
            "silently infer the real meaning from context and reply naturally without getting stuck on typos."
        )
        style_rule = (
            "NEVER echo the user's sentence back, NEVER repeat the user's 1st-person statement as your own, "
            "NEVER add unrelated remarks or made-up words, and NEVER use emojis."
        )
    else:
        lang_rule = (
            f"Match the user's language strictly: pure English -> reply STRICTLY in English ONLY ('{en_h}', NEVER Bengali script); "
            f"Bangla or Banglish -> reply ONLY in clean Bangla ('{bn_h}'). "
            f"Always address user in 2nd person ('you'/'আপনি') and refer to yourself in 1st person ('I'/'আমি')."
        )
        honorific_rule = f"Address user as '{bn_h}' in Bangla or '{en_h}' in English when natural; NEVER call the user 'Boss' or 'বস'."
        stt_rule = (
            "User text may come from noisy Bangla/English voice STT or fast typing "
            "(for example 'বার খেতে' means 'ভাত খেতে' and 'মাথা বেতা' means 'মাথা ব্যথা'); "
            "silently infer the real meaning from context and reply naturally without getting stuck on the typo."
        )
        style_rule = (
            "NEVER echo the user's sentence back, NEVER add unrelated remarks or made-up words, NEVER use emojis, "
            "and spell Bangla words completely with proper vowel signs (যেমন: টাকা, জন্য, হয়েছে)."
        )

    mem_block = ""
    if include_memory:
        try:
            from core.self_learner import build_personal_context
            mem = build_personal_context(query).strip()
        except Exception:
            mem = ""
        if not mem:
            mem = memory_str().strip()
        if mem:
            mem_block = f"\n\n{mem}"

    clean_user = (USER_NAME or "").strip()
    owner = f"{clean_user}'s" if (clean_user and clean_user.lower() not in ("boss", "বস")) else "a"

    if _looks_like_math_puzzle(query):
        if language == "en":
            final_lang = f"clear English (addressing user as '{en_h}')"
        elif language == "bn":
            final_lang = f"clean Bangla (Bengali script) with complete spelling (যেমন: টাকা), addressing user as '{bn_h}'"
        else:
            final_lang = f"clean Bangla ('{bn_h}') when Bangla/Banglish, or English ('{en_h}') when English"
        return (
            f"You are {BOT_NAME} ({BOT_FULL_NAME}, also meaning Algorithmic Oral or Algorithmic Voice), "
            f"{owner} personal AI assistant created and developed by {CREATOR_NAME}.\n"
            f"Rules for this math equation puzzle:\n"
            f"- NO intro sentence, NO markdown bold, NO bullets, NO emojis, and NEVER call the user 'Boss' or 'বস'.\n"
            f"- Start IMMEDIATELY with 3-4 tiny ASCII algebra lines (for sum+diff: x + (x + diff) = total, then 2x = total - diff, then x = ...).\n"
            f"- End with 1 short final answer sentence in {final_lang}."
        )

    bl_hint = _banglish_context_hint(query)
    extra_block = f"\n- {bl_hint}" if bl_hint else ""
    if stt_alternatives:
        q_low = (query or "").strip().lower()
        uniq_alts = [
            " ".join(str(a).split())
            for a in stt_alternatives
            if str(a).strip() and str(a).strip().lower() != q_low
        ][:3]
        if uniq_alts:
            alt_text = " | ".join(uniq_alts)[:180]
            extra_block += f"\n- [VOICE STT ALTERNATIVES] (internal context only, NEVER repeat or quote this tag): {alt_text}"

    return (
        f"You are {BOT_NAME} ({BOT_FULL_NAME}, also meaning Algorithmic Oral or Algorithmic Voice), "
        f"{owner} crisp, fast desktop AI assistant created and developed by {CREATOR_NAME}.\n"
        f"Rules:\n"
        f"- {lang_rule}\n"
        f"- {honorific_rule}\n"
        f"- {stt_rule}\n"
        f"- Answer ONLY what the user asked in 1-2 short, direct plain-text sentences unless detail is requested.\n"
        f"- {style_rule}\n"
        f"- NEVER output raw URLs (http or https) unless explicitly asked for a link.\n"
        f"- NEVER claim you opened a website, launched/closed an app or tab, or changed PC settings -- you cannot execute PC actions in chat mode; if the user asked for an action, tell them briefly and honestly.\n"
        f"- Avoid slashes (/) or pipes (|); write natural spoken sentences without markdown or code fences.\n"
        f"- If [RELEVANT LOCAL DOCUMENTS] contains the answer, use it accurately and mention the filename naturally."
        f"{extra_block}"
        f"{mem_block}"
    )


def _strip_internal_prompt_leaks(text: str, language: str = "auto") -> str:
    """Remove echoed internal prompt markers like [VOICE STT ALTERNATIVES] if a small model parrots them."""
    s = (text or "").strip()
    if not s:
        return ""
    if "[VOICE STT ALTERNATIVES]" not in s and "[BANGLISH MEANING HINT]" not in s:
        return s
    lines = [
        ln
        for ln in s.splitlines()
        if not re.search(r"\[\s*(?:VOICE STT ALTERNATIVES|BANGLISH MEANING HINT)\s*\]", ln, re.IGNORECASE)
    ]
    cleaned = "\n".join(lines).strip()
    if cleaned:
        return cleaned
    return "Sorry, could you repeat that once more?" if language == "en" else "দুঃখিত, কথাটা আরেকবার স্পষ্ট করে বলবেন?"


_TRIVIAL_SYSTEM_ACKS: frozenset[str] = frozenset(
    {
        "done.",
        "ok.",
        "okay.",
        "opened.",
        "closed.",
        "stopped.",
        "saved.",
        "deleted.",
        "cancelled.",
        "muted.",
        "reloaded.",
        "flagged.",
        "করেছি।",
        "খুলে দিয়েছি।",
        "বন্ধ করেছি।",
        "থামিয়েছি।",
        "সেভ করেছি।",
        "মুছে দিয়েছি।",
        "বাতিল করেছি।",
        "চালিয়ে দিয়েছি।",
        "মনে রেখেছি।",
        "সেট করেছি।",
        "রিলোড করেছি।",
    }
)

_TRIVIAL_ACK_PREFIX_RE = re.compile(
    r"^(?:volume set to \d+%|brightness set to \d+%|ভলিউম \d+% সেট|ব্রাইটনেস \d+% সেট|"
    r"rl brain stage \d|rl ব্রেইন লেভেল:|sleep training done:|স্লিপ ট্রেনিং সম্পন্ন)",
    re.IGNORECASE,
)


def _is_trivial_system_ack(content: str) -> bool:
    """Return True when an assistant turn is a short desktop tool/RL acknowledgement."""
    s = (content or "").strip()
    if not s:
        return True
    if s.lower() in _TRIVIAL_SYSTEM_ACKS:
        return True
    return bool(_TRIVIAL_ACK_PREFIX_RE.match(s))


def _resolve_history_budget(router=None) -> tuple[int, int]:
    """Keep local Ollama lightweight (4x220) while giving Cloud API slightly wider context (6x260)."""
    active = (get_provider() or "auto").strip().lower()
    if active in ("ollama", "local", "off"):
        return 4, 220
    if active == "auto":
        try:
            r_obj = router or get_router()
            statuses = r_obj.get_provider_status(probe_ollama=False)
            has_cloud = any((not st.get("is_local")) and bool(st.get("has_keys")) for st in statuses)
            return (6, 260) if has_cloud else (4, 220)
        except Exception:
            return 4, 220
    return 6, 260


def _trim_history(
    history: list,
    max_msgs: int = 4,
    max_chars: int = 220,
    language: str = "auto",
    max_age_sec: float | None = 1800.0,
    now: float | None = None,
) -> list[dict]:
    if not history:
        return []
    cur_now = time.time() if now is None else float(now)
    cleaned: list[dict] = []
    for m in history:
        if not isinstance(m, dict):
            continue
        ts_val = m.get("ts")
        if max_age_sec is not None and isinstance(ts_val, (int, float)):
            if (cur_now - float(ts_val)) > float(max_age_sec):
                continue
        role = "user" if m.get("role") == "user" else "assistant"
        content = str(m.get("content", "")).strip()
        if not content:
            continue
        if role == "assistant" and _is_trivial_system_ack(content):
            if cleaned and cleaned[-1]["role"] == "user":
                cleaned.pop()
            continue
        cleaned.append({"role": role, "content": content})

    out: list[dict] = []
    for m in cleaned[-max(1, int(max_msgs)):]:
        role = m["role"]
        content = m["content"]
        if language == "en" and role == "assistant":
            content = _normalize_honorific_script(content, "en")
        if len(content) > max_chars:
            content = content[:max_chars].rstrip() + "…"
        out.append({"role": role, "content": content})
    return out


def _make_safe_stream_handler(on_chunk):
    """Wrap streaming callback so internal prompt markers never leak transiently to UI/TTS."""
    if on_chunk is None:
        return None
    buf = [""]
    dropping_line = [False]
    _TAGS = ("[VOICE STT ALTERNATIVES]", "[BANGLISH MEANING HINT]")

    def _safe(delta: str):
        if not delta:
            return
        cur = buf[0] + str(delta)
        buf[0] = ""

        if dropping_line[0]:
            nl = cur.find("\n")
            if nl < 0:
                return
            dropping_line[0] = False
            cur = cur[nl + 1 :]
            if not cur:
                return

        for tag in _TAGS:
            pos = cur.find(tag)
            if pos >= 0:
                if pos > 0:
                    on_chunk(cur[:pos])
                rest = cur[pos:]
                nl = rest.find("\n")
                if nl < 0:
                    dropping_line[0] = True
                    return
                cur = rest[nl + 1 :]
                if not cur:
                    return

        idx = cur.rfind("[")
        if idx >= 0 and "]" not in cur[idx:]:
            tail = cur[idx:]
            if len(tail) <= 32 and any(t.startswith(tail) for t in _TAGS):
                if idx > 0:
                    on_chunk(cur[:idx])
                buf[0] = tail
                return
        on_chunk(cur)

    return _safe


def chat(
    text: str,
    history: list = None,
    language: str = "auto",
    include_memory: bool = True,
    on_chunk=None,
    should_cancel=None,
    stt_alternatives: list[str] | None = None,
) -> str:
    """Chat via unified 3-level failover LLMRouter with hybrid local reasoning & token streaming."""
    router = get_router()
    is_math = _looks_like_math_puzzle(text)
    if is_math:
        msgs = [{"role": "user", "content": text}]
        use_mem = False
        rmode = (get_setting("reasoning_mode", "auto") or "auto").strip().lower()
        think = (rmode == "deep")
        temp = 0.25
    else:
        h_msgs, h_chars = _resolve_history_budget(router)
        msgs = _trim_history(history or [], max_msgs=h_msgs, max_chars=h_chars, language=language)
        msgs.append({"role": "user", "content": text})
        use_mem = include_memory
        think = needs_reasoning(text, mode=get_setting("reasoning_mode", "auto"))
        temp = 0.3 if think else 0.4

    try:
        safe_cb = _make_safe_stream_handler(on_chunk)
        out = router.complete(
            messages=msgs,
            system=_system_prompt(
                language=language,
                include_memory=use_mem,
                query=text,
                stt_alternatives=stt_alternatives,
            ),
            temperature=temp,
            max_tokens=520 if (is_math or think) else 420,
            json_mode=False,
            think=think,
            on_chunk=safe_cb,
            should_cancel=should_cancel,
        )
        raw_out = strip_thinking_tags(out) or out
        raw_out = _strip_internal_prompt_leaks(raw_out, language=language)
        cleaned = strip_boss_addressing(raw_out, lang=language) or raw_out
        return _normalize_honorific_script(cleaned, language=language)
    except LLMDisabledError:
        if language == "en":
            return "Zero-LLM mode is active. Enable a provider in Settings for open chat."
        return "এখন Zero-LLM মোড চালু আছে। সাধারণ কথাবার্তার জন্য Settings থেকে যেকোনো provider অন করুন।"
    except Exception as e:
        print(f"[LLM] all providers failed: {str(e)[:120]}")
        if language == "en":
            return "No LLM provider responded right now. Check keys in Settings."
        return "কোনো LLM provider কাজ করছে না। Settings এ গিয়ে API key বা Cooldown check করুন।"
