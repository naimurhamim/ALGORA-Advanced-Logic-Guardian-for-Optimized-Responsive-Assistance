# -*- coding: utf-8 -*-
"""
Algora 2.0 — Local LLM (offline, in-venv via llama-cpp-python)
Auto-detects CUDA GPU offload support cleanly.
Storage: data/models/<model>.gguf
"""

import os
from pathlib import Path
import threading

from config import DATA_DIR, LOCAL_LLM_GPU_LAYERS

MODELS_DIR = Path(DATA_DIR) / "models"
MODELS_DIR.mkdir(parents=True, exist_ok=True)


# ── Available local models ──────────────────────────────────────
LOCAL_MODELS = {
    "qwen25-3b": {
        "repo": "bartowski/Qwen2.5-3B-Instruct-GGUF",
        "filename": "Qwen2.5-3B-Instruct-Q4_K_M.gguf",
        "url": "https://huggingface.co/bartowski/Qwen2.5-3B-Instruct-GGUF/resolve/main/Qwen2.5-3B-Instruct-Q4_K_M.gguf",
        "size_mb": 1930,
        "ctx": 8192,
        "label": "Qwen 2.5 3B (Recommended: Bangla + JSON, ~1.9GB)",
    },
    "gemma-2b-bangla": {
        "repo": "bartowski/gemma-2-2b-it-GGUF",
        "filename": "gemma-2-2b-it-Q4_K_M.gguf",
        "url": "https://huggingface.co/bartowski/gemma-2-2b-it-GGUF/resolve/main/gemma-2-2b-it-Q4_K_M.gguf",
        "size_mb": 1700,
        "ctx": 4096,
        "label": "Gemma 2 2B (Bangla support, ~1.7GB)",
    },
    "llama32-3b": {
        "repo": "bartowski/Llama-3.2-3B-Instruct-GGUF",
        "filename": "Llama-3.2-3B-Instruct-Q4_K_M.gguf",
        "url": "https://huggingface.co/bartowski/Llama-3.2-3B-Instruct-GGUF/resolve/main/Llama-3.2-3B-Instruct-Q4_K_M.gguf",
        "size_mb": 2000,
        "ctx": 8192,
        "label": "Llama 3.2 3B (Multilingual, ~2.0GB)",
    },
}

DEFAULT_MODEL = "qwen25-3b"


def get_linked_gguf_path() -> str | None:
    """Return user-linked external .gguf path (0 extra disk copy) if valid and present."""
    candidates: list[str] = []
    try:
        from core.app_settings import get_setting

        s_path = str(get_setting("local_gguf_path", "") or "").strip()
        if s_path:
            candidates.append(s_path)
    except Exception:
        pass
    try:
        from core.env_manager import get_env

        e_path = str(get_env("LOCAL_LLM_GGUF_PATH", "") or "").strip()
        if e_path:
            candidates.append(e_path)
    except Exception:
        pass
    env_p = (os.getenv("LOCAL_LLM_GGUF_PATH", "") or "").strip()
    if env_p:
        candidates.append(env_p)

    for raw in candidates:
        abs_p = os.path.abspath(raw)
        if abs_p.lower().endswith(".gguf") and os.path.isfile(abs_p):
            return abs_p
    return None


def list_local_models() -> list:
    """Returns [(key, label, downloaded)]"""
    out = []
    for k, m in LOCAL_MODELS.items():
        path = MODELS_DIR / m["filename"]
        out.append((k, m["label"], path.exists()))
    return out


def _pick_downloaded_model(preferred: str = DEFAULT_MODEL) -> str:
    if preferred in LOCAL_MODELS and (MODELS_DIR / LOCAL_MODELS[preferred]["filename"]).exists():
        return preferred
    for k, m in LOCAL_MODELS.items():
        if (MODELS_DIR / m["filename"]).exists():
            return k
    return preferred


def download_model(key: str, progress_callback=None) -> str:
    """Download a GGUF model from HuggingFace."""
    if key not in LOCAL_MODELS:
        raise ValueError(f"Unknown model: {key}")

    m = LOCAL_MODELS[key]
    out_path = MODELS_DIR / m["filename"]
    if out_path.exists():
        return str(out_path)

    import urllib.request

    url = m["url"]
    print(f"[LocalLLM] Downloading {m['filename']} ({m['size_mb']} MB)...")

    def _hook(blocks, block_size, total):
        if progress_callback:
            progress_callback(blocks * block_size, total)

    tmp = out_path.with_suffix(".part")
    try:
        urllib.request.urlretrieve(url, tmp, reporthook=_hook)
        tmp.rename(out_path)
        return str(out_path)
    except Exception as e:
        if tmp.exists():
            tmp.unlink()
        raise RuntimeError(f"Download failed: {e}")


class LocalLLM:
    _inst = None
    _lock = threading.Lock()

    def __init__(self, model_key: str = DEFAULT_MODEL):
        import llama_cpp
        from llama_cpp import Llama

        chosen = _pick_downloaded_model(model_key)
        linked_path = get_linked_gguf_path()
        m = LOCAL_MODELS.get(chosen) or LOCAL_MODELS[DEFAULT_MODEL]
        in_dir_path = MODELS_DIR / m["filename"]

        if model_key == "linked" and linked_path:
            path = Path(linked_path)
            chosen = "linked"
        elif in_dir_path.exists():
            path = in_dir_path
        elif linked_path:
            path = Path(linked_path)
            chosen = "linked"
        else:
            path = in_dir_path

        if not path.exists():
            raise FileNotFoundError(
                f"Model not downloaded: {chosen}. Download it from Settings / Brain first."
            )

        gpu_supported = bool(getattr(llama_cpp, "llama_supports_gpu_offload", lambda: False)())
        gpu_layers = LOCAL_LLM_GPU_LAYERS if (gpu_supported and LOCAL_LLM_GPU_LAYERS != 0) else (35 if gpu_supported else 0)

        print(f"[LocalLLM] Loading {chosen} (gpu_offload={gpu_supported}, n_gpu_layers={gpu_layers})...")
        self.model_key = chosen
        self.llm = Llama(
            model_path=str(path),
            n_ctx=m["ctx"],
            n_threads=max(2, (os.cpu_count() or 4) // 2),
            n_gpu_layers=gpu_layers,
            verbose=False,
        )
        print("[LocalLLM] Loaded.")

    @classmethod
    def instance(cls, model_key: str = None) -> "LocalLLM":
        with cls._lock:
            linked = get_linked_gguf_path()
            if (not model_key or model_key == DEFAULT_MODEL) and linked and not (MODELS_DIR / LOCAL_MODELS[DEFAULT_MODEL]["filename"]).exists():
                target = "linked"
            else:
                target = _pick_downloaded_model(model_key or DEFAULT_MODEL)
            if cls._inst is None or cls._inst.model_key != target:
                cls._inst = cls(target)
            return cls._inst

    def chat(
        self,
        text: str,
        history: list,
        system: str = "",
        temperature: float = 0.75,
        max_tokens: int = 300,
    ) -> str:
        msgs = []
        if system:
            msgs.append({"role": "system", "content": system})
        msgs.extend(history[-4:])
        msgs.append({"role": "user", "content": text})

        resp = self.llm.create_chat_completion(
            messages=msgs,
            max_tokens=max_tokens,
            temperature=temperature,
            stop=["</s>", "<|im_end|>", "<end_of_turn>"],
        )
        return resp["choices"][0]["message"]["content"].strip()
