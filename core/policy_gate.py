# -*- coding: utf-8 -*-
"""
A.L.G.O.R.A 2.2 -- Local Microsecond Policy Gate
Evaluates proposed UI/system actions before execution:
1. Hard-denies destructive shell commands / remote pipe executions.
2. Protects OS-confirmed password/PIN/OTP fields from blind automated typing.
3. Requires explicit user confirmation for irreversible deletes, payments, or risky UI buttons
   while passing safe cancel/back-out buttons cleanly.
(Zero Emojis)
"""

from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Any

@dataclass(frozen=True)
class PolicyVerdict:
    decision: str   # "allow" | "confirm" | "deny"
    reason: str
    code: str


_DANGEROUS_SHELL_PATTERNS = (
    re.compile(r"\brm\s+-[a-z]*[rf]{1,2}\b", re.IGNORECASE),
    re.compile(r"\bdel\s+/[fsq]+\b", re.IGNORECASE),
    re.compile(r"\brmdir\s+/s\b", re.IGNORECASE),
    re.compile(r"\bformat\s+[a-z]:", re.IGNORECASE),
    re.compile(r"\bremove-item\b[^\n]*-(?:recurse|force)\b", re.IGNORECASE),
    re.compile(r"\b(?:curl|wget)\b[^\n|]*\|\s*(?:ba)?sh\b", re.IGNORECASE),
    re.compile(r"\b(?:iwr|irm|invoke-webrequest|invoke-restmethod)\b[^\n|]*\|\s*(?:iex|invoke-expression)\b", re.IGNORECASE),
    re.compile(r"\b(?:shutdown\s+/[sr]|bcdedit|diskpart|cipher\s+/w)\b", re.IGNORECASE),
    re.compile(r"\breg\s+delete\b", re.IGNORECASE),
)

_RISKY_LABEL_RES = (
    re.compile(r"\b(?:delete|remove\s+permanently|empty\s+recycle|uninstall|format|erase|wipe)\b", re.IGNORECASE),
    re.compile(r"\b(?:pay\s+now|checkout|place\s+order|confirm\s+payment|transfer\s+money|purchase|buy\s+now)\b", re.IGNORECASE),
    re.compile(r"(?:ডিলিট|স্থায়ীভাবে\s+মুছ|পে\s+কর|টাকা\s+পাঠা)", re.IGNORECASE),
)

_BACKOUT_LABEL_RE = re.compile(
    r"\b(?:cancel|close|back|dismiss|abort|undo|no|বাতিল|বন্ধ)\b",
    re.IGNORECASE,
)


def is_dangerous_shell_text(text: str) -> bool:
    """Return True if text matches destructive shell/PowerShell execution patterns."""
    raw = (text or "").strip()
    if not raw:
        return False
    return any(p.search(raw) for p in _DANGEROUS_SHELL_PATTERNS)


def is_risky_ui_label(label: str) -> bool:
    """Return True when a UI target label expresses an irreversible delete/payment action."""
    clean = " ".join((label or "").split())
    if not clean:
        return False
    if _BACKOUT_LABEL_RE.search(clean) and "delete" not in clean.lower() and "pay" not in clean.lower():
        return False
    return any(p.search(clean) for p in _RISKY_LABEL_RES)


def evaluate_action(
    tool: str,
    params: dict[str, Any] | None = None,
    focused_entry: dict[str, Any] | None = None,
    target_element: dict[str, Any] | None = None,
) -> PolicyVerdict:
    """Microsecond safety classifier invoked before keyboard/mouse actuation tools."""
    t_name = (tool or "").strip().lower()
    p = params or {}

    if t_name in ("type_text", "open_app", "hotkey", "press_key"):
        txt = str(p.get("text") or p.get("app_name") or p.get("keys") or p.get("key") or "")
        if is_dangerous_shell_text(txt):
            return PolicyVerdict(
                decision="deny",
                reason="Blocked dangerous system/shell command by local safety policy.",
                code="dangerous_shell",
            )

    if t_name == "type_text":
        if focused_entry and bool(focused_entry.get("protected")):
            fld = str(focused_entry.get("name") or "protected field")
            return PolicyVerdict(
                decision="confirm",
                reason=f"Focused input '{fld}' is a password/protected field.",
                code="protected_entry",
            )
        raw_txt = str(p.get("text") or "")
        if is_dangerous_shell_text(raw_txt):
            return PolicyVerdict(
                decision="deny",
                reason="Blocked typing dangerous shell command.",
                code="dangerous_shell",
            )

    if t_name == "hotkey":
        combo = str(p.get("keys") or "").lower().replace(" ", "")
        if combo in ("shift+delete", "shift+del", "ctrl+shift+del", "ctrl+shift+delete"):
            return PolicyVerdict(
                decision="confirm",
                reason="Permanent delete shortcut requires confirmation.",
                code="risky_hotkey",
            )

    if t_name in ("screen_click", "click"):
        el_label = str(
            (target_element or {}).get("name")
            or p.get("query")
            or p.get("text")
            or ""
        ).strip()
        if is_risky_ui_label(el_label):
            return PolicyVerdict(
                decision="confirm",
                reason=f"Target '{el_label[:48]}' looks irreversible (delete/payment).",
                code="risky_target",
            )

    return PolicyVerdict(decision="allow", reason="safe", code="ok")
