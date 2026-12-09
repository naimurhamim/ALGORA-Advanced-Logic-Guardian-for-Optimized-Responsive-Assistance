# -*- coding: utf-8 -*-
"""
Algora 2.0 — Interrupt Listener
Background thread এ mic monitor করে।
Algora বলার মাঝে "আলগোরা" বললে TTS থামিয়ে দেয়।
"""

import threading
import speech_recognition as sr
from utils.logger import log

INTERRUPT_WORDS = [
    "আলগোরা", "algora", "এলগোরা", "থামো", "stop", "চুপ"
]


class InterruptListener:

    def __init__(self, on_interrupt):
        """
        on_interrupt: callable — interrupt detect হলে call হবে
        """
        self.on_interrupt = on_interrupt
        self._running     = False
        self._thread      = None
        self._recognizer  = sr.Recognizer()
        self._recognizer.energy_threshold    = 400
        self._recognizer.pause_threshold     = 0.4
        self._recognizer.dynamic_energy_threshold = True

    def start(self):
        self._running = True
        self._thread  = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()
        log("Interrupt listener started.")

    def stop(self):
        self._running = False

    def _loop(self):
        while self._running:
            try:
                self._listen_once()
            except Exception as e:
                log(f"[InterruptListener] {e}", "DEBUG")

    def _listen_once(self):
        from voice.tts import is_speaking

        # শুধু তখনই listen করো যখন Algora বলছে
        if not is_speaking():
            threading.Event().wait(0.3)
            return

        try:
            from voice.stt import get_mic_device
            with sr.Microphone(device_index=get_mic_device(), sample_rate=16000) as source:
                # Very short listen — just to catch interrupt word
                audio = self._recognizer.listen(
                    source,
                    timeout=1,
                    phrase_time_limit=2
                )
            text = self._recognizer.recognize_google(
                audio, language="bn-BD"
            ).lower()

            log(f"[Interrupt check] heard: {text}", "DEBUG")

            if any(w in text for w in INTERRUPT_WORDS):
                log("INTERRUPT detected!")
                self.on_interrupt(text)

        except sr.WaitTimeoutError:
            pass
        except sr.UnknownValueError:
            pass
        except Exception as e:
            log(f"[Interrupt] {e}", "DEBUG")
