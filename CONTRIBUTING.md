# Contributing to A.L.G.O.R.A 2.0

Thank you for helping improve **A.L.G.O.R.A 2.0** (*Advanced Logic Guardian for Optimized Responsive Assistance*).

---

## Development Setup

```powershell
git clone https://github.com/naimurhamim/ALGORA-Advanced-Logic-Guardian-for-Optimized-Responsive-Assistance.git
cd ALGORA-Advanced-Logic-Guardian-for-Optimized-Responsive-Assistance
python -m venv venv2
.\venv2\Scripts\pip install -r requirements.txt
copy .env.example .env
.\venv2\Scripts\python.exe run_algora.py
```

---

## Running Tests

Every pull request must pass the full test suite before review:

```powershell
$env:QT_QPA_PLATFORM = "offscreen"
.\venv2\Scripts\python.exe -m unittest test_algora_suite.py
```

---

## Code & Privacy Standards

1. **Never commit secrets or user data:** Do not include `.env`, API keys, tokens, personal user paths, `data/*.db`, `data/*.npz`, `data/*.json`, or local logs in commits.
2. **Zero emojis in Python source:** Keep all `.py` files strictly free of Unicode emojis (`test_zero_emojis_in_ui_and_launcher` enforces this).
3. **Valid Qt Stylesheets (QSS):** Verify UI styling compiles cleanly (`test_zero_broken_qss_stylesheets_in_ui`).
4. **Respect secret redaction & safety guards:** Any new logging, memory storage, or dataset export path must use `core.personal_knowledge.is_sensitive_text()`, and destructive OS commands must retain explicit confirmation gates.
5. **Release privacy audit:** Keep all forbidden runtime paths intact inside `build_windows.ps1`.
6. **Follow the Acceptable Use & Security policies:** Read [PRIVACY_AND_USE_POLICY.md](PRIVACY_AND_USE_POLICY.md) and [SECURITY.md](SECURITY.md) before adding external network or desktop automation integrations.

---

## Adding Custom Plugins

See [`plugins/README.md`](plugins/README.md) for the drop-in plugin contract. Zero-API plugins should keep execution isolated, deterministic, and safe against malformed inputs.

---

## Pull Request Process

1. Fork the repository and create a focused feature/fix branch (`feat/...` or `fix/...`).
2. Add or update unit tests in `test_algora_suite.py` covering your changes.
3. Run the full suite under `QT_QPA_PLATFORM=offscreen` and confirm all tests pass.
4. Fill out the [Pull Request Template](.github/PULL_REQUEST_TEMPLATE.md).
