# -*- coding: utf-8 -*-
"""
A.L.G.O.R.A 2.0 -- Automatic Command Diagnostics & Missed-Command Flight Recorder
Records processed voice/text turns, auto-flags missed commands & STT drops into
data/command_diagnostics.jsonl (with strict privacy filtering and zero emojis)
so developers or AI sessions can review and iteratively upgrade NLU/rules.
"""

from __future__ import annotations

from datetime import datetime
import json
import os
import sys
from threading import Lock
from typing import Any

from config import DATA_DIR

DIAGNOSTICS_FILE = os.path.join(DATA_DIR, "command_diagnostics.jsonl")
_MAX_RECORDS = 1000
_lock = Lock()

_COMMAND_ACTION_CUES = (
    "open", "close", "kholo", "khule", "bondho", "clear", "free", "scroll",
    "website", "site", "link", "github", "remove", "delete", "task", "tab",
    "window", "plugin", "screen", "volume", "brightness", "timer",
    "খোলো", "খুলে", "বন্ধ", "ঢুকো", "স্ক্রল", "রিমুভ", "ক্লোজ", "ক্লিয়ার",
    "মনে রাখো", "মনে রেখো", "ফ্রি", "ট্যাব", "উইন্ডো", "টাস্ক", "ওয়েবসাইট",
    "লিংক", "মুছো",
)

_REFUSAL_CUES = (
    "বুঝতে পারছি না", "করতে পারি না", "দেখতে পাচ্ছি না", "ঢুকতে পারি না",
    "ভুল করে বল", "no record", "don't have access", "can't see", "cannot access",
    "not sure what you mean", "understand",
)

_DIAGNOSTIC_SELF_INTENTS = {"flag_missed_command", "diagnostics_report"}


def _is_sensitive(text: str) -> bool:
    try:
        from core.personal_knowledge import is_sensitive_text
        return bool(is_sensitive_text(text or ""))
    except Exception:
        return False


def classify_turn_status(
    raw_input: str,
    route: str,
    intent: str,
    response: str,
) -> str:
    """Classify turn outcome into ok | chat | missed | dropped | error."""
    r = (route or "").strip().lower()
    resp = (response or "").strip()
    raw_low = (raw_input or "").strip().lower()

    if r == "stt_echo_dropped":
        return "dropped"
    if r == "error" or not resp or resp.startswith("[Vision error]"):
        return "error"
    if r in ("preset", "plugin", "direct_close", "rule_plan", "bookmark", "nlu", "factual_qa"):
        return "ok"
    if r in ("llm_fallback", "agent"):
        resp_low = resp.lower()
        looks_like_cmd = any(cue in raw_low for cue in _COMMAND_ACTION_CUES)
        sounds_like_fail = any(cue in resp_low for cue in _REFUSAL_CUES)
        if looks_like_cmd or sounds_like_fail:
            return "missed"
        return "chat"
    return "ok"


def _read_all_unlocked(target_path: str) -> list[dict[str, Any]]:
    if not os.path.exists(target_path):
        return []
    out: list[dict[str, Any]] = []
    try:
        with open(target_path, "r", encoding="utf-8") as f:
            for line in f:
                s = line.strip()
                if not s:
                    continue
                try:
                    item = json.loads(s)
                    if isinstance(item, dict):
                        out.append(item)
                except Exception:
                    continue
    except Exception:
        return []
    return out


def _atomic_write_jsonl_unlocked(target_path: str, records: list[dict[str, Any]]):
    os.makedirs(os.path.dirname(target_path) or ".", exist_ok=True)
    trimmed = records[-_MAX_RECORDS:]
    tmp = f"{target_path}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        for rec in trimmed:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    os.replace(tmp, target_path)


def record_turn(
    raw_input: str,
    normalized_input: str = "",
    route: str = "nlu",
    intent: str = "",
    target: str = "",
    lang: str = "bn",
    response: str = "",
    latency_ms: int = 0,
    source: str = "brain",
    status: str | None = None,
    user_note: str = "",
    path: str | None = None,
) -> dict[str, Any] | None:
    """Persist a diagnostic turn record atomically, skipping sensitive secrets."""
    raw_clean = (raw_input or "").strip()
    if not raw_clean:
        return None

    norm_clean = (normalized_input or raw_clean).strip()
    resp_clean = (response or "").strip()

    if _is_sensitive(raw_clean) or _is_sensitive(norm_clean) or _is_sensitive(resp_clean):
        return None

    resolved_status = status or classify_turn_status(raw_clean, route, intent, resp_clean)
    entry: dict[str, Any] = {
        "ts": datetime.now().isoformat(timespec="seconds"),
        "source": (source or "brain").strip(),
        "raw": raw_clean[:300],
        "normalized": norm_clean[:300],
        "route": (route or "nlu").strip(),
        "intent": (intent or "").strip(),
        "target": (target or "")[:120],
        "lang": (lang or "bn").strip(),
        "status": resolved_status,
        "latency_ms": max(0, int(latency_ms or 0)),
        "response": resp_clean[:300],
        "user_note": (user_note or "").strip()[:200],
    }

    target_path = path or DIAGNOSTICS_FILE
    with _lock:
        records = _read_all_unlocked(target_path)
        records.append(entry)
        _atomic_write_jsonl_unlocked(target_path, records)
    return entry


def load_records(limit: int = 200, path: str | None = None) -> list[dict[str, Any]]:
    """Load the most recent diagnostic records."""
    target_path = path or DIAGNOSTICS_FILE
    with _lock:
        recs = _read_all_unlocked(target_path)
    if limit <= 0:
        return []
    return recs[-limit:]


def flag_last_turn(note: str = "", path: str | None = None) -> dict[str, Any] | None:
    """Mark the latest non-diagnostic turn as user_flagged for developer/AI review."""
    target_path = path or DIAGNOSTICS_FILE
    with _lock:
        records = _read_all_unlocked(target_path)
        if not records:
            return None
        chosen_idx = None
        for idx in range(len(records) - 1, -1, -1):
            intent = str(records[idx].get("intent") or "").strip()
            if intent in _DIAGNOSTIC_SELF_INTENTS:
                continue
            chosen_idx = idx
            break
        if chosen_idx is None:
            return None
        records[chosen_idx]["status"] = "user_flagged"
        if note and note.strip():
            records[chosen_idx]["user_note"] = note.strip()[:200]
        elif not records[chosen_idx].get("user_note"):
            records[chosen_idx]["user_note"] = "Flagged by user as misunderstood"
        _atomic_write_jsonl_unlocked(target_path, records)
        return dict(records[chosen_idx])


def get_diagnostics_summary(limit_issues: int = 30, path: str | None = None) -> dict[str, Any]:
    """Compute counts and extract recent missed, flagged, dropped, and error turns."""
    target_path = path or DIAGNOSTICS_FILE
    with _lock:
        records = _read_all_unlocked(target_path)

    counts = {
        "total": len(records),
        "ok": 0,
        "chat": 0,
        "missed": 0,
        "user_flagged": 0,
        "dropped": 0,
        "error": 0,
    }
    issues: list[dict[str, Any]] = []
    for rec in records:
        st = str(rec.get("status") or "ok").lower()
        if st in counts:
            counts[st] += 1
        else:
            counts["ok"] += 1
        if st in ("missed", "user_flagged", "dropped", "error"):
            issues.append(rec)

    action_total = max(1, counts["total"] - counts["chat"])
    good = counts["ok"]
    understand_rate = round((good / action_total) * 100.0, 1) if counts["total"] > 0 else 100.0
    counts["understand_rate_pct"] = understand_rate
    counts["recent_issues"] = issues[-max(1, int(limit_issues)):]
    counts["file_path"] = target_path
    return counts


def format_diagnostics_report(limit: int = 25, path: str | None = None) -> str:
    """Format a readable plain-text diagnostics report for CLI or UI display."""
    s = get_diagnostics_summary(limit_issues=limit, path=path)
    lines = [
        f"A.L.G.O.R.A Command Diagnostics ({s['file_path']})",
        (
            f"Total: {s['total']} | OK: {s['ok']} | Chat: {s['chat']} | "
            f"Missed: {s['missed']} | Flagged: {s['user_flagged']} | "
            f"Dropped: {s['dropped']} | Errors: {s['error']} | "
            f"Understand Rate: {s['understand_rate_pct']}%"
        ),
    ]
    issues = s.get("recent_issues") or []
    if not issues:
        lines.append("[OK] No missed, dropped, or flagged commands recorded yet.")
        return "\n".join(lines)

    lines.append(f"--- Recent Issues ({len(issues)}) ---")
    for rec in issues:
        st = str(rec.get("status", "missed")).upper()
        ts = str(rec.get("ts", ""))
        raw = str(rec.get("raw", ""))
        norm = str(rec.get("normalized", ""))
        route = str(rec.get("route", ""))
        intent = str(rec.get("intent", ""))
        reply = str(rec.get("response", ""))[:90]
        note = str(rec.get("user_note", ""))
        norm_part = f" -> norm='{norm}'" if norm and norm != raw else ""
        note_part = f" | note='{note}'" if note else ""
        lines.append(
            f"[{ts}] [{st}] raw='{raw}'{norm_part} ({route}/{intent}) | reply='{reply}'{note_part}"
        )
    return "\n".join(lines)


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    print(format_diagnostics_report())
