# -*- coding: utf-8 -*-
"""
A.L.G.O.R.A 2.0 -- Open-Source Community Plugin Manager (Zero Emojis)
Auto-discovers drop-in *.py plugins under plugins/, supports live hot-reload,
enable/disable toggles, and per-plugin crash isolation.
"""

from __future__ import annotations

import importlib.util
import os
import shutil
import sys
from threading import Lock
from typing import Any

from config import BUNDLED_PLUGINS_DIR, USER_PLUGINS_DIR
from core.app_settings import get_setting, set_setting
from utils.logger import log

PLUGINS_DIR = USER_PLUGINS_DIR


def _default_info(plugin_id: str, mod: Any) -> dict[str, Any]:
    raw = getattr(mod, "PLUGIN_INFO", None)
    info = dict(raw) if isinstance(raw, dict) else {}
    triggers = info.get("triggers") or []
    if isinstance(triggers, str):
        triggers = [triggers]
    return {
        "id": str(info.get("id") or plugin_id).strip(),
        "name": str(info.get("name") or plugin_id.replace("_", " ").title()).strip(),
        "version": str(info.get("version") or "1.0.0").strip(),
        "author": str(info.get("author") or "Community").strip(),
        "description": str(info.get("description") or "").strip(),
        "triggers": [str(t).strip() for t in triggers if str(t).strip()],
    }


class PluginManager:
    """Thread-safe manager for drop-in Python plugins in plugins/."""

    def __init__(self, plugins_dir: str | None = None, persist_toggles: bool | None = None):
        self.plugins_dir = os.path.abspath(plugins_dir or PLUGINS_DIR)
        self._persist_toggles = (
            (os.path.normcase(self.plugins_dir) == os.path.normcase(os.path.abspath(PLUGINS_DIR)))
            if persist_toggles is None
            else bool(persist_toggles)
        )
        self._lock = Lock()
        self._plugins: dict[str, dict[str, Any]] = {}
        self._errors: dict[str, str] = {}
        self._local_disabled: set[str] = set()
        self.discover_and_load()

    def _disabled_set(self) -> set[str]:
        if self._persist_toggles:
            raw = get_setting("disabled_plugins", []) or []
            return {str(x).strip() for x in raw if str(x).strip()}
        return set(self._local_disabled)

    def _save_disabled_set(self, disabled: set[str]):
        if self._persist_toggles:
            set_setting("disabled_plugins", sorted(disabled))
        else:
            self._local_disabled = set(disabled)

    def _seed_bundled_plugins_if_needed(self):
        if os.path.normcase(self.plugins_dir) != os.path.normcase(os.path.abspath(PLUGINS_DIR)):
            return
        if os.path.normcase(os.path.abspath(USER_PLUGINS_DIR)) == os.path.normcase(os.path.abspath(BUNDLED_PLUGINS_DIR)):
            return
        if not os.path.isdir(BUNDLED_PLUGINS_DIR):
            return
        os.makedirs(self.plugins_dir, exist_ok=True)
        existing_py = [f for f in os.listdir(self.plugins_dir) if f.endswith(".py") and not f.startswith("_")]
        if existing_py:
            return
        for fname in os.listdir(BUNDLED_PLUGINS_DIR):
            if fname.endswith(".py") or fname == "README.md":
                src = os.path.join(BUNDLED_PLUGINS_DIR, fname)
                dst = os.path.join(self.plugins_dir, fname)
                if os.path.isfile(src) and not os.path.exists(dst):
                    try:
                        shutil.copy2(src, dst)
                    except Exception:
                        pass

    def discover_and_load(self, plugins_dir: str | None = None) -> list[dict[str, Any]]:
        """Scan plugins directory and safely load every valid *.py plugin module."""
        with self._lock:
            if plugins_dir is not None:
                self.plugins_dir = os.path.abspath(plugins_dir)
            self._seed_bundled_plugins_if_needed()
            self._plugins.clear()
            self._errors.clear()

            if not os.path.isdir(self.plugins_dir):
                try:
                    os.makedirs(self.plugins_dir, exist_ok=True)
                except Exception:
                    return []

            disabled = self._disabled_set()
            entries = sorted(
                f for f in os.listdir(self.plugins_dir)
                if f.endswith(".py") and not f.startswith("_") and f != "__init__.py"
            )
            for fname in entries:
                pid = os.path.splitext(fname)[0]
                fpath = os.path.join(self.plugins_dir, fname)
                mod_name = f"algora_plugin_{abs(hash(self.plugins_dir)) & 0xFFFF:04x}_{pid}"
                try:
                    sys.modules.pop(mod_name, None)
                    spec = importlib.util.spec_from_file_location(mod_name, fpath)
                    if spec is None or spec.loader is None:
                        raise ImportError(f"Could not create module spec for {fname}")
                    mod = importlib.util.module_from_spec(spec)
                    spec.loader.exec_module(mod)
                    handle_fn = getattr(mod, "handle", None)
                    if not callable(handle_fn):
                        raise AttributeError("Missing callable handle(text, lang, context)")
                    can_fn = getattr(mod, "can_handle", None)
                    info = _default_info(pid, mod)
                    real_id = info["id"]
                    self._plugins[real_id] = {
                        **info,
                        "module": mod,
                        "handle": handle_fn,
                        "can_handle": can_fn if callable(can_fn) else None,
                        "path": fpath,
                        "filename": fname,
                        "enabled": real_id not in disabled,
                        "error": "",
                    }
                except Exception as exc:
                    err_msg = f"{type(exc).__name__}: {exc}"
                    self._errors[fname] = err_msg
                    log(f"[plugins] Failed to load '{fname}': {err_msg}", "WARN")

            return self._snapshot_unlocked()

    def reload_plugins(self) -> list[dict[str, Any]]:
        """Reload all plugins from disk without restarting ALGORA."""
        return self.discover_and_load()

    def _snapshot_unlocked(self) -> list[dict[str, Any]]:
        disabled = self._disabled_set()
        out: list[dict[str, Any]] = []
        for pid, entry in self._plugins.items():
            out.append({
                "id": pid,
                "name": entry["name"],
                "version": entry["version"],
                "author": entry["author"],
                "description": entry["description"],
                "triggers": list(entry["triggers"]),
                "enabled": pid not in disabled,
                "path": entry["path"],
                "filename": entry["filename"],
                "error": entry["error"],
            })
        return out

    def list_plugins(self) -> list[dict[str, Any]]:
        """Return metadata dictionaries for all discovered plugins."""
        with self._lock:
            return self._snapshot_unlocked()

    def get_errors(self) -> dict[str, str]:
        """Return {filename: error_message} for any plugins that failed to load."""
        with self._lock:
            return dict(self._errors)

    def is_enabled(self, plugin_id: str) -> bool:
        with self._lock:
            return plugin_id not in self._disabled_set()

    def set_enabled(self, plugin_id: str, enabled: bool) -> bool:
        """Enable or disable a plugin by id."""
        with self._lock:
            if plugin_id not in self._plugins:
                return False
            disabled = self._disabled_set()
            if enabled:
                disabled.discard(plugin_id)
            else:
                disabled.add(plugin_id)
            self._save_disabled_set(disabled)
            self._plugins[plugin_id]["enabled"] = bool(enabled)
            return True

    @staticmethod
    def _matches_entry(entry: dict[str, Any], text: str) -> bool:
        can_fn = entry.get("can_handle")
        if callable(can_fn):
            try:
                return bool(can_fn(text))
            except Exception as exc:
                log(f"[plugins] can_handle error in '{entry['id']}': {exc}", "WARN")
                return False
        tl = (text or "").lower().strip()
        if not tl:
            return False
        for trig in entry.get("triggers") or ():
            if trig.lower() in tl:
                return True
        return False

    def try_handle(
        self,
        text: str,
        lang: str = "bn",
        context: dict[str, Any] | None = None,
    ) -> tuple[str, str] | None:
        """Attempt enabled plugins in order; return (plugin_id, reply) on match."""
        clean = (text or "").strip()
        if not clean:
            return None
        with self._lock:
            disabled = self._disabled_set()
            candidates = [
                entry for pid, entry in self._plugins.items()
                if pid not in disabled
            ]

        ctx = context if context is not None else {}
        for entry in candidates:
            if not self._matches_entry(entry, clean):
                continue
            try:
                res = entry["handle"](clean, lang=lang, context=ctx)
            except Exception as exc:
                log(f"[plugins] Runtime error in '{entry['id']}': {exc}", "WARN")
                continue
            if isinstance(res, str) and res.strip():
                return entry["id"], res.strip()
        return None


_mgr_lock = Lock()
_manager_singleton: PluginManager | None = None


def get_plugin_manager() -> PluginManager:
    """Return shared singleton PluginManager instance."""
    global _manager_singleton
    with _mgr_lock:
        if _manager_singleton is None:
            _manager_singleton = PluginManager()
        return _manager_singleton
