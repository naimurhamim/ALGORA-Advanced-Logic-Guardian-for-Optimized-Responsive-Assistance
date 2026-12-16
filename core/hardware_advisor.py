# -*- coding: utf-8 -*-
"""
A.L.G.O.R.A 2.0 -- Hardware Advisor, Existing LLM Auto-Scanner & 1-Click Installer
Cross-vendor PC hardware scanner (CPU, RAM, NVIDIA/AMD/Intel GPU VRAM, Disk free GB),
5-tier hardware classifier with Low-End PC warnings, non-destructive existing LLM scanner
(Ollama, LM Studio, Jan, GGUF folders), and disk-checked unified model installer.
(Zero Emojis)
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import threading
from typing import Any, Callable

import httpx

from config import DATA_DIR
from utils.logger import log

_INSTALL_LOCK = threading.Lock()

MODEL_CATALOG: dict[str, dict[str, Any]] = {
    "qwen2.5:0.5b": {
        "name": "qwen2.5:0.5b",
        "label": "Qwen 2.5 0.5B (Experimental Ultra-Tiny)",
        "size_gb": 0.4,
        "min_ram_gb": 4.0,
        "min_vram_mb": 0,
        "vision": False,
        "tier_note": "Smallest emergency fallback (~0.4 GB)",
    },
    "qwen2.5:1.5b": {
        "name": "qwen2.5:1.5b",
        "label": "Qwen 2.5 1.5B (Ultra-Light CPU)",
        "size_gb": 1.0,
        "min_ram_gb": 6.0,
        "min_vram_mb": 0,
        "vision": False,
        "tier_note": "Fastest lightweight local chat (~1.0 GB)",
    },
    "qwen2.5:3b": {
        "name": "qwen2.5:3b",
        "label": "Qwen 2.5 3B (Balanced Bilingual CPU/GPU)",
        "size_gb": 1.9,
        "min_ram_gb": 10.0,
        "min_vram_mb": 2500,
        "vision": False,
        "tier_note": "Great Bangla + English balance (~1.9 GB)",
    },
    "qwen3:4b-instruct-2507-q4_K_M": {
        "name": "qwen3:4b-instruct-2507-q4_K_M",
        "label": "Qwen 3 4B Instruct (Best Entry GPU)",
        "size_gb": 2.5,
        "min_ram_gb": 8.0,
        "min_vram_mb": 3500,
        "vision": False,
        "tier_note": "Fast, crisp tool & bilingual replies (~2.5 GB)",
    },
    "qwen2.5vl:3b": {
        "name": "qwen2.5vl:3b",
        "label": "Qwen 2.5 VL 3B (Offline Screen Vision)",
        "size_gb": 3.2,
        "min_ram_gb": 8.0,
        "min_vram_mb": 3500,
        "vision": True,
        "tier_note": "Offline screen reading & error vision (~3.2 GB)",
    },
    "qwen2.5:7b": {
        "name": "qwen2.5:7b",
        "label": "Qwen 2.5 7B (Strong Mid-Range GPU)",
        "size_gb": 4.7,
        "min_ram_gb": 12.0,
        "min_vram_mb": 7500,
        "vision": False,
        "tier_note": "High accuracy Bangla, coding & planning (~4.7 GB)",
    },
    "qwen3:8b": {
        "name": "qwen3:8b",
        "label": "Qwen 3 8B (Best 8GB+ VRAM Match)",
        "size_gb": 5.2,
        "min_ram_gb": 12.0,
        "min_vram_mb": 7500,
        "vision": False,
        "tier_note": "Flagship mid-range reasoning & coding (~5.2 GB)",
    },
    "qwen3:14b": {
        "name": "qwen3:14b",
        "label": "Qwen 3 14B (Workstation 16GB+ VRAM)",
        "size_gb": 9.0,
        "min_ram_gb": 20.0,
        "min_vram_mb": 14000,
        "vision": False,
        "tier_note": "Desktop workstation-grade reasoning (~9.0 GB)",
    },
    "qwen2.5vl:7b": {
        "name": "qwen2.5vl:7b",
        "label": "Qwen 2.5 VL 7B (High-Detail Screen Vision)",
        "size_gb": 6.0,
        "min_ram_gb": 16.0,
        "min_vram_mb": 8000,
        "vision": True,
        "tier_note": "Detailed offline UI/code screen vision (~6.0 GB)",
    },
}

_INTEGRATED_GPU_TOKENS = (
    "intel(r) uhd",
    "intel uhd",
    "intel(r) hd",
    "intel hd",
    "iris(r) xe",
    "iris xe",
    "iris(r) plus",
    "radeon(tm) graphics",
    "radeon graphics",
    "radeon vega",
    "microsoft basic",
    "virtual display",
    "virtual desktop",
    "parsec",
    "vmware",
    "virtualbox",
    "citrix",
    "rdpdd",
    "mirror driver",
)

_DEDICATED_GPU_TOKENS = (
    "nvidia",
    "geforce",
    "rtx",
    "gtx",
    "quadro",
    "tesla",
    "titan",
    "radeon rx",
    "radeon pro",
    "radeon vii",
    "firepro",
    "instinct",
    "intel(r) arc",
    "intel arc",
    "arc(tm)",
)


def is_integrated_gpu_name(name: str) -> bool:
    """Return True if adapter name identifies an integrated or virtual display GPU."""
    low = (name or "").strip().lower()
    if not low:
        return True
    if any(tok in low for tok in _INTEGRATED_GPU_TOKENS):
        return True
    if any(tok in low for tok in _DEDICATED_GPU_TOKENS):
        return False
    # Generic Intel / Vega graphics strings default to integrated unless explicitly Arc
    if "intel" in low or "vega" in low or "apu" in low:
        return True
    return False


def _gpu_vendor(name: str) -> str:
    low = (name or "").lower()
    if any(t in low for t in ("nvidia", "geforce", "rtx", "gtx", "quadro", "tesla")):
        return "nvidia"
    if any(t in low for t in ("amd", "radeon", "ati ", "firepro", "instinct")):
        return "amd"
    if "intel" in low or "arc" in low:
        return "intel"
    return "other"


def query_cpu_info() -> dict[str, Any]:
    """Read CPU brand name and core counts cleanly on Windows without blocking."""
    cpu_name = ""
    if os.name == "nt":
        try:
            import winreg

            with winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE,
                r"HARDWARE\DESCRIPTION\System\CentralProcessor\0",
            ) as key:
                val, _ = winreg.QueryValueEx(key, "ProcessorNameString")
                cpu_name = " ".join(str(val or "").split())
        except Exception:
            cpu_name = ""

    if not cpu_name:
        try:
            cpu_name = " ".join((platform.processor() or "").split())
        except Exception:
            cpu_name = ""

    phys_cores = 0
    log_cores = 0
    try:
        import psutil

        phys_cores = int(psutil.cpu_count(logical=False) or 0)
        log_cores = int(psutil.cpu_count(logical=True) or 0)
    except Exception:
        pass

    if not log_cores:
        log_cores = int(os.cpu_count() or 2)
    if not phys_cores:
        phys_cores = max(1, log_cores // 2) if log_cores >= 2 else 1

    return {
        "name": cpu_name or f"{log_cores}-Thread Processor",
        "physical_cores": phys_cores,
        "logical_cores": log_cores,
    }


def query_ram_info() -> dict[str, float]:
    """Read total and available physical RAM in GB cleanly (Mock-safe)."""
    total_gb = 0.0
    available_gb = 0.0
    try:
        import psutil

        vm = psutil.virtual_memory()
        try:
            if isinstance(vm.total, (int, float)) and vm.total > 0:
                total_gb = round(float(vm.total) / (1024 ** 3), 1)
        except Exception:
            pass
        try:
            if isinstance(vm.available, (int, float)) and vm.available > 0:
                available_gb = round(float(vm.available) / (1024 ** 3), 1)
        except Exception:
            pass
    except Exception:
        pass
    if total_gb > 0 and available_gb <= 0:
        available_gb = round(total_gb * 0.6, 1)
    return {"total_gb": total_gb, "available_gb": available_gb}


def query_nvidia_gpu() -> tuple[str | None, int]:
    """Query primary NVIDIA GPU name and dedicated VRAM in MB via nvidia-smi if present."""
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        proc = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"],
            capture_output=True,
            text=True,
            timeout=2.5,
            creationflags=flags,
        )
        if proc.returncode != 0 or not proc.stdout:
            return None, 0
        best_name: str | None = None
        best_vram = 0
        for line in proc.stdout.strip().splitlines():
            parts = [p.strip() for p in line.split(",")]
            if len(parts) >= 2:
                try:
                    vram_mb = max(0, int(float(parts[1])))
                except Exception:
                    vram_mb = 0
                if vram_mb >= best_vram and parts[0]:
                    best_name = parts[0]
                    best_vram = vram_mb
        return best_name, best_vram
    except Exception:
        return None, 0


def _decode_reg_vram_bytes(val: Any) -> int:
    """Decode Windows registry qwMemorySize / MemorySize (REG_QWORD int or REG_BINARY bytes)."""
    if isinstance(val, int):
        return max(0, val)
    if isinstance(val, (bytes, bytearray)) and len(val) in (4, 8):
        return max(0, int.from_bytes(val, "little", signed=False))
    return 0


def query_windows_gpus() -> list[dict[str, Any]]:
    """
    Enumerate display adapters via Windows Registry 64-bit qwMemorySize.
    Avoids WMI Win32_VideoController's 32-bit 4 GB VRAM overflow bug cleanly.
    """
    if os.name != "nt":
        return []
    adapters: list[dict[str, Any]] = []
    seen: set[tuple[str, int]] = set()
    try:
        import winreg

        base_path = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, base_path) as class_key:
            sub_idx = 0
            while sub_idx < 32:
                try:
                    sub_name = winreg.EnumKey(class_key, sub_idx)
                    sub_idx += 1
                except OSError:
                    break
                if not sub_name.isdigit():
                    continue
                try:
                    with winreg.OpenKey(class_key, sub_name) as sub:
                        name = ""
                        for field in ("DriverDesc", "HardwareInformation.AdapterString"):
                            try:
                                raw_n, _ = winreg.QueryValueEx(sub, field)
                                if isinstance(raw_n, str) and raw_n.strip():
                                    name = raw_n.strip()
                                    break
                            except OSError:
                                pass
                        if not name:
                            continue

                        vram_bytes = 0
                        for field in ("HardwareInformation.qwMemorySize", "HardwareInformation.MemorySize"):
                            try:
                                raw_v, _ = winreg.QueryValueEx(sub, field)
                                decoded = _decode_reg_vram_bytes(raw_v)
                                if decoded > vram_bytes:
                                    vram_bytes = decoded
                            except OSError:
                                pass

                        vram_mb = int(round(vram_bytes / (1024 * 1024))) if vram_bytes > 0 else 0
                        dedup = (name.lower(), vram_mb)
                        if dedup in seen:
                            continue
                        seen.add(dedup)
                        dedicated = (not is_integrated_gpu_name(name)) and (vram_mb >= 1024 or "nvidia" in name.lower())
                        adapters.append({
                            "name": name,
                            "vendor": _gpu_vendor(name),
                            "vram_mb": vram_mb,
                            "dedicated": dedicated,
                        })
                except OSError:
                    continue
    except Exception:
        pass

    adapters.sort(key=lambda g: (1 if g["dedicated"] else 0, g["vram_mb"]), reverse=True)
    return adapters


def _is_dir_writable(path: str) -> bool:
    try:
        if os.path.isdir(path):
            test_f = os.path.join(path, f".algora_write_probe_{os.getpid()}")
            with open(test_f, "w", encoding="utf-8") as fh:
                fh.write("ok")
            os.remove(test_f)
            return True
        parent = os.path.dirname(os.path.abspath(path))
        return bool(parent and os.path.isdir(parent) and os.access(parent, os.W_OK))
    except Exception:
        return False


def query_disk_drives(preferred_dir: str | None = None) -> dict[str, Any]:
    """List fixed drives with free/total GB and resolve the best model storage path."""
    drives: list[dict[str, Any]] = []
    seen_mounts: set[str] = set()
    try:
        import psutil

        for part in psutil.disk_partitions(all=False):
            opts = (part.opts or "").lower()
            if "cdrom" in opts or not part.mountpoint:
                continue
            mnt = os.path.normpath(part.mountpoint)
            key = os.path.normcase(mnt)
            if key in seen_mounts:
                continue
            try:
                usage = shutil.disk_usage(mnt)
                free_gb = round(float(usage.free) / (1024 ** 3), 1)
                total_gb = round(float(usage.total) / (1024 ** 3), 1)
                if total_gb <= 0:
                    continue
                seen_mounts.add(key)
                drives.append({
                    "mount": mnt,
                    "free_gb": free_gb,
                    "total_gb": total_gb,
                })
            except Exception:
                continue
    except Exception:
        pass

    if not drives:
        try:
            anchor = os.path.abspath(preferred_dir or DATA_DIR)
            usage = shutil.disk_usage(anchor)
            drives.append({
                "mount": os.path.splitdrive(anchor)[0] or anchor,
                "free_gb": round(float(usage.free) / (1024 ** 3), 1),
                "total_gb": round(float(usage.total) / (1024 ** 3), 1),
            })
        except Exception:
            pass

    target_dir = (preferred_dir or "").strip()
    if not target_dir:
        try:
            from core.ollama_manager import resolve_ollama_models_dir

            target_dir = resolve_ollama_models_dir() or os.path.join(
                os.path.expanduser("~"), ".ollama", "models"
            )
        except Exception:
            target_dir = os.path.join(os.path.expanduser("~"), ".ollama", "models")

    target_free_gb = 0.0
    try:
        probe_path = target_dir if os.path.exists(target_dir) else os.path.dirname(os.path.abspath(target_dir))
        if not os.path.exists(probe_path):
            probe_path = os.path.splitdrive(os.path.abspath(target_dir))[0] + os.sep
        target_free_gb = round(float(shutil.disk_usage(probe_path).free) / (1024 ** 3), 1)
    except Exception:
        if drives:
            target_free_gb = drives[0]["free_gb"]

    suggested_alt_dir = ""
    if target_free_gb < 12.0 and len(drives) > 1:
        tgt_drive = os.path.normcase(os.path.splitdrive(os.path.abspath(target_dir))[0])
        alt = max(
            (d for d in drives if os.path.normcase(os.path.splitdrive(d["mount"])[0]) != tgt_drive),
            key=lambda d: d["free_gb"],
            default=None,
        )
        if alt and alt["free_gb"] >= 15.0:
            suggested_alt_dir = os.path.join(alt["mount"].rstrip("\\/"), "AlgoraModels")

    return {
        "drives": drives,
        "target_dir": target_dir,
        "target_free_gb": target_free_gb,
        "suggested_alt_dir": suggested_alt_dir,
    }


def evaluate_model_fit(
    size_gb: float,
    ram_gb: float,
    vram_mb: int,
    gpu_dedicated: bool,
) -> str:
    """Rate how smoothly a quantized model of `size_gb` will run on the current PC."""
    sz = max(0.2, float(size_gb or 1.5))
    vram_gb = max(0.0, float(vram_mb or 0) / 1024.0)
    ram = max(0.0, float(ram_gb or 0.0))

    if gpu_dedicated and vram_gb > 0:
        if sz <= vram_gb * 0.82:
            return "Fits Great"
        if ram >= sz + 4.0 and sz <= vram_gb * 1.45:
            return "May Be Slow"
        return "Too Heavy"

    # CPU-only path needs comfortable OS + app + KV cache headroom
    if ram >= max(10.0, sz * 2.4 + 4.5) and sz <= 2.2:
        return "Fits Great"
    if ram >= sz * 1.8 + 4.0 and sz <= 4.5:
        return "May Be Slow"
    return "Too Heavy"


def _estimate_model_size_gb(name: str, fallback_gb: float = 0.0) -> float:
    low = (name or "").lower()
    if name in MODEL_CATALOG:
        return float(MODEL_CATALOG[name]["size_gb"])
    for key, meta in MODEL_CATALOG.items():
        if key.lower() == low:
            return float(meta["size_gb"])
    m = re.search(r"(\d+(?:\.\d+)?)\s*b\b", low)
    if m:
        b = float(m.group(1))
        if b <= 0.7:
            return 0.5
        if b <= 1.8:
            return 1.1
        if b <= 3.5:
            return 2.0
        if b <= 4.5:
            return 2.6
        if b <= 8.5:
            return 5.0
        if b <= 15.0:
            return 9.2
        return round(b * 0.65, 1)
    return round(fallback_gb, 2) if fallback_gb > 0 else 2.5


def _make_catalog_entry(model_name: str, badge: str = "", advanced_only: bool = False, est_speed: str = "Fast") -> dict[str, Any]:
    meta = MODEL_CATALOG.get(model_name, {})
    return {
        "name": model_name,
        "label": meta.get("label", model_name),
        "size_gb": float(meta.get("size_gb", _estimate_model_size_gb(model_name))),
        "badge": badge,
        "speed": est_speed,
        "vision": bool(meta.get("vision", False)),
        "advanced_only": bool(advanced_only),
        "tier_note": meta.get("tier_note", ""),
    }


def classify_hardware_and_recommend(
    ram_gb: float,
    ram_available_gb: float = 0.0,
    cpu_name: str = "",
    cpu_cores: int = 4,
    gpu_name: str | None = None,
    gpu_vendor: str = "none",
    vram_mb: int = 0,
    gpu_dedicated: bool = False,
    ollama_installed: bool = False,
    ollama_running: bool = False,
    disk_free_gb: float = 40.0,
    disk_drives: list[dict[str, Any]] | None = None,
    models_dir: str = "",
    suggested_alt_dir: str = "",
) -> dict[str, Any]:
    """
    Pure 5-tier classifier mapping detected hardware into clear tiers, Low-End PC warnings,
    optimal routing defaults, and ranked local model recommendations.
    """
    ram_val = round(max(0.0, float(ram_gb or 0.0)), 1)
    avail_val = round(max(0.0, float(ram_available_gb or 0.0)), 1)
    vram_val = max(0, int(vram_mb or 0))
    cores_val = max(1, int(cpu_cores or 2))
    has_gpu = bool(gpu_name and gpu_dedicated)

    is_low_end = False
    low_end_warning = ""
    low_end_reasons: list[str] = []

    if has_gpu and vram_val >= 15000:
        tier = "workstation_gpu"
        tier_label = "Tier 5 -- Workstation GPU (16 GB+ VRAM)"
        rec_mode = "ollama" if ollama_installed else "auto"
        rec_model = "qwen3:14b"
        options = [
            _make_catalog_entry("qwen3:14b", badge="Best Match", est_speed="Fast on GPU"),
            _make_catalog_entry("qwen3:8b", badge="Ultra-Fast", est_speed="Instant on GPU"),
            _make_catalog_entry("qwen2.5vl:7b", badge="Vision", est_speed="Fast on GPU"),
        ]
        rec_text = (
            f"Detected {gpu_name} ({vram_val} MB VRAM, {ram_val} GB RAM). "
            "Workstation-grade GPU: ideal for Qwen 3 14B (100% offline, 0 cloud cost)."
        )
    elif has_gpu and vram_val >= 7500:
        tier = "mid_gpu"
        tier_label = "Tier 4 -- Mid/High GPU (8-12 GB VRAM)"
        rec_mode = "ollama" if ollama_installed else "auto"
        rec_model = "qwen3:8b"
        options = [
            _make_catalog_entry("qwen3:8b", badge="Best Match", est_speed="Fast on GPU"),
            _make_catalog_entry("qwen2.5:7b", badge="Balanced", est_speed="Fast on GPU"),
            _make_catalog_entry("qwen3:4b-instruct-2507-q4_K_M", badge="Ultra-Fast", est_speed="Very Fast"),
            _make_catalog_entry("qwen2.5vl:3b", badge="Vision", est_speed="Fast on GPU"),
        ]
        rec_text = (
            f"Detected {gpu_name} ({vram_val} MB VRAM, {ram_val} GB RAM). "
            "Strong dedicated GPU: recommended qwen3:8b or qwen2.5:7b offline via Ollama."
        )
    elif has_gpu and vram_val >= 3500:
        tier = "entry_gpu"
        tier_label = "Tier 3 -- Entry GPU (4-6 GB VRAM)"
        rec_mode = "ollama" if ollama_installed else "auto"
        rec_model = "qwen3:4b-instruct-2507-q4_K_M"
        options = [
            _make_catalog_entry("qwen3:4b-instruct-2507-q4_K_M", badge="Best Match", est_speed="Fast on GPU"),
            _make_catalog_entry("qwen2.5:3b", badge="Light Backup", est_speed="Very Fast"),
            _make_catalog_entry("qwen2.5vl:3b", badge="Vision", est_speed="Medium"),
        ]
        rec_text = (
            f"Detected {gpu_name} ({vram_val} MB VRAM). "
            "Ideal for Local GPU AI via Ollama (qwen3:4b) with 0 cloud cost!"
        )
    elif ram_val >= 12.0 and not has_gpu:
        tier = "balanced_cpu"
        tier_label = "Tier 2 -- Balanced CPU PC (12 GB+ RAM)"
        rec_mode = "auto"
        if cores_val >= 4:
            rec_model = "qwen2.5:3b"
            options = [
                _make_catalog_entry("qwen2.5:3b", badge="Best Match", est_speed="Moderate (CPU)"),
                _make_catalog_entry("qwen2.5:1.5b", badge="Fastest CPU", est_speed="Fast (CPU)"),
            ]
        else:
            rec_model = "qwen2.5:1.5b"
            options = [
                _make_catalog_entry("qwen2.5:1.5b", badge="Best Match", est_speed="Fast (CPU)"),
                _make_catalog_entry("qwen2.5:3b", badge="Higher Quality", est_speed="Slower (CPU)"),
            ]
        gpu_note = f" (integrated {gpu_name})" if gpu_name else " without dedicated 4 GB+ GPU"
        rec_text = (
            f"Detected {ram_val} GB RAM{gpu_note}. "
            f"Recommended: Auto Failover (Free Cloud API + light local {rec_model})."
        )
    else:
        tier = "low_end"
        tier_label = "Tier 1 -- Lightweight / Low-End PC"
        is_low_end = True
        rec_mode = "auto"
        rec_model = ""
        if ram_val <= 0:
            low_end_reasons.append("Limited or unknown RAM")
        elif ram_val < 12.0:
            low_end_reasons.append(f"{ram_val} GB RAM (under 12 GB)")
        if not has_gpu:
            low_end_reasons.append("No dedicated GPU with >= 3.5 GB VRAM")
        elif vram_val < 3500:
            low_end_reasons.append(f"Only {vram_val} MB VRAM")

        low_end_warning = (
            "Low-End Hardware Notice: Local LLMs run slowly on this PC and may cause lag or freeze "
            f"({', '.join(low_end_reasons)}). Recommended for smooth speed: Zero-API Core + Free Cloud API "
            "(Groq or Gemini). Offline LLM download is hidden under Advanced."
        )
        options = [
            _make_catalog_entry("qwen2.5:1.5b", badge="Advanced CPU", advanced_only=True, est_speed="Slow on Low RAM"),
            _make_catalog_entry("qwen2.5:0.5b", badge="Experimental", advanced_only=True, est_speed="Lightest CPU"),
        ]
        gpu_prefix = f"Detected {gpu_name} ({vram_val} MB VRAM) & lightweight RAM. " if gpu_name else f"Detected lightweight hardware ({ram_val or '?'} GB RAM). "
        rec_text = (
            gpu_prefix
            + "Recommended: Zero-API Core + Free Cloud API (Groq / Gemini) for fast replies without lag."
        )

    return {
        "tier": tier,
        "tier_label": tier_label,
        "is_low_end": is_low_end,
        "low_end_warning": low_end_warning,
        "low_end_reasons": low_end_reasons,
        "cpu_name": cpu_name or "Processor",
        "cpu_cores": cores_val,
        "ram_gb": ram_val,
        "ram_available_gb": avail_val,
        "gpu_name": gpu_name,
        "gpu_vendor": gpu_vendor if gpu_name else "none",
        "vram_mb": vram_val,
        "gpu_dedicated": has_gpu,
        "disk_free_gb": round(float(disk_free_gb or 0.0), 1),
        "disk_drives": list(disk_drives or []),
        "models_dir": models_dir,
        "suggested_alt_dir": suggested_alt_dir,
        "ollama_installed": bool(ollama_installed),
        "ollama_running": bool(ollama_running),
        "recommended_mode": rec_mode,
        "recommended_model": rec_model,
        "recommended_models": options,
        "recommendation_text": rec_text,
    }


def _ollama_manifest_size_gb(manifest_file: str, root_dir: str, fallback_name: str) -> float:
    """Read total layer blob sizes from an Ollama manifest JSON if available."""
    try:
        with open(manifest_file, "r", encoding="utf-8", errors="ignore") as fh:
            data = json.load(fh)
        total = 0
        cfg = data.get("config") or {}
        if isinstance(cfg, dict):
            total += int(cfg.get("size") or 0)
        for layer in data.get("layers") or []:
            if isinstance(layer, dict):
                total += int(layer.get("size") or 0)
        if total > 0:
            return round(total / (1024 ** 3), 2)
    except Exception:
        pass
    return _estimate_model_size_gb(fallback_name)


def _scan_ollama_root(root_dir: str) -> list[tuple[str, str, float]]:
    """Return [(model_name, root_dir, size_gb)] inside an Ollama manifests folder."""
    mf_root = os.path.join(root_dir, "manifests")
    if not os.path.isdir(mf_root):
        return []
    found: list[tuple[str, str, float]] = []
    files_seen = 0
    for cur_root, dirs, files in os.walk(mf_root):
        rel_cur = os.path.relpath(cur_root, mf_root)
        depth = 0 if rel_cur == "." else rel_cur.count(os.sep) + 1
        if depth > 4:
            dirs[:] = []
            continue
        for fname in files:
            files_seen += 1
            if files_seen > 120:
                return found
            full = os.path.join(cur_root, fname)
            rel = os.path.relpath(full, mf_root)
            parts = [p for p in rel.replace("\\", "/").split("/") if p]
            if len(parts) >= 4:
                ns, model, tag = parts[-3], parts[-2], parts[-1]
                name = f"{model}:{tag}" if ns == "library" else f"{ns}/{model}:{tag}"
            elif len(parts) == 3:
                name = f"{parts[-2]}:{parts[-1]}"
            else:
                continue
            size_gb = _ollama_manifest_size_gb(full, root_dir, name)
            found.append((name, root_dir, size_gb))
    return found


def _scan_gguf_dir(base_dir: str, max_depth: int = 4, max_files: int = 60) -> list[dict[str, Any]]:
    """Bounded fast scan for `.gguf` files (never walks entire system drives)."""
    if not base_dir or not os.path.isdir(base_dir):
        return []
    out: list[dict[str, Any]] = []
    base_abs = os.path.abspath(base_dir)
    for cur_root, dirs, files in os.walk(base_abs):
        rel = os.path.relpath(cur_root, base_abs)
        depth = 0 if rel == "." else rel.count(os.sep) + 1
        if depth >= max_depth:
            dirs[:] = []
        else:
            dirs[:] = [d for d in dirs if d not in (".git", "__pycache__", "blobs", "manifests", "venv", "venv2")]
        for fn in files:
            if not fn.lower().endswith(".gguf"):
                continue
            full = os.path.join(cur_root, fn)
            try:
                sz_gb = round(os.path.getsize(full) / (1024 ** 3), 2)
            except Exception:
                sz_gb = _estimate_model_size_gb(fn)
            out.append({
                "name": fn,
                "path": full,
                "size_gb": sz_gb,
            })
            if len(out) >= max_files:
                return out
    return out


def scan_existing_local_llms(
    extra_dirs: list[str] | None = None,
    probe_servers: bool = True,
    hw: dict[str, Any] | None = None,
    disk_drives: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """
    Fast (<1s) scanner for already-downloaded local LLMs & running local servers
    (Ollama manifests, LM Studio, Jan, GPT4All, and user-chosen GGUF folders).
    """
    results: list[dict[str, Any]] = []
    seen_keys: set[tuple[str, str]] = set()

    ram_gb = float((hw or {}).get("ram_gb") or 0.0)
    vram_mb = int((hw or {}).get("vram_mb") or 0)
    gpu_ded = bool((hw or {}).get("gpu_dedicated", False))

    def _add(item: dict[str, Any]):
        key = (str(item.get("source", "")), str(item.get("name", "")).lower())
        if key in seen_keys:
            return
        seen_keys.add(key)
        item["fit_status"] = (
            evaluate_model_fit(float(item.get("size_gb", 2.0)), ram_gb, vram_mb, gpu_ded)
            if (hw is not None and ram_gb > 0)
            else "Ready"
        )
        results.append(item)

    # 1. Live Ollama HTTP models if running
    if probe_servers:
        try:
            from core.ollama_manager import get_ollama_base_url

            resp = httpx.get(f"{get_ollama_base_url()}/api/tags", timeout=0.35)
            if resp.status_code == 200:
                for m in resp.json().get("models") or []:
                    name = str(m.get("name") or "").strip()
                    if not name:
                        continue
                    sz_b = int(m.get("size") or 0)
                    sz_gb = round(sz_b / (1024 ** 3), 2) if sz_b > 0 else _estimate_model_size_gb(name)
                    _add({
                        "source": "ollama",
                        "source_label": "Ollama (Running)",
                        "name": name,
                        "path_or_dir": "",
                        "base_url": get_ollama_base_url(),
                        "size_gb": sz_gb,
                    })
        except Exception:
            pass

    # 2. Ollama manifest directories (active, ~/.ollama/models, common drive roots, extra_dirs)
    ollama_roots: list[str] = []
    try:
        from core.ollama_manager import resolve_ollama_models_dir

        active_dir = resolve_ollama_models_dir()
        if active_dir:
            ollama_roots.append(active_dir)
    except Exception:
        pass

    home = os.path.expanduser("~")
    ollama_roots.append(os.path.join(home, ".ollama", "models"))
    drives = disk_drives if disk_drives is not None else []
    for drv in drives:
        mnt = str(drv.get("mount") or "").rstrip("\\/")
        if not mnt:
            continue
        ollama_roots.extend([
            os.path.join(mnt + os.sep, "OllamaModels"),
            os.path.join(mnt + os.sep, "Ollama", "models"),
            os.path.join(mnt + os.sep, "AlgoraModels"),
        ])
    for ed in (extra_dirs or []):
        if not ed:
            continue
        ollama_roots.append(ed)
        ollama_roots.append(os.path.join(ed, "models"))

    seen_ol_roots: set[str] = set()
    for root_dir in ollama_roots:
        if not root_dir or not os.path.isdir(root_dir):
            continue
        norm = os.path.normcase(os.path.abspath(root_dir))
        if norm in seen_ol_roots:
            continue
        seen_ol_roots.add(norm)
        for name, m_root, sz_gb in _scan_ollama_root(root_dir):
            _add({
                "source": "ollama",
                "source_label": f"Ollama ({m_root})",
                "name": name,
                "path_or_dir": m_root,
                "base_url": "",
                "size_gb": sz_gb,
            })

    # 3. Running OpenAI-compatible Local Servers (LM Studio / Jan)
    if probe_servers:
        for src_key, srv_label, url in (
            ("lm_studio", "LM Studio Server", "http://127.0.0.1:1234/v1/models"),
            ("jan_server", "Jan Local Server", "http://127.0.0.1:1337/v1/models"),
        ):
            try:
                resp = httpx.get(url, timeout=0.3)
                if resp.status_code == 200:
                    payload = resp.json()
                    for m in payload.get("data") or []:
                        mid = str(m.get("id") or "").strip()
                        if mid:
                            base_v1 = url.rsplit("/models", 1)[0]
                            _add({
                                "source": src_key,
                                "source_label": srv_label,
                                "name": mid,
                                "path_or_dir": base_v1,
                                "base_url": base_v1,
                                "size_gb": _estimate_model_size_gb(mid),
                            })
            except Exception:
                pass

    # 4. Bounded GGUF folder scan (LM Studio cache, GPT4All, Jan, ALGORA data/models, user extra_dirs)
    gguf_dirs = [
        os.path.join(home, ".lmstudio", "models"),
        os.path.join(home, ".cache", "lm-studio", "models"),
        os.path.join(os.environ.get("LOCALAPPDATA", ""), "nomic.ai", "GPT4All"),
        os.path.join(home, "jan", "models"),
        os.path.join(DATA_DIR, "models"),
    ]
    for ed in (extra_dirs or []):
        if ed:
            gguf_dirs.append(ed)

    seen_gguf_dirs: set[str] = set()
    for gdir in gguf_dirs:
        if not gdir or not os.path.isdir(gdir):
            continue
        norm = os.path.normcase(os.path.abspath(gdir))
        if norm in seen_gguf_dirs:
            continue
        seen_gguf_dirs.add(norm)
        for ginfo in _scan_gguf_dir(gdir):
            _add({
                "source": "gguf",
                "source_label": "Local GGUF File",
                "name": ginfo["name"],
                "path_or_dir": ginfo["path"],
                "base_url": "",
                "size_gb": ginfo["size_gb"],
            })

    return results


def analyze_system_hardware(
    nvidia_query_fn: Callable[[], tuple[str | None, int]] | None = None,
    find_ollama_fn: Callable[[], str | None] | None = None,
    is_ollama_running_fn: Callable[[], bool] | None = None,
    windows_gpu_fn: Callable[[], list[dict[str, Any]]] | None = None,
    extra_dirs: list[str] | None = None,
    probe_servers: bool = True,
    preferred_models_dir: str | None = None,
) -> dict[str, Any]:
    """
    Full system profile combining CPU, RAM, NVIDIA/AMD/Intel GPU, fixed Disk free space,
    Ollama availability, 5-tier classification + Low-End warning, and existing LLM discovery.
    """
    from core.ollama_manager import find_ollama_exe, is_ollama_running

    cpu = query_cpu_info()
    ram = query_ram_info()
    disk = query_disk_drives(preferred_dir=preferred_models_dir)

    nv_fn = nvidia_query_fn or query_nvidia_gpu
    nv_name, nv_vram = nv_fn()

    win_gpus: list[dict[str, Any]] = []
    if nvidia_query_fn is None or not nv_name:
        try:
            w_fn = windows_gpu_fn or query_windows_gpus
            win_gpus = w_fn() or []
        except Exception:
            win_gpus = []

    gpu_name: str | None = None
    gpu_vendor = "none"
    vram_mb = 0
    gpu_dedicated = False

    if nv_name:
        gpu_name = nv_name
        gpu_vendor = "nvidia"
        vram_mb = max(0, int(nv_vram or 0))
        gpu_dedicated = (not is_integrated_gpu_name(nv_name)) and (vram_mb >= 1024 or "nvidia" in nv_name.lower())
    elif win_gpus:
        # If nvidia_query_fn was injected to force no NVIDIA GPU in tests, skip NVIDIA registry rows cleanly
        filtered = (
            [g for g in win_gpus if g.get("vendor") != "nvidia"]
            if nvidia_query_fn is not None
            else win_gpus
        )
        if filtered:
            top = filtered[0]
            gpu_name = top.get("name")
            gpu_vendor = str(top.get("vendor") or "other")
            vram_mb = int(top.get("vram_mb") or 0)
            gpu_dedicated = bool(top.get("dedicated", False))

    f_ol = find_ollama_fn or find_ollama_exe
    ollama_installed = bool(f_ol())
    if ollama_installed:
        if is_ollama_running_fn is not None:
            try:
                ollama_running = bool(is_ollama_running_fn())
            except Exception:
                ollama_running = False
        else:
            ollama_running = bool(is_ollama_running(timeout=0.35))
    else:
        ollama_running = False

    profile = classify_hardware_and_recommend(
        ram_gb=ram["total_gb"],
        ram_available_gb=ram["available_gb"],
        cpu_name=cpu["name"],
        cpu_cores=cpu["logical_cores"],
        gpu_name=gpu_name,
        gpu_vendor=gpu_vendor,
        vram_mb=vram_mb,
        gpu_dedicated=gpu_dedicated,
        ollama_installed=ollama_installed,
        ollama_running=ollama_running,
        disk_free_gb=disk["target_free_gb"],
        disk_drives=disk["drives"],
        models_dir=disk["target_dir"],
        suggested_alt_dir=disk["suggested_alt_dir"],
    )

    existing = scan_existing_local_llms(
        extra_dirs=extra_dirs,
        probe_servers=probe_servers,
        hw=profile,
        disk_drives=disk["drives"],
    )
    profile["existing_llms"] = existing
    return profile


def set_ollama_storage_dir(models_dir: str) -> tuple[bool, str]:
    """Persist custom Ollama model storage folder in .env and process env cleanly."""
    clean = os.path.abspath((models_dir or "").strip())
    if not clean:
        return False, "Please choose a valid folder path."
    try:
        os.makedirs(clean, exist_ok=True)
    except Exception as e:
        return False, f"Cannot create folder '{clean}': {e}"

    if not _is_dir_writable(clean):
        return False, f"Folder is not writable: {clean}"

    from core.env_manager import update_env
    from core.ollama_manager import is_ollama_running, refresh_ollama_snapshot

    prev = (os.getenv("OLLAMA_MODELS", "") or "").strip()
    os.environ["OLLAMA_MODELS"] = clean
    update_env("OLLAMA_MODELS", clean)
    try:
        refresh_ollama_snapshot(timeout=0.3)
    except Exception:
        pass

    if is_ollama_running(timeout=0.3) and prev and os.path.normcase(os.path.abspath(prev)) != os.path.normcase(clean):
        return True, f"Ollama storage set to {clean}. Restart Ollama once to load models from the new drive."
    return True, f"Ollama storage folder set to {clean}."


def link_existing_ollama_model(
    model_name: str,
    models_dir: str | None = None,
    switch_to_ollama: bool = False,
) -> tuple[bool, str]:
    """Auto-link an already downloaded Ollama model at 0 GB extra disk space."""
    target = (model_name or "").strip()
    if not target:
        return False, "Select an Ollama model first."

    from core.env_manager import update_env
    from core.llm_router import get_router

    if models_dir:
        ok, msg = set_ollama_storage_dir(models_dir)
        if not ok:
            return False, msg

    update_env("OLLAMA_MODEL", target)
    os.environ["OLLAMA_MODEL"] = target
    router = get_router()
    cur = router.get_models("ollama")
    router.set_models("ollama", [target] + [m for m in cur if m != target])

    if switch_to_ollama:
        from core.llm import set_provider

        set_provider("ollama", strict=True)

    return True, f"Linked existing Ollama model '{target}' cleanly (0 GB extra disk used)."


def link_local_openai_server(
    base_url: str,
    model_name: str,
    label: str = "Local Server",
) -> tuple[bool, str]:
    """Connect LM Studio, Jan, or any local OpenAI-compatible server into LLMRouter custom slot."""
    url = (base_url or "").strip().rstrip("/")
    model = (model_name or "").strip()
    if not url or not model:
        return False, "Server URL and model ID are required."

    from core.app_settings import set_setting
    from core.env_manager import get_env, update_env
    from core.llm_router import get_router

    set_setting("custom_llm_base_url", url)
    update_env("CUSTOM_LLM_BASE_URL", url)
    if not (get_env("CUSTOM_LLM_API_KEY", "") or "").strip():
        # Non-secret loopback sentinel so LLMRouter.get_keys('custom') enables the endpoint
        update_env("CUSTOM_LLM_API_KEY", "local-llm")

    router = get_router()
    cur = router.get_models("custom")
    router.set_models("custom", [model] + [m for m in cur if m != model])
    return True, f"Connected {label} ({url}) with model '{model}'."


def link_existing_gguf_file(
    gguf_path: str,
    mode: str = "link",
    model_alias: str = "",
) -> tuple[bool, str]:
    """
    Either auto-link a `.gguf` file directly in place (0 extra disk copy via `local` engine)
    or import it into Ollama (`ollama create`) when requested.
    """
    abs_path = os.path.abspath((gguf_path or "").strip())
    if not abs_path or not os.path.isfile(abs_path) or not abs_path.lower().endswith(".gguf"):
        return False, f"Valid .gguf file not found: {gguf_path}"

    clean_mode = (mode or "link").strip().lower()
    if clean_mode == "import_ollama":
        from core.dataset_exporter import import_gguf_to_ollama

        alias = (model_alias or Path(abs_path).stem.lower().replace(" ", "-"))[:40]
        res = import_gguf_to_ollama(abs_path, model_name=alias)
        if not res.get("ok"):
            return False, str(res.get("error") or "Ollama GGUF import failed.")
        return link_existing_ollama_model(str(res.get("model_name") or alias))

    from core.app_settings import set_setting
    from core.env_manager import update_env
    from core.llm_router import get_router

    set_setting("local_gguf_path", abs_path)
    update_env("LOCAL_LLM_GGUF_PATH", abs_path)
    get_router().reset_cooldowns("local")
    return True, f"Linked GGUF file at 0 extra disk space: {os.path.basename(abs_path)}"


def install_and_activate_ollama_model(
    model_name: str,
    estimated_size_gb: float = 0.0,
    models_dir: str | None = None,
    switch_to_ollama: bool = False,
    progress_callback: Callable[[str, int], None] | None = None,
    should_cancel: Callable[[], bool] | None = None,
) -> tuple[bool, str]:
    """
    Unified 1-click local AI pipeline:
    1. Thread-locked against concurrent downloads.
    2. Pre-flight checks writable storage drive & free space (size + 2.0 GB safety margin).
    3. Auto-installs Ollama if missing (0-35%) -> starts daemon (35-40%) -> pulls model (40-98%).
    4. Activates model in .env + LLMRouter priority (100%).
    """
    target = (model_name or "").strip()
    if not target:
        return False, "Please choose a model to install."

    def _emit(status: str, pct: int):
        if progress_callback:
            try:
                progress_callback(status, max(0, min(100, int(pct))))
            except Exception:
                pass

    if not _INSTALL_LOCK.acquire(blocking=False):
        return False, "Another model installation is already in progress. Please wait or cancel it first."

    try:
        size_gb = float(estimated_size_gb or _estimate_model_size_gb(target))
        required_gb = round(size_gb + 2.0, 1)

        if models_dir:
            ok_dir, msg_dir = set_ollama_storage_dir(models_dir)
            if not ok_dir:
                return False, msg_dir

        disk = query_disk_drives(preferred_dir=models_dir)
        free_gb = float(disk.get("target_free_gb") or 0.0)
        target_dir = str(disk.get("target_dir") or "selected drive")
        if free_gb > 0 and free_gb < required_gb:
            alt_hint = f" Try switching folder to {disk['suggested_alt_dir']}." if disk.get("suggested_alt_dir") else ""
            return (
                False,
                f"Not enough disk space in {target_dir}: {free_gb:.1f} GB free, needs ~{required_gb:.1f} GB "
                f"(model + 2 GB safety headroom).{alt_hint}",
            )

        if should_cancel and should_cancel():
            return False, "Installation cancelled."

        from core.ollama_manager import (
            ensure_ollama_running,
            find_ollama_exe,
            install_ollama_windows,
            is_ollama_running,
            pull_ollama_model,
            refresh_ollama_snapshot,
        )

        if not find_ollama_exe():
            _emit("Installing Ollama engine...", 4)
            ok_inst, msg_inst = install_ollama_windows(
                progress_callback=lambda st, p: _emit(f"Ollama: {st}", int(p * 0.35))
            )
            if not ok_inst:
                return False, f"{msg_inst} (Manual download: https://ollama.com/download)"

        if should_cancel and should_cancel():
            return False, "Installation cancelled."

        if not is_ollama_running(timeout=0.5):
            _emit("Starting local Ollama daemon...", 36)
            if not ensure_ollama_running(wait_sec=14.0):
                return False, "Ollama server could not start. Check antivirus/firewall or install manually."

        _emit(f"Downloading {target} (~{size_gb:.1f} GB)...", 40)
        ok_pull, msg_pull = pull_ollama_model(
            target,
            progress_callback=lambda st, p: _emit(f"{target}: {st}", 40 + int(p * 0.58)),
            should_cancel=should_cancel,
        )
        if not ok_pull:
            return False, msg_pull

        ok_link, msg_link = link_existing_ollama_model(target, switch_to_ollama=switch_to_ollama)
        try:
            refresh_ollama_snapshot(timeout=0.4)
        except Exception:
            pass

        _emit("Model ready & activated.", 100)
        return ok_link, (f"Installed and activated '{target}'." if ok_link else msg_link)
    except Exception as e:
        log(f"[HardwareAdvisor] install failed: {e}", "ERROR")
        return False, f"Installation error: {e}"
    finally:
        _INSTALL_LOCK.release()
