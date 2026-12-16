# -*- coding: utf-8 -*-
"""
Algora 2.0 — Unified 3-Level Auto-Failover LLM Router
Features:
- Persistent httpx.Client (HTTP connection pooling)
- Multi-provider registry (Groq, Gemini, Cerebras, OpenRouter, Mistral, NVIDIA NIM,
  Cloudflare Workers AI, Cohere, OpenAI, Claude, Ollama raw HTTP, Local llama.cpp)
- Comma-separated backup keys support (KEY1, KEY2)
- Level 1: Key + Model failover within a provider
- Level 2: Cross-provider failover with Circuit Breaker cooldowns
- Level 3: Zero-LLM ("off") & Local GGUF fallback
- Dynamic OpenRouter :free model discovery (cached 6h)
- Thread-safe token & call accounting (data/token_stats.json)
"""

from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import os
from pathlib import Path
import re
from threading import Lock
import time
from typing import Any

import httpx

from config import DATA_DIR, OLLAMA_MODEL
from core.app_settings import get_setting, set_setting
from core.env_manager import get_env, get_env_list, mask_secret, update_env
from utils.logger import log

TOKEN_STATS_FILE = os.path.join(DATA_DIR, "token_stats.json")


def _extract_openai_message_text(data: dict[str, Any]) -> str:
    """Safely extract text content from an OpenAI-compatible JSON payload."""
    from core.ollama_manager import strip_thinking_tags

    msg = ((data.get("choices") or [{}])[0] or {}).get("message") or {}
    content = msg.get("content")
    if isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, dict) and item.get("text"):
                parts.append(str(item["text"]))
            elif isinstance(item, str):
                parts.append(item)
        raw = "\n".join(parts)
    else:
        raw = str(content) if content is not None else ""
    return strip_thinking_tags(raw).strip()

DEFAULT_AUTO_ORDER = [
    "groq",
    "gemini",
    "xai",
    "cerebras",
    "openrouter",
    "mistral",
    "deepseek",
    "nvidia",
    "cloudflare",
    "cohere",
    "openai",
    "claude",
    "custom",
    "ollama",
    "local",
]

_DEFAULT_PROVIDER_LATENCY_MS: dict[str, float] = {
    "groq": 500.0,
    "cerebras": 550.0,
    "gemini": 900.0,
    "xai": 1100.0,
    "openrouter": 1400.0,
    "mistral": 1500.0,
    "deepseek": 1600.0,
    "nvidia": 1700.0,
    "cloudflare": 1800.0,
    "cohere": 1900.0,
    "openai": 2000.0,
    "claude": 2100.0,
    "custom": 2200.0,
}

_NON_CHAT_MODEL_TOKENS = (
    "whisper", "tts", "embed", "embedding", "moderation", "guard", "shield",
    "dall-e", "imagen", "veo", "aqa", "babbage", "davinci", "realtime",
    "audio", "transcribe", "rerank", "playai", "orpheus", "flux",
    "stable-diffusion", "safeguard", "distil-whisper",
    "robotics", "computer-use", "native-audio", "lyria", "deep-research",
    "imagine", "video", "voice", "-image", "nano-banana",
    "antigravity-preview", "customtools",
)


def parse_api_keys(raw_keys: str | list[str] | None) -> list[str]:
    """Parse API key strings split by commas, semicolons, or newlines into unique cleaned keys."""
    if raw_keys is None:
        return []
    parts = re.split(r"[\n,;]+", raw_keys) if isinstance(raw_keys, str) else list(raw_keys)
    keys: list[str] = []
    seen: set[str] = set()
    for part in parts:
        cleaned = str(part or "").strip().strip("\"'")
        if cleaned and cleaned not in seen:
            seen.add(cleaned)
            keys.append(cleaned)
    return keys


def detect_provider_by_prefix(api_key: str) -> tuple[list[str], bool]:
    """Identify candidate provider(s) from API key prefix (`is_confident_single` flag)."""
    k = (api_key or "").strip().strip("\"'")
    if k.startswith("gsk_"):
        return ["groq"], True
    if k.startswith(("AIza", "AQ.")):
        return ["gemini"], True
    if k.startswith("xai-"):
        return ["xai"], True
    if k.startswith("sk-or-"):
        return ["openrouter"], True
    if k.startswith("sk-ant-"):
        return ["claude"], True
    if k.startswith("nvapi-"):
        return ["nvidia"], True
    if k.startswith("csk-"):
        return ["cerebras"], True
    if k.startswith(("sk-proj-", "sk-svcacct-")):
        return ["openai"], True
    if k.startswith("sk-"):
        return ["openai", "deepseek"], False
    return ["mistral", "cohere"], False

PROVIDERS: dict[str, dict[str, Any]] = {
    "groq": {
        "type": "openai",
        "url": "https://api.groq.com/openai/v1/chat/completions",
        "models_url": "https://api.groq.com/openai/v1/models",
        "key_env": "GROQ_API_KEY",
        "models_env": "GROQ_MODELS",
        "default_models": [
            "openai/gpt-oss-20b",
            "llama-3.3-70b-versatile",
            "llama-3.1-8b-instant",
            "qwen/qwen3-32b",
        ],
        "vision_models": ["meta-llama/llama-4-scout-17b-16e-instruct"],
        "help_url": "console.groq.com/keys",
        "is_local": False,
    },
    "gemini": {
        "type": "gemini",
        "url": "https://generativelanguage.googleapis.com/v1beta/models",
        "models_url": "https://generativelanguage.googleapis.com/v1beta/models",
        "key_env": "GEMINI_API_KEY",
        "models_env": "GEMINI_MODELS",
        "default_models": [
            "gemini-3.5-flash-lite",
            "gemini-3.5-flash",
            "gemini-3.8-flash",
            "gemini-4-hydrogen",
            "gemini-flash-lite-latest",
            "gemini-flash-latest",
        ],
        "vision_models": [
            "gemini-3.5-flash-lite",
            "gemini-3.5-flash",
            "gemini-3.8-flash",
            "gemini-4-hydrogen",
        ],
        "help_url": "aistudio.google.com/apikey",
        "is_local": False,
    },
    "xai": {
        "type": "openai",
        "url": "https://api.x.ai/v1/chat/completions",
        "models_url": "https://api.x.ai/v1/models",
        "key_env": "XAI_API_KEY",
        "alt_key_env": "GROK_API_KEY",
        "models_env": "XAI_MODELS",
        "default_models": [
            "grok-3-mini",
            "grok-3",
            "grok-2-latest",
        ],
        "vision_models": ["grok-2-vision-latest"],
        "help_url": "console.x.ai (Grok API)",
        "is_local": False,
    },
    "cerebras": {
        "type": "openai",
        "url": "https://api.cerebras.ai/v1/chat/completions",
        "models_url": "https://api.cerebras.ai/v1/models",
        "key_env": "CEREBRAS_API_KEY",
        "models_env": "CEREBRAS_MODELS",
        "default_models": ["llama-3.3-70b", "llama3.1-8b"],
        "vision_models": [],
        "help_url": "cloud.cerebras.ai",
        "is_local": False,
    },
    "openrouter": {
        "type": "openai",
        "url": "https://openrouter.ai/api/v1/chat/completions",
        "models_url": "https://openrouter.ai/api/v1/models",
        "auth_url": "https://openrouter.ai/api/v1/auth/key",
        "key_env": "OPENROUTER_API_KEY",
        "models_env": "OPENROUTER_MODELS",
        "default_models": [
            "openrouter/free",
            "google/gemma-3-27b-it:free",
            "meta-llama/llama-3.3-70b-instruct:free",
        ],
        "vision_models": ["openrouter/free", "google/gemma-3-27b-it:free"],
        "extra_headers": {
            "HTTP-Referer": "https://algora.local",
            "X-Title": "Algora 2.0",
        },
        "help_url": "openrouter.ai/keys",
        "is_local": False,
    },
    "mistral": {
        "type": "openai",
        "url": "https://api.mistral.ai/v1/chat/completions",
        "models_url": "https://api.mistral.ai/v1/models",
        "key_env": "MISTRAL_API_KEY",
        "models_env": "MISTRAL_MODELS",
        "default_models": ["mistral-small-latest", "open-mistral-nemo"],
        "vision_models": [],
        "help_url": "console.mistral.ai/api-keys",
        "is_local": False,
    },
    "deepseek": {
        "type": "openai",
        "url": "https://api.deepseek.com/v1/chat/completions",
        "models_url": "https://api.deepseek.com/v1/models",
        "key_env": "DEEPSEEK_API_KEY",
        "models_env": "DEEPSEEK_MODELS",
        "default_models": ["deepseek-chat", "deepseek-reasoner"],
        "vision_models": [],
        "help_url": "platform.deepseek.com/api_keys",
        "is_local": False,
    },
    "nvidia": {
        "type": "openai",
        "url": "https://integrate.api.nvidia.com/v1/chat/completions",
        "models_url": "https://integrate.api.nvidia.com/v1/models",
        "key_env": "NVIDIA_API_KEY",
        "models_env": "NVIDIA_MODELS",
        "default_models": [
            "meta/llama-3.3-70b-instruct",
            "qwen/qwen2.5-72b-instruct",
        ],
        "vision_models": [],
        "help_url": "build.nvidia.com",
        "is_local": False,
    },
    "cloudflare": {
        "type": "cloudflare",
        "url": "https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/v1/chat/completions",
        "key_env": "CLOUDFLARE_API_KEY",
        "models_env": "CLOUDFLARE_MODELS",
        "default_models": ["@cf/meta/llama-3.1-8b-instruct"],
        "vision_models": [],
        "help_url": "dash.cloudflare.com (Workers AI)",
        "is_local": False,
    },
    "cohere": {
        "type": "cohere",
        "url": "https://api.cohere.com/v2/chat",
        "models_url": "https://api.cohere.com/v1/models",
        "key_env": "COHERE_API_KEY",
        "models_env": "COHERE_MODELS",
        "default_models": ["command-a-03-2025", "command-r7b-12-2024"],
        "vision_models": [],
        "help_url": "dashboard.cohere.com/api-keys",
        "is_local": False,
    },
    "openai": {
        "type": "openai",
        "url": "https://api.openai.com/v1/chat/completions",
        "models_url": "https://api.openai.com/v1/models",
        "key_env": "OPENAI_API_KEY",
        "models_env": "OPENAI_MODELS",
        "default_models": ["gpt-4o-mini"],
        "vision_models": ["gpt-4o-mini"],
        "help_url": "platform.openai.com/api-keys",
        "is_local": False,
    },
    "claude": {
        "type": "claude",
        "url": "https://api.anthropic.com/v1/messages",
        "models_url": "https://api.anthropic.com/v1/models",
        "key_env": "CLAUDE_API_KEY",
        "alt_key_env": "ANTHROPIC_API_KEY",
        "models_env": "CLAUDE_MODELS",
        "default_models": ["claude-3-5-haiku-latest"],
        "vision_models": ["claude-3-5-haiku-latest"],
        "help_url": "console.anthropic.com",
        "is_local": False,
    },
    "custom": {
        "type": "openai",
        "url": "",
        "models_url": "",
        "key_env": "CUSTOM_LLM_API_KEY",
        "models_env": "CUSTOM_LLM_MODELS",
        "default_models": [],
        "vision_models": [],
        "help_url": "Any OpenAI-compatible /v1/chat/completions URL",
        "is_local": False,
    },
    "ollama": {
        "type": "ollama",
        "url": "http://127.0.0.1:11434/api/chat",
        "key_env": "",
        "models_env": "OLLAMA_MODELS_LIST",
        "default_models": list(
            dict.fromkeys(
                [
                    OLLAMA_MODEL or "qwen3:4b-instruct-2507-q4_K_M",
                    "algora-personal",
                    "qwen3:4b-instruct-2507-q4_K_M",
                    "qwen2.5:3b",
                    "qwen3:4b",
                ]
            )
        ),
        "vision_models": [],
        "help_url": "localhost:11434 (Ollama Local GPU - 0 API)",
        "is_local": True,
    },
    "local": {
        "type": "local",
        "url": "local://gguf",
        "key_env": "",
        "models_env": "",
        "default_models": ["auto"],
        "vision_models": [],
        "help_url": "Offline GGUF (llama.cpp)",
        "is_local": True,
    },
}


class LLMDisabledError(RuntimeError):
    """Raised when LLM provider mode is explicitly set to 'off' (Zero-LLM)."""


class _ProviderCallError(Exception):
    def __init__(self, status_code: int, message: str, retry_after: float | None = None):
        super().__init__(message)
        self.status_code = status_code
        self.message = message
        self.retry_after = retry_after


def _approx_tokens(text: str) -> int:
    if not text:
        return 0
    bn = sum(1 for c in text if "\u0980" <= c <= "\u09FF")
    other = len(text) - bn
    return max(1, int(other / 4 + bn * 0.85))


class LLMRouter:
    """Thread-safe 3-level auto-failover router with circuit breaker & token accounting."""

    def __init__(self):
        self._lock = Lock()
        self._client = httpx.Client(
            timeout=httpx.Timeout(connect=2.5, read=9.5, write=8.0, pool=4.0),
            limits=httpx.Limits(max_connections=20, max_keepalive_connections=10),
        )
        # Keyed by (provider, key_idx) -> {"state": str, "until": float, "last_error": str}
        self._key_health: dict[tuple[str, int], dict[str, Any]] = {}
        # Keyed by (provider, key_idx, model) -> {"state": str, "until": float, "last_error": str}
        self._model_health: dict[tuple[str, int, str], dict[str, Any]] = {}
        # Provider-level connectivity cooldown & global cloud-offline circuit breaker
        self._provider_health: dict[str, dict[str, Any]] = {}
        self._cloud_offline_until: float = 0.0
        self._provider_latency_ms: dict[str, float] = {}
        # Cached OpenRouter live free models & per-provider discovered models
        self._or_free_cache: tuple[float, list[str]] = (0.0, [])
        self._discovered_cache: dict[str, tuple[float, list[str]]] = {}
        self._auto_heal_ts: dict[str, float] = {}
        self._last_route: dict[str, Any] | None = None
        self._session_started_ts = time.time()
        # Token accounting
        self._stats_lock = Lock()
        self._stats = self._load_stats()
        self._last_stats_flush = 0.0
        for pname, u in (self._stats.get("provider_usage") or {}).items():
            if PROVIDERS.get(pname, {}).get("is_local") or not isinstance(u, dict):
                continue
            c = int(u.get("calls", 0) or 0)
            d_sec = float(u.get("duration_sec", 0.0) or 0.0)
            last_ms = float(u.get("last_duration_ms", 0) or 0.0)
            if c > 0 and d_sec > 0.0:
                self._provider_latency_ms[pname] = round((d_sec / c) * 1000.0, 1)
            elif last_ms > 0.0:
                self._provider_latency_ms[pname] = round(last_ms, 1)

    # ── Stats persistence ─────────────────────────────────────────
    def _default_stats(self) -> dict:
        return {
            "api_calls": 0,
            "local_calls": 0,
            "zero_api_hits": 0,
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "provider_hits": {},
            "provider_usage": {},
            "recent_usage": [],
        }

    def _load_stats(self) -> dict:
        if os.path.exists(TOKEN_STATS_FILE):
            try:
                with open(TOKEN_STATS_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, dict):
                    base = self._default_stats()
                    base.update(data)
                    if not isinstance(base.get("provider_hits"), dict):
                        base["provider_hits"] = {}
                    if not isinstance(base.get("provider_usage"), dict):
                        base["provider_usage"] = {}
                    if not isinstance(base.get("recent_usage"), list):
                        base["recent_usage"] = []
                    return base
            except Exception:
                pass
        return self._default_stats()

    def _flush_stats_unlocked(self, force: bool = False):
        now = time.time()
        if not force and (now - self._last_stats_flush) < 2.0:
            return
        try:
            os.makedirs(DATA_DIR, exist_ok=True)
            tmp = f"{TOKEN_STATS_FILE}.tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self._stats, f, indent=2, ensure_ascii=False)
            os.replace(tmp, TOKEN_STATS_FILE)
            self._last_stats_flush = now
        except Exception:
            pass

    def record_zero_api_hit(self):
        with self._stats_lock:
            self._stats["zero_api_hits"] = self._stats.get("zero_api_hits", 0) + 1
            self._flush_stats_unlocked()

    def _record_api_usage(
        self,
        provider: str,
        prompt_tok: int,
        comp_tok: int,
        model: str = "",
        duration_sec: float = 0.0,
        key_idx: int = 0,
    ):
        is_local = bool(PROVIDERS.get(provider, {}).get("is_local", False))
        p_t = max(0, int(prompt_tok))
        c_t = max(0, int(comp_tok))
        dur_s = max(0.0, float(duration_sec))
        dur_ms = int(round(dur_s * 1000))
        if not is_local and dur_s > 0.0:
            self._record_provider_latency(provider, dur_s * 1000.0)
        now = time.time()

        with self._stats_lock:
            if is_local:
                self._stats["local_calls"] = self._stats.get("local_calls", 0) + 1
            else:
                self._stats["api_calls"] = self._stats.get("api_calls", 0) + 1
            self._stats["prompt_tokens"] = self._stats.get("prompt_tokens", 0) + p_t
            self._stats["completion_tokens"] = self._stats.get("completion_tokens", 0) + c_t
            hits = self._stats.setdefault("provider_hits", {})
            hits[provider] = hits.get(provider, 0) + 1

            pusage = self._stats.setdefault("provider_usage", {})
            cur = pusage.get(provider)
            if not isinstance(cur, dict):
                # Seed legacy count before adding timed metrics
                legacy_calls = max(0, int(hits.get(provider, 1)) - 1)
                cur = {
                    "calls": legacy_calls,
                    "duration_sec": 0.0,
                    "last_duration_ms": 0,
                    "prompt_tokens": 0,
                    "completion_tokens": 0,
                    "last_used_ts": 0.0,
                    "last_model": "",
                    "models": {},
                }
            cur["calls"] = int(cur.get("calls", 0)) + 1
            cur["duration_sec"] = round(float(cur.get("duration_sec", 0.0)) + dur_s, 3)
            cur["last_duration_ms"] = dur_ms
            cur["prompt_tokens"] = int(cur.get("prompt_tokens", 0)) + p_t
            cur["completion_tokens"] = int(cur.get("completion_tokens", 0)) + c_t
            cur["last_used_ts"] = now
            if model:
                cur["last_model"] = model
                m_map = cur.setdefault("models", {})
                m_cur = m_map.get(model) if isinstance(m_map.get(model), dict) else {"calls": 0, "duration_sec": 0.0}
                m_cur["calls"] = int(m_cur.get("calls", 0)) + 1
                m_cur["duration_sec"] = round(float(m_cur.get("duration_sec", 0.0)) + dur_s, 3)
                m_map[model] = m_cur
            pusage[provider] = cur

            recent = self._stats.setdefault("recent_usage", [])
            recent.append({
                "ts": now,
                "provider": provider,
                "model": model or "",
                "duration_ms": dur_ms,
                "tokens": p_t + c_t,
                "key_idx": int(key_idx),
            })
            if len(recent) > 12:
                del recent[:-12]
            self._flush_stats_unlocked(force=True)

    def get_usage_analytics(self) -> dict[str, Any]:
        """Return structured per-provider call counts, active AI time, latency averages, and recent log."""
        with self._stats_lock:
            stats = json.loads(json.dumps(self._stats))

        hits = stats.get("provider_hits") or {}
        pusage = stats.get("provider_usage") or {}
        all_names = list(dict.fromkeys(list(pusage.keys()) + list(hits.keys())))

        total_ai_calls = 0
        total_dur_sec = 0.0
        rows: list[dict[str, Any]] = []

        for pname in all_names:
            u = pusage.get(pname) if isinstance(pusage.get(pname), dict) else {}
            calls = max(int(u.get("calls", 0)), int(hits.get(pname, 0)))
            if calls <= 0:
                continue
            dur_sec = max(0.0, float(u.get("duration_sec", 0.0)))
            avg_ms = int(round((dur_sec / calls) * 1000)) if (calls > 0 and dur_sec > 0) else 0
            tokens = int(u.get("prompt_tokens", 0)) + int(u.get("completion_tokens", 0))
            last_model = str(u.get("last_model", "") or "")
            if not last_model and isinstance(u.get("models"), dict) and u["models"]:
                last_model = next(reversed(u["models"].keys()))
            total_ai_calls += calls
            total_dur_sec += dur_sec
            rows.append({
                "provider": pname,
                "is_local": bool(PROVIDERS.get(pname, {}).get("is_local", False)),
                "calls": calls,
                "duration_sec": round(dur_sec, 3),
                "avg_ms": avg_ms,
                "last_duration_ms": int(u.get("last_duration_ms", 0)),
                "tokens": tokens,
                "last_model": last_model,
                "last_used_ts": float(u.get("last_used_ts", 0.0)),
                "models": dict(u.get("models") or {}),
            })

        for r in rows:
            r["share_pct"] = int(round((r["calls"] / total_ai_calls) * 100)) if total_ai_calls > 0 else 0

        rows.sort(key=lambda item: (-item["calls"], -item["last_used_ts"], item["provider"]))
        recent_list = list(reversed((stats.get("recent_usage") or [])[-8:]))

        p_tok = int(stats.get("prompt_tokens", 0))
        c_tok = int(stats.get("completion_tokens", 0))
        return {
            "summary": {
                "api_calls": int(stats.get("api_calls", 0)),
                "local_calls": int(stats.get("local_calls", 0)),
                "zero_api_hits": int(stats.get("zero_api_hits", 0)),
                "total_ai_calls": total_ai_calls,
                "prompt_tokens": p_tok,
                "completion_tokens": c_tok,
                "total_tokens": p_tok + c_tok,
                "total_duration_sec": round(total_dur_sec, 3),
                "session_uptime_sec": round(max(0.0, time.time() - self._session_started_ts), 1),
            },
            "providers": rows,
            "recent": recent_list,
        }

    def get_token_stats(self) -> dict:
        with self._stats_lock:
            return json.loads(json.dumps(self._stats))

    def reset_token_stats(self):
        with self._stats_lock:
            self._stats = self._default_stats()
            self._flush_stats_unlocked(force=True)

    # ── Keys & Models resolution ──────────────────────────────────
    def _resolve_custom_urls(self) -> tuple[str, str]:
        raw = (
            get_setting("custom_llm_base_url", "")
            or get_env("CUSTOM_LLM_BASE_URL", "")
            or ""
        ).strip().rstrip("/")
        if not raw:
            return "", ""
        if raw.endswith("/chat/completions"):
            chat_url = raw
        elif re.search(r"/v\d+(?:\.\d+)?$", raw):
            chat_url = f"{raw}/chat/completions"
        else:
            chat_url = f"{raw}/v1/chat/completions"
        models_url = re.sub(r"/chat/completions$", "/models", chat_url)
        return chat_url, models_url

    def get_keys(self, provider: str) -> list[str]:
        spec = PROVIDERS.get(provider)
        if not spec:
            return []
        if spec["is_local"]:
            return ["local"]
        if provider == "custom":
            chat_url, _ = self._resolve_custom_urls()
            if not chat_url:
                return []
        key_env = spec.get("key_env", "")
        keys = get_env_list(key_env) if key_env else []
        alt_env = spec.get("alt_key_env")
        if alt_env:
            for k in get_env_list(alt_env):
                if k not in keys:
                    keys.append(k)
        if provider == "cloudflare":
            acct = get_env("CLOUDFLARE_ACCOUNT_ID", "").strip()
            if not acct:
                return []
        return keys

    def get_models(self, provider: str) -> list[str]:
        spec = PROVIDERS.get(provider)
        if not spec:
            return []
        # 1. User override from app_settings
        custom_map = get_setting("llm_models", {}) or {}
        if isinstance(custom_map, dict):
            custom = custom_map.get(provider)
            if isinstance(custom, list) and custom:
                return [m.strip() for m in custom if m and m.strip()]
            if isinstance(custom, str) and custom.strip():
                return [m.strip() for m in custom.split(",") if m.strip()]
        # 2. Override from .env *_MODELS
        models_env = spec.get("models_env", "")
        if models_env:
            env_models = get_env_list(models_env)
            if env_models:
                return env_models
        # 3. Built-in defaults
        return list(spec.get("default_models", []))

    def set_models(self, provider: str, models: list[str] | str):
        if isinstance(models, str):
            parsed = [m.strip() for m in models.split(",") if m.strip()]
        else:
            parsed = [m.strip() for m in models if m and m.strip()]
        cur = get_setting("llm_models", {}) or {}
        if not isinstance(cur, dict):
            cur = {}
        if parsed:
            cur[provider] = parsed
        else:
            cur.pop(provider, None)
        set_setting("llm_models", cur)
        self.reset_cooldowns(provider)

    def _local_model_available(self) -> bool:
        try:
            from core.local_llm import DEFAULT_MODEL, LOCAL_MODELS, MODELS_DIR, get_linked_gguf_path
            if get_linked_gguf_path():
                return True
            cfg = LOCAL_MODELS.get(DEFAULT_MODEL)
            if not cfg:
                return False
            if (Path(MODELS_DIR) / cfg["filename"]).exists():
                return True
            # Also allow if any GGUF exists in models dir
            return any(Path(MODELS_DIR).glob("*.gguf"))
        except Exception:
            return False

    def _record_provider_latency(self, provider: str, ms: float):
        if PROVIDERS.get(provider, {}).get("is_local") or ms <= 0:
            return
        with self._lock:
            cur = self._provider_latency_ms.get(provider)
            self._provider_latency_ms[provider] = (
                round(0.65 * cur + 0.35 * float(ms), 1)
                if cur is not None
                else round(float(ms), 1)
            )

    def get_provider_latency_ms(self, provider: str) -> float:
        with self._lock:
            val = self._provider_latency_ms.get(provider)
        if val is not None and val > 0:
            return float(val)
        return float(_DEFAULT_PROVIDER_LATENCY_MS.get(provider, 2500.0))

    def get_last_route(self) -> dict[str, Any] | None:
        with self._lock:
            return dict(self._last_route) if self._last_route else None

    def _provider_order(self, preferred: str | None = None, strict: bool = False) -> list[str]:
        if strict and preferred and preferred in PROVIDERS:
            return [preferred]
        env_order = get_env_list("LLM_PROVIDER_ORDER")
        if env_order:
            base_order = [p for p in env_order if p in PROVIDERS]
            for p in DEFAULT_AUTO_ORDER:
                if p not in base_order and p in PROVIDERS:
                    base_order.append(p)
        else:
            base_order = list(DEFAULT_AUTO_ORDER)

        fixed_order = bool(env_order) and get_env("LLM_FIXED_ORDER", "").strip().lower() in ("1", "true", "yes")
        if fixed_order:
            base = base_order
        else:
            cloud_list = [p for p in base_order if not PROVIDERS[p].get("is_local")]
            local_list = [p for p in base_order if PROVIDERS[p].get("is_local")]
            cloud_list.sort(key=lambda p: (self.get_provider_latency_ms(p), base_order.index(p)))
            base = cloud_list + local_list
        if preferred and preferred in PROVIDERS:
            return [preferred] + [p for p in base if p != preferred]
        return base

    # ── Live Model Filtering, Discovery & Key Verification (0 tokens) ─
    def _filter_and_rank_models(self, provider: str, raw_ids: list[str]) -> list[str]:
        spec = PROVIDERS.get(provider, {})
        defaults = list(spec.get("default_models", []))
        default_rank = {m.lower(): i for i, m in enumerate(defaults)}

        cleaned: list[str] = []
        seen: set[str] = set()
        for raw in raw_ids:
            mid = str(raw or "").strip()
            if provider == "gemini" and mid.startswith("models/"):
                mid = mid[7:]
            if not mid:
                continue
            ml = mid.lower()
            if any(tok in ml for tok in _NON_CHAT_MODEL_TOKENS):
                continue
            if provider == "gemini" and ("gemini-1.0" in ml or "exp-" in ml and "2.0" not in ml and "2.5" not in ml):
                continue
            if mid not in seen:
                seen.add(mid)
                cleaned.append(mid)

        if provider == "openrouter":
            free_ids = [m for m in cleaned if m.endswith(":free") or m == "openrouter/free"]
            paid_ids = [m for m in cleaned if m not in free_ids]
            if "openrouter/free" not in free_ids:
                free_ids.insert(0, "openrouter/free")
            else:
                free_ids.remove("openrouter/free")
                free_ids.insert(0, "openrouter/free")

            def _or_score(mid: str) -> tuple[int, str]:
                ml = mid.lower()
                if mid == "openrouter/free":
                    return (-10, ml)
                if ml in default_rank:
                    return (default_rank[ml], ml)
                for idx, pref in enumerate(("llama-3.3", "gemma-3", "qwen3", "qwen2.5", "deepseek", "mistral")):
                    if pref in ml:
                        return (10 + idx, ml)
                return (50, ml)

            free_sorted = sorted(free_ids, key=_or_score)
            return (free_sorted + sorted(paid_ids))[:40]

        def _score(mid: str) -> tuple[int, str]:
            ml = mid.lower()
            if ml in default_rank:
                return (default_rank[ml], ml)
            if "vision" in ml or "-vl" in ml:
                return (40, ml)
            for idx, pref in enumerate((
                "3.5-flash-lite", "3.5-flash", "3.8-flash", "4-hydrogen",
                "flash-lite-latest", "flash-latest", "3.7-flash", "3.6-flash",
                "3.1-flash-lite", "2.5-flash-lite", "2.5-flash",
                "gpt-oss", "llama-3.3", "grok-3", "haiku", "sonnet",
                "gpt-4o-mini", "gpt-4.1-mini", "qwen3", "small",
            )):
                if pref in ml:
                    return (10 + idx, ml)
            return (25, ml)

        return sorted(cleaned, key=_score)[:40]

    def _parse_models_payload(self, provider: str, data: dict) -> list[str]:
        if provider == "gemini":
            out = []
            for m in (data.get("models") or []):
                methods = m.get("supportedGenerationMethods") or []
                if methods and "generateContent" not in methods:
                    continue
                name = m.get("name") or ""
                if name:
                    out.append(str(name))
            return out
        if provider == "cohere":
            return [str(m.get("name") or m.get("id") or "") for m in (data.get("models") or []) if m.get("name") or m.get("id")]
        return [str(m.get("id") or "") for m in (data.get("data") or []) if m.get("id")]

    def _probe_provider_models_http(self, provider: str, api_key: str) -> tuple[str, str, list[str]]:
        """Probe provider key validity and discover live models with 0 completion tokens."""
        spec = PROVIDERS.get(provider, {})
        models_url = spec.get("models_url", "")
        if provider == "custom":
            _, models_url = self._resolve_custom_urls()
            if not models_url:
                return "invalid", "Custom Base URL missing", []
        if not models_url:
            # Providers without a /models listing endpoint (e.g. cloudflare)
            if provider == "cloudflare":
                acct = get_env("CLOUDFLARE_ACCOUNT_ID", "").strip()
                if not acct:
                    return "invalid", "CLOUDFLARE_ACCOUNT_ID missing", []
                try:
                    mod = (self.get_models("cloudflare") or ["@cf/meta/llama-3.1-8b-instruct"])[0]
                    url = spec["url"].format(account_id=acct)
                    r = self._client.post(
                        url,
                        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                        json={"model": mod, "messages": [{"role": "user", "content": "hi"}], "max_tokens": 1},
                        timeout=6.0,
                    )
                    if r.status_code in (401, 403):
                        return "invalid", f"HTTP {r.status_code}: invalid key", []
                    if r.status_code < 400 or r.status_code == 429:
                        return "valid", "Connected", list(spec.get("default_models", []))
                    return "error", f"HTTP {r.status_code}", []
                except Exception as e:
                    return "error", str(e)[:80], []
            return "valid", "Ready", list(spec.get("default_models", []))

        try:
            if provider == "gemini":
                resp = self._client.get(models_url, headers={"x-goog-api-key": api_key}, timeout=6.0)
            elif provider == "claude":
                resp = self._client.get(
                    models_url,
                    headers={"x-api-key": api_key, "anthropic-version": "2023-06-01"},
                    timeout=6.0,
                )
            elif provider == "openrouter":
                auth_url = spec.get("auth_url", "https://openrouter.ai/api/v1/auth/key")
                r_auth = self._client.get(auth_url, headers={"Authorization": f"Bearer {api_key}"}, timeout=6.0)
                if r_auth.status_code in (401, 403):
                    return "invalid", f"HTTP {r_auth.status_code}: invalid API key", []
                if r_auth.status_code >= 500:
                    return "error", f"HTTP {r_auth.status_code}", []
                resp = self._client.get(models_url, timeout=8.0)
            else:
                headers = {"Authorization": f"Bearer {api_key}"}
                headers.update(spec.get("extra_headers", {}))
                resp = self._client.get(models_url, headers=headers, timeout=6.0)
        except httpx.TimeoutException:
            return "error", "Connection timeout", []
        except Exception as e:
            return "error", str(e)[:80], []

        if resp.status_code in (401, 403):
            return "invalid", f"HTTP {resp.status_code}: invalid API key", []
        if resp.status_code == 400 and provider == "gemini":
            return "invalid", "Invalid Gemini API key", []
        if resp.status_code == 429:
            return "valid", "Connected (rate-limited right now)", []
        if provider == "custom" and resp.status_code == 404:
            return "valid", "Connected (custom endpoint without /models)", list(self.get_models("custom"))
        if resp.status_code >= 400:
            return "error", f"HTTP {resp.status_code}: {resp.text[:80]}", []

        try:
            payload = resp.json()
        except Exception:
            return "valid", "Connected", []
        raw_ids = self._parse_models_payload(provider, payload)
        ranked = self._filter_and_rank_models(provider, raw_ids)
        return "valid", f"Connected ({len(ranked)} chat models)", ranked

    def _persist_discovered_models(self, provider: str, models: list[str]):
        if not models:
            return
        with self._lock:
            self._discovered_cache[provider] = (time.time(), list(models))
        cur = get_setting("llm_discovered_models", {}) or {}
        if not isinstance(cur, dict):
            cur = {}
        cur[provider] = list(models[:30])
        set_setting("llm_discovered_models", cur)

    def get_discovered_models(self, provider: str, probe_ollama: bool = False) -> list[str]:
        if provider == "ollama":
            try:
                if probe_ollama:
                    from core.ollama_manager import is_ollama_running, list_installed_models
                    if is_ollama_running(timeout=0.4):
                        inst = list_installed_models(timeout=1.0)
                        if inst:
                            return inst
                else:
                    from core.ollama_manager import get_cached_ollama_snapshot
                    snap = get_cached_ollama_snapshot()
                    if snap.get("running") and snap.get("installed_models"):
                        return list(snap["installed_models"])
            except Exception:
                pass
        now = time.time()
        with self._lock:
            cached = self._discovered_cache.get(provider)
            if cached and (now - cached[0]) < 6 * 3600 and cached[1]:
                return list(cached[1])
        saved = get_setting("llm_discovered_models", {}) or {}
        if isinstance(saved, dict) and isinstance(saved.get(provider), list) and saved[provider]:
            return [str(m) for m in saved[provider] if m]
        return list(PROVIDERS.get(provider, {}).get("default_models", []))

    def fetch_provider_models(
        self,
        provider: str,
        api_key: str | None = None,
        force_refresh: bool = False,
    ) -> list[str]:
        """Fetch and rank live available models for any provider (cached 6h)."""
        if provider == "openrouter" and not api_key and not self.get_keys("openrouter"):
            return self.fetch_openrouter_free_models(limit=25, force_refresh=force_refresh)

        if provider == "ollama":
            try:
                from core.ollama_manager import is_ollama_running, list_installed_models
                if is_ollama_running(timeout=0.5):
                    inst = list_installed_models(timeout=1.5)
                    if inst:
                        self._persist_discovered_models("ollama", inst)
                        return inst
            except Exception:
                pass
            return list(PROVIDERS["ollama"]["default_models"])

        if provider not in PROVIDERS or PROVIDERS[provider].get("is_local"):
            return list(PROVIDERS.get(provider, {}).get("default_models", []))

        now = time.time()
        if not force_refresh:
            with self._lock:
                cached = self._discovered_cache.get(provider)
                if cached and (now - cached[0]) < 6 * 3600 and cached[1]:
                    return list(cached[1])

        keys = [api_key] if api_key else self.get_keys(provider)
        for k in keys:
            st, _, ranked = self._probe_provider_models_http(provider, k)
            if st == "valid" and ranked:
                self._persist_discovered_models(provider, ranked)
                return ranked
        return self.get_discovered_models(provider)

    def verify_and_discover_provider(
        self,
        provider: str,
        raw_keys: str | list[str] | None = None,
        force_refresh: bool = True,
    ) -> dict[str, Any]:
        """Verify every comma-separated key and discover live available models for `provider`."""
        if provider not in PROVIDERS:
            return {
                "provider": provider,
                "ok": False,
                "valid_keys": 0,
                "total_keys": 0,
                "key_results": [],
                "models": [],
                "message": f"Unknown provider: {provider}",
            }

        if provider == "ollama":
            from core.ollama_manager import is_ollama_running, list_installed_models
            running = is_ollama_running(timeout=0.6)
            models = list_installed_models(timeout=1.5) if running else []
            if models:
                self._persist_discovered_models("ollama", models)
            return {
                "provider": "ollama",
                "ok": running,
                "valid_keys": 1 if running else 0,
                "total_keys": 1,
                "key_results": [{"index": 0, "masked": "local", "status": "valid" if running else "error", "detail": f"{len(models)} installed" if running else "Ollama stopped"}],
                "models": models or self.get_models("ollama"),
                "message": f"Ollama ready ({len(models)} installed)" if running else "Ollama is stopped",
            }

        if provider == "local":
            avail = self._local_model_available()
            return {
                "provider": "local",
                "ok": avail,
                "valid_keys": 1 if avail else 0,
                "total_keys": 1,
                "key_results": [],
                "models": ["auto"] if avail else [],
                "message": "GGUF ready" if avail else "No GGUF model downloaded",
            }

        keys = parse_api_keys(raw_keys) if raw_keys is not None else self.get_keys(provider)

        if not keys:
            return {
                "provider": provider,
                "ok": False,
                "valid_keys": 0,
                "total_keys": 0,
                "key_results": [],
                "models": self.get_discovered_models(provider),
                "message": "No API key set",
            }

        self.reset_cooldowns(provider)
        key_results: list[dict[str, Any]] = []
        valid_count = 0
        discovered: list[str] = []

        for idx, k in enumerate(keys):
            st, detail, ranked = self._probe_provider_models_http(provider, k)
            key_results.append({
                "index": idx,
                "masked": mask_secret(k),
                "status": st,
                "detail": detail,
            })
            if st == "valid":
                valid_count += 1
                if ranked and (force_refresh or not discovered):
                    discovered = ranked
            elif st == "invalid":
                with self._lock:
                    self._key_health[(provider, idx)] = {
                        "state": "invalid",
                        "until": time.time() + 600.0,
                        "last_error": detail[:140],
                    }

        if discovered:
            self._persist_discovered_models(provider, discovered)
        else:
            discovered = self.get_discovered_models(provider)

        ok = valid_count > 0
        if ok:
            bad = [f"#{r['index'] + 1}" for r in key_results if r["status"] != "valid"]
            bad_note = f" (invalid: {', '.join(bad)})" if bad else ""
            msg = f"{valid_count}/{len(keys)} key(s) valid | {len(discovered)} live model(s){bad_note}"
        else:
            first_err = key_results[0]["detail"] if key_results else "Verification failed"
            msg = f"0/{len(keys)} keys valid ({first_err})"

        return {
            "provider": provider,
            "ok": ok,
            "valid_keys": valid_count,
            "total_keys": len(keys),
            "key_results": key_results,
            "models": discovered,
            "message": msg,
        }

    def verify_and_ping_provider(
        self,
        provider: str,
        raw_keys: str | list[str] | None = None,
        force_refresh: bool = True,
        auto_select_best: bool = True,
        progress_cb=None,
    ) -> dict[str, Any]:
        """Two-stage verification: validate keys + fetch /models, then live-ping and auto-select best model."""
        def _emit(text: str):
            if progress_cb:
                try:
                    progress_cb(text)
                except Exception:
                    pass

        if provider not in PROVIDERS:
            return {
                "provider": provider,
                "ok": False,
                "valid_keys": 0,
                "total_keys": 0,
                "key_results": [],
                "models": [],
                "ping_ms": 0,
                "resolved_model": "",
                "switched_model": False,
                "active_models": [],
                "message": f"Unknown provider: {provider}",
            }

        if provider == "ollama":
            _emit("Checking local Ollama server & installed models...")
            stage1 = self.verify_and_discover_provider("ollama", force_refresh=force_refresh)
            models = list(stage1.get("models") or self.get_models("ollama"))
            if not stage1.get("ok"):
                return {
                    **stage1,
                    "ping_ms": 0,
                    "resolved_model": "",
                    "switched_model": False,
                    "active_models": models,
                    "message": "Ollama is stopped (auto-starts on chat)",
                }
            if not models:
                return {
                    **stage1,
                    "ok": False,
                    "ping_ms": 0,
                    "resolved_model": "",
                    "switched_model": False,
                    "active_models": [],
                    "message": "Ollama running, but no models installed yet.",
                }
            cand = models[0]
            _emit(f"Pinging Ollama model {cand}...")
            try:
                t0 = time.perf_counter()
                txt, _, _ = self._dispatch(
                    "ollama", "local", cand,
                    [{"role": "user", "content": "Reply with OK."}],
                    system="Reply concisely.", temperature=0.0, max_tokens=8, json_mode=False,
                )
                ping_ms = max(1, int(round((time.perf_counter() - t0) * 1000)))
                if txt and txt.strip():
                    return {
                        **stage1,
                        "ok": True,
                        "ping_ms": ping_ms,
                        "resolved_model": cand,
                        "switched_model": False,
                        "active_models": models,
                        "message": f"Connected ({ping_ms} ms) • {cand}",
                    }
            except Exception as e:
                return {
                    **stage1,
                    "ok": False,
                    "ping_ms": 0,
                    "resolved_model": "",
                    "switched_model": False,
                    "active_models": models,
                    "message": f"Ollama ping failed: {str(e)[:90]}",
                }
            return {
                **stage1,
                "ok": False,
                "ping_ms": 0,
                "resolved_model": "",
                "switched_model": False,
                "active_models": models,
                "message": "Ollama returned empty ping response.",
            }

        if provider == "local":
            stage1 = self.verify_and_discover_provider("local", force_refresh=force_refresh)
            return {
                **stage1,
                "ping_ms": 0,
                "resolved_model": "auto" if stage1.get("ok") else "",
                "switched_model": False,
                "active_models": stage1.get("models", []),
            }

        _emit(f"Checking {provider.upper()} key(s) & fetching live models...")
        stage1 = self.verify_and_discover_provider(provider, raw_keys=raw_keys, force_refresh=force_refresh)
        configured_list = self.get_models(provider)
        if not stage1.get("ok"):
            return {
                **stage1,
                "ping_ms": 0,
                "resolved_model": "",
                "switched_model": False,
                "active_models": configured_list,
            }

        keys = parse_api_keys(raw_keys) if raw_keys is not None else self.get_keys(provider)
        valid_idx = 0
        for kr in stage1.get("key_results", []):
            if kr.get("status") == "valid":
                valid_idx = int(kr.get("index", 0))
                break
        if not keys or valid_idx >= len(keys):
            return {
                **stage1,
                "ok": False,
                "ping_ms": 0,
                "resolved_model": "",
                "switched_model": False,
                "active_models": configured_list,
                "message": "No valid API key available to ping.",
            }
        valid_key = keys[valid_idx]

        live_models = list(stage1.get("models") or [])
        configured_top = configured_list[0] if configured_list else ""
        candidates: list[str] = []
        if configured_top and (not live_models or configured_top in live_models):
            candidates.append(configured_top)
        for m in live_models:
            if m and m not in candidates:
                candidates.append(m)
        if not candidates and configured_top:
            candidates.append(configured_top)
        candidates = candidates[:6]

        if not candidates:
            return {
                **stage1,
                "ok": False,
                "ping_ms": 0,
                "resolved_model": "",
                "switched_model": False,
                "active_models": configured_list,
                "message": f"No compatible chat models found for {provider.upper()}.",
            }

        _emit(f"Found {len(live_models)} live model(s). Pinging {candidates[0]}...")
        last_err = "Connection ping failed."
        saw_quota = False

        for cand in candidates:
            _emit(f"Pinging {provider.upper()} via {cand}...")
            try:
                t0 = time.perf_counter()
                txt, _, _ = self._dispatch(
                    provider,
                    valid_key,
                    cand,
                    [{"role": "user", "content": "Reply with OK."}],
                    system="Reply concisely.",
                    temperature=0.0,
                    max_tokens=8,
                    json_mode=False,
                )
                ping_ms = max(1, int(round((time.perf_counter() - t0) * 1000)))
                if not txt or not txt.strip():
                    last_err = f"Empty response from {cand}"
                    continue

                self._record_provider_latency(provider, float(ping_ms))
                switched = (cand != configured_top)
                base_live = live_models if live_models else configured_list
                priority_list = [cand] + [m for m in base_live if m != cand][:5]
                if auto_select_best:
                    self.set_models(provider, priority_list)

                key_note = f"{stage1['valid_keys']}/{stage1['total_keys']} key(s) valid"
                mod_note = f"{len(live_models)} live models"
                if switched:
                    msg = f"Connected ({ping_ms} ms) • Auto-selected best model: {cand} • {key_note} • {mod_note}"
                else:
                    msg = f"Connected ({ping_ms} ms) • {cand} • {key_note} • {mod_note}"
                return {
                    **stage1,
                    "ok": True,
                    "ping_ms": ping_ms,
                    "resolved_model": cand,
                    "switched_model": switched,
                    "active_models": priority_list,
                    "message": msg,
                }
            except _ProviderCallError as e:
                last_err = (e.message or str(e))[:120]
                msg_l = last_err.lower()
                sc = e.status_code
                is_auth = (
                    sc in (401, 403)
                    or any(w in msg_l for w in ("invalid api key", "api key not valid", "unauthorized", "invalid_api_key", "permission denied"))
                )
                if is_auth:
                    self._mark_failure(provider, valid_idx, cand, e)
                    return {
                        **stage1,
                        "ok": False,
                        "ping_ms": 0,
                        "resolved_model": "",
                        "switched_model": False,
                        "active_models": configured_list,
                        "message": last_err,
                    }
                is_quota = (sc == 429 or any(w in msg_l for w in ("rate limit", "quota", "too many requests")))
                is_missing = (sc == 404 or any(w in msg_l for w in ("not found", "deprecated", "decommissioned", "does not exist", "model_not_found", "not supported")))
                is_transient = (
                    sc in (408, 500, 502, 503, 504)
                    or any(w in msg_l for w in ("high demand", "overloaded", "unavailable", "timeout"))
                )
                if is_quota:
                    saw_quota = True
                if is_quota or is_missing or is_transient:
                    self._mark_failure(provider, valid_idx, cand, e)
                    continue
                break
            except Exception as e:
                last_err = str(e)[:120]

        if saw_quota:
            msg = f"Key valid ({stage1['valid_keys']}/{stage1['total_keys']}), but rate-limited right now: {last_err}"
            return {
                **stage1,
                "ok": False,
                "rate_limited": True,
                "ping_ms": 0,
                "resolved_model": "",
                "switched_model": False,
                "active_models": configured_list,
                "message": msg,
            }
        return {
            **stage1,
            "ok": False,
            "ping_ms": 0,
            "resolved_model": "",
            "switched_model": False,
            "active_models": configured_list,
            "message": f"Key checked, ping failed: {last_err}",
        }

    def detect_and_connect_api_keys(
        self,
        raw_text: str,
        progress_cb=None,
    ) -> dict[str, Any]:
        """Auto-detect provider(s) from pasted API key(s), save encrypted via DPAPI, ping & pick best model."""
        def _emit(text: str):
            if progress_cb:
                try:
                    progress_cb(text)
                except Exception:
                    pass

        keys = parse_api_keys(raw_text)
        if not keys:
            return {
                "ok": False,
                "connected": [],
                "failed": [],
                "needs_custom_url": False,
                "raw_unknown_keys": [],
                "message": "Paste at least one API key first.",
            }

        provider_keys: dict[str, list[str]] = {}
        failed: list[str] = []
        unknown_keys: list[str] = []
        needs_custom_url = False

        for k in keys:
            cands, confident = detect_provider_by_prefix(k)
            if confident and len(cands) == 1:
                p = cands[0]
                _emit(f"Detected {p.upper()} key format • verifying...")
                st, detail, ranked = self._probe_provider_models_http(p, k)
                if st == "valid":
                    provider_keys.setdefault(p, []).append(k)
                    if ranked:
                        self._persist_discovered_models(p, ranked)
                else:
                    failed.append(f"Detected {p.upper()} key ({mask_secret(k)}), but verification failed: {detail}")
            else:
                _emit(f"Probing {' / '.join(c.upper() for c in cands)} for {mask_secret(k)}...")
                probe_res: dict[str, tuple[str, str, list[str]]] = {}
                with ThreadPoolExecutor(max_workers=max(1, len(cands))) as pool:
                    fut_map = {pool.submit(self._probe_provider_models_http, p, k): p for p in cands}
                    for fut in as_completed(fut_map):
                        p = fut_map[fut]
                        try:
                            probe_res[p] = fut.result()
                        except Exception as exc:
                            probe_res[p] = ("error", str(exc)[:80], [])

                matched = None
                for p in cands:
                    st, detail, ranked = probe_res.get(p, ("error", "", []))
                    if st == "valid":
                        matched = p
                        provider_keys.setdefault(p, []).append(k)
                        if ranked:
                            self._persist_discovered_models(p, ranked)
                        break

                if not matched:
                    needs_custom_url = True
                    unknown_keys.append(k)
                    failed.append(
                        f"Key {mask_secret(k)} did not match a built-in provider — enter Custom OpenAI Base URL below if it is a private/custom endpoint."
                    )

        connected: list[dict[str, Any]] = []
        for p, new_ks in provider_keys.items():
            key_env = PROVIDERS[p].get("key_env", "")
            existing = get_env_list(key_env) if key_env else []
            merged = list(existing)
            for nk in new_ks:
                if nk not in merged:
                    merged.append(nk)
            if key_env:
                update_env(key_env, ", ".join(merged))

            _emit(f"Testing {p.upper()} connection & auto-selecting best model...")
            res = self.verify_and_ping_provider(
                p,
                raw_keys=merged,
                force_refresh=True,
                auto_select_best=True,
                progress_cb=progress_cb,
            )
            if res.get("ok") or res.get("rate_limited"):
                connected.append(res)
            else:
                failed.append(f"{p.upper()}: {res.get('message', 'Ping failed')}")

        parts: list[str] = []
        for c in connected:
            parts.append(f"{c['provider'].upper()}: {c['message']}")
        parts.extend(failed)
        summary = " | ".join(parts) if parts else "Could not verify API key."

        return {
            "ok": bool(connected),
            "connected": connected,
            "failed": failed,
            "needs_custom_url": bool(needs_custom_url and not connected),
            "raw_unknown_keys": unknown_keys,
            "message": summary,
        }

    # ── OpenRouter dynamic free model discovery ───────────────────
    def fetch_openrouter_free_models(self, limit: int = 10, force_refresh: bool = False) -> list[str]:
        now = time.time()
        with self._lock:
            ts, cached = self._or_free_cache
            if not force_refresh and cached and (now - ts) < 6 * 3600:
                return list(cached[:limit])
        try:
            resp = self._client.get("https://openrouter.ai/api/v1/models", timeout=8.0)
            resp.raise_for_status()
            data = resp.json().get("data", [])
            free_ids = []
            for m in data:
                mid = m.get("id", "")
                if mid.endswith(":free") or mid == "openrouter/free":
                    free_ids.append(mid)
            if "openrouter/free" in free_ids:
                free_ids.remove("openrouter/free")
            free_ids.insert(0, "openrouter/free")
            result = free_ids[:max(limit, 10)]
            with self._lock:
                self._or_free_cache = (now, result)
            return result[:limit]
        except Exception as e:
            log(f"[LLMRouter] OpenRouter model fetch skipped: {e}", "DEBUG")
            return list(PROVIDERS["openrouter"]["default_models"][:limit])

    # ── Circuit Breaker Health ────────────────────────────────────
    def reset_cooldowns(self, provider: str | None = None):
        with self._lock:
            if provider is None:
                self._key_health.clear()
                self._model_health.clear()
                self._provider_health.clear()
                self._cloud_offline_until = 0.0
            else:
                self._key_health = {k: v for k, v in self._key_health.items() if k[0] != provider}
                self._model_health = {k: v for k, v in self._model_health.items() if k[0] != provider}
                self._provider_health.pop(provider, None)
                if not PROVIDERS.get(provider, {}).get("is_local"):
                    self._cloud_offline_until = 0.0

    def _is_provider_healthy(self, provider: str) -> bool:
        now = time.time()
        is_local = bool(PROVIDERS.get(provider, {}).get("is_local", False))
        with self._lock:
            if not is_local and now < self._cloud_offline_until:
                return False
            entry = self._provider_health.get(provider)
            if not entry:
                return True
            if now >= entry.get("until", 0):
                del self._provider_health[provider]
                return True
            return False

    def _is_key_healthy(self, provider: str, key_idx: int) -> bool:
        now = time.time()
        with self._lock:
            entry = self._key_health.get((provider, key_idx))
            if not entry:
                return True
            if now >= entry.get("until", 0):
                del self._key_health[(provider, key_idx)]
                return True
            return False

    def _is_model_healthy(self, provider: str, key_idx: int, model: str) -> bool:
        now = time.time()
        with self._lock:
            entry = self._model_health.get((provider, key_idx, model))
            if not entry:
                return True
            if now >= entry.get("until", 0):
                del self._model_health[(provider, key_idx, model)]
                return True
            return False

    def _mark_failure(self, provider: str, key_idx: int, model: str, err: _ProviderCallError):
        now = time.time()
        sc = err.status_code
        msg_l = (err.message or "").lower()
        is_local = bool(PROVIDERS.get(provider, {}).get("is_local", False))

        with self._lock:
            if sc in (401, 403) or "invalid api key" in msg_l or "api key not valid" in msg_l or "invalid key format" in msg_l or "start with aq." in msg_l or "start with aiza" in msg_l:
                self._key_health[(provider, key_idx)] = {
                    "state": "invalid",
                    "until": now + 600.0,
                    "last_error": err.message[:140],
                }
            elif sc == 404 or any(w in msg_l for w in ("not found", "deprecated", "decommissioned", "does not exist", "model_not_found")):
                self._model_health[(provider, key_idx, model)] = {
                    "state": "missing_model",
                    "until": now + 1800.0,
                    "last_error": err.message[:140],
                }
            elif sc == 429 or "rate limit" in msg_l or "quota" in msg_l:
                wait_s = err.retry_after if err.retry_after else 60.0
                wait_s = max(5.0, min(wait_s, 600.0))
                self._model_health[(provider, key_idx, model)] = {
                    "state": "cooldown",
                    "until": now + wait_s,
                    "last_error": err.message[:140],
                }
            elif not is_local and sc == 503 and "connect error" in msg_l:
                self._provider_health[provider] = {
                    "state": "offline",
                    "until": now + 25.0,
                    "last_error": err.message[:140],
                }
            elif not is_local and sc == 408 and "timeout" in msg_l:
                self._provider_health[provider] = {
                    "state": "timeout",
                    "until": now + 15.0,
                    "last_error": err.message[:140],
                }
                cur_lat = self._provider_latency_ms.get(provider)
                self._provider_latency_ms[provider] = (
                    round(0.65 * cur_lat + 0.35 * 12000.0, 1)
                    if cur_lat is not None
                    else 12000.0
                )
            else:
                self._model_health[(provider, key_idx, model)] = {
                    "state": "cooldown",
                    "until": now + 30.0,
                    "last_error": err.message[:140],
                }

    # ── Provider Status for UI ────────────────────────────────────
    def get_provider_status(self, probe_ollama: bool = False) -> list[dict]:
        now = time.time()
        out = []
        ollama_snap = None
        if not probe_ollama:
            from core.ollama_manager import get_cached_ollama_snapshot
            ollama_snap = get_cached_ollama_snapshot()
        for name, spec in PROVIDERS.items():
            is_local = spec["is_local"]
            keys = self.get_keys(name)
            models = self.get_models(name)
            has_keys = bool(keys) if not is_local else (True if name == "ollama" else self._local_model_available())

            status = "ready"
            cooldown_rem = 0
            last_err = ""

            if not is_local and not keys:
                status = "no_key"
            elif name == "local" and not self._local_model_available():
                status = "not_downloaded"
            elif name == "ollama":
                if probe_ollama:
                    from core.ollama_manager import is_ollama_running
                    status = "ready" if is_ollama_running(timeout=0.35) else "stopped"
                else:
                    status = "ready" if (ollama_snap and ollama_snap.get("running")) else "stopped"
            else:
                # Inspect health across provider / keys / models
                with self._lock:
                    prov_entry = self._provider_health.get(name)
                    if prov_entry and now >= prov_entry.get("until", 0):
                        prov_entry = None
                    cloud_off_until = self._cloud_offline_until if not is_local else 0.0
                    key_entries = [v for k, v in self._key_health.items() if k[0] == name and now < v.get("until", 0)]
                    mod_entries = [v for k, v in self._model_health.items() if k[0] == name and now < v.get("until", 0)]

                total_keys = max(1, len(keys))
                invalid_keys = [e for e in key_entries if e["state"] == "invalid"]
                if len(invalid_keys) >= total_keys:
                    status = "invalid"
                    cooldown_rem = int(max(e["until"] - now for e in invalid_keys))
                    last_err = invalid_keys[0]["last_error"]
                elif prov_entry is not None:
                    status = "cooldown"
                    cooldown_rem = int(prov_entry["until"] - now)
                    last_err = prov_entry["last_error"]
                elif cloud_off_until > now:
                    status = "cooldown"
                    cooldown_rem = int(cloud_off_until - now)
                    last_err = "Cloud offline cooldown (auto-fallback to local)"
                elif mod_entries and len(mod_entries) >= total_keys * max(1, len(models)):
                    status = "cooldown"
                    cooldown_rem = int(min(e["until"] - now for e in mod_entries))
                    last_err = mod_entries[0]["last_error"]
                elif mod_entries:
                    # Partial degradation — still usable
                    last_err = mod_entries[0]["last_error"]

            out.append({
                "name": name,
                "has_keys": has_keys,
                "key_count": 0 if is_local else len(keys),
                "models": models,
                "status": status,
                "cooldown_remaining": max(0, cooldown_rem),
                "last_error": last_err,
                "is_local": is_local,
                "help_url": spec.get("help_url", ""),
            })
        return out

    # ── HTTP Callers ──────────────────────────────────────────────
    def _parse_retry_after(self, resp: httpx.Response) -> float | None:
        ra = resp.headers.get("retry-after") or resp.headers.get("Retry-After")
        if ra:
            try:
                return float(ra)
            except Exception:
                pass
        return None

    def _call_openai_compat(
        self,
        url: str,
        api_key: str,
        model: str,
        messages: list[dict],
        system: str,
        temperature: float,
        max_tokens: int,
        json_mode: bool,
        extra_headers: dict | None = None,
        timeout: float | None = None,
    ) -> tuple[str, int, int]:
        payload_msgs = []
        if system:
            payload_msgs.append({"role": "system", "content": system})
        payload_msgs.extend(messages)

        body: dict[str, Any] = {
            "model": model,
            "messages": payload_msgs,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if json_mode:
            body["response_format"] = {"type": "json_object"}

        headers = {"Content-Type": "application/json"}
        if api_key and api_key != "local":
            headers["Authorization"] = f"Bearer {api_key}"
        if extra_headers:
            headers.update(extra_headers)

        try:
            kwargs = {"headers": headers, "json": body}
            if timeout is not None:
                kwargs["timeout"] = timeout
            resp = self._client.post(url, **kwargs)
        except httpx.TimeoutException as e:
            raise _ProviderCallError(408, f"timeout: {e}")
        except httpx.RequestError as e:
            raise _ProviderCallError(503, f"connect error: {e}")

        if resp.status_code >= 400:
            # If json_object format is rejected by a model, retry once without response_format
            if resp.status_code == 400 and json_mode and "response_format" in resp.text.lower():
                body.pop("response_format", None)
                try:
                    resp2 = self._client.post(url, headers=headers, json=body)
                    if resp2.status_code < 400:
                        data = resp2.json()
                        txt = data["choices"][0]["message"]["content"].strip()
                        usage = data.get("usage", {})
                        return txt, int(usage.get("prompt_tokens", 0)), int(usage.get("completion_tokens", 0))
                except Exception:
                    pass
            raise _ProviderCallError(
                resp.status_code,
                f"HTTP {resp.status_code}: {resp.text[:160]}",
                self._parse_retry_after(resp),
            )

        data = resp.json()
        txt = (data.get("choices") or [{}])[0].get("message", {}).get("content", "")
        if txt is None:
            txt = ""
        usage = data.get("usage", {}) or {}
        return txt.strip(), int(usage.get("prompt_tokens", 0)), int(usage.get("completion_tokens", 0))

    def _call_gemini(
        self,
        api_key: str,
        model: str,
        messages: list[dict],
        system: str,
        temperature: float,
        max_tokens: int,
        json_mode: bool,
        image_b64: str | None = None,
        mime_type: str = "image/jpeg",
        think: bool = False,
    ) -> tuple[str, int, int]:
        contents = []
        for idx, m in enumerate(messages):
            role = "user" if m.get("role") == "user" else "model"
            parts: list[dict[str, Any]] = []
            content = m.get("content", "")
            if isinstance(content, str):
                parts.append({"text": content})
            if image_b64 and idx == len(messages) - 1 and role == "user":
                parts.append({"inline_data": {"mime_type": mime_type, "data": image_b64}})
            contents.append({"role": role, "parts": parts})

        is_modern_thinker = bool(re.search(r"gemini-(?:3|4)", (model or "").lower()))
        effective_max_tokens = max(int(max_tokens), 64) if is_modern_thinker else int(max_tokens)
        gen_cfg: dict[str, Any] = {
            "temperature": temperature,
            "maxOutputTokens": effective_max_tokens,
        }
        if json_mode:
            gen_cfg["responseMimeType"] = "application/json"
        if is_modern_thinker and not think:
            gen_cfg["thinkingConfig"] = {"thinkingLevel": "minimal"}

        body: dict[str, Any] = {
            "contents": contents,
            "generationConfig": gen_cfg,
        }
        if system:
            body["system_instruction"] = {"parts": [{"text": system}]}

        url = f"{PROVIDERS['gemini']['url']}/{model}:generateContent"
        looks_like_api_key = (
            (api_key.startswith("AQ.") and len(api_key) >= 20)
            or (api_key.startswith("AIza") and len(api_key) >= 30)
        )
        req_headers = (
            {"x-goog-api-key": api_key, "Content-Type": "application/json"}
            if looks_like_api_key
            else {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
        )

        try:
            resp = self._client.post(url, headers=req_headers, json=body)
            if not looks_like_api_key and resp.status_code in (400, 401, 403):
                raise _ProviderCallError(
                    401,
                    "Invalid key format: Gemini API Key from aistudio.google.com should start with AQ. or AIza",
                )
            if resp.status_code == 400 and "thinkingConfig" in gen_cfg:
                gen_cfg.pop("thinkingConfig", None)
                resp = self._client.post(url, headers=req_headers, json=body)
        except httpx.TimeoutException as e:
            raise _ProviderCallError(408, f"timeout: {e}")
        except httpx.RequestError as e:
            raise _ProviderCallError(503, f"connect error: {e}")

        if resp.status_code >= 400:
            raise _ProviderCallError(
                resp.status_code,
                f"HTTP {resp.status_code}: {resp.text[:160]}",
                self._parse_retry_after(resp),
            )

        data = resp.json()
        cands = data.get("candidates") or []
        if not cands:
            raise _ProviderCallError(500, "Gemini returned empty candidates")
        parts_out = cands[0].get("content", {}).get("parts", [])
        txt = "".join(
            p.get("text", "")
            for p in parts_out
            if isinstance(p, dict) and not p.get("thought")
        ).strip()
        if not txt:
            raise _ProviderCallError(
                500,
                f"Gemini returned empty text (finishReason={cands[0].get('finishReason', 'unknown')})",
            )
        meta = data.get("usageMetadata", {}) or {}
        return txt, int(meta.get("promptTokenCount", 0)), int(meta.get("candidatesTokenCount", 0))

    def _call_cohere(
        self, api_key: str, model: str, messages: list[dict], system: str, temperature: float, max_tokens: int
    ) -> tuple[str, int, int]:
        msgs = []
        if system:
            msgs.append({"role": "system", "content": system})
        msgs.extend(messages)
        body = {
            "model": model,
            "messages": msgs,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        try:
            resp = self._client.post(
                PROVIDERS["cohere"]["url"],
                headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                json=body,
            )
        except httpx.TimeoutException as e:
            raise _ProviderCallError(408, f"timeout: {e}")
        except httpx.RequestError as e:
            raise _ProviderCallError(503, f"connect error: {e}")

        if resp.status_code >= 400:
            raise _ProviderCallError(resp.status_code, f"HTTP {resp.status_code}: {resp.text[:160]}", self._parse_retry_after(resp))

        data = resp.json()
        content = data.get("message", {}).get("content", [])
        txt = "".join(c.get("text", "") for c in content if isinstance(c, dict)).strip()
        tokens = data.get("usage", {}).get("tokens", {}) or {}
        return txt, int(tokens.get("input_tokens", 0)), int(tokens.get("output_tokens", 0))

    def _call_claude(
        self, api_key: str, model: str, messages: list[dict], system: str, temperature: float, max_tokens: int
    ) -> tuple[str, int, int]:
        body: dict[str, Any] = {
            "model": model,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "messages": [{"role": m["role"], "content": m["content"]} for m in messages],
        }
        if system:
            body["system"] = system
        try:
            resp = self._client.post(
                PROVIDERS["claude"]["url"],
                headers={
                    "x-api-key": api_key,
                    "anthropic-version": "2023-06-01",
                    "Content-Type": "application/json",
                },
                json=body,
            )
        except httpx.TimeoutException as e:
            raise _ProviderCallError(408, f"timeout: {e}")
        except httpx.RequestError as e:
            raise _ProviderCallError(503, f"connect error: {e}")

        if resp.status_code >= 400:
            raise _ProviderCallError(resp.status_code, f"HTTP {resp.status_code}: {resp.text[:160]}", self._parse_retry_after(resp))

        data = resp.json()
        content = data.get("content", [])
        txt = "".join(c.get("text", "") for c in content if isinstance(c, dict)).strip()
        usage = data.get("usage", {}) or {}
        return txt, int(usage.get("input_tokens", 0)), int(usage.get("output_tokens", 0))

    def _call_local(self, messages: list[dict], system: str, temperature: float, max_tokens: int) -> tuple[str, int, int]:
        if not self._local_model_available():
            raise _ProviderCallError(404, "No local GGUF model downloaded")
        try:
            from core.local_llm import LocalLLM
            llm = LocalLLM.instance()
            last_user = messages[-1]["content"] if messages else ""
            history = messages[:-1]
            txt = llm.chat(last_user, history, system=system, temperature=temperature, max_tokens=max_tokens)
            return txt, 0, 0
        except Exception as e:
            raise _ProviderCallError(500, f"local llm error: {e}")

    def _call_ollama_native(
        self,
        model: str,
        messages: list[dict],
        system: str,
        temperature: float,
        max_tokens: int,
        json_mode: bool,
        think: bool = False,
        on_chunk=None,
        should_cancel=None,
    ) -> tuple[str, int, int]:
        from core.ollama_manager import (
            ThinkStreamFilter,
            ensure_ollama_running,
            get_ollama_base_url,
            is_ollama_running,
            strip_thinking_tags,
        )

        if not is_ollama_running(timeout=0.45):
            if not ensure_ollama_running(wait_sec=12.0):
                raise _ProviderCallError(503, "Ollama server is not running")

        url = f"{get_ollama_base_url()}/api/chat"
        payload_msgs = []
        if system:
            payload_msgs.append({"role": "system", "content": system})
        payload_msgs.extend(messages)

        m_low = model.lower()
        use_think = (
            bool(think)
            and not json_mode
            and "instruct" not in m_low
            and any(tok in m_low for tok in ("qwen3", "deepseek-r1", "qwq"))
        )
        base_ctx = int(get_setting("ollama_num_ctx", 2048) or 2048)
        num_ctx = min(base_ctx, 2048) if use_think else base_ctx
        keep_alive = get_setting("ollama_keep_alive", "5m") or "5m"
        pred_cap = max(int(max_tokens), 2048) if use_think else int(max_tokens)

        body: dict[str, Any] = {
            "model": model,
            "messages": payload_msgs,
            "stream": bool(on_chunk is not None),
            "keep_alive": keep_alive,
            "options": {
                "temperature": temperature,
                "repeat_penalty": 1.02,
                "num_ctx": num_ctx,
                "num_predict": pred_cap,
            },
        }
        if use_think:
            body["think"] = True
        if json_mode:
            body["format"] = "json"

        timeout = httpx.Timeout(connect=3.0, read=90.0 if use_think else 45.0, write=10.0, pool=3.0)

        def _do_request(req_body: dict) -> tuple[str, int, int]:
            if on_chunk is not None:
                filt = ThinkStreamFilter()
                visible_parts: list[str] = []
                p_tok = 0
                c_tok = 0
                with self._client.stream("POST", url, json=req_body, timeout=timeout) as resp:
                    if resp.status_code >= 400:
                        err_body = resp.read().decode("utf-8", errors="replace")
                        raise _ProviderCallError(
                            resp.status_code,
                            f"HTTP {resp.status_code}: {err_body[:160]}",
                            self._parse_retry_after(resp),
                        )
                    for line in resp.iter_lines():
                        if should_cancel is not None and should_cancel():
                            break
                        if not line:
                            continue
                        try:
                            chunk_data = json.loads(line)
                        except Exception:
                            continue
                        msg_obj = chunk_data.get("message") or {}
                        raw_delta = msg_obj.get("content") or ""
                        if raw_delta:
                            vis = filt.feed(raw_delta)
                            if vis:
                                visible_parts.append(vis)
                                try:
                                    on_chunk(vis)
                                except Exception:
                                    pass
                        if chunk_data.get("done"):
                            p_tok = int(chunk_data.get("prompt_eval_count") or 0)
                            c_tok = int(chunk_data.get("eval_count") or 0)
                            break
                if should_cancel is None or not should_cancel():
                    tail = filt.flush()
                    if tail:
                        visible_parts.append(tail)
                        try:
                            on_chunk(tail)
                        except Exception:
                            pass
                full_txt = strip_thinking_tags("".join(visible_parts))
                return full_txt, p_tok, c_tok

            resp = self._client.post(url, json=req_body, timeout=timeout)
            if resp.status_code >= 400:
                raise _ProviderCallError(
                    resp.status_code,
                    f"HTTP {resp.status_code}: {resp.text[:160]}",
                    self._parse_retry_after(resp),
                )
            data = resp.json()
            raw_txt = (data.get("message") or {}).get("content") or ""
            return (
                strip_thinking_tags(raw_txt),
                int(data.get("prompt_eval_count") or 0),
                int(data.get("eval_count") or 0),
            )

        try:
            return _do_request(body)
        except _ProviderCallError as e:
            # Older non-thinking models reject the "think" key with HTTP 400; retry cleanly without it
            if e.status_code == 400 and "think" in body and "think" in e.message.lower():
                retry_body = dict(body)
                retry_body.pop("think", None)
                try:
                    return _do_request(retry_body)
                except httpx.TimeoutException as te:
                    raise _ProviderCallError(408, f"timeout: {te}")
                except httpx.RequestError as re_err:
                    raise _ProviderCallError(503, f"connect error: {re_err}")
            raise
        except httpx.TimeoutException as e:
            raise _ProviderCallError(408, f"timeout: {e}")
        except httpx.RequestError as e:
            raise _ProviderCallError(503, f"connect error: {e}")

    def _dispatch(
        self,
        provider: str,
        api_key: str,
        model: str,
        messages: list[dict],
        system: str,
        temperature: float,
        max_tokens: int,
        json_mode: bool,
        think: bool = False,
        on_chunk=None,
        should_cancel=None,
    ) -> tuple[str, int, int]:
        spec = PROVIDERS[provider]
        ptype = spec["type"]
        if ptype == "openai":
            url = self._resolve_custom_urls()[0] if provider == "custom" else spec["url"]
            if not url:
                raise _ProviderCallError(400, f"{provider} endpoint URL missing")
            return self._call_openai_compat(
                url,
                api_key,
                model,
                messages,
                system,
                temperature,
                max_tokens,
                json_mode,
                extra_headers=spec.get("extra_headers"),
            )
        if ptype == "cloudflare":
            acct = get_env("CLOUDFLARE_ACCOUNT_ID", "").strip()
            url = spec["url"].format(account_id=acct)
            return self._call_openai_compat(url, api_key, model, messages, system, temperature, max_tokens, json_mode)
        if ptype == "ollama":
            return self._call_ollama_native(
                model=model,
                messages=messages,
                system=system,
                temperature=temperature,
                max_tokens=max_tokens,
                json_mode=json_mode,
                think=think,
                on_chunk=on_chunk,
                should_cancel=should_cancel,
            )
        if ptype == "gemini":
            return self._call_gemini(api_key, model, messages, system, temperature, max_tokens, json_mode, think=think)
        if ptype == "cohere":
            return self._call_cohere(api_key, model, messages, system, temperature, max_tokens)
        if ptype == "claude":
            return self._call_claude(api_key, model, messages, system, temperature, max_tokens)
        if ptype == "local":
            return self._call_local(messages, system, temperature, max_tokens)
        raise _ProviderCallError(500, f"Unsupported provider type: {ptype}")

    # ── Core Completion with 3-Level Auto-Failover & Strict Lock ──
    def complete(
        self,
        messages: list[dict],
        system: str = "",
        temperature: float = 0.7,
        max_tokens: int = 300,
        json_mode: bool = False,
        preferred_provider: str | None = None,
        think: bool = False,
        on_chunk=None,
        should_cancel=None,
    ) -> str:
        active = preferred_provider or get_setting("llm_provider", "auto")
        if active == "off":
            raise LLMDisabledError("LLM is set to Zero-LLM (OFF) mode.")

        strict_lock = (
            preferred_provider is None
            and active not in ("auto", "", None, "off")
            and bool(get_setting("llm_strict_provider", False))
        )
        order = self._provider_order(
            None if active in ("auto", "", None) else active,
            strict=strict_lock,
        )
        errors: list[str] = []
        consecutive_cloud_connect_errors = 0

        def _try_call(provider: str, key_idx: int, api_key: str, model: str) -> str:
            t_call0 = time.perf_counter()
            text, p_tok, c_tok = self._dispatch(
                provider, api_key, model, messages, system, temperature, max_tokens, json_mode,
                think=think, on_chunk=on_chunk, should_cancel=should_cancel,
            )
            dur_s = max(0.001, time.perf_counter() - t_call0)
            if should_cancel is not None and should_cancel():
                return text or ""
            if not text:
                raise _ProviderCallError(500, "Empty completion")

            if on_chunk is not None and provider != "ollama":
                try:
                    on_chunk(text)
                except Exception:
                    pass

            if p_tok == 0:
                p_tok = _approx_tokens(system + "".join(str(m.get("content", "")) for m in messages))
            if c_tok == 0:
                c_tok = _approx_tokens(text)

            self._record_api_usage(
                provider,
                p_tok,
                c_tok,
                model=model,
                duration_sec=dur_s,
                key_idx=key_idx,
            )
            with self._lock:
                if not PROVIDERS.get(provider, {}).get("is_local"):
                    self._cloud_offline_until = 0.0
                self._last_route = {
                    "provider": provider,
                    "model": model,
                    "key_idx": key_idx,
                    "ts": time.time(),
                }
            log(f"[LLM] {provider}/{model} ({mask_secret(api_key) or 'local'}) ok | {p_tok}+{c_tok} tok", "DEBUG")
            return text

        for provider in order:
            if should_cancel is not None and should_cancel():
                return ""
            is_cloud = not PROVIDERS[provider].get("is_local")
            if is_cloud and not self._is_provider_healthy(provider):
                continue
            if provider == "local" and not self._local_model_available():
                continue

            keys = self.get_keys(provider)
            if not keys:
                continue

            models = self.get_models(provider)
            if not models:
                continue
            if provider == "ollama" and think and not json_mode:
                r_mod = (get_setting("ollama_reasoning_model", "qwen3:4b") or "qwen3:4b").strip()
                if r_mod:
                    models = [r_mod] + [m for m in models if m != r_mod]

            saw_missing_404 = False
            saw_non_404 = False
            healthy_key_pair: tuple[int, str] | None = None
            break_provider = False

            # Model-first across backup keys: try top model on Key 1 -> Key 2 -> ... before dropping to Model 2
            for model in models:
                if should_cancel is not None and should_cancel():
                    return ""
                for key_idx, api_key in enumerate(keys):
                    if should_cancel is not None and should_cancel():
                        return ""
                    if not self._is_key_healthy(provider, key_idx):
                        continue
                    if not self._is_model_healthy(provider, key_idx, model):
                        continue

                    try:
                        out = _try_call(provider, key_idx, api_key, model)
                        return out
                    except _ProviderCallError as e:
                        self._mark_failure(provider, key_idx, model, e)
                        err_short = f"{provider}/{model}: {e.message[:60]}"
                        errors.append(err_short)
                        log(f"[LLM] failover from {err_short}", "DEBUG")
                        msg_l = (e.message or "").lower()
                        is_conn_err = (e.status_code == 503 and "connect error" in msg_l)
                        is_timeout_err = (e.status_code == 408 and "timeout" in msg_l)
                        if is_cloud and (is_conn_err or is_timeout_err):
                            saw_non_404 = True
                            if is_conn_err:
                                consecutive_cloud_connect_errors += 1
                                if consecutive_cloud_connect_errors >= 2:
                                    with self._lock:
                                        self._cloud_offline_until = time.time() + 20.0
                            break_provider = True
                            break
                        if is_cloud:
                            consecutive_cloud_connect_errors = 0
                        is_missing = (e.status_code == 404 or any(w in msg_l for w in ("not found", "deprecated", "decommissioned", "does not exist", "model_not_found")))
                        if is_missing and self._is_key_healthy(provider, key_idx):
                            saw_missing_404 = True
                            if healthy_key_pair is None:
                                healthy_key_pair = (key_idx, api_key)
                        else:
                            saw_non_404 = True
                    except Exception as e:
                        saw_non_404 = True
                        ce = _ProviderCallError(500, str(e))
                        self._mark_failure(provider, key_idx, model, ce)
                        errors.append(f"{provider}/{model}: {str(e)[:60]}")
                if break_provider:
                    break

            # 404 Auto-Heal: if ALL attempts failed only with stale/deprecated 404 models, refresh live /models once
            now = time.time()
            if (
                not PROVIDERS[provider].get("is_local")
                and saw_missing_404
                and not saw_non_404
                and healthy_key_pair is not None
                and (now - self._auto_heal_ts.get(provider, 0.0)) > 600.0
            ):
                self._auto_heal_ts[provider] = now
                hk_idx, hk_val = healthy_key_pair
                try:
                    live_models = self.fetch_provider_models(provider, api_key=hk_val, force_refresh=True)
                except Exception:
                    live_models = []
                unseen = [m for m in live_models if m not in models][:3]
                for fresh_mod in unseen:
                    try:
                        out = _try_call(provider, hk_idx, hk_val, fresh_mod)
                        self.set_models(provider, ([fresh_mod] + [m for m in live_models if m != fresh_mod])[:6])
                        return out
                    except Exception as e_heal:
                        errors.append(f"{provider}/{fresh_mod}: {str(e_heal)[:50]}")

        raise RuntimeError("All LLM providers failed: " + " | ".join(errors[:5]))

    def _call_ollama_vision(
        self, model: str, prompt: str, image_b64: str, max_tokens: int = 1024
    ) -> tuple[str, int, int]:
        from core.ollama_manager import get_ollama_base_url, strip_thinking_tags

        url = f"{get_ollama_base_url()}/api/chat"
        keep_alive = get_setting("ollama_keep_alive", "5m") or "5m"
        body = {
            "model": model,
            "messages": [{"role": "user", "content": prompt, "images": [image_b64]}],
            "stream": False,
            "keep_alive": keep_alive,
            "options": {"temperature": 0.2, "num_predict": int(max_tokens)},
        }
        timeout = httpx.Timeout(connect=3.0, read=60.0, write=15.0, pool=3.0)
        resp = self._client.post(url, json=body, timeout=timeout)
        if resp.status_code >= 400:
            raise _ProviderCallError(
                resp.status_code,
                f"HTTP {resp.status_code}: {resp.text[:160]}",
                self._parse_retry_after(resp),
            )
        data = resp.json()
        txt = strip_thinking_tags((data.get("message") or {}).get("content") or "").strip()
        if not txt:
            raise _ProviderCallError(500, "Empty Ollama vision completion")
        p_tok = int(data.get("prompt_eval_count") or 0)
        c_tok = int(data.get("eval_count") or 0)
        return txt, p_tok, c_tok

    # ── Vision Completion with Failover ───────────────────────────
    def vision(self, image_b64: str, prompt: str, mime_type: str = "image/jpeg", max_tokens: int = 1024) -> str:
        active = get_setting("llm_provider", "auto")
        if active == "off":
            raise LLMDisabledError("LLM is set to Zero-LLM (OFF) mode.")

        ollama_vision_models: list[str] = []
        try:
            from core.ollama_manager import get_installed_vision_models, is_ollama_running

            if is_ollama_running(timeout=0.4):
                ollama_vision_models = get_installed_vision_models(timeout=0.8)
        except Exception:
            ollama_vision_models = []

        vision_order = ["gemini", "groq", "xai", "openrouter", "openai"]
        strict_lock = (
            active not in ("auto", "off", "", None)
            and bool(get_setting("llm_strict_provider", False))
        )
        if strict_lock:
            vision_order = [active] if (active == "ollama" or active in vision_order) else []
        elif ollama_vision_models:
            if active == "ollama":
                vision_order = ["ollama"] + vision_order
            else:
                vision_order = vision_order + ["ollama"]
        elif active in vision_order:
            vision_order = [active] + [p for p in vision_order if p != active]

        errors: list[str] = []
        for provider in vision_order:
            if provider == "ollama":
                for model in ollama_vision_models:
                    if not self._is_model_healthy("ollama", 0, model):
                        continue
                    try:
                        t_v0 = time.perf_counter()
                        txt, p_tok, c_tok = self._call_ollama_vision(
                            model, prompt, image_b64, max_tokens=max_tokens
                        )
                        self._record_api_usage(
                            "ollama",
                            p_tok or 400,
                            c_tok or _approx_tokens(txt),
                            model=model,
                            duration_sec=max(0.001, time.perf_counter() - t_v0),
                            key_idx=0,
                        )
                        log(f"[Vision] ollama/{model} ok", "DEBUG")
                        return txt
                    except _ProviderCallError as e:
                        self._mark_failure("ollama", 0, model, e)
                        errors.append(f"ollama/{model}: {e.message[:60]}")
                    except Exception as e:
                        errors.append(f"ollama/{model}: {str(e)[:60]}")
                continue

            keys = self.get_keys(provider)
            models = PROVIDERS[provider].get("vision_models", [])
            if not keys or not models:
                continue

            for key_idx, api_key in enumerate(keys):
                if not self._is_key_healthy(provider, key_idx):
                    continue
                for model in models:
                    if not self._is_model_healthy(provider, key_idx, model):
                        continue
                    try:
                        t_v0 = time.perf_counter()
                        if provider == "gemini":
                            txt, p_tok, c_tok = self._call_gemini(
                                api_key,
                                model,
                                [{"role": "user", "content": prompt}],
                                system="",
                                temperature=0.2,
                                max_tokens=max_tokens,
                                json_mode=False,
                                image_b64=image_b64,
                                mime_type=mime_type,
                            )
                        else:
                            spec = PROVIDERS[provider]
                            msgs = [{
                                "role": "user",
                                "content": [
                                    {"type": "image_url", "image_url": {"url": f"data:{mime_type};base64,{image_b64}"}},
                                    {"type": "text", "text": prompt},
                                ],
                            }]
                            body = {
                                "model": model,
                                "messages": msgs,
                                "max_tokens": max_tokens,
                                "temperature": 0.2,
                            }
                            headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
                            headers.update(spec.get("extra_headers", {}))
                            resp = self._client.post(spec["url"], headers=headers, json=body)
                            if resp.status_code >= 400:
                                raise _ProviderCallError(
                                    resp.status_code,
                                    f"HTTP {resp.status_code}: {resp.text[:160]}",
                                    self._parse_retry_after(resp),
                                )
                            data = resp.json()
                            txt = _extract_openai_message_text(data)
                            if not txt:
                                raise _ProviderCallError(502, "Empty vision response content")
                            usage = data.get("usage", {}) or {}
                            p_tok = int(usage.get("prompt_tokens", 0))
                            c_tok = int(usage.get("completion_tokens", 0))

                        self._record_api_usage(
                            provider,
                            p_tok or 400,
                            c_tok or _approx_tokens(txt),
                            model=model,
                            duration_sec=max(0.001, time.perf_counter() - t_v0),
                            key_idx=key_idx,
                        )
                        log(f"[Vision] {provider}/{model} ok", "DEBUG")
                        return txt
                    except _ProviderCallError as e:
                        self._mark_failure(provider, key_idx, model, e)
                        errors.append(f"{provider}/{model}: {e.message[:60]}")
                        if not self._is_key_healthy(provider, key_idx):
                            break
                    except Exception as e:
                        errors.append(f"{provider}/{model}: {str(e)[:60]}")

        raise RuntimeError("Vision failed across providers: " + " | ".join(errors[:4]))

    # ── Single-Provider Ping Test (UI TEST button) ────────────────
    def test_provider(self, provider: str) -> tuple[bool, str]:
        if provider not in PROVIDERS:
            return False, f"Unknown provider: {provider}"
        self.reset_cooldowns(provider)

        if provider == "local" and not self._local_model_available():
            return False, "No local GGUF downloaded"

        keys = self.get_keys(provider)
        if not keys:
            return False, "No API key set"

        models = self.get_models(provider)
        if not models:
            return False, "No models configured"

        last_err = "Failed"
        for key_idx, api_key in enumerate(keys):
            for model in models:
                try:
                    txt, _, _ = self._dispatch(
                        provider,
                        api_key,
                        model,
                        [{"role": "user", "content": "Reply with OK"}],
                        system="",
                        temperature=0.0,
                        max_tokens=8,
                        json_mode=False,
                    )
                    return True, f"OK via {model} ({mask_secret(api_key) or 'local'}): {txt[:30]}"
                except _ProviderCallError as e:
                    self._mark_failure(provider, key_idx, model, e)
                    last_err = e.message[:100]
                except Exception as e:
                    last_err = str(e)[:100]
        return False, last_err


_router_lock = Lock()
_router_instance: LLMRouter | None = None


def get_router() -> LLMRouter:
    global _router_instance
    if _router_instance is None:
        with _router_lock:
            if _router_instance is None:
                _router_instance = LLMRouter()
    return _router_instance
