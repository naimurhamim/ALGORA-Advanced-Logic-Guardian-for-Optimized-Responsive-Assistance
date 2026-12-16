# -*- coding: utf-8 -*-
r"""
A.L.G.O.R.A 2.0 — Main Command Center Launcher
Thread-safe UI signals + Single sequential command queue + Echo Guard + Dynamic HUD sync (Zero Emojis).
Run: venv2\Scripts\python.exe run_algora.py
"""

import datetime
import os
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
import queue
import sys
import threading

from PyQt6.QtCore import QTimer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

if getattr(sys, "frozen", False):
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")

from core.app_settings import get_honorific, get_setting
from core.brain import Brain
from core.llm import get_provider
from ui.algora_app import AlgoraQtApp
from voice.stt import get_stt_language
from voice.tts import (
    StreamingSpeaker,
    get_voice,
    reset_interrupt_flag,
    set_speech_level_callback,
    set_subtitle_callback,
    shutdown_tts,
    speak,
    stop_speaking,
    was_interrupted,
)


def build_welcome_greeting(hour: int | None = None, lang: str | None = None) -> str:
    """Return startup greeting (English by default unless startup_greeting_lang == 'bn')."""
    h = datetime.datetime.now().hour if hour is None else int(hour)
    g_lang = (lang if lang is not None else get_setting("startup_greeting_lang", "en")) or "en"
    g_lang = str(g_lang).strip().lower()
    if g_lang == "bn":
        hon = get_honorific("bn")
        if 5 <= h < 12:
            g = "শুভ সকাল"
        elif 12 <= h < 17:
            g = "শুভ দুপুর"
        elif 17 <= h < 21:
            g = "শুভ বিকাল"
        else:
            g = "শুভ রাত"
        return f"{g}, {hon}! আমি Algora। বলুন কী করতে পারি?"
    hon = get_honorific("en")
    if 5 <= h < 12:
        g = "Good morning"
    elif 12 <= h < 17:
        g = "Good afternoon"
    elif 17 <= h < 23:
        g = "Good evening"
    else:
        g = "Hello"
    return f"{g}, {hon}! I am Algora. How can I help?"


def main():
    try:
        from core.env_manager import migrate_plaintext_secrets
        migrate_plaintext_secrets()
    except Exception:
        pass

    cmd_queue: queue.Queue[str | None] = queue.Queue()
    app: AlgoraQtApp | None = None
    app_closing = threading.Event()
    turn_lock = threading.Lock()
    active_cancel: dict[str, threading.Event | None] = {"ev": None}
    active_speaker: dict[str, StreamingSpeaker | None] = {"sp": None}
    welcome_tmr: QTimer | None = None

    def _enqueue(text: str):
        if app_closing.is_set():
            return
        with turn_lock:
            ev = active_cancel["ev"]
            sp = active_speaker["sp"]
        if ev is not None:
            ev.set()
        if sp is not None:
            sp.cancel()
        else:
            stop_speaking()
        if app is not None:
            app.mark_processing(True)
        cmd_queue.put(text)

    def on_notify(msg: str):
        if app is None or app_closing.is_set():
            return
        app.add_message("system", msg)

        def _speak_notify():
            if app_closing.is_set():
                return
            try:
                app.mark_processing(False)
                app.record_speaking_reply(msg)
                app.set_state("SPEAKING")
                if not app_closing.is_set():
                    speak(msg)
            finally:
                interrupted = was_interrupted() or app_closing.is_set()
                cd = 0.0 if (interrupted or not cmd_queue.empty()) else 0.55
                app.mark_command_done(last_reply=msg, cooldown_sec=cd)
                if not interrupted and not app_closing.is_set():
                    idle_state = "LISTENING" if app.window._listening else "READY"
                    app.set_state(idle_state)

        threading.Thread(target=_speak_notify, daemon=True).start()

    brain = Brain(on_notify=on_notify)
    app = AlgoraQtApp(learner=brain.learner)
    set_speech_level_callback(app.set_speech_level)
    set_subtitle_callback(app.set_live_subtitle)

    def on_agent_step(step: dict, status: str, message: str):
        n = step.get("step", "?")
        tool = step.get("tool", "")
        desc = step.get("description", "")
        if status == "start":
            app.add_message("system", f"[STEP {n}] [{tool}] {desc}")
        elif status == "ok":
            app.add_message("system", f"  [OK] {message[:80]}")
        elif status == "fail":
            app.add_message("system", f"  [FAIL] {message[:80]}")

    brain.on_step = on_agent_step
    brain.on_correction = lambda raw, fixed: app.add_message("system", f'[Corrected] "{raw}" -> "{fixed}"')

    def _shutdown_runtime():
        if app_closing.is_set():
            return
        app_closing.set()
        if welcome_tmr is not None and welcome_tmr.isActive():
            try:
                welcome_tmr.stop()
            except Exception:
                pass
        with turn_lock:
            ev = active_cancel["ev"]
            sp = active_speaker["sp"]
        if ev is not None:
            ev.set()
        if sp is not None:
            sp.cancel()
        set_speech_level_callback(None)
        set_subtitle_callback(None)
        shutdown_tts()
        try:
            brain.timers.cancel_all()
        except Exception:
            pass
        while True:
            try:
                cmd_queue.get_nowait()
                cmd_queue.task_done()
            except queue.Empty:
                break
        cmd_queue.put(None)

    def _command_worker():
        while not app_closing.is_set():
            text = cmd_queue.get()
            if text is None or app_closing.is_set():
                cmd_queue.task_done()
                break
            response = ""
            turn_cancel = threading.Event()
            speaker = (
                StreamingSpeaker(
                    on_sentence_start=lambda s: (
                        app.record_speaking_reply(s),
                        app.set_state("SPEAKING"),
                    )
                )
                if get_setting("streaming_tts", True)
                else None
            )
            with turn_lock:
                active_cancel["ev"] = turn_cancel
                active_speaker["sp"] = speaker

            reset_interrupt_flag()
            brain.on_stream_chunk = lambda chunk, _sp=speaker, _tc=turn_cancel: (
                None
                if app_closing.is_set()
                else (
                    app.stream_bot_chunk(chunk),
                    _sp.feed(chunk) if (_sp is not None and not _tc.is_set() and not was_interrupted()) else None,
                )
            )
            brain.on_should_cancel = lambda _tc=turn_cancel: (
                app_closing.is_set() or _tc.is_set() or was_interrupted() or not cmd_queue.empty()
            )

            try:
                app.mark_processing(True)
                app.clear_bot_stream()
                app.set_state("THINKING")
                try:
                    response = brain.process(text)
                except Exception as ex:
                    import traceback
                    traceback.print_exc()
                    response = f"একটা সমস্যা হয়েছে: {str(ex)[:100]}"
                finally:
                    app.mark_processing(False)

                if app_closing.is_set() or turn_cancel.is_set():
                    if speaker is not None:
                        speaker.cancel()
                    continue

                app.clear_bot_stream()
                if not response:
                    response = "বুঝতে পারিনি।"

                app.add_message("bot", response)
                app.update_stats()
                app.refresh_memory()
                app.sync_hud_info(
                    voice=get_voice(),
                    stt=get_stt_language(),
                    llm=get_provider(),
                )
                app.record_speaking_reply(response)

                if speaker is not None and speaker.has_activity():
                    if not app_closing.is_set() and not turn_cancel.is_set() and not was_interrupted() and cmd_queue.empty():
                        speaker.finish(wait=True)
                    else:
                        speaker.cancel()
                elif (
                    response.strip()
                    and not app_closing.is_set()
                    and cmd_queue.empty()
                    and not turn_cancel.is_set()
                    and not was_interrupted()
                ):
                    try:
                        app.set_state("SPEAKING")
                        speak(response)
                    except Exception as e:
                        print(f"speak error: {e}")

                if not app_closing.is_set() and not was_interrupted() and not turn_cancel.is_set():
                    idle_state = "LISTENING" if app.window._listening else "READY"
                    app.set_state(idle_state)
            except Exception as e:
                import traceback
                traceback.print_exc()
                if speaker is not None:
                    speaker.cancel()
                try:
                    app.add_message("system", f"Error: {e}")
                    app.set_state("READY")
                except Exception:
                    pass
            finally:
                with turn_lock:
                    if active_cancel["ev"] is turn_cancel:
                        active_cancel["ev"] = None
                    if active_speaker["sp"] is speaker:
                        active_speaker["sp"] = None
                brain.on_stream_chunk = None
                brain.on_should_cancel = None
                interrupted = app_closing.is_set() or was_interrupted() or turn_cancel.is_set()
                cd = 0.0 if (interrupted or not cmd_queue.empty()) else 0.55
                app.mark_command_done(last_reply=response, cooldown_sec=cd)
                cmd_queue.task_done()

    threading.Thread(target=_command_worker, daemon=True).start()
    app.window.on_command = _enqueue
    app.window.on_shutdown = _shutdown_runtime
    app.app.aboutToQuit.connect(_shutdown_runtime)

    def _welcome():
        if app_closing.is_set():
            return
        msg = ""
        try:
            msg = build_welcome_greeting()
            if app_closing.is_set():
                return
            app.mark_processing(False)
            app.record_speaking_reply(msg)
            app.add_message("bot", msg)
            app.set_state("SPEAKING")
            speak(msg)
            if not app_closing.is_set() and not was_interrupted():
                app.set_state("LISTENING" if app.window._listening else "READY")
        except Exception as e:
            print(f"welcome error: {e}")
        finally:
            cd = 0.0 if (app_closing.is_set() or was_interrupted() or not cmd_queue.empty()) else 0.55
            app.mark_command_done(last_reply=msg, cooldown_sec=cd)

    welcome_tmr = QTimer(app.window)
    welcome_tmr.setSingleShot(True)
    welcome_tmr.timeout.connect(lambda: threading.Thread(target=_welcome, daemon=True).start() if not app_closing.is_set() else None)
    welcome_tmr.start(800)

    try:
        app.run()
    finally:
        _shutdown_runtime()


if __name__ == "__main__":
    main()
