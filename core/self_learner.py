# -*- coding: utf-8 -*-
"""
A.L.G.O.R.A 2.0 — Passive Self-Learning Profiler & Personal Context Injector
Silently learns user personality, communication style, behavioral corrections, work rhythm,
and personal facts from everyday interactions (0 extra LLM calls, privacy-guarded).
"""

from datetime import datetime
import json
import os
import re
from threading import Lock
import time

from config import DATA_DIR
from core.personal_knowledge import (
    get_knowledge_stats,
    is_sensitive_text,
    list_memories,
    record_episode,
    search_documents,
    search_memories,
    sync_from_legacy_long_memory,
    upsert_memory,
)
from core.translator import detect_language

PERSONA_FILE = os.path.join(DATA_DIR, "persona_profile.json")

_profile_lock = Lock()
_legacy_synced = False

_QUESTION_STARTS = (
    "what ", "who ", "where ", "when ", "why ", "how ", "can you ", "could you ",
    "is ", "are ", "do ", "does ", "did ", "will ", "explain ", "tell me ",
    "কী", "কি ", "কে ", "কোথায়", "কখন", "কেন", "কিভাবে", "কীভাবে", "বলো ",
    "koto", "keno", "kivabe", "ki ", "kothay",
)

_BANGLISH_HINTS = (
    "amar", "ami", "tumi", "tomar", "koro", "kore", "korbo", "korchi", "kori",
    "thaki", "bhalo", "valo", "khub", "bhai", "bos", "bolo", "bolbo", "hobe",
    "ache", "achi", "nai", "na", "erpor", "theke", "porer", "bar", "beshi",
    "boro", "choto", "uttor", "shomoy", "shobshomoy", "niye", "kaj", "pochondo",
    "bondhu", "ektu", "ekta", "jaate", "parbo", "pari", "kintu", "ebong",
)


def _default_profile() -> dict:
    return {
        "lang_counts": {"en": 0, "bn": 0, "banglish": 0},
        "avg_user_words": 0.0,
        "total_turns": 0,
        "active_hours": {},
        "top_intents": {},
    }


def load_persona_profile() -> dict:
    with _profile_lock:
        if os.path.exists(PERSONA_FILE):
            try:
                with open(PERSONA_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, dict):
                    base = _default_profile()
                    base.update(data)
                    return base
            except Exception:
                pass
        return _default_profile()


def _save_profile(data: dict):
    os.makedirs(DATA_DIR, exist_ok=True)
    with _profile_lock:
        tmp = f"{PERSONA_FILE}.tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        os.replace(tmp, PERSONA_FILE)


def _detect_turn_style(text: str) -> str:
    """Classify turn language into 'bn', 'banglish', or 'en' cleanly."""
    bn_chars = sum(1 for c in text if "\u0980" <= c <= "\u09FF")
    if bn_chars >= 2:
        return "bn"
    words = set(re.findall(r"[a-zA-Z]+", text.lower()))
    if len(words & set(_BANGLISH_HINTS)) >= 2 or (len(words & set(_BANGLISH_HINTS)) == 1 and len(words) <= 6):
        return "banglish"
    dl = detect_language(text)
    if dl == "bn":
        return "bn"
    if dl == "mix":
        return "banglish"
    return "en"


def _slug(s: str) -> str:
    ascii_part = re.sub(r"[^a-zA-Z0-9\u0980-\u09FF]+", "_", s.lower()).strip("_")
    return ascii_part[:28] or f"item_{int(time.time()) % 10000}"


def _looks_like_question(sentence: str) -> bool:
    s = (sentence or "").strip()
    if not s:
        return True
    if s.endswith(("?", "？")):
        return True
    sl = s.lower()
    return any(sl.startswith(p) for p in _QUESTION_STARTS)


def detect_correction_rule(user_text: str) -> str | None:
    """Extract persistent behavioral/style rules when the user corrects or instructs Algora."""
    raw = (user_text or "").strip()
    if not raw or is_sensitive_text(raw):
        return None
    rl = raw.lower()

    patterns = (
        r"^(?:always|never|don't|do not|stop|next time|from now on|please always|reply shorter|be more concise)\b.+$",
        r"(?:erpor\s+theke|porer\s+bar|evabe\s+na|shobshomoy|choto\s+kore\s+reply|beshi\s+boro\s+uttor|choto\s+uttor)",
        r"(?:এরপর\s+থেকে|পরের\s+বার|এভাবে\s+না|সবসময়|এত\s+বড়\s+উত্তর\s+দিও\s+না|ছোট\s+করে\s+উত্তর|ছোট\s+করে\s+বলো)",
    )
    if any(re.search(pat, rl if i < 2 else raw, flags=re.IGNORECASE) for i, pat in enumerate(patterns)):
        cleaned = raw.strip(" .।")
        return cleaned[:180]
    return None


def extract_passive_facts(user_text: str) -> list[tuple[str, str, str]]:
    """Extract (category, key, value) facts from natural English/Bangla/Banglish messages (0 tokens)."""
    raw = (user_text or "").strip()
    if not raw or is_sensitive_text(raw):
        return []

    sentences = [seg.strip() for seg in re.split(r"[।.!?\n]+", raw) if seg.strip()]
    facts: list[tuple[str, str, str]] = []

    for sent in sentences:
        if _looks_like_question(sent) or is_sensitive_text(sent):
            continue
        sl = sent.lower()

        # 1. Identity: Name
        m = re.match(
            r"^(?:আমার নাম|amar\s+nam|amar\s+name|my\s+name\s+is|call\s+me)\s+(.+)$",
            sent,
            flags=re.IGNORECASE,
        )
        if m:
            val = m.group(1).strip(" ,।.")
            if 2 <= len(val) <= 40:
                facts.append(("identity", "name", val))
                continue

        # 2. Identity: City / Residence
        m_city = re.match(
            r"^(?:আমি|ami|আমার বাড়ি|amar\s+bari)\s+(.+?)\s*(?:এ থাকি|তে থাকি|থাকি|te\s+thaki|ey\s+thaki|e\s+thaki|thaki)$",
            sent,
            flags=re.IGNORECASE,
        )
        if not m_city:
            m_city = re.match(r"^(?:i\s+live\s+in|my\s+city\s+is)\s+(.+)$", sent, flags=re.IGNORECASE)
        if m_city:
            val = m_city.group(1).strip(" ,।.")
            if val and len(val) <= 45:
                facts.append(("identity", "city", val))
                continue

        # 3. Identity: Study / Role
        m_study = re.match(
            r"^(?:আমি|ami)\s+(.+?)\s*(?:এ পড়ি|তে পড়ি|পড়ি|e\s+pori|ey\s+pori|te\s+pori)$",
            sent,
            flags=re.IGNORECASE,
        )
        if not m_study:
            m_study = re.match(
                r"^(?:i\s+study\s+(?:at|in)|i\s+am\s+a\s+student\s+at|i\s+am\s+a|i\s+work\s+as\s+a)\s+(.+)$",
                sent,
                flags=re.IGNORECASE,
            )
        if m_study:
            val = m_study.group(1).strip(" ,।.")
            if val and len(val) <= 60:
                key = "role" if any(w in sl for w in ("developer", "engineer", "student", "work as")) else "school"
                facts.append(("identity", key, val))
                continue

        # 4. Projects & Tools
        m_proj = re.match(
            r"^(?:আমি|ami)\s+(.+?)\s*(?:প্রজেক্ট নিয়ে কাজ করছি|project\s*নিয়ে কাজ করছি|project\s+niye\s+kaj\s+korchi|niye\s+kaj\s+korchi)$",
            sent,
            flags=re.IGNORECASE,
        )
        if not m_proj:
            m_proj = re.match(
                r"^(?:i\s+am\s+working\s+on|i'm\s+working\s+on|i\s+am\s+building|my\s+project\s+is)\s+(.+)$",
                sent,
                flags=re.IGNORECASE,
            )
        if m_proj:
            val = m_proj.group(1).strip(" ,।.")
            if val and len(val) <= 80:
                facts.append(("projects", f"project_{_slug(val[:20])}", val))
                continue

        m_use = re.match(r"^(?:i\s+use|i\s+prefer\s+using|ami\s+use\s+kori)\s+(.+)$", sent, flags=re.IGNORECASE)
        if m_use:
            val = m_use.group(1).strip(" ,।.")
            if val and len(val) <= 60:
                facts.append(("preferences", f"tool_{_slug(val[:20])}", val))
                continue

        # 5. Preferences / Personality
        m_fav = re.match(
            r"^(?:আমার প্রিয়|amar\s+priyo|my\s+fav(?:orite|ourite)?)\s+(.+?)\s+(?:হলো|holo|is|:)\s+(.+)$",
            sent,
            flags=re.IGNORECASE,
        )
        if m_fav:
            item, val = m_fav.group(1).strip(), m_fav.group(2).strip(" ,।.")
            if item and val:
                facts.append(("preferences", f"favorite_{_slug(item)}", val))
                continue

        m_like = re.match(
            r"^(?:আমি|ami)\s+(.+?)\s+(?:পছন্দ করি|ভালোবাসি|খুব পছন্দ করি|pochondo\s+kori|bhalobashi|prefer\s+kori)$",
            sent,
            flags=re.IGNORECASE,
        )
        if not m_like:
            m_like = re.match(r"^(?:i\s+(?:really\s+)?(?:like|love|enjoy|prefer))\s+(.+)$", sent, flags=re.IGNORECASE)
        if m_like:
            val = m_like.group(1).strip(" ,।.")
            if val and len(val) <= 80:
                facts.append(("preferences", f"like_{_slug(val[:20])}", val))
                continue

        # 6. Relationships
        m_rel = re.match(
            r"^([A-Za-z\u0980-\u09FF][A-Za-z\u0980-\u09FF\s.-]{1,30}?)\s+(?:is\s+my|আমার|amar)\s+(friend|best\s+friend|brother|sister|teammate|boss|teacher|ভাই|বোন|বন্ধু)\b",
            sent,
            flags=re.IGNORECASE,
        )
        if m_rel:
            person, rel = m_rel.group(1).strip(), m_rel.group(2).strip()
            facts.append(("relationships", _slug(person), f"{person} ({rel})"))
            continue

    return facts


def learn_from_turn(user_text: str, assistant_text: str, intent: str = "unknown"):
    """Silently analyze a completed turn and persist persona, habits, corrections, and facts."""
    try:
        u = (user_text or "").strip()
        a = (assistant_text or "").strip()
        if not u or is_sensitive_text(u):
            return

        style = _detect_turn_style(u)
        word_cnt = max(1, len(u.split()))
        hour_key = str(datetime.now().hour)

        prof = load_persona_profile()
        n = int(prof.get("total_turns", 0))
        prev_avg = float(prof.get("avg_user_words", 0.0))
        prof["avg_user_words"] = round(((prev_avg * n) + word_cnt) / (n + 1), 2)
        prof["total_turns"] = n + 1

        lc = prof.setdefault("lang_counts", {"en": 0, "bn": 0, "banglish": 0})
        lc[style] = int(lc.get(style, 0)) + 1

        ah = prof.setdefault("active_hours", {})
        ah[hour_key] = int(ah.get(hour_key, 0)) + 1

        ti = prof.setdefault("top_intents", {})
        if intent and intent not in ("unknown", "error"):
            ti[intent] = int(ti.get(intent, 0)) + 1

        _save_profile(prof)

        # Record episode unless assistant text is missing/error fallback
        if a and "কোনো LLM provider" not in a and "LLM Error:" not in a:
            record_episode(u, a, intent=intent or "unknown", language=style)

        # Extract correction rule if user corrected behavior/style
        rule = detect_correction_rule(u)
        if rule:
            upsert_memory("corrections", f"rule_{_slug(rule[:24])}", rule, source="auto_correction", confidence=0.95)

        # Extract passive personal facts
        for cat, key, val in extract_passive_facts(u):
            upsert_memory(cat, key, val, source="auto_passive", confidence=0.9)

        # Summarize work rhythm habit periodically
        if prof["total_turns"] >= 5:
            dom_lang = max(lc, key=lambda k: lc.get(k, 0))
            peak_hr = max(ah, key=lambda k: ah.get(k, 0)) if ah else hour_key
            brevity = "concise" if prof["avg_user_words"] <= 8 else "detailed"
            top_act = max(ti, key=lambda k: ti.get(k, 0)) if ti else "chat"
            rhythm_txt = (
                f"Prefers {dom_lang} style ({brevity} prompts); peak active hour ~{int(peak_hr):02d}:00; "
                f"frequent workflow: {top_act}."
            )
            upsert_memory("habits", "work_rhythm", rhythm_txt, source="auto_habit", confidence=0.85)
    except Exception:
        pass


def get_persona_summary() -> str:
    """Return concise summary of what Algora has learned about the user's style, habits, and docs."""
    global _legacy_synced
    if not _legacy_synced:
        try:
            sync_from_legacy_long_memory()
            _legacy_synced = True
        except Exception:
            pass

    prof = load_persona_profile()
    stats = get_knowledge_stats()
    lc = prof.get("lang_counts", {})
    dom_lang = max(lc, key=lambda k: lc.get(k, 0)) if any(lc.values()) else "auto"
    lang_label = {"bn": "Bangla", "banglish": "Banglish (Mixed)", "en": "English"}.get(dom_lang, "Auto")
    ah = prof.get("active_hours", {})
    peak_hr = f"{int(max(ah, key=lambda k: ah.get(k, 0))):02d}:00" if ah else "N/A"

    corr_count = stats.get("memories_by_cat", {}).get("corrections", 0)
    return (
        f"Style: {lang_label} (~{prof.get('avg_user_words', 0):.1f} words/turn) | Peak Hour: {peak_hr} | "
        f"Memories: {stats.get('memories_total', 0)} (Rules: {corr_count}) | "
        f"Indexed Docs: {stats.get('documents', 0)} ({stats.get('chunks', 0)} chunks)"
    )


def build_personal_context(query: str, max_chars: int = 1600) -> str:
    """Build compact grounded prompt block combining identity, user rules, recalled memories, and RAG chunks."""
    global _legacy_synced
    if not _legacy_synced:
        try:
            sync_from_legacy_long_memory()
            _legacy_synced = True
        except Exception:
            pass

    sections: list[str] = []

    # 1. Core identity + learned style
    id_rows = list_memories("identity", limit=6)
    prof = load_persona_profile()
    lc = prof.get("lang_counts", {})
    dom_lang = max(lc, key=lambda k: lc.get(k, 0)) if any(lc.values()) else ""

    profile_lines: list[str] = []
    for r in id_rows:
        profile_lines.append(f"- {r['key']}: {r['content']}")
    if dom_lang:
        style_hint = {"bn": "Bangla", "banglish": "Banglish/Bangla", "en": "English"}.get(dom_lang, "")
        if style_hint:
            profile_lines.append(f"- Learned communication style: {style_hint}")

    # Query-relevant personal memories (preferences, projects, habits, relationships)
    recalled = search_memories(query, limit=3, min_score=0.14) if query else []
    seen_ids = {r["id"] for r in id_rows}
    for item in recalled:
        if item["category"] == "corrections" or item["id"] in seen_ids:
            continue
        profile_lines.append(f"- [{item['category']}] {item['key'].replace('_', ' ')}: {item['content']}")
        seen_ids.add(item["id"])

    if profile_lines:
        sections.append("[USER PROFILE & MEMORY]\n" + "\n".join(profile_lines[:8]))

    # 2. Persistent behavioral correction rules (top 4)
    rules = list_memories("corrections", limit=4)
    if rules:
        rule_lines = [f"- {r['content']}" for r in rules]
        sections.append("[USER RULES — ALWAYS FOLLOW]\n" + "\n".join(rule_lines))

    # 3. Local Offline RAG Document Chunks (top 3)
    if query:
        doc_hits = search_documents(query, limit=3, min_score=0.18)
        if doc_hits:
            doc_lines = []
            for hit in doc_hits:
                snippet = re.sub(r"\s+", " ", hit["content"]).strip()[:340]
                doc_lines.append(f"- ({hit['filename']}): {snippet}")
            sections.append(
                "[RELEVANT LOCAL DOCUMENTS — ground your answer here and cite filename]\n"
                + "\n".join(doc_lines)
            )

    if not sections:
        return ""
    joined = "\n\n".join(sections)
    if len(joined) > max_chars:
        return joined[: max_chars - 3].rstrip() + "..."
    return joined
