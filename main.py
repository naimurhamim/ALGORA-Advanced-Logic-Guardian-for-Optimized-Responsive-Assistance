# -*- coding: utf-8 -*-
r"""
╔══════════════════════════════════════════════════════╗
║           ALGORA 2.0 — JARVIS Mode                   ║
║   Bangla voice → intent → automation + personality   ║
╚══════════════════════════════════════════════════════╝
Run: venv2\Scripts\python.exe main.py
"""

import sys
import os
import time
import random
import threading

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from config import BOT_NAME, USER_NAME
from core.app_settings import get_honorific
from voice.stt import listen
from voice.tts import speak, stop_speaking, is_speaking
from voice.interrupt_listener import InterruptListener
from core.brain import Brain
from tools.notifier import NotificationMonitor
from utils.logger import log

EXIT_WORDS  = ["বন্ধ হও", "exit", "quit", "বাই", "goodbye", "বন্ধ করো"]
CLEAR_WORDS = ["memory clear", "ক্লিয়ার", "ভুলে যাও"]
WAKE_WORDS  = ["আলগোরা", "algora", "এলগোরা"]

GREETINGS = [
    "হ্যালো {hon}! আমি {name}, সবসময় আপনার সেবায় হাজির। বলুন কী করব?",
    "এসে গেছি {hon}! {name} ready। কী হুকুম?",
    "Good {time}, {hon}! {name} এখানে। কী করতে পারি?",
]

# ── Interrupt state ───────────────────────────────────────────────
_interrupted      = False
_interrupt_text   = ""
_interrupt_event  = threading.Event()


def get_time_greeting():
    h = time.localtime().tm_hour
    if 5 <= h < 12:   return "morning"
    if 12 <= h < 17:  return "afternoon"
    if 17 <= h < 21:  return "evening"
    return "night"


def on_interrupt(heard_text: str):
    """Interrupt callback — TTS থামাও, main loop কে জানাও।"""
    global _interrupted, _interrupt_text
    log(f"INTERRUPTED by: {heard_text}")
    stop_speaking()
    _interrupted     = True
    _interrupt_text  = heard_text
    _interrupt_event.set()


def greet(brain: Brain):
    msg = random.choice(GREETINGS).format(
        name=BOT_NAME,
        time=get_time_greeting(),
        hon=get_honorific("bn"),
    )
    speak(msg)


def main():
    global _interrupted, _interrupt_text

    print("=" * 55)
    print(f"  {BOT_NAME} 2.0 — JARVIS Mode")
    print(f"  বলার মাঝে 'আলগোরা' বললে interrupt হবে।")
    print(f"  বন্ধ করতে: 'বন্ধ হও'")
    print("=" * 55)

    brain = Brain()

    # ── Background services ───────────────────────────────────────
    monitor  = NotificationMonitor(callback=brain.on_notification)
    interrupter = InterruptListener(on_interrupt=on_interrupt)
    monitor.start()
    interrupter.start()

    greet(brain)

    while True:
        try:
            # Reset interrupt state
            _interrupted    = False
            _interrupt_text = ""
            _interrupt_event.clear()

            # Listen for command
            text = listen()

            if not text:
                continue

            text_lower = text.lower().strip()

            # ── Exit ──────────────────────────────────────────────
            if any(w in text_lower for w in EXIT_WORDS):
                speak(f"ঠিক আছে {get_honorific('bn')}, বন্ধ হচ্ছি। আবার দেখা হবে!")
                monitor.stop()
                interrupter.stop()
                log("Session ended.")
                break

            # ── Memory clear ──────────────────────────────────────
            if any(w in text_lower for w in CLEAR_WORDS):
                brain.memory.clear()
                speak(f"Memory মুছে ফেললাম, {get_honorific('bn')}!")
                continue

            # ── Wake word strip ───────────────────────────────────
            clean_text = text_lower
            for ww in WAKE_WORDS:
                if clean_text.startswith(ww):
                    clean_text = text[len(ww):].strip()
                    break

            if not clean_text:
                speak(f"বলুন {get_honorific('bn')}, কী করব?")
                continue

            # ── Process command ───────────────────────────────────
            response = brain.process(clean_text)

            if not response:
                continue

            # ── Speak response (interruptible) ────────────────────
            # Long response? Speak in chunks so interrupt works faster
            chunks = _split_into_chunks(response)

            for chunk in chunks:
                if _interrupted:
                    # Interrupted — handle the interrupt command
                    log(f"Handling interrupt: {_interrupt_text}")
                    # Strip wake word from interrupt text
                    interrupt_cmd = _interrupt_text
                    for ww in WAKE_WORDS:
                        if ww in interrupt_cmd:
                            interrupt_cmd = interrupt_cmd.replace(ww, "").strip()
                    if interrupt_cmd:
                        int_response = brain.process(interrupt_cmd)
                        if int_response:
                            speak(int_response)
                    break

                speak(chunk)

                # Small pause between chunks
                time.sleep(0.05)

        except KeyboardInterrupt:
            speak(f"বন্ধ হচ্ছি, {get_honorific('bn')}!")
            monitor.stop()
            interrupter.stop()
            break
        except Exception as e:
            log(f"Main loop error: {e}", "ERROR")
            speak("একটু সমস্যা হলো, আবার বলুন।")


def _split_into_chunks(text: str, max_chars: int = 80) -> list:
    """
    Long text কে ছোট chunks এ ভাগ করো।
    Sentence boundary তে ভাগ করার চেষ্টা করো।
    """
    if len(text) <= max_chars:
        return [text]

    # Split on sentence endings
    import re
    sentences = re.split(r'(?<=[।!?])\s*', text)
    sentences = [s.strip() for s in sentences if s.strip()]

    chunks = []
    current = ""
    for s in sentences:
        if len(current) + len(s) <= max_chars:
            current += (" " if current else "") + s
        else:
            if current:
                chunks.append(current)
            current = s
    if current:
        chunks.append(current)

    return chunks if chunks else [text]


if __name__ == "__main__":
    main()
