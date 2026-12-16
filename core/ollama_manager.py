# -*- coding: utf-8 -*-
"""
A.L.G.O.R.A 2.0 — Crash-Proof Local GPU AI & Hybrid Reasoning Manager
Manages Ollama daemon lifecycle cleanly across PCs, supports custom OLLAMA_MODELS
storage via .env, enforces VRAM-safe defaults, provides 1-click VRAM unload,
and routes between Fast Mode vs Deep Reasoning Mode without extra LLM calls.
"""

import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time

import httpx

SAFE_OLLAMA_ENV: dict[str, str] = {
    "OLLAMA_FLASH_ATTENTION": "1",
    "OLLAMA_KV_CACHE_TYPE": "q8_0",
    "OLLAMA_MAX_LOADED_MODELS": "1",
    "OLLAMA_NUM_PARALLEL": "1",
    "OLLAMA_KEEP_ALIVE": "5m",
}


def resolve_ollama_models_dir() -> str | None:
    """Resolve custom Ollama models folder from env/.env, legacy D:\\OllamaModels if present, else None (Ollama default)."""
    env_val = (os.getenv("OLLAMA_MODELS", "") or "").strip()
    if not env_val:
        try:
            from core.env_manager import get_env
            env_val = (get_env("OLLAMA_MODELS", "") or "").strip()
        except Exception:
            env_val = ""
    if env_val:
        return env_val
    legacy_dir = r"D:\OllamaModels"
    if os.path.isdir(legacy_dir):
        return legacy_dir
    return None

_REASONING_PHRASES_MULTI = (
    "step by step",
    "ধাপে ধাপে",
    "compare koro",
    "solve koro",
    "debug koro",
    "think kore",
    "chinta kore",
)

_REASONING_WORDS_BN = (
    "ব্যাখ্যা",
    "বিস্তারিত",
    "সমাধান",
    "প্রমাণ",
    "ডিবাগ",
)

_BN_REASON_RE = re.compile(
    r"(?<![\w\u0980-\u09FF])(?:"
    + "|".join(re.escape(w) for w in _REASONING_WORDS_BN)
    + r")(?![\w\u0980-\u09FF])"
)

_REASONING_WORDS_ASCII = (
    "explain",
    "prove",
    "debug",
    "algorithm",
    "complexity",
    "analyze",
    "analyse",
    "reasoning",
    "solve",
    "optimize",
    "architecture",
    "bujhiye",
    "bistaritho",
)

_ASCII_REASON_RE = re.compile(
    r"\b(?:" + "|".join(re.escape(w) for w in _REASONING_WORDS_ASCII) + r")\b",
    re.IGNORECASE,
)

_TECH_REASONING_RE = re.compile(
    r"(?<![\w\u0980-\u09FF])(?:why|keno|কেন)(?![\w\u0980-\u09FF])",
    re.IGNORECASE,
)

_TECH_CUES = (
    "code", "error", "bug", "python", "java", "c++", "sql", "math",
    "equation", "proof", "gil", "o(", "recursion", "thread", "memory",
    "কোড", "এরর", "পাইথন", "গণিত", "অ্যালগরিদম",
)


def get_ollama_base_url() -> str:
    """Return normalized local Ollama HTTP base URL."""
    raw = (os.getenv("OLLAMA_HOST", "") or "").strip()
    if not raw:
        return "http://127.0.0.1:11434"
    if not raw.startswith(("http://", "https://")):
        raw = f"http://{raw}"
    raw = raw.rstrip("/")
    if raw.startswith("http://0.0.0.0"):
        raw = raw.replace("http://0.0.0.0", "http://127.0.0.1", 1)
    if ":" not in raw.split("//", 1)[1]:
        raw = f"{raw}:11434"
    return raw


def find_ollama_exe() -> str | None:
    """Locate ollama.exe on PATH, portable D:\\Ollama, or standard install paths."""
    found = shutil.which("ollama")
    if found and os.path.isfile(found):
        return found
    candidates = [
        r"D:\Ollama\ollama.exe",
        os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Ollama", "ollama.exe"),
        os.path.join(os.environ.get("ProgramFiles", ""), "Ollama", "ollama.exe"),
    ]
    for cand in candidates:
        if cand and os.path.isfile(cand):
            return cand
    return None


def is_ollama_running(timeout: float = 0.6) -> bool:
    """Check if local Ollama server is reachable."""
    try:
        resp = httpx.get(f"{get_ollama_base_url()}/api/tags", timeout=timeout)
        return resp.status_code == 200
    except Exception:
        return False


def list_disk_installed_models(extra_dirs: list[str] | None = None) -> list[str]:
    """Scan local Ollama manifests on disk (<1ms) so installed models show even when daemon is stopped."""
    dirs: list[str] = []
    seen_dirs: set[str] = set()
    candidates = [resolve_ollama_models_dir(), os.path.join(os.path.expanduser("~"), ".ollama", "models")]
    for ed in (extra_dirs or []):
        if ed:
            candidates.extend([ed, os.path.join(ed, "models")])
    for cand in candidates:
        if cand:
            norm = os.path.normcase(os.path.abspath(cand))
            if norm not in seen_dirs and os.path.isdir(cand):
                seen_dirs.add(norm)
                dirs.append(cand)

    found: list[str] = []
    seen_models: set[str] = set()
    for base in dirs:
        mf_root = os.path.join(base, "manifests")
        if not os.path.isdir(mf_root):
            continue
        try:
            for root, _dirs, files in os.walk(mf_root):
                for fname in files:
                    rel = os.path.relpath(os.path.join(root, fname), mf_root)
                    parts = [p for p in rel.replace("\\", "/").split("/") if p]
                    if len(parts) >= 4:
                        namespace = parts[-3]
                        model = parts[-2]
                        tag = parts[-1]
                        name = f"{model}:{tag}" if namespace == "library" else f"{namespace}/{model}:{tag}"
                    elif len(parts) == 3:
                        name = f"{parts[-2]}:{parts[-1]}"
                    else:
                        continue
                    if name and name not in seen_models:
                        seen_models.add(name)
                        found.append(name)
        except Exception:
            continue
    return sorted(found)


def list_installed_models(timeout: float = 1.2) -> list[str]:
    """Return installed local Ollama model names (live HTTP merged with on-disk manifests)."""
    out: list[str] = []
    seen: set[str] = set()
    try:
        resp = httpx.get(f"{get_ollama_base_url()}/api/tags", timeout=timeout)
        if resp.status_code == 200:
            for m in resp.json().get("models") or []:
                name = str(m.get("name", "")).strip()
                if name and name not in seen:
                    seen.add(name)
                    out.append(name)
    except Exception:
        pass
    for disk_m in list_disk_installed_models():
        if disk_m not in seen:
            seen.add(disk_m)
            out.append(disk_m)
    return out


_VISION_MODEL_TOKENS = ("vl", "llava", "vision", "minicpm-v", "moondream", "bakllava", "gemma3")


def get_installed_vision_models(timeout: float = 1.2) -> list[str]:
    """Return installed local Ollama multimodal vision models (excluding text-only models)."""
    return [
        name
        for name in list_installed_models(timeout=timeout)
        if any(tok in name.lower() for tok in _VISION_MODEL_TOKENS)
    ]


def get_running_models(timeout: float = 1.0) -> list[dict]:
    """Return currently loaded models in VRAM/RAM with GPU percentage."""
    try:
        resp = httpx.get(f"{get_ollama_base_url()}/api/ps", timeout=timeout)
        if resp.status_code != 200:
            return []
        out: list[dict] = []
        for m in resp.json().get("models") or []:
            name = str(m.get("name") or m.get("model") or "").strip()
            if not name:
                continue
            size_b = int(m.get("size") or 0)
            vram_b = int(m.get("size_vram") or 0)
            size_mb = round(size_b / (1024 * 1024), 1)
            vram_mb = round(vram_b / (1024 * 1024), 1)
            gpu_pct = int(round((vram_b / size_b) * 100)) if size_b > 0 else 0
            out.append({
                "name": name,
                "size_vram_mb": vram_mb,
                "size_mb": size_mb,
                "gpu_pct": gpu_pct,
            })
        return out
    except Exception:
        return []


def ensure_ollama_running(wait_sec: float = 12.0) -> bool:
    """Start headless `ollama serve` with VRAM-safe env vars if not already active."""
    if is_ollama_running(timeout=0.5):
        return True
    exe = find_ollama_exe()
    if not exe:
        return False

    env = os.environ.copy()
    models_dir = resolve_ollama_models_dir()
    if models_dir:
        try:
            os.makedirs(models_dir, exist_ok=True)
        except Exception:
            pass
        env["OLLAMA_MODELS"] = models_dir

    for k, v in SAFE_OLLAMA_ENV.items():
        env.setdefault(k, v)
        if not env.get(k):
            env[k] = v

    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    try:
        subprocess.Popen(
            [exe, "serve"],
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            stdin=subprocess.DEVNULL,
            close_fds=True,
            creationflags=flags,
        )
    except Exception:
        return False

    deadline = time.monotonic() + max(1.0, float(wait_sec))
    while time.monotonic() < deadline:
        if is_ollama_running(timeout=0.6):
            return True
        time.sleep(0.35)
    return False


def unload_all_models() -> tuple[bool, str]:
    """Immediately unload all Ollama models from VRAM/RAM (keep_alive=0)."""
    if not is_ollama_running(timeout=0.6):
        return True, "GPU VRAM is already free (Ollama idle)."

    running = get_running_models(timeout=1.0)
    if not running:
        return True, "GPU VRAM is already free (0 models loaded)."

    base = get_ollama_base_url()
    unloaded: list[str] = []
    errors: list[str] = []
    for entry in running:
        name = entry["name"]
        try:
            resp = httpx.post(
                f"{base}/api/generate",
                json={"model": name, "prompt": "", "keep_alive": 0, "stream": False},
                timeout=6.0,
            )
            if resp.status_code < 400:
                unloaded.append(name)
            else:
                errors.append(f"{name} (HTTP {resp.status_code})")
        except Exception as e:
            errors.append(f"{name} ({str(e)[:40]})")

    if unloaded and not errors:
        return True, f"Freed GPU VRAM: unloaded {', '.join(unloaded)}."
    if unloaded:
        return True, f"Unloaded {', '.join(unloaded)}; errors: {', '.join(errors)}"
    return False, f"Could not unload model(s): {', '.join(errors)}"


def needs_reasoning(user_text: str, mode: str = "auto") -> bool:
    """Decide whether to enable hybrid thinking mode (`think=True`) at zero token cost."""
    m = (mode or "auto").strip().lower()
    if m == "fast":
        return False
    if m == "deep":
        return True

    t = (user_text or "").strip()
    if not t:
        return False
    tl = t.lower()

    if any(p in tl for p in _REASONING_PHRASES_MULTI):
        return True
    if _BN_REASON_RE.search(t):
        return True
    if _ASCII_REASON_RE.search(tl):
        return True
    if _TECH_REASONING_RE.search(t) and any(cue in tl for cue in _TECH_CUES):
        return True
    # Code snippets or analytical multi-sentence questions benefit from reasoning
    if "```" in t or ("def " in tl and ":" in t) or ("traceback" in tl):
        return True
    if len(t) > 180 and "?" in t:
        return True
    return False


def strip_thinking_tags(text: str) -> str:
    """Remove `<think>...</think>` blocks and any dangling unclosed `<think>` tail cleanly."""
    if not text:
        return ""
    cleaned = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL | re.IGNORECASE)
    cleaned = re.sub(r"<think>.*$", "", cleaned, flags=re.DOTALL | re.IGNORECASE)
    return cleaned.strip()


class ThinkStreamFilter:
    """Incremental state-machine filter that strips `<think>...</think>` blocks during streaming."""

    def __init__(self):
        self._buf = ""
        self._in_think = False

    def _suffix_prefix_len(self, text_low: str, tag: str) -> int:
        max_len = min(len(text_low), len(tag) - 1)
        for length in range(max_len, 0, -1):
            if text_low.endswith(tag[:length]):
                return length
        return 0

    def feed(self, delta: str) -> str:
        """Accept a streamed text chunk and return only safe visible characters."""
        if not delta:
            return ""
        self._buf += delta
        out_parts: list[str] = []

        while self._buf:
            low = self._buf.lower()
            if not self._in_think:
                idx = low.find("<think>")
                if idx != -1:
                    if idx > 0:
                        out_parts.append(self._buf[:idx])
                    self._buf = self._buf[idx + 7:]
                    self._in_think = True
                    continue
                keep = self._suffix_prefix_len(low, "<think>")
                if keep:
                    emit = self._buf[:-keep]
                    self._buf = self._buf[-keep:]
                    if emit:
                        out_parts.append(emit)
                    break
                out_parts.append(self._buf)
                self._buf = ""
            else:
                idx = low.find("</think>")
                if idx != -1:
                    self._buf = self._buf[idx + 8:]
                    self._in_think = False
                    # Trim single leading newline immediately after closing think tag
                    if self._buf.startswith("\n"):
                        self._buf = self._buf[1:]
                    continue
                keep = self._suffix_prefix_len(low, "</think>")
                self._buf = self._buf[-keep:] if keep else ""
                break

        return "".join(out_parts)

    def flush(self) -> str:
        """Flush trailing buffer at end of stream without leaking partial/unclosed think tags."""
        if self._in_think or not self._buf:
            self._buf = ""
            return ""
        low = self._buf.lower()
        if self._suffix_prefix_len(low, "<think>") == len(self._buf):
            self._buf = ""
            return ""
        out = self._buf
        self._buf = ""
        return out


# ─────────────────────────────────────────────────────────────────
# 1-Click Ollama Installer & Streaming Model Pull (0 Cloud Tokens)
# ─────────────────────────────────────────────────────────────────
RECOMMENDED_OLLAMA_MODELS: list[dict] = [
    {
        "name": "qwen3:4b-instruct-2507-q4_K_M",
        "size": "~2.5 GB",
        "size_gb": 2.5,
        "tier": "4GB+ GPU",
        "desc": "Best fast Bangla & English",
        "vision": False,
    },
    {
        "name": "qwen2.5:3b",
        "size": "~1.9 GB",
        "size_gb": 1.9,
        "tier": "8GB+ RAM",
        "desc": "Balanced lightweight bilingual",
        "vision": False,
    },
    {
        "name": "qwen2.5:1.5b",
        "size": "~1.0 GB",
        "size_gb": 1.0,
        "tier": "Low-RAM CPU",
        "desc": "Ultra-fast compact offline model",
        "vision": False,
    },
    {
        "name": "qwen2.5vl:3b",
        "size": "~3.2 GB",
        "size_gb": 3.2,
        "tier": "4GB+ GPU Vision",
        "desc": "Offline screen reader & error vision",
        "vision": True,
    },
    {
        "name": "qwen3:8b",
        "size": "~5.2 GB",
        "size_gb": 5.2,
        "tier": "8-12GB GPU",
        "desc": "Flagship mid-range reasoning & coding",
        "vision": False,
    },
    {
        "name": "qwen2.5:7b",
        "size": "~4.7 GB",
        "size_gb": 4.7,
        "tier": "8-12GB GPU",
        "desc": "Strong bilingual Bangla + JSON reliability",
        "vision": False,
    },
    {
        "name": "qwen3:14b",
        "size": "~9.0 GB",
        "size_gb": 9.0,
        "tier": "16GB+ GPU",
        "desc": "Workstation-grade deep reasoning & code",
        "vision": False,
    },
    {
        "name": "qwen2.5vl:7b",
        "size": "~6.0 GB",
        "size_gb": 6.0,
        "tier": "10GB+ GPU Vision",
        "desc": "High-detail offline UI/code screen vision",
        "vision": True,
    },
]


def _model_is_installed(target: str, installed: list[str]) -> bool:
    t_low = (target or "").strip().lower()
    if not t_low:
        return False
    t_base = t_low.split(":", 1)[0]
    for ins in installed:
        il = ins.lower()
        if il == t_low:
            return True
        if ":" not in t_low and il.split(":", 1)[0] == t_base:
            return True
    return False


_snap_lock = threading.Lock()
_ollama_snapshot_cache: dict = {
    "exe": None,
    "installed": False,
    "running": False,
    "installed_models": [],
    "running_models": [],
    "checked": False,
    "ts": 0.0,
}


def get_cached_ollama_snapshot() -> dict:
    """Return latest Ollama status snapshot in 0ms without blocking network/subprocess I/O."""
    with _snap_lock:
        if _ollama_snapshot_cache["exe"] is None and not _ollama_snapshot_cache["checked"]:
            exe = find_ollama_exe()
            _ollama_snapshot_cache["exe"] = exe
            _ollama_snapshot_cache["installed"] = bool(exe)
            _ollama_snapshot_cache["installed_models"] = list_disk_installed_models()
        return {
            "exe": _ollama_snapshot_cache["exe"],
            "installed": bool(_ollama_snapshot_cache["installed"]),
            "running": bool(_ollama_snapshot_cache["running"]),
            "installed_models": list(_ollama_snapshot_cache["installed_models"]),
            "running_models": [dict(m) for m in _ollama_snapshot_cache["running_models"]],
            "checked": bool(_ollama_snapshot_cache["checked"]),
            "ts": float(_ollama_snapshot_cache["ts"]),
        }


def refresh_ollama_snapshot(timeout: float = 0.5) -> dict:
    """Probe Ollama status once (intended for background threads) and update the snapshot cache."""
    exe = find_ollama_exe()
    installed = bool(exe)
    running = is_ollama_running(timeout=timeout) if installed else False
    inst_models = list_installed_models(timeout=1.0) if running else list_disk_installed_models()
    run_models = get_running_models(timeout=0.8) if running else []
    snap = {
        "exe": exe,
        "installed": installed,
        "running": running,
        "installed_models": inst_models,
        "running_models": run_models,
        "checked": True,
        "ts": time.time(),
    }
    with _snap_lock:
        _ollama_snapshot_cache.update({
            "exe": exe,
            "installed": installed,
            "running": running,
            "installed_models": list(inst_models),
            "running_models": [dict(m) for m in run_models],
            "checked": True,
            "ts": snap["ts"],
        })
    return snap


def list_recommended_ollama_models_from_installed(installed: list[str]) -> list[dict]:
    """Annotate RECOMMENDED_OLLAMA_MODELS using a pre-fetched installed models list (0ms)."""
    out: list[dict] = []
    for item in RECOMMENDED_OLLAMA_MODELS:
        rec = dict(item)
        rec["installed"] = _model_is_installed(item["name"], installed)
        out.append(rec)
    return out


def list_recommended_ollama_models(timeout: float = 1.0) -> list[dict]:
    """Return recommended Ollama models annotated with live + on-disk `installed` status."""
    installed = list_installed_models(timeout=timeout) if is_ollama_running(timeout=0.45) else list_disk_installed_models()
    return list_recommended_ollama_models_from_installed(installed)


def install_ollama_windows(progress_callback=None) -> tuple[bool, str]:
    """1-click install Ollama on Windows (winget first, official silent installer fallback)."""
    def _emit(status: str, pct: int):
        if progress_callback:
            try:
                progress_callback(status, pct)
            except Exception:
                pass

    if find_ollama_exe():
        _emit("Starting Ollama service...", 90)
        if ensure_ollama_running(wait_sec=12.0):
            _emit("Ollama ready.", 100)
            return True, "Ollama is already installed and running."
        return True, "Ollama executable found (will start on demand)."

    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    winget = shutil.which("winget")
    if winget:
        _emit("Installing Ollama via winget...", 20)
        try:
            proc = subprocess.run(
                [
                    winget,
                    "install",
                    "-e",
                    "--id",
                    "Ollama.Ollama",
                    "--accept-package-agreements",
                    "--accept-source-agreements",
                    "--silent",
                ],
                capture_output=True,
                text=True,
                timeout=300,
                creationflags=flags,
            )
            if proc.returncode == 0 and find_ollama_exe():
                _emit("Starting Ollama...", 92)
                ensure_ollama_running(wait_sec=15.0)
                _emit("Ollama installed.", 100)
                return True, "Ollama installed cleanly via winget."
        except Exception:
            pass

    # Official silent installer fallback
    installer_url = "https://ollama.com/download/OllamaSetup.exe"
    tmp_path = os.path.join(tempfile.gettempdir(), f"OllamaSetup_{os.getpid()}.exe")
    try:
        _emit("Downloading OllamaSetup.exe...", 5)
        with httpx.stream("GET", installer_url, follow_redirects=True, timeout=180.0) as resp:
            resp.raise_for_status()
            total = int(resp.headers.get("content-length") or 0)
            done = 0
            with open(tmp_path, "wb") as fh:
                for chunk in resp.iter_bytes(chunk_size=131072):
                    if not chunk:
                        continue
                    fh.write(chunk)
                    done += len(chunk)
                    if total > 0:
                        pct = max(5, min(80, int(5 + (done / total) * 75)))
                        _emit(f"Downloading installer ({pct}%)...", pct)

        _emit("Running silent Ollama setup...", 85)
        res = subprocess.run(
            [tmp_path, "/VERYSILENT", "/NORESTART"],
            capture_output=True,
            text=True,
            timeout=300,
            creationflags=flags,
        )
        if res.returncode != 0:
            return False, f"Ollama installer exited with code {res.returncode}."
        _emit("Starting Ollama daemon...", 95)
        ensure_ollama_running(wait_sec=15.0)
        _emit("Ollama ready.", 100)
        return True, "Ollama installed and started."
    except Exception as e:
        return False, f"Ollama install failed: {e}"
    finally:
        if os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass


def pull_ollama_model(model_name: str, progress_callback=None, should_cancel=None) -> tuple[bool, str]:
    """Stream-download an Ollama model via HTTP /api/pull with live progress percentage."""
    target = (model_name or "").strip()
    if not target or any(ch.isspace() for ch in target):
        return False, "Invalid Ollama model name."

    def _emit(status: str, pct: int):
        if progress_callback:
            try:
                progress_callback(status, max(0, min(100, int(pct))))
            except Exception:
                pass

    _emit("Starting Ollama...", 1)
    if not is_ollama_running(timeout=0.5):
        if not ensure_ollama_running(wait_sec=12.0):
            return False, "Ollama server is not installed or could not start."

    url = f"{get_ollama_base_url()}/api/pull"
    timeout = httpx.Timeout(connect=5.0, read=120.0, write=10.0, pool=5.0)
    last_status = "pulling"
    try:
        with httpx.Client(timeout=timeout) as client:
            with client.stream("POST", url, json={"name": target, "stream": True}) as resp:
                if resp.status_code >= 400:
                    err_txt = resp.read().decode("utf-8", errors="replace")[:160]
                    return False, f"Ollama pull failed (HTTP {resp.status_code}): {err_txt}"
                for line in resp.iter_lines():
                    if should_cancel is not None and should_cancel():
                        return False, "Model download cancelled."
                    if not line:
                        continue
                    try:
                        pkt = json.loads(line)
                    except Exception:
                        continue
                    if pkt.get("error"):
                        return False, f"Ollama error: {pkt['error']}"
                    st = str(pkt.get("status") or last_status)
                    last_status = st
                    tot = int(pkt.get("total") or 0)
                    comp = int(pkt.get("completed") or 0)
                    if tot > 0:
                        pct = int(round((comp / tot) * 100))
                    elif st.lower() == "success":
                        pct = 100
                    else:
                        pct = 0
                    _emit(st, pct)
                    if st.lower() == "success":
                        break
    except Exception as e:
        return False, f"Model download error: {e}"

    # Activate non-vision model automatically in router ollama model priority list
    is_vision = any(tok in target.lower() for tok in _VISION_MODEL_TOKENS)
    if not is_vision:
        try:
            from core.llm_router import get_router
            router = get_router()
            cur = router.get_models("ollama")
            updated = [target] + [m for m in cur if m != target]
            router.set_models("ollama", updated)
        except Exception:
            pass

    _emit("Ready", 100)
    return True, f"Model '{target}' is ready."


def delete_ollama_model(model_name: str) -> tuple[bool, str]:
    """Remove an installed Ollama model to reclaim disk space."""
    target = (model_name or "").strip()
    if not target:
        return False, "Model name required."
    if not is_ollama_running(timeout=0.5):
        return False, "Ollama server is not running."
    url = f"{get_ollama_base_url()}/api/delete"
    try:
        resp = httpx.request("DELETE", url, json={"name": target}, timeout=8.0)
        if resp.status_code < 400:
            return True, f"Removed model '{target}'."
        return False, f"Delete failed (HTTP {resp.status_code}): {resp.text[:120]}"
    except Exception as e:
        return False, f"Delete error: {e}"


