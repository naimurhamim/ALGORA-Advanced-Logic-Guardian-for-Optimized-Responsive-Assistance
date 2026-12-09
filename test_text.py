# -*- coding: utf-8 -*-
r"""
Algora 2.0 — Text Mode Test
Mic ছাড়া keyboard দিয়ে command দাও, দেখো কাজ করে কিনা।
চালাও: venv2\Scripts\python.exe test_text.py
বন্ধ করতে: 'exit' লিখো
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from core.brain import Brain
from voice.tts import speak
from utils.logger import log

brain = Brain()

print("=" * 50)
print("  Algora 2.0 — Text Test Mode")
print("  Bangla বা English command লিখুন।")
print("  বন্ধ করতে: exit")
print("=" * 50)

while True:
    try:
        text = input("\n🧑 আপনি: ").strip()
        if not text:
            continue
        if text.lower() in ("exit", "quit", "বন্ধ"):
            print("বন্ধ হচ্ছি।")
            break

        response = brain.process(text)
        print(f"🤖 Algora: {response}")
        if response:
            speak(response)

    except KeyboardInterrupt:
        print("\nবন্ধ হচ্ছি।")
        break
    except Exception as e:
        print(f"❌ Error: {e}")
