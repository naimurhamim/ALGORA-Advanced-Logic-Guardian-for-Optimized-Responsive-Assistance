## Summary
Describe what this PR changes and why.

## Type of Change
- [ ] Bug fix
- [ ] New feature / command / plugin
- [ ] UI / accessibility / documentation improvement
- [ ] Security or privacy hardening

## Verification Checklist
- [ ] Ran `$env:QT_QPA_PLATFORM='offscreen'; .\venv2\Scripts\python.exe -m unittest test_algora_suite.py` and verified all tests pass
- [ ] Verified `test_zero_emojis_in_ui_and_launcher` and `test_zero_broken_qss_stylesheets_in_ui` pass
- [ ] Confirmed zero `.env`, API keys, tokens, `data/*`, or personal user paths are included in the diff
- [ ] Confirmed destructive system actions preserve confirmation prompts
