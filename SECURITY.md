# Security Policy

**Project:** A.L.G.O.R.A 2.0 (Advanced Logic Guardian for Optimized Responsive Assistance)  
**Author & Maintainer:** MD Naimur Rashid

---

## Supported Versions

| Version | Supported | Security Updates |
|---------|-----------|------------------|
| `2.0.x` | Yes | Active |
| `< 2.0` | No | Upgrade to `2.0.x` |

---

## Security & Privacy Architecture

### 1. Windows DPAPI Secret Encryption
- Cloud API keys entered via Setup Wizard or **Brain -> Smart Quick-Add** are encrypted per Windows user via `win32crypt.CryptProtectData` (**Windows DPAPI `CurrentUser` vault**) in `core/env_manager.py`.
- `.env`, `.env.*` (except `.env.example`), `*.pem`, `*.key`, and all runtime `data/` files are strictly ignored by `.gitignore`.

### 2. Local-First & Zero-Telemetry Design
- **Zero telemetry:** A.L.G.O.R.A sends no analytics, crash beacons, usage metrics, voice logs, or local indexes to the developer or any third-party tracking server.
- **User-local storage:** Installed Windows builds (`ALGORA.exe`) write user configuration and databases exclusively to `%LOCALAPPDATA%\ALGORA`; source runs use the local `data/` directory.
- **Local GPU loopback:** Ollama local inference communicates solely with `http://127.0.0.1:11434`.

### 3. Secret Redaction & RL Dataset Isolation
- Sensitive tokens and credentials matching common API formats (`gsk_`, `AIza`, `AQ.`, `sk-or-v1-`, `sk-proj-`, `sk-ant-`, `xai-`, `nvapi-`, `csk-`, passwords, bearer tokens) are automatically filtered or masked by `core/personal_knowledge.py::is_sensitive_text()` across:
  - Runtime logs (`data/logs.txt`)
  - Long-term personal memory (`algora_knowledge.db`)
  - Neural RL experience database (`data/rl_brain.db`)
  - Command diagnostics (`data/command_diagnostics.jsonl`)
  - Fine-tuning dataset exports (`core/dataset_exporter.py`)
- Multi-layer secret guards help ensure sensitive keys are never persisted to plaintext training files or RL replay buffers.

### 4. Release Bundle Privacy Audit (`build_windows.ps1`)
- The Windows packaging script runs an automated security audit on `dist\ALGORA` before creating ZIP/Setup archives, failing the build if any private runtime artifact appears in `dist\ALGORA` (`.env`, `data\rl_brain.db`, `data\rl_policy.npz`, `data\app_settings.json`, `data\persona_profile.json`, `data\notes.json`, `data\history.json`, `data\long_term.json`, `data\algora_knowledge.db`, `data\command_diagnostics.jsonl`, `data\auth.json`, or `_internal\` equivalents).

### 5. Destructive Command Confirmation & Rollback Guards
- High-impact system operations (`shutdown`, `restart`, `scheduled_shutdown`, `empty_recycle_bin`) enforce an explicit **15-second confirmation gate** before execution.
- STT typo correction (`core/speech_corrector.py`) and Neural RL prediction explicitly avoid auto-mapping ambiguous inputs to destructive actions.

---

## Plugins Trust Model

Community drop-in plugins placed inside `plugins/*.py` execute local Python code inside the A.L.G.O.R.A process with the same Windows user privileges as the application.

- **Only add or enable `.py` plugins from trusted sources**, and review plugin source code before placing files into `plugins/`.
- Unused or untrusted plugins can be disabled immediately in **Smart Tools -> Community Plugins**.

---

## Verifying Official Windows Releases

Community open-source installers may trigger a **Windows Defender SmartScreen** warning on first launch until build reputation builds or an Authenticode certificate is attached.

Always download releases strictly from the official **GitHub Releases** page and verify the file hash against `SHA256SUMS.txt`:

```powershell
Get-FileHash .\ALGORA-2.0-Windows-Setup.exe -Algorithm SHA256
Get-FileHash .\ALGORA-2.0-Windows-Portable.zip -Algorithm SHA256
```

Confirm the printed lowercase SHA-256 hex digest matches `SHA256SUMS.txt` byte-for-byte before executing.

---

## Reporting a Vulnerability

If you discover a security vulnerability (path traversal, secret exposure, arbitrary code execution outside intended plugin boundaries, or dependency issue):

1. **Do not** disclose the exploit publicly in an issue before remediation.
2. Open a **Private Security Advisory** on the repository's **Security** tab (`Report a vulnerability`), or contact the maintainer (**MD Naimur Rashid**) directly with steps to reproduce and impact details.
3. Expect an acknowledgement within **72 hours** and coordinated fix + release advisory once verified.
