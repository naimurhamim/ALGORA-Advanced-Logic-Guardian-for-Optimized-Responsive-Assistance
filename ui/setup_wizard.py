# -*- coding: utf-8 -*-
"""
A.L.G.O.R.A 2.0 -- Hardware-Aware First-Run & Settings Setup Wizard (Zero Emojis)
Detects system RAM, NVIDIA GPU VRAM, and Ollama availability to guide users
through personalized profile, AI engine, and desktop overlay configuration.
"""

from __future__ import annotations

import os
import subprocess
import threading
from typing import Any

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from config import DATA_DIR
from core.app_settings import get_setting, get_user_gender, set_setting, set_user_gender, update_settings
from core.env_manager import ENV_FILE, get_env, update_env
from core.llm import set_provider
from core.ollama_manager import find_ollama_exe, is_ollama_running
from ui.icons import mark_pixmap, svg_icon
from ui.qt_theme import C, FONT_MONO, FONT_UI, INPUT_CSS
from voice.stt import set_stt_language


def _query_nvidia_gpu() -> tuple[str | None, int]:
    """Query primary NVIDIA GPU name and VRAM in MB via nvidia-smi if present."""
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
        first_line = proc.stdout.strip().splitlines()[0].strip()
        parts = [p.strip() for p in first_line.split(",")]
        if len(parts) >= 2:
            gpu_name = parts[0] or None
            vram_mb = int(float(parts[1]))
            return gpu_name, max(0, vram_mb)
    except Exception:
        pass
    return None, 0


def _quick_initial_hardware_profile() -> dict[str, Any]:
    """Instant (0ms) initial hardware profile so Setup Wizard opens with zero lag."""
    ram_gb = 0.0
    try:
        import psutil
        ram_gb = round(psutil.virtual_memory().total / (1024 ** 3), 1)
    except Exception:
        pass
    ollama_installed = bool(find_ollama_exe())
    rec_model = "qwen2.5:3b" if ram_gb >= 12.0 else "qwen2.5:1.5b"
    return {
        "ram_gb": ram_gb,
        "gpu_name": None,
        "vram_mb": 0,
        "ollama_installed": ollama_installed,
        "ollama_running": False,
        "recommended_mode": "auto",
        "recommended_model": rec_model,
        "recommendation_text": "Scanning GPU & Ollama status in background...",
    }


def detect_hardware_profile() -> dict[str, Any]:
    """Inspect system RAM, NVIDIA GPU VRAM, and Ollama installation cleanly."""
    ram_gb = 0.0
    try:
        import psutil
        ram_gb = round(psutil.virtual_memory().total / (1024 ** 3), 1)
    except Exception:
        pass

    gpu_name, vram_mb = _query_nvidia_gpu()
    ollama_installed = bool(find_ollama_exe())
    ollama_running = bool(is_ollama_running(timeout=0.35)) if ollama_installed else False

    if vram_mb >= 3500:
        rec_mode = "ollama" if ollama_installed else "auto"
        rec_model = "qwen3:4b-instruct-2507-q4_K_M"
        rec_text = (
            f"Detected {gpu_name or 'GPU'} ({vram_mb} MB VRAM). "
            "Ideal for Local GPU AI via Ollama (qwen3:4b) with 0 cloud cost!"
        )
    elif ram_gb >= 12.0:
        rec_mode = "auto"
        rec_model = "qwen2.5:3b"
        rec_text = (
            f"Detected {ram_gb} GB RAM without dedicated 4 GB+ GPU. "
            "Recommended: Auto Failover (Free Cloud API + light local qwen2.5:3b)."
        )
    else:
        rec_mode = "auto"
        rec_model = ""
        rec_text = (
            f"Detected lightweight hardware ({ram_gb or '?'} GB RAM). "
            "Recommended: Zero-API Core + Free Cloud API (Groq / Gemini) for fast replies."
        )

    return {
        "ram_gb": ram_gb,
        "gpu_name": gpu_name,
        "vram_mb": vram_mb,
        "ollama_installed": ollama_installed,
        "ollama_running": ollama_running,
        "recommended_mode": rec_mode,
        "recommended_model": rec_model,
        "recommendation_text": rec_text,
    }


def should_show_first_run_wizard() -> bool:
    """Return True when onboarding wizard has never been completed on a fresh install."""
    if bool(get_setting("setup_completed", False)):
        return False

    # Never pop up unexpectedly on an existing configured user workspace
    has_existing_data = (
        os.path.exists(os.path.join(DATA_DIR, "memory.json"))
        or os.path.exists(os.path.join(DATA_DIR, "algora_knowledge.db"))
    )
    has_existing_key = any(
        bool((get_env(k, "") or "").strip())
        for k in ("GEMINI_API_KEY", "GROQ_API_KEY", "OPENROUTER_API_KEY", "OPENAI_API_KEY")
    )
    if os.path.exists(ENV_FILE) and has_existing_data and has_existing_key:
        set_setting("setup_completed", True)
        return False
    return True


_COMBO_CSS = f"""
    QComboBox {{
        background: {C.PANEL2};
        color: {C.WHITE};
        border: 1px solid {C.BORDER_B};
        border-radius: 8px;
        padding: 6px 12px;
    }}
    QComboBox QAbstractItemView {{
        background: {C.PANEL};
        color: {C.WHITE};
        selection-background-color: {C.PRI_GHO};
    }}
"""


class SetupWizardDialog(QDialog):
    """Clean 3-step Midnight-Navy onboarding & reconfiguration wizard."""

    _oll_sig = pyqtSignal(str, bool, bool)      # (status_text, still_busy, success)
    _verify_wiz_sig = pyqtSignal(str, str)       # (status_text, color)
    _hw_ready_sig = pyqtSignal(dict)             # (full hardware profile from background thread)

    def __init__(self, parent=None, hw_profile: dict[str, Any] | None = None):
        super().__init__(parent)
        self.setWindowTitle("A.L.G.O.R.A 2.0 -- Setup Wizard")
        self.setMinimumSize(660, 560)
        self.resize(670, 580)
        self.setStyleSheet(f"QDialog {{ background: {C.BG}; color: {C.TEXT}; }}")
        self._deferred_hw = hw_profile is None
        self._hw = hw_profile if hw_profile is not None else _quick_initial_hardware_profile()
        self._oll_sig.connect(self._on_wiz_oll_progress)
        self._verify_wiz_sig.connect(self._on_wiz_verify_done)
        self._hw_ready_sig.connect(self._on_hw_ready)

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 18)
        root.setSpacing(14)

        # Header
        hdr = QHBoxLayout()
        hdr.setSpacing(12)
        logo = QLabel()
        logo.setPixmap(mark_pixmap(40))
        logo.setFixedSize(44, 44)
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        logo.setStyleSheet("background: transparent;")
        hdr.addWidget(logo)

        hcol = QVBoxLayout()
        hcol.setSpacing(2)
        title = QLabel("A.L.G.O.R.A 2.0 Setup Wizard")
        title.setFont(QFont(FONT_UI, 13, QFont.Weight.Bold))
        title.setStyleSheet(f"color: {C.WHITE}; background: transparent;")
        hcol.addWidget(title)
        self._step_sub_lbl = QLabel("Step 1 of 3 -- Personalize Your Assistant")
        self._step_sub_lbl.setFont(QFont(FONT_UI, 9))
        self._step_sub_lbl.setStyleSheet(f"color: {C.PRI}; background: transparent;")
        hcol.addWidget(self._step_sub_lbl)
        hdr.addLayout(hcol, stretch=1)
        root.addLayout(hdr)

        sep = QFrame()
        sep.setFixedHeight(1)
        sep.setStyleSheet(f"background: {C.BORDER};")
        root.addWidget(sep)

        self._pages = QStackedWidget()
        self._pages.addWidget(self._build_step1_profile())
        self._pages.addWidget(self._build_step2_engine())
        self._pages.addWidget(self._build_step3_preferences())
        root.addWidget(self._pages, stretch=1)

        # Footer Navigation
        foot = QHBoxLayout()
        foot.setSpacing(10)
        self._skip_btn = QPushButton("Skip for Now")
        self._skip_btn.setFixedHeight(34)
        self._skip_btn.setFont(QFont(FONT_UI, 8, QFont.Weight.DemiBold))
        self._skip_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._skip_btn.setStyleSheet(
            f"QPushButton {{ background: transparent; color: {C.TEXT_DIM}; border: 1px solid {C.BORDER}; border-radius: 7px; padding: 0 14px; }}"
            f"QPushButton:hover {{ color: {C.TEXT}; border-color: {C.BORDER_B}; }}"
        )
        self._skip_btn.clicked.connect(self._on_skip)
        foot.addWidget(self._skip_btn)
        foot.addStretch()

        self._back_btn = QPushButton("Back")
        self._back_btn.setFixedHeight(34)
        self._back_btn.setFont(QFont(FONT_UI, 9, QFont.Weight.DemiBold))
        self._back_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._back_btn.setStyleSheet(
            f"QPushButton {{ background: {C.PANEL2}; color: {C.WHITE}; border: 1px solid {C.BORDER_B}; border-radius: 7px; padding: 0 16px; }}"
        )
        self._back_btn.clicked.connect(self._go_prev)
        foot.addWidget(self._back_btn)

        self._next_btn = QPushButton("Next ->")
        self._next_btn.setFixedHeight(34)
        self._next_btn.setFont(QFont(FONT_UI, 9, QFont.Weight.Bold))
        self._next_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._next_btn.setStyleSheet(
            f"QPushButton {{ background: {C.PRI}; color: #02111F; border: none; border-radius: 7px; padding: 0 18px; }}"
            f"QPushButton:hover {{ background: #3DE2FF; }}"
        )
        self._next_btn.clicked.connect(self._go_next)
        foot.addWidget(self._next_btn)
        root.addLayout(foot)

        self._sync_nav()
        if self._deferred_hw:
            threading.Thread(
                target=lambda: self._hw_ready_sig.emit(detect_hardware_profile()),
                daemon=True,
            ).start()

    def _card(self) -> tuple[QFrame, QVBoxLayout]:
        card = QFrame()
        card.setStyleSheet(
            f"QFrame {{ background: {C.PANEL}; border: 1px solid {C.BORDER}; border-radius: 10px; }}"
        )
        lay = QVBoxLayout(card)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.setSpacing(8)
        return card, lay

    def _field_label(self, text: str) -> QLabel:
        lb = QLabel(text)
        lb.setFont(QFont(FONT_UI, 8, QFont.Weight.DemiBold))
        lb.setStyleSheet(f"color: {C.TEXT_MED}; background: transparent; border: none;")
        return lb

    def _build_step1_profile(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)

        card, cl = self._card()
        cl.addWidget(self._field_label("Your Name / Nickname (optional):"))
        self._name_inp = QLineEdit(get_env("USER_NAME", ""))
        self._name_inp.setPlaceholderText("Optional nickname")
        self._name_inp.setFixedHeight(34)
        self._name_inp.setFont(QFont(FONT_UI, 9))
        self._name_inp.setStyleSheet(INPUT_CSS)
        cl.addWidget(self._name_inp)

        cl.addWidget(self._field_label("Gender / Addressing Style:"))
        self._gender_combo = QComboBox()
        self._gender_combo.setFixedHeight(34)
        self._gender_combo.setFont(QFont(FONT_UI, 9))
        self._gender_combo.setStyleSheet(_COMBO_CSS)
        self._gender_combo.addItem("Male (Sir / স্যার)", "male")
        self._gender_combo.addItem("Female (Madam / ম্যাডাম)", "female")
        g_idx = self._gender_combo.findData(get_user_gender())
        self._gender_combo.setCurrentIndex(max(0, g_idx))
        cl.addWidget(self._gender_combo)

        cl.addWidget(self._field_label("Default City (for live Weather & Daily Briefing):"))
        self._city_inp = QLineEdit(get_env("DEFAULT_CITY", "Dhaka") or "Dhaka")
        self._city_inp.setFixedHeight(34)
        self._city_inp.setFont(QFont(FONT_UI, 9))
        self._city_inp.setStyleSheet(INPUT_CSS)
        cl.addWidget(self._city_inp)

        cl.addWidget(self._field_label("Voice & Reply Language:"))
        self._lang_combo = QComboBox()
        self._lang_combo.setFixedHeight(34)
        self._lang_combo.setFont(QFont(FONT_UI, 9))
        self._lang_combo.setStyleSheet(_COMBO_CSS)
        self._lang_combo.addItem("Auto (Bangla + English)", "auto")
        self._lang_combo.addItem("Bangla First", "bn")
        self._lang_combo.addItem("English Only", "en")
        cur_lang = (get_setting("stt_language", "auto") or "auto").lower()
        idx = self._lang_combo.findData(cur_lang)
        self._lang_combo.setCurrentIndex(max(0, idx))
        cl.addWidget(self._lang_combo)

        cl.addWidget(self._field_label("Your GitHub URL (optional -- used by 'open github'):"))
        self._github_inp = QLineEdit(get_env("MY_GITHUB", ""))
        self._github_inp.setPlaceholderText("https://github.com/username")
        self._github_inp.setFixedHeight(34)
        self._github_inp.setFont(QFont(FONT_UI, 9))
        self._github_inp.setStyleSheet(INPUT_CSS)
        cl.addWidget(self._github_inp)

        cl.addWidget(self._field_label("Your Portfolio / Website URL (optional):"))
        self._site_inp = QLineEdit(get_env("MY_WEBSITE", ""))
        self._site_inp.setPlaceholderText("https://your-site.example.com")
        self._site_inp.setFixedHeight(34)
        self._site_inp.setFont(QFont(FONT_UI, 9))
        self._site_inp.setStyleSheet(INPUT_CSS)
        cl.addWidget(self._site_inp)

        lay.addWidget(card)
        lay.addStretch()
        return page

    def _build_step2_engine(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)

        hw_card, hcl = self._card()
        hw_head = QHBoxLayout()
        ico = QLabel()
        ico.setPixmap(svg_icon("cpu", C.PRI, 16).pixmap(16, 16))
        ico.setStyleSheet("background: transparent; border: none;")
        hw_head.addWidget(ico)
        hw_t = QLabel("Live Hardware Scan")
        hw_t.setFont(QFont(FONT_UI, 9, QFont.Weight.Bold))
        hw_t.setStyleSheet(f"color: {C.WHITE}; background: transparent; border: none;")
        hw_head.addWidget(hw_t)
        hw_head.addStretch()
        hcl.addLayout(hw_head)

        gpu_str = (
            f"{self._hw['gpu_name']} ({self._hw['vram_mb']} MB VRAM)"
            if self._hw.get("gpu_name")
            else "Integrated / No NVIDIA GPU detected"
        )
        oll_str = "Installed" if self._hw.get("ollama_installed") else "Not installed"
        self._hw_stats_lbl = QLabel(
            f"RAM: {self._hw.get('ram_gb', 0)} GB  |  GPU: {gpu_str}  |  Ollama: {oll_str}"
        )
        self._hw_stats_lbl.setFont(QFont(FONT_MONO, 8))
        self._hw_stats_lbl.setWordWrap(True)
        self._hw_stats_lbl.setStyleSheet(f"color: {C.TEXT}; background: transparent; border: none;")
        hcl.addWidget(self._hw_stats_lbl)

        self._hw_rec_lbl = QLabel(self._hw.get("recommendation_text", ""))
        self._hw_rec_lbl.setFont(QFont(FONT_UI, 8))
        self._hw_rec_lbl.setWordWrap(True)
        self._hw_rec_lbl.setStyleSheet(f"color: {C.GREEN}; background: transparent; border: none;")
        hcl.addWidget(self._hw_rec_lbl)

        # 1-Click Local AI Setup inside Wizard Step 2
        wiz_oll_row = QHBoxLayout()
        wiz_oll_row.setSpacing(8)
        self._wiz_rec_tag = self._hw.get("recommended_model") or "qwen2.5:3b"

        self._wiz_install_oll_btn = QPushButton("1-Click Install Ollama")
        self._wiz_install_oll_btn.setFixedHeight(28)
        self._wiz_install_oll_btn.setFont(QFont(FONT_UI, 8, QFont.Weight.Bold))
        self._wiz_install_oll_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._wiz_install_oll_btn.setStyleSheet(
            f"QPushButton {{ background: {C.PANEL2}; color: {C.PRI}; border: 1px solid {C.PRI_DIM}; border-radius: 6px; padding: 0 10px; }}"
        )
        self._wiz_install_oll_btn.setVisible(not bool(self._hw.get("ollama_installed")))
        self._wiz_install_oll_btn.clicked.connect(self._start_wiz_install_ollama)
        wiz_oll_row.addWidget(self._wiz_install_oll_btn)

        self._wiz_pull_model_btn = QPushButton(f"1-Click Download {self._wiz_rec_tag}")
        self._wiz_pull_model_btn.setFixedHeight(28)
        self._wiz_pull_model_btn.setFont(QFont(FONT_UI, 8, QFont.Weight.Bold))
        self._wiz_pull_model_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._wiz_pull_model_btn.setStyleSheet(
            f"QPushButton {{ background: {C.ACC2}; color: {C.BG}; border: none; border-radius: 6px; padding: 0 12px; }}"
        )
        self._wiz_pull_model_btn.clicked.connect(lambda: self._start_wiz_pull_model(self._wiz_rec_tag))
        wiz_oll_row.addWidget(self._wiz_pull_model_btn)

        self._wiz_oll_status_lbl = QLabel("")
        self._wiz_oll_status_lbl.setFont(QFont(FONT_MONO, 8))
        self._wiz_oll_status_lbl.setStyleSheet(f"color: {C.PRI}; background: transparent; border: none;")
        wiz_oll_row.addWidget(self._wiz_oll_status_lbl, stretch=1)
        hcl.addLayout(wiz_oll_row)
        lay.addWidget(hw_card)

        eng_card, ecl = self._card()
        ecl.addWidget(self._field_label("AI Routing Mode:"))
        self._mode_combo = QComboBox()
        self._mode_combo.setFixedHeight(32)
        self._mode_combo.setFont(QFont(FONT_UI, 9))
        self._mode_combo.setStyleSheet(_COMBO_CSS)
        self._mode_combo.addItem("Auto Failover (Local Ollama + Free Cloud Keys)", "auto")
        self._mode_combo.addItem("Local GPU Offline Only (Ollama, 0 Cloud Calls)", "ollama")
        self._mode_combo.addItem("Zero-LLM Offline (Fast Rules & Built-In Tools Only)", "off")
        cur_mode = (
            get_setting("llm_provider", "")
            or self._hw.get("recommended_mode", "auto")
        ).lower()
        m_idx = self._mode_combo.findData(cur_mode)
        self._mode_combo.setCurrentIndex(max(0, m_idx))
        ecl.addWidget(self._mode_combo)

        ecl.addWidget(self._field_label("Cloud API Keys (optional -- comma-separated, DPAPI encrypted):"))
        keys_grid = QHBoxLayout()
        keys_grid.setSpacing(8)

        col_l = QVBoxLayout()
        col_l.setSpacing(6)
        col_l.addWidget(self._field_label("Groq (console.groq.com):"))
        self._groq_inp = QLineEdit(get_env("GROQ_API_KEY", ""))
        self._groq_inp.setEchoMode(QLineEdit.EchoMode.Password)
        self._groq_inp.setPlaceholderText("gsk_... (comma for backups)")
        self._groq_inp.setFixedHeight(30)
        self._groq_inp.setFont(QFont(FONT_UI, 8))
        self._groq_inp.setStyleSheet(INPUT_CSS)
        col_l.addWidget(self._groq_inp)

        col_l.addWidget(self._field_label("xAI Grok (console.x.ai):"))
        self._xai_inp = QLineEdit(get_env("XAI_API_KEY", ""))
        self._xai_inp.setEchoMode(QLineEdit.EchoMode.Password)
        self._xai_inp.setPlaceholderText("xai-... (optional)")
        self._xai_inp.setFixedHeight(30)
        self._xai_inp.setFont(QFont(FONT_UI, 8))
        self._xai_inp.setStyleSheet(INPUT_CSS)
        col_l.addWidget(self._xai_inp)

        col_r = QVBoxLayout()
        col_r.setSpacing(6)
        col_r.addWidget(self._field_label("Gemini (aistudio.google.com):"))
        self._gemini_inp = QLineEdit(get_env("GEMINI_API_KEY", ""))
        self._gemini_inp.setEchoMode(QLineEdit.EchoMode.Password)
        self._gemini_inp.setPlaceholderText("AQ.... or AIza... (comma for backups)")
        self._gemini_inp.setFixedHeight(30)
        self._gemini_inp.setFont(QFont(FONT_UI, 8))
        self._gemini_inp.setStyleSheet(INPUT_CSS)
        col_r.addWidget(self._gemini_inp)

        col_r.addWidget(self._field_label("OpenRouter (openrouter.ai/keys):"))
        self._openrouter_inp = QLineEdit(get_env("OPENROUTER_API_KEY", ""))
        self._openrouter_inp.setEchoMode(QLineEdit.EchoMode.Password)
        self._openrouter_inp.setPlaceholderText("sk-or-v1-... (free models ready)")
        self._openrouter_inp.setFixedHeight(30)
        self._openrouter_inp.setFont(QFont(FONT_UI, 8))
        self._openrouter_inp.setStyleSheet(INPUT_CSS)
        col_r.addWidget(self._openrouter_inp)

        keys_grid.addLayout(col_l, stretch=1)
        keys_grid.addLayout(col_r, stretch=1)
        ecl.addLayout(keys_grid)

        ver_row = QHBoxLayout()
        ver_row.setSpacing(8)
        self._wiz_verify_btn = QPushButton("Verify Keys & Discover Live Models")
        self._wiz_verify_btn.setFixedHeight(28)
        self._wiz_verify_btn.setFont(QFont(FONT_UI, 8, QFont.Weight.Bold))
        self._wiz_verify_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._wiz_verify_btn.setStyleSheet(
            f"QPushButton {{ background: {C.PRI_GHO}; color: {C.PRI}; border: 1px solid {C.PRI_DIM}; border-radius: 6px; padding: 0 12px; }}"
        )
        self._wiz_verify_btn.clicked.connect(self._start_wiz_verify_keys)
        ver_row.addWidget(self._wiz_verify_btn)

        self._wiz_verify_lbl = QLabel("Encrypted locally via Windows DPAPI")
        self._wiz_verify_lbl.setFont(QFont(FONT_MONO, 8))
        self._wiz_verify_lbl.setStyleSheet(f"color: {C.TEXT_DIM}; background: transparent; border: none;")
        ver_row.addWidget(self._wiz_verify_lbl, stretch=1)
        ecl.addLayout(ver_row)

        lay.addWidget(eng_card)
        lay.addStretch()
        return page

    def _build_step3_preferences(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)

        card, cl = self._card()
        cl.addWidget(self._field_label("Desktop Assistant Experience:"))

        cb_css = (
            f"QCheckBox {{ color: {C.TEXT}; spacing: 8px; background: transparent; padding: 4px 0px; }}"
            f"QCheckBox::indicator {{ width: 16px; height: 16px; border-radius: 4px; border: 1px solid {C.BORDER_B}; background: {C.PANEL2}; }}"
            f"QCheckBox::indicator:checked {{ background: {C.PRI}; border-color: {C.PRI}; }}"
        )

        self._chk_overlay = QCheckBox("Enable Bottom-Right 3D Hologram Sphere Overlay (when outside app)")
        self._chk_overlay.setFont(QFont(FONT_UI, 9))
        self._chk_overlay.setStyleSheet(cb_css)
        self._chk_overlay.setChecked(bool(get_setting("ambient_wave_overlay", True)))
        cl.addWidget(self._chk_overlay)

        self._chk_tray = QCheckBox("Keep Alive in System Tray + Global Quick Command Bar (Alt+Space)")
        self._chk_tray.setFont(QFont(FONT_UI, 9))
        self._chk_tray.setStyleSheet(cb_css)
        self._chk_tray.setChecked(bool(get_setting("minimize_to_tray", True)))
        cl.addWidget(self._chk_tray)

        self._chk_barge = QCheckBox("Allow Voice Barge-In (interrupt long spoken replies by speaking)")
        self._chk_barge.setFont(QFont(FONT_UI, 9))
        self._chk_barge.setStyleSheet(cb_css)
        self._chk_barge.setChecked(bool(get_setting("voice_barge_in", True)))
        cl.addWidget(self._chk_barge)

        note = QLabel(
            "Privacy Guarantee: Your .env API keys, chat history, tasks, and local RAG index stay 100% on your PC."
        )
        note.setFont(QFont(FONT_UI, 8))
        note.setWordWrap(True)
        note.setStyleSheet(
            f"color: {C.GREEN}; background: {C.DARK}; border: 1px solid {C.BORDER}; "
            f"border-radius: 8px; padding: 10px; margin-top: 6px;"
        )
        cl.addWidget(note)
        lay.addWidget(card)
        lay.addStretch()
        return page

    def _sync_nav(self):
        idx = self._pages.currentIndex()
        titles = (
            "Step 1 of 3 -- Personalize Your Assistant",
            "Step 2 of 3 -- Hardware Scan & AI Engine",
            "Step 3 of 3 -- Desktop Preferences & Privacy",
        )
        self._step_sub_lbl.setText(titles[idx])
        self._back_btn.setVisible(idx > 0)
        self._next_btn.setText("Finish & Save" if idx == 2 else "Next ->")

    def _go_prev(self):
        idx = self._pages.currentIndex()
        if idx > 0:
            self._pages.setCurrentIndex(idx - 1)
            self._sync_nav()
        if self._deferred_hw:
            threading.Thread(
                target=lambda: self._hw_ready_sig.emit(detect_hardware_profile()),
                daemon=True,
            ).start()

    def _go_next(self):
        idx = self._pages.currentIndex()
        if idx < 2:
            self._pages.setCurrentIndex(idx + 1)
            self._sync_nav()
        if self._deferred_hw:
            threading.Thread(
                target=lambda: self._hw_ready_sig.emit(detect_hardware_profile()),
                daemon=True,
            ).start()
            return
        self.save_configuration()
        self.accept()

    def _on_skip(self):
        set_setting("setup_completed", True)
        self.reject()

    def _start_wiz_install_ollama(self):
        from core.ollama_manager import install_ollama_windows

        self._wiz_install_oll_btn.setEnabled(False)
        self._wiz_pull_model_btn.setEnabled(False)
        self._wiz_oll_status_lbl.setText("Installing Ollama...")

        def _bg():
            ok, msg = install_ollama_windows(
                progress_callback=lambda st, pct: self._oll_sig.emit(f"{st} ({pct}%)", True, False)
            )
            self._oll_sig.emit(msg, False, ok)

        threading.Thread(target=_bg, daemon=True).start()

    def _start_wiz_pull_model(self, model_name: str):
        from core.ollama_manager import pull_ollama_model

        self._wiz_install_oll_btn.setEnabled(False)
        self._wiz_pull_model_btn.setEnabled(False)
        self._wiz_oll_status_lbl.setText(f"Downloading {model_name}...")

        def _bg():
            ok, msg = pull_ollama_model(
                model_name,
                progress_callback=lambda st, pct: self._oll_sig.emit(f"{st}: {pct}%", True, False),
            )
            self._oll_sig.emit(msg, False, ok)

        threading.Thread(target=_bg, daemon=True).start()

    def _on_hw_ready(self, hw: dict):
        try:
            self._hw = hw
            gpu_str = (
                f"{hw['gpu_name']} ({hw['vram_mb']} MB VRAM)"
                if hw.get("gpu_name")
                else "Integrated / No NVIDIA GPU detected"
            )
            oll_str = "Running" if hw.get("ollama_running") else ("Installed" if hw.get("ollama_installed") else "Not installed")
            self._hw_stats_lbl.setText(
                f"RAM: {hw.get('ram_gb', 0)} GB  |  GPU: {gpu_str}  |  Ollama: {oll_str}"
            )
            self._hw_rec_lbl.setText(hw.get("recommendation_text", ""))
            self._wiz_rec_tag = hw.get("recommended_model") or "qwen2.5:3b"
            self._wiz_pull_model_btn.setText(f"1-Click Download {self._wiz_rec_tag}")
            self._wiz_install_oll_btn.setVisible(not bool(hw.get("ollama_installed")))
            if not get_setting("llm_provider", ""):
                m_idx = self._mode_combo.findData(hw.get("recommended_mode", "auto"))
                if m_idx >= 0:
                    self._mode_combo.setCurrentIndex(m_idx)
        except RuntimeError:
            pass

    def _on_wiz_oll_progress(self, msg: str, busy: bool, ok: bool):
        try:
            self._wiz_oll_status_lbl.setText(msg)
            self._wiz_oll_status_lbl.setStyleSheet(
                f"color: {C.PRI if busy else (C.GREEN if ok else C.ACC2)}; background: transparent; border: none;"
            )
            if not busy:
                self._wiz_pull_model_btn.setEnabled(True)
                self._wiz_install_oll_btn.setVisible(not bool(find_ollama_exe()))
                self._wiz_install_oll_btn.setEnabled(True)
        except RuntimeError:
            pass

    def _start_wiz_verify_keys(self):
        from core.llm_router import get_router

        pairs = [
            ("groq", self._groq_inp.text().strip()),
            ("gemini", self._gemini_inp.text().strip()),
            ("xai", self._xai_inp.text().strip()),
            ("openrouter", self._openrouter_inp.text().strip()),
        ]
        filled = [(p, k) for p, k in pairs if k]
        if not filled:
            self._wiz_verify_lbl.setText("Enter at least one API key first.")
            self._wiz_verify_lbl.setStyleSheet(f"color: {C.ACC2}; background: transparent; border: none;")
            return

        self._wiz_verify_btn.setEnabled(False)
        self._wiz_verify_lbl.setText("Testing keys & fetching live models...")
        self._wiz_verify_lbl.setStyleSheet(f"color: {C.PRI}; background: transparent; border: none;")

        def _bg():
            router = get_router()
            ok_names = []
            fail_names = []
            for p, raw_k in filled:
                res = router.verify_and_ping_provider(p, raw_keys=raw_k, force_refresh=True, auto_select_best=True)
                if res.get("ok"):
                    ok_names.append(f"{p.upper()} ({res.get('ping_ms', 0)}ms, {res.get('resolved_model', '')})")
                else:
                    fail_names.append(f"{p.upper()}: {str(res.get('message', 'invalid'))[:45]}")
            summary = " | ".join(ok_names + fail_names)
            color = C.GREEN if ok_names and not fail_names else (C.ACC2 if ok_names else C.RED)
            self._verify_wiz_sig.emit(summary, color)

        threading.Thread(target=_bg, daemon=True).start()

    def _on_wiz_verify_done(self, summary: str, color: str):
        try:
            self._wiz_verify_btn.setEnabled(True)
            self._wiz_verify_lbl.setText(summary)
            self._wiz_verify_lbl.setStyleSheet(f"color: {color}; background: transparent; border: none;")
        except RuntimeError:
            pass

    def save_configuration(self):
        """Persist wizard selections into .env (DPAPI encrypted secrets) and app_settings cleanly."""
        user_name = self._name_inp.text().strip()
        gender_val = str(self._gender_combo.currentData() or "male")
        city = self._city_inp.text().strip() or "Dhaka"
        gh = self._github_inp.text().strip()
        site = self._site_inp.text().strip()
        lang_val = str(self._lang_combo.currentData() or "auto")
        mode_val = str(self._mode_combo.currentData() or "auto")
        groq_k = self._groq_inp.text().strip()
        gem_k = self._gemini_inp.text().strip()
        xai_k = self._xai_inp.text().strip()
        or_k = self._openrouter_inp.text().strip()

        update_env("USER_NAME", user_name)
        set_user_gender(gender_val)
        update_env("DEFAULT_CITY", city)
        update_env("MY_GITHUB", gh)
        update_env("MY_WEBSITE", site)
        update_env("GROQ_API_KEY", groq_k)
        update_env("GEMINI_API_KEY", gem_k)
        update_env("XAI_API_KEY", xai_k)
        update_env("OPENROUTER_API_KEY", or_k)

        update_settings({
            "stt_language": lang_val,
            "llm_provider": mode_val,
            "ambient_wave_overlay": bool(self._chk_overlay.isChecked()),
            "minimize_to_tray": bool(self._chk_tray.isChecked()),
            "voice_barge_in": bool(self._chk_barge.isChecked()),
            "setup_completed": True,
        })
        set_stt_language(lang_val)
        set_provider(mode_val, strict=(mode_val == "ollama"))
