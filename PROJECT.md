# A.L.G.O.R.A 2.0 — Architecture & Developer Reference

**Advanced Logic Guardian for Optimized Responsive Assistance** — a privacy-first, bilingual (Bangla + Banglish + English) Windows desktop AI voice, Neural RL, and automation assistant built on a **Zero-API First** architecture.

---

## Core Architecture

```
+-------------------------------------------------------------------+
|             USER (Voice / Text / Alt+Space Quick Bar)             |
+---------------------------------+---------------------------------+
                                  v
+-------------------------------------------------------------------+
|                           run_algora.py                           |
|   Thread-safe queue, StreamingSpeaker, Echo Guard & HUD sync      |
+---------------------------------+---------------------------------+
                                  v
+-------------------------------------------------------------------+
|                   PyQt6 Command Deck (ui/)                        |
|  9 Views (ui/views/) + Hex HUD + Tray + Alt+Space Quick Bar       |
|  + 3D Hologram Sphere + Setup Wizard + F1 Guidebook & '?' Badges  |
+---------------------------------+---------------------------------+
                                  v
+-------------------------------------------------------------------+
|                       Brain (core/brain.py)                       |
|  1. Bilingual STT phonetic/typo fixer (speech_corrector/rule_eng) |
|  2. 15s destructive power confirmation guard                      |
|  3. 16 built-in presets & user macros (core/presets.py)   [0 LLM] |
|  4. Drop-in community plugins (core/plugin_manager.py)    [0 LLM] |
|  5. Bookmarks, contextual follow-ups & direct close       [0 LLM] |
|  6. Local Neural RL Student (core/rl_brain.py — NumPy MLP/Bandit) |
|  7. Rule-based linked multi-step plans (rule_engine.py)   [0 LLM] |
|  8. 245 NLU intent patterns (utils/nlp.py)                [0 LLM] |
|  9. Slim Agent fallback (core/agent/) — 56 tools + 7d SQLite cache|
| 10. Local RAG match check -> Wikipedia/DuckDuckGo factual Q&A     |
| 11. 15-engine 3-level failover LLMRouter / Local Ollama GPU       |
+-------------------------------------------------------------------+
```

---

## File Structure

### Root Level

| File | Purpose |
|------|---------|
| `run_algora.py` | **Main launcher.** Wires PyQt6 UI, `Brain`, `StreamingSpeaker`, echo guard, RL growth sync, and step logs. |
| `main.py` | Legacy voice-only CLI loop with interrupt listener. |
| `config.py` | Loads `.env` settings and resolves bundle vs writable `%LOCALAPPDATA%\ALGORA` / `data/` paths. |
| `install.bat` | 1-click Windows developer installer (Python 3.12 check/winget, `venv2`, dependencies, `.env`, optional Ollama, Desktop shortcut). |
| `run.bat` | Quick Windows launcher menu (UI / Voice Only / Text Test). |
| `build_windows.ps1` | Standalone PyInstaller packager + strict privacy audit + Portable ZIP + Inno Setup `.exe` compiler. |
| `algora.spec` | PyInstaller build specification (`--onedir --windowed`). |
| `.env.example` | Clean environment variable template (`.env` stores DPAPI-encrypted keys and is gitignored). |
| `requirements.txt` | Python dependency manifest. |
| `test_algora_suite.py` | Automated 109-test suite covering headless UI, Guidebook/tooltips, Neural RL, bilingual STT, router failover, RAG, plugins, diagnostics, and release privacy guards. |
| `README.md` | Project overview, install options, shortcuts, and quickstart commands. |
| `PROJECT.md` | Architecture and module reference. |
| `SECURITY.md` | DPAPI vault model, secret redaction, plugin trust model, checksum verification, and vulnerability disclosure. |
| `PRIVACY_AND_USE_POLICY.md` | Local-first privacy inventory and Acceptable Use Policy. |
| `CONTRIBUTING.md` | Contribution rules, test execution, and plugin guidelines. |
| `CODE_OF_CONDUCT.md` | Community conduct standards. |

### `core/` — Brain, Neural RL, Routing, Local AI & Knowledge

| File | Purpose |
|------|---------|
| `core/brain.py` | **Central orchestrator.** Coordinates presets, plugins, bookmarks, contextual follow-ups, RL Student routing, rule plans, NLU intents, slim agent, RAG/Web Q&A, and LLM chat fallback. |
| `core/rl_brain.py` | **Local Teacher-Student Neural RL Engine.** SQLite experience replay, NumPy MLP policy + Sleep Training (`0 GPU VRAM`), Contextual Bandit (`choose_bandit_arm`), XP/Stages (`Infant` -> `Autonomous`), and `Good`/`Wrong`/`teach` signals. |
| `core/speech_corrector.py` | Bilingual ASR phonetic/context spell correction preserving critical control tokens (scroll, volume, mute, RL, etc.). |
| `core/rule_engine.py` | Regex fact extractor and multi-clause Bangla/Banglish/English workflow planner. |
| `core/llm_router.py` | **3-level auto-failover router** across 15 engines (`groq`, `gemini`, `xai`, `cerebras`, `openrouter`, `mistral`, `deepseek`, `nvidia`, `cloudflare`, `cohere`, `openai`, `claude`, `custom`, `ollama`, `local`) with comma-separated backup keys, cooldown circuit breaker, OpenRouter `:free` discovery, Vision routing, and telemetry. |
| `core/llm.py` | Facade over `LLMRouter` with adaptive hardware-aware history budget, 30-min decay, system-ack filtering, stream chunk sanitization, and `Sir`/`Madam` honorific enforcement. |
| `core/ollama_manager.py` | Headless Ollama lifecycle manager, VRAM-safe defaults, 1-click VRAM unload, Fast vs Deep reasoning detector, and `<think>` stream filter. |
| `core/local_llm.py` | Offline GGUF model loader and HuggingFace downloader via `llama-cpp-python`. |
| `core/personal_knowledge.py` | Offline SQLite FTS5 + NumPy char-3gram cosine + RapidFuzz hybrid local RAG (`.pdf`, `.docx`, `.txt`, `.md`, code) and structured memory store with `is_sensitive_text()` secret filtering. |
| `core/self_learner.py` | Passive style, active-hour, correction-rule, and personal-fact profiler (`persona_profile.json`). |
| `core/dataset_exporter.py` | Privacy-filtered ChatML JSONL exporter, Free Colab Unsloth QLoRA notebook generator, `Modelfile.algora` builder, and GGUF -> Ollama importer. |
| `core/presets.py` | 16 built-in Zero-Token desktop routines (`Coding Mode`, `Study Mode`, `Morning Brief`, etc.) plus custom user macros. |
| `core/plugin_manager.py` | Hot-reloadable drop-in `plugins/*.py` discovery, enable/disable persistence, and crash isolation. |
| `core/command_diagnostics.py` | Flight recorder (`data/command_diagnostics.jsonl`) logging missed, user-flagged, and echo-dropped turns without secrets. |
| `core/app_settings.py` | Thread-safe atomic settings persistence (`data/app_settings.json`) and Sir/Madam honorific helpers. |
| `core/env_manager.py` | DPAPI-encrypted Windows `.env` key vault manager supporting comma-separated API keys. |
| `core/long_memory.py` | JSON long-term profile store synced non-destructively into SQLite memory bank. |
| `core/memory.py` | Timestamped rolling conversation history (`data/memory.json`). |
| `core/learner.py` | Command frequency, session, and hourly usage statistics (`data/learning.json`, `data/history.json`). |
| `core/translator.py` | Bangla <-> English translator with persistent SQLite translation cache (`data/translation_cache.db`). |

### `core/agent/` — Multi-Step Agent

| File | Purpose |
|------|---------|
| `core/agent/__init__.py` | Re-exports `AgentExecutor`, `TOOLS`, and `call_tool`. |
| `core/agent/tools.py` | **56-tool registry** with category-based dynamic tool pruning (`select_tools_for_goal`) and window minimization safety. |
| `core/agent/planner.py` | Compact JSON task planner with 7-day SQLite plan cache (`data/plan_cache.db`) and replanning support. |
| `core/agent/executor.py` | Sequential plan runner with step retries, replanning, safety confirmation propagation, and zero-extra-call summarization. |

### `plugins/` — Drop-In Community Extensions

| File | Purpose |
|------|---------|
| `plugins/README.md` | Minimal plugin template and `context` API guide. |
| `plugins/morning_briefing.py` | Zero-API daily briefing combining time, weather, and pending due tasks. |
| `plugins/pomodoro_focus.py` | Zero-API Pomodoro countdown timer (default 25 min or custom Bangla/English duration). |

### `tools/` — Action Implementations

| File | Purpose |
|------|---------|
| `tools/system_control.py` | App launching/closing, Bangla clipboard typing, hotkeys, screenshots, scroll, volume, brightness, CPU/RAM/battery/IP telemetry, and power controls. |
| `tools/browser.py` | Named sites, personal `MY_GITHUB`/`MY_WEBSITE` shortcuts, URL navigation, Google/YouTube/Wikipedia/Maps search, YouTube playlist autoplay, smooth continuous scroll, tab switching, and media controls. |
| `tools/window_manager.py` | Window lookup, focus, wait-for-window, minimize/maximize, and ALGORA minimize-before-automation helpers. |
| `tools/screen_reader.py` | Local Tesseract OCR + RapidFuzz screen click and Vision LLM screen analysis (Ollama Vision + cloud failover) with coordinate rescaling. |
| `tools/productivity.py` | Thread-safe notes and due-date todos (`data/notes.json`) with Bangla/Banglish date-time parser and background `TimerManager`. |
| `tools/calculator.py` | Bangla/English math and unit converter powered by `simpleeval`. |
| `tools/file_manager.py` | Desktop file organizer by extension with undo/restore (`data/file_log.json`). |
| `tools/news.py` | NewsAPI primary fetcher with RSS fallback (`bangladesh`, `tech`, `world`, `sports`). |
| `tools/notifier.py` | Background unread message monitor for messaging app windows. |
| `tools/web_qa.py` | Zero-API live weather lookup and Wikipedia / DuckDuckGo factual Q&A. |

### `ui/` — PyQt6 Interface, Modular Views & Help System

| File | Purpose |
|------|---------|
| `ui/algora_app.py` | Main `AlgoraWindow` command center shell, system tray, sidebar, topbar, command dock, mic loop, echo guard, barge-in, `F1` Guidebook launcher, and thread-safe Qt signals. |
| `ui/guidebook_dialog.py` | Midnight-Navy `?` hover help badges (`make_help_badge`), contextual `book-open` icon buttons (`make_guidebook_btn`), and interactive 6-section English `GuidebookDialog`. |
| `ui/views/` | 9 modular page mixins: `home_view.py`, `voice_view.py`, `tasks_view.py`, `tools_view.py`, `system_view.py`, `knowledge_view.py`, `brain_view.py`, `settings_view.py`, `about_view.py`. |
| `ui/hex_hud.py` | Animated hexagonal reactor HUD widget (`AlgoraReactorHUD`). |
| `ui/ambient_wave_overlay.py` | Transparent, click-through bottom-right 3D holographic desktop sphere overlay synced to voice amplitude. |
| `ui/quick_command_bar.py` | Floating Spotlight-style quick command bar with Win32 global hotkey (`Alt+Space` / `Ctrl+Shift+Space`). |
| `ui/setup_wizard.py` | Hardware-aware first-run and reconfiguration dialog scanning RAM, NVIDIA VRAM, and Ollama. |
| `ui/dashboard_widgets.py` | Glass cards, mini donut gauges, sparklines, equalizer bars, brain glow, and telemetry worker. |
| `ui/icons.py` | Vector SVG icon renderer (`help-circle`, `book-open`, etc.) and brand logo/crest pixmap helpers. |
| `ui/qt_theme.py` | Midnight-Navy & Electric-Cyan palette, `TOOLTIP_CSS`, and Bangla font configuration. |

### `voice/`, `voice_engine/`, `utils/`, `assets/`, `data/`

- `voice/stt.py`: PyAudio real-time RMS telemetry, adaptive ambient floor, bilingual `bn-BD` + `en-US`/`en-IN` N-best phonetic disambiguation, optional Groq Whisper, and barge-in listener.
- `voice/tts.py`: Thread-safe Microsoft Edge Neural TTS with `302+` catalog voices (`voice_engine/voices.txt`), separate English/Bangla slots, MP3 cache (`data/tts_cache/`), speech-level callback, and Google/pyttsx3 fallbacks.
- `voice/interrupt_listener.py`: Background interrupt listener for legacy CLI mode.
- `utils/nlp.py`: **245 `INTENT_MAP` patterns** across Bangla, Banglish, and English with word-boundary checks, target extraction, and interrupt-prefix stripping.
- `utils/logger.py`: Console + `data/logs.txt` secret-redacting logger.
- `assets/`: Application logo, crest, transparent marks, and `.ico` icon.
- `data/`: Local runtime storage (`rl_brain.db`, `rl_policy.npz`, `algora_knowledge.db`, `app_settings.json`, `command_diagnostics.jsonl`, `notes.json`, `persona_profile.json`, `plan_cache.db`, `token_stats.json`, `translation_cache.db`, `finetune/`, `tts_cache/`) — gitignored for privacy.

---

## Configuration (`.env`)

Matches `.env.example`:

```env
# User Profile & Personal Links
USER_GENDER=male            # male (Sir/স্যার) | female (Madam/ম্যাডাম)
USER_NAME=
BOT_NAME=Algora
DEFAULT_CITY=Dhaka
MY_GITHUB=
MY_WEBSITE=

# AI Engine & Local GPU (Ollama)
LLM_PROVIDER=auto           # auto | ollama | off | groq | gemini | openrouter | openai | claude ...
OLLAMA_MODEL=qwen3:4b-instruct-2507-q4_K_M
OLLAMA_MODELS=
LOCAL_LLM_GPU_LAYERS=0

# Cloud LLM API Keys (comma-separated backup keys supported)
GEMINI_API_KEY=
GROQ_API_KEY=
XAI_API_KEY=
CEREBRAS_API_KEY=
OPENROUTER_API_KEY=
MISTRAL_API_KEY=
DEEPSEEK_API_KEY=
NVIDIA_API_KEY=
CLOUDFLARE_API_KEY=
CLOUDFLARE_ACCOUNT_ID=
COHERE_API_KEY=
TOGETHER_API_KEY=
OPENAI_API_KEY=
CLAUDE_API_KEY=
CUSTOM_LLM_BASE_URL=
CUSTOM_LLM_API_KEY=

# Voice & Browser
STT_LANGUAGE=auto
STT_PHRASE_LIMIT=25
TTS_ENGINE=edge
TTS_VOICE=en-US-AnaNeural
TTS_RATE=160
TTS_VOLUME=1.0
BROWSER_PATH=
CHROME_PROFILE=Default
SCREENSHOT_DIR=
NEWS_API_KEY=
```

---

## Running & Testing

```powershell
# Run main desktop app
.\venv2\Scripts\python.exe run_algora.py

# Run full 109-test suite (headless Qt)
$env:QT_QPA_PLATFORM = "offscreen"
.\venv2\Scripts\python.exe -m unittest test_algora_suite.py
```

---

## Contributor & Agent Guardrails

1. **Active launcher** is `run_algora.py` (`main.py` is legacy voice-only CLI).
2. **Active UI** is `ui/algora_app.py` composed from 9 view mixins in `ui/views/`, `ui/guidebook_dialog.py`, `ui/hex_hud.py`, `ui/ambient_wave_overlay.py`, `ui/quick_command_bar.py`, and `ui/setup_wizard.py`. Keep zero Unicode emojis across UI, core, tools, voice, plugins, and `run_algora.py` (`test_zero_emojis_in_ui_and_launcher` enforces this), and zero broken QSS (`test_zero_broken_qss_stylesheets_in_ui`).
3. **Brain routing** is in `core/brain.py`: presets, plugins, bookmarks, contextual follow-ups, RL Student policy (`core/rl_brain.py`), `rule_engine.try_rule_plan()`, and 245 NLU intent entries run before the LLM Agent or chat fallback.
4. **Honorifics & privacy:** Use `core.app_settings.get_honorific()` (`Sir`/`স্যার` or `Madam`/`ম্যাডাম`), and route all persisted memories/logs/exports through `core.personal_knowledge.is_sensitive_text()`.
5. **Release privacy audit:** Never remove entries from `$forbiddenRelPaths` in `build_windows.ps1`.
