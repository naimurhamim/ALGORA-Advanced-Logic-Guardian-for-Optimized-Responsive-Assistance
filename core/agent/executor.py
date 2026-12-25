# -*- coding: utf-8 -*-
"""
Algora 2.0 — Agent Executor (Zero Extra Summary LLM Calls + Rule-Plan Runner)
"""

import threading
import time
from typing import Callable

from core.agent.planner import create_plan, replan
from core.agent.tools import call_tool
from core.desktop_engine import get_focused_entry
from core.input_guard import TakeoverMonitor
from core.policy_gate import evaluate_action
from utils.logger import log

KEYBOARD_TOOLS = {
    "open_app", "close_app", "focus_app", "window_action",
    "type_text", "press_key", "hotkey",
    "scroll", "scroll_continuous",
    "screen_click", "close_tab", "switch_tab", "new_tab",
    "media_control", "whatsapp_send_text", "whatsapp_send_file",
}


class AgentExecutor:
    """Execute multi-step plans with retry, replanning, and zero extra summary LLM calls."""

    MAX_REPLAN_ATTEMPTS = 1
    MAX_STEP_RETRIES = 2

    def __init__(self):
        self.last_run_meta: dict | None = None

    def execute(
        self,
        goal: str,
        on_step: Callable = None,
        cancel_flag: threading.Event = None,
        target_lang: str = "en",
    ) -> str:
        log(f"[agent] Goal: {goal}")
        plan = create_plan(goal, language=target_lang)
        return self._run_plan(
            goal=goal,
            initial_plan=plan,
            on_step=on_step,
            cancel_flag=cancel_flag,
            target_lang=target_lang,
            allow_replan=True,
        )

    def execute_steps(
        self,
        steps: list[dict],
        reply_hint: str = "",
        goal: str = "",
        on_step: Callable = None,
        cancel_flag: threading.Event = None,
        target_lang: str = "bn",
    ) -> str:
        """Run deterministic Zero-LLM multi-step plans with full window minimization & retries."""
        plan = {"goal": goal, "reply": reply_hint, "steps": steps}
        return self._run_plan(
            goal=goal,
            initial_plan=plan,
            on_step=on_step,
            cancel_flag=cancel_flag,
            target_lang=target_lang,
            allow_replan=False,
        )

    def _run_plan(
        self,
        goal: str,
        initial_plan: dict,
        on_step: Callable | None,
        cancel_flag: threading.Event | None,
        target_lang: str,
        allow_replan: bool,
    ) -> str:
        replans = 0
        completed_steps: list[dict] = []
        lineage: list[dict] = []
        plan = initial_plan
        self.last_run_meta = None

        steps0 = plan.get("steps", [])
        needs_minimize = any(s.get("tool") in KEYBOARD_TOOLS for s in steps0)
        if needs_minimize:
            try:
                from tools.window_manager import minimize_algora
                if minimize_algora():
                    log("[agent] Algora minimized for automation")
                    time.sleep(0.18)
            except Exception:
                pass

        with TakeoverMonitor(enabled=needs_minimize) as monitor:
            while True:
                steps = plan.get("steps", [])
                if not steps:
                    from core.app_settings import get_honorific
                    h_bn = get_honorific("bn")
                    h_en = get_honorific("en")
                    return f"Plan তৈরি করতে পারিনি, {h_bn}।" if target_lang in ("bn", "mix") else f"Couldn't make a plan, {h_en}."

                success = True
                failed_step = None
                failed_error = ""

                for step in steps:
                    if cancel_flag and cancel_flag.is_set():
                        return "Task cancelled."
                    if monitor.triggered:
                        self.last_run_meta = {
                            "goal": goal,
                            "success": False,
                            "aborted_by_user": True,
                            "takeover_reason": monitor.reason,
                            "from_teacher_llm": bool(allow_replan),
                            "lineage": lineage,
                            "steps": [],
                        }
                        return (
                            "আপনার ইনপুট পেয়ে অটোমেশন থামিয়েছি।"
                            if target_lang in ("bn", "mix")
                            else "Paused automation cleanly after detecting your input."
                        )

                    step_num = step.get("step", "?")
                    tool = step.get("tool", "")
                    desc = step.get("description", "")
                    params = dict(step.get("parameters", {}) or {})
                    if tool == "llm_answer" and "language" not in params:
                        params["language"] = target_lang

                    # Local microsecond PolicyGate check BEFORE executing action
                    focused = get_focused_entry() if tool == "type_text" else None
                    verdict = evaluate_action(tool, params=params, focused_entry=focused)
                    if verdict.decision == "deny":
                        lineage.append({"step": step_num, "tool": tool, "ok": False, "policy": verdict.code})
                        self.last_run_meta = {
                            "goal": goal,
                            "success": False,
                            "blocked_by_policy": verdict.code,
                            "from_teacher_llm": bool(allow_replan),
                            "lineage": lineage,
                            "steps": [],
                        }
                        return (
                            f"নিরাপত্তা নীতিতে ব্লক করা হয়েছে: {verdict.reason}"
                            if target_lang in ("bn", "mix")
                            else f"Blocked by safety policy: {verdict.reason}"
                        )
                    if verdict.decision == "confirm":
                        if verdict.code == "protected_entry":
                            detail = str((focused or {}).get("name") or "protected field")
                            return f"CONFIRM_ACTION:protected_entry:{detail}"
                        if verdict.code == "risky_hotkey":
                            return f"CONFIRM_ACTION:risky_hotkey:{params.get('keys', '')}"
                        if verdict.code == "risky_target":
                            detail = str(params.get("query") or params.get("text") or "action")
                            return f"CONFIRM_ACTION:risky_click:{detail}"

                    if on_step:
                        on_step(step, "start", desc)

                    log(f"[agent] -> Step {step_num}: [{tool}] {desc}")

                    step_ok = False
                    last_error = ""
                    t_step0 = time.perf_counter()

                    for attempt in range(self.MAX_STEP_RETRIES + 1):
                        if cancel_flag and cancel_flag.is_set():
                            return "Task cancelled."
                        if monitor.triggered:
                            self.last_run_meta = {
                                "goal": goal,
                                "success": False,
                                "aborted_by_user": True,
                                "takeover_reason": monitor.reason,
                                "from_teacher_llm": bool(allow_replan),
                                "lineage": lineage,
                                "steps": [],
                            }
                            return (
                                "আপনার ইনপুট পেয়ে অটোমেশন থামিয়েছি।"
                                if target_lang in ("bn", "mix")
                                else "Paused automation cleanly after detecting your input."
                            )
                        try:
                            result = call_tool(tool, params)
                            res_str = str(result or "")
                            log(f"[agent] [OK] Step {step_num}: {res_str[:80]}")

                            if monitor.triggered:
                                self.last_run_meta = {
                                    "goal": goal,
                                    "success": False,
                                    "aborted_by_user": True,
                                    "takeover_reason": monitor.reason,
                                    "from_teacher_llm": bool(allow_replan),
                                    "lineage": lineage,
                                    "steps": [],
                                }
                                return (
                                    "আপনার ইনপুট পেয়ে অটোমেশন থামিয়েছি।"
                                    if target_lang in ("bn", "mix")
                                    else "Paused automation cleanly after detecting your input."
                                )

                            # Propagate safety sentinel cleanly without claiming done
                            if res_str.startswith(("CONFIRM_POWER:", "CONFIRM_ACTION:")):
                                return res_str

                            step["result"] = res_str[:250]
                            completed_steps.append(step)
                            step_ok = True
                            if on_step:
                                on_step(step, "ok", res_str[:80])
                            break
                        except Exception as e:
                            last_error = str(e)
                            log(f"[agent] [FAIL] Step {step_num} attempt {attempt + 1}: {last_error[:100]}", "WARN")
                            if attempt < self.MAX_STEP_RETRIES:
                                time.sleep(0.35)

                    lineage.append({
                        "step": step_num,
                        "tool": tool,
                        "ok": step_ok,
                        "duration_ms": round((time.perf_counter() - t_step0) * 1000.0, 1),
                    })

                    if not step_ok:
                        if on_step:
                            on_step(step, "fail", last_error)
                        if step.get("critical", True):
                            failed_step = step
                            failed_error = last_error
                            success = False
                            break
                        log(f"[agent] Skipping non-critical step {step_num}", "WARN")
                        completed_steps.append(step)

                if success:
                    self.last_run_meta = {
                        "goal": goal,
                        "success": True,
                        "from_teacher_llm": bool(allow_replan),
                        "reply": (plan.get("reply") or "").strip(),
                        "lineage": lineage,
                        "steps": [
                            {
                                "step": s.get("step", idx + 1),
                                "tool": s.get("tool", ""),
                                "parameters": dict(s.get("parameters") or {}),
                                "description": s.get("description", ""),
                            }
                            for idx, s in enumerate(completed_steps)
                        ],
                    }
                    return self._summarize(plan, completed_steps, target_lang)

                if not allow_replan or replans >= self.MAX_REPLAN_ATTEMPTS:
                    self.last_run_meta = {
                        "goal": goal,
                        "success": False,
                        "from_teacher_llm": bool(allow_replan),
                        "lineage": lineage,
                        "steps": [],
                    }
                    return f"কাজটি সম্পন্ন করা যায়নি। ({failed_error[:120]})" if target_lang in ("bn", "mix") else f"Couldn't complete the task. {failed_error[:120]}"

                replans += 1
                log(f"[agent] Replanning ({replans}/{self.MAX_REPLAN_ATTEMPTS})...")
                plan = replan(goal, completed_steps, failed_step, failed_error, language=target_lang)

    def _summarize(self, plan: dict, steps: list, target_lang: str = "en") -> str:
        """Return answer for llm_answer steps, planner reply, or ultra-short ack (0 extra LLM calls)."""
        from core.llm import strip_boss_addressing
        from core.rule_engine import short_ack

        lcode = "en" if target_lang == "en" else "bn"
        if len(steps) == 1:
            r = steps[0].get("result", "")
            if r:
                if steps[0].get("tool") == "llm_answer":
                    return strip_boss_addressing(r) or r
                return short_ack("ok", lcode)

        reply = strip_boss_addressing((plan.get("reply") or "").strip())
        if reply:
            return reply

        return short_ack("ok", lcode)
