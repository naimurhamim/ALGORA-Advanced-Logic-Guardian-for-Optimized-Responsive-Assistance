# A.L.G.O.R.A 2.0 Community Plugins

Drop any `.py` file into this `plugins/` folder to add custom **Zero-API voice & text commands** without touching core code.

## Minimal 15-Line Plugin Template

Save as `plugins/hello_plugin.py`:

```python
PLUGIN_INFO = {
    "name": "Hello Plugin",
    "version": "1.0.0",
    "author": "Your Name",
    "description": "Replies cleanly when greeted.",
    "triggers": ["hello plugin", "হ্যালো প্লাগইন"],
}


def handle(text: str, lang: str = "bn", context: dict | None = None) -> str:
    if lang == "en":
        return "Hello from your custom A.L.G.O.R.A plugin!"
    return "আপনার কাস্টম প্লাগইন থেকে শুভেচ্ছা, স্যার!"
```

## Available `context` Keys
- `context["timers"]`: `TimerManager` (`set_timer(seconds, label)`)
- `context["memory"]`: `Memory` instance
- `context["brain"]`: Active `Brain` orchestrator (`browser`, `system`, `files`)

## Optional Advanced Matching
Define `can_handle(text: str) -> bool` if you need custom regex logic instead of simple substring matching on `PLUGIN_INFO["triggers"]`.

## Hot Reload & Management
- Voice / Chat: say **"list plugins"** or **"reload plugins"** (Bangla: `"প্লাগইন দেখাও"` / `"প্লাগইন রিলোড"`)
- Desktop UI: open **Smart Tools -> Community Plugins (`plugins/`)** to toggle plugins `[ON]`/`[OFF]` or reload instantly without restarting A.L.G.O.R.A.
