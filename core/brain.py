# -*- coding: utf-8 -*-
"""
Algora 2.0 — Brain Orchestrator (Zero-LLM First + Rule Engine + Slim Agent Fallback)
Routes 85-95% of commands with 0 API calls; invokes unified LLMRouter only when truly needed.
"""

import random
import re
import time
from typing import Callable

from core.app_settings import get_honorific, get_setting, set_user_gender
from core.agent.tools import register_timer_setter
from core.learner import Learner
from core.llm_router import get_router
from core.memory import Memory
from core.plugin_manager import get_plugin_manager
from core.presets import match_preset, run_dynamic_preset
from core.rule_engine import (
    correct_stt,
    parse_memory_fact,
    short_ack,
    try_rule_plan,
    zero_llm_reply,
)
from core.translator import detect_language
from tools.browser import Browser
from tools.calculator import calculate
from tools.file_manager import FileManager
from tools.news import format_news_response, get_news
from tools.productivity import (
    TimerManager,
    add_note,
    add_todo,
    add_todo_structured,
    clear_completed_todos,
    clear_notes,
    complete_todo,
    complete_todo_with_id,
    delete_note,
    delete_todo,
    list_notes,
    list_todos,
    parse_alarm_time,
    parse_timer_command,
)
from tools.system_control import SystemControl
from tools.utilities import StopwatchManager
from tools.web_qa import answer_factual, get_weather
from utils.logger import log
from utils.nlp import detect_intent, extract_target, strip_leading_interrupt_prefix

JOKES_BN = [
    "আমি একটা AI — কিন্তু আমার জোকসগুলো রিয়েল!",
    "একজন প্রোগ্রামার কেন সবসময় স্যাড? কারণ সে সবসময় নাল পায়!",
    "কেউ জিজ্ঞেস করলো তুমি কি মানুষ? আমি বললাম ডিফাইন মানুষ!",
    "আমার মেমোরি আছে কিন্তু কখনো ভুলি না — এটা ফিচার না বাগ?",
]
JOKES_EN = [
    "Why do programmers prefer dark mode? Because light attracts bugs!",
    "I told my computer I needed a break, and it said: 'No problem, I'll go to sleep.'",
    "Why don't scientists trust atoms? Because they make up everything!",
]

_CONFIRM_WORDS = ("হ্যাঁ", "হা", "হুম", "yes", "yeah", "confirm", "নিশ্চিত", "করো", "দাও", "ok", "okay")
_CANCEL_WORDS = ("না", "নাহ", "no", "nope", "cancel", "থাক", "দরকার নেই", "বাদ দাও")


class Brain:

    def __init__(self, on_notify: Callable[[str], None] | None = None, rl_brain=None):
        self.system = SystemControl()
        self.browser = Browser()
        self.files = FileManager()
        self.memory = Memory()
        self.learner = Learner()
        self.learner.new_session()
        self.plugins = get_plugin_manager()
        self.rl_brain = rl_brain
        if self.rl_brain is None:
            try:
                from core.rl_brain import get_rl_brain
                self.rl_brain = get_rl_brain()
            except Exception:
                self.rl_brain = None
        self.timers = TimerManager(on_done=self._handle_timer_done)
        self.stopwatch = StopwatchManager()
        register_timer_setter(lambda secs, lbl: self.timers.set_timer(secs, lbl))
        try:
            self.timers.restore_task_reminders()
        except Exception:
            pass
        self._agent = None
        self.on_step = None
        self.on_notify = on_notify
        self.on_correction: Callable[[str, str], None] | None = None
        self.last_correction: tuple[str, str] | None = None
        self._current_stt_alternatives: list[str] = []
        self.on_stream_chunk = None
        self.on_should_cancel = None
        # Pending destructive power action confirmation: (action, timestamp, lang)
        self._pending_power: tuple[str, float, str] | None = None
        self._last_choice_meta: tuple[str, str] | None = None
        self._last_rl_confidence: float = 0.0
        self._last_action_ctx: tuple[str, float] | None = None

    def _handle_timer_done(self, msg: str):
        log(f"[Timer] {msg}")
        if self.on_notify:
            try:
                self.on_notify(msg)
            except Exception:
                pass

    def _get_agent(self):
        if self._agent is None:
            from core.agent import AgentExecutor
            self._agent = AgentExecutor()
        return self._agent

    def _resolve_lang(self, text: str) -> tuple[str, str]:
        """Return (effective_short_lang: 'bn'|'en'|'mix', ui_lang_mode: 'auto'|'bn'|'en')."""
        from voice.stt import get_stt_language
        ui_mode = get_stt_language()
        if ui_mode in ("bn", "en"):
            return ui_mode, ui_mode
        detected = detect_language(text)
        return detected, "auto"

    def process(self, text: str) -> str:
        if not text or not text.strip():
            return ""

        t0 = time.monotonic()
        raw_input = text.strip()
        self.last_correction = None

        stt_alts: list[str] = []
        try:
            from voice.stt import get_recent_stt_alternatives
            stt_alts = get_recent_stt_alternatives(consume=True)
        except Exception:
            stt_alts = []
        self._current_stt_alternatives = stt_alts

        try:
            return self._process_inner(raw_input, t0, stt_alts)
        finally:
            self._current_stt_alternatives = []

    def _process_inner(self, raw_input: str, t0: float, stt_alts: list[str]) -> str:
        self._last_choice_meta = None
        self._last_rl_confidence = 0.0

        # 1. STT phonetic fix BEFORE anything else
        text = correct_stt(raw_input)
        log(f"INPUT: {text}")
        self.memory.add("user", text)

        if self.rl_brain is not None:
            try:
                self.rl_brain.check_implicit_signals(raw_input)
            except Exception:
                pass

        if text.strip() != raw_input.strip():
            self.last_correction = (raw_input, text)
            if self.on_correction:
                try:
                    self.on_correction(raw_input, text)
                except Exception:
                    pass

        eff_lang, ui_mode = self._resolve_lang(text)
        router = get_router()

        def _ms() -> int:
            return int((time.monotonic() - t0) * 1000)

        # 2. Pending 15s destructive confirmation guard (shutdown, restart, scheduled power, empty recycle bin)
        if self._pending_power is not None:
            action, ts, p_lang = self._pending_power
            self._pending_power = None
            if (time.time() - ts) <= 15.0:
                tl = text.lower().strip()
                if any(w in tl.split() or w == tl for w in _CONFIRM_WORDS):
                    resp = self._execute_confirmed_action(action, eff_lang)
                    router.record_zero_api_hit()
                    self._finalize(
                        f"confirm_{action.split(':', 1)[0]}", text, resp,
                        raw_input=raw_input, route="nlu", lang=eff_lang, latency_ms=_ms(),
                    )
                    return resp
                if any(w in tl.split() or w == tl for w in _CANCEL_WORDS):
                    resp = short_ack("cancelled", "en" if p_lang == "en" else "bn")
                    router.record_zero_api_hit()
                    self._finalize(
                        f"cancel_{action.split(':', 1)[0]}", text, resp,
                        raw_input=raw_input, route="nlu", lang=eff_lang, latency_ms=_ms(),
                    )
                    return resp

        route_text = strip_leading_interrupt_prefix(text) or text

        # 2.5 Zero-Token Preset Routines & Custom Macros (0 LLM)
        preset = match_preset(route_text)
        if preset is not None:
            log(f"[brain] -> PRESET '{preset['name']}' (0 LLM)")
            response = self._run_preset(preset, eff_lang)
            router.record_zero_api_hit()
            self._finalize(
                f"preset:{preset['id']}", text, response,
                raw_input=raw_input, route="preset", lang=eff_lang, latency_ms=_ms(),
            )
            return response

        # 2.7 Community Drop-In Plugins (0 LLM)
        plugin_hit = self.plugins.try_handle(
            route_text,
            lang=eff_lang,
            context={"brain": self, "timers": self.timers, "memory": self.memory},
        )
        if plugin_hit is not None:
            pid, response = plugin_hit
            log(f"[brain] -> PLUGIN '{pid}' (0 LLM)")
            router.record_zero_api_hit()
            self._finalize(
                f"plugin:{pid}", text, response,
                raw_input=raw_input, route="plugin", lang=eff_lang, latency_ms=_ms(),
            )
            return response

        # 2.8 Custom Saved Bookmarks Fast-Path (0 LLM)
        bm_res = self._try_open_saved_bookmark(route_text, lang=eff_lang)
        if bm_res is not None:
            router.record_zero_api_hit()
            self._finalize(
                "open_saved_bookmark", text, bm_res,
                raw_input=raw_input, route="bookmark", lang=eff_lang, latency_ms=_ms(),
            )
            return bm_res

        # 3. Direct Close Fast-Path (0 LLM)
        close_res = self._try_direct_close(route_text, t_lower=route_text.lower().strip(), lang=eff_lang)
        if close_res is not None:
            router.record_zero_api_hit()
            self._finalize(
                "close_app", text, close_res,
                raw_input=raw_input, route="direct_close", lang=eff_lang, latency_ms=_ms(),
            )
            return close_res

        # 4. Zero-LLM Rule-Based Multi-Step Plans (0 LLM)
        rule_plan = try_rule_plan(route_text, lang=eff_lang)
        if rule_plan is not None:
            steps, reply_hint = rule_plan
            log(f"[brain] → RULE PLAN ({len(steps)} steps, 0 LLM)")
            response = self._get_agent().execute_steps(
                steps=steps,
                reply_hint=reply_hint,
                goal=route_text,
                on_step=self.on_step,
                target_lang=eff_lang,
            )
            if isinstance(response, str) and response.startswith(("CONFIRM_POWER:", "CONFIRM_ACTION:")):
                act = response.split(":", 1)[1].strip()
                response = self._ask_power_confirmation(act, eff_lang)
            router.record_zero_api_hit()
            self._finalize(
                "rule_plan", text, response,
                raw_input=raw_input, route="rule_plan", lang=eff_lang, latency_ms=_ms(),
            )
            return response

        # 5. Direct NLU Intent Fast-Path (75+ intents, 0 LLM)
        intent = detect_intent(route_text)
        target = extract_target(route_text, intent)
        if self.browser.is_scrolling():
            clean_stop = re.sub(r"[।.,!?\"'`:;]+", "", route_text.lower()).strip()
            if clean_stop in {
                "stop", "ok stop", "okay stop", "stop now", "stop it", "enough",
                "থামো", "থাম", "থামুন", "আচ্ছা থামো", "বাস", "ব্যস", "হয়েছে", "বন্ধ করো",
            }:
                intent = "scroll_stop"
                target = ""
        if intent == "unknown":
            fu_intent, fu_target = self._resolve_followup_context(route_text)
            if fu_intent:
                intent = fu_intent
                target = fu_target
        log(f"INTENT: {intent} | TARGET: {target}")

        used_llm = False
        route = "nlu"
        response = self._execute(intent, target, route_text, eff_lang)

        # 5.5 Neural RL Student Brain (Distilled Multi-Step Skills + Pure NumPy Policy, 0 LLM)
        rl_pred = None
        if not response and intent == "unknown" and self.rl_brain is not None:
            try:
                skill = self.rl_brain.match_distilled_skill(route_text)
            except Exception:
                skill = None
            if skill is not None:
                log(f"[brain] -> RL SKILL '{skill['skill_id']}' (score={skill['score']:.0f}, 0 LLM)")
                response = self._get_agent().execute_steps(
                    steps=[dict(s) for s in skill["steps"]],
                    reply_hint=skill.get("reply_hint", ""),
                    goal=route_text,
                    on_step=self.on_step,
                    target_lang=eff_lang,
                )
                route = "rl_skill"
                intent = skill["skill_id"]
                used_llm = False
            else:
                try:
                    from core.rl_brain import BLOCKED_RL_ACTIONS, TARGET_REQUIRED_INTENTS

                    rl_pred = self.rl_brain.predict(route_text)
                    self._last_rl_confidence = rl_pred.confidence
                    if rl_pred.eligible:
                        if rl_pred.action.startswith("preset:"):
                            pid = rl_pred.action.split(":", 1)[1]
                            from core.presets import list_all_presets

                            p_obj = next((p for p in list_all_presets() if p.get("id") == pid), None)
                            if p_obj is not None:
                                log(
                                    f"[brain] -> RL POLICY '{rl_pred.action}' "
                                    f"(conf={rl_pred.confidence:.2f}, {rl_pred.latency_ms:.1f}ms, 0 LLM)"
                                )
                                response = self._run_preset(p_obj, eff_lang)
                                route = "rl_policy"
                                intent = rl_pred.action
                                used_llm = False
                        elif rl_pred.action.startswith("intent:") and rl_pred.action not in BLOCKED_RL_ACTIONS:
                            rl_intent = rl_pred.action.split(":", 1)[1]
                            rl_target = extract_target(route_text, rl_intent)
                            if rl_intent not in TARGET_REQUIRED_INTENTS or bool(rl_target):
                                rl_resp = self._execute(rl_intent, rl_target, route_text, eff_lang)
                                if rl_resp:
                                    log(
                                        f"[brain] -> RL POLICY '{rl_pred.action}' "
                                        f"(conf={rl_pred.confidence:.2f}, {rl_pred.latency_ms:.1f}ms, 0 LLM)"
                                    )
                                    response = rl_resp
                                    route = "rl_policy"
                                    intent = rl_intent
                                    target = rl_target
                                    used_llm = False
                except Exception as e:
                    log(f"[brain] RL predict skipped: {e}", "DEBUG")

        # 6. Complex Multi-Step Agent fallback (ONLY when truly needed)
        if not response and self._is_complex_task(text, intent):
            route = "agent"
            if get_setting("llm_provider", "auto") == "off":
                response = (
                    "এই জটিল কমান্ডটির জন্য LLM দরকার, কিন্তু এখন Zero-LLM মোড চালু আছে।"
                    if eff_lang != "en"
                    else "This multi-step command needs LLM, which is currently OFF."
                )
            else:
                log(f"[brain] → AGENT ({eff_lang})")
                response = self._agent_run(text, target_lang=eff_lang)
                used_llm = True
                if response.startswith(("CONFIRM_POWER:", "CONFIRM_ACTION:")):
                    act = response.split(":", 1)[1].strip()
                    response = self._ask_power_confirmation(act, eff_lang)
                elif self.rl_brain is not None:
                    try:
                        meta = getattr(self._get_agent(), "last_run_meta", None)
                        if meta and meta.get("success") and meta.get("from_teacher_llm") and meta.get("steps"):
                            self.rl_brain.distill_skill(
                                route_text,
                                meta["steps"],
                                reply_hint=meta.get("reply", ""),
                            )
                    except Exception:
                        pass

        # 7. Free Zero-LLM Factual Q&A (Wikipedia / DuckDuckGo) — skip when user's local RAG docs match!
        if not response and intent == "factual_qa":
            has_local_rag = False
            try:
                from core.personal_knowledge import search_documents
                has_local_rag = bool(search_documents(text, limit=1, min_score=0.25))
            except Exception:
                pass
            if not has_local_rag:
                qa = answer_factual(text, lang="en" if eff_lang == "en" else "bn")
                if qa:
                    response = qa
                    route = "factual_qa"

        # 7.5 Hybrid STT / Typo Recovery (N-Best -> SQLite Cache -> Local Transformer)
        if not response and intent == "unknown" and not (rl_pred is not None and rl_pred.is_chat):
            try:
                from core.speech_corrector import _BLOCKED_RECOVER_INTENTS, recover_garbled_command
                recovered, rec_src = recover_garbled_command(
                    text,
                    alternatives=stt_alts,
                    lang=eff_lang,
                )
            except Exception:
                recovered, rec_src = None, ""

            if recovered and recovered.strip().lower() != text.strip().lower():
                rec_out = self._run_recovered_route(recovered, eff_lang, _BLOCKED_RECOVER_INTENTS)
                if rec_out is not None:
                    rec_intent, rec_target, response = rec_out
                    route = "stt_recovered"
                    intent = rec_intent
                    target = rec_target
                    used_llm = (rec_src == "llm")
                    self.last_correction = (raw_input, recovered)
                    if self.on_correction:
                        try:
                            self.on_correction(raw_input, recovered)
                        except Exception:
                            pass

        # 8. Optional LLM Chat Fallback (plus auto-open action URLs instead of reading them!)
        # 7.7 Universal Teacher Intent Classifier (Cloud API or Local Ollama -> real PC tool + RL label)
        if not response and intent == "unknown" and not (rl_pred is not None and rl_pred.is_chat):
            try:
                from core.rl_brain import (
                    BLOCKED_RL_ACTIONS,
                    TARGET_REQUIRED_INTENTS,
                    classify_with_teacher_llm,
                )

                teacher_hit = classify_with_teacher_llm(route_text, alternatives=stt_alts)
            except Exception:
                teacher_hit = None

            if teacher_hit is not None:
                t_intent, t_target = teacher_hit
                if t_intent.startswith("preset:"):
                    pid = t_intent.split(":", 1)[1]
                    from core.presets import list_all_presets

                    p_obj = next((p for p in list_all_presets() if p.get("id") == pid), None)
                    if p_obj is not None:
                        log(f"[brain] -> TEACHER LLM '{t_intent}'")
                        response = self._run_preset(p_obj, eff_lang)
                        route = "teacher_llm"
                        intent = t_intent
                        used_llm = True
                elif f"intent:{t_intent}" not in BLOCKED_RL_ACTIONS:
                    if not t_target:
                        t_target = extract_target(route_text, t_intent)
                    if t_intent not in TARGET_REQUIRED_INTENTS or bool(t_target):
                        t_resp = self._execute(t_intent, t_target, route_text, eff_lang)
                        if t_resp:
                            log(f"[brain] -> TEACHER LLM '{t_intent}' (target='{t_target}')")
                            response = t_resp
                            route = "teacher_llm"
                            intent = t_intent
                            target = t_target
                            used_llm = True

        # 8. Optional LLM Chat Fallback (plus auto-open action URLs instead of reading them!)
        if not response:
            route = "llm_fallback"
            chat_lang = ui_mode if ui_mode in ("bn", "en") else ("en" if eff_lang == "en" else "bn")
            response = self._llm_fallback(text, chat_lang)
            used_llm = True
            response = self._postprocess_llm_urls(text, response, eff_lang)

        if not used_llm:
            router.record_zero_api_hit()

        self._finalize(
            intent, text, response,
            raw_input=raw_input, route=route, target=target, lang=eff_lang, latency_ms=_ms(), used_llm=used_llm,
        )
        return response

    def _run_recovered_route(
        self,
        cand_text: str,
        eff_lang: str,
        blocked_intents: frozenset[str],
    ) -> tuple[str, str, str] | None:
        """Execute a recovered command candidate via non-destructive fast paths (0 extra LLM calls)."""
        rt = strip_leading_interrupt_prefix(cand_text) or cand_text
        if not rt:
            return None

        preset = match_preset(rt)
        if preset is not None:
            return (f"preset:{preset['id']}", "", self._run_preset(preset, eff_lang))

        bm_res = self._try_open_saved_bookmark(rt, lang=eff_lang)
        if bm_res is not None:
            return ("open_saved_bookmark", "", bm_res)

        close_res = self._try_direct_close(rt, t_lower=rt.lower().strip(), lang=eff_lang)
        if close_res is not None:
            return ("close_app", "", close_res)

        rule_plan = try_rule_plan(rt, lang=eff_lang)
        if rule_plan is not None:
            steps, reply_hint = rule_plan
            resp = self._get_agent().execute_steps(
                steps=steps,
                reply_hint=reply_hint,
                goal=rt,
                on_step=self.on_step,
                target_lang=eff_lang,
            )
            return ("rule_plan", "", resp)

        c_intent = detect_intent(rt)
        if c_intent in blocked_intents or c_intent in ("unknown", "factual_qa"):
            return None
        c_target = extract_target(rt, c_intent)
        c_resp = self._execute(c_intent, c_target, rt, eff_lang)
        if c_resp:
            return (c_intent, c_target, c_resp)
        return None

    def _run_preset(self, preset: dict, lang: str) -> str:
        dyn = preset.get("dynamic")
        if dyn:
            return run_dynamic_preset(dyn, self, lang=lang)

        steps = preset.get("steps")
        if steps:
            hint = preset.get("reply_en" if lang == "en" else "reply_bn", "")
            return self._get_agent().execute_steps(
                steps=[dict(s) for s in steps],
                reply_hint=hint,
                goal=preset.get("name", "preset"),
                on_step=self.on_step,
                target_lang=lang,
            )

        cmds = correct_stt((preset.get("commands_text") or "").strip())
        if cmds:
            rp = try_rule_plan(cmds, lang=lang)
            if rp is not None:
                c_steps, c_hint = rp
                return self._get_agent().execute_steps(
                    steps=c_steps,
                    reply_hint=c_hint,
                    goal=preset.get("name", cmds),
                    on_step=self.on_step,
                    target_lang=lang,
                )
            # Single-command custom preset fallback (0 LLM)
            c_intent = detect_intent(cmds)
            c_target = extract_target(cmds, c_intent)
            out = self._execute(c_intent, c_target, cmds, lang)
            if out:
                return out
        return short_ack("ok", "en" if lang == "en" else "bn")

    def _finalize(
        self,
        intent: str,
        text: str,
        response: str,
        raw_input: str | None = None,
        route: str = "nlu",
        target: str = "",
        lang: str = "bn",
        latency_ms: int = 0,
        used_llm: bool = False,
    ):
        log(f"RESPONSE: {response}")
        if (
            intent
            and intent not in ("unknown", "chat_needs_llm", "rl_feedback_good", "rl_feedback_wrong", "rl_status", "rl_sleep_train", "rl_teach", "rl_reset")
            and route != "error"
        ):
            self._last_action_ctx = (intent.removeprefix("intent:"), time.time())
        self.memory.add("assistant", response)
        try:
            self.learner.record(intent or "unknown", text, response)
        except Exception:
            pass
        try:
            from core.self_learner import learn_from_turn
            learn_from_turn(text, response, intent=intent or "unknown")
        except Exception:
            pass
        try:
            from core.command_diagnostics import record_turn
            record_turn(
                raw_input=raw_input or text,
                normalized_input=text,
                route=route,
                intent=intent or "unknown",
                target=target or "",
                lang=lang or "bn",
                response=response,
                latency_ms=latency_ms,
                source="brain",
            )
        except Exception:
            pass
        if self.rl_brain is not None:
            try:
                from core.rl_brain import (
                    CHAT_NEEDS_LLM,
                    _REFUSAL_CUES,
                    looks_like_desktop_action,
                )

                r_clean = (route or "nlu").strip()
                i_clean = (intent or "unknown").strip()
                if i_clean.startswith(("preset:", "skill:", "intent:")):
                    rl_action = i_clean
                elif r_clean == "preset":
                    rl_action = f"preset:{i_clean}"
                elif r_clean == "rl_skill":
                    rl_action = f"skill:{i_clean}"
                elif r_clean in ("llm_fallback", "factual_qa"):
                    rl_action = CHAT_NEEDS_LLM
                elif r_clean == "agent":
                    rl_action = f"agent:{i_clean}"
                elif i_clean and i_clean != "unknown":
                    rl_action = f"intent:{i_clean}"
                else:
                    rl_action = CHAT_NEEDS_LLM

                resp_clean = (response or "").strip()
                resp_low = resp_clean.lower()
                turn_ok = bool(resp_clean) and r_clean != "error" and not any(
                    cue in resp_low for cue in _REFUSAL_CUES
                )
                if rl_action == CHAT_NEEDS_LLM and looks_like_desktop_action(
                    raw_input or text,
                    alternatives=self._current_stt_alternatives,
                ):
                    turn_ok = False
                cg, ca = self._last_choice_meta if self._last_choice_meta else ("", "")
                self.rl_brain.record_turn(
                    text=raw_input or text,
                    action=rl_action,
                    target=target,
                    route=r_clean,
                    used_llm=bool(used_llm),
                    success=turn_ok,
                    confidence=self._last_rl_confidence,
                    choice_group=cg,
                    choice_arm=ca,
                )
            except Exception:
                pass

    def _try_open_saved_bookmark(self, route_text: str, lang: str = "bn") -> str | None:
        """Open a user-taught bookmark saved via 'remember ... https://...' with 0 LLM tokens."""
        t = (route_text or "").strip()
        if not t:
            return None
        tl = t.lower()
        if re.match(
            r"^(?:মনে\s+রাখো|মনে\s+রেখো|মনে\s+রাখ|remember|mone\s+r[ae]kho|সেভ\s+করে\s+রাখো)",
            tl,
        ):
            return None
        open_cues = (
            "open", "kholo", "khule", "visit", "go to", "website", "site",
            "খোলো", "খুলে", "ঢুকো", "যাও", "দেখাও", "ওয়েবসাইট", "লিংক",
        )
        if not any(cue in tl for cue in open_cues):
            return None

        try:
            from core.personal_knowledge import list_memories
            bookmarks = list_memories("bookmarks", limit=50)
        except Exception:
            bookmarks = []
        if not bookmarks:
            return None

        cleaned = re.sub(
            r"\b(?:ok|okay|please|open|visit|go|to|website|site|link|kholo|khule|dao)\b|"
            r"(?:খোলো|খুলে|দাও|ঢুকো|যাও|দেখাও|ওয়েবসাইট|সাইট|লিংক|টা|টি)",
            " ",
            tl,
        )
        cleaned = " ".join(cleaned.split()).strip()
        if not cleaned or len(cleaned) < 3:
            return None

        best_score = 0.0
        best_match: tuple[str, str] | None = None
        for bm in bookmarks:
            content = str(bm.get("content") or "")
            if "|" not in content:
                continue
            label_part, url_part = [p.strip() for p in content.split("|", 1)]
            if not url_part.startswith(("http://", "https://")):
                continue
            lbl_low = label_part.lower()
            if not lbl_low or len(lbl_low) < 3:
                continue
            if lbl_low in cleaned or cleaned in lbl_low:
                best_score = 100.0
                best_match = (label_part, url_part)
                break
            try:
                from rapidfuzz import fuzz
                score = float(fuzz.partial_ratio(lbl_low, cleaned))
                if score > best_score:
                    best_score = score
                    best_match = (label_part, url_part)
            except Exception:
                pass

        if best_match is None or best_score < 76.0:
            return None
        label, url = best_match
        log(f"[brain] -> SAVED BOOKMARK '{label}' (score={best_score:.0f}, 0 LLM)")
        self.browser.open_url(url)
        return short_ack("open", "en" if lang == "en" else "bn")

    def _execute_confirmed_action(self, action: str, lang: str) -> str:
        if action == "shutdown":
            return self.system.shutdown()
        if action == "restart":
            return self.system.restart()
        if action == "empty_recycle_bin":
            return self.system.empty_recycle_bin(lang="en" if lang == "en" else "bn")
        if action.startswith("scheduled_shutdown:"):
            secs = int(action.split(":", 1)[1])
            return self.system.schedule_shutdown(secs, restart=False, lang="en" if lang == "en" else "bn")
        if action.startswith("scheduled_restart:"):
            secs = int(action.split(":", 1)[1])
            return self.system.schedule_shutdown(secs, restart=True, lang="en" if lang == "en" else "bn")
        if action.startswith("risky_click:"):
            lbl = action.split(":", 1)[1].strip()
            from tools.screen_reader import ScreenReader

            res = ScreenReader().find_and_click_vision(lbl, skip_policy=True)
            if res == "ক্লিক করেছি।" and lang == "en":
                return short_ack("done", "en")
            return res
        return short_ack("ok", "en" if lang == "en" else "bn")

    def _ask_power_confirmation(self, action: str, lang: str) -> str:
        h = get_honorific("en" if lang == "en" else "bn")
        if action.startswith("protected_entry:"):
            fld = action.split(":", 1)[1].strip() or "protected field"
            if lang == "en":
                return f"Focused field '{fld}' appears protected (password/PIN), {h}. Auto-typing into sensitive fields stays blocked for your safety."
            return f"কার্সরটি '{fld}' পাসওয়ার্ড/নিরাপদ ঘরে আছে, {h}। নিরাপত্তার জন্য গোপন ঘরে অটো-টাইপ বন্ধ রাখা হয়েছে।"
        if action.startswith("risky_hotkey:"):
            hk = action.split(":", 1)[1].strip() or "shortcut"
            if lang == "en":
                return f"Blocked permanent delete shortcut '{hk}', {h} for safety."
            return f"নিরাপত্তার জন্য স্থায়ী ডিলিট শর্টকাট '{hk}' বন্ধ রাখা হয়েছে, {h}।"

        self._pending_power = (action, time.time(), lang)
        if action.startswith("risky_click:"):
            lbl = action.split(":", 1)[1].strip() or "button"
            if lang == "en":
                return f"'{lbl}' looks like a risky/irreversible action, {h}. Click it anyway? Say 'yes' within 15 seconds."
            return f"'{lbl}' একটি ঝুঁকিপূর্ণ/স্থায়ী কাজ হতে পারে, {h}। তবুও ক্লিক করব? নিশ্চিত হলে ১৫ সেকেন্ডের মধ্যে 'হ্যাঁ' বলুন।"
        if action == "empty_recycle_bin":
            if lang == "en":
                return f"Empty Recycle Bin permanently, {h}? Say 'yes' within 15 seconds."
            return f"রিসাইকেল বিন স্থায়ীভাবে খালি করব, {h}? নিশ্চিত হলে ১৫ সেকেন্ডের মধ্যে 'হ্যাঁ' বলুন।"
        if action.startswith(("scheduled_shutdown:", "scheduled_restart:")):
            kind, sec_s = action.split(":", 1)
            mins = max(1, round(int(sec_s) / 60))
            is_rst = (kind == "scheduled_restart")
            if lang == "en":
                act_en = "restart" if is_rst else "shutdown"
                return f"Schedule PC {act_en} in {mins} min, {h}? Say 'yes' within 15 seconds."
            act_bn = "রিস্টার্ট" if is_rst else "বন্ধ"
            return f"{mins} মিনিট পর পিসি {act_bn} শিডিউল করব, {h}? নিশ্চিত হলে ১৫ সেকেন্ডের মধ্যে 'হ্যাঁ' বলুন।"
        if lang == "en":
            return f"Confirm PC {action}, {h}? Say 'yes' within 15 seconds."
        action_bn = "বন্ধ" if action == "shutdown" else "রিস্টার্ট"
        return f"কম্পিউটার {action_bn} করব, {h}? নিশ্চিত হলে ১৫ সেকেন্ডের মধ্যে 'হ্যাঁ' বলুন।"

    def _postprocess_llm_urls(self, user_text: str, reply: str, lang: str) -> str:
        if not reply:
            return reply
        urls = re.findall(r"https?://[^\s)\]>\"']+", reply, flags=re.IGNORECASE)
        if not urls:
            return reply
        tl = (user_text or "").lower()
        wants_action = any(
            w in tl
            for w in ("play", "open", "watch", "listen", "show", "visit", "go to", "start", "খোলো", "চালাও", "দেখাও", "শোনাও")
        )
        asked_for_link = any(w in tl for w in ("link", "url", "লিংক", "ঠিকানা"))
        cleaned = re.sub(r"https?://[^\s)\]>\"']+", "", reply).strip(" ,;:-")
        if wants_action and not asked_for_link:
            try:
                self.browser.open_url(urls[0].rstrip(".,;"))
            except Exception as e:
                log(f"[brain] auto-open URL failed: {e}", "WARN")
            return cleaned or short_ack("open", "en" if lang == "en" else "bn")
        return reply

    def _resolve_followup_context(self, text: str) -> tuple[str, str]:
        """Resolve short follow-ups (like '80% এ আনো' or 'স্লোলি') within 20s of a prior domain action."""
        clean = " ".join((text or "").strip().split())
        if not clean or len(clean.split()) > 5:
            return "", ""
        tl = clean.lower().translate(str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789"))
        if tl.endswith(("?", "？")) or re.match(r"^(?:what|who|why|when|where|how)\b", tl):
            return "", ""

        prev_act = ""
        if self._last_action_ctx is not None:
            act_name, ts = self._last_action_ctx
            if (time.time() - ts) <= 20.0:
                prev_act = act_name
        if not prev_act and self.browser.is_scrolling():
            cur_d = self.browser.get_scroll_direction() or "down"
            prev_act = f"scroll_{cur_d}_cont"
        if not prev_act:
            return "", ""

        if prev_act.startswith("scroll_"):
            d = "up" if ("up" in prev_act or self.browser.get_scroll_direction() == "up") else "down"
            if any(w in tl for w in ("up", "উপরে", "উঠো")):
                d = "up"
            elif any(w in tl for w in ("down", "নিচে", "নামো")):
                d = "down"
            if any(w in tl for w in ("slowly", "slower", "slow", "স্লোলি", "ধীরে", "আস্তে")):
                return ("scroll_up_cont" if d == "up" else "scroll_down_cont"), "slow"
            if any(w in tl for w in ("faster", "fast", "দ্রুত")):
                return ("scroll_up_cont" if d == "up" else "scroll_down_cont"), "fast"
            if any(w in tl for w in ("আরো উপরে", "more up", "উপরে")):
                return "scroll_up", ""
            if any(w in tl for w in ("আরো নিচে", "more down", "নিচে")):
                return "scroll_down", ""
            return "", ""

        if prev_act in ("volume_up", "volume_down", "volume_set"):
            m = re.search(r"\b(\d{1,3})\b", tl)
            if m:
                val = min(100, max(0, int(m.group(1))))
                return "volume_set", str(val)
            if any(w in tl for w in ("কমাও", "কমিয়ে", "নামাও", "lower", "down", "quieter")):
                return "volume_down", ""
            if any(w in tl for w in ("বাড়াও", "বাড়িয়ে", "louder", "higher", "up")):
                return "volume_up", ""
            return "", ""

        if prev_act in ("brightness_up", "brightness_down", "brightness_set"):
            m = re.search(r"\b(\d{1,3})\b", tl)
            if m:
                val = min(100, max(0, int(m.group(1))))
                return "brightness_set", str(val)
            if any(w in tl for w in ("কমাও", "কমিয়ে", "lower", "dimmer", "down")):
                return "brightness_down", ""
            if any(w in tl for w in ("বাড়াও", "বাড়িয়ে", "brighter", "higher", "up")):
                return "brightness_up", ""
            return "", ""

        return "", ""

    def _is_bangla(self, text: str) -> bool:
        return sum(1 for c in text if "\u0980" <= c <= "\u09FF") >= 2

    def _try_direct_close(self, text: str, t_lower: str, lang: str = "bn") -> str | None:
        close_kw = ("বন্ধ করো", "বন্ধ কর", "বন্ধ", "close করো", "close কর", "ক্লোজ করো", "বন্ধ হও", "close")
        open_kw = ("খুলে", "খোলো", "open করো", "চালু করো", "open")
        if not any(c in t_lower for c in close_kw) or any(o in t_lower for o in open_kw):
            return None
        if any(w in t_lower for w in ("scroll", "স্ক্রল", "tab", "ট্যাব", "কম্পিউটার", "পিসি", "pc", "ল্যাপটপ", "timer", "টাইমার")):
            return None

        app_map = {
            "notepad": "notepad", "নোটপ্যাড": "notepad", "নোট প্যাড": "notepad",
            "calculator": "calculator", "ক্যালকুলেটর": "calculator",
            "chrome": "chrome", "ক্রোম": "chrome",
            "edge": "edge", "firefox": "firefox", "brave": "brave",
            "whatsapp": "whatsapp", "হোয়াটসঅ্যাপ": "whatsapp",
            "spotify": "spotify", "স্পটিফাই": "spotify",
            "vscode": "vscode", "vs code": "vscode", "ভিএস কোড": "vscode",
            "discord": "discord", "ডিসকর্ড": "discord",
            "telegram": "telegram", "টেলিগ্রাম": "telegram",
            "word": "word", "excel": "excel", "powerpoint": "powerpoint",
            "paint": "paint", "vlc": "vlc", "obsidian": "obsidian",
            "file explorer": "file explorer", "ফাইল এক্সপ্লোরার": "file explorer",
        }
        for keyword, name in sorted(app_map.items(), key=lambda x: len(x[0]), reverse=True):
            if keyword in t_lower:
                result = self.system.close_app(name)
                log(f"[brain] direct close: {name} → {result}")
                return short_ack("close", "en" if lang == "en" else "bn")
        return None

    def _is_complex_task(self, text: str, intent: str) -> bool:
        """Route to LLM agent ONLY for genuinely unhandled multi-step/compound tasks."""
        if intent not in ("unknown",):
            return False

        t = text.lower().strip()
        if re.search(r"\d+\s*[\+\-\*\/x×]\s*\d+", t):
            return False

        # Strong multi-step markers not caught by rule_engine
        strong = ("তারপর", "তার পরে", "এবং তারপর", "and then", "after that", "এরপর", "এর পরে")
        if any(m in t for m in strong):
            return True

        # Multi-action native/web combinations with actions
        actions = ("message", "মেসেজ", "msg", "send", "পাঠাও", "type", "লিখো", "write", "scroll", "স্ক্রল", "post", "comment")
        multi_verbs = sum(1 for m in ("খুলে", "গিয়ে", "নিয়ে") if m in t)
        if multi_verbs >= 1 and any(a in t for a in actions) and len(t.split()) >= 4:
            return True

        return False

    def _agent_run(self, text: str, target_lang: str = "en") -> str:
        try:
            agent = self._get_agent()
            return agent.execute(text, on_step=self.on_step, target_lang=target_lang)
        except Exception as e:
            log(f"[brain] agent failed: {e}", "ERROR")
            return self._llm_fallback(text, "auto" if target_lang == "mix" else target_lang)

    def on_notification(self, app: str, title: str, count: int):
        names = {"whatsapp": "হোয়াটসঅ্যাপ", "messenger": "মেসেঞ্জার", "telegram": "টেলিগ্রাম", "discord": "ডিসকর্ড"}
        app_bn = names.get(app.lower(), app)
        msg = f"{app_bn}-এ {count}টি নতুন মেসেজ এসেছে!"
        log(f"NOTIFICATION: {msg}")
        if self.on_notify:
            self.on_notify(msg)

    # ─────────────────────────────────────────────────────────────
    def _execute(self, intent: str, target: str, raw: str, lang: str = "bn") -> str:
        is_en = (lang == "en")

        # ── Capabilities / Identity / Help ─────────────────────────
        if intent in ("capabilities", "creator_info", "bot_identity", "goodbye"):
            return zero_llm_reply(intent, lang="en" if is_en else "bn")

        # ── Weather & Telemetry (0 LLM) ───────────────────────────
        if intent == "weather":
            return get_weather(target or "Dhaka", lang="en" if is_en else "bn")
        if intent == "system_status":
            return self.system.get_system_status(lang="en" if is_en else "bn")
        if intent == "system_diagnostics":
            from core.desktop_engine import format_self_diagnostics
            return format_self_diagnostics(lang="en" if is_en else "bn")
        if intent == "battery_status":
            return self.system.get_battery(lang="en" if is_en else "bn")
        if intent == "ip_info":
            return self.system.get_ip_info(lang="en" if is_en else "bn")
        if intent == "disk_space":
            return self.system.get_disk_space(lang="en" if is_en else "bn")
        if intent == "running_apps":
            return self.system.get_top_processes(by="ram", limit=5, lang="en" if is_en else "bn")
        if intent == "system_uptime":
            return self.system.get_uptime(lang="en" if is_en else "bn")
        if intent == "pc_specs":
            return self.system.get_pc_specs(lang="en" if is_en else "bn")
        if intent == "wifi_info":
            return self.system.get_wifi_info(lang="en" if is_en else "bn")
        if intent == "check_internet":
            return self.system.check_internet(lang="en" if is_en else "bn")
        if intent == "public_ip":
            return self.system.get_public_ip(lang="en" if is_en else "bn")

        # ── Timers, Alarms, Stopwatch, Notes, Todos (0 LLM) ──────
        if intent == "set_timer":
            parsed = parse_timer_command(raw)
            if parsed:
                secs, lbl = parsed
                return self.timers.set_timer(secs, lbl, lang="en" if is_en else "bn")
            return "কত মিনিট বা সেকেন্ড?" if not is_en else "For how long?"
        if intent == "set_alarm":
            parsed_al = parse_alarm_time(raw)
            if parsed_al:
                delay_s, clock_s, lbl = parsed_al
                self.timers.set_timer(delay_s, lbl, lang="en" if is_en else "bn")
                return f"Alarm set for {clock_s}." if is_en else f"{clock_s}-এর জন্য অ্যালার্ম সেট করেছি।"
            return "কয়টার জন্য অ্যালার্ম সেট করব?" if not is_en else "For what time should I set the alarm?"
        if intent == "stopwatch_start":
            return self.stopwatch.start(lang="en" if is_en else "bn")
        if intent == "stopwatch_lap":
            return self.stopwatch.lap(lang="en" if is_en else "bn")
        if intent == "stopwatch_status":
            return self.stopwatch.status(lang="en" if is_en else "bn")
        if intent == "stopwatch_stop":
            return self.stopwatch.stop(lang="en" if is_en else "bn")
        if intent == "list_timers":
            return self.timers.list_timers(lang="en" if is_en else "bn")
        if intent == "cancel_timers":
            return self.timers.cancel_all(lang="en" if is_en else "bn")
        if intent == "add_note":
            return add_note(target, lang="en" if is_en else "bn")
        if intent == "list_notes":
            return list_notes(lang="en" if is_en else "bn")
        if intent == "delete_note":
            return delete_note(target, lang="en" if is_en else "bn")
        if intent == "clear_notes":
            return clear_notes(lang="en" if is_en else "bn")
        if intent == "clear_completed_todos":
            return clear_completed_todos(lang="en" if is_en else "bn")
        if intent == "add_todo":
            lang_code = "en" if is_en else "bn"
            reply, task = add_todo_structured(raw, lang=lang_code)
            if task and task.get("due_at"):
                if self.timers.schedule_due_task(task["id"], task["title"], task["due_at"], lang=lang_code):
                    reply = "সেভ করেছি। রিমাইন্ডার সেট করেছি।" if lang_code != "en" else "Saved. Reminder set."
            return reply
        if intent == "list_todos":
            pending_only = any(w in raw.lower() for w in ("বাকি", "পেন্ডিং", "pending", "remaining", "left"))
            return list_todos(lang="en" if is_en else "bn", pending_only=pending_only)
        if intent == "complete_todo":
            reply, tid = complete_todo_with_id(target, lang="en" if is_en else "bn")
            if tid is not None:
                self.timers.cancel_task_reminder(tid)
            return reply
        if intent == "delete_todo":
            reply, tid = delete_todo(target, lang="en" if is_en else "bn")
            if tid is not None:
                self.timers.cancel_task_reminder(tid)
            return reply

        # ── Memory & Diagnostics (0 LLM regex categorization) ───────
        if intent == "remember":
            content = raw
            for t in (
                "remember this", "mone rakho", "mone rekho", "save this link",
                "সেভ করে রাখো", "এটা মনে রাখো", "মনে রাখো", "মনে রেখো",
                "মনে রাখ", "remember", "save করো",
            ):
                content = re.sub(re.escape(t), "", content, flags=re.IGNORECASE).strip()
            content = content.lstrip(" :,-।")
            if content:
                fact = parse_memory_fact(content)
                if fact:
                    from core.long_memory import remember
                    from core.personal_knowledge import upsert_memory
                    cat, key, val = fact
                    upsert_memory(cat, key, val, source="explicit", confidence=1.0)
                    remember(cat, key, val)
                    return short_ack("remembered", "en" if is_en else "bn")
            return "কী মনে রাখব?" if not is_en else "What should I remember?"

        if intent == "flag_missed_command":
            from core.command_diagnostics import flag_last_turn
            flagged = flag_last_turn()
            if self.rl_brain is not None:
                try:
                    self.rl_brain.record_user_feedback("wrong", note=raw)
                except Exception:
                    pass
            if not flagged:
                return (
                    "No recent command to flag."
                    if is_en
                    else "ফ্ল্যাগ করার মতো কোনো কমান্ড নেই।"
                )
            return "Flagged." if is_en else "সেভ করেছি।"

        if intent == "rl_feedback_good":
            if self.rl_brain is None:
                return short_ack("ok", "en" if is_en else "bn")
            res = self.rl_brain.record_user_feedback("good", note=raw)
            if not res.get("ok"):
                return "কোনো সাম্প্রতিক কমান্ড নেই।" if not is_en else "No recent turn to reward yet."
            return (
                f"Noted! +{res.get('delta', 5)} XP (Stage: {res.get('stage_name')}, XP: {res.get('xp')})."
                if is_en
                else f"ধন্যবাদ! +{res.get('delta', 5)} XP (Stage: {res.get('stage_name')}, XP: {res.get('xp')})।"
            )

        if intent == "rl_feedback_wrong":
            from core.command_diagnostics import flag_last_turn
            flag_last_turn(note=raw)
            if self.rl_brain is None:
                return "Flagged." if is_en else "নোট করেছি।"
            res = self.rl_brain.record_user_feedback("wrong", note=raw)
            if not res.get("ok"):
                return "ফ্ল্যাগ করার মতো কোনো সাম্প্রতিক কাজ নেই।" if not is_en else "No recent turn to penalize."
            return (
                f"Corrected and penalized (-15 reward). XP: {res.get('xp')}."
                if is_en
                else f"ভুল নোট করেছি (-15 পেনাল্টি), পরের বার ঠিক করে নেবো। XP: {res.get('xp')}।"
            )

        if intent == "rl_status":
            if self.rl_brain is None:
                return "RL Brain unavailable." if is_en else "RL ব্রেইন চালু নেই।"
            return self.rl_brain.format_status_report(lang="en" if is_en else "bn")

        if intent == "rl_sleep_train":
            if self.rl_brain is None:
                return "RL Brain unavailable." if is_en else "RL ব্রেইন চালু নেই।"
            out = self.rl_brain.sleep_train(force=True)
            if out.get("trained"):
                return (
                    f"Sleep training done: {out['classes']} classes, {out['samples']} samples, val acc {round(out['val_acc'] * 100)}%."
                    if is_en
                    else f"স্লিপ ট্রেইনিং সম্পন্ন: {out['classes']}টি ক্লাস, {out['samples']}টি অভিজ্ঞতা (একুরেসি {round(out['val_acc'] * 100)}%)।"
                )
            if out.get("rolled_back"):
                return (
                    "Sleep training rolled back to protect accuracy."
                    if is_en
                    else "একুরেসি কমে যাওয়ায় আগের ওয়েটই রাখা হয়েছে।"
                )
            return (
                f"Need more experience before sleep training ({out.get('reason', 'insufficient_samples')})."
                if is_en
                else f"স্লিপ ট্রেইনিংয়ের জন্য আরও কয়েকটি কমান্ড দরকার ({out.get('samples', 0)}টি আছে)।"
            )

        if intent == "rl_reset":
            if self.rl_brain is None:
                return "RL Brain unavailable." if is_en else "RL ব্রেইন চালু নেই।"
            self.rl_brain.reset_all()
            return (
                "RL Brain reset cleanly. Starting fresh from Infant Stage 1 (0 XP)."
                if is_en
                else "RL ব্রেইন সম্পূর্ণ রিসেট হয়েছে। এখন একদম নতুনভাবে Stage 1 (0 XP) থেকে শুরু হবে।"
            )

        if intent == "rl_teach":
            if self.rl_brain is None:
                return "RL Brain unavailable." if is_en else "RL ব্রেইন চালু নেই।"
            body = re.sub(
                r"^(?:(?:ok|okay|আচ্ছা)\s+)?(?:teach|শিখে\s+নাও)\s*[:\-]?\s*",
                "",
                raw.strip(),
                flags=re.IGNORECASE,
            ).strip()
            parts = re.split(
                r"\s*(?:=|->|=>)\s*|\s+(?:মানে|equals|equal\s+to|means)\s+",
                body,
                maxsplit=1,
                flags=re.IGNORECASE,
            )
            if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
                return (
                    "Format: teach: <your phrase> = <command> (e.g. teach: dost awaj namai de = volume down)"
                    if is_en
                    else "নিয়ম: শিখে নাও: <আপনার কথা> = <কমান্ড> (যেমন: শিখে নাও: দোস্ত আওয়াজ নামায়া দে = volume down)"
                )
            phrase, cmd = parts[0].strip(), parts[1].strip()
            from core.rl_brain import BLOCKED_RL_ACTIONS

            cmd_preset = match_preset(cmd)
            if cmd_preset is not None:
                action = f"preset:{cmd_preset['id']}"
            else:
                c_int = detect_intent(cmd)
                if c_int in (
                    "unknown",
                    "factual_qa",
                    "rl_teach",
                    "rl_reset",
                    "rl_status",
                    "rl_sleep_train",
                    "rl_feedback_good",
                    "rl_feedback_wrong",
                ):
                    return (
                        f"Could not map command '{cmd}'. Use a known command like volume down, open chrome, coding mode."
                        if is_en
                        else f"'{cmd}' কমান্ডটি চিনতে পারিনি। পরিচিত কমান্ড দিন (যেমন: volume down, open chrome, coding mode)।"
                    )
                action = f"intent:{c_int}"
            if action in BLOCKED_RL_ACTIONS:
                return (
                    "Cannot teach destructive or protected actions for safety."
                    if is_en
                    else "নিরাপত্তার কারণে ঝুঁকিপূর্ণ অ্যাকশন শেখানো যাবে না।"
                )
            t_res = self.rl_brain.teach_phrase(phrase, action)
            if not t_res.get("ok"):
                return "Could not save that phrase." if is_en else "এই কথাটি সংরক্ষণ করা যায়নি।"
            if t_res.get("trained"):
                return (
                    f"Learned '{phrase}' -> {action} and retrained Student Policy (0 LLM ready!)."
                    if is_en
                    else f"শিখে নিয়েছি: '{phrase}' -> {action}। এখন থেকেই ০-LLM-এ চলবে!"
                )
            return (
                f"Saved '{phrase}' -> {action} (+10 XP). Say 'sleep train' after one more command class."
                if is_en
                else f"শিখে নিয়েছি: '{phrase}' -> {action} (+10 XP)। আরেকটি ভিন্ন কমান্ড বা চ্যাটের পর 'sleep train' বললেই সক্রিয় হবে।"
            )

        if intent == "diagnostics_report":
            from core.command_diagnostics import get_diagnostics_summary
            s = get_diagnostics_summary(limit_issues=5)
            if is_en:
                return (
                    f"Diagnostics: {s['total']} commands, {s['understand_rate_pct']}% understood, "
                    f"{s['missed']} missed, {s['user_flagged']} flagged, {s['dropped']} dropped. "
                    f"Saved in data/command_diagnostics.jsonl."
                )
            return (
                f"ডায়াগনস্টিক রিপোর্ট: মোট {s['total']}টি কমান্ড, বোঝার হার {s['understand_rate_pct']}%, "
                f"মিসড {s['missed']}টি, ফ্ল্যাগড {s['user_flagged']}টি, ড্রপড {s['dropped']}টি।"
            )

        if intent == "what_learned":
            from core.self_learner import get_persona_summary
            summary = get_persona_summary()
            return summary if is_en else f"আপনার সম্পর্কে যা শিখেছি:\n{summary}"

        if intent == "list_docs":
            from core.personal_knowledge import list_documents
            docs = list_documents()
            if not docs:
                return (
                    "No local documents indexed yet. Add files in Knowledge Hub."
                    if is_en
                    else "এখনো কোনো ফাইল ইনডেক্স করা হয়নি। Knowledge Hub থেকে PDF বা নোট যোগ করুন।"
                )
            hdr = "Indexed Local Documents:" if is_en else "ইনডেক্স করা লোকাল ডকুমেন্টসমূহ:"
            lines = [hdr] + [
                f"{idx}. {d['filename']} ({d['chunk_count']} chunks, {d['char_count']} chars)"
                for idx, d in enumerate(docs[:15], 1)
            ]
            return "\n".join(lines)

        if intent == "export_dataset":
            from core.dataset_exporter import export_training_dataset, generate_colab_notebook
            ds_res = export_training_dataset()
            nb_res = generate_colab_notebook()
            if is_en:
                return (
                    f"Dataset & Free Colab QLoRA Notebook exported:\n"
                    f"- Examples: {ds_res['total_examples']} "
                    f"(seed={ds_res['seed_count']}, memory={ds_res['memory_qa_count']}, "
                    f"history={ds_res['history_count']}, filtered_sensitive={ds_res['filtered_sensitive']})\n"
                    f"- Dataset: {ds_res['path']}\n"
                    f"- Notebook: {nb_res['path']}"
                )
            return (
                f"ডাটাসেট এবং Free Colab QLoRA নোটবুক এক্সপোর্ট হয়েছে:\n"
                f"- মোট উদাহরণ: {ds_res['total_examples']} টি "
                f"(seed={ds_res['seed_count']}, memory={ds_res['memory_qa_count']}, "
                f"history={ds_res['history_count']}, বাদ দেওয়া সংবেদনশীল={ds_res['filtered_sensitive']})\n"
                f"- Dataset: {ds_res['path']}\n"
                f"- Colab Notebook: {nb_res['path']}"
            )

        if intent == "build_persona_model":
            from core.dataset_exporter import build_ollama_persona_model
            res = build_ollama_persona_model()
            if res.get("ok"):
                try:
                    from core.llm_router import get_router
                    get_router().set_models(
                        "ollama",
                        [res["model_name"], "qwen3:4b-instruct-2507-q4_K_M", "qwen2.5:3b", "qwen3:4b"],
                    )
                except Exception:
                    pass
                return (
                    f"Custom local persona model '{res['model_name']}' is ready on Ollama (base: {res['base_model']})."
                    if is_en
                    else f"আপনার কাস্টম পার্সোনা মডেল '{res['model_name']}' তৈরি হয়ে অ্যাক্টিভ হয়েছে (base: {res['base_model']})।"
                )
            err = res.get("error") or "Unknown error"
            return (
                f"Could not build persona model: {err}"
                if is_en
                else f"পার্সোনা মডেল তৈরি করা যায়নি: {err}"
            )

        if intent == "forget":
            return "Go to Memory Hub to clear saved memories." if is_en else "মেমোরি মুছতে Memory Hub বা Settings-এ যান।"

        if intent == "recall":
            from core.long_memory import format_for_prompt
            mem_str = format_for_prompt()
            if mem_str.strip():
                content = mem_str.split("\n", 1)[1] if "\n" in mem_str else mem_str
                if content.strip():
                    return f"আপনার সম্পর্কে যা জানি:\n{content.strip()}"
            return "এখনো আপনার সম্পর্কে কিছু সেভ করা নেই।" if not is_en else "No saved facts yet."

        # ── Screen Reader / Click (4-Layer UIA-First + YouTube Aware) ────────
        if intent == "screen_click":
            if not target:
                return "কোনটা ক্লিক করব নাম বলুন।" if not is_en else "Specify what to click."
            from tools.screen_reader import ScreenReader, _get_foreground_window_title

            win_title = (_get_foreground_window_title() or "").lower()
            rl = raw.lower()
            sr = ScreenReader()
            if "youtube" in win_title or any(k in rl for k in ("youtube", "ইউটিউব", "thumbnail", "থাম্বনেইল")):
                res = sr.click_youtube_video_vision(target)
            else:
                res = sr.find_and_click_vision(target)
            if isinstance(res, str) and res.startswith(("CONFIRM_POWER:", "CONFIRM_ACTION:")):
                return self._ask_power_confirmation(res.split(":", 1)[1].strip(), "en" if is_en else "bn")
            if is_en and res == "ক্লিক করেছি।":
                return short_ack("done", "en")
            return res

        if intent == "screen_read":
            from tools.screen_reader import ScreenReader
            sr = ScreenReader()
            ocr = sr.read_screen()
            if ocr.get("text"):
                return f"Screen text: {ocr['text'][:380]}"
            return sr.analyze_screen("এই screen এ কী দেখছো? সংক্ষেপে বাংলায় বলো।", lang="en" if is_en else "bn")

        if intent == "screen_analyze":
            from tools.screen_reader import ScreenReader
            question = raw.strip() or "এই screen এ কী দেখছো? বাংলায় বলো।"
            return ScreenReader().analyze_screen(question, lang="en" if is_en else "bn")

        if intent == "list_videos":
            from tools.screen_reader import ScreenReader
            return ScreenReader().list_youtube_videos()

        # ── UI / Stats ────────────────────────────────────────────
        if intent == "show_stats":
            stats = self.learner.get_stats()
            tstats = get_router().get_token_stats()
            zero_hits = tstats.get("zero_api_hits", 0)
            api_calls = tstats.get("api_calls", 0)
            lines = [
                f"Sessions: {stats['total_sessions']} | Commands: {stats['total_commands']}",
                f"Zero-API Hits: {zero_hits} | API Calls: {api_calls}",
                "Top:",
            ] + [f"  {n}: {c}x" for n, c in stats["top_commands"]]
            return "\n".join(lines)

        if intent == "show_history":
            recent = self.learner.history[-10:]
            if not recent:
                return "কোনো হিস্ট্রি নেই।" if not is_en else "No history yet."
            lines = ["সর্বশেষ commands:"]
            for h in reversed(recent):
                lines.append(f"[{h.get('time', '')[:16]}] {h.get('text', '')[:50]}")
            return "\n".join(lines)

        # ── Voice ─────────────────────────────────────────────────
        if intent == "list_voices":
            from voice.tts import get_voice_list
            return get_voice_list()

        if intent == "change_voice":
            from voice.tts import VOICE_PROFILES, set_voice
            for key in VOICE_PROFILES:
                if key in raw.lower():
                    return set_voice(key)
            return "Voice tab থেকে পছন্দের voice সিলেক্ট করে Apply চাপুন।" if not is_en else "Select a voice from the Voice tab."

        if intent == "set_gender_male":
            set_user_gender("male")
            return "ঠিক আছে, স্যার।" if (self._is_bangla(raw) or not is_en) else "Understood, Sir."
        if intent == "set_gender_female":
            set_user_gender("female")
            return "ঠিক আছে, ম্যাডাম।" if (self._is_bangla(raw) or not is_en) else "Understood, Madam."

        # ── Chitchat (0 LLM) ──────────────────────────────────────
        h_bn = get_honorific("bn")
        h_en = get_honorific("en")
        if intent == "greeting":
            if self._is_bangla(raw) or (lang == "bn"):
                return random.choice([f"হ্যালো, {h_bn}! কী করতে পারি?", f"হাই, {h_bn}! বলুন কী দরকার?"])
            return random.choice([f"Hello, {h_en}! How can I help?", f"Hi, {h_en}! Ready when you are."])

        if intent == "how_are_you":
            return f"ভালো আছি, {h_bn}! বলুন কী করতে পারি?" if not is_en else f"Doing great, {h_en}! How can I help?"

        if intent == "joke":
            return random.choice(JOKES_EN if is_en else JOKES_BN)

        if intent == "thanks":
            return f"Anytime, {h_en}!" if is_en else f"স্বাগতম, {h_bn}!"

        # ── News (0 LLM) ──────────────────────────────────────────
        if intent in ("news_bangladesh", "news_general"):
            return format_news_response(get_news("bangladesh", 5), "bangladesh")
        if intent == "news_tech":
            return format_news_response(get_news("tech", 5), "tech")
        if intent == "news_world":
            return format_news_response(get_news("world", 5), "world")
        if intent == "news_sports":
            return format_news_response(get_news("sports", 5), "sports")

        # ── Daily Utilities: Messaging, Currency, World Time, Date Math, Dict, BMI, Random ─
        lcode = "en" if is_en else "bn"
        if intent == "send_message":
            return (
                "Tell me who and what to send — e.g. send WhatsApp message 'hello' to Alex."
                if is_en
                else "কাকে কী মেসেজ পাঠাবো বলুন — যেমন: হোয়াটসঅ্যাপে Alex-কে 'হ্যালো' মেসেজ পাঠাও।"
            )
        if intent == "take_message":
            msg_body = re.sub(
                r"^(?:take\s+message|message\s+নাও)\s*[:\-]?\s*",
                "",
                raw.strip(),
                flags=re.IGNORECASE,
            ).strip()
            if msg_body:
                add_note(f"Message: {msg_body}", lang=lcode)
                return "Message saved to notes." if is_en else "মেসেজটি নোটে সেভ করেছি।"
            return "What message should I note down?" if is_en else "কী মেসেজ লিখে রাখব বলুন?"
        if intent == "currency_convert":
            from tools.utilities import convert_currency
            return convert_currency(target or raw, lang=lcode)
        if intent == "world_time":
            from tools.utilities import get_world_time
            return get_world_time(target or raw, lang=lcode)
        if intent == "date_calc":
            from tools.utilities import calculate_date_info
            return calculate_date_info(target or raw, lang=lcode)
        if intent == "define_word":
            from tools.utilities import define_word
            ans_dict = define_word(target or raw, lang=lcode)
            if ans_dict:
                return ans_dict
            qa_fb = answer_factual(target or raw, lang=lcode)
            if qa_fb:
                return qa_fb
            return "শব্দটির সংজ্ঞা খুঁজে পাওয়া যায়নি।" if not is_en else "Could not find a definition for that word."
        if intent == "bmi_calc":
            from tools.utilities import calculate_bmi
            return calculate_bmi(target or raw, lang=lcode)
        if intent == "generate_password":
            from tools.utilities import generate_password
            n_len = int(target) if (target and target.isdigit()) else 16
            return generate_password(length=n_len, copy=True, lang=lcode)
        if intent == "generate_uuid":
            from tools.utilities import generate_uuid
            return generate_uuid(copy=True, lang=lcode)
        if intent == "flip_coin":
            from tools.utilities import flip_coin
            return flip_coin(lang=lcode)
        if intent == "roll_dice":
            from tools.utilities import roll_dice
            return roll_dice(target or raw, lang=lcode)
        if intent == "random_number":
            from tools.utilities import random_number
            return random_number(target or raw, lang=lcode)
        if intent == "quote":
            from tools.utilities import get_motivational_quote
            return get_motivational_quote(lang=lcode)
        if intent == "word_count":
            from tools.utilities import count_words_text
            return count_words_text(from_clipboard=True, lang=lcode)
        if intent == "clipboard_transform":
            from tools.utilities import transform_clipboard
            return transform_clipboard(target or "upper", lang=lcode)

        # ── Calculate & Units (0 LLM) ─────────────────────────────
        if intent == "calculate":
            return calculate(target or raw)

        # ── Sites & URLs (0 LLM) ──────────────────────────────────
        if intent == "open_my_website":
            return self.browser.open_site("my_website", lang=lcode)
        if intent == "open_github":
            return self.browser.open_site("my_github", lang=lcode)
        if intent == "open_incognito":
            self.browser.open_incognito()
            return short_ack("open", lcode)
        if intent == "goto_url":
            url_match = re.search(r"(?:https?://)?[\w-]+(?:\.[\w-]+)+(?:/[\w./?=&%-]*)?", raw)
            if url_match:
                url = url_match.group(0)
                self.browser.goto_url(url)
                return short_ack("open", lcode)
            return "URL টা স্পষ্ট করে বলুন।" if not is_en else "Please clarify the URL."

        site_intents = {
            "open_facebook": "facebook",
            "open_youtube": "youtube",
            "open_youtube_music": "youtube_music",
            "open_whatsapp": "whatsapp",
            "open_google": "google",
            "open_instagram": "instagram",
            "open_gmail": "gmail",
            "open_twitter": "twitter",
            "open_linkedin": "linkedin",
            "open_reddit": "reddit",
            "open_chatgpt": "chatgpt",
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
            "open_netflix": "netflix",
        }
        if intent in site_intents:
            self.browser.open_site(site_intents[intent], lang=lcode)
            return short_ack("open", lcode)

        if intent == "open_chrome":
            self.browser.open_chrome()
            return short_ack("open", lcode)

        # ── Search & Translate (0 LLM) ────────────────────────────
        if intent == "play_playlist_youtube":
            q_pl = target or ("lofi beats" if is_en else "bangla song")
            self.browser.play_playlist_on_youtube(q_pl)
            return short_ack("play", lcode)
        if intent == "play_on_youtube":
            tl_raw = raw.lower()
            explicit_yt = any(w in tl_raw for w in ("youtube", "ইউটিউব"))
            explicit_sp = any(w in tl_raw for w in ("spotify", "স্পটিফাই"))
            q_yt = target or ("relaxing music" if is_en else "bangla song")
            if not explicit_yt and not explicit_sp and self.rl_brain is not None:
                try:
                    arm = self.rl_brain.choose_bandit_arm(
                        "music_player",
                        ["youtube", "spotify"],
                        default_arm="youtube",
                        min_margin=0.05,
                    )
                except Exception:
                    arm = "youtube"
                self._last_choice_meta = ("music_player", arm)
                if arm == "spotify":
                    self.browser.search_spotify(q_yt)
                    return short_ack("play", lcode)
            self.browser.play_on_youtube(q_yt)
            return short_ack("play", lcode)
        if intent == "search_facebook":
            if not target:
                return "কী খুঁজব?" if not is_en else "What should I search?"
            self.browser.search_facebook(target)
            return short_ack("search", lcode)
        if intent == "search_google":
            if target:
                self.browser.search_google(target)
                return short_ack("search", lcode)
            return "কী সার্চ করব?" if not is_en else "What should I search?"
        if intent == "search_youtube":
            if target:
                self.browser.search_youtube(target)
                return short_ack("search", lcode)
            return "কী সার্চ করব?" if not is_en else "What should I search?"
        if intent == "search_wikipedia":
            self.browser.search_wikipedia(target or raw)
            return short_ack("search", lcode)
        if intent == "search_maps":
            self.browser.search_maps(target or raw)
            return short_ack("search", lcode)
        if intent == "search_github":
            self.browser.search_github(target)
            return short_ack("search" if target else "open", lcode)
        if intent == "search_stackoverflow":
            self.browser.search_stackoverflow(target)
            return short_ack("search" if target else "open", lcode)
        if intent == "search_scholar":
            self.browser.search_scholar(target)
            return short_ack("search" if target else "open", lcode)
        if intent == "search_images":
            self.browser.search_images(target)
            return short_ack("search" if target else "open", lcode)
        if intent == "search_shopping":
            shop_site = "amazon" if any(w in raw.lower() for w in ("amazon", "অ্যামাজন")) else "daraz"
            self.browser.search_shopping(target, site=shop_site)
            return short_ack("search" if target else "open", lcode)
        if intent == "search_spotify":
            self.browser.search_spotify(target)
            return short_ack("search" if target else "open", lcode)
        if intent == "compose_email":
            self.browser.compose_email(to=target)
            return short_ack("open", lcode)
        if intent == "translate_text":
            if not target:
                return "কী অনুবাদ করব?" if not is_en else "What should I translate?"
            from core.translator import translate_text
            res = translate_text(target, target_lang="auto")
            if res:
                return res
            self.browser.search_translate(target)
            return short_ack("open", lcode)
        if intent == "search_web":
            if target:
                self.browser.search_google(target)
                return short_ack("search", lcode)
            return "কী সার্চ করব?" if not is_en else "What should I search?"

        # ── Direct Desktop Apps (0 LLM!) ──────────────────────────
        direct_apps = {
            "open_vscode": "vscode",
            "open_notepad": "notepad",
            "open_calculator": "calculator",
            "open_camera": "camera",
            "open_file_explorer": "file_explorer",
            "open_settings": "settings",
            "open_task_manager": "task_manager",
            "open_cmd": "cmd",
            "open_powershell": "powershell",
            "open_spotify": "spotify",
            "open_discord": "discord",
            "open_telegram": "telegram",
            "open_word": "winword",
            "open_excel": "excel",
            "open_powerpoint": "powerpnt",
            "open_paint": "paint",
            "open_snipping_tool": "snipping tool",
            "open_control_panel": "control panel",
            "open_vlc": "vlc",
        }
        if intent in direct_apps:
            self.system.open_app(direct_apps[intent])
            return short_ack("open", lcode)

        if intent == "open_app_generic" and target:
            self.system.open_app(target)
            return short_ack("open", lcode)
        if intent == "close_app_generic" and target:
            self.system.close_app(target)
            return short_ack("close", lcode)
        if intent == "open_folder":
            res_f = self.system.open_folder(target or "downloads")
            if "নাই" in res_f or "missing" in res_f.lower() or "error" in res_f.lower():
                return res_f
            return short_ack("open", lcode)

        # ── Scroll & Browser Tabs ─────────────────────────────────
        if intent == "scroll_down_cont":
            rl_low = raw.lower()
            is_slow = (target == "slow") or any(w in rl_low for w in ("slowly", "slow", "স্লোলি", "ধীরে", "আস্তে"))
            is_fast = (target == "fast") or any(w in rl_low for w in ("faster", "fast", "দ্রুত"))
            spd = 5 if is_fast else (2 if is_slow else 3)
            self.browser.start_scroll_down(speed=spd, slow=is_slow)
            return short_ack("done", lcode)
        if intent == "scroll_up_cont":
            rl_low = raw.lower()
            is_slow = (target == "slow") or any(w in rl_low for w in ("slowly", "slow", "স্লোলি", "ধীরে", "আস্তে"))
            is_fast = (target == "fast") or any(w in rl_low for w in ("faster", "fast", "দ্রুত"))
            spd = 5 if is_fast else (2 if is_slow else 3)
            self.browser.start_scroll_up(speed=spd, slow=is_slow)
            return short_ack("done", lcode)
        if intent == "scroll_stop":
            self.browser.stop_scroll()
            return short_ack("stopped", lcode)
        if intent == "scroll_up":
            self.browser.scroll_up(); return short_ack("done", lcode)
        if intent == "scroll_down":
            self.browser.scroll_down(); return short_ack("done", lcode)
        if intent == "scroll_top":
            self.browser.scroll_top(); return short_ack("done", lcode)
        if intent == "scroll_bottom":
            self.browser.scroll_bottom(); return short_ack("done", lcode)

        if intent == "reopen_tab":
            self.browser.reopen_closed_tab(); return short_ack("open", lcode)
        if intent == "new_tab":
            self.browser.new_tab(); return short_ack("open", lcode)
        if intent == "close_tab":
            self.browser.close_tab(); return short_ack("close", lcode)
        if intent == "next_tab":
            self.browser.next_tab(); return short_ack("done", lcode)
        if intent == "prev_tab":
            self.browser.prev_tab(); return short_ack("done", lcode)
        if intent == "switch_tab_named":
            if target.startswith("NUM:"):
                self.browser.tab_by_number(int(target.split(":", 1)[1]))
                return short_ack("done", lcode)
            if target:
                self.browser.goto_tab_by_name(target)
                return short_ack("done", lcode)
            return "কোন ট্যাব?" if not is_en else "Which tab?"
        if intent == "refresh":
            self.browser.refresh(); return short_ack("done", lcode)
        if intent == "go_back":
            self.browser.go_back(); return short_ack("done", lcode)
        if intent == "go_forward":
            self.browser.go_forward(); return short_ack("done", lcode)
        if intent == "fullscreen":
            self.browser.fullscreen(); return short_ack("done", lcode)
        if intent == "zoom_in":
            self.browser.zoom_in(); return short_ack("done", lcode)
        if intent == "zoom_out":
            self.browser.zoom_out(); return short_ack("done", lcode)
        if intent == "zoom_reset":
            self.browser.zoom_reset(); return short_ack("done", lcode)
        if intent == "browser_history":
            self.browser.open_browser_history(); return short_ack("open", lcode)
        if intent == "browser_downloads":
            self.browser.open_browser_downloads(); return short_ack("open", lcode)
        if intent == "bookmark_page":
            self.browser.bookmark_page(); return short_ack("saved", lcode)

        # ── Window Management & Virtual Desktops ──────────────────
        if intent == "show_desktop":
            self.system.show_desktop(); return short_ack("done", lcode)
        if intent == "switch_window":
            self.system.switch_window(); return short_ack("done", lcode)
        if intent == "snap_window_left":
            return self.system.snap_window("left", lang=lcode)
        if intent == "snap_window_right":
            return self.system.snap_window("right", lang=lcode)
        if intent == "new_virtual_desktop":
            return self.system.new_virtual_desktop(lang=lcode)
        if intent == "close_virtual_desktop":
            return self.system.close_virtual_desktop(lang=lcode)
        if intent == "switch_desktop_next":
            return self.system.switch_virtual_desktop("next", lang=lcode)
        if intent == "switch_desktop_prev":
            return self.system.switch_virtual_desktop("prev", lang=lcode)
        if intent == "focus_window":
            from tools.window_manager import focus_window
            if target and focus_window(target):
                return f"Focused {target}." if is_en else f"{target} সামনে আনা হয়েছে।"
            return f"Window not found: {target}" if is_en else f"উইন্ডো পাওয়া যায়নি: {target}"
        if intent == "minimize_window":
            from tools.window_manager import minimize_target_or_active
            minimize_target_or_active(target)
            return short_ack("done", lcode)
        if intent == "maximize_window":
            from tools.window_manager import maximize_target_or_active
            maximize_target_or_active(target)
            return short_ack("done", lcode)
        if intent == "close_window":
            self.system.close_active_window(); return short_ack("close", lcode)

        # ── YouTube Controls ──────────────────────────────────────
        if intent == "yt_speed_up": self.browser.yt_speed_up(); return short_ack("done", lcode)
        if intent == "yt_speed_down": self.browser.yt_speed_down(); return short_ack("done", lcode)
        if intent == "yt_speed_normal": self.browser.yt_speed_normal(); return short_ack("done", lcode)
        if intent == "yt_forward": self.browser.yt_forward(); return short_ack("done", lcode)
        if intent == "yt_backward": self.browser.yt_backward(); return short_ack("done", lcode)
        if intent == "yt_next": self.browser.yt_next(); return short_ack("done", lcode)
        if intent == "yt_prev": self.browser.yt_prev(); return short_ack("done", lcode)
        if intent == "yt_fullscreen": self.browser.yt_fullscreen(); return short_ack("done", lcode)
        if intent == "yt_mute": self.browser.yt_mute(); return short_ack("done", lcode)
        if intent == "yt_play_pause": self.browser.yt_play_pause(); return short_ack("done", lcode)

        # ── Keyboard, Editing & Clipboard ─────────────────────────
        if intent == "clipboard_read":
            return self.system.read_clipboard(lang=lcode)
        if intent == "clipboard_clear":
            self.system.clear_clipboard(lang=lcode)
            return short_ack("deleted", lcode)
        if intent == "clipboard_history":
            return self.system.open_clipboard_history(lang=lcode)
        if intent == "type_text":
            if target:
                self.system.type_text(target)
                return short_ack("done", lcode)
            return "কী টাইপ করব?" if not is_en else "What should I type?"
        if intent == "press_enter":
            self.system.press_enter(); return short_ack("done", lcode)
        if intent == "press_backspace":
            self.system.press_backspace(); return short_ack("deleted", lcode)
        if intent == "copy":
            self.system.copy(); return short_ack("done", lcode)
        if intent == "cut":
            return self.system.cut(lang=lcode)
        if intent == "paste":
            self.system.paste(); return short_ack("done", lcode)
        if intent == "select_all":
            self.system.select_all(); return short_ack("done", lcode)
        if intent == "undo":
            self.system.undo(); return short_ack("done", lcode)
        if intent == "redo":
            return self.system.redo(lang=lcode)
        if intent == "save_file":
            return self.system.save_file(lang=lcode)
        if intent == "print_page":
            return self.system.print_page(lang=lcode)
        if intent == "find_in_page":
            return self.system.find_in_page(query=target, lang=lcode)

        # ── Volume, Media & Brightness ────────────────────────────
        if intent == "volume_up":
            self.system.volume_up(); return short_ack("done", lcode)
        if intent == "volume_down":
            self.system.volume_down(); return short_ack("done", lcode)
        if intent == "volume_set":
            pct = int(target) if (target and target.isdigit()) else 50
            return self.system.set_volume_percent(pct, lang=lcode)
        if intent == "mute":
            self.system.mute(); return short_ack("done", lcode)
        if intent == "play_pause":
            self.system.play_pause(); return short_ack("done", lcode)
        if intent == "media_next":
            self.system.media_next(); return short_ack("done", lcode)
        if intent == "media_prev":
            self.system.media_prev(); return short_ack("done", lcode)
        if intent == "brightness_up":
            self.system.set_brightness(+15); return short_ack("done", lcode)
        if intent == "brightness_down":
            self.system.set_brightness(-15); return short_ack("done", lcode)
        if intent == "brightness_set":
            lvl = int(target) if (target and target.isdigit()) else 50
            return self.system.set_brightness(absolute=lvl)

        # ── Screenshot, Files, Quick Settings, Theme & GPU ────────
        if intent == "screenshot":
            self.system.screenshot(); return short_ack("saved", lcode)
        if intent == "organize_desktop":
            self.files.organize_desktop(); return short_ack("done", lcode)
        if intent == "restore_desktop":
            self.files.restore_desktop(); return short_ack("done", lcode)
        if intent == "organize_downloads":
            return self.files.organize_downloads(lang=lcode)
        if intent == "restore_downloads":
            return self.files.restore_downloads(lang=lcode)
        if intent == "open_latest_download":
            return self.files.open_latest_download(lang=lcode)
        if intent == "recent_downloads":
            items = self.files.get_recent_downloads(limit=5)
            if not items:
                return "Downloads folder is empty." if is_en else "ডাউনলোড ফোল্ডার খালি।"
            hdr = "Recent downloads:" if is_en else "সাম্প্রতিক ডাউনলোড:"
            return hdr + "\n" + "\n".join(f"{i}. {it['name']} ({it['size_str']})" for i, it in enumerate(items, 1))
        if intent == "find_file":
            if not target:
                return "কোন ফাইল খুঁজব?" if not is_en else "Which file should I look for?"
            rl = raw.lower()
            folder_hint = None
            for keys, fk in (
                (("downloads", "download", "ডাউনলোড"), "downloads"),
                (("documents", "document", "ডকুমেন্টস", "ডকুমেন্ট"), "documents"),
                (("desktop", "ডেস্কটপ"), "desktop"),
                (("pictures", "picture", "পিকচার্স", "ছবি"), "pictures"),
            ):
                if any(k in rl for k in keys):
                    folder_hint = fk
                    break
            found_items = self.files.search_files_across_folders(target, folder=folder_hint, limit=5)
            if not found_items:
                return f"'{target}' ফাইলটি পাওয়া যায়নি।" if not is_en else f"File '{target}' not found."
            hdr = f"Found {len(found_items)} match(es):" if is_en else f"{len(found_items)}টি ফাইল পাওয়া গেছে:"
            return hdr + "\n" + "\n".join(
                f"{i}. {it['name']} [{it['folder']}, {it['size_str']}] — {it['path']}"
                for i, it in enumerate(found_items, 1)
            )
        if intent == "create_folder":
            rl = raw.lower()
            parent = "desktop"
            for keys, fk in (
                (("downloads", "ডাউনলোড"), "downloads"),
                (("documents", "ডকুমেন্টস", "ডকুমেন্ট"), "documents"),
                (("pictures", "পিকচার্স", "ছবি"), "pictures"),
            ):
                if any(k in rl for k in keys):
                    parent = fk
                    break
            return self.files.create_folder(target, parent_folder=parent, lang=lcode)
        if intent == "open_wifi_settings":
            return self.system.open_windows_setting("wifi", lang=lcode)
        if intent == "open_bluetooth_settings":
            return self.system.open_windows_setting("bluetooth", lang=lcode)
        if intent == "open_sound_settings":
            return self.system.open_windows_setting("sound", lang=lcode)
        if intent == "open_display_settings":
            return self.system.open_windows_setting("display", lang=lcode)
        if intent == "open_night_light":
            return self.system.open_windows_setting("nightlight", lang=lcode)
        if intent == "set_dark_mode":
            return self.system.set_windows_theme("dark", lang=lcode)
        if intent == "set_light_mode":
            return self.system.set_windows_theme("light", lang=lcode)
        if intent == "open_recycle_bin":
            return self.system.open_recycle_bin(lang=lcode)
        if intent == "empty_recycle_bin":
            return self._ask_power_confirmation("empty_recycle_bin", lcode)
        if intent == "free_gpu":
            from core.ollama_manager import unload_all_models
            ok, msg = unload_all_models()
            log(f"[GPU] {msg}")
            if ok:
                return short_ack("ok", lcode)
            return "GPU খালি করতে সমস্যা হয়েছে।" if not is_en else "Could not free GPU VRAM."

        # ── System Power (SAFE confirmation for shutdown/restart/schedule) ─
        if intent == "cancel_shutdown":
            return self.system.cancel_shutdown(lang=lcode)
        if intent == "scheduled_shutdown":
            act_token = f"scheduled_{target}" if target else "scheduled_shutdown:60"
            return self._ask_power_confirmation(act_token, lcode)
        if intent in ("shutdown", "restart"):
            return self._ask_power_confirmation(intent, lcode)
        if intent == "sleep":
            self.system.sleep(); return short_ack("done", lcode)
        if intent == "lock":
            self.system.lock(); return short_ack("done", lcode)

        # ── Plugins (0 LLM) ─────────────────────────────────────────
        if intent == "list_plugins":
            plugins = self.plugins.list_plugins()
            if not plugins:
                return (
                    "No plugins installed in plugins/ yet."
                    if is_en
                    else "plugins/ ফোল্ডারে এখনো কোনো প্লাগইন নেই।"
                )
            lines = []
            for p in plugins:
                state = "ON" if p["enabled"] else "OFF"
                lines.append(f"- {p['name']} v{p['version']} [{state}]")
            header = f"Installed plugins ({len(plugins)}):" if is_en else f"ইন্সটল করা প্লাগইন ({len(plugins)}টি):"
            return header + "\n" + "\n".join(lines)
        if intent == "reload_plugins":
            self.plugins.reload_plugins()
            return short_ack("reloaded", lcode)

        # ── Time / Date ───────────────────────────────────────────
        if intent == "tell_time":
            return self.system.get_time(lang=lcode)
        if intent == "tell_date":
            return self.system.get_date(lang=lcode)

        return ""

    # ── LLM Fallback ──────────────────────────────────────────────
    def _llm_fallback(self, text: str, ui_mode: str = "auto") -> str:
        try:
            from core.llm import chat
            return chat(
                text,
                history=self.memory.get_history()[:-1],
                language=ui_mode,
                on_chunk=self.on_stream_chunk,
                should_cancel=self.on_should_cancel,
                stt_alternatives=getattr(self, "_current_stt_alternatives", None),
            )
        except Exception as e:
            log(f"LLM Error: {e}", "ERROR")
            return "এই মুহূর্তে উত্তর দিতে পারছি না।"
