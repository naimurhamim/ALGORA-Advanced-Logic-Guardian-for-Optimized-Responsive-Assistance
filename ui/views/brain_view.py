# -*- coding: utf-8 -*-
"""
A.L.G.O.R.A 2.0 -- Glassmorphism AI Brain, Smart Auto-Detect & Local GPU Control View (Zero Emojis)
"""

from __future__ import annotations

import datetime
import threading
import time
import webbrowser

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ui.guidebook_dialog import format_help_tip, make_guidebook_btn, make_help_badge
from ui.icons import svg_icon, svg_pixmap
from ui.qt_theme import C, FONT_MONO, FONT_UI, SCROLLBAR_CSS

# ── Frosted Midnight-Navy Glassmorphism Tokens ───────────────────────────────
_GLASS_CARD_CSS = """
    QFrame#BrainGlassCard {
        background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
            stop:0 rgba(13, 31, 62, 224), stop:1 rgba(6, 17, 37, 236));
        border: 1px solid rgba(56, 189, 248, 65);
        border-top: 1px solid rgba(125, 211, 252, 95);
        border-radius: 14px;
    }
"""

_GLASS_SUB_CSS = """
    QFrame#BrainSubCard {
        background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
            stop:0 rgba(16, 38, 74, 195), stop:1 rgba(9, 22, 46, 215));
        border: 1px solid rgba(46, 139, 255, 65);
        border-radius: 11px;
    }
"""

_GLASS_INPUT_CSS = f"""
    QLineEdit {{
        background: rgba(8, 22, 46, 215);
        color: {C.WHITE};
        border: 1px solid rgba(56, 189, 248, 70);
        border-radius: 8px;
        padding: 5px 10px;
    }}
    QLineEdit:focus {{
        border: 1px solid {C.PRI};
        background: rgba(11, 30, 62, 235);
    }}
"""

_GLASS_COMBO_CSS = f"""
    QComboBox {{
        background: rgba(10, 26, 54, 220);
        color: {C.WHITE};
        border: 1px solid rgba(56, 189, 248, 75);
        border-radius: 7px;
        padding: 4px 10px;
    }}
    QComboBox:hover {{
        border-color: {C.PRI};
    }}
    QComboBox QAbstractItemView {{
        background: {C.PANEL};
        color: {C.WHITE};
        selection-background-color: {C.PRI_GHO};
        selection-color: {C.PRI};
        border: 1px solid {C.BORDER_B};
    }}
"""

_PROVIDER_META: dict[str, dict[str, str]] = {
    "groq": {"title": "Groq (Fastest Free)", "key_hint": "gsk_... (comma or newline for backup keys)"},
    "gemini": {"title": "Google Gemini (Free)", "key_hint": "AQ.... or AIza... (comma or newline for backup keys)"},
    "xai": {"title": "xAI Grok", "key_hint": "xai-... (console.x.ai)"},
    "openrouter": {"title": "OpenRouter (Multi-Model Free)", "key_hint": "sk-or-v1-... (free :free models ready)"},
    "cerebras": {"title": "Cerebras Cloud", "key_hint": "csk-... (ultra-fast Llama)"},
    "mistral": {"title": "Mistral AI", "key_hint": "Mistral API key"},
    "deepseek": {"title": "DeepSeek", "key_hint": "sk-... (platform.deepseek.com)"},
    "nvidia": {"title": "NVIDIA NIM", "key_hint": "nvapi-..."},
    "cloudflare": {"title": "Cloudflare Workers AI", "key_hint": "API token + Account ID"},
    "cohere": {"title": "Cohere", "key_hint": "Cohere API key"},
    "openai": {"title": "OpenAI (ChatGPT API)", "key_hint": "sk-proj-... or sk-..."},
    "claude": {"title": "Anthropic Claude", "key_hint": "sk-ant-..."},
    "custom": {"title": "Custom OpenAI Endpoint", "key_hint": "API key for custom /v1/chat/completions"},
}

_PROVIDER_CONSOLES: dict[str, str] = {
    "groq": "https://console.groq.com/keys",
    "gemini": "https://aistudio.google.com/apikey",
    "xai": "https://console.x.ai/",
    "openrouter": "https://openrouter.ai/keys",
    "cerebras": "https://cloud.cerebras.ai/",
    "mistral": "https://console.mistral.ai/api-keys/",
    "deepseek": "https://platform.deepseek.com/api_keys",
    "nvidia": "https://build.nvidia.com/",
    "cloudflare": "https://dash.cloudflare.com/",
    "cohere": "https://dashboard.cohere.com/api-keys",
    "openai": "https://platform.openai.com/api-keys",
    "claude": "https://console.anthropic.com/",
}


def _glass_panel(
    title: str,
    subtitle: str,
    icon_name: str,
    badge_text: str = "",
    help_tip: str = "",
    guide_cb=None,
    guide_topic: str = "",
    guide_tip: str = "",
) -> tuple[QFrame, QVBoxLayout]:
    """Create a Midnight-Navy frosted glass section card with clear title + beginner subtitle."""
    card = QFrame()
    card.setObjectName("BrainGlassCard")
    card.setStyleSheet(_GLASS_CARD_CSS)
    outer = QVBoxLayout(card)
    outer.setContentsMargins(16, 14, 16, 14)
    outer.setSpacing(10)

    hdr = QHBoxLayout()
    hdr.setSpacing(10)
    ico_wrap = QFrame()
    ico_wrap.setFixedSize(34, 34)
    ico_wrap.setStyleSheet(
        "QFrame { background: rgba(0, 212, 255, 28); border: 1px solid rgba(0, 212, 255, 90); border-radius: 9px; }"
    )
    iw_lay = QVBoxLayout(ico_wrap)
    iw_lay.setContentsMargins(0, 0, 0, 0)
    ico = QLabel()
    ico.setPixmap(svg_pixmap(icon_name, C.PRI, 17))
    ico.setAlignment(Qt.AlignmentFlag.AlignCenter)
    ico.setStyleSheet("background: transparent; border: none;")
    iw_lay.addWidget(ico)
    hdr.addWidget(ico_wrap)

    tcol = QVBoxLayout()
    tcol.setSpacing(2)

    title_row = QHBoxLayout()
    title_row.setContentsMargins(0, 0, 0, 0)
    title_row.setSpacing(6)
    tlbl = QLabel(title)
    tlbl.setFont(QFont(FONT_UI, 10, QFont.Weight.Bold))
    tlbl.setStyleSheet(f"color: {C.WHITE}; background: transparent; border: none;")
    title_row.addWidget(tlbl)
    if help_tip:
        title_row.addWidget(make_help_badge(help_tip, title=title, size=17))
    title_row.addStretch()
    tcol.addLayout(title_row)

    slbl = QLabel(subtitle)
    slbl.setFont(QFont(FONT_UI, 8))
    slbl.setWordWrap(True)
    slbl.setStyleSheet(f"color: {C.TEXT_MED}; background: transparent; border: none;")
    tcol.addWidget(slbl)
    hdr.addLayout(tcol, stretch=1)

    if callable(guide_cb) and guide_topic:
        hdr.addWidget(make_guidebook_btn(guide_topic, guide_cb, tip=guide_tip, compact=True))

    if badge_text:
        b = QLabel(badge_text)
        b.setFont(QFont(FONT_MONO, 7, QFont.Weight.Bold))
        b.setStyleSheet(
            f"color: {C.PRI}; background: rgba(0, 212, 255, 22); "
            "border: 1px solid rgba(0, 212, 255, 75); border-radius: 10px; padding: 3px 9px;"
        )
        hdr.addWidget(b)

    outer.addLayout(hdr)
    body = QVBoxLayout()
    body.setSpacing(8)
    outer.addLayout(body)
    return card, body


def _open_url_safe(url: str):
    if url:
        try:
            webbrowser.open(url)
        except Exception:
            pass


def _fmt_duration(sec: float) -> str:
    s = max(0.0, float(sec))
    if s < 0.001:
        return "0.0s"
    if s < 60.0:
        return f"{s:.1f}s"
    mins, rem = divmod(int(round(s)), 60)
    hrs, mins = divmod(mins, 60)
    if hrs > 0:
        return f"{hrs}h {mins}m"
    return f"{mins}m {rem}s"


def _fmt_ago(ts: float) -> str:
    if not ts or ts <= 0:
        return "legacy count"
    diff = max(0, int(time.time() - ts))
    if diff < 10:
        return "just now"
    if diff < 60:
        return f"{diff}s ago"
    if diff < 3600:
        return f"{diff // 60}m ago"
    if diff < 86400:
        return f"{diff // 3600}h ago"
    return f"{diff // 86400}d ago"


class ProviderCardWidget(QFrame):
    """Self-contained Glassmorphism provider card updating strictly in-place (zero lag)."""

    _status_sig = pyqtSignal(str, str)       # (message, tone: info|ok|warn|err)
    _verify_done_sig = pyqtSignal(object)    # result dict from verify_and_ping_provider
    _models_done_sig = pyqtSignal(bool, str, list)

    def __init__(
        self,
        provider: str,
        on_activate,
        on_remove,
        on_state_changed,
        parent=None,
    ):
        super().__init__(parent)
        self.provider = provider
        self._on_activate = on_activate
        self._on_remove = on_remove
        self._on_state_changed = on_state_changed
        self._disposed = False
        self._dirty = False
        self._busy = False
        self._last_ping_ms = 0
        self._last_status_tone = ""
        self._last_status_msg = ""

        self.setObjectName("ProviderGlassCard")
        self._status_sig.connect(self._apply_inline_status)
        self._verify_done_sig.connect(self._on_verify_finished)
        self._models_done_sig.connect(self._on_models_finished)

        self._build_ui()
        self.sync_from_router(is_active=False)

    def mark_disposed(self):
        self._disposed = True

    def _build_ui(self):
        from core.env_manager import get_env
        from core.llm_router import PROVIDERS, get_router

        spec = PROVIDERS[self.provider]
        meta = _PROVIDER_META.get(self.provider, {})
        title = meta.get("title", self.provider.upper())
        key_hint = meta.get("key_hint", f"{spec.get('key_env', '')} (comma/newline for backups)")
        key_env = spec.get("key_env", "")

        root = QVBoxLayout(self)
        root.setContentsMargins(13, 11, 13, 11)
        root.setSpacing(8)

        # Header row: Name + Key count pill + Status pill + Use/Active + Remove
        top = QHBoxLayout()
        top.setSpacing(6)

        self._title_lbl = QLabel(title)
        self._title_lbl.setFont(QFont(FONT_UI, 9, QFont.Weight.Bold))
        self._title_lbl.setStyleSheet(f"color: {C.WHITE}; background: transparent; border: none;")
        top.addWidget(self._title_lbl)

        self._key_count_lbl = QLabel("")
        self._key_count_lbl.setFont(QFont(FONT_MONO, 7))
        self._key_count_lbl.setStyleSheet(
            f"color: {C.PRI}; background: rgba(0, 212, 255, 22); "
            "border: 1px solid rgba(0, 212, 255, 65); border-radius: 8px; padding: 1px 6px;"
        )
        self._key_count_lbl.setVisible(False)
        top.addWidget(self._key_count_lbl)

        self._badge_lbl = QLabel("[READY]")
        self._badge_lbl.setFont(QFont(FONT_MONO, 7, QFont.Weight.Bold))
        top.addWidget(self._badge_lbl)
        top.addStretch()

        self._use_btn = QPushButton("Use")
        self._use_btn.setFixedHeight(25)
        self._use_btn.setMinimumWidth(56)
        self._use_btn.setFont(QFont(FONT_UI, 7, QFont.Weight.Bold))
        self._use_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._use_btn.clicked.connect(lambda: self._on_activate(self.provider))
        top.addWidget(self._use_btn)

        self._rm_btn = QPushButton()
        self._rm_btn.setIcon(svg_icon("trash-2", C.TEXT_MED, 13))
        self._rm_btn.setFixedSize(25, 25)
        self._rm_btn.setToolTip("Clear key & hide this provider card")
        self._rm_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._rm_btn.setStyleSheet(
            "QPushButton { background: rgba(244, 63, 94, 22); border: 1px solid rgba(244, 63, 94, 70); border-radius: 5px; }"
            "QPushButton:hover { background: rgba(244, 63, 94, 55); }"
        )
        self._rm_btn.clicked.connect(self._handle_remove)
        top.addWidget(self._rm_btn)
        root.addLayout(top)

        # Optional custom Base URL / Cloudflare Account ID row
        self._base_url_inp: QLineEdit | None = None
        if self.provider == "custom":
            from core.app_settings import get_setting
            u_row = QHBoxLayout()
            u_row.setSpacing(6)
            ulbl = QLabel("Endpoint URL:")
            ulbl.setFont(QFont(FONT_UI, 8))
            ulbl.setStyleSheet(f"color: {C.TEXT_MED}; background: transparent; border: none;")
            u_row.addWidget(ulbl)
            self._base_url_inp = QLineEdit(str(get_setting("custom_llm_base_url", "") or get_env("CUSTOM_LLM_BASE_URL", "")))
            self._base_url_inp.setPlaceholderText("https://api.example.com/v1/chat/completions")
            self._base_url_inp.setFixedHeight(27)
            self._base_url_inp.setFont(QFont(FONT_MONO, 8))
            self._base_url_inp.setStyleSheet(_GLASS_INPUT_CSS)
            self._base_url_inp.textChanged.connect(self._mark_dirty)
            u_row.addWidget(self._base_url_inp, stretch=1)
            root.addLayout(u_row)

        self._cf_acct_inp: QLineEdit | None = None
        if self.provider == "cloudflare":
            c_row = QHBoxLayout()
            c_row.setSpacing(6)
            clbl = QLabel("Account ID:")
            clbl.setFont(QFont(FONT_UI, 8))
            clbl.setStyleSheet(f"color: {C.TEXT_MED}; background: transparent; border: none;")
            c_row.addWidget(clbl)
            self._cf_acct_inp = QLineEdit(get_env("CLOUDFLARE_ACCOUNT_ID", ""))
            self._cf_acct_inp.setPlaceholderText("Cloudflare Account ID")
            self._cf_acct_inp.setFixedHeight(27)
            self._cf_acct_inp.setFont(QFont(FONT_MONO, 8))
            self._cf_acct_inp.setStyleSheet(_GLASS_INPUT_CSS)
            self._cf_acct_inp.textChanged.connect(self._mark_dirty)
            c_row.addWidget(self._cf_acct_inp, stretch=1)
            root.addLayout(c_row)

        # API Key Row: Input + Eye + Paste + Save
        key_row = QHBoxLayout()
        key_row.setSpacing(5)
        self._key_inp = QLineEdit()
        self._key_inp.setEchoMode(QLineEdit.EchoMode.Password)
        self._key_inp.setPlaceholderText(key_hint)
        self._key_inp.setFixedHeight(28)
        self._key_inp.setFont(QFont(FONT_MONO, 8))
        self._key_inp.setStyleSheet(_GLASS_INPUT_CSS)
        if key_env:
            cur_val = get_env(key_env)
            if cur_val:
                self._key_inp.setText(cur_val)
        self._key_inp.textChanged.connect(self._mark_dirty)
        key_row.addWidget(self._key_inp, stretch=1)

        self._eye_btn = QPushButton()
        self._eye_btn.setIcon(svg_icon("eye", C.TEXT_MED, 13))
        self._eye_btn.setFixedSize(28, 28)
        self._eye_btn.setToolTip("Show / Hide API key")
        self._eye_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._eye_btn.setStyleSheet("QPushButton { background: rgba(14, 32, 62, 200); border: 1px solid rgba(56, 189, 248, 55); border-radius: 6px; }")
        self._eye_btn.clicked.connect(self._toggle_eye)
        key_row.addWidget(self._eye_btn)

        self._paste_btn = QPushButton(" Paste")
        self._paste_btn.setIcon(svg_icon("clipboard", C.PRI, 12))
        self._paste_btn.setFixedHeight(28)
        self._paste_btn.setFont(QFont(FONT_UI, 7, QFont.Weight.Bold))
        self._paste_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._paste_btn.setStyleSheet(
            f"QPushButton {{ background: rgba(0, 212, 255, 22); color: {C.PRI}; "
            f"border: 1px solid rgba(0, 212, 255, 70); border-radius: 6px; padding: 0 8px; }}"
        )
        self._paste_btn.clicked.connect(self._paste_from_clipboard)
        key_row.addWidget(self._paste_btn)

        self._save_btn = QPushButton("Saved")
        self._save_btn.setFixedHeight(28)
        self._save_btn.setFont(QFont(FONT_UI, 7, QFont.Weight.Bold))
        self._save_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._save_btn.clicked.connect(lambda: self._save_inputs(quiet=False))
        key_row.addWidget(self._save_btn)
        root.addLayout(key_row)

        # Priority Models input + Set
        mod_row = QHBoxLayout()
        mod_row.setSpacing(5)
        mlbl = QLabel("Models:")
        mlbl.setFont(QFont(FONT_UI, 7, QFont.Weight.DemiBold))
        mlbl.setStyleSheet(f"color: {C.TEXT_MED}; background: transparent; border: none;")
        mod_row.addWidget(mlbl)

        self._models_inp = QLineEdit()
        self._models_inp.setPlaceholderText("Best model first, comma-separated")
        self._models_inp.setFixedHeight(26)
        self._models_inp.setFont(QFont(FONT_MONO, 8))
        self._models_inp.setStyleSheet(_GLASS_INPUT_CSS)
        self._models_inp.setText(", ".join(get_router().get_models(self.provider)))
        mod_row.addWidget(self._models_inp, stretch=1)

        mod_set_btn = QPushButton("Set")
        mod_set_btn.setFixedSize(40, 26)
        mod_set_btn.setFont(QFont(FONT_UI, 7, QFont.Weight.Bold))
        mod_set_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        mod_set_btn.setStyleSheet(
            f"QPushButton {{ background: rgba(14, 32, 62, 210); color: {C.PRI}; border: 1px solid rgba(56, 189, 248, 70); border-radius: 6px; }}"
        )
        mod_set_btn.clicked.connect(self._save_models_manual)
        mod_row.addWidget(mod_set_btn)
        root.addLayout(mod_row)

        # Quick Clickable Model Chips (Top 4)
        self._chips_host = QWidget()
        self._chips_host.setStyleSheet("background: transparent;")
        self._chips_lay = QHBoxLayout(self._chips_host)
        self._chips_lay.setContentsMargins(0, 0, 0, 0)
        self._chips_lay.setSpacing(5)
        root.addWidget(self._chips_host)

        # Live Discovered Models Dropdown + +Top + Load Models
        disc_row = QHBoxLayout()
        disc_row.setSpacing(5)
        self._disc_combo = QComboBox()
        self._disc_combo.setFixedHeight(26)
        self._disc_combo.setFont(QFont(FONT_MONO, 7))
        self._disc_combo.setStyleSheet(_GLASS_COMBO_CSS)
        disc_row.addWidget(self._disc_combo, stretch=1)

        add_top_btn = QPushButton("+Top")
        add_top_btn.setFixedSize(46, 26)
        add_top_btn.setFont(QFont(FONT_UI, 7, QFont.Weight.Bold))
        add_top_btn.setToolTip("Set picked live model as #1 primary model")
        add_top_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        add_top_btn.setStyleSheet(
            f"QPushButton {{ background: rgba(0, 212, 255, 24); color: {C.PRI}; border: 1px solid rgba(0, 212, 255, 70); border-radius: 6px; }}"
        )
        add_top_btn.clicked.connect(self._promote_combo_model)
        disc_row.addWidget(add_top_btn)

        self._load_mod_btn = QPushButton(" Load Models")
        self._load_mod_btn.setIcon(svg_icon("refresh-cw", C.TEXT, 11))
        self._load_mod_btn.setFixedHeight(26)
        self._load_mod_btn.setFont(QFont(FONT_UI, 7, QFont.Weight.Bold))
        self._load_mod_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._load_mod_btn.setStyleSheet(
            f"QPushButton {{ background: rgba(14, 32, 62, 210); color: {C.TEXT}; border: 1px solid rgba(56, 189, 248, 60); border-radius: 6px; padding: 0 8px; }}"
        )
        self._load_mod_btn.clicked.connect(self._run_load_models)
        disc_row.addWidget(self._load_mod_btn)
        root.addLayout(disc_row)

        # Primary Actions Row: Test API (Ping + Best Model) + Open Console link
        act_row = QHBoxLayout()
        act_row.setSpacing(6)
        self._test_btn = QPushButton(" Test API (Ping & Auto Best Model)")
        self._test_btn.setIcon(svg_icon("zap", C.BG, 12))
        self._test_btn.setFixedHeight(29)
        self._test_btn.setFont(QFont(FONT_UI, 8, QFont.Weight.Bold))
        self._test_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._test_btn.setStyleSheet(
            f"QPushButton {{ background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {C.PRI}, stop:1 {C.GREEN}); "
            f"color: #02111F; border: none; border-radius: 7px; padding: 0 12px; }}"
            f"QPushButton:disabled {{ background: {C.PANEL2}; color: {C.TEXT_DIM}; }}"
        )
        self._test_btn.clicked.connect(self._run_test_ping)
        act_row.addWidget(self._test_btn, stretch=1)

        portal = _PROVIDER_CONSOLES.get(self.provider, "")
        if portal:
            link_btn = QPushButton(" Key Portal")
            link_btn.setIcon(svg_icon("external-link", C.TEXT_MED, 11))
            link_btn.setFixedHeight(29)
            link_btn.setFont(QFont(FONT_UI, 7, QFont.Weight.DemiBold))
            link_btn.setToolTip(portal)
            link_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            link_btn.setStyleSheet(
                f"QPushButton {{ background: rgba(14, 32, 62, 200); color: {C.TEXT_MED}; "
                f"border: 1px solid rgba(56, 189, 248, 55); border-radius: 7px; padding: 0 9px; }}"
                f"QPushButton:hover {{ color: {C.PRI}; border-color: {C.PRI}; }}"
            )
            link_btn.clicked.connect(lambda _c=False, u=portal: _open_url_safe(u))
            act_row.addWidget(link_btn)
        root.addLayout(act_row)

        # Inline Live Status Banner (right inside this card!)
        self._status_lbl = QLabel("")
        self._status_lbl.setFont(QFont(FONT_MONO, 7))
        self._status_lbl.setWordWrap(True)
        self._status_lbl.setVisible(False)
        root.addWidget(self._status_lbl)

        self._style_save_btn()

    def _style_save_btn(self):
        if self._dirty:
            self._save_btn.setText("Save")
            self._save_btn.setStyleSheet(
                f"QPushButton {{ background: {C.GREEN}; color: #02111F; border: none; border-radius: 6px; padding: 0 10px; }}"
            )
        else:
            self._save_btn.setText("Saved")
            self._save_btn.setStyleSheet(
                f"QPushButton {{ background: rgba(14, 32, 62, 180); color: {C.TEXT_DIM}; border: 1px solid rgba(56, 189, 248, 40); border-radius: 6px; padding: 0 10px; }}"
            )

    def _mark_dirty(self):
        if self._disposed:
            return
        self._dirty = True
        self._style_save_btn()

    def _toggle_eye(self):
        is_pw = (self._key_inp.echoMode() == QLineEdit.EchoMode.Password)
        self._key_inp.setEchoMode(QLineEdit.EchoMode.Normal if is_pw else QLineEdit.EchoMode.Password)
        self._eye_btn.setIcon(svg_icon("eye-off" if is_pw else "eye", C.PRI if is_pw else C.TEXT_MED, 13))

    def _paste_from_clipboard(self):
        cb = QApplication.clipboard()
        txt = (cb.text() or "").strip() if cb else ""
        if not txt:
            self._apply_inline_status("Clipboard is empty.", "warn")
            return
        self._key_inp.setText(txt)
        self._save_inputs(quiet=False)

    def _save_inputs(self, quiet: bool = False):
        from core.app_settings import set_setting
        from core.env_manager import update_env
        from core.llm_router import PROVIDERS, get_router

        spec = PROVIDERS[self.provider]
        key_env = spec.get("key_env", "")
        raw_k = self._key_inp.text().strip()
        if self._base_url_inp is not None:
            url_v = self._base_url_inp.text().strip()
            set_setting("custom_llm_base_url", url_v)
            update_env("CUSTOM_LLM_BASE_URL", url_v)
        if self._cf_acct_inp is not None:
            update_env("CLOUDFLARE_ACCOUNT_ID", self._cf_acct_inp.text().strip())
        if key_env:
            update_env(key_env, raw_k)

        router = get_router()
        router.reset_cooldowns(self.provider)
        self._dirty = False
        self._style_save_btn()
        if not quiet:
            if raw_k:
                self._apply_inline_status("Encrypted & saved via Windows DPAPI.", "ok")
            else:
                self._apply_inline_status("Key cleared from vault.", "warn")
        self._on_state_changed(self.provider)

    def _save_models_manual(self):
        from core.llm_router import get_router

        router = get_router()
        router.set_models(self.provider, self._models_inp.text())
        self._rebuild_model_chips()
        self._apply_inline_status("Model priority list updated.", "ok")
        self._on_state_changed(self.provider)

    def _promote_model_name(self, model_name: str):
        from core.llm_router import get_router

        picked = (model_name or "").strip()
        if not picked:
            return
        cur = [x.strip() for x in self._models_inp.text().split(",") if x.strip()]
        updated = [picked] + [x for x in cur if x != picked]
        get_router().set_models(self.provider, updated)
        self._models_inp.setText(", ".join(updated))
        self._rebuild_model_chips()
        self._apply_inline_status(f"Primary model set to: {picked}", "ok")
        self._on_state_changed(self.provider)

    def _promote_combo_model(self):
        picked = str(self._disc_combo.currentData() or self._disc_combo.currentText() or "").strip()
        self._promote_model_name(picked)

    def _rebuild_model_chips(self):
        from core.llm_router import get_router

        while self._chips_lay.count():
            item = self._chips_lay.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()

        router = get_router()
        active_models = router.get_models(self.provider)
        discovered = router.get_discovered_models(self.provider, probe_ollama=False)
        pool: list[str] = []
        for m in active_models + discovered:
            if m and m not in pool:
                pool.append(m)
        top_chips = pool[:3]
        primary = active_models[0] if active_models else ""

        for mname in top_chips:
            is_sel = (mname == primary)
            short = mname if len(mname) <= 24 else (mname[:21] + "...")
            chip = QPushButton(short)
            chip.setFixedHeight(22)
            chip.setFont(QFont(FONT_MONO, 7, QFont.Weight.Bold if is_sel else QFont.Weight.Normal))
            chip.setToolTip(f"Click to make '{mname}' your #1 model")
            chip.setCursor(Qt.CursorShape.PointingHandCursor)
            chip.setStyleSheet(
                f"QPushButton {{ background: {'rgba(0, 212, 255, 42)' if is_sel else 'rgba(12, 28, 56, 180)'}; "
                f"color: {C.PRI if is_sel else C.TEXT_MED}; "
                f"border: 1px solid {C.PRI if is_sel else 'rgba(56, 189, 248, 45)'}; border-radius: 11px; padding: 0 8px; }}"
                f"QPushButton:hover {{ border-color: {C.PRI}; color: {C.WHITE}; }}"
            )
            chip.clicked.connect(lambda _c=False, mn=mname: self._promote_model_name(mn))
            self._chips_lay.addWidget(chip)
        self._chips_lay.addStretch()
        self._chips_host.setVisible(bool(top_chips))

    def _refill_discovered_combo(self):
        from core.llm_router import get_router

        cur_data = str(self._disc_combo.currentData() or "")
        self._disc_combo.blockSignals(True)
        self._disc_combo.clear()
        for dm in get_router().get_discovered_models(self.provider, probe_ollama=False):
            self._disc_combo.addItem(dm, dm)
        if cur_data:
            idx = self._disc_combo.findData(cur_data)
            if idx >= 0:
                self._disc_combo.setCurrentIndex(idx)
        self._disc_combo.blockSignals(False)

    def _apply_inline_status(self, message: str, tone: str = "info"):
        if self._disposed:
            return
        self._last_status_msg = message
        self._last_status_tone = tone
        pal = {
            "ok": (C.GREEN, "rgba(34, 229, 139, 22)", "rgba(34, 229, 139, 85)"),
            "warn": (C.ACC2, "rgba(245, 158, 11, 22)", "rgba(245, 158, 11, 85)"),
            "err": (C.RED, "rgba(244, 63, 94, 24)", "rgba(244, 63, 94, 95)"),
            "info": (C.PRI, "rgba(0, 212, 255, 22)", "rgba(0, 212, 255, 80)"),
        }.get(tone, (C.PRI, "rgba(0, 212, 255, 22)", "rgba(0, 212, 255, 80)"))
        fg, bg, br = pal
        self._status_lbl.setText(message)
        self._status_lbl.setStyleSheet(
            f"color: {fg}; background: {bg}; border: 1px solid {br}; "
            "border-radius: 7px; padding: 6px 8px;"
        )
        self._status_lbl.setVisible(bool(message))

    def _run_test_ping(self):
        if self._busy or self._disposed:
            return
        raw_k = self._key_inp.text().strip()
        if not raw_k:
            self._apply_inline_status("Paste an API key first before testing.", "warn")
            return
        if self._dirty:
            self._save_inputs(quiet=True)

        self._busy = True
        self._test_btn.setEnabled(False)
        self._test_btn.setText("Testing connection...")
        self._load_mod_btn.setEnabled(False)
        self._badge_lbl.setText("[TESTING...]")
        self._badge_lbl.setStyleSheet(f"color: {C.PRI}; background: transparent; border: none;")
        self._apply_inline_status(f"Checking {self.provider.upper()} key(s) & fetching live models...", "info")

        def _bg():
            from core.llm_router import get_router

            res = get_router().verify_and_ping_provider(
                self.provider,
                raw_keys=raw_k,
                force_refresh=True,
                auto_select_best=True,
                progress_cb=lambda msg: self._status_sig.emit(msg, "info") if not self._disposed else None,
            )
            if not self._disposed:
                self._verify_done_sig.emit(res)

        threading.Thread(target=_bg, daemon=True).start()

    def _on_verify_finished(self, res: object):
        if self._disposed:
            return
        self._busy = False
        self._test_btn.setEnabled(True)
        self._test_btn.setText(" Test API (Ping & Auto Best Model)")
        self._load_mod_btn.setEnabled(True)

        if isinstance(res, dict):
            ok = bool(res.get("ok"))
            rate_lim = bool(res.get("rate_limited"))
            self._last_ping_ms = int(res.get("ping_ms") or 0)
            tone = "ok" if ok else ("warn" if rate_lim else "err")
            self._apply_inline_status(str(res.get("message", "")), tone)

            from core.llm_router import get_router
            self._models_inp.setText(", ".join(get_router().get_models(self.provider)))
            self._refill_discovered_combo()
            self._rebuild_model_chips()
        self._on_state_changed(self.provider)

    def _run_load_models(self):
        if self._busy or self._disposed:
            return
        raw_k = self._key_inp.text().strip()
        if not raw_k:
            self._apply_inline_status("Paste an API key first to load live models.", "warn")
            return
        if self._dirty:
            self._save_inputs(quiet=True)

        self._busy = True
        self._load_mod_btn.setEnabled(False)
        self._load_mod_btn.setText("Loading...")
        self._apply_inline_status(f"Fetching live models from {self.provider.upper()}...", "info")

        def _bg():
            from core.llm_router import get_router
            try:
                mods = get_router().fetch_provider_models(self.provider, api_key=raw_k.split(",")[0].strip(), force_refresh=True)
                if not self._disposed:
                    self._models_done_sig.emit(bool(mods), f"Loaded {len(mods)} live models.", mods)
            except Exception as e:
                if not self._disposed:
                    self._models_done_sig.emit(False, str(e)[:100], [])

        threading.Thread(target=_bg, daemon=True).start()

    def _on_models_finished(self, ok: bool, msg: str, _mods: list):
        if self._disposed:
            return
        self._busy = False
        self._load_mod_btn.setEnabled(True)
        self._load_mod_btn.setText(" Load Models")
        self._refill_discovered_combo()
        self._rebuild_model_chips()
        self._apply_inline_status(msg, "ok" if ok else "warn")

    def _handle_remove(self):
        from core.env_manager import update_env
        from core.llm_router import PROVIDERS, get_router

        key_env = PROVIDERS[self.provider].get("key_env", "")
        if key_env:
            update_env(key_env, "")
        get_router().reset_cooldowns(self.provider)
        self._on_remove(self.provider)

    def sync_from_router(self, is_active: bool):
        """Synchronize card styling, key count, badge, and model pills in-place (0ms)."""
        if self._disposed:
            return
        from core.env_manager import get_env
        from core.llm_router import PROVIDERS, get_router, parse_api_keys

        router = get_router()
        spec = PROVIDERS[self.provider]
        key_env = spec.get("key_env", "")
        if not self._dirty and key_env:
            cur_k = get_env(key_env)
            if self._key_inp.text() != cur_k:
                self._key_inp.blockSignals(True)
                self._key_inp.setText(cur_k)
                self._key_inp.blockSignals(False)

        keys = parse_api_keys(self._key_inp.text())
        if len(keys) > 1:
            self._key_count_lbl.setText(f"{len(keys)} keys")
            self._key_count_lbl.setVisible(True)
        else:
            self._key_count_lbl.setVisible(False)

        statuses = {s["name"]: s for s in router.get_provider_status(probe_ollama=False)}
        st = statuses.get(self.provider, {})
        st_code = st.get("status", "ready")
        cd_rem = st.get("cooldown_remaining", 0)
        has_keys = bool(st.get("has_keys"))

        if not self._busy:
            if st_code == "invalid":
                bcol, btxt = C.RED, "INVALID"
            elif st_code == "cooldown":
                bcol, btxt = C.ACC2, f"COOLDOWN {cd_rem}s"
            elif not keys:
                bcol, btxt = C.TEXT_DIM, "NO KEY"
            elif self._last_ping_ms > 0:
                bcol, btxt = C.GREEN, f"CONNECTED {self._last_ping_ms}ms"
            else:
                bcol, btxt = C.GREEN, "READY"
            self._badge_lbl.setText(f"[{btxt}]")
            self._badge_lbl.setStyleSheet(f"color: {bcol}; background: transparent; border: none;")

        # Card active border glow
        border = C.PRI if is_active else "rgba(56, 189, 248, 65)"
        bg = (
            "qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 rgba(12, 42, 76, 232), stop:1 rgba(6, 20, 42, 240))"
            if is_active
            else "qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 rgba(15, 34, 68, 218), stop:1 rgba(7, 19, 41, 232))"
        )
        self.setStyleSheet(
            f"QFrame#ProviderGlassCard {{ background: {bg}; border: 1px solid {border}; border-radius: 12px; }}"
        )
        self._title_lbl.setStyleSheet(f"color: {C.PRI if is_active else C.WHITE}; background: transparent; border: none;")

        self._use_btn.setText("Active" if is_active else "Use")
        self._use_btn.setEnabled(has_keys and not is_active)
        if is_active:
            self._use_btn.setStyleSheet(
                f"QPushButton {{ background: {C.PRI_GHO}; color: {C.PRI}; border: 1px solid {C.PRI}; border-radius: 6px; }}"
            )
        else:
            self._use_btn.setStyleSheet(
                f"QPushButton {{ background: {C.PRI_DIM}; color: #02111F; border: 1px solid {C.PRI_DIM}; border-radius: 6px; }}"
                f"QPushButton:disabled {{ background: {C.PANEL2}; color: {C.TEXT_DIM}; border-color: {C.BORDER}; }}"
            )

        models_txt = ", ".join(router.get_models(self.provider))
        if not self._models_inp.hasFocus() and self._models_inp.text() != models_txt:
            self._models_inp.setText(models_txt)
        self._refill_discovered_combo()
        self._rebuild_model_chips()


class ApiGuidebookCard(QFrame):
    """Collapsible bilingual (English / Bangla) step-by-step free API Key guide."""

    _GUIDES = (
        {
            "chip": "Groq (Fastest Free)",
            "en_title": "Groq Console — Fastest Free AI (No Card)",
            "bn_title": "Groq Console — সবচেয়ে দ্রুত ও ফ্রি (কার্ড লাগবে না)",
            "fmt": "gsk_...",
            "url": "https://console.groq.com/keys",
            "en_steps": [
                "Click 'Open Key Portal' below to open console.groq.com/keys.",
                "Sign in with Google or email (no credit card needed).",
                "Click 'Create API Key', give it any name, and copy the key (starts with gsk_).",
                "Paste it into Smart Quick-Add above and click 'Auto-Detect & Connect'.",
            ],
            "bn_steps": [
                "নিচের 'Open Key Portal' বাটনে ক্লিক করে console.groq.com/keys খুলুন।",
                "Google বা ইমেইল দিয়ে সাইন-ইন করুন (কোনো কার্ড লাগবে না)।",
                "'Create API Key' চেপে একটি নাম দিয়ে gsk_... কী কপি করুন।",
                "উপরের Smart Quick-Add ঘরে পেস্ট করে 'Auto-Detect & Connect' চাপুন!",
            ],
        },
        {
            "chip": "Gemini (Free)",
            "en_title": "Google AI Studio — Gemini Free Tier",
            "bn_title": "Google AI Studio — Gemini ফ্রি টিয়ার (Gmail)",
            "fmt": "AQ.... / AIza...",
            "url": "https://aistudio.google.com/apikey",
            "en_steps": [
                "Click 'Open Key Portal' to open aistudio.google.com/apikey.",
                "Sign in with your Gmail and click 'Create API key'.",
                "Copy the AQ.... or AIza... key and paste it into Smart Quick-Add above.",
            ],
            "bn_steps": [
                "'Open Key Portal'-এ ক্লিক করে aistudio.google.com/apikey ওপেন করুন।",
                "আপনার Gmail দিয়ে সাইন-ইন করে 'Create API key' ক্লিক করুন।",
                "তৈরি হওয়া AQ.... বা AIza... কী কপি করে উপরের Smart Quick-Add-এ পেস্ট করুন।",
            ],
        },
        {
            "chip": "OpenRouter (Free)",
            "en_title": "OpenRouter — Multiple Free :free Models",
            "bn_title": "OpenRouter — এক কী-তে অনেক ফ্রি মডেল",
            "fmt": "sk-or-v1-...",
            "url": "https://openrouter.ai/keys",
            "en_steps": [
                "Open openrouter.ai/keys and sign in with Google or GitHub.",
                "Click 'Create Key', leave Credit Limit empty, and copy the sk-or-... key.",
                "Paste above — ALGORA automatically picks the best free model.",
            ],
            "bn_steps": [
                "openrouter.ai/keys খুলে Google বা GitHub দিয়ে লগইন করুন।",
                "'Create Key' দিয়ে Credit Limit খালি রেখে sk-or-... কী কপি করুন।",
                "উপরে পেস্ট করুন — অ্যালগোরা নিজেই সেরা ফ্রি মডেল বেছে নেবে।",
            ],
        },
        {
            "chip": "xAI Grok",
            "en_title": "xAI Console — Grok API",
            "bn_title": "xAI Console — Grok API",
            "fmt": "xai-...",
            "url": "https://console.x.ai/",
            "en_steps": [
                "Open console.x.ai, sign in, and open 'API Keys' on the left.",
                "Create a key starting with xai- and paste it into Smart Quick-Add above.",
            ],
            "bn_steps": [
                "console.x.ai-তে লগইন করে বাম মেনু থেকে 'API Keys'-এ যান।",
                "xai- দিয়ে শুরু কী তৈরি করে উপরের Smart Quick-Add বক্সে পেস্ট করুন।",
            ],
        },
    )

    def __init__(self, parent=None):
        super().__init__(parent)
        self._expanded = False
        self._bangla = False
        self._idx = 0
        self.setObjectName("BrainSubCard")
        self.setStyleSheet(_GLASS_SUB_CSS)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(12, 9, 12, 9)
        outer.setSpacing(8)

        self._toggle_btn = QPushButton(" Need a Free API Key? Click Here for Step-by-Step Guide (English / বাংলা)")
        self._toggle_btn.setIcon(svg_icon("book-open", C.PRI, 14))
        self._toggle_btn.setFont(QFont(FONT_UI, 8, QFont.Weight.Bold))
        self._toggle_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._toggle_btn.setStyleSheet(
            f"QPushButton {{ background: transparent; color: {C.PRI}; border: none; text-align: left; padding: 2px 0; }}"
            f"QPushButton:hover {{ color: {C.WHITE}; }}"
        )
        self._toggle_btn.clicked.connect(self._toggle)
        outer.addWidget(self._toggle_btn)

        self._body = QWidget()
        self._body.setStyleSheet("background: transparent;")
        bl = QVBoxLayout(self._body)
        bl.setContentsMargins(0, 4, 0, 2)
        bl.setSpacing(8)

        top = QHBoxLayout()
        top.setSpacing(6)
        self._chip_btns: list[QPushButton] = []
        for i, g in enumerate(self._GUIDES):
            cb = QPushButton(g["chip"])
            cb.setFixedHeight(24)
            cb.setFont(QFont(FONT_UI, 7, QFont.Weight.Bold))
            cb.setCursor(Qt.CursorShape.PointingHandCursor)
            cb.clicked.connect(lambda _c=False, idx=i: self._select(idx))
            top.addWidget(cb)
            self._chip_btns.append(cb)
        top.addStretch()

        self._lang_en_btn = QPushButton("English")
        self._lang_bn_btn = QPushButton("বাংলা")
        for lb, is_bn in ((self._lang_en_btn, False), (self._lang_bn_btn, True)):
            lb.setFixedHeight(24)
            lb.setFont(QFont(FONT_UI, 7, QFont.Weight.Bold))
            lb.setCursor(Qt.CursorShape.PointingHandCursor)
            lb.clicked.connect(lambda _c=False, f=is_bn: self._set_lang(f))
            top.addWidget(lb)
        bl.addLayout(top)

        self._g_title = QLabel("")
        self._g_title.setFont(QFont(FONT_UI, 9, QFont.Weight.Bold))
        self._g_title.setStyleSheet(f"color: {C.WHITE}; background: transparent; border: none;")
        bl.addWidget(self._g_title)

        self._g_steps = QLabel("")
        self._g_steps.setFont(QFont(FONT_UI, 8))
        self._g_steps.setWordWrap(True)
        self._g_steps.setStyleSheet(f"color: {C.TEXT}; background: transparent; border: none;")
        bl.addWidget(self._g_steps)

        self._open_btn = QPushButton(" Open Key Portal")
        self._open_btn.setIcon(svg_icon("external-link", "#02111F", 12))
        self._open_btn.setFixedHeight(26)
        self._open_btn.setFont(QFont(FONT_UI, 8, QFont.Weight.Bold))
        self._open_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._open_btn.setStyleSheet(f"QPushButton {{ background: {C.PRI}; color: #02111F; border: none; border-radius: 6px; padding: 0 12px; }}")
        self._open_btn.clicked.connect(lambda: _open_url_safe(self._GUIDES[self._idx]["url"]))
        bl.addWidget(self._open_btn, alignment=Qt.AlignmentFlag.AlignLeft)

        self._body.setVisible(False)
        outer.addWidget(self._body)
        self._render()

    def _toggle(self):
        self._expanded = not self._expanded
        self._body.setVisible(self._expanded)

    def _select(self, idx: int):
        self._idx = idx
        self._render()

    def _set_lang(self, bn: bool):
        self._bangla = bn
        self._render()

    def _render(self):
        for i, cb in enumerate(self._chip_btns):
            sel = (i == self._idx)
            cb.setStyleSheet(
                f"QPushButton {{ background: {C.PRI_GHO if sel else C.PANEL2}; color: {C.PRI if sel else C.TEXT_MED}; "
                f"border: 1px solid {C.PRI if sel else C.BORDER}; border-radius: 12px; padding: 0 9px; }}"
            )
        for lb, is_bn in ((self._lang_en_btn, False), (self._lang_bn_btn, True)):
            sel = (self._bangla == is_bn)
            lb.setStyleSheet(
                f"QPushButton {{ background: {C.PRI_GHO if sel else C.PANEL2}; color: {C.PRI if sel else C.TEXT_MED}; "
                f"border: 1px solid {C.PRI if sel else C.BORDER}; border-radius: 5px; padding: 0 8px; }}"
            )
        g = self._GUIDES[self._idx]
        self._g_title.setText(f"{g['bn_title'] if self._bangla else g['en_title']}  (Format: {g['fmt']})")
        steps = g["bn_steps"] if self._bangla else g["en_steps"]
        self._g_steps.setText("\n".join(f"{idx + 1}. {line}" for idx, line in enumerate(steps)))
        self._open_btn.setText(f" Open Key Portal ({g['url'].replace('https://', '')})")


class BrainViewMixin:
    """Dedicated Glassmorphism AI Brain Workspace (Smart Auto-Detect, Live Ping & Offline GPU)."""

    def _build_brain_view(self) -> QWidget:
        from core.local_llm import download_model, list_local_models
        from core.ollama_manager import (
            get_cached_ollama_snapshot,
            install_ollama_windows,
            list_recommended_ollama_models_from_installed,
            pull_ollama_model,
            resolve_ollama_models_dir,
            unload_all_models,
        )

        self._provider_cards: dict[str, ProviderCardWidget] = {}
        self._opened_empty_providers: set[str] = set()
        self._ollama_probe_inflight = False

        container = QWidget()
        container.setStyleSheet(f"background: {C.BG};")
        cl = QVBoxLayout(container)
        cl.setContentsMargins(16, 12, 16, 12)
        cl.setSpacing(10)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet(f"QScrollArea {{ background: transparent; border: none; }} {SCROLLBAR_CSS}")

        tab = QWidget()
        tab.setStyleSheet("background: transparent;")
        lay = QVBoxLayout(tab)
        lay.setContentsMargins(2, 2, 10, 12)
        lay.setSpacing(14)

        # ── BOX 1: AI Brain Control Center ────────────────────────────
        ctrl_card, ctrl_body = _glass_panel(
            "AI Brain Control Center",
            "Choose how A.L.G.O.R.A thinks: Auto Failover switches smoothly between your APIs and Local GPU if any limit hits.",
            "brain",
            badge_text="DPAPI VAULT",
            help_tip=(
                "Controls whether A.L.G.O.R.A uses Cloud APIs with automatic fallback to Local Ollama GPU (Auto Failover), "
                "Local GPU only, or Zero-LLM local rules. Keys are encrypted on your PC using Windows DPAPI. "
                "What to do: Keep AUTO FAILOVER selected for daily speed + reliability, or pick LOCAL GPU for 100% offline chat."
            ),
            guide_cb=self._open_guidebook,
            guide_topic="api_and_gpu",
            guide_tip="Open step-by-step English guide for connecting free API keys or setting up Local Ollama GPU.",
        )

        self._llm_info_lbl = QLabel("")
        self._llm_info_lbl.setFont(QFont(FONT_UI, 9, QFont.Weight.DemiBold))
        self._llm_info_lbl.setWordWrap(True)
        self._llm_info_lbl.setStyleSheet(f"color: {C.PRI}; background: transparent;")
        ctrl_body.addWidget(self._llm_info_lbl)

        self._last_route_lbl = QLabel("Last Active Route: waiting for first AI request")
        self._last_route_lbl.setFont(QFont(FONT_MONO, 8))
        self._last_route_lbl.setStyleSheet(f"color: {C.TEXT_DIM}; background: transparent;")
        ctrl_body.addWidget(self._last_route_lbl)

        # 3 Large Beginner-Friendly Mode Tiles
        tiles_row = QHBoxLayout()
        tiles_row.setSpacing(10)
        self._mode_tile_btns: dict[str, tuple[QPushButton, str]] = {}
        mode_defs = [
            ("auto", "AUTO FAILOVER (Recommended)", "Fastest cloud key first, auto-failover", "zap", C.PRI),
            ("ollama", "LOCAL GPU (OFFLINE)", "100% private PC inference (0 API cost)", "cpu", C.GREEN),
            ("off", "ZERO-LLM (0 API)", "Instant offline tools + RL rules only", "zap-off", C.ACC2),
        ]
        for mkey, mtitle, mdesc, mico, mcol in mode_defs:
            btn = QPushButton(f"  {mtitle}\n  {mdesc}")
            btn.setIcon(svg_icon(mico, mcol, 16))
            btn.setMinimumHeight(52)
            btn.setFont(QFont(FONT_UI, 8, QFont.Weight.Bold))
            btn.setToolTip(
                format_help_tip(
                    mtitle,
                    mdesc,
                    f"Click to switch A.L.G.O.R.A's active routing engine to {mtitle}.",
                )
            )
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _c=False, mk=mkey: self._select_brain_mode(mk))
            tiles_row.addWidget(btn, stretch=1)
            self._mode_tile_btns[mkey] = (btn, mcol)
        ctrl_body.addLayout(tiles_row)

        lock_row = QHBoxLayout()
        lock_row.setSpacing(10)
        self._strict_lock_chk = QCheckBox("")
        self._strict_lock_chk.setFont(QFont(FONT_UI, 8))
        self._strict_lock_chk.setToolTip(
            format_help_tip(
                "Strict Provider Lock",
                "Prevents automatic switching to backup APIs or Local GPU when your chosen primary provider fails or hits rate limits.",
                "Leave unchecked for seamless failover; check only if you want strict single-provider testing.",
            )
        )
        self._strict_lock_chk.setStyleSheet(
            f"QCheckBox {{ color: {C.TEXT_MED}; spacing: 6px; background: transparent; }}"
            f"QCheckBox::indicator {{ width: 14px; height: 14px; border-radius: 3px; border: 1px solid {C.BORDER_B}; background: {C.PANEL2}; }}"
            f"QCheckBox::indicator:checked {{ background: {C.PRI}; border-color: {C.PRI}; }}"
        )
        self._strict_lock_chk.toggled.connect(self._on_strict_lock_toggled)
        lock_row.addWidget(self._strict_lock_chk, stretch=1)

        reset_cd_btn = QPushButton(" Reset Cooldowns")
        reset_cd_btn.setIcon(svg_icon("refresh-cw", C.TEXT_MED, 12))
        reset_cd_btn.setFixedHeight(28)
        reset_cd_btn.setFont(QFont(FONT_UI, 8, QFont.Weight.Bold))
        reset_cd_btn.setToolTip(
            format_help_tip(
                "Reset Provider Cooldowns",
                "Clears temporary rate-limit timers on API keys so skipped providers are tried immediately again.",
                "Click after topping up quota or waiting out a temporary API rate limit.",
            )
        )
        reset_cd_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        reset_cd_btn.setStyleSheet(
            f"QPushButton {{ background: rgba(14, 32, 62, 210); color: {C.TEXT_MED}; border: 1px solid rgba(56, 189, 248, 55); border-radius: 6px; padding: 0 11px; }}"
            f"QPushButton:hover {{ color: {C.PRI}; border-color: {C.PRI}; }}"
        )
        reset_cd_btn.clicked.connect(self._reset_router_cooldowns)
        lock_row.addWidget(reset_cd_btn)
        ctrl_body.addLayout(lock_row)
        lay.addWidget(ctrl_card)

        # ── BOX 1.25: Neural RL Brain & Autonomy Growth (Step 3 Dashboard) ─
        rl_card, rl_body = _glass_panel(
            "Neural RL Brain & Autonomy Growth",
            "Learns your Banglish commands and preferences locally (NumPy MLP + Contextual Bandit) so daily actions run at 0-LLM & 0-VRAM.",
            "sparkles",
            badge_text="LOCAL RL POLICY",
            help_tip=(
                "Tracks your local Student Neural RL Brain: XP & Stage grow as commands succeed (+10 XP, Good +5) "
                "and Autonomy% shows how many tasks now execute in 0.01s with zero LLM calls. "
                "What to do: Use Good/Wrong on Home, add custom phrases via Quick Teach below, and click Sleep Train Now periodically."
            ),
            guide_cb=self._open_guidebook,
            guide_topic="rl_brain",
            guide_tip="Open step-by-step English guide for XP growth, Quick Teach, Bandit learning, and Sleep Training.",
        )

        rl_top_row = QHBoxLayout()
        rl_top_row.setSpacing(8)
        self._rl_stage_badge = QLabel("STAGE 1 - INFANT")
        self._rl_stage_badge.setFont(QFont(FONT_MONO, 8, QFont.Weight.Bold))
        self._rl_stage_badge.setStyleSheet(
            f"color: {C.PRI}; background: rgba(0, 212, 255, 22); "
            "border: 1px solid rgba(0, 212, 255, 80); border-radius: 9px; padding: 3px 10px;"
        )
        rl_top_row.addWidget(self._rl_stage_badge)

        self._rl_xp_lbl = QLabel("0.0 / 200 XP (0%)  |  Next: Stage 2 - Toddler")
        self._rl_xp_lbl.setFont(QFont(FONT_MONO, 8))
        self._rl_xp_lbl.setStyleSheet(f"color: {C.TEXT}; background: transparent; border: none;")
        rl_top_row.addWidget(self._rl_xp_lbl, stretch=1)

        self._rl_train_btn = QPushButton(" Sleep Train Now")
        self._rl_train_btn.setIcon(svg_icon("cpu", "#02111F", 12))
        self._rl_train_btn.setFixedHeight(26)
        self._rl_train_btn.setFont(QFont(FONT_UI, 7, QFont.Weight.Bold))
        self._rl_train_btn.setToolTip(
            format_help_tip(
                "Run Local Sleep Training",
                "Trains the tiny CPU NumPy MLP on your recorded experience replay samples in 2-5 seconds (0 GPU VRAM).",
                "Click after logging new commands or corrections so future Banglish phrases run offline with 0 LLM.",
            )
        )
        self._rl_train_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._rl_train_btn.setStyleSheet(
            f"QPushButton {{ background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {C.PRI}, stop:1 {C.GREEN}); "
            f"color: #02111F; border: none; border-radius: 6px; padding: 0 11px; }}"
            f"QPushButton:disabled {{ background: {C.PANEL2}; color: {C.TEXT_DIM}; }}"
        )
        self._rl_train_btn.clicked.connect(self._start_rl_sleep_train)
        rl_top_row.addWidget(self._rl_train_btn)

        self._rl_refresh_btn = QPushButton("Refresh")
        self._rl_refresh_btn.setFixedHeight(26)
        self._rl_refresh_btn.setFont(QFont(FONT_UI, 7, QFont.Weight.Bold))
        self._rl_refresh_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._rl_refresh_btn.setStyleSheet(
            f"QPushButton {{ background: rgba(14, 32, 62, 210); color: {C.PRI}; "
            "border: 1px solid rgba(56, 189, 248, 65); border-radius: 6px; padding: 0 10px; }"
            f"QPushButton:hover {{ border-color: {C.PRI}; color: {C.WHITE}; }}"
        )
        self._rl_refresh_btn.clicked.connect(self._on_rl_refresh_clicked)
        rl_top_row.addWidget(self._rl_refresh_btn)

        self._rl_reset_btn = QPushButton("Reset RL")
        self._rl_reset_btn.setFixedHeight(26)
        self._rl_reset_btn.setFont(QFont(FONT_UI, 7, QFont.Weight.Bold))
        self._rl_reset_btn.setToolTip(
            format_help_tip(
                "Reset RL Policy & XP",
                "Clears learned XP, Bandit Q-values, and Neural MLP weights back to Stage 1 - Infant.",
                "Click only if you want a clean slate to retrain from scratch (for example before sharing a setup).",
            )
        )
        self._rl_reset_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._rl_reset_btn.setStyleSheet(
            f"QPushButton {{ background: rgba(244, 63, 94, 22); color: {C.RED}; "
            "border: 1px solid rgba(244, 63, 94, 70); border-radius: 6px; padding: 0 10px; }"
            "QPushButton:hover { background: rgba(244, 63, 94, 48); }"
        )
        self._rl_reset_btn.clicked.connect(self._on_rl_reset_clicked)
        rl_top_row.addWidget(self._rl_reset_btn)
        rl_body.addLayout(rl_top_row)

        self._rl_xp_bar = QProgressBar()
        self._rl_xp_bar.setRange(0, 100)
        self._rl_xp_bar.setValue(0)
        self._rl_xp_bar.setTextVisible(False)
        self._rl_xp_bar.setFixedHeight(8)
        self._rl_xp_bar.setStyleSheet(
            "QProgressBar { background: rgba(10, 26, 54, 215); border: 1px solid rgba(56, 189, 248, 45); border-radius: 4px; }"
            f"QProgressBar::chunk {{ background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {C.PRI}, stop:1 {C.GREEN}); border-radius: 4px; }}"
        )
        rl_body.addWidget(self._rl_xp_bar)

        rl_tiles_row = QHBoxLayout()
        rl_tiles_row.setSpacing(8)
        self._rl_autonomy_lbl = self._make_metric_tile(rl_tiles_row, "Autonomy (0-LLM)", "0.0% (0/0)", C.GREEN)
        self._rl_handled_lbl = self._make_metric_tile(rl_tiles_row, "RL Policy & Skills", "0 RL | 0 cls | 0 skills", C.PRI)
        self._rl_wins_lbl = self._make_metric_tile(rl_tiles_row, "Wins / Mistakes", "0 wins | 0 mistakes", C.ACC2)
        self._rl_sleep_lbl = self._make_metric_tile(rl_tiles_row, "Sleep Runs & Val Acc", "0 runs | 0% acc", C.VIOLET)
        rl_body.addLayout(rl_tiles_row)

        self._rl_bandit_lbl = QLabel("Bandit Preferences: No preferences learned yet (play music & rate with Good/Flag to adapt).")
        self._rl_bandit_lbl.setFont(QFont(FONT_MONO, 7))
        self._rl_bandit_lbl.setWordWrap(True)
        self._rl_bandit_lbl.setStyleSheet(
            f"color: {C.TEXT_MED}; background: rgba(10, 26, 54, 175); border: 1px solid rgba(56, 189, 248, 45); border-radius: 8px; padding: 6px 9px;"
        )
        rl_body.addWidget(self._rl_bandit_lbl)

        teach_row = QHBoxLayout()
        teach_row.setSpacing(6)
        self._rl_teach_phrase_inp = QLineEdit()
        self._rl_teach_phrase_inp.setPlaceholderText("Teach custom phrase (e.g. dost awaj namai de)")
        self._rl_teach_phrase_inp.setFixedHeight(28)
        self._rl_teach_phrase_inp.setFont(QFont(FONT_UI, 8))
        self._rl_teach_phrase_inp.setStyleSheet(_GLASS_INPUT_CSS)
        teach_row.addWidget(self._rl_teach_phrase_inp, stretch=3)

        self._rl_teach_cmd_inp = QLineEdit()
        self._rl_teach_cmd_inp.setPlaceholderText("Command (e.g. volume down, mute, coding mode)")
        self._rl_teach_cmd_inp.setFixedHeight(28)
        self._rl_teach_cmd_inp.setFont(QFont(FONT_UI, 8))
        self._rl_teach_cmd_inp.setStyleSheet(_GLASS_INPUT_CSS)
        self._rl_teach_cmd_inp.returnPressed.connect(self._on_rl_teach_clicked)
        teach_row.addWidget(self._rl_teach_cmd_inp, stretch=2)

        self._rl_teach_btn = QPushButton(" Teach")
        self._rl_teach_btn.setIcon(svg_icon("zap", "#02111F", 12))
        self._rl_teach_btn.setFixedHeight(28)
        self._rl_teach_btn.setFont(QFont(FONT_UI, 8, QFont.Weight.Bold))
        self._rl_teach_btn.setToolTip(
            format_help_tip(
                "Quick Teach Custom Phrase",
                "Maps your personal Banglish/slang phrase directly to a built-in command or preset in the Student RL memory.",
                "Enter your phrase on the left, enter the target command (e.g. 'volume down' or 'coding mode') on the right, then click Teach.",
            )
        )
        self._rl_teach_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._rl_teach_btn.setStyleSheet(
            f"QPushButton {{ background: {C.PRI}; color: #02111F; border: none; border-radius: 7px; padding: 0 12px; }}"
            f"QPushButton:hover {{ background: {C.GREEN}; }}"
        )
        self._rl_teach_btn.clicked.connect(self._on_rl_teach_clicked)
        teach_row.addWidget(self._rl_teach_btn)
        rl_body.addLayout(teach_row)

        self._rl_action_status_lbl = QLabel("")
        self._rl_action_status_lbl.setFont(QFont(FONT_MONO, 7))
        self._rl_action_status_lbl.setWordWrap(True)
        self._rl_action_status_lbl.setVisible(False)
        rl_body.addWidget(self._rl_action_status_lbl)

        self._rl_history_lbl = QLabel("Recent Win / Mistake History: waiting for your first commands.")
        self._rl_history_lbl.setFont(QFont(FONT_MONO, 7))
        self._rl_history_lbl.setWordWrap(True)
        self._rl_history_lbl.setStyleSheet(
            f"color: {C.TEXT_MED}; background: rgba(8, 22, 46, 175); border: 1px solid rgba(56, 189, 248, 45); border-radius: 8px; padding: 7px 9px;"
        )
        rl_body.addWidget(self._rl_history_lbl)
        lay.addWidget(rl_card)

        # ── BOX 1.5: AI Usage & Active Time Stats (Glass Card) ────────
        stats_card, stats_body = _glass_panel(
            "AI Usage & Active Time Stats",
            "See which API or Local GPU model handled your requests, call share, active response time, and recent calls.",
            "activity",
            badge_text="LIVE TELEMETRY",
            help_tip=(
                "Live breakdown of Cloud API calls, Local GPU calls, Zero-API requests saved, and cumulative AI response time + tokens. "
                "What to do: Use this monitor to verify which provider is answering fastest and how much quota you saved."
            ),
        )

        st_top_row = QHBoxLayout()
        st_top_row.setSpacing(8)
        self._stat_cloud_lbl = self._make_metric_tile(st_top_row, "Cloud API Calls", "0", C.PRI)
        self._stat_local_lbl = self._make_metric_tile(st_top_row, "Local GPU Calls", "0", C.GREEN)
        self._stat_zero_lbl = self._make_metric_tile(st_top_row, "Zero-API Saved", "0", C.ACC2)
        self._stat_time_lbl = self._make_metric_tile(st_top_row, "Active AI Time", "0.0s | 0 tok", C.VIOLET)

        st_btn_col = QVBoxLayout()
        st_btn_col.setSpacing(4)
        st_ref_btn = QPushButton("Refresh")
        st_ref_btn.setFixedSize(68, 24)
        st_ref_btn.setFont(QFont(FONT_UI, 7, QFont.Weight.Bold))
        st_ref_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        st_ref_btn.setStyleSheet(
            f"QPushButton {{ background: rgba(14, 32, 62, 210); color: {C.PRI}; border: 1px solid rgba(56, 189, 248, 65); border-radius: 5px; }}"
        )
        st_ref_btn.clicked.connect(self._sync_usage_stats)
        st_btn_col.addWidget(st_ref_btn)

        st_rst_btn = QPushButton("Reset")
        st_rst_btn.setFixedSize(68, 24)
        st_rst_btn.setFont(QFont(FONT_UI, 7, QFont.Weight.Bold))
        st_rst_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        st_rst_btn.setStyleSheet(
            f"QPushButton {{ background: rgba(244, 63, 94, 22); color: {C.RED}; border: 1px solid rgba(244, 63, 94, 70); border-radius: 5px; }}"
        )
        st_rst_btn.clicked.connect(self._reset_usage_stats)
        st_btn_col.addWidget(st_rst_btn)
        st_top_row.addLayout(st_btn_col)
        stats_body.addLayout(st_top_row)

        self._usage_rows_host = QWidget()
        self._usage_rows_host.setStyleSheet("background: transparent;")
        self._usage_rows_lay = QVBoxLayout(self._usage_rows_host)
        self._usage_rows_lay.setContentsMargins(0, 2, 0, 2)
        self._usage_rows_lay.setSpacing(6)
        stats_body.addWidget(self._usage_rows_host)

        self._recent_calls_lbl = QLabel("Recent AI Requests: waiting for timed calls in this session")
        self._recent_calls_lbl.setFont(QFont(FONT_MONO, 7))
        self._recent_calls_lbl.setWordWrap(True)
        self._recent_calls_lbl.setStyleSheet(
            f"color: {C.TEXT_MED}; background: rgba(8, 22, 46, 175); border: 1px solid rgba(56, 189, 248, 45); border-radius: 8px; padding: 7px 9px;"
        )
        stats_body.addWidget(self._recent_calls_lbl)
        lay.addWidget(stats_card)

        # ── BOX 2: Smart Quick-Add Any API Key ────────────────────────
        quick_card, quick_body = _glass_panel(
            "Smart Quick-Add Any API Key",
            "Just paste ANY API key (Groq, Gemini, Grok, OpenRouter, Claude, NVIDIA, Cerebras, OpenAI, DeepSeek, Mistral, Cohere). We auto-detect it, ping it, select the best model, and create its section below.",
            "key",
            badge_text="AUTO-DETECT",
            help_tip=(
                "Fastest way to connect cloud AI: automatically recognizes key prefixes (gsk_, AIza, AQ., sk-or-v1-, etc.), "
                "verifies connectivity, picks a fast model, and encrypts keys in Windows DPAPI. "
                "What to do: Copy a key from the portal links below, paste 1 or multiple comma/newline backup keys here, and click Auto-Detect & Connect."
            ),
            guide_cb=self._open_guidebook,
            guide_topic="api_and_gpu",
            guide_tip="Open API key & backup rotation guide in the User Guidebook.",
        )

        q_row = QHBoxLayout()
        q_row.setSpacing(6)
        self._smart_key_inp = QLineEdit()
        self._smart_key_inp.setEchoMode(QLineEdit.EchoMode.Password)
        self._smart_key_inp.setPlaceholderText("Paste 1 or more API keys (comma or newline separated) -> e.g. gsk_..., AQ...., AIza..., xai-...")
        self._smart_key_inp.setFixedHeight(34)
        self._smart_key_inp.setFont(QFont(FONT_MONO, 8))
        self._smart_key_inp.setStyleSheet(_GLASS_INPUT_CSS)
        self._smart_key_inp.returnPressed.connect(self._start_smart_detect_connect)
        q_row.addWidget(self._smart_key_inp, stretch=1)

        self._smart_eye_btn = QPushButton()
        self._smart_eye_btn.setIcon(svg_icon("eye", C.TEXT_MED, 14))
        self._smart_eye_btn.setFixedSize(34, 34)
        self._smart_eye_btn.setToolTip("Show / Hide key")
        self._smart_eye_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._smart_eye_btn.setStyleSheet("QPushButton { background: rgba(14, 32, 62, 200); border: 1px solid rgba(56, 189, 248, 55); border-radius: 7px; }")
        self._smart_eye_btn.clicked.connect(self._toggle_smart_eye)
        q_row.addWidget(self._smart_eye_btn)

        smart_paste_btn = QPushButton(" Paste")
        smart_paste_btn.setIcon(svg_icon("clipboard", C.PRI, 13))
        smart_paste_btn.setFixedHeight(34)
        smart_paste_btn.setFont(QFont(FONT_UI, 8, QFont.Weight.Bold))
        smart_paste_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        smart_paste_btn.setStyleSheet(
            f"QPushButton {{ background: rgba(0, 212, 255, 24); color: {C.PRI}; border: 1px solid rgba(0, 212, 255, 80); border-radius: 7px; padding: 0 11px; }}"
        )
        smart_paste_btn.clicked.connect(self._smart_paste_clipboard)
        q_row.addWidget(smart_paste_btn)

        self._smart_connect_btn = QPushButton(" Auto-Detect & Connect")
        self._smart_connect_btn.setIcon(svg_icon("zap", "#02111F", 13))
        self._smart_connect_btn.setFixedHeight(34)
        self._smart_connect_btn.setFont(QFont(FONT_UI, 8, QFont.Weight.Bold))
        self._smart_connect_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._smart_connect_btn.setStyleSheet(
            f"QPushButton {{ background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {C.PRI}, stop:1 {C.GREEN}); "
            f"color: #02111F; border: none; border-radius: 7px; padding: 0 15px; }}"
            f"QPushButton:disabled {{ background: {C.PANEL2}; color: {C.TEXT_DIM}; }}"
        )
        self._smart_connect_btn.clicked.connect(self._start_smart_detect_connect)
        q_row.addWidget(self._smart_connect_btn)
        quick_body.addLayout(q_row)

        self._smart_status_lbl = QLabel("")
        self._smart_status_lbl.setFont(QFont(FONT_MONO, 8))
        self._smart_status_lbl.setWordWrap(True)
        self._smart_status_lbl.setVisible(False)
        quick_body.addWidget(self._smart_status_lbl)

        quick_body.addWidget(ApiGuidebookCard())
        lay.addWidget(quick_card)

        # ── BOX 3: Connected Cloud AI Providers (Dynamic Cards Grid) ─
        cloud_card, cloud_body = _glass_panel(
            "Connected Cloud AI Providers",
            "Only providers with saved keys appear here — clean & clutter-free. Each box manages its own keys, models, and live ping test.",
            "globe",
            help_tip=(
                "Lists each connected AI provider with model priority selection, live ping verification, and encrypted backup keys. "
                "What to do: Click any top model chip to make it #1 for that provider, click Verify to test latency, or open '+' below for a custom OpenAI URL."
            ),
        )

        self._cards_empty_lbl = QLabel(
            "No cloud API keys connected yet. Paste any free API key into 'Smart Quick-Add' above to auto-create its provider box here!"
        )
        self._cards_empty_lbl.setFont(QFont(FONT_UI, 9))
        self._cards_empty_lbl.setWordWrap(True)
        self._cards_empty_lbl.setStyleSheet(
            f"color: {C.TEXT_MED}; background: rgba(8, 22, 46, 175); border: 1px dashed rgba(56, 189, 248, 70); border-radius: 10px; padding: 14px;"
        )
        cloud_body.addWidget(self._cards_empty_lbl)

        self._cards_grid = QGridLayout()
        self._cards_grid.setSpacing(10)
        cloud_body.addLayout(self._cards_grid)

        # Collapsible "+ Add Provider Manually / Custom Endpoint" drawer
        manual_wrap = QFrame()
        manual_wrap.setObjectName("BrainSubCard")
        manual_wrap.setStyleSheet(_GLASS_SUB_CSS)
        mw_lay = QVBoxLayout(manual_wrap)
        mw_lay.setContentsMargins(12, 8, 12, 8)
        mw_lay.setSpacing(8)

        self._manual_toggle_btn = QPushButton(" + Add Provider Manually / Custom OpenAI Endpoint")
        self._manual_toggle_btn.setIcon(svg_icon("plug", C.PRI, 13))
        self._manual_toggle_btn.setFont(QFont(FONT_UI, 8, QFont.Weight.Bold))
        self._manual_toggle_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._manual_toggle_btn.setStyleSheet(
            f"QPushButton {{ background: transparent; color: {C.PRI}; border: none; text-align: left; padding: 2px 0; }}"
            f"QPushButton:hover {{ color: {C.WHITE}; }}"
        )
        self._manual_toggle_btn.clicked.connect(self._toggle_manual_drawer)
        mw_lay.addWidget(self._manual_toggle_btn)

        self._manual_body = QWidget()
        self._manual_body.setStyleSheet("background: transparent;")
        mb_lay = QVBoxLayout(self._manual_body)
        mb_lay.setContentsMargins(0, 4, 0, 2)
        mb_lay.setSpacing(8)

        pick_lbl = QLabel("Click any provider below to open its configuration card:")
        pick_lbl.setFont(QFont(FONT_UI, 8))
        pick_lbl.setStyleSheet(f"color: {C.TEXT_MED}; background: transparent;")
        mb_lay.addWidget(pick_lbl)

        chips_grid = QGridLayout()
        chips_grid.setSpacing(6)
        manual_list = [
            "groq", "gemini", "xai", "openrouter", "cerebras", "mistral",
            "deepseek", "nvidia", "cloudflare", "cohere", "openai", "claude",
        ]
        for idx_m, pkey in enumerate(manual_list):
            pbtn = QPushButton(pkey.upper())
            pbtn.setFixedHeight(26)
            pbtn.setFont(QFont(FONT_UI, 7, QFont.Weight.Bold))
            pbtn.setCursor(Qt.CursorShape.PointingHandCursor)
            pbtn.setStyleSheet(
                f"QPushButton {{ background: rgba(14, 32, 62, 210); color: {C.TEXT}; "
                f"border: 1px solid rgba(56, 189, 248, 55); border-radius: 6px; padding: 0 8px; }}"
                f"QPushButton:hover {{ border-color: {C.PRI}; color: {C.PRI}; }}"
            )
            pbtn.clicked.connect(lambda _c=False, pk=pkey: self._open_manual_provider(pk))
            chips_grid.addWidget(pbtn, idx_m // 6, idx_m % 6)
        mb_lay.addLayout(chips_grid)

        # Direct Custom OpenAI Endpoint Form
        cust_lbl = QLabel("Or connect any Custom OpenAI-Compatible Endpoint (Local LM Studio, vLLM, DeepSeek Proxy, etc.):")
        cust_lbl.setFont(QFont(FONT_UI, 8, QFont.Weight.DemiBold))
        cust_lbl.setWordWrap(True)
        cust_lbl.setStyleSheet(f"color: {C.WHITE}; background: transparent;")
        mb_lay.addWidget(cust_lbl)

        c_form = QHBoxLayout()
        c_form.setSpacing(6)
        self._custom_url_inp = QLineEdit()
        self._custom_url_inp.setPlaceholderText("Base URL (e.g. https://api.example.com/v1/chat/completions)")
        self._custom_url_inp.setFixedHeight(28)
        self._custom_url_inp.setFont(QFont(FONT_MONO, 8))
        self._custom_url_inp.setStyleSheet(_GLASS_INPUT_CSS)
        c_form.addWidget(self._custom_url_inp, stretch=2)

        self._custom_key_inp = QLineEdit()
        self._custom_key_inp.setEchoMode(QLineEdit.EchoMode.Password)
        self._custom_key_inp.setPlaceholderText("API Key")
        self._custom_key_inp.setFixedHeight(28)
        self._custom_key_inp.setFont(QFont(FONT_MONO, 8))
        self._custom_key_inp.setStyleSheet(_GLASS_INPUT_CSS)
        c_form.addWidget(self._custom_key_inp, stretch=1)

        self._custom_add_btn = QPushButton("Save & Test Endpoint")
        self._custom_add_btn.setFixedHeight(28)
        self._custom_add_btn.setFont(QFont(FONT_UI, 7, QFont.Weight.Bold))
        self._custom_add_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._custom_add_btn.setStyleSheet(
            f"QPushButton {{ background: {C.PRI}; color: #02111F; border: none; border-radius: 6px; padding: 0 12px; }}"
        )
        self._custom_add_btn.clicked.connect(self._add_custom_endpoint_from_drawer)
        c_form.addWidget(self._custom_add_btn)
        mb_lay.addLayout(c_form)

        self._manual_body.setVisible(False)
        mw_lay.addWidget(self._manual_body)
        cloud_body.addWidget(manual_wrap)
        lay.addWidget(cloud_card)

        # ── BOX 4: Offline Local AI Engine (Ollama GPU + GGUF) ────────
        oll_card, oll_body = _glass_panel(
            "Offline Local AI Engine (Ollama GPU & GGUF)",
            "Runs completely offline on your PC hardware — 0 internet, 0 API keys, 100% private.",
            "cpu",
            badge_text="OFFLINE FREE",
            help_tip=(
                "Manages local offline AI models powered by Ollama on your GPU/CPU with zero internet or API cost. "
                "What to do: Install Ollama if needed, click 1-Click Pull on a recommended model, then click Activate — or click Free GPU VRAM before gaming."
            ),
            guide_cb=self._open_guidebook,
            guide_topic="api_and_gpu",
            guide_tip="Open step-by-step Local GPU (Ollama) installation & model guide.",
        )

        snap = get_cached_ollama_snapshot()
        oll_hdr = QHBoxLayout()
        oll_hdr.setSpacing(8)
        self._oll_status_lbl = QLabel("Ollama Engine: Checking in background..." if not snap.get("checked") else self._format_ollama_status(snap))
        self._oll_status_lbl.setFont(QFont(FONT_MONO, 8, QFont.Weight.Bold))
        self._oll_status_lbl.setStyleSheet(f"color: {C.PRI}; background: transparent;")
        oll_hdr.addWidget(self._oll_status_lbl, stretch=1)

        self._gpu_stat_lbl = QLabel("VRAM: Idle")
        self._gpu_stat_lbl.setFont(QFont(FONT_MONO, 8))
        self._gpu_stat_lbl.setStyleSheet(f"color: {C.TEXT_DIM}; background: transparent;")
        oll_hdr.addWidget(self._gpu_stat_lbl)

        self._oll_install_btn = QPushButton(" 1-Click Install Ollama")
        self._oll_install_btn.setIcon(svg_icon("download", "#02111F", 12))
        self._oll_install_btn.setFixedHeight(27)
        self._oll_install_btn.setFont(QFont(FONT_UI, 7, QFont.Weight.Bold))
        self._oll_install_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._oll_install_btn.setStyleSheet(f"QPushButton {{ background: {C.PRI}; color: #02111F; border: none; border-radius: 6px; padding: 0 11px; }}")
        self._oll_install_btn.setVisible(not bool(snap.get("installed")))

        def _do_install_oll():
            btn = self._oll_install_btn
            btn.setEnabled(False)
            btn.setText("Installing...")

            def _bg():
                ok, msg = install_ollama_windows(
                    progress_callback=lambda st, pct: self._dl_btn_sig.emit(btn, f"{pct}%", False)
                )
                self.add_message("system", f"{'[OK]' if ok else '[FAIL]'} {msg}")
                self._dl_btn_sig.emit(btn, "Installed" if ok else "Retry Install", not ok)
                self._probe_ollama_async(force=True)

            threading.Thread(target=_bg, daemon=True).start()

        self._oll_install_btn.clicked.connect(_do_install_oll)
        oll_hdr.addWidget(self._oll_install_btn)

        oll_refresh_btn = QPushButton("Refresh")
        oll_refresh_btn.setFixedHeight(27)
        oll_refresh_btn.setFont(QFont(FONT_UI, 7, QFont.Weight.Bold))
        oll_refresh_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        oll_refresh_btn.setStyleSheet(
            f"QPushButton {{ background: rgba(14, 32, 62, 210); color: {C.TEXT_MED}; border: 1px solid rgba(56, 189, 248, 55); border-radius: 6px; padding: 0 10px; }}"
        )
        oll_refresh_btn.clicked.connect(lambda: self._probe_ollama_async(force=True))
        oll_hdr.addWidget(oll_refresh_btn)
        oll_body.addLayout(oll_hdr)

        # GPU Reasoning Mode + Free VRAM Row
        gpu_row = QHBoxLayout()
        gpu_row.setSpacing(6)
        self._reason_btns: dict[str, QPushButton] = {}
        for rlbl, rkey in [("Reasoning: Auto", "auto"), ("Fast", "fast"), ("Deep", "deep")]:
            rb = QPushButton(rlbl)
            rb.setFixedHeight(26)
            rb.setCursor(Qt.CursorShape.PointingHandCursor)
            rb.clicked.connect(lambda _c=False, mk=rkey: self._set_reasoning_mode(mk))
            gpu_row.addWidget(rb)
            self._reason_btns[rkey] = rb

        free_gpu_btn = QPushButton(" Free GPU VRAM")
        free_gpu_btn.setIcon(svg_icon("trash-2", C.ACC2, 12))
        free_gpu_btn.setFixedHeight(26)
        free_gpu_btn.setFont(QFont(FONT_UI, 7, QFont.Weight.Bold))
        free_gpu_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        free_gpu_btn.setStyleSheet(
            f"QPushButton {{ background: rgba(245, 158, 11, 22); color: {C.ACC2}; border: 1px solid rgba(245, 158, 11, 80); border-radius: 6px; padding: 0 10px; }}"
        )

        def _free_vram():
            def _bg():
                ok, msg = unload_all_models()
                self.add_message("system", f"{'[OK]' if ok else '[WARN]'} {msg}")
                self._probe_ollama_async(force=True)

            threading.Thread(target=_bg, daemon=True).start()

        free_gpu_btn.clicked.connect(_free_vram)
        gpu_row.addWidget(free_gpu_btn)
        gpu_row.addStretch()
        oll_body.addLayout(gpu_row)

        mdir_str = resolve_ollama_models_dir() or "Default (%USERPROFILE%\\.ollama\\models)"
        self._oll_dir_lbl = QLabel(f"Models Folder: {mdir_str}")
        self._oll_dir_lbl.setFont(QFont(FONT_MONO, 7))
        self._oll_dir_lbl.setStyleSheet(f"color: {C.TEXT_DIM}; background: transparent;")
        oll_body.addWidget(self._oll_dir_lbl)

        # Recommended 1-Click Ollama Models
        self._oll_model_rows: dict[str, dict] = {}
        for rec in list_recommended_ollama_models_from_installed(snap.get("installed_models", [])):
            mname = rec["name"]
            r_row = QHBoxLayout()
            r_row.setSpacing(8)
            rlbl = QLabel(f"{mname}  ({rec['size']} | {rec['tier']}) - {rec['desc']}")
            rlbl.setFont(QFont(FONT_MONO, 8))
            rlbl.setWordWrap(True)
            rlbl.setStyleSheet(f"color: {C.TEXT}; background: transparent;")
            r_row.addWidget(rlbl, stretch=1)

            act_m_btn = QPushButton("Activate")
            act_m_btn.setFixedHeight(24)
            act_m_btn.setFont(QFont(FONT_UI, 7, QFont.Weight.Bold))
            act_m_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            act_m_btn.setStyleSheet(f"QPushButton {{ background: {C.PRI_GHO}; color: {C.PRI}; border: 1px solid {C.PRI_DIM}; border-radius: 5px; padding: 0 10px; }}")
            act_m_btn.clicked.connect(lambda _c=False, mn=mname: self._activate_ollama_model(mn))
            r_row.addWidget(act_m_btn)

            pull_btn = QPushButton(" 1-Click Pull")
            pull_btn.setIcon(svg_icon("download", "#02111F", 11))
            pull_btn.setFixedHeight(24)
            pull_btn.setFont(QFont(FONT_UI, 7, QFont.Weight.Bold))
            pull_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            pull_btn.setStyleSheet(f"QPushButton {{ background: {C.ACC2}; color: #02111F; border: none; border-radius: 5px; padding: 0 10px; }}")

            def _make_pull(mn=mname, btn=pull_btn):
                def _run():
                    btn.setEnabled(False)
                    btn.setText("0%")

                    def _bg():
                        ok, msg = pull_ollama_model(
                            mn,
                            progress_callback=lambda _st, pct: self._dl_btn_sig.emit(btn, f"{pct}%", False),
                        )
                        self.add_message("system", f"{'[OK]' if ok else '[FAIL]'} {msg}")
                        self._dl_btn_sig.emit(btn, "Installed" if ok else "Retry", not ok)
                        self._probe_ollama_async(force=True)

                    threading.Thread(target=_bg, daemon=True).start()

                return _run

            pull_btn.clicked.connect(_make_pull())
            r_row.addWidget(pull_btn)
            oll_body.addLayout(r_row)

            self._oll_model_rows[mname] = {
                "meta": rec,
                "label": rlbl,
                "activate_btn": act_m_btn,
                "pull_btn": pull_btn,
            }

        self._extra_oll_host = QWidget()
        self._extra_oll_host.setStyleSheet("background: transparent;")
        self._extra_oll_lay = QVBoxLayout(self._extra_oll_host)
        self._extra_oll_lay.setContentsMargins(0, 2, 0, 2)
        self._extra_oll_lay.setSpacing(5)
        self._extra_oll_host.setVisible(False)
        oll_body.addWidget(self._extra_oll_host)

        custom_oll_row = QHBoxLayout()
        custom_oll_row.setSpacing(6)
        self._custom_ollama_inp = QLineEdit()
        self._custom_ollama_inp.setPlaceholderText("Custom Ollama model tag (e.g. gemma3:4b, deepseek-r1:1.5b)")
        self._custom_ollama_inp.setFixedHeight(27)
        self._custom_ollama_inp.setFont(QFont(FONT_MONO, 8))
        self._custom_ollama_inp.setStyleSheet(_GLASS_INPUT_CSS)
        custom_oll_row.addWidget(self._custom_ollama_inp, stretch=1)

        custom_pull_btn = QPushButton("Pull Custom")
        custom_pull_btn.setFixedHeight(27)
        custom_pull_btn.setFont(QFont(FONT_UI, 7, QFont.Weight.Bold))
        custom_pull_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        custom_pull_btn.setStyleSheet(
            f"QPushButton {{ background: rgba(14, 32, 62, 210); color: {C.PRI}; border: 1px solid rgba(56, 189, 248, 70); border-radius: 6px; padding: 0 10px; }}"
        )

        def _pull_custom():
            tag = self._custom_ollama_inp.text().strip()
            if not tag:
                return
            custom_pull_btn.setEnabled(False)
            custom_pull_btn.setText("0%")

            def _bg():
                ok, msg = pull_ollama_model(
                    tag,
                    progress_callback=lambda _st, pct: self._dl_btn_sig.emit(custom_pull_btn, f"{pct}%", False),
                )
                self.add_message("system", f"{'[OK]' if ok else '[FAIL]'} {msg}")
                self._dl_btn_sig.emit(custom_pull_btn, "Pull Custom", True)
                self._probe_ollama_async(force=True)

            threading.Thread(target=_bg, daemon=True).start()

        custom_pull_btn.clicked.connect(_pull_custom)
        custom_oll_row.addWidget(custom_pull_btn)
        oll_body.addLayout(custom_oll_row)

        # Compact Local GGUF Fallback Models sub-box
        gguf_box = QFrame()
        gguf_box.setObjectName("BrainSubCard")
        gguf_box.setStyleSheet(_GLASS_SUB_CSS)
        gg_lay = QVBoxLayout(gguf_box)
        gg_lay.setContentsMargins(10, 8, 10, 8)
        gg_lay.setSpacing(6)
        gg_hdr = QLabel("Direct Offline GGUF Fallback Models (llama.cpp, no Ollama required):")
        gg_hdr.setFont(QFont(FONT_UI, 8, QFont.Weight.Bold))
        gg_hdr.setStyleSheet(f"color: {C.TEXT_MED}; background: transparent;")
        gg_lay.addWidget(gg_hdr)

        for key, label, downloaded in list_local_models():
            row = QHBoxLayout()
            row.setSpacing(8)
            mlbl = QLabel(f"{'[INSTALLED] ' if downloaded else ''}{label}")
            mlbl.setFont(QFont(FONT_MONO, 7))
            mlbl.setStyleSheet(f"color: {C.GREEN if downloaded else C.ACC2}; background: transparent;")
            row.addWidget(mlbl, stretch=1)
            if not downloaded:
                dl_btn = QPushButton(" Download")
                dl_btn.setIcon(svg_icon("download", "#02111F", 11))
                dl_btn.setFixedHeight(23)
                dl_btn.setFont(QFont(FONT_UI, 7, QFont.Weight.Bold))
                dl_btn.setStyleSheet(f"QPushButton {{ background: {C.ACC2}; color: #02111F; border: none; border-radius: 5px; padding: 0 9px; }}")

                def _dl_handler(model_key, button):
                    def _dl():
                        button.setText("0%")
                        button.setEnabled(False)

                        def _do():
                            try:
                                download_model(
                                    model_key,
                                    progress_callback=lambda d, t: self._dl_btn_sig.emit(
                                        button, f"{d / t * 100:.0f}%" if t > 0 else "...", False
                                    ),
                                )
                                self.add_message("system", f"[OK] {model_key} downloaded.")
                                self._dl_btn_sig.emit(button, "Installed", False)
                            except Exception as e:
                                self.add_message("system", f"[FAIL] Download failed: {e}")
                                self._dl_btn_sig.emit(button, "Download", True)

                        threading.Thread(target=_do, daemon=True).start()

                    return _dl

                dl_btn.clicked.connect(_dl_handler(key, dl_btn))
                row.addWidget(dl_btn)
            gg_lay.addLayout(row)
        oll_body.addWidget(gguf_box)
        lay.addWidget(oll_card)
        lay.addStretch()

        scroll.setWidget(tab)
        cl.addWidget(scroll)

        self._apply_ollama_snapshot(snap)
        self._sync_brain_state()
        return container

    # ── In-place Brain Actions & Sync (Zero-Lag) ──────────────────────
    def _make_metric_tile(self, parent_row: QHBoxLayout, label: str, val_text: str, color: str) -> QLabel:
        tile = QFrame()
        tile.setStyleSheet(
            "QFrame { background: rgba(10, 26, 54, 195); border: 1px solid rgba(56, 189, 248, 55); border-radius: 10px; }"
        )
        tl = QVBoxLayout(tile)
        tl.setContentsMargins(10, 8, 10, 8)
        tl.setSpacing(2)
        t_lbl = QLabel(label)
        t_lbl.setFont(QFont(FONT_UI, 7))
        t_lbl.setStyleSheet(f"color: {C.TEXT_MED}; background: transparent; border: none;")
        tl.addWidget(t_lbl)
        v_lbl = QLabel(val_text)
        v_lbl.setFont(QFont(FONT_MONO, 10, QFont.Weight.Bold))
        v_lbl.setStyleSheet(f"color: {color}; background: transparent; border: none;")
        tl.addWidget(v_lbl)
        parent_row.addWidget(tile, stretch=1)
        return v_lbl

    def _reset_usage_stats(self):
        from core.llm_router import get_router

        get_router().reset_token_stats()
        self.add_message("system", "[OK] AI usage & active time stats reset.")
        self._sync_usage_stats()

    def _sync_usage_stats(self):
        if self._closing or not hasattr(self, "_stat_cloud_lbl"):
            return
        from core.llm_router import get_router

        analytics = get_router().get_usage_analytics()
        summary = analytics["summary"]
        self._stat_cloud_lbl.setText(str(summary["api_calls"]))
        self._stat_local_lbl.setText(str(summary["local_calls"]))
        self._stat_zero_lbl.setText(str(summary["zero_api_hits"]))
        self._stat_time_lbl.setText(
            f"{_fmt_duration(summary['total_duration_sec'])} | {summary['total_tokens']:,} tok"
        )

        while self._usage_rows_lay.count():
            item = self._usage_rows_lay.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()

        providers = analytics["providers"]
        if not providers:
            empty = QLabel("No AI provider calls recorded yet. Send a chat query to see live usage & time breakdown.")
            empty.setFont(QFont(FONT_UI, 8))
            empty.setStyleSheet(f"color: {C.TEXT_DIM}; background: transparent;")
            self._usage_rows_lay.addWidget(empty)
        else:
            for item in providers[:8]:
                pname = item["provider"]
                col = C.GREEN if item["is_local"] else C.PRI
                row_w = QWidget()
                row_w.setStyleSheet("background: transparent;")
                rl = QHBoxLayout(row_w)
                rl.setContentsMargins(0, 1, 0, 1)
                rl.setSpacing(8)

                name_b = QLabel(pname.upper())
                name_b.setFixedWidth(88)
                name_b.setFont(QFont(FONT_MONO, 8, QFont.Weight.Bold))
                name_b.setStyleSheet(f"color: {col}; background: transparent;")
                rl.addWidget(name_b)

                bar = QProgressBar()
                bar.setRange(0, 100)
                bar.setValue(max(4, min(100, int(item["share_pct"]))))
                bar.setTextVisible(False)
                bar.setFixedHeight(7)
                bar.setStyleSheet(
                    "QProgressBar { background: rgba(12, 29, 54, 210); border: none; border-radius: 3px; }"
                    f"QProgressBar::chunk {{ background: {col}; border-radius: 3px; }}"
                )
                rl.addWidget(bar, stretch=1)

                dur_part = _fmt_duration(item["duration_sec"]) if item["duration_sec"] > 0 else "-"
                avg_part = f"avg {item['avg_ms']}ms" if item["avg_ms"] > 0 else "no timer yet"
                mod_part = item["last_model"] or "-"
                if len(mod_part) > 22:
                    mod_part = mod_part[:19] + "..."
                meta_lbl = QLabel(
                    f"{item['calls']} calls ({item['share_pct']}%) | {dur_part} ({avg_part}) | {mod_part} | {_fmt_ago(item['last_used_ts'])}"
                )
                meta_lbl.setFont(QFont(FONT_MONO, 7))
                meta_lbl.setStyleSheet(f"color: {C.TEXT}; background: transparent;")
                rl.addWidget(meta_lbl)
                self._usage_rows_lay.addWidget(row_w)

        recent = analytics["recent"]
        if not recent:
            self._recent_calls_lbl.setText(
                "Recent AI Requests: Ask a chat question now — every Cloud API / Local GPU call will appear here with exact model & milliseconds."
            )
        else:
            rec_lines = ["Recent AI Requests (Latest first):"]
            for rec in recent[:4]:
                tstr = datetime.datetime.fromtimestamp(rec.get("ts", 0)).strftime("%I:%M:%S %p")
                pname = str(rec.get("provider", "")).upper()
                mod = str(rec.get("model", "") or "-")
                ms = int(rec.get("duration_ms", 0))
                tok = int(rec.get("tokens", 0))
                rec_lines.append(f"  {tstr}  |  {pname} / {mod}  |  {ms} ms  |  {tok} tok")
            self._recent_calls_lbl.setText("\n".join(rec_lines))

    def _format_ollama_status(self, snap: dict) -> str:
        n_mod = len(snap.get("installed_models", []))
        if snap.get("running"):
            return f"Ollama Engine: Running ({n_mod} models ready)"
        if snap.get("installed"):
            return f"Ollama Engine: Installed ({n_mod} models on disk - Idle, auto-starts on chat)"
        return "Ollama Engine: Not Installed"

    def _select_brain_mode(self, mode: str):
        from core.llm import set_provider

        set_provider(mode, strict=(mode == "ollama"))
        self._sync_mode_pill(mode)
        self.hud.set_info(llm=mode)
        self.add_message("system", f"LLM Mode: {mode.upper()}")
        self._sync_brain_state()
        if hasattr(self, "_sync_settings_state"):
            self._sync_settings_state()

    def _on_strict_lock_toggled(self, checked: bool):
        from core.app_settings import set_setting
        from core.llm import get_provider

        if get_provider() in ("auto", "off", ""):
            return
        set_setting("llm_strict_provider", bool(checked))
        self.add_message("system", f"[OK] Strict Provider Lock: {'ON' if checked else 'OFF (cross-provider fallback allowed)'}.")
        self._sync_brain_state()

    def _reset_router_cooldowns(self):
        from core.llm_router import get_router

        get_router().reset_cooldowns()
        self.add_message("system", "[OK] LLM cooldowns cleared.")
        self._sync_brain_state()

    def _set_reasoning_mode(self, mode_key: str):
        from core.app_settings import set_setting

        set_setting("reasoning_mode", mode_key)
        self.add_message("system", f"Local GPU Reasoning Mode: {mode_key.upper()}")
        self._sync_brain_state()

    def _activate_ollama_model(self, model_name: str):
        from core.llm import set_provider
        from core.llm_router import get_router

        router = get_router()
        router.set_models("ollama", [model_name] + [x for x in router.get_models("ollama") if x != model_name])
        set_provider("ollama", strict=True)
        self._sync_mode_pill("ollama")
        self.hud.set_info(llm="ollama")
        self.add_message("system", f"[OK] Activated local Ollama model: {model_name}")
        self._sync_brain_state()

    def _toggle_smart_eye(self):
        is_pw = (self._smart_key_inp.echoMode() == QLineEdit.EchoMode.Password)
        self._smart_key_inp.setEchoMode(QLineEdit.EchoMode.Normal if is_pw else QLineEdit.EchoMode.Password)
        self._smart_eye_btn.setIcon(svg_icon("eye-off" if is_pw else "eye", C.PRI if is_pw else C.TEXT_MED, 14))

    def _smart_paste_clipboard(self):
        cb = QApplication.clipboard()
        txt = (cb.text() or "").strip() if cb else ""
        if not txt:
            self._set_smart_status("Clipboard is empty. Copy an API key first.", "warn")
            return
        self._smart_key_inp.setText(txt)
        self._set_smart_status("Key pasted! Click 'Auto-Detect & Connect' to verify.", "info")

    def _set_smart_status(self, text: str, tone: str = "info"):
        if self._closing:
            return
        pal = {
            "ok": (C.GREEN, "rgba(34, 229, 139, 22)", "rgba(34, 229, 139, 85)"),
            "warn": (C.ACC2, "rgba(245, 158, 11, 22)", "rgba(245, 158, 11, 85)"),
            "err": (C.RED, "rgba(244, 63, 94, 24)", "rgba(244, 63, 94, 95)"),
            "info": (C.PRI, "rgba(0, 212, 255, 22)", "rgba(0, 212, 255, 80)"),
        }.get(tone, (C.PRI, "rgba(0, 212, 255, 22)", "rgba(0, 212, 255, 80)"))
        fg, bg, br = pal
        self._smart_status_lbl.setText(text)
        self._smart_status_lbl.setStyleSheet(
            f"color: {fg}; background: {bg}; border: 1px solid {br}; border-radius: 8px; padding: 7px 10px;"
        )
        self._smart_status_lbl.setVisible(bool(text))

    def _start_smart_detect_connect(self):
        raw_txt = self._smart_key_inp.text().strip()
        if not raw_txt:
            self._set_smart_status("Paste at least one API key first.", "warn")
            return
        self._smart_connect_btn.setEnabled(False)
        self._smart_connect_btn.setText("Detecting...")
        self._set_smart_status("Detecting AI provider from key & verifying connection...", "info")

        def _bg():
            from core.llm_router import get_router

            res = get_router().detect_and_connect_api_keys(
                raw_txt,
                progress_cb=lambda msg: self._smart_detect_prog_sig.emit(msg, "info") if not self._closing else None,
            )
            if not self._closing:
                self._smart_detect_done_sig.emit(res)

        threading.Thread(target=_bg, daemon=True).start()

    def _on_smart_detect_progress(self, msg: str, tone: str):
        self._set_smart_status(msg, tone)

    def _on_smart_detect_done(self, res: object):
        if self._closing:
            return
        self._smart_connect_btn.setEnabled(True)
        self._smart_connect_btn.setText(" Auto-Detect & Connect")
        if not isinstance(res, dict):
            self._set_smart_status("Detection failed unexpectedly.", "err")
            return

        ok = bool(res.get("ok"))
        msg = str(res.get("message", ""))
        if ok:
            self._smart_key_inp.clear()
            self._set_smart_status(msg, "ok")
            for c in res.get("connected", []):
                self.add_message("system", f"[OK] {c.get('provider', '').upper()}: {c.get('message', '')}")
        else:
            self._set_smart_status(msg, "err")
            if res.get("needs_custom_url"):
                self._manual_body.setVisible(True)
                unknown = res.get("raw_unknown_keys") or []
                if unknown:
                    self._custom_key_inp.setText(unknown[0])
                self._custom_url_inp.setFocus()

        self._sync_brain_state()

    def _toggle_manual_drawer(self):
        self._manual_body.setVisible(not self._manual_body.isVisible())

    def _open_manual_provider(self, provider: str):
        self._opened_empty_providers.add(provider)
        self._sync_brain_state()
        card = self._provider_cards.get(provider)
        if card is not None:
            card._key_inp.setFocus()

    def _add_custom_endpoint_from_drawer(self):
        from core.app_settings import set_setting
        from core.env_manager import update_env

        url = self._custom_url_inp.text().strip()
        key = self._custom_key_inp.text().strip()
        if not url or not key:
            self._set_smart_status("Enter both Base URL and API Key for the custom endpoint.", "warn")
            return
        set_setting("custom_llm_base_url", url)
        update_env("CUSTOM_LLM_BASE_URL", url)
        update_env("CUSTOM_LLM_API_KEY", key)
        self._custom_key_inp.clear()
        self._opened_empty_providers.add("custom")
        self._sync_brain_state()
        card = self._provider_cards.get("custom")
        if card is not None:
            if card._base_url_inp is not None:
                card._base_url_inp.setText(url)
            card._key_inp.setText(key)
            card._dirty = False
            card._style_save_btn()
            card._run_test_ping()

    def _activate_cloud_provider(self, provider: str):
        from core.llm import set_provider

        set_provider(provider, strict=True)
        self._sync_mode_pill(provider)
        self.hud.set_info(llm=provider)
        self.add_message("system", f"LLM locked to {provider.upper()} (auto-switches within its live models).")
        self._sync_brain_state()
        if hasattr(self, "_sync_settings_state"):
            self._sync_settings_state()

    def _remove_cloud_provider(self, provider: str):
        from core.llm import get_provider, set_provider

        self._opened_empty_providers.discard(provider)
        if get_provider() == provider:
            set_provider("auto", strict=False)
            self._sync_mode_pill("auto")
            self.hud.set_info(llm="auto")
        self.add_message("system", f"[OK] {provider.upper()} removed from active Brain cards.")
        self._sync_brain_state()
        if hasattr(self, "_sync_settings_state"):
            self._sync_settings_state()

    def _on_card_state_changed(self, _provider: str):
        self._sync_brain_state()
        if hasattr(self, "_sync_settings_state"):
            self._sync_settings_state()

    def _sync_brain_state(self):
        """Non-blocking, in-place sync of Brain status, mode tiles, and dynamic provider cards."""
        if self._closing or not hasattr(self, "_llm_info_lbl"):
            return
        from core.app_settings import get_setting
        from core.env_manager import get_storage_security_info
        from core.llm import get_provider, is_strict_provider
        from core.llm_router import PROVIDERS, get_router

        router = get_router()
        active = get_provider()
        strict_lock = is_strict_provider()
        vault_info = get_storage_security_info()
        last_route = router.get_last_route()

        mode_disp = "LOCAL GPU (OFFLINE)" if active == "ollama" else active.upper()
        lock_tag = " [LOCKED]" if strict_lock else (" [AUTO-FAILOVER]" if active not in ("off", "") else "")
        self._llm_info_lbl.setText(
            f"Active Mode: {mode_disp}{lock_tag}  |  Vault: {vault_info['method']} ({vault_info['secret_count']} secret keys)"
        )

        if last_route:
            self._last_route_lbl.setText(
                f"Last Active Route: {last_route['provider'].upper()} / {last_route['model']} (Key #{int(last_route['key_idx']) + 1})"
            )
            self._last_route_lbl.setStyleSheet(f"color: {C.GREEN}; background: transparent;")
        else:
            self._last_route_lbl.setText("Last Active Route: waiting for first AI request")
            self._last_route_lbl.setStyleSheet(f"color: {C.TEXT_DIM}; background: transparent;")

        for mkey, (btn, mcol) in self._mode_tile_btns.items():
            is_sel = (active == mkey)
            btn.setStyleSheet(
                f"QPushButton {{ text-align: left; background: {'rgba(0, 212, 255, 34)' if is_sel else 'rgba(10, 26, 54, 185)'}; "
                f"color: {mcol if is_sel else C.TEXT_MED}; "
                f"border: 1px solid {mcol if is_sel else 'rgba(56, 189, 248, 50)'}; "
                f"border-radius: 10px; padding: 8px 12px; }}"
                f"QPushButton:hover {{ border-color: {mcol}; color: {C.WHITE}; }}"
            )

        self._strict_lock_chk.blockSignals(True)
        self._strict_lock_chk.setText(
            f"Strict Provider Lock (stay strictly inside {active.upper()}'s keys & models)"
            if active not in ("auto", "off", "")
            else "Strict Provider Lock (applies when you activate a single provider via 'Use')"
        )
        self._strict_lock_chk.setEnabled(active not in ("auto", "off", ""))
        self._strict_lock_chk.setChecked(strict_lock)
        self._strict_lock_chk.blockSignals(False)

        r_mode = (get_setting("reasoning_mode", "auto") or "auto").lower()
        for rkey, rb in self._reason_btns.items():
            is_rsel = (r_mode == rkey)
            rb.setFont(QFont(FONT_UI, 7, QFont.Weight.Bold if is_rsel else QFont.Weight.Normal))
            rb.setStyleSheet(
                f"QPushButton {{ background: {C.PRI_GHO if is_rsel else 'rgba(14, 32, 62, 190)'}; "
                f"color: {C.PRI if is_rsel else C.TEXT_MED}; "
                f"border: 1px solid {C.PRI if is_rsel else 'rgba(56, 189, 248, 50)'}; border-radius: 6px; padding: 0 10px; }}"
            )

        # Dynamically decide which cloud provider cards should be displayed
        statuses = {s["name"]: s for s in router.get_provider_status(probe_ollama=False)}
        desired: list[str] = []
        for pname, spec in PROVIDERS.items():
            if spec.get("is_local"):
                continue
            st = statuses.get(pname, {})
            if st.get("has_keys") or pname == active or pname in self._opened_empty_providers:
                desired.append(pname)

        # Keep existing cards cleanly; remove cleared cards; create newly connected cards
        removed = [p for p in list(self._provider_cards.keys()) if p not in desired]
        for p in removed:
            card = self._provider_cards.pop(p)
            card.mark_disposed()
            self._cards_grid.removeWidget(card)
            card.deleteLater()

        for p in desired:
            if p not in self._provider_cards:
                self._provider_cards[p] = ProviderCardWidget(
                    p,
                    on_activate=self._activate_cloud_provider,
                    on_remove=self._remove_cloud_provider,
                    on_state_changed=self._on_card_state_changed,
                )

        # Relayout in 2-column grid cleanly without recreating widgets
        while self._cards_grid.count():
            self._cards_grid.takeAt(0)
        for idx_c, p in enumerate(desired):
            card = self._provider_cards[p]
            self._cards_grid.addWidget(card, idx_c // 2, idx_c % 2)
            card.sync_from_router(is_active=(p == active))

        self._cards_empty_lbl.setVisible(len(desired) == 0)
        if hasattr(self, "_oll_dir_lbl"):
            from core.ollama_manager import resolve_ollama_models_dir

            mdir_str = resolve_ollama_models_dir() or "Default (%USERPROFILE%\\.ollama\\models)"
            self._oll_dir_lbl.setText(f"Models Folder: {mdir_str}")
        self._sync_usage_stats()
        self._sync_rl_dashboard()

    # ── Neural RL Growth Dashboard Sync & Actions (Zero-Blocking) ─────
    def _set_rl_action_status(self, text: str, tone: str = "info"):
        if self._closing or not hasattr(self, "_rl_action_status_lbl"):
            return
        pal = {
            "ok": (C.GREEN, "rgba(34, 229, 139, 22)", "rgba(34, 229, 139, 85)"),
            "warn": (C.ACC2, "rgba(245, 158, 11, 22)", "rgba(245, 158, 11, 85)"),
            "err": (C.RED, "rgba(244, 63, 94, 24)", "rgba(244, 63, 94, 95)"),
            "info": (C.PRI, "rgba(0, 212, 255, 22)", "rgba(0, 212, 255, 80)"),
        }.get(tone, (C.PRI, "rgba(0, 212, 255, 22)", "rgba(0, 212, 255, 80)"))
        fg, bg, br = pal
        self._rl_action_status_lbl.setText(text)
        self._rl_action_status_lbl.setStyleSheet(
            f"color: {fg}; background: {bg}; border: 1px solid {br}; border-radius: 7px; padding: 5px 9px;"
        )
        self._rl_action_status_lbl.setVisible(bool(text))

    def _on_rl_refresh_clicked(self):
        try:
            from core.rl_brain import get_rl_brain
            get_rl_brain().settle_pending_rewards()
        except Exception:
            pass
        self._sync_rl_dashboard()

    def _sync_rl_dashboard(self):
        """Non-blocking refresh of RL Growth Dashboard metrics, bandit preferences & win/mistake log."""
        if self._closing or not hasattr(self, "_rl_stage_badge"):
            return
        try:
            from core.rl_brain import get_rl_brain
            summary = get_rl_brain().get_growth_summary(recent_limit=6)
        except Exception as e:
            self._rl_history_lbl.setText(f"RL Brain unavailable: {e}")
            return

        snum = int(summary.get("stage_num", 1) or 1)
        sname = str(summary.get("stage_name", "Infant"))
        xp = float(summary.get("xp", 0.0) or 0.0)
        nxt_xp = summary.get("next_stage_xp")
        nxt_name = summary.get("next_stage_name") or {
            1: "Stage 2 - Toddler",
            2: "Stage 3 - Explorer",
            3: "Stage 4 - Autonomous",
        }.get(snum)
        pct = max(0, min(100, int(round(float(summary.get("stage_progress_pct", 0.0) or 0.0)))))

        stage_col = {1: C.PRI, 2: C.ACC, 3: C.VIOLET, 4: C.GREEN}.get(snum, C.PRI)
        self._rl_stage_badge.setText(f"STAGE {snum} - {sname.upper()}")
        self._rl_stage_badge.setStyleSheet(
            f"color: {stage_col}; background: rgba(0, 212, 255, 20); "
            f"border: 1px solid {stage_col}; border-radius: 9px; padding: 3px 10px;"
        )

        if nxt_xp is not None and nxt_name:
            self._rl_xp_lbl.setText(f"{xp:.1f} / {nxt_xp} XP ({pct}%)  |  Next: {nxt_name}")
        else:
            self._rl_xp_lbl.setText(f"{xp:.1f} XP ({pct}%)  |  Top Autonomy Stage Reached")
        self._rl_xp_bar.setValue(pct)

        auto_pct = float(summary.get("autonomy_rate_pct", 0.0) or 0.0)
        zero_turns = int(summary.get("zero_llm_turns", 0) or 0)
        tot_turns = int(summary.get("total_turns", 0) or 0)
        self._rl_autonomy_lbl.setText(f"{auto_pct:.1f}% ({zero_turns}/{tot_turns})")

        rl_turns = int(summary.get("rl_handled_turns", 0) or 0)
        cls_cnt = int(summary.get("policy_classes", 0) or 0)
        skills_cnt = int(summary.get("distilled_skills_count", 0) or 0)
        self._rl_handled_lbl.setText(f"{rl_turns} RL | {cls_cnt} cls | {skills_cnt} skills")

        wins = int(summary.get("wins", 0) or 0)
        mistakes = int(summary.get("mistakes", 0) or 0)
        self._rl_wins_lbl.setText(f"{wins} wins | {mistakes} mistakes")

        sleep_runs = int(summary.get("sleep_train_count", 0) or 0)
        val_acc_pct = int(round(float(summary.get("policy_val_acc", 0.0) or 0.0) * 100))
        self._rl_sleep_lbl.setText(f"{sleep_runs} runs | {val_acc_pct}% acc")

        bandits = summary.get("bandit_preferences") or []
        if not bandits:
            self._rl_bandit_lbl.setText(
                "Bandit Preferences: No preferences learned yet (play music & rate with Good/Flag to adapt)."
            )
        else:
            by_grp: dict[str, list[str]] = {}
            for item in bandits:
                grp = str(item.get("group", "choice"))
                arm = str(item.get("arm", ""))
                qv = float(item.get("q_value", 0.5))
                pulls = int(item.get("pulls", 0))
                by_grp.setdefault(grp, []).append(f"{arm} Q={qv:.2f} ({pulls}x)")
            parts = [f"{grp}: {' vs '.join(arms)}" for grp, arms in by_grp.items()]
            self._rl_bandit_lbl.setText("Bandit Preferences:  " + "  |  ".join(parts))

        recent = summary.get("recent_events") or []
        if not recent:
            self._rl_history_lbl.setText("Recent Win / Mistake History: waiting for your first commands.")
        else:
            lines = ["Recent Win / Mistake History (Latest first):"]
            for ev in recent:
                tstr = datetime.datetime.fromtimestamp(float(ev.get("ts", 0.0))).strftime("%I:%M %p").lstrip("0")
                rew = float(ev.get("reward", 0.0))
                fb = str(ev.get("feedback", "")).upper()
                route = str(ev.get("route", "nlu")).upper()
                act = str(ev.get("action", ""))
                txt = str(ev.get("text", "")).replace("\n", " ").strip()
                if len(txt) > 36:
                    txt = txt[:33] + "..."
                tag = f"+{rew:.1f}" if rew >= 0 else f"{rew:.1f}"
                llm_tag = "LLM" if ev.get("used_llm") else "0-LLM"
                lines.append(f"  {tstr}  |  [{tag} {fb}]  |  {route} ({llm_tag})  |  '{txt}' -> {act}")
            self._rl_history_lbl.setText("\n".join(lines))

        if hasattr(self, "_home_rl_pill") and self._home_rl_pill is not None:
            self._home_rl_pill.setText(f"{sname} · {int(round(xp))} XP · {auto_pct:.0f}% 0-LLM")

    def _start_rl_sleep_train(self):
        if self._closing:
            return
        self._rl_train_btn.setEnabled(False)
        self._rl_train_btn.setText(" Training...")
        self._set_rl_action_status("Running Sleep Training on Replay Memory...", "info")

        def _bg():
            try:
                from core.rl_brain import get_rl_brain
                res = get_rl_brain().sleep_train(force=True)
            except Exception as e:
                res = {"trained": False, "reason": str(e)}
            if not self._closing and hasattr(self, "_rl_train_done_sig"):
                try:
                    self._rl_train_done_sig.emit(res)
                except RuntimeError:
                    pass

        threading.Thread(target=_bg, daemon=True).start()

    def _on_rl_sleep_train_done(self, res: object):
        if self._closing:
            return
        self._rl_train_btn.setEnabled(True)
        self._rl_train_btn.setText(" Sleep Train Now")
        if not isinstance(res, dict):
            self._set_rl_action_status("Sleep training finished.", "info")
            self._sync_rl_dashboard()
            return

        if res.get("trained"):
            acc_pct = int(round(float(res.get("val_acc", 0.0) or 0.0) * 100))
            msg = (
                f"[OK] Sleep training done: {res.get('classes', 0)} classes from "
                f"{res.get('samples', 0)} samples ({acc_pct}% validation acc)."
            )
            self._set_rl_action_status(msg, "ok")
            self.add_message("system", msg)
        elif res.get("rolled_back"):
            msg = "[WARN] Sleep training kept previous policy weights (validation accuracy guard)."
            self._set_rl_action_status(msg, "warn")
        else:
            reason = str(res.get("reason", "insufficient_samples"))
            msg = f"Need at least 2 distinct command classes & 4+ turns first ({reason})."
            self._set_rl_action_status(msg, "warn")
        self._sync_rl_dashboard()

    def _on_rl_teach_clicked(self):
        if self._closing:
            return
        phrase = (self._rl_teach_phrase_inp.text() or "").strip()
        cmd = (self._rl_teach_cmd_inp.text() or "").strip()
        if not phrase or not cmd:
            self._set_rl_action_status("Enter both a custom phrase and a target command (e.g. volume down).", "warn")
            return

        from core.presets import match_preset
        from core.rl_brain import BLOCKED_RL_ACTIONS, get_rl_brain
        from utils.nlp import detect_intent

        cmd_preset = match_preset(cmd)
        if cmd_preset is not None:
            action = f"preset:{cmd_preset['id']}"
        else:
            c_int = detect_intent(cmd)
            if c_int in (
                "unknown",
                "factual_qa",
                "rl_teach",
                "rl_reset",
                "rl_status",
                "rl_sleep_train",
                "rl_feedback_good",
                "rl_feedback_wrong",
            ):
                self._set_rl_action_status(
                    f"Could not map '{cmd}'. Try a known command like volume down, mute, open chrome, or coding mode.",
                    "warn",
                )
                return
            action = f"intent:{c_int}"

        if action in BLOCKED_RL_ACTIONS:
            self._set_rl_action_status("Cannot teach destructive or protected system actions for safety.", "err")
            return

        res = get_rl_brain().teach_phrase(phrase, action)
        if not res.get("ok"):
            self._set_rl_action_status(f"Could not save phrase ({res.get('reason', 'error')}).", "err")
            return

        self._rl_teach_phrase_inp.clear()
        self._rl_teach_cmd_inp.clear()
        if res.get("trained"):
            msg = f"[OK] Taught '{phrase}' -> {action} & retrained Student Policy (0-LLM ready!)."
        else:
            msg = f"[OK] Saved '{phrase}' -> {action} (+10 XP). Add one more command class & click Sleep Train."
        self._set_rl_action_status(msg, "ok")
        self.add_message("system", msg)
        self._sync_rl_dashboard()
        if hasattr(self, "_show_toast"):
            self._show_toast(f"Taught -> {action}", tone="ok")

    def _on_rl_reset_clicked(self):
        if self._closing:
            return
        app_inst = QApplication.instance()
        is_headless = app_inst is not None and app_inst.platformName().lower() in ("offscreen", "minimal")
        if not is_headless:
            ans = QMessageBox.question(
                self,
                "Reset RL Brain",
                "Reset all RL XP, Replay experiences, Bandit preferences, and Student Policy weights back to Stage 1?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if ans != QMessageBox.StandardButton.Yes:
                return
        self._reset_rl_brain_confirmed()

    def _reset_rl_brain_confirmed(self):
        from core.rl_brain import get_rl_brain

        get_rl_brain().reset_all()
        msg = "[OK] RL Brain reset cleanly to Stage 1 - Infant (0 XP)."
        self._set_rl_action_status(msg, "info")
        self.add_message("system", msg)
        self._sync_rl_dashboard()

    def _probe_ollama_async(self, force: bool = False):
        if self._closing:
            return
        if self._ollama_probe_inflight and not force:
            return
        self._ollama_probe_inflight = True

        def _bg():
            from core.ollama_manager import refresh_ollama_snapshot
            try:
                snap = refresh_ollama_snapshot(timeout=0.5)
                if not self._closing and hasattr(self, "_ollama_snap_sig"):
                    self._ollama_snap_sig.emit(snap)
            finally:
                self._ollama_probe_inflight = False

        threading.Thread(target=_bg, daemon=True).start()

    def _apply_ollama_snapshot(self, snap: dict):
        if self._closing or not hasattr(self, "_oll_status_lbl"):
            return
        from core.ollama_manager import list_recommended_ollama_models_from_installed

        installed = bool(snap.get("installed"))
        running = bool(snap.get("running"))
        checked = bool(snap.get("checked"))

        if running:
            self._oll_status_lbl.setText(self._format_ollama_status(snap))
            self._oll_status_lbl.setStyleSheet(f"color: {C.GREEN}; background: transparent;")
        elif installed:
            self._oll_status_lbl.setText(self._format_ollama_status(snap))
            self._oll_status_lbl.setStyleSheet(f"color: {C.PRI}; background: transparent;")
        else:
            self._oll_status_lbl.setText("Ollama Engine: Not Installed")
            self._oll_status_lbl.setStyleSheet(f"color: {C.ACC2}; background: transparent;")

        self._oll_install_btn.setVisible(not installed)

        running_models = snap.get("running_models") or []
        if running_models:
            r0 = running_models[0]
            self._gpu_stat_lbl.setText(f"Loaded: {r0['name']} ({r0['size_vram_mb']:.0f} MB VRAM, {r0['gpu_pct']}% GPU)")
            self._gpu_stat_lbl.setStyleSheet(f"color: {C.GREEN}; background: transparent;")
        elif running:
            self._gpu_stat_lbl.setText("Ollama Ready (Idle - 0 MB VRAM)")
            self._gpu_stat_lbl.setStyleSheet(f"color: {C.PRI}; background: transparent;")
        else:
            self._gpu_stat_lbl.setText("VRAM: Idle (Auto-starts on chat)")
            self._gpu_stat_lbl.setStyleSheet(f"color: {C.TEXT_DIM}; background: transparent;")

        recs = list_recommended_ollama_models_from_installed(snap.get("installed_models", []))
        for rec in recs:
            row_refs = self._oll_model_rows.get(rec["name"])
            if not row_refs:
                continue
            is_inst = bool(rec["installed"])
            badge = "[INSTALLED] " if is_inst else ""
            row_refs["label"].setText(f"{badge}{rec['name']}  ({rec['size']} | {rec['tier']}) - {rec['desc']}")
            row_refs["label"].setStyleSheet(f"color: {C.GREEN if is_inst else C.TEXT}; background: transparent;")
            row_refs["activate_btn"].setVisible(is_inst and not bool(rec.get("vision")))
            row_refs["pull_btn"].setVisible(not is_inst)

        # Render any additional locally installed models (e.g. qwen3:4b, algora-personal)
        while self._extra_oll_lay.count():
            item = self._extra_oll_lay.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()

        rec_names_low = {r["name"].lower() for r in recs}
        rec_bases_low = {r["name"].split(":", 1)[0].lower() for r in recs if ":" not in r["name"]}
        extras = [
            m for m in (snap.get("installed_models") or [])
            if m.lower() not in rec_names_low and m.split(":", 1)[0].lower() not in rec_bases_low
        ]
        if extras:
            hdr_e = QLabel("Other Installed Local Models on Disk:")
            hdr_e.setFont(QFont(FONT_UI, 8, QFont.Weight.Bold))
            hdr_e.setStyleSheet(f"color: {C.PRI}; background: transparent;")
            self._extra_oll_lay.addWidget(hdr_e)
            for ex in extras:
                ex_w = QWidget()
                ex_w.setStyleSheet("background: transparent;")
                ex_l = QHBoxLayout(ex_w)
                ex_l.setContentsMargins(0, 0, 0, 0)
                ex_l.setSpacing(8)
                elbl = QLabel(f"[INSTALLED] {ex}  (Ready offline on disk)")
                elbl.setFont(QFont(FONT_MONO, 8))
                elbl.setStyleSheet(f"color: {C.GREEN}; background: transparent;")
                ex_l.addWidget(elbl, stretch=1)
                e_btn = QPushButton("Activate")
                e_btn.setFixedHeight(24)
                e_btn.setFont(QFont(FONT_UI, 7, QFont.Weight.Bold))
                e_btn.setCursor(Qt.CursorShape.PointingHandCursor)
                e_btn.setStyleSheet(f"QPushButton {{ background: {C.PRI_GHO}; color: {C.PRI}; border: 1px solid {C.PRI_DIM}; border-radius: 5px; padding: 0 10px; }}")
                e_btn.clicked.connect(lambda _c=False, mn=ex: self._activate_ollama_model(mn))
                ex_l.addWidget(e_btn)
                self._extra_oll_lay.addWidget(ex_w)
        self._extra_oll_host.setVisible(bool(extras))

    def _on_provider_verified(self, pname: str, res: object):
        if self._closing:
            return
        if isinstance(res, dict):
            tag = "[OK]" if res.get("ok") else "[FAIL]"
            self.add_message("system", f"{tag} {pname.upper()}: {res.get('message', '')}")
        self._sync_brain_state()

    def _update_dl_btn(self, btn, text: str, enabled: bool):
        try:
            btn.setText(text)
            btn.setEnabled(enabled)
        except Exception:
            pass
