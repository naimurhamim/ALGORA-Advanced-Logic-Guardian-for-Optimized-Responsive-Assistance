# -*- coding: utf-8 -*-
"""
Algora 2.0 — Thread-safe Rotating Logger
Uses RotatingFileHandler (2MB max, 2 backups), secret redaction, and safe Windows console printing.
"""

import logging
from logging.handlers import RotatingFileHandler
import os
import re
import sys
import threading

from config import LOG_FILE

_lock = threading.Lock()
_logger = None

_SECRET_TOKEN_RE = re.compile(
    r"\b(?:gsk_[A-Za-z0-9]{10,}|AIza[0-9A-Za-z\-_]{16,}|AQ\.[A-Za-z0-9\-_.]{16,}|sk-[A-Za-z0-9\-_]{14,}|"
    r"hf_[A-Za-z0-9]{10,}|ghp_[A-Za-z0-9]{10,}|xai-[A-Za-z0-9]{10,}|csk-[A-Za-z0-9]{10,})"
)
_SECRET_KV_RE = re.compile(
    r"(?i)\b(password|passcode|api[_-]?key|secret|token)\s*([:=])\s*([^\s,;'\"]+)"
)


def _redact_secrets(text: str) -> str:
    """Mask accidental API keys, tokens, or passwords before writing logs."""
    s = str(text or "")
    if not s:
        return s
    s = _SECRET_TOKEN_RE.sub(lambda m: f"{m.group(0)[:4]}***REDACTED***", s)
    s = _SECRET_KV_RE.sub(lambda m: f"{m.group(1)}{m.group(2)}***REDACTED***", s)
    return s


def _get_logger() -> logging.Logger:
    global _logger
    if _logger is not None:
        return _logger
    with _lock:
        if _logger is not None:
            return _logger
        os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)
        logger = logging.getLogger("algora")
        logger.setLevel(logging.DEBUG)
        logger.propagate = False
        if not logger.handlers:
            handler = RotatingFileHandler(
                LOG_FILE,
                maxBytes=2 * 1024 * 1024,
                backupCount=2,
                encoding="utf-8",
            )
            fmt = logging.Formatter(
                "[%(asctime)s] [%(levelname)s] %(message)s",
                datefmt="%Y-%m-%d %H:%M:%S",
            )
            handler.setFormatter(fmt)
            logger.addHandler(handler)
        _logger = logger
        return _logger


def _safe_console_print(line: str):
    """Print to stdout without crashing when windowed (stdout=None) or on cp1252 Windows consoles."""
    if sys.stdout is None:
        return
    try:
        print(line)
    except UnicodeEncodeError:
        enc = getattr(sys.stdout, "encoding", None) or "utf-8"
        safe = line.encode(enc, errors="replace").decode(enc, errors="replace")
        try:
            print(safe)
        except Exception:
            pass
    except Exception:
        pass


def log(message: str, level: str = "INFO"):
    """Write a redacted, thread-safe log entry to rotating file and console."""
    lvl = str(level).upper().strip()
    safe_msg = _redact_secrets(message)
    logger = _get_logger()

    # Format line matching historical console style
    import datetime
    ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    console_line = f"[{ts}] [{lvl}] {safe_msg}"
    _safe_console_print(console_line)

    with _lock:
        if lvl in ("ERR", "ERROR", "CRITICAL"):
            logger.error(safe_msg)
        elif lvl in ("WARN", "WARNING"):
            logger.warning(safe_msg)
        elif lvl == "DEBUG":
            logger.debug(safe_msg)
        else:
            logger.info(safe_msg)
