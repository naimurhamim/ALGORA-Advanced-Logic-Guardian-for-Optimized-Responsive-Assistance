# Privacy Policy & Acceptable Use Policy

**Software:** A.L.G.O.R.A 2.0 — *Advanced Logic Guardian for Optimized Responsive Assistance*  
**Author & Maintainer:** MD Naimur Rashid  
**Effective Date:** December 2026

---

## Part 1 — Privacy Policy

### 1. Core Principle: Local-First, Zero Developer Collection
A.L.G.O.R.A 2.0 runs on your Windows computer as a **local-first desktop assistant**. The developer receives **zero** copies of your voice recordings, prompts, chat history, API keys, desktop actions, files, or telemetry.

### 2. Data Stored Locally on Your Device
Depending on how you run A.L.G.O.R.A, all runtime state is stored strictly on your PC inside `%LOCALAPPDATA%\ALGORA\` (installed `.exe`) or local `data/` & `.env` (source installation):

| File / Store | Purpose | Stays Local? |
|---|---|---|
| `.env` | DPAPI-encrypted Cloud API keys, display name, city, links | Yes |
| `data/app_settings.json` | Voice choices, active LLM routing mode, UI preferences | Yes |
| `data/rl_brain.db` & `data/rl_policy.npz` | Local Neural RL XP, action preferences, offline CPU policy weights | Yes |
| `data/algora_knowledge.db` & `data/long_memory.json` | Explicitly saved facts, bookmarks, and local offline RAG document index | Yes |
| `data/notes.json` | Tasks, reminders, and personal notes | Yes |
| `data/history.json`, `data/memory.json`, `data/learning.json` | Local usage counts and recent session history | Yes |
| `data/persona_profile.json` | Local style habits used optionally when chatting | Yes |
| `data/command_diagnostics.jsonl` | Missed/flagged command diagnostics (secret-redacted) | Yes |
| `data/tts_cache/` | Cached audio clips for faster voice playback | Yes |

### 3. Optional External Network Connections
You remain in full control of whether any data leaves your machine:

| Feature | Destination Service | What Is Sent & When | How to Keep 100% Offline |
|---|---|---|---|
| **Cloud AI Chat / Vision** | User-configured provider (Groq, Gemini, OpenRouter, xAI, OpenAI, Claude, etc.) | Prompts/messages (or requested screenshots) **only** when you add your own API key and send a query requiring an LLM | Set Brain mode to **LOCAL GPU (OFFLINE)** (Ollama on `127.0.0.1`) or **ZERO-LLM (0 API)** |
| **Voice Input (STT)** | Google Web Speech API *(default)* or Groq Whisper *(optional)* | Recorded speech audio **only while the mic is actively listening** and detects voice | Use typed commands (`Click to Speak` off or Mic Muted `F4`) |
| **Voice Output (TTS)** | Microsoft Edge Neural TTS *(default)* | Spoken reply text to synthesize neural audio | Automatic offline `pyttsx3` fallback when offline |
| **Web Knowledge & Weather** | Open-Meteo / `wttr.in`, Wikipedia, DuckDuckGo, RSS / NewsAPI | Only explicit search/weather/news queries triggered by you | Do not invoke web lookup tools |

When connected to third-party AI or speech APIs, your requests are subject to that respective provider's privacy policy and terms of service.

### 4. Built-In Secret Protection
A.L.G.O.R.A filters detected API keys, passwords, and authentication tokens (`core/personal_knowledge.py::is_sensitive_text`) so they are not written into long-term memory, diagnostic logs, RL experience buffers, or fine-tuning exports.

### 5. Your Control & Complete Data Deletion
- Clear chat history from **Home -> Conversation -> Clear**.
- Reset Neural RL XP/weights anytime via **Brain -> Reset RL**.
- Delete individual saved memories/RAG documents inside **Knowledge Hub**.
- Permanently wipe all local data by removing `%LOCALAPPDATA%\ALGORA\` (installed build) or `data/` and `.env` (source clone).

---

## Part 2 — Acceptable Use Policy (Use Policy)

By downloading, installing, compiling, or running A.L.G.O.R.A 2.0, you agree to use the software responsibly and lawfully:

### 1. Permitted Use
- Personal Windows productivity, voice/text desktop automation, app launching, file organization, reminders, math/calculations, offline RAG document search, Screen Vision assistance, local LLM workflows, and educational/research experimentation.
- Extending capabilities for personal or open-source workflows via drop-in plugins (`plugins/`) in compliance with the [MIT License](LICENSE).

### 2. Prohibited Use
You may **not** use A.L.G.O.R.A 2.0 or modified derivatives to:
- Access, control, monitor, record, or automate computers or accounts without the device owner's explicit authorization.
- Capture screens, keystrokes, or microphone audio covertly on another person's machine.
- Send spam, unsolicited bulk messages, automated harassment, or phishing via WhatsApp, email, browser tabs, or any external platform.
- Bypass provider authentication, rate limits, paywalls, or terms of service of third-party APIs and websites.
- Distribute malicious `plugins/*.py` scripts, backdoors, or deceptive installers disguised as official A.L.G.O.R.A releases.
- Engage in illegal activity, fraud, or actions intended to damage systems or data.

### 3. User Responsibility
- **Desktop Automation Risk:** Voice and rule automation directly interacts with your active Windows session (launching/closing apps, mouse scrolling, file organization, power timers). Always supervise automated multi-step macros and review any third-party `plugins/*.py` code before running it.
- **Third-Party APIs & Costs:** You are solely responsible for securing your own API keys, monitoring rate limits or billing quotas, and complying with each AI provider's Acceptable Use Policy.

### 4. Warranty Disclaimer & License
A.L.G.O.R.A 2.0 is provided open source under the [MIT License](LICENSE) **"AS IS"**, without warranty of any kind. See [LICENSE](LICENSE) for full legal terms and [SECURITY.md](SECURITY.md) for vulnerability disclosure instructions.
