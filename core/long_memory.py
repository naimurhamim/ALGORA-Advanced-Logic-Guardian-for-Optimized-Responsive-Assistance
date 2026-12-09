# -*- coding: utf-8 -*-
"""
Algora 2.0 — Long-term memory (Thread-safe + Atomic writes)
Categories: identity, preferences, projects, relationships, wishes, notes
Uses JSON storage, character-budget aware.
"""

from datetime import datetime
import json
import os
from threading import Lock

from config import DATA_DIR

LONG_MEMORY_FILE = os.path.join(DATA_DIR, "long_term.json")
MAX_VALUE_LEN = 380
MEMORY_BUDGET = 2200    # max chars in JSON

_lock = Lock()


def _empty() -> dict:
    return {
        "identity": {},
        "preferences": {},
        "projects": {},
        "relationships": {},
        "wishes": {},
        "notes": {},
    }


def load() -> dict:
    if not os.path.exists(LONG_MEMORY_FILE):
        return _empty()
    with _lock:
        try:
            with open(LONG_MEMORY_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                base = _empty()
                for k in base:
                    if k not in data or not isinstance(data[k], dict):
                        data[k] = {}
                return data
        except Exception:
            pass
    return _empty()


def _trim(memory: dict) -> dict:
    if len(json.dumps(memory, ensure_ascii=False)) <= MEMORY_BUDGET:
        return memory
    entries = []
    for cat, items in memory.items():
        if isinstance(items, dict):
            for k, v in items.items():
                if isinstance(v, dict) and "value" in v:
                    entries.append((cat, k, v))
    entries.sort(key=lambda t: t[2].get("updated", "0000-00-00"))
    for cat, k, _ in entries:
        if len(json.dumps(memory, ensure_ascii=False)) <= MEMORY_BUDGET:
            break
        del memory[cat][k]
    return memory


def save(memory: dict):
    if not isinstance(memory, dict):
        return
    memory = _trim(memory)
    os.makedirs(os.path.dirname(LONG_MEMORY_FILE), exist_ok=True)
    with _lock:
        tmp = f"{LONG_MEMORY_FILE}.tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(memory, f, indent=2, ensure_ascii=False)
        os.replace(tmp, LONG_MEMORY_FILE)


def remember(category: str, key: str, value: str) -> str:
    valid = {"identity", "preferences", "projects", "relationships", "wishes", "notes"}
    if category not in valid:
        category = "notes"
    if isinstance(value, str) and len(value) > MAX_VALUE_LEN:
        value = value[:MAX_VALUE_LEN].rstrip() + "…"
    mem = load()
    mem.setdefault(category, {})
    mem[category][key] = {
        "value": str(value),
        "updated": datetime.now().strftime("%Y-%m-%d"),
    }
    save(mem)
    return f"মনে রেখেছি: {category}/{key} = {value}"


def forget(category: str, key: str) -> str:
    mem = load()
    cat = mem.get(category, {})
    if key in cat:
        del cat[key]
        mem[category] = cat
        save(mem)
        return f"ভুলে গেছি: {category}/{key}"
    return f"পাইনি: {category}/{key}"


def format_for_prompt() -> str:
    """Memory formatted concisely for prompt injection."""
    mem = load()
    lines = []

    identity = mem.get("identity", {})
    for field in ["name", "age", "city", "job", "language", "school"]:
        e = identity.get(field)
        if e and e.get("value"):
            lines.append(f"{field.title()}: {e['value']}")

    for cat_name, label, limit in [
        ("preferences", "Preferences", 12),
        ("projects", "Projects/Goals", 6),
        ("relationships", "People", 8),
        ("wishes", "Wishes/Plans", 6),
        ("notes", "Notes", 6),
    ]:
        cat = mem.get(cat_name, {})
        if cat:
            lines.append("")
            lines.append(f"{label}:")
            for k, e in list(cat.items())[:limit]:
                if isinstance(e, dict) and e.get("value"):
                    lines.append(f"  - {k.replace('_', ' ')}: {e['value']}")

    if not lines:
        return ""
    header = "[USER PROFILE — naturally use this knowledge, never recite as a list]\n"
    result = header + "\n".join(lines)
    return result[:1997] + "…\n" if len(result) > 2000 else result + "\n"
