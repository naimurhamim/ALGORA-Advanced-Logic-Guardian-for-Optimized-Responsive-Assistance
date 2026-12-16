# -*- coding: utf-8 -*-
"""
A.L.G.O.R.A 2.0 -- Reusable PC Hardware Analyzer & Existing Local LLM Linker Widget
Zero blocking I/O on construction: all CPU/RAM/GPU/Disk scans, existing LLM discovery,
and Ollama model installs run on daemon threads with live progress & cancel support.
(Zero Emojis)
"""

from __future__ import annotations

import os
import threading
import webbrowser
from typing import Any, Callable

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
)

from ui.icons import svg_icon
from ui.qt_theme import C, FONT_MONO, FONT_UI, INPUT_CSS

_COMBO_CSS = (
    f"QComboBox {{ background: {C.PANEL2}; color: {C.WHITE}; border: 1px solid {C.BORDER_B}; "
    f"border-radius: 6px; padding: 4px 10px; }}"
    f"QComboBox QAbstractItemView {{ background: {C.PANEL}; color: {C.WHITE}; "
    f"selection-background-color: {C.PRI_GHO}; }}"
)


class HardwareAdvisorPanel(QFrame):
    """Non-blocking Midnight-Navy hardware scanner, existing LLM linker, and model installer."""

    _scan_done_sig = pyqtSignal(dict)
    _install_prog_sig = pyqtSignal(str, int)
    _install_done_sig = pyqtSignal(bool, str)

    def __init__(
        self,
        parent=None,
        on_config_changed: Callable[[str], None] | None = None,
    ):
        super().__init__(parent)
        self._on_config_changed = on_config_changed
        self._hw: dict[str, Any] = {}
        self._extra_dirs: list[str] = []
        self._cancel_ev = threading.Event()
        self._busy = False
        self._scan_busy = False

        self._scan_done_sig.connect(self._on_scan_finished)
        self._install_prog_sig.connect(self._on_install_progress)
        self._install_done_sig.connect(self._on_install_finished)

        self.setStyleSheet("QFrame { background: transparent; border: none; }")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)

        # Row 1: Action Toolbar + Tier Badge
        top = QHBoxLayout()
        top.setSpacing(8)

        self._hw_analyze_btn = QPushButton(" Analyze My PC && Scan Local LLMs")
        self._hw_analyze_btn.setIcon(svg_icon("cpu", "#02111F", 13))
        self._hw_analyze_btn.setFixedHeight(31)
        self._hw_analyze_btn.setFont(QFont(FONT_UI, 8, QFont.Weight.Bold))
        self._hw_analyze_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._hw_analyze_btn.setStyleSheet(
            f"QPushButton {{ background: {C.PRI}; color: #02111F; border: none; border-radius: 7px; padding: 0 14px; }}"
            f"QPushButton:hover {{ background: #3DE2FF; }}"
        )
        self._hw_analyze_btn.clicked.connect(self.start_scan)
        top.addWidget(self._hw_analyze_btn)

        self._hw_browse_btn = QPushButton(" Browse Model Folder...")
        self._hw_browse_btn.setIcon(svg_icon("folder-open", C.PRI, 13))
        self._hw_browse_btn.setFixedHeight(31)
        self._hw_browse_btn.setFont(QFont(FONT_UI, 8, QFont.Weight.Bold))
        self._hw_browse_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._hw_browse_btn.setStyleSheet(
            f"QPushButton {{ background: {C.PANEL2}; color: {C.PRI}; border: 1px solid {C.BORDER_B}; border-radius: 7px; padding: 0 12px; }}"
            f"QPushButton:hover {{ border-color: {C.PRI}; background: {C.PRI_GHO}; }}"
        )
        self._hw_browse_btn.clicked.connect(self._browse_existing_folder)
        top.addWidget(self._hw_browse_btn)

        self._hw_tier_lbl = QLabel("Ready to scan CPU, RAM, GPU & existing LLMs")
        self._hw_tier_lbl.setFont(QFont(FONT_MONO, 8, QFont.Weight.Bold))
        self._hw_tier_lbl.setStyleSheet(
            f"color: {C.PRI}; background: rgba(10, 42, 74, 180); border: 1px solid rgba(56, 189, 248, 70); "
            f"border-radius: 6px; padding: 4px 10px;"
        )
        top.addWidget(self._hw_tier_lbl, stretch=1)
        lay.addLayout(top)

        # Row 2: Hardware summary
        self._hw_stats_lbl = QLabel(
            "Click 'Analyze My PC & Scan Local LLMs' to inspect your system hardware, free disk drives, and any Ollama / LM Studio / GGUF models already on your PC."
        )
        self._hw_stats_lbl.setFont(QFont(FONT_MONO, 8))
        self._hw_stats_lbl.setWordWrap(True)
        self._hw_stats_lbl.setStyleSheet(f"color: {C.TEXT_MED}; background: transparent;")
        lay.addWidget(self._hw_stats_lbl)

        self._hw_rec_lbl = QLabel("")
        self._hw_rec_lbl.setFont(QFont(FONT_UI, 8, QFont.Weight.DemiBold))
        self._hw_rec_lbl.setWordWrap(True)
        self._hw_rec_lbl.setStyleSheet(f"color: {C.GREEN}; background: transparent;")
        self._hw_rec_lbl.setVisible(False)
        lay.addWidget(self._hw_rec_lbl)

        # Row 3: Low-End PC Warning Banner + Opt-in Override
        self._hw_low_end_frame = QFrame()
        self._hw_low_end_frame.setStyleSheet(
            "QFrame { background: rgba(120, 42, 18, 120); border: 1px solid rgba(251, 146, 60, 145); border-radius: 9px; }"
        )
        le_lay = QVBoxLayout(self._hw_low_end_frame)
        le_lay.setContentsMargins(12, 9, 12, 9)
        le_lay.setSpacing(6)

        self._hw_low_end_lbl = QLabel("")
        self._hw_low_end_lbl.setFont(QFont(FONT_UI, 8))
        self._hw_low_end_lbl.setWordWrap(True)
        self._hw_low_end_lbl.setStyleSheet("color: #FED7AA; background: transparent; border: none;")
        le_lay.addWidget(self._hw_low_end_lbl)

        self._hw_low_end_override_chk = QCheckBox(
            "Advanced: Show ultra-light offline LLM option anyway (may feel slow on <= 8 GB RAM)"
        )
        self._hw_low_end_override_chk.setFont(QFont(FONT_UI, 8))
        self._hw_low_end_override_chk.setStyleSheet(
            f"QCheckBox {{ color: #FDE68A; spacing: 7px; background: transparent; }}"
            f"QCheckBox::indicator {{ width: 14px; height: 14px; border-radius: 3px; border: 1px solid #FDBA74; background: {C.PANEL2}; }}"
            f"QCheckBox::indicator:checked {{ background: {C.ACC2}; border-color: {C.ACC2}; }}"
        )
        self._hw_low_end_override_chk.toggled.connect(self._sync_install_controls_visibility)
        le_lay.addWidget(self._hw_low_end_override_chk)
        self._hw_low_end_frame.setVisible(False)
        lay.addWidget(self._hw_low_end_frame)

        # Row 4: Existing Local LLMs Auto-Scan & Auto-Link Box (0 GB copy)
        self._hw_existing_frame = QFrame()
        self._hw_existing_frame.setStyleSheet(
            "QFrame { background: rgba(10, 32, 58, 175); border: 1px solid rgba(56, 189, 248, 65); border-radius: 9px; }"
        )
        ex_lay = QVBoxLayout(self._hw_existing_frame)
        ex_lay.setContentsMargins(12, 9, 12, 9)
        ex_lay.setSpacing(6)

        self._hw_existing_hdr = QLabel("Existing Local LLMs Found on Your PC (0 GB Extra Disk Space)")
        self._hw_existing_hdr.setFont(QFont(FONT_UI, 8, QFont.Weight.Bold))
        self._hw_existing_hdr.setStyleSheet(f"color: {C.WHITE}; background: transparent; border: none;")
        ex_lay.addWidget(self._hw_existing_hdr)

        ex_row = QHBoxLayout()
        ex_row.setSpacing(8)
        self._hw_existing_combo = QComboBox()
        self._hw_existing_combo.setFixedHeight(30)
        self._hw_existing_combo.setFont(QFont(FONT_UI, 8))
        self._hw_existing_combo.setStyleSheet(_COMBO_CSS)
        ex_row.addWidget(self._hw_existing_combo, stretch=1)

        self._hw_link_existing_btn = QPushButton(" Link / Use Selected")
        self._hw_link_existing_btn.setIcon(svg_icon("link", "#02111F", 13))
        self._hw_link_existing_btn.setFixedHeight(30)
        self._hw_link_existing_btn.setFont(QFont(FONT_UI, 8, QFont.Weight.Bold))
        self._hw_link_existing_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._hw_link_existing_btn.setStyleSheet(
            f"QPushButton {{ background: {C.GREEN}; color: #02111F; border: none; border-radius: 6px; padding: 0 12px; }}"
        )
        self._hw_link_existing_btn.clicked.connect(self._link_selected_existing_llm)
        ex_row.addWidget(self._hw_link_existing_btn)
        ex_lay.addLayout(ex_row)
        self._hw_existing_frame.setVisible(False)
        lay.addWidget(self._hw_existing_frame)

        # Row 5: Recommended Model Installer + Storage Drive Picker
        self._hw_install_box = QFrame()
        self._hw_install_box.setStyleSheet(
            "QFrame { background: rgba(10, 28, 52, 165); border: 1px solid rgba(56, 189, 248, 55); border-radius: 9px; }"
        )
        in_lay = QVBoxLayout(self._hw_install_box)
        in_lay.setContentsMargins(12, 9, 12, 9)
        in_lay.setSpacing(7)

        in_row1 = QHBoxLayout()
        in_row1.setSpacing(8)
        m_lbl = QLabel("Recommended Model:")
        m_lbl.setFont(QFont(FONT_UI, 8, QFont.Weight.DemiBold))
        m_lbl.setStyleSheet(f"color: {C.TEXT_MED}; background: transparent; border: none;")
        in_row1.addWidget(m_lbl)

        self._hw_rec_combo = QComboBox()
        self._hw_rec_combo.setFixedHeight(30)
        self._hw_rec_combo.setFont(QFont(FONT_UI, 8))
        self._hw_rec_combo.setStyleSheet(_COMBO_CSS)
        in_row1.addWidget(self._hw_rec_combo, stretch=1)

        self._hw_install_model_btn = QPushButton(" 1-Click Install && Activate")
        self._hw_install_model_btn.setIcon(svg_icon("download", "#02111F", 13))
        self._hw_install_model_btn.setFixedHeight(30)
        self._hw_install_model_btn.setFont(QFont(FONT_UI, 8, QFont.Weight.Bold))
        self._hw_install_model_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._hw_install_model_btn.setStyleSheet(
            f"QPushButton {{ background: {C.ACC2}; color: #02111F; border: none; border-radius: 6px; padding: 0 12px; }}"
        )
        self._hw_install_model_btn.clicked.connect(self._start_install_selected)
        in_row1.addWidget(self._hw_install_model_btn)

        self._hw_cancel_btn = QPushButton("Cancel")
        self._hw_cancel_btn.setFixedHeight(30)
        self._hw_cancel_btn.setFont(QFont(FONT_UI, 8, QFont.Weight.Bold))
        self._hw_cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._hw_cancel_btn.setStyleSheet(
            f"QPushButton {{ background: {C.PANEL2}; color: {C.RED}; border: 1px solid {C.RED}; border-radius: 6px; padding: 0 10px; }}"
        )
        self._hw_cancel_btn.setVisible(False)
        self._hw_cancel_btn.clicked.connect(self._request_cancel)
        in_row1.addWidget(self._hw_cancel_btn)
        in_lay.addLayout(in_row1)

        in_row2 = QHBoxLayout()
        in_row2.setSpacing(8)
        s_lbl = QLabel("Model Folder:")
        s_lbl.setFont(QFont(FONT_UI, 8, QFont.Weight.DemiBold))
        s_lbl.setStyleSheet(f"color: {C.TEXT_MED}; background: transparent; border: none;")
        in_row2.addWidget(s_lbl)

        self._hw_storage_inp = QLineEdit("")
        self._hw_storage_inp.setPlaceholderText("Default Ollama storage (or choose D:\\AlgoraModels)")
        self._hw_storage_inp.setFixedHeight(28)
        self._hw_storage_inp.setFont(QFont(FONT_MONO, 8))
        self._hw_storage_inp.setStyleSheet(INPUT_CSS)
        in_row2.addWidget(self._hw_storage_inp, stretch=1)

        self._hw_pick_storage_btn = QPushButton("Pick Drive...")
        self._hw_pick_storage_btn.setFixedHeight(28)
        self._hw_pick_storage_btn.setFont(QFont(FONT_UI, 8))
        self._hw_pick_storage_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._hw_pick_storage_btn.setStyleSheet(
            f"QPushButton {{ background: {C.PANEL2}; color: {C.TEXT}; border: 1px solid {C.BORDER_B}; border-radius: 6px; padding: 0 10px; }}"
        )
        self._hw_pick_storage_btn.clicked.connect(self._pick_storage_folder)
        in_row2.addWidget(self._hw_pick_storage_btn)

        self._hw_use_alt_btn = QPushButton("Use Free Drive")
        self._hw_use_alt_btn.setFixedHeight(28)
        self._hw_use_alt_btn.setFont(QFont(FONT_UI, 8, QFont.Weight.Bold))
        self._hw_use_alt_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._hw_use_alt_btn.setStyleSheet(
            f"QPushButton {{ background: {C.PRI_GHO}; color: {C.PRI}; border: 1px solid {C.PRI_DIM}; border-radius: 6px; padding: 0 10px; }}"
        )
        self._hw_use_alt_btn.setVisible(False)
        self._hw_use_alt_btn.clicked.connect(self._apply_suggested_alt_drive)
        in_row2.addWidget(self._hw_use_alt_btn)
        in_lay.addLayout(in_row2)

        self._hw_progress_bar = QProgressBar()
        self._hw_progress_bar.setRange(0, 100)
        self._hw_progress_bar.setValue(0)
        self._hw_progress_bar.setFixedHeight(10)
        self._hw_progress_bar.setTextVisible(False)
        self._hw_progress_bar.setStyleSheet(
            f"QProgressBar {{ background: {C.DARK}; border: 1px solid {C.BORDER}; border-radius: 5px; }}"
            f"QProgressBar::chunk {{ background: {C.PRI}; border-radius: 4px; }}"
        )
        self._hw_progress_bar.setVisible(False)
        in_lay.addWidget(self._hw_progress_bar)

        self._populate_default_options()
        lay.addWidget(self._hw_install_box)

        # Row 6: Status + Manual Fallback Link
        st_row = QHBoxLayout()
        st_row.setSpacing(8)
        self._hw_status_lbl = QLabel("")
        self._hw_status_lbl.setFont(QFont(FONT_MONO, 8))
        self._hw_status_lbl.setWordWrap(True)
        self._hw_status_lbl.setStyleSheet(f"color: {C.TEXT_DIM}; background: transparent;")
        st_row.addWidget(self._hw_status_lbl, stretch=1)

        self._hw_manual_btn = QPushButton("Open Manual Ollama Download")
        self._hw_manual_btn.setFixedHeight(26)
        self._hw_manual_btn.setFont(QFont(FONT_UI, 8))
        self._hw_manual_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._hw_manual_btn.setStyleSheet(
            f"QPushButton {{ background: transparent; color: {C.PRI}; border: 1px solid {C.PRI_DIM}; border-radius: 5px; padding: 0 10px; }}"
        )
        self._hw_manual_btn.setVisible(False)
        self._hw_manual_btn.clicked.connect(lambda: webbrowser.open("https://ollama.com/download"))
        st_row.addWidget(self._hw_manual_btn)
        lay.addLayout(st_row)

    def _populate_default_options(self):
        self._hw_rec_combo.clear()
        for name, label, sz in (
            ("qwen3:4b-instruct-2507-q4_K_M", "qwen3:4b-instruct-2507-q4_K_M (~2.5 GB, 4GB+ GPU)", 2.5),
            ("qwen2.5:3b", "qwen2.5:3b (~1.9 GB, Balanced CPU/RAM)", 1.9),
            ("qwen2.5:1.5b", "qwen2.5:1.5b (~1.0 GB, Ultra-Light)", 1.0),
        ):
            self._hw_rec_combo.addItem(label, {"name": name, "size_gb": sz})

    def start_scan(self):
        """Scan CPU, RAM, GPU, Disk Drives, and Existing Local LLMs on a daemon thread."""
        if self._scan_busy or self._busy:
            return
        self._scan_busy = True
        self._hw_analyze_btn.setEnabled(False)
        self._hw_tier_lbl.setText("Scanning hardware & existing models...")
        self._hw_status_lbl.setText("Inspecting CPU, RAM, GPUs, drives, Ollama, LM Studio & GGUF caches...")
        self._hw_status_lbl.setStyleSheet(f"color: {C.PRI}; background: transparent;")
        extra = list(self._extra_dirs)
        pref_dir = self._hw_storage_inp.text().strip() or None

        def _bg():
            from core.hardware_advisor import analyze_system_hardware

            res = analyze_system_hardware(extra_dirs=extra, probe_servers=True, preferred_models_dir=pref_dir)
            self._scan_done_sig.emit(res)

        threading.Thread(target=_bg, daemon=True).start()

    def _on_scan_finished(self, hw: dict):
        try:
            self._scan_busy = False
            self._hw_analyze_btn.setEnabled(True)
            self.apply_profile(hw)
        except RuntimeError:
            pass

    def apply_profile(self, hw: dict[str, Any]):
        """Populate UI widgets from an `analyze_system_hardware` dictionary without blocking."""
        self._hw = dict(hw or {})
        tier_lbl = str(hw.get("tier_label") or "PC Scan Complete")
        is_low = bool(hw.get("is_low_end", False))
        self._hw_tier_lbl.setText(tier_lbl)
        self._hw_tier_lbl.setStyleSheet(
            f"color: {'#FDBA74' if is_low else C.GREEN}; "
            f"background: rgba(10, 42, 74, 180); border: 1px solid {'rgba(251, 146, 60, 120)' if is_low else 'rgba(34, 229, 139, 95)'}; "
            f"border-radius: 6px; padding: 4px 10px;"
        )

        gpu_str = (
            f"{hw['gpu_name']} ({hw.get('vram_mb', 0)} MB VRAM{'' if hw.get('gpu_dedicated') else ', Integrated'})"
            if hw.get("gpu_name")
            else "No dedicated GPU"
        )
        oll_str = "Running" if hw.get("ollama_running") else ("Installed" if hw.get("ollama_installed") else "Not installed")
        self._hw_stats_lbl.setText(
            f"CPU: {hw.get('cpu_name', 'Processor')} ({hw.get('cpu_cores', 0)} threads)  |  "
            f"RAM: {hw.get('ram_gb', 0)} GB ({hw.get('ram_available_gb', 0)} GB free)  |  "
            f"GPU: {gpu_str}  |  Disk Free: {hw.get('disk_free_gb', 0)} GB  |  Ollama: {oll_str}"
        )

        rec_text = str(hw.get("recommendation_text") or "")
        self._hw_rec_lbl.setText(rec_text)
        self._hw_rec_lbl.setStyleSheet(f"color: {C.ACC2 if is_low else C.GREEN}; background: transparent;")
        self._hw_rec_lbl.setVisible(bool(rec_text))

        warn = str(hw.get("low_end_warning") or "")
        self._hw_low_end_lbl.setText(warn)
        self._hw_low_end_frame.setVisible(bool(is_low and warn))

        # Populate storage field
        models_dir = str(hw.get("models_dir") or "")
        if models_dir and not self._hw_storage_inp.text().strip():
            self._hw_storage_inp.setText(models_dir)
        alt_dir = str(hw.get("suggested_alt_dir") or "")
        self._hw_use_alt_btn.setVisible(bool(alt_dir))
        if alt_dir:
            self._hw_use_alt_btn.setText(f"Switch to {os.path.splitdrive(alt_dir)[0]}\\AlgoraModels")
            self._hw_use_alt_btn.setToolTip(f"Switch model storage folder to {alt_dir} for extra free disk space.")

        # Populate recommended model list
        rec_list = list(hw.get("recommended_models") or [])
        self._hw_rec_combo.clear()
        for item in rec_list:
            badge = f"[{item['badge']}] " if item.get("badge") else ""
            txt = f"{badge}{item['name']} (~{item['size_gb']} GB -- {item.get('speed', 'Local')})"
            self._hw_rec_combo.addItem(txt, dict(item))
        if self._hw_rec_combo.count() == 0:
            self._populate_default_options()

        # Populate existing Local LLMs list
        existing = list(hw.get("existing_llms") or [])
        self._hw_existing_combo.clear()
        for ex in existing:
            sz = ex.get("size_gb", 0)
            fit = ex.get("fit_status", "Ready")
            src = ex.get("source_label", ex.get("source", "Local"))
            lbl = f"{ex['name']}  |  {src}  |  ~{sz} GB  |  {fit}"
            self._hw_existing_combo.addItem(lbl, dict(ex))
        self._hw_existing_hdr.setText(
            f"Found {len(existing)} Existing Local LLM(s) on Your PC (0 GB Extra Disk Space)"
        )
        self._hw_existing_frame.setVisible(len(existing) > 0)

        self._sync_install_controls_visibility()
        self._hw_status_lbl.setText(
            f"Scan complete: {len(existing)} existing local model(s) found."
            if existing
            else "Scan complete: choose a recommended model below or enter a free Cloud API key in Brain."
        )
        self._hw_status_lbl.setStyleSheet(f"color: {C.GREEN if existing else C.TEXT_MED}; background: transparent;")

    def _sync_install_controls_visibility(self):
        is_low = bool(self._hw.get("is_low_end", False))
        show_box = (not is_low) or self._hw_low_end_override_chk.isChecked()
        self._hw_install_box.setVisible(show_box)

    def _browse_existing_folder(self):
        chosen = QFileDialog.getExistingDirectory(self, "Select Existing Models Folder (Ollama or GGUF)")
        if not chosen:
            return
        if chosen not in self._extra_dirs:
            self._extra_dirs.append(chosen)
        self.start_scan()

    def _pick_storage_folder(self):
        chosen = QFileDialog.getExistingDirectory(self, "Choose Folder to Store Downloaded Ollama Models")
        if not chosen:
            return
        from core.hardware_advisor import set_ollama_storage_dir

        ok, msg = set_ollama_storage_dir(chosen)
        self._hw_storage_inp.setText(chosen)
        self._hw_status_lbl.setText(msg)
        self._hw_status_lbl.setStyleSheet(f"color: {C.GREEN if ok else C.RED}; background: transparent;")
        if ok and callable(self._on_config_changed):
            self._on_config_changed(msg)

    def _apply_suggested_alt_drive(self):
        alt = str(self._hw.get("suggested_alt_dir") or "").strip()
        if not alt:
            return
        from core.hardware_advisor import set_ollama_storage_dir

        ok, msg = set_ollama_storage_dir(alt)
        if ok:
            self._hw_storage_inp.setText(alt)
            self._hw_use_alt_btn.setVisible(False)
        self._hw_status_lbl.setText(msg)
        self._hw_status_lbl.setStyleSheet(f"color: {C.GREEN if ok else C.RED}; background: transparent;")

    def _link_selected_existing_llm(self):
        data = self._hw_existing_combo.currentData()
        if not isinstance(data, dict):
            return
        from core.hardware_advisor import (
            link_existing_gguf_file,
            link_existing_ollama_model,
            link_local_openai_server,
        )

        src = str(data.get("source") or "")
        name = str(data.get("name") or "")
        path_or_dir = str(data.get("path_or_dir") or "")
        base_url = str(data.get("base_url") or "")

        if src == "ollama":
            ok, msg = link_existing_ollama_model(name, models_dir=path_or_dir or None)
        elif src in ("lm_studio", "jan_server"):
            ok, msg = link_local_openai_server(base_url, name, label=str(data.get("source_label") or src))
        elif src == "gguf":
            ok, msg = link_existing_gguf_file(path_or_dir, mode="link")
        else:
            ok, msg = False, "Unsupported model source."

        self._hw_status_lbl.setText(msg)
        self._hw_status_lbl.setStyleSheet(f"color: {C.GREEN if ok else C.RED}; background: transparent;")
        if ok and callable(self._on_config_changed):
            self._on_config_changed(msg)

    def _start_install_selected(self):
        if self._busy:
            return
        data = self._hw_rec_combo.currentData()
        if not isinstance(data, dict) or not data.get("name"):
            return

        model_name = str(data["name"])
        size_gb = float(data.get("size_gb") or 2.5)
        storage_dir = self._hw_storage_inp.text().strip() or None

        self._busy = True
        self._cancel_ev.clear()
        self._hw_install_model_btn.setEnabled(False)
        self._hw_analyze_btn.setEnabled(False)
        self._hw_cancel_btn.setVisible(True)
        self._hw_manual_btn.setVisible(False)
        self._hw_progress_bar.setValue(2)
        self._hw_progress_bar.setVisible(True)
        self._hw_status_lbl.setText(f"Preparing to install {model_name} (~{size_gb:.1f} GB)...")
        self._hw_status_lbl.setStyleSheet(f"color: {C.PRI}; background: transparent;")

        def _bg():
            from core.hardware_advisor import install_and_activate_ollama_model

            ok, msg = install_and_activate_ollama_model(
                model_name=model_name,
                estimated_size_gb=size_gb,
                models_dir=storage_dir,
                progress_callback=lambda st, pct: self._install_prog_sig.emit(st, pct),
                should_cancel=self._cancel_ev.is_set,
            )
            self._install_done_sig.emit(ok, msg)

        threading.Thread(target=_bg, daemon=True).start()

    def _request_cancel(self):
        self._cancel_ev.set()
        self._hw_status_lbl.setText("Cancelling download...")
        self._hw_status_lbl.setStyleSheet(f"color: {C.ACC2}; background: transparent;")

    def _on_install_progress(self, status: str, pct: int):
        try:
            self._hw_progress_bar.setValue(max(0, min(100, int(pct))))
            self._hw_status_lbl.setText(f"{status} ({pct}%)")
        except RuntimeError:
            pass

    def _on_install_finished(self, ok: bool, msg: str):
        try:
            self._busy = False
            self._hw_install_model_btn.setEnabled(True)
            self._hw_analyze_btn.setEnabled(True)
            self._hw_cancel_btn.setVisible(False)
            self._hw_progress_bar.setVisible(False)
            self._hw_manual_btn.setVisible(not ok)
            self._hw_status_lbl.setText(msg)
            self._hw_status_lbl.setStyleSheet(f"color: {C.GREEN if ok else C.ACC2}; background: transparent;")
            if ok and callable(self._on_config_changed):
                self._on_config_changed(msg)
        except RuntimeError:
            pass
