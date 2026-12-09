# A.L.G.O.R.A 2.0

**Advanced Logic Guardian for Optimized Responsive Assistance** — a privacy-first, bilingual (Bangla + Banglish + English) desktop AI voice, Neural RL, and automation assistant for Windows.

![License: MIT](https://img.shields.io/badge/License-MIT-00D4FF.svg)
![Platform: Windows 10/11](https://img.shields.io/badge/Platform-Windows%2010%2F11-2E8BFF.svg)
![Python: 3.12](https://img.shields.io/badge/Python-3.12-22E58B.svg)
![Tests: 109 Passing](https://img.shields.io/badge/Tests-109%20Passing-22E58B.svg)

**Created & Developed by:** MD Naimur Rashid

---

## Core Architecture (Zero-API First + Local Neural RL)

A.L.G.O.R.A resolves everyday desktop actions locally at zero token cost, adapts to your personal Bangla/Banglish/English phrasing via an on-device CPU Neural RL Brain, and seamlessly routes complex reasoning across local Ollama GPU models or your connected cloud APIs.

---

## Key Features

- **Zero-API Local Core (245 NLU Entries & 16 Built-In Presets):** Launches apps/websites, manages volume/brightness/windows, runs continuous smooth scrolling (`"scroll down slowly"` -> `"stop scrolling"`), manages due-date tasks & timers, evaluates math/units, fetches weather/Wikipedia/news, and executes linked multi-step workflows (`then` / `তারপর`) with 0 LLM cost.
- **Neural RL Brain (Teacher-Student Local Learning):** Tiny CPU-only NumPy MLP + Contextual Bandit (`Infant` -> `Toddler` -> `Explorer` -> `Autonomous`) learns from your corrections (`Good` / `Wrong`), Quick Teach custom phrases, `"teach: <phrase> equals <command>"`, and Sleep Training at 0 GPU VRAM.
- **15-Engine AI Router & Windows DPAPI Vault:** Supports **Smart Quick-Add** auto-detection for 13 cloud/custom providers (`Groq`, `Google Gemini`, `xAI Grok`, `OpenRouter`, `Cerebras`, `Mistral`, `DeepSeek`, `NVIDIA NIM`, `Cloudflare`, `Cohere`, `OpenAI`, `Claude`, Custom OpenAI) plus offline **Ollama GPU** and local GGUF (`llama-cpp-python`), with automatic comma-separated key failover and Strict Provider Lock.
- **Adaptive History & Zero-Token-Waste Prompting:** Hardware-aware history budgets, 30-minute time decay, and system-acknowledgement filtering minimize wasted context tokens on both small local LLMs and free cloud tiers.
- **Bilingual Auto Voice & Noisy STT Correction:** Parallel `bn-BD` + `en-US`/`en-IN` recognition with phonetic Bangla/English disambiguation, real-time Voice Barge-In interrupt, `302+` Edge Neural TTS voices (`en-US-AnaNeural` & `bn-IN-TanishaaNeural`), and 2-line karaoke subtitles.
- **Minimalist Companion UI & Built-In User Guidebook (`F1`):** 9 organized Midnight-Navy Glass views, Compact Mini-Mode (`Ctrl+M`), collapsible Sidebar (`Ctrl+B`), Quick Command Palette (`Ctrl+K`), System Tray + `Alt+Space` floating bar, 3D Hologram Sphere overlay, inline `?` help badges, and an interactive English User Guidebook.
- **Multimodal Screen Vision (`Screen`):** Captures your active window and analyzes code, errors, or UI with Ollama Vision (`qwen2.5vl` / `llava`), cloud Vision failover, or local Tesseract OCR.
- **Local Offline RAG & Personal Model Studio:** Indexes `.pdf`, `.docx`, `.txt`, `.md`, and code files locally with SQLite FTS5 + vector matching, builds a local `algora-personal` Ollama persona, and exports privacy-filtered QLoRA Colab datasets.
- **Drop-In `plugins/` Extensions:** Add custom Zero-API `.py` commands inside [`plugins/`](plugins/README.md) with live reload and `[ON]`/`[OFF]` toggles.

---

## Installation

### Option 1: 1-Click Windows Setup (`.exe`) — No Python Required

1. Download **`ALGORA-2.0-Windows-Setup.exe`** (or **`ALGORA-2.0-Windows-Portable.zip`**) from the **GitHub Releases** page.
2. *(Optional)* Verify the download hash against **`SHA256SUMS.txt`** (see [SECURITY.md](SECURITY.md) for Windows SmartScreen & SHA-256 verification steps).
3. Double-click **`ALGORA-2.0-Windows-Setup.exe`** (`Next -> Install -> Finish`).
   - All personal configuration, encrypted keys, RL weights, memories, and RAG indexes stay private inside `%LOCALAPPDATA%\ALGORA`.
4. Complete the **First-Run Setup Wizard** or press **`F1`** anytime for step-by-step setup guides.

### Option 2: Developer / Source Install & Local EXE Build

```powershell
git clone https://github.com/naimurhamim/ALGORA-Advanced-Logic-Guardian-for-Optimized-Responsive-Assistance.git
cd ALGORA-Advanced-Logic-Guardian-for-Optimized-Responsive-Assistance
.\install.bat
```

Or set up manually:

```powershell
python -m venv venv2
.\venv2\Scripts\pip install -r requirements.txt
copy .env.example .env
.\venv2\Scripts\python.exe run_algora.py
```

To build a clean standalone Windows bundle and Setup `.exe` locally:

```powershell
.\build_windows.ps1
```

---

## Keyboard Shortcuts

| Shortcut | Action |
|---|---|
| `F1` | Open Interactive English User Guidebook |
| `Ctrl+K` | Open Quick Command Palette |
| `Ctrl+M` | Toggle Compact Mini-Mode |
| `Ctrl+B` | Cycle Sidebar (Full / Icon Rail / Hidden) |
| `F4` | Mute / Unmute Microphone |
| `Esc` | Interrupt Speech & Stop Active Scrolling |
| `F11` | Toggle Fullscreen |
| `Alt+Space` | Toggle Floating Quick Command Bar (System Tray) |
| `Ctrl+Q` | Quit A.L.G.O.R.A |

---

## Quick Voice & Text Commands

- **Identity & Guide:** `"who created you"`, `"what is your full form"`, `"what is the brain status"`
- **Neural RL Teach:** `"teach: start coding equals coding mode"`, or rate any reply with **Good** / **Wrong**
- **Apps, Media & Scroll:** `"open vscode"`, `"youtube lofi playlist"`, `"scroll down slowly"`, `"stop scrolling"`
- **Screen Vision:** `"look at my screen"`, `"আমার স্ক্রিন দেখে হেল্প করো"`
- **Tasks & Timers:** `"আজ রাত ৮টায় পড়াশোনা করতে হবে টাস্ক রাখো"`, `"set a 10 minute timer"`, `"pomodoro 25"`
- **System & GPU:** `"volume 40%"`, `"brightness 70%"`, `"screenshot"`, `"organize desktop"`, `"free gpu"`
- **Plugins & Routines:** `"coding mode"`, `"morning briefing"`, `"list plugins"`, `"reload plugins"`

---

## Running Tests

```powershell
$env:QT_QPA_PLATFORM = "offscreen"
.\venv2\Scripts\python.exe -m unittest test_algora_suite.py
```

---

## Documentation, Security & Policies

- [Privacy Policy & Acceptable Use Policy](PRIVACY_AND_USE_POLICY.md)
- [Security Policy](SECURITY.md)
- [Architecture & Developer Reference](PROJECT.md)
- [Contributing Guidelines](CONTRIBUTING.md)
- [Code of Conduct](CODE_OF_CONDUCT.md)
- [Plugin Developer Guide](plugins/README.md)

---

## License

Released under the [MIT License](LICENSE). Copyright (c) 2026 MD Naimur Rashid.
