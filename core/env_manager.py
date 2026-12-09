# -*- coding: utf-8 -*-
"""
Algora 2.0 — .env & DPAPI Encrypted Secret Vault Manager (mtime-cached, thread-safe)
- Encrypts API keys/tokens on disk via Windows DPAPI (CurrentUser CryptProtectData)
- Keeps decrypted secrets in RAM cache only (never exposes plaintext secrets in os.environ)
- Parses comma-separated backup keys and masks secrets cleanly
"""

import base64
import os
from pathlib import Path
import re
from threading import Lock

from config import ENV_PATH

ENV_FILE = Path(ENV_PATH)

_DPAPI_PREFIX = "ENC:dpapi:"
_DPAPI_DESC = "ALGORA2"

_EXPLICIT_SECRET_KEYS = frozenset({
    "GROQ_API_KEY",
    "GEMINI_API_KEY",
    "XAI_API_KEY",
    "GROK_API_KEY",
    "OPENROUTER_API_KEY",
    "CEREBRAS_API_KEY",
    "MISTRAL_API_KEY",
    "NVIDIA_API_KEY",
    "CLOUDFLARE_API_KEY",
    "COHERE_API_KEY",
    "OPENAI_API_KEY",
    "DEEPSEEK_API_KEY",
    "CUSTOM_LLM_API_KEY",
    "CLAUDE_API_KEY",
    "ANTHROPIC_API_KEY",
    "TOGETHER_API_KEY",
    "NEWS_API_KEY",
})

_lock = Lock()
_cache_path: str = ""
_cache_mtime_ns: int = -1
_cache_data: dict[str, str] = {}


def is_secret_key(key: str) -> bool:
    """Return True when an env key holds sensitive credentials."""
    k = (key or "").strip().upper()
    if not k:
        return False
    if k in _EXPLICIT_SECRET_KEYS:
        return True
    return k.endswith(("_API_KEY", "_SECRET", "_TOKEN", "_PASSWORD"))


def _dpapi_available() -> bool:
    try:
        import win32crypt  # noqa: F401
        return True
    except Exception:
        return False


def _dpapi_encrypt(plaintext: str) -> str:
    if not plaintext:
        return ""
    if plaintext.startswith(_DPAPI_PREFIX):
        return plaintext
    try:
        import win32crypt
        blob = win32crypt.CryptProtectData(
            plaintext.encode("utf-8"),
            _DPAPI_DESC,
            None,
            None,
            None,
            0,
        )
        encoded = base64.b64encode(blob).decode("ascii")
        return f"{_DPAPI_PREFIX}{encoded}"
    except Exception:
        return plaintext


def _dpapi_decrypt(stored: str) -> str:
    if not stored:
        return ""
    if not stored.startswith(_DPAPI_PREFIX):
        return stored
    payload = stored[len(_DPAPI_PREFIX):].strip()
    if not payload:
        return ""
    try:
        import win32crypt
        blob = base64.b64decode(payload.encode("ascii"))
        _, plain_bytes = win32crypt.CryptUnprotectData(blob, None, None, None, 0)
        return plain_bytes.decode("utf-8")
    except Exception:
        return ""


def _strip_quotes(val: str) -> str:
    v = val.strip()
    if len(v) >= 2 and ((v[0] == '"' and v[-1] == '"') or (v[0] == "'" and v[-1] == "'")):
        return v[1:-1].strip()
    return v


def _atomic_write_env(target: Path, text: str):
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(f"{target.name}.{os.getpid()}.tmp")
    try:
        tmp.write_text(text, encoding="utf-8")
        os.replace(tmp, target)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass


def read_env() -> dict[str, str]:
    """Parse .env file → dict, decrypting DPAPI secrets into RAM only."""
    global _cache_path, _cache_mtime_ns, _cache_data
    with _lock:
        path_key = str(ENV_FILE)
        if not ENV_FILE.exists():
            _cache_path = path_key
            _cache_mtime_ns = -1
            _cache_data = {}
            return {}
        try:
            mtime_ns = ENV_FILE.stat().st_mtime_ns
        except OSError:
            return dict(_cache_data)

        if path_key == _cache_path and mtime_ns == _cache_mtime_ns and _cache_data is not None:
            return dict(_cache_data)

        out: dict[str, str] = {}
        try:
            with open(ENV_FILE, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith("#") or "=" not in line:
                        continue
                    k, v = line.split("=", 1)
                    key_clean = k.strip()
                    raw_val = _strip_quotes(v)
                    if raw_val.startswith(_DPAPI_PREFIX):
                        out[key_clean] = _dpapi_decrypt(raw_val)
                        # Never keep opaque ciphertext or plaintext secret in process env
                        if is_secret_key(key_clean) and os.environ.get(key_clean, "").startswith(_DPAPI_PREFIX):
                            os.environ.pop(key_clean, None)
                    else:
                        out[key_clean] = raw_val
        except Exception:
            return dict(_cache_data)

        _cache_path = path_key
        _cache_mtime_ns = mtime_ns
        _cache_data = out
        return dict(out)


def invalidate_env_cache():
    """Force re-read of .env on next access."""
    global _cache_mtime_ns
    with _lock:
        _cache_mtime_ns = -1


def update_env(key: str, value: str):
    """Update or add a key in .env atomically, encrypting secrets with Windows DPAPI on disk."""
    global _cache_mtime_ns
    clean_val = (value or "").strip()
    secret = is_secret_key(key)
    disk_val = _dpapi_encrypt(clean_val) if (secret and clean_val) else clean_val

    with _lock:
        lines = ENV_FILE.read_text(encoding="utf-8").splitlines() if ENV_FILE.exists() else []
        pattern = re.compile(rf"^{re.escape(key)}\s*=.*$")
        found = False
        new_lines = []

        for line in lines:
            if pattern.match(line.strip()):
                new_lines.append(f"{key}={disk_val}")
                found = True
            else:
                new_lines.append(line)

        if not found:
            new_lines.append(f"{key}={disk_val}")

        _atomic_write_env(ENV_FILE, "\n".join(new_lines) + "\n")
        if secret:
            # Keep secret out of os.environ so child processes cannot inspect API keys
            os.environ.pop(key, None)
        else:
            os.environ[key] = clean_val
        _cache_mtime_ns = -1


def migrate_plaintext_secrets() -> int:
    """Encrypt any plaintext API secrets already stored in .env in-place via DPAPI."""
    global _cache_mtime_ns
    if not _dpapi_available() or not ENV_FILE.exists():
        return 0

    migrated = 0
    with _lock:
        if not ENV_FILE.exists():
            return 0
        lines = ENV_FILE.read_text(encoding="utf-8").splitlines()
        new_lines = []
        changed = False
        for line in lines:
            stripped = line.strip()
            if not stripped or stripped.startswith("#") or "=" not in stripped:
                new_lines.append(line)
                continue
            k, v = stripped.split("=", 1)
            key_clean = k.strip()
            raw_val = _strip_quotes(v)
            if is_secret_key(key_clean) and raw_val and not raw_val.startswith(_DPAPI_PREFIX):
                enc = _dpapi_encrypt(raw_val)
                if enc.startswith(_DPAPI_PREFIX):
                    new_lines.append(f"{key_clean}={enc}")
                    os.environ.pop(key_clean, None)
                    migrated += 1
                    changed = True
                    continue
            if is_secret_key(key_clean) and raw_val.startswith(_DPAPI_PREFIX):
                os.environ.pop(key_clean, None)
            new_lines.append(line)

        if changed:
            _atomic_write_env(ENV_FILE, "\n".join(new_lines) + "\n")
            _cache_mtime_ns = -1
    return migrated


def get_storage_security_info() -> dict:
    """Return vault encryption method, path, and count of configured secret keys."""
    dpapi_ok = _dpapi_available()
    env_map = read_env()
    secret_count = sum(1 for k, v in env_map.items() if is_secret_key(k) and bool((v or "").strip()))
    return {
        "encrypted": dpapi_ok,
        "method": "Windows DPAPI (CurrentUser)" if dpapi_ok else "Local .env",
        "path": str(ENV_FILE),
        "secret_count": secret_count,
    }


def get_env(key: str, default: str = "") -> str:
    """Read current value in RAM (file > os.environ > default)."""
    file_data = read_env()
    if key in file_data and file_data[key]:
        return file_data[key]
    env_val = os.environ.get(key, "")
    if env_val:
        return _dpapi_decrypt(env_val) if env_val.startswith(_DPAPI_PREFIX) else env_val
    return default


def get_env_list(key: str, default: str = "") -> list[str]:
    """Read a comma/semicolon/newline-separated env variable into a clean list of unique items."""
    raw = get_env(key, default)
    if not raw:
        return []
    items = []
    seen = set()
    for part in re.split(r"[\n,;]+", raw):
        cleaned = _strip_quotes(part)
        if cleaned and cleaned not in seen:
            seen.add(cleaned)
            items.append(cleaned)
    return items


def mask_secret(val: str) -> str:
    """Mask API keys/tokens safely before any logging or display."""
    if not val:
        return ""
    s = val.strip()
    if len(s) <= 8:
        return "***"
    return f"{s[:4]}...{s[-4:]}"


def reload_keys_into_module():
    """Invalidate env cache and reset router health if loaded."""
    invalidate_env_cache()
    try:
        from core.llm_router import get_router
        get_router().reset_cooldowns()
    except Exception:
        pass
