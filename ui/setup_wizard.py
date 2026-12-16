# -*- coding: utf-8 -*-
"""
A.L.G.O.R.A 2.0 -- Hardware-Aware First-Run & Settings Setup Wizard (Zero Emojis)
Detects CPU, RAM, NVIDIA/AMD/Intel GPU VRAM, fixed Disk Drives, Ollama availability,
and existing local LLMs (Ollama/LM Studio/GGUF) to recommend and configure AI cleanly.
"""

from __future__ import annotations

import os
import subprocess
import threading
import webbrowser
from typing import Any

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from config import DATA_DIR
from core.app_settings import get_setting, get_user_gender, set_setting, set_user_gender, update_settings
from core.env_manager import ENV_FILE, get_env, update_env
from core.hardware_advisor import (
    analyze_system_hardware,
    classify_hardware_and_recommend,
    install_and_activate_ollama_model,
    link_existing_gguf_file,
    link_existing_ollama_model,
    link_local_openai_server,
    query_cpu_info,
    query_disk_drives,
    query_nvidia_gpu as _advisor_query_nvidia_gpu,
    query_ram_info,
    set_ollama_storage_dir,
)
from core.llm import set_provider
from core.ollama_manager import find_ollama_exe, is_ollama_running
from ui.icons import mark_pixmap, svg_icon
from ui.qt_theme import C, FONT_MONO, FONT_UI, INPUT_CSS, SCROLLBAR_CSS
from voice.stt import set_stt_language


def _query_nvidia_gpu() -> tuple[str | None, int]:
    """Query primary NVIDIA GPU name and VRAM in MB via nvidia-smi if present."""
    return _advisor_query_nvidia_gpu()


def _quick_initial_hardware_profile() -> dict[str, Any]:
    """Instant (~1ms) initial hardware profile so Setup Wizard opens with zero lag."""
    cpu = query_cpu_info()
    ram = query_ram_info()
    disk = query_disk_drives()
    ollama_installed = bool(find_ollama_exe())
    prof = classify_hardware_and_recommend(
        ram_gb=ram["total_gb"],
        ram_available_gb=ram["available_gb"],
        cpu_name=cpu["name"],
        cpu_cores=cpu["logical_cores"],
        ollama_installed=ollama_installed,
        disk_free_gb=disk["target_free_gb"],
        disk_drives=disk["drives"],
        models_dir=disk["target_dir"],
        suggested_alt_dir=disk["suggested_alt_dir"],
    )
    prof["recommendation_text"] = "Scanning GPU, drives & existing local LLMs in background..."
    prof["existing_llms"] = []
    return prof


def detect_hardware_profile(extra_dirs: list[str] | None = None) -> dict[str, Any]:
    """Inspect CPU, RAM, NVIDIA/AMD/Intel GPUs, Disks, Ollama, and existing local LLMs."""
    return analyze_system_hardware(
        nvidia_query_fn=_query_nvidia_gpu,
        find_ollama_fn=find_ollama_exe,
        is_ollama_running_fn=is_ollama_running,
        extra_dirs=extra_dirs,
        probe_servers=True,
    )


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
        padding: 5px 10px;
    }}
    QComboBox QAbstractItemView {{
        background: {C.PANEL};
        color: {C.WHITE};
        selection-background-color: {C.PRI_GHO};
    }}
"""


class SetupWizardDialog(QDialog):
    """Clean 3-step Midnight-Navy onboarding & reconfiguration wizard."""

    _oll_sig = pyqtSignal(str, bool, bool, int)  # (status_text, still_busy, success, pct)
    _verify_wiz_sig = pyqtSignal(str, str)        # (status_text, color)
    _hw_ready_sig = pyqtSignal(dict)              # (full hardware profile from background thread)

    def __init__(self, parent=None, hw_profile: dict[str, Any] | None = None):
        super().__init__(parent)
        self.setWindowTitle("A.L.G.O.R.A 2.0 -- Setup Wizard")
        self.setMinimumSize(680, 580)
        self.resize(700, 610)
        self.setStyleSheet(f"QDialog {{ background: {C.BG}; color: {C.TEXT}; }}")
        self._deferred_hw = hw_profile is None
        self._hw = dict(hw_profile) if hw_profile is not None else _quick_initial_hardware_profile()
        self._extra_dirs: list[str] = []
        self._oll_busy = False
        self._oll_cancel_ev = threading.Event()
        self._activated_ollama_model = ""

        self._oll_sig.connect(self._on_wiz_oll_progress)
        self._verify_wiz_sig.connect(self._on_wiz_verify_done)
        self._hw_ready_sig.connect(self._on_hw_ready)

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 16, 20, 16)
        root.setSpacing(12)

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
        self._apply_hw_to_step2(self._hw)
        if self._deferred_hw:
            self._spawn_hw_scan()

    def _spawn_hw_scan(self):
        extra = list(self._extra_dirs)
        threading.Thread(
            target=lambda: self._hw_ready_sig.emit(detect_hardware_profile(extra_dirs=extra)),
            daemon=True,
        ).start()

    def _card(self) -> tuple[QFrame, QVBoxLayout]:
        card = QFrame()
        card.setStyleSheet(
            f"QFrame {{ background: {C.PANEL}; border: 1px solid {C.BORDER}; border-radius: 10px; }}"
        )
        lay = QVBoxLayout(card)
        lay.setContentsMargins(14, 11, 14, 11)
        lay.setSpacing(7)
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
        self._name_inp.setFixedHeight(32)
        self._name_inp.setFont(QFont(FONT_UI, 9))
        self._name_inp.setStyleSheet(INPUT_CSS)
        cl.addWidget(self._name_inp)

        cl.addWidget(self._field_label("Gender / Addressing Style:"))
        self._gender_combo = QComboBox()
        self._gender_combo.setFixedHeight(32)
        self._gender_combo.setFont(QFont(FONT_UI, 9))
        self._gender_combo.setStyleSheet(_COMBO_CSS)
        self._gender_combo.addItem("Male (Sir / স্যার)", "male")
        self._gender_combo.addItem("Female (Madam / ম্যাডাম)", "female")
        g_idx = self._gender_combo.findData(get_user_gender())
        self._gender_combo.setCurrentIndex(max(0, g_idx))
        cl.addWidget(self._gender_combo)

        cl.addWidget(self._field_label("Default City (for live Weather & Daily Briefing):"))
        self._city_inp = QLineEdit(get_env("DEFAULT_CITY", "Dhaka") or "Dhaka")
        self._city_inp.setFixedHeight(32)
        self._city_inp.setFont(QFont(FONT_UI, 9))
        self._city_inp.setStyleSheet(INPUT_CSS)
        cl.addWidget(self._city_inp)

        cl.addWidget(self._field_label("Voice & Reply Language:"))
        self._lang_combo = QComboBox()
        self._lang_combo.setFixedHeight(32)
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
        self._github_inp.setFixedHeight(32)
        self._github_inp.setFont(QFont(FONT_UI, 9))
        self._github_inp.setStyleSheet(INPUT_CSS)
        cl.addWidget(self._github_inp)

        cl.addWidget(self._field_label("Your Portfolio / Website URL (optional):"))
        self._site_inp = QLineEdit(get_env("MY_WEBSITE", ""))
        self._site_inp.setPlaceholderText("https://your-site.example.com")
        self._site_inp.setFixedHeight(32)
        self._site_inp.setFont(QFont(FONT_UI, 9))
        self._site_inp.setStyleSheet(INPUT_CSS)
        cl.addWidget(self._site_inp)

        lay.addWidget(card)
        lay.addStretch()
        return page

    def _build_step2_engine(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet(f"QScrollArea {{ background: transparent; border: none; }} {SCROLLBAR_CSS}")

        inner = QWidget()
        inner.setStyleSheet("background: transparent;")
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(0, 0, 6, 4)
        lay.setSpacing(10)

        # Card 1: Smart Hardware Scan + Low-End Warning + Existing LLMs + 1-Click Install
        hw_card, hcl = self._card()
        hw_head = QHBoxLayout()
        hw_head.setSpacing(8)
        ico = QLabel()
        ico.setPixmap(svg_icon("cpu", C.PRI, 16).pixmap(16, 16))
        ico.setStyleSheet("background: transparent; border: none;")
        hw_head.addWidget(ico)
        hw_t = QLabel("Live PC Hardware & Existing LLM Analyzer")
        hw_t.setFont(QFont(FONT_UI, 9, QFont.Weight.Bold))
        hw_t.setStyleSheet(f"color: {C.WHITE}; background: transparent; border: none;")
        hw_head.addWidget(hw_t)
        hw_head.addStretch()

        self._wiz_tier_lbl = QLabel("Scanning...")
        self._wiz_tier_lbl.setFont(QFont(FONT_MONO, 7, QFont.Weight.Bold))
        self._wiz_tier_lbl.setStyleSheet(
            f"color: {C.PRI}; background: {C.PANEL2}; border: 1px solid {C.BORDER_B}; border-radius: 5px; padding: 2px 8px;"
        )
        hw_head.addWidget(self._wiz_tier_lbl)

        self._wiz_rescan_btn = QPushButton("Re-Scan")
        self._wiz_rescan_btn.setFixedHeight(24)
        self._wiz_rescan_btn.setFont(QFont(FONT_UI, 7, QFont.Weight.Bold))
        self._wiz_rescan_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._wiz_rescan_btn.setStyleSheet(
            f"QPushButton {{ background: {C.PANEL2}; color: {C.PRI}; border: 1px solid {C.BORDER_B}; border-radius: 5px; padding: 0 9px; }}"
        )
        self._wiz_rescan_btn.clicked.connect(self._spawn_hw_scan)
        hw_head.addWidget(self._wiz_rescan_btn)
        hcl.addLayout(hw_head)

        self._hw_stats_lbl = QLabel("")
        self._hw_stats_lbl.setFont(QFont(FONT_MONO, 8))
        self._hw_stats_lbl.setWordWrap(True)
        self._hw_stats_lbl.setStyleSheet(f"color: {C.TEXT}; background: transparent; border: none;")
        hcl.addWidget(self._hw_stats_lbl)

        self._hw_rec_lbl = QLabel("")
        self._hw_rec_lbl.setFont(QFont(FONT_UI, 8, QFont.Weight.DemiBold))
        self._hw_rec_lbl.setWordWrap(True)
        self._hw_rec_lbl.setStyleSheet(f"color: {C.GREEN}; background: transparent; border: none;")
        hcl.addWidget(self._hw_rec_lbl)

        # Low-End Warning Banner
        self._wiz_low_end_frame = QFrame()
        self._wiz_low_end_frame.setStyleSheet(
            "QFrame { background: rgba(120, 42, 18, 125); border: 1px solid rgba(251, 146, 60, 145); border-radius: 8px; }"
        )
        le_l = QVBoxLayout(self._wiz_low_end_frame)
        le_l.setContentsMargins(10, 8, 10, 8)
        le_l.setSpacing(4)
        self._wiz_low_end_lbl = QLabel("")
        self._wiz_low_end_lbl.setFont(QFont(FONT_UI, 8))
        self._wiz_low_end_lbl.setWordWrap(True)
        self._wiz_low_end_lbl.setStyleSheet("color: #FED7AA; background: transparent; border: none;")
        le_l.addWidget(self._wiz_low_end_lbl)

        self._wiz_low_end_override_chk = QCheckBox(
            "Advanced: Show ultra-light offline LLM download anyway (may feel slow on <= 8 GB RAM)"
        )
        self._wiz_low_end_override_chk.setFont(QFont(FONT_UI, 7))
        self._wiz_low_end_override_chk.setStyleSheet(
            f"QCheckBox {{ color: #FDE68A; spacing: 6px; background: transparent; }}"
            f"QCheckBox::indicator {{ width: 13px; height: 13px; border-radius: 3px; border: 1px solid #FDBA74; background: {C.PANEL2}; }}"
            f"QCheckBox::indicator:checked {{ background: {C.ACC2}; border-color: {C.ACC2}; }}"
        )
        self._wiz_low_end_override_chk.toggled.connect(self._sync_wiz_local_visibility)
        le_l.addWidget(self._wiz_low_end_override_chk)
        self._wiz_low_end_frame.setVisible(False)
        hcl.addWidget(self._wiz_low_end_frame)

        # Existing LLMs Auto-Scan / Merge row
        self._wiz_existing_frame = QFrame()
        self._wiz_existing_frame.setStyleSheet(
            "QFrame { background: rgba(8, 30, 54, 185); border: 1px solid rgba(56, 189, 248, 70); border-radius: 8px; }"
        )
        ex_l = QVBoxLayout(self._wiz_existing_frame)
        ex_l.setContentsMargins(10, 7, 10, 7)
        ex_l.setSpacing(5)
        self._wiz_existing_hdr = QLabel("Existing Local LLMs Found on Your PC (0 GB Extra Disk Space)")
        self._wiz_existing_hdr.setFont(QFont(FONT_UI, 8, QFont.Weight.Bold))
        self._wiz_existing_hdr.setStyleSheet(f"color: {C.WHITE}; background: transparent; border: none;")
        ex_l.addWidget(self._wiz_existing_hdr)

        ex_row = QHBoxLayout()
        ex_row.setSpacing(6)
        self._wiz_existing_combo = QComboBox()
        self._wiz_existing_combo.setFixedHeight(28)
        self._wiz_existing_combo.setFont(QFont(FONT_UI, 8))
        self._wiz_existing_combo.setStyleSheet(_COMBO_CSS)
        ex_row.addWidget(self._wiz_existing_combo, stretch=1)

        self._wiz_link_existing_btn = QPushButton("Use / Link Existing")
        self._wiz_link_existing_btn.setFixedHeight(28)
        self._wiz_link_existing_btn.setFont(QFont(FONT_UI, 8, QFont.Weight.Bold))
        self._wiz_link_existing_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._wiz_link_existing_btn.setStyleSheet(
            f"QPushButton {{ background: {C.GREEN}; color: #02111F; border: none; border-radius: 6px; padding: 0 10px; }}"
        )
        self._wiz_link_existing_btn.clicked.connect(self._link_selected_existing)
        ex_row.addWidget(self._wiz_link_existing_btn)

        self._wiz_browse_btn = QPushButton("Browse...")
        self._wiz_browse_btn.setFixedHeight(28)
        self._wiz_browse_btn.setFont(QFont(FONT_UI, 8))
        self._wiz_browse_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._wiz_browse_btn.setStyleSheet(
            f"QPushButton {{ background: {C.PANEL2}; color: {C.PRI}; border: 1px solid {C.BORDER_B}; border-radius: 6px; padding: 0 9px; }}"
        )
        self._wiz_browse_btn.clicked.connect(self._browse_existing_dir)
        ex_row.addWidget(self._wiz_browse_btn)
        ex_l.addLayout(ex_row)
        self._wiz_existing_frame.setVisible(False)
        hcl.addWidget(self._wiz_existing_frame)

        # Model Selection + Unified 1-Click Install Row
        self._wiz_local_install_wrap = QWidget()
        self._wiz_local_install_wrap.setStyleSheet("background: transparent;")
        wl = QVBoxLayout(self._wiz_local_install_wrap)
        wl.setContentsMargins(0, 0, 0, 0)
        wl.setSpacing(6)

        mod_row = QHBoxLayout()
        mod_row.setSpacing(6)
        self._wiz_model_combo = QComboBox()
        self._wiz_model_combo.setFixedHeight(29)
        self._wiz_model_combo.setFont(QFont(FONT_UI, 8))
        self._wiz_model_combo.setStyleSheet(_COMBO_CSS)
        self._wiz_model_combo.currentIndexChanged.connect(self._sync_pull_btn_label)
        mod_row.addWidget(self._wiz_model_combo, stretch=1)

        self._wiz_install_oll_btn = QPushButton("1-Click Install Ollama")
        self._wiz_install_oll_btn.setFixedHeight(29)
        self._wiz_install_oll_btn.setFont(QFont(FONT_UI, 8, QFont.Weight.Bold))
        self._wiz_install_oll_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._wiz_install_oll_btn.setStyleSheet(
            f"QPushButton {{ background: {C.PANEL2}; color: {C.PRI}; border: 1px solid {C.PRI_DIM}; border-radius: 6px; padding: 0 10px; }}"
        )
        self._wiz_install_oll_btn.clicked.connect(self._start_wiz_install_ollama)
        mod_row.addWidget(self._wiz_install_oll_btn)

        self._wiz_rec_tag = self._hw.get("recommended_model") or "qwen2.5:3b"
        self._wiz_pull_model_btn = QPushButton(f"1-Click Install {self._wiz_rec_tag}")
        self._wiz_pull_model_btn.setFixedHeight(29)
        self._wiz_pull_model_btn.setFont(QFont(FONT_UI, 8, QFont.Weight.Bold))
        self._wiz_pull_model_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._wiz_pull_model_btn.setStyleSheet(
            f"QPushButton {{ background: {C.ACC2}; color: #02111F; border: none; border-radius: 6px; padding: 0 11px; }}"
        )
        self._wiz_pull_model_btn.clicked.connect(self._start_wiz_unified_install)
        mod_row.addWidget(self._wiz_pull_model_btn)

        self._wiz_cancel_btn = QPushButton("Cancel")
        self._wiz_cancel_btn.setFixedHeight(29)
        self._wiz_cancel_btn.setFont(QFont(FONT_UI, 8, QFont.Weight.Bold))
        self._wiz_cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._wiz_cancel_btn.setStyleSheet(
            f"QPushButton {{ background: {C.PANEL2}; color: {C.RED}; border: 1px solid {C.RED}; border-radius: 6px; padding: 0 9px; }}"
        )
        self._wiz_cancel_btn.setVisible(False)
        self._wiz_cancel_btn.clicked.connect(self._cancel_wiz_install)
        mod_row.addWidget(self._wiz_cancel_btn)
        wl.addLayout(mod_row)

        # Storage folder picker row
        st_dir_row = QHBoxLayout()
        st_dir_row.setSpacing(6)
        st_lbl = QLabel("Storage:")
        st_lbl.setFont(QFont(FONT_UI, 8, QFont.Weight.DemiBold))
        st_lbl.setStyleSheet(f"color: {C.TEXT_MED}; background: transparent; border: none;")
        st_dir_row.addWidget(st_lbl)

        self._wiz_storage_inp = QLineEdit("")
        self._wiz_storage_inp.setPlaceholderText("Default Ollama storage (or choose another drive)")
        self._wiz_storage_inp.setFixedHeight(26)
        self._wiz_storage_inp.setFont(QFont(FONT_MONO, 7))
        self._wiz_storage_inp.setStyleSheet(INPUT_CSS)
        st_dir_row.addWidget(self._wiz_storage_inp, stretch=1)

        self._wiz_pick_storage_btn = QPushButton("Pick Drive...")
        self._wiz_pick_storage_btn.setFixedHeight(26)
        self._wiz_pick_storage_btn.setFont(QFont(FONT_UI, 7))
        self._wiz_pick_storage_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._wiz_pick_storage_btn.setStyleSheet(
            f"QPushButton {{ background: {C.PANEL2}; color: {C.TEXT}; border: 1px solid {C.BORDER_B}; border-radius: 5px; padding: 0 9px; }}"
        )
        self._wiz_pick_storage_btn.clicked.connect(self._pick_wiz_storage_dir)
        st_dir_row.addWidget(self._wiz_pick_storage_btn)
        wl.addLayout(st_dir_row)

        self._wiz_progress_bar = QProgressBar()
        self._wiz_progress_bar.setRange(0, 100)
        self._wiz_progress_bar.setValue(0)
        self._wiz_progress_bar.setFixedHeight(9)
        self._wiz_progress_bar.setTextVisible(False)
        self._wiz_progress_bar.setStyleSheet(
            f"QProgressBar {{ background: {C.DARK}; border: 1px solid {C.BORDER}; border-radius: 4px; }}"
            f"QProgressBar::chunk {{ background: {C.PRI}; border-radius: 4px; }}"
        )
        self._wiz_progress_bar.setVisible(False)
        wl.addWidget(self._wiz_progress_bar)
        hcl.addWidget(self._wiz_local_install_wrap)

        status_row = QHBoxLayout()
        status_row.setSpacing(8)
        self._wiz_oll_status_lbl = QLabel("")
        self._wiz_oll_status_lbl.setFont(QFont(FONT_MONO, 8))
        self._wiz_oll_status_lbl.setWordWrap(True)
        self._wiz_oll_status_lbl.setStyleSheet(f"color: {C.PRI}; background: transparent; border: none;")
        status_row.addWidget(self._wiz_oll_status_lbl, stretch=1)

        self._wiz_manual_btn = QPushButton("Manual Download Page")
        self._wiz_manual_btn.setFixedHeight(24)
        self._wiz_manual_btn.setFont(QFont(FONT_UI, 7))
        self._wiz_manual_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._wiz_manual_btn.setStyleSheet(
            f"QPushButton {{ background: transparent; color: {C.PRI}; border: 1px solid {C.PRI_DIM}; border-radius: 5px; padding: 0 8px; }}"
        )
        self._wiz_manual_btn.setVisible(False)
        self._wiz_manual_btn.clicked.connect(lambda: webbrowser.open("https://ollama.com/download"))
        status_row.addWidget(self._wiz_manual_btn)
        hcl.addLayout(status_row)
        lay.addWidget(hw_card)

        # Card 2: Routing Mode + Cloud Keys
        eng_card, ecl = self._card()
        ecl.addWidget(self._field_label("AI Routing Mode:"))
        self._mode_combo = QComboBox()
        self._mode_combo.setFixedHeight(31)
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
        col_l.setSpacing(5)
        col_l.addWidget(self._field_label("Groq (console.groq.com):"))
        self._groq_inp = QLineEdit(get_env("GROQ_API_KEY", ""))
        self._groq_inp.setEchoMode(QLineEdit.EchoMode.Password)
        self._groq_inp.setPlaceholderText("gsk_... (comma for backups)")
        self._groq_inp.setFixedHeight(29)
        self._groq_inp.setFont(QFont(FONT_UI, 8))
        self._groq_inp.setStyleSheet(INPUT_CSS)
        col_l.addWidget(self._groq_inp)

        col_l.addWidget(self._field_label("xAI Grok (console.x.ai):"))
        self._xai_inp = QLineEdit(get_env("XAI_API_KEY", ""))
        self._xai_inp.setEchoMode(QLineEdit.EchoMode.Password)
        self._xai_inp.setPlaceholderText("xai-... (optional)")
        self._xai_inp.setFixedHeight(29)
        self._xai_inp.setFont(QFont(FONT_UI, 8))
        self._xai_inp.setStyleSheet(INPUT_CSS)
        col_l.addWidget(self._xai_inp)

        col_r = QVBoxLayout()
        col_r.setSpacing(5)
        col_r.addWidget(self._field_label("Gemini (aistudio.google.com):"))
        self._gemini_inp = QLineEdit(get_env("GEMINI_API_KEY", ""))
        self._gemini_inp.setEchoMode(QLineEdit.EchoMode.Password)
        self._gemini_inp.setPlaceholderText("AQ.... or AIza... (comma for backups)")
        self._gemini_inp.setFixedHeight(29)
        self._gemini_inp.setFont(QFont(FONT_UI, 8))
        self._gemini_inp.setStyleSheet(INPUT_CSS)
        col_r.addWidget(self._gemini_inp)

        col_r.addWidget(self._field_label("OpenRouter (openrouter.ai/keys):"))
        self._openrouter_inp = QLineEdit(get_env("OPENROUTER_API_KEY", ""))
        self._openrouter_inp.setEchoMode(QLineEdit.EchoMode.Password)
        self._openrouter_inp.setPlaceholderText("sk-or-v1-... (free models ready)")
        self._openrouter_inp.setFixedHeight(29)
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
        scroll.setWidget(inner)
        return scroll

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

    def _apply_hw_to_step2(self, hw: dict[str, Any]):
        """Synchronize Step 2 labels, low-end banner, existing LLMs, and model picker safely."""
        is_low = bool(hw.get("is_low_end", False))
        tier_txt = str(hw.get("tier_label") or ("Low-End PC" if is_low else "Hardware Ready"))
        self._wiz_tier_lbl.setText(tier_txt)
        self._wiz_tier_lbl.setStyleSheet(
            f"color: {'#FDBA74' if is_low else C.GREEN}; background: {C.PANEL2}; "
            f"border: 1px solid {'rgba(251, 146, 60, 120)' if is_low else C.BORDER_B}; "
            f"border-radius: 5px; padding: 2px 8px;"
        )

        gpu_str = (
            f"{hw['gpu_name']} ({hw.get('vram_mb', 0)} MB VRAM)"
            if hw.get("gpu_name")
            else "Integrated / No Dedicated GPU"
        )
        oll_str = (
            "Running"
            if hw.get("ollama_running")
            else ("Installed" if hw.get("ollama_installed") else "Not installed")
        )
        cpu_part = f"CPU: {hw.get('cpu_name', 'Processor')}  |  " if hw.get("cpu_name") else ""
        disk_part = f"  |  Disk Free: {hw.get('disk_free_gb')} GB" if "disk_free_gb" in hw else ""
        self._hw_stats_lbl.setText(
            f"{cpu_part}RAM: {hw.get('ram_gb', 0)} GB  |  GPU: {gpu_str}{disk_part}  |  Ollama: {oll_str}"
        )
        self._hw_rec_lbl.setText(str(hw.get("recommendation_text") or ""))
        self._hw_rec_lbl.setStyleSheet(
            f"color: {C.ACC2 if is_low else C.GREEN}; background: transparent; border: none;"
        )

        warn = str(hw.get("low_end_warning") or "")
        self._wiz_low_end_lbl.setText(warn)
        self._wiz_low_end_frame.setVisible(bool(is_low and warn))

        # Recommended models dropdown (gracefully handles partial test dicts)
        rec_models = list(hw.get("recommended_models") or [])
        fallback_tag = str(hw.get("recommended_model") or "qwen2.5:3b")
        if not rec_models:
            rec_models = [{"name": fallback_tag, "size_gb": 1.9 if "3b" in fallback_tag else 2.5, "badge": "Recommended", "speed": "Local"}]
        self._wiz_model_combo.blockSignals(True)
        self._wiz_model_combo.clear()
        for item in rec_models:
            badge = f"[{item['badge']}] " if item.get("badge") else ""
            sz = item.get("size_gb", 2.0)
            self._wiz_model_combo.addItem(f"{badge}{item['name']} (~{sz} GB)", dict(item))
        self._wiz_model_combo.blockSignals(False)
        self._sync_pull_btn_label()

        # Existing LLMs dropdown
        existing = list(hw.get("existing_llms") or [])
        self._wiz_existing_combo.clear()
        for ex in existing:
            self._wiz_existing_combo.addItem(
                f"{ex['name']} | {ex.get('source_label', ex.get('source', 'Local'))} | ~{ex.get('size_gb', 0)} GB | {ex.get('fit_status', 'Ready')}",
                dict(ex),
            )
        self._wiz_existing_hdr.setText(
            f"Found {len(existing)} Existing Local LLM(s) on Your PC (0 GB Extra Disk Space)"
        )
        self._wiz_existing_frame.setVisible(len(existing) > 0)

        models_dir = str(hw.get("models_dir") or "")
        if models_dir and not self._wiz_storage_inp.text().strip():
            self._wiz_storage_inp.setText(models_dir)

        self._wiz_install_oll_btn.setVisible(not bool(hw.get("ollama_installed")))
        self._sync_wiz_local_visibility()

    def _sync_wiz_local_visibility(self):
        is_low = bool(self._hw.get("is_low_end", False))
        show_local = (not is_low) or self._wiz_low_end_override_chk.isChecked()
        self._wiz_local_install_wrap.setVisible(show_local)

    def _sync_pull_btn_label(self):
        data = self._wiz_model_combo.currentData()
        if isinstance(data, dict) and data.get("name"):
            self._wiz_rec_tag = str(data["name"])
        else:
            self._wiz_rec_tag = self._hw.get("recommended_model") or "qwen2.5:3b"
        self._wiz_pull_model_btn.setText(f"1-Click Install {self._wiz_rec_tag}")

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

    def _go_next(self):
        idx = self._pages.currentIndex()
        if idx < 2:
            self._pages.setCurrentIndex(idx + 1)
            self._sync_nav()
            return
        self.save_configuration()
        self.accept()

    def _on_skip(self):
        set_setting("setup_completed", True)
        self.reject()

    def _browse_existing_dir(self):
        chosen = QFileDialog.getExistingDirectory(self, "Select Existing Models Folder (Ollama or GGUF)")
        if chosen and chosen not in self._extra_dirs:
            self._extra_dirs.append(chosen)
            self._spawn_hw_scan()

    def _pick_wiz_storage_dir(self):
        chosen = QFileDialog.getExistingDirectory(self, "Choose Folder to Store Downloaded Ollama Models")
        if not chosen:
            return
        ok, msg = set_ollama_storage_dir(chosen)
        self._wiz_storage_inp.setText(chosen)
        self._wiz_oll_status_lbl.setText(msg)
        self._wiz_oll_status_lbl.setStyleSheet(f"color: {C.GREEN if ok else C.RED}; background: transparent; border: none;")

    def _link_selected_existing(self):
        data = self._wiz_existing_combo.currentData()
        if not isinstance(data, dict):
            return
        src = str(data.get("source") or "")
        name = str(data.get("name") or "")
        p_dir = str(data.get("path_or_dir") or "")
        b_url = str(data.get("base_url") or "")
        if src == "ollama":
            ok, msg = link_existing_ollama_model(name, models_dir=p_dir or None)
            if ok:
                self._activated_ollama_model = name
        elif src in ("lm_studio", "jan_server"):
            ok, msg = link_local_openai_server(b_url, name, label=str(data.get("source_label") or src))
        elif src == "gguf":
            ok, msg = link_existing_gguf_file(p_dir, mode="link")
        else:
            ok, msg = False, "Unsupported model source."
        self._wiz_oll_status_lbl.setText(msg)
        self._wiz_oll_status_lbl.setStyleSheet(f"color: {C.GREEN if ok else C.RED}; background: transparent; border: none;")

    def _start_wiz_install_ollama(self):
        from core.ollama_manager import install_ollama_windows

        self._oll_busy = True
        self._wiz_install_oll_btn.setEnabled(False)
        self._wiz_pull_model_btn.setEnabled(False)
        self._wiz_manual_btn.setVisible(False)
        self._wiz_progress_bar.setValue(5)
        self._wiz_progress_bar.setVisible(True)
        self._wiz_oll_status_lbl.setText("Installing Ollama...")

        def _bg():
            ok, msg = install_ollama_windows(
                progress_callback=lambda st, pct: self._oll_sig.emit(f"{st} ({pct}%)", True, False, pct)
            )
            self._oll_sig.emit(msg, False, ok, 100 if ok else 0)

        threading.Thread(target=_bg, daemon=True).start()

    def _start_wiz_unified_install(self):
        if self._oll_busy:
            return
        data = self._wiz_model_combo.currentData()
        if isinstance(data, dict) and data.get("name"):
            model_name = str(data["name"])
            size_gb = float(data.get("size_gb") or 2.5)
        else:
            model_name = self._wiz_rec_tag or "qwen2.5:3b"
            size_gb = 1.9

        storage_dir = self._wiz_storage_inp.text().strip() or None
        self._oll_busy = True
        self._oll_cancel_ev.clear()
        self._wiz_install_oll_btn.setEnabled(False)
        self._wiz_pull_model_btn.setEnabled(False)
        self._wiz_cancel_btn.setVisible(True)
        self._wiz_manual_btn.setVisible(False)
        self._wiz_progress_bar.setValue(2)
        self._wiz_progress_bar.setVisible(True)
        self._wiz_oll_status_lbl.setText(f"Preparing {model_name} (~{size_gb:.1f} GB)...")

        def _bg():
            ok, msg = install_and_activate_ollama_model(
                model_name=model_name,
                estimated_size_gb=size_gb,
                models_dir=storage_dir,
                progress_callback=lambda st, pct: self._oll_sig.emit(f"{st} ({pct}%)", True, False, pct),
                should_cancel=self._oll_cancel_ev.is_set,
            )
            if ok:
                self._activated_ollama_model = model_name
            self._oll_sig.emit(msg, False, ok, 100 if ok else 0)

        threading.Thread(target=_bg, daemon=True).start()

    def _start_wiz_pull_model(self, model_name: str):
        """Backwards-compatible helper keeping direct pull calls working."""
        self._wiz_rec_tag = model_name
        idx = -1
        for i in range(self._wiz_model_combo.count()):
            d = self._wiz_model_combo.itemData(i)
            if isinstance(d, dict) and d.get("name") == model_name:
                idx = i
                break
        if idx >= 0:
            self._wiz_model_combo.setCurrentIndex(idx)
        self._start_wiz_unified_install()

    def _cancel_wiz_install(self):
        self._oll_cancel_ev.set()
        self._wiz_oll_status_lbl.setText("Cancelling installation...")

    def _on_hw_ready(self, hw: dict):
        try:
            self._hw = dict(hw or {})
            self._apply_hw_to_step2(self._hw)
            if not get_setting("llm_provider", ""):
                m_idx = self._mode_combo.findData(self._hw.get("recommended_mode", "auto"))
                if m_idx >= 0:
                    self._mode_combo.setCurrentIndex(m_idx)
        except RuntimeError:
            pass

    def _on_wiz_oll_progress(self, msg: str, busy: bool, ok: bool, pct: int):
        try:
            self._wiz_oll_status_lbl.setText(msg)
            self._wiz_oll_status_lbl.setStyleSheet(
                f"color: {C.PRI if busy else (C.GREEN if ok else C.ACC2)}; background: transparent; border: none;"
            )
            if busy:
                self._wiz_progress_bar.setValue(max(0, min(100, int(pct))))
            else:
                self._oll_busy = False
                self._wiz_progress_bar.setVisible(False)
                self._wiz_cancel_btn.setVisible(False)
                self._wiz_manual_btn.setVisible(not ok)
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

        if self._activated_ollama_model:
            update_env("OLLAMA_MODEL", self._activated_ollama_model)
        storage_dir = self._wiz_storage_inp.text().strip()
        if storage_dir:
            update_env("OLLAMA_MODELS", storage_dir)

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
