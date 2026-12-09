# -*- coding: utf-8 -*-
"""
Algora 2.0 — Slim Agent Planner (~80% lower tokens)
- Unified LLMRouter (no duplicated provider HTTP code)
- Dynamic tool pruning (selects only relevant 5-12 tools per goal)
- Generates "reply" field directly in user's language (eliminates extra summary LLM call)
- Persistent SQLite Plan Cache (7-day TTL, 0 tokens on repeated goals)
"""

import json
import os
import re
import sqlite3
from threading import Lock
import time

from config import DATA_DIR
from core.agent.tools import TOOLS, select_tools_for_goal, tools_for_prompt
from core.llm_router import get_router
from utils.logger import log

PLAN_CACHE_DB = os.path.join(DATA_DIR, "plan_cache.db")
_PLAN_CACHE_TTL = 7 * 24 * 3600
_cache_lock = Lock()


def _init_plan_db():
    os.makedirs(DATA_DIR, exist_ok=True)
    with _cache_lock:
        conn = sqlite3.connect(PLAN_CACHE_DB)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS plans (
                goal_key TEXT PRIMARY KEY,
                plan_json TEXT NOT NULL,
                ts INTEGER NOT NULL
            )
        """)
        conn.commit()
        conn.close()


_init_plan_db()


def _plan_cache_get(goal_key: str) -> dict | None:
    try:
        now = int(time.time())
        with _cache_lock:
            conn = sqlite3.connect(PLAN_CACHE_DB)
            row = conn.execute("SELECT plan_json, ts FROM plans WHERE goal_key = ?", (goal_key,)).fetchone()
            conn.close()
        if row and (now - int(row[1])) <= _PLAN_CACHE_TTL:
            return json.loads(row[0])
    except Exception:
        pass
    return None


def _plan_cache_set(goal_key: str, plan: dict):
    try:
        with _cache_lock:
            conn = sqlite3.connect(PLAN_CACHE_DB)
            conn.execute(
                "INSERT OR REPLACE INTO plans (goal_key, plan_json, ts) VALUES (?, ?, ?)",
                (goal_key, json.dumps(plan, ensure_ascii=False), int(time.time())),
            )
            conn.commit()
            conn.close()
    except Exception:
        pass


def build_planner_system(goal: str, language: str = "auto") -> str:
    """Build compact, dynamically pruned planner prompt (~500-750 tokens instead of 3,200)."""
    tools_text = select_tools_for_goal(goal)
    if language == "bn":
        reply_lang = "Write 'reply' as 1-2 short action words like 'করেছি।' or 'হয়েছে।' in Bangla without repeating the command."
    elif language == "en":
        reply_lang = "Write 'reply' as 1-2 short words like 'Done.' or 'Opened.' in English without repeating the command."
    else:
        reply_lang = "Write 'reply' as 1-2 short words in the SAME language ('করেছি।' / 'হয়েছে।' for Bangla, 'Done.' for English)."

    return (
        "You are ALGORA's task planner. Understand Bangla, Banglish, or English goals directly.\n"
        "Output ONLY valid JSON: "
        '{"goal":"...","reply":"<1-2 short words like Done. or করেছি।>","steps":[{"step":1,"tool":"...","description":"...","parameters":{},"critical":true}]}\n'
        f"Rules:\n"
        f"- NEVER call the user 'Boss' or 'বস', and NEVER repeat/echo the user's command back in 'reply'.\n"
        f"- Use ONLY listed tools. Max 10 steps.\n"
        f"- After open_app/open_site, wait 1.0-2.5s before keyboard actions.\n"
        f"- Close-only goals: ONLY close_app (never open first).\n"
        f"- Scroll-only on open site: switch_tab -> wait(0.5) -> scroll/scroll_continuous.\n"
        f"- Never trigger shutdown/restart unless explicitly requested.\n"
        f"- {reply_lang}\n"
        f"Tools:\n{tools_text}\n"
        'Examples:\n'
        'Goal: "Notepad খুলে hi লিখো" -> {"goal":"Notepad খুলে hi লিখো","reply":"করেছি।","steps":[{"step":1,"tool":"open_app","description":"Open Notepad","parameters":{"app_name":"notepad"},"critical":true},{"step":2,"tool":"wait","description":"Ready","parameters":{"seconds":1.0},"critical":false},{"step":3,"tool":"type_text","description":"Type hi","parameters":{"text":"hi"},"critical":true}]}\n'
        'Goal: "Spotify বন্ধ করো" -> {"goal":"Spotify বন্ধ করো","reply":"বন্ধ করেছি।","steps":[{"step":1,"tool":"close_app","description":"Close Spotify","parameters":{"app_name":"spotify"},"critical":true}]}\n'
        'Goal: "What is Python?" -> {"goal":"What is Python?","reply":"","steps":[{"step":1,"tool":"llm_answer","description":"Answer","parameters":{"question":"What is Python?"},"critical":true}]}'
    )


# Backward-compatible export for diagnostics/inspection
PLANNER_SYSTEM = build_planner_system("open app type search browser")


def _strip_md(text: str) -> str:
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    return text.strip()


def _extract_json(text: str) -> dict:
    text = _strip_md(text)
    try:
        return json.loads(text)
    except Exception:
        pass
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if match:
        try:
            return json.loads(match.group())
        except Exception:
            pass
    raise ValueError(f"Could not parse JSON from: {text[:160]}")


def _validate_plan(plan: dict, goal: str) -> dict:
    if "steps" not in plan or not isinstance(plan["steps"], list):
        raise ValueError("Invalid plan structure")
    for s in plan["steps"]:
        if s.get("tool") not in TOOLS:
            log(f"[planner] Unknown tool '{s.get('tool')}' → fallback to llm_answer", "WARN")
            s["tool"] = "llm_answer"
            s["parameters"] = {"question": goal}
    return plan


def create_plan(goal: str, language: str = "auto") -> dict:
    """Generate (or return cached) compact execution plan."""
    norm_key = f"{language}:{re.sub(r'\s+', ' ', goal.strip().lower())}"
    cached = _plan_cache_get(norm_key)
    if cached:
        log(f"[planner] cache hit (0 tok) for: {goal[:45]}", "DEBUG")
        return cached

    try:
        system = build_planner_system(goal, language=language)
        raw = get_router().complete(
            messages=[{"role": "user", "content": f"Goal: {goal}"}],
            system=system,
            temperature=0.2,
            max_tokens=700,
            json_mode=True,
        )
        plan = _validate_plan(_extract_json(raw), goal)
        log(f"[planner] {len(plan['steps'])} steps for: {goal[:50]}")
        # Cache clean non-llm_answer automation plans
        if plan["steps"] and not any(s.get("tool") == "llm_answer" for s in plan["steps"]):
            _plan_cache_set(norm_key, plan)
        return plan
    except Exception as e:
        log(f"[planner] failed: {e} → fallback", "ERROR")
        return _fallback(goal)


def _fallback(goal: str) -> dict:
    return {
        "goal": goal,
        "reply": "",
        "steps": [{
            "step": 1,
            "tool": "llm_answer",
            "description": f"Answer: {goal}",
            "parameters": {"question": goal},
            "critical": True,
        }],
    }


def replan(goal: str, completed: list, failed_step: dict, error: str, language: str = "auto") -> dict:
    completed_summary = "\n".join(
        f"- Step {s['step']} ({s['tool']}): DONE" for s in completed
    ) or "(none)"

    user_input = (
        f"Goal: {goal}\n"
        f"Done:\n{completed_summary}\n"
        f"Failed: [{failed_step.get('tool')}] {failed_step.get('description')} -> {error[:200]}\n"
        f"Return revised JSON plan for remaining steps only."
    )
    try:
        raw = get_router().complete(
            messages=[{"role": "user", "content": user_input}],
            system=build_planner_system(goal, language=language),
            temperature=0.2,
            max_tokens=600,
            json_mode=True,
        )
        plan = _validate_plan(_extract_json(raw), goal)
        log(f"[planner] revised plan: {len(plan.get('steps', []))} steps")
        return plan
    except Exception as e:
        log(f"[planner] replan failed: {e}", "ERROR")
        return _fallback(goal)
