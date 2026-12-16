# -*- coding: utf-8 -*-
"""
A.L.G.O.R.A 2.0 -- Clean Glassmorphism General Settings View Mixin (Zero Emojis)
Profile, Voice Engine Catalog, Desktop Overlay Preferences & Diagnostics.
(All LLM & API Key controls live in the dedicated AI Brain page.)
"""

from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ui.guidebook_dialog import format_help_tip, make_guidebook_btn, make_help_badge
from ui.icons import svg_icon, svg_pixmap
from ui.qt_theme import C, FONT_MONO, FONT_UI, INPUT_CSS, SCROLLBAR_CSS

_SET_GLASS_CSS = """
    QFrame#SettingsGlassCard {
        background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
            stop:0 rgba(13, 31, 62, 224), stop:1 rgba(6, 17, 37, 236));
        border: 1px solid rgba(56, 189, 248, 62);
        border-top: 1px solid rgba(125, 211, 252, 92);
        border-radius: 14px;
    }
"""


def _settings_glass_card(
    title: str,
    subtitle: str,
    icon_name: str,
    help_tip: str = "",
    guide_cb=None,
    guide_topic: str = "",
    guide_tip: str = "",
) -> tuple[QFrame, QVBoxLayout]:
    card = QFrame()
    card.setObjectName("SettingsGlassCard")
    card.setStyleSheet(_SET_GLASS_CSS)
    outer = QVBoxLayout(card)
    outer.setContentsMargins(16, 14, 16, 14)
    outer.setSpacing(10)

    hdr = QHBoxLayout()
    hdr.setSpacing(10)
    ico_wrap = QFrame()
    ico_wrap.setFixedSize(32, 32)
    ico_wrap.setStyleSheet(
        "QFrame { background: rgba(0, 212, 255, 26); border: 1px solid rgba(0, 212, 255, 85); border-radius: 8px; }"
    )
    iw = QVBoxLayout(ico_wrap)
    iw.setContentsMargins(0, 0, 0, 0)
    ico = QLabel()
    ico.setPixmap(svg_pixmap(icon_name, C.PRI, 16))
    ico.setAlignment(Qt.AlignmentFlag.AlignCenter)
    ico.setStyleSheet("background: transparent; border: none;")
    iw.addWidget(ico)
    hdr.addWidget(ico_wrap)

    tcol = QVBoxLayout()
    tcol.setSpacing(2)

    title_row = QHBoxLayout()
    title_row.setContentsMargins(0, 0, 0, 0)
    title_row.setSpacing(6)
    tl = QLabel(title)
    tl.setFont(QFont(FONT_UI, 10, QFont.Weight.Bold))
    tl.setStyleSheet(f"color: {C.WHITE}; background: transparent; border: none;")
    title_row.addWidget(tl)
    if help_tip:
        title_row.addWidget(make_help_badge(help_tip, title=title, size=17))
    title_row.addStretch()
    tcol.addLayout(title_row)

    sl = QLabel(subtitle)
    sl.setFont(QFont(FONT_UI, 8))
    sl.setWordWrap(True)
    sl.setStyleSheet(f"color: {C.TEXT_MED}; background: transparent; border: none;")
    tcol.addWidget(sl)
    hdr.addLayout(tcol, stretch=1)

    if callable(guide_cb) and guide_topic:
        hdr.addWidget(make_guidebook_btn(guide_topic, guide_cb, tip=guide_tip, compact=True))

    outer.addLayout(hdr)

    body = QVBoxLayout()
    body.setSpacing(8)
    outer.addLayout(body)
    return card, body


class SettingsViewMixin:
    """Clean, fast General Settings page (Profile, Voice Catalog, Desktop Preferences, Wizard)."""

    def _build_settings_view(self) -> QWidget:
        container = QWidget()
        container.setStyleSheet(f"background: {C.BG};")
        cl = QVBoxLayout(container)
        cl.setContentsMargins(16, 12, 16, 12)
        cl.setSpacing(8)
        cl.addWidget(self._build_settings_tab())
        return container

    def _build_settings_tab(self) -> QWidget:
        from core.app_settings import get_setting, get_user_gender, set_setting, set_user_gender
        from core.env_manager import get_env, update_env
        from voice.tts import get_bangla_voice, get_english_voice, load_voice_catalog

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet(f"QScrollArea {{ background: transparent; border: none; }} {SCROLLBAR_CSS}")

        tab = QWidget()
        tab.setStyleSheet("background: transparent;")
        lay = QVBoxLayout(tab)
        lay.setContentsMargins(2, 2, 10, 12)
        lay.setSpacing(14)

        # 1. Shortcut Glass Card -> AI Brain
        brain_card, brain_body = _settings_glass_card(
            "AI Brain & API Keys Moved to 'Brain' Menu",
            "Manage Auto-Detect API keys, provider cards, live ping tests, and Local Offline GPU (Ollama) inside the Brain tab.",
            "brain",
            help_tip=(
                "All Cloud API keys, model selectors, Local GPU (Ollama), and Neural RL controls live inside the Brain page. "
                "What to do: Click Open AI Brain & API Keys -> on the right to add keys or configure local models."
            ),
            guide_cb=self._open_guidebook,
            guide_topic="api_and_gpu",
            guide_tip="Open API Keys & Local GPU (Ollama) setup guide.",
        )
        b_row = QHBoxLayout()
        b_row.setSpacing(10)
        self._settings_brain_summary_lbl = QLabel("")
        self._settings_brain_summary_lbl.setFont(QFont(FONT_MONO, 8, QFont.Weight.Bold))
        self._settings_brain_summary_lbl.setWordWrap(True)
        self._settings_brain_summary_lbl.setStyleSheet(f"color: {C.PRI}; background: transparent;")
        b_row.addWidget(self._settings_brain_summary_lbl, stretch=1)

        self._open_brain_btn = QPushButton(" Open AI Brain && API Keys ->")
        self._open_brain_btn.setIcon(svg_icon("brain", "#02111F", 14))
        self._open_brain_btn.setFixedHeight(32)
        self._open_brain_btn.setFont(QFont(FONT_UI, 8, QFont.Weight.Bold))
        self._open_brain_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._open_brain_btn.setStyleSheet(
            f"QPushButton {{ background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {C.PRI}, stop:1 {C.GREEN}); "
            f"color: #02111F; border: none; border-radius: 7px; padding: 0 14px; }}"
        )
        self._open_brain_btn.clicked.connect(
            lambda: self._switch_page(getattr(self, "_brain_page_idx", 6))
        )
        b_row.addWidget(self._open_brain_btn)
        brain_body.addLayout(b_row)
        lay.addWidget(brain_card)

        # 1b. Smart PC Hardware Analyzer & Existing Local LLM Linker Card (0ms init, async scan)
        from ui.hardware_advisor_widget import HardwareAdvisorPanel

        hw_card, hw_body = _settings_glass_card(
            "PC Hardware Analyzer && Smart Local LLM Installer",
            "Scans CPU, RAM, GPU VRAM, free drives, and existing Ollama/LM Studio/GGUF models on your PC — installs or links the best local AI cleanly.",
            "cpu",
            help_tip=(
                "Checks whether your PC runs local LLMs smoothly or needs a lightweight Cloud API first, "
                "auto-detects models already downloaded on your computer (0 GB duplicate space), and lets you "
                "install or switch storage drives in one click. What to do: Click Analyze My PC & Scan Local LLMs."
            ),
            guide_cb=self._open_guidebook,
            guide_topic="api_and_gpu",
            guide_tip="Open Hardware Analyzer & Local GPU setup guide.",
        )

        def _on_hw_cfg_changed(msg: str):
            self.add_message("system", f"[OK] {msg}")
            self._refresh_settings_tab()

        self._hw_panel = HardwareAdvisorPanel(on_config_changed=_on_hw_cfg_changed)
        hw_body.addWidget(self._hw_panel)
        lay.addWidget(hw_card)

        # 2. User Profile & Addressing Style
        prof_card, prof_body = _settings_glass_card(
            "User Profile & Addressing Style",
            "Personalize how A.L.G.O.R.A greets you, addresses you, and checks local weather.",
            "sliders",
            help_tip=(
                "Stores your display name, default weather city, and whether A.L.G.O.R.A addresses you as Sir or Madam. "
                "What to do: Enter your Name & City, click Save Profile, and select your preferred addressing mode."
            ),
        )

        p_form = QHBoxLayout()
        p_form.setSpacing(8)
        n_lbl = QLabel("Name:")
        n_lbl.setFont(QFont(FONT_UI, 8, QFont.Weight.DemiBold))
        n_lbl.setStyleSheet(f"color: {C.TEXT_MED}; background: transparent;")
        p_form.addWidget(n_lbl)

        self._set_name_inp = QLineEdit(get_env("USER_NAME", ""))
        self._set_name_inp.setPlaceholderText("Your nickname")
        self._set_name_inp.setFixedHeight(28)
        self._set_name_inp.setFont(QFont(FONT_UI, 8))
        self._set_name_inp.setStyleSheet(INPUT_CSS)
        p_form.addWidget(self._set_name_inp, stretch=1)

        c_lbl = QLabel("City:")
        c_lbl.setFont(QFont(FONT_UI, 8, QFont.Weight.DemiBold))
        c_lbl.setStyleSheet(f"color: {C.TEXT_MED}; background: transparent;")
        p_form.addWidget(c_lbl)

        self._set_city_inp = QLineEdit(get_env("DEFAULT_CITY", "Dhaka") or "Dhaka")
        self._set_city_inp.setPlaceholderText("Default city (e.g. Dhaka)")
        self._set_city_inp.setFixedHeight(28)
        self._set_city_inp.setFont(QFont(FONT_UI, 8))
        self._set_city_inp.setStyleSheet(INPUT_CSS)
        p_form.addWidget(self._set_city_inp, stretch=1)

        save_prof_btn = QPushButton("Save Profile")
        save_prof_btn.setFixedHeight(28)
        save_prof_btn.setFont(QFont(FONT_UI, 8, QFont.Weight.Bold))
        save_prof_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        save_prof_btn.setStyleSheet(
            f"QPushButton {{ background: {C.PRI_GHO}; color: {C.PRI}; border: 1px solid {C.PRI_DIM}; border-radius: 6px; padding: 0 12px; }}"
        )

        def _save_profile():
            update_env("USER_NAME", self._set_name_inp.text().strip())
            city = self._set_city_inp.text().strip() or "Dhaka"
            update_env("DEFAULT_CITY", city)
            self._prof_status_lbl.setText(f"[OK] Profile saved (City: {city}).")
            self._prof_status_lbl.setVisible(True)
            self.add_message("system", f"[OK] Profile updated (City: {city}).")

        save_prof_btn.clicked.connect(_save_profile)
        p_form.addWidget(save_prof_btn)
        prof_body.addLayout(p_form)

        self._prof_status_lbl = QLabel("")
        self._prof_status_lbl.setFont(QFont(FONT_MONO, 7))
        self._prof_status_lbl.setStyleSheet(f"color: {C.GREEN}; background: transparent;")
        self._prof_status_lbl.setVisible(False)
        prof_body.addWidget(self._prof_status_lbl)

        addr_row = QHBoxLayout()
        addr_row.setSpacing(8)
        addr_lbl = QLabel("Address As:")
        addr_lbl.setFont(QFont(FONT_UI, 8, QFont.Weight.DemiBold))
        addr_lbl.setStyleSheet(f"color: {C.TEXT_MED}; background: transparent;")
        addr_row.addWidget(addr_lbl)

        self._gender_male_btn = QPushButton("Sir (Male)")
        self._gender_female_btn = QPushButton("Madam (Female)")
        for gb, gkey in ((self._gender_male_btn, "male"), (self._gender_female_btn, "female")):
            gb.setFixedHeight(27)
            gb.setCursor(Qt.CursorShape.PointingHandCursor)

            def _pick_gender(_c=False, gk=gkey):
                from core.app_settings import get_honorific
                set_user_gender(gk)
                self.add_message("system", f"[OK] Addressing mode set to {get_honorific('en')}.")
                self._sync_settings_state()

            gb.clicked.connect(_pick_gender)
            addr_row.addWidget(gb)

        addr_row.addStretch()
        prof_body.addLayout(addr_row)
        lay.addWidget(prof_card)

        # 3. Voice Engine Catalog (All 302+ Edge Neural voices)
        catalog = load_voice_catalog()
        en_v = get_english_voice()
        bn_v = get_bangla_voice()
        voice_card, voice_body = _settings_glass_card(
            f"Voice Engine Catalog ({len(catalog)} Neural Voices)",
            "Pick your English and Bangla speech voices or preview any voice instantly.",
            "volume-2",
            help_tip=(
                "Assigns independent Edge Neural speech voices for English and Bangla replies so bilingual conversations never switch voice gender unexpectedly. "
                "What to do: Click a quick preset button, or filter the full list below and click Use EN / Use BN (use Play to preview)."
            ),
            guide_cb=self._open_guidebook,
            guide_topic="voice_mic",
            guide_tip="Open Voice Engine & Microphone setup guide.",
        )

        act_row = QHBoxLayout()
        act_row.setSpacing(8)
        self._voice_en_lbl = QLabel(f"English: {en_v}")
        self._voice_bn_lbl = QLabel(f"Bangla: {bn_v}")
        for tag_kind, lbl_w, col in (("en", self._voice_en_lbl, C.PRI), ("bn", self._voice_bn_lbl, C.GREEN)):
            pill = QFrame()
            pill.setStyleSheet("background: rgba(10, 42, 74, 190); border: 1px solid rgba(56, 189, 248, 70); border-radius: 7px;")
            pr = QHBoxLayout(pill)
            pr.setContentsMargins(9, 5, 7, 5)
            pr.setSpacing(6)
            lbl_w.setFont(QFont(FONT_MONO, 8, QFont.Weight.Bold))
            lbl_w.setStyleSheet(f"color: {col}; background: transparent; border: none;")
            pr.addWidget(lbl_w)
            pb = QPushButton()
            pb.setIcon(svg_icon("play", col, 12))
            pb.setFixedSize(22, 22)
            pb.setToolTip(f"Preview active {tag_kind.upper()} voice")
            pb.setCursor(Qt.CursorShape.PointingHandCursor)
            pb.setStyleSheet(f"QPushButton {{ background: {C.PANEL2}; border: 1px solid {C.BORDER}; border-radius: 4px; }}")
            pb.clicked.connect(
                lambda _c=False, tk=tag_kind: self._preview_voice(get_english_voice() if tk == "en" else get_bangla_voice())
            )
            pr.addWidget(pb)
            act_row.addWidget(pill, stretch=1)
        voice_body.addLayout(act_row)

        fav_grid = QGridLayout()
        fav_grid.setSpacing(6)
        favs = [
            ("Ana (US)", "en-US-AnaNeural", "en"),
            ("Jenny (US)", "en-US-JennyNeural", "en"),
            ("Aria (US)", "en-US-AriaNeural", "en"),
            ("Roger (US)", "en-US-RogerNeural", "en"),
            ("Sonia (UK)", "en-GB-SoniaNeural", "en"),
            ("Tanishaa (IN)", "bn-IN-TanishaaNeural", "bn"),
            ("Pradeep (BD)", "bn-BD-PradeepNeural", "bn"),
            ("Bashkar (IN)", "bn-IN-BashkarNeural", "bn"),
            ("Nabanita (BD)", "bn-BD-NabanitaNeural", "bn"),
            ("Neerja (IN)", "en-IN-NeerjaNeural", "en"),
        ]
        self._fav_voice_btns: list[tuple[QPushButton, str]] = []
        for idx_f, (flbl, fvid, ftgt) in enumerate(favs):
            fb = QPushButton(flbl)
            fb.setFixedHeight(26)
            fb.setToolTip(f"Set {ftgt.upper()} voice -> {fvid}")
            fb.setCursor(Qt.CursorShape.PointingHandCursor)
            fb.clicked.connect(
                lambda _c=False, v=fvid, t=ftgt: (self._apply_picked_voice(v, target=t), self._sync_settings_state())
            )
            fav_grid.addWidget(fb, idx_f // 5, idx_f % 5)
            self._fav_voice_btns.append((fb, fvid))
        voice_body.addLayout(fav_grid)

        cfg_v_row = QHBoxLayout()
        cfg_v_row.setSpacing(6)
        cfg_filter = QComboBox()
        cfg_filter.setFixedSize(92, 28)
        cfg_filter.setFont(QFont(FONT_UI, 8))
        cfg_filter.setStyleSheet(f"QComboBox {{ background: {C.PANEL2}; color: {C.TEXT}; border: 1px solid {C.BORDER}; border-radius: 5px; padding: 0 6px; }}")
        for flabel, fkey in [("All", "all"), ("English", "en"), ("Bangla", "bn"), ("Female", "female"), ("Male", "male")]:
            cfg_filter.addItem(flabel, fkey)
        cfg_v_row.addWidget(cfg_filter)

        cfg_search = QLineEdit()
        cfg_search.setPlaceholderText("Filter all 302 neural voices...")
        cfg_search.setFixedHeight(28)
        cfg_search.setFont(QFont(FONT_UI, 8))
        cfg_search.setStyleSheet(INPUT_CSS)
        cfg_v_row.addWidget(cfg_search, stretch=1)

        cfg_combo = QComboBox()
        cfg_combo.setFixedHeight(28)
        cfg_combo.setFont(QFont(FONT_UI, 8))
        cfg_combo.setStyleSheet(f"QComboBox {{ background: {C.PANEL2}; color: {C.WHITE}; border: 1px solid {C.BORDER_B}; border-radius: 5px; padding: 0 8px; }}")
        cfg_v_row.addWidget(cfg_combo, stretch=2)

        def _refill_cfg():
            self._fill_voice_combo(cfg_combo, cfg_filter.currentData() or "all", cfg_search.text(), get_english_voice())

        cfg_filter.currentIndexChanged.connect(_refill_cfg)
        cfg_search.textChanged.connect(_refill_cfg)
        _refill_cfg()

        for btxt, btgt, bcol in [("Use EN", "en", C.PRI), ("Use BN", "bn", C.GREEN)]:
            ub = QPushButton(btxt)
            ub.setFixedSize(56, 28)
            ub.setFont(QFont(FONT_UI, 7, QFont.Weight.Bold))
            ub.setCursor(Qt.CursorShape.PointingHandCursor)
            ub.setStyleSheet(f"QPushButton {{ background: {C.PRI_GHO}; color: {bcol}; border: 1px solid {C.BORDER_B}; border-radius: 5px; }}")
            ub.clicked.connect(
                lambda _c=False, t=btgt: (self._apply_picked_voice(cfg_combo.currentData(), target=t), self._sync_settings_state())
            )
            cfg_v_row.addWidget(ub)

        cplay = QPushButton()
        cplay.setIcon(svg_icon("play", C.PRI, 13))
        cplay.setFixedSize(28, 28)
        cplay.setToolTip("Preview selected voice")
        cplay.setCursor(Qt.CursorShape.PointingHandCursor)
        cplay.setStyleSheet(f"QPushButton {{ background: {C.PANEL2}; border: 1px solid {C.BORDER}; border-radius: 5px; }}")
        cplay.clicked.connect(lambda: self._preview_voice(cfg_combo.currentData()))
        cfg_v_row.addWidget(cplay)
        voice_body.addLayout(cfg_v_row)
        lay.addWidget(voice_card)

        # 4. Desktop Preferences, Setup Wizard & Diagnostics
        pref_card, pref_body = _settings_glass_card(
            "Desktop Experience & Tools",
            "Overlay sphere, system tray quick command bar, onboarding wizard, and command diagnostics.",
            "settings",
            help_tip=(
                "Controls desktop hologram sphere visibility, System Tray + Alt+Space Quick Bar, Voice Barge-In, Setup Wizard, and command diagnostics logs. "
                "What to do: Toggle checkboxes below, click Run Setup Wizard for guided configuration, or inspect recent issues in Command Diagnostics."
            ),
            guide_cb=self._open_guidebook,
            guide_topic="quick_start",
            guide_tip="Open Quick Start, Shortcuts & Desktop Guide.",
        )

        cb_css = (
            f"QCheckBox {{ color: {C.TEXT}; spacing: 8px; background: transparent; padding: 3px 0; }}"
            f"QCheckBox::indicator {{ width: 15px; height: 15px; border-radius: 4px; border: 1px solid {C.BORDER_B}; background: {C.PANEL2}; }}"
            f"QCheckBox::indicator:checked {{ background: {C.PRI}; border-color: {C.PRI}; }}"
        )

        self._chk_set_overlay = QCheckBox("Enable Bottom-Right 3D Hologram Sphere Overlay (when outside window)")
        self._chk_set_overlay.setFont(QFont(FONT_UI, 8))
        self._chk_set_overlay.setStyleSheet(cb_css)
        self._chk_set_overlay.toggled.connect(
            lambda ch: (set_setting("ambient_wave_overlay", bool(ch)), self._sync_ambient_overlay())
        )
        pref_body.addWidget(self._chk_set_overlay)

        self._chk_set_tray = QCheckBox("Keep Alive in System Tray + Quick Command Bar (Alt+Space)")
        self._chk_set_tray.setFont(QFont(FONT_UI, 8))
        self._chk_set_tray.setStyleSheet(cb_css)
        self._chk_set_tray.toggled.connect(
            lambda ch: (set_setting("minimize_to_tray", bool(ch)), self._apply_tray_mode_btn_style(bool(ch)))
        )
        pref_body.addWidget(self._chk_set_tray)

        self._chk_set_barge = QCheckBox("Allow Voice Barge-In (interrupt long spoken replies by speaking)")
        self._chk_set_barge.setFont(QFont(FONT_UI, 8))
        self._chk_set_barge.setStyleSheet(cb_css)
        self._chk_set_barge.toggled.connect(lambda ch: set_setting("voice_barge_in", bool(ch)))
        pref_body.addWidget(self._chk_set_barge)

        self._chk_set_autoupdate = QCheckBox("Automatically check & download app updates in background (GitHub Releases)")
        self._chk_set_autoupdate.setFont(QFont(FONT_UI, 8))
        self._chk_set_autoupdate.setStyleSheet(cb_css)
        self._chk_set_autoupdate.toggled.connect(
            lambda ch: (set_setting("auto_check_updates", bool(ch)), set_setting("auto_download_updates", bool(ch)))
        )
        pref_body.addWidget(self._chk_set_autoupdate)

        tools_row = QHBoxLayout()
        tools_row.setSpacing(10)
        self._open_setup_wizard_btn = QPushButton(" Run Setup Wizard")
        self._open_setup_wizard_btn.setIcon(svg_icon("sliders", C.PRI, 13))
        self._open_setup_wizard_btn.setFixedHeight(32)
        self._open_setup_wizard_btn.setFont(QFont(FONT_UI, 8, QFont.Weight.Bold))
        self._open_setup_wizard_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._open_setup_wizard_btn.setStyleSheet(
            f"QPushButton {{ background: {C.PRI_GHO}; color: {C.PRI}; border: 1px solid {C.PRI_DIM}; border-radius: 7px; padding: 0 14px; }}"
            f"QPushButton:hover {{ border-color: {C.PRI}; background: #13395E; }}"
        )
        self._open_setup_wizard_btn.clicked.connect(self._open_setup_wizard)
        tools_row.addWidget(self._open_setup_wizard_btn)

        self._diagnostics_btn = QPushButton(" Command Diagnostics")
        self._diagnostics_btn.setIcon(svg_icon("alert-triangle", C.ACC2, 13))
        self._diagnostics_btn.setFixedHeight(32)
        self._diagnostics_btn.setFont(QFont(FONT_UI, 8, QFont.Weight.Bold))
        self._diagnostics_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._diagnostics_btn.setStyleSheet(
            f"QPushButton {{ background: {C.PANEL2}; color: {C.ACC2}; border: 1px solid {C.BORDER_B}; border-radius: 7px; padding: 0 14px; }}"
            f"QPushButton:hover {{ border-color: {C.ACC2}; background: {C.PRI_GHO}; }}"
        )
        self._diagnostics_btn.clicked.connect(self._ui_show_diagnostics)
        tools_row.addWidget(self._diagnostics_btn)

        self._check_update_btn = QPushButton(" Check for Updates")
        self._check_update_btn.setIcon(svg_icon("download", C.GREEN, 13))
        self._check_update_btn.setFixedHeight(32)
        self._check_update_btn.setFont(QFont(FONT_UI, 8, QFont.Weight.Bold))
        self._check_update_btn.setToolTip(
            format_help_tip(
                "Check for App Updates",
                "Compares your installed A.L.G.O.R.A version against the latest GitHub Release and downloads verified updates cleanly.",
                "Click to check immediately, or leave background auto-updates enabled above.",
            )
        )
        self._check_update_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._check_update_btn.setStyleSheet(
            f"QPushButton {{ background: {C.PANEL2}; color: {C.GREEN}; border: 1px solid {C.BORDER_B}; border-radius: 7px; padding: 0 14px; }}"
            f"QPushButton:hover {{ border-color: {C.GREEN}; background: {C.PRI_GHO}; }}"
        )
        self._check_update_btn.clicked.connect(lambda: self._check_for_updates(manual=True))
        tools_row.addWidget(self._check_update_btn)
        tools_row.addStretch()
        pref_body.addLayout(tools_row)

        from config import APP_VERSION

        self._update_status_lbl = QLabel(f"Current version: v{APP_VERSION} (Background update check enabled)")
        self._update_status_lbl.setFont(QFont(FONT_MONO, 8))
        self._update_status_lbl.setStyleSheet(f"color: {C.TEXT_MED}; background: transparent;")
        pref_body.addWidget(self._update_status_lbl)

        priv_lbl = QLabel(
            "Privacy Guarantee: Your encrypted API keys, voice history, notes, and local RAG index stay 100% on your PC."
        )
        priv_lbl.setFont(QFont(FONT_UI, 8))
        priv_lbl.setWordWrap(True)
        priv_lbl.setStyleSheet(
            f"color: {C.GREEN}; background: rgba(14, 32, 62, 165); border: 1px solid rgba(34, 229, 139, 65); border-radius: 8px; padding: 8px;"
        )
        pref_body.addWidget(priv_lbl)
        lay.addWidget(pref_card)
        lay.addStretch()

        scroll.setWidget(tab)
        self._sync_settings_state()
        return scroll

    def _sync_settings_state(self):
        """Sync Settings widgets cleanly in-place (0ms, no widget teardown)."""
        if self._closing or not hasattr(self, "_settings_brain_summary_lbl"):
            return
        from core.app_settings import get_setting, get_user_gender
        from core.env_manager import get_storage_security_info
        from core.llm import get_provider
        from voice.tts import get_bangla_voice, get_english_voice

        active = get_provider()
        vault_info = get_storage_security_info()
        mode_disp = "LOCAL GPU (OFFLINE)" if active == "ollama" else active.upper()
        self._settings_brain_summary_lbl.setText(
            f"Active Mode: {mode_disp}  |  Vault: {vault_info['method']} ({vault_info['secret_count']} secret keys)"
        )

        cur_gender = get_user_gender()
        for gb, gkey in ((self._gender_male_btn, "male"), (self._gender_female_btn, "female")):
            is_gsel = (cur_gender == gkey)
            gb.setFont(QFont(FONT_UI, 8, QFont.Weight.Bold if is_gsel else QFont.Weight.Normal))
            gb.setStyleSheet(
                f"QPushButton {{ background: {C.PRI_GHO if is_gsel else C.PANEL2}; "
                f"color: {C.PRI if is_gsel else C.TEXT_MED}; "
                f"border: 1px solid {C.PRI if is_gsel else C.BORDER}; border-radius: 6px; padding: 0 12px; }}"
            )

        en_v = get_english_voice()
        bn_v = get_bangla_voice()
        self._voice_en_lbl.setText(f"English: {en_v}")
        self._voice_bn_lbl.setText(f"Bangla: {bn_v}")
        for fb, fvid in self._fav_voice_btns:
            is_act = fvid in (en_v, bn_v)
            fb.setFont(QFont(FONT_UI, 7, QFont.Weight.Bold if is_act else QFont.Weight.Normal))
            fb.setStyleSheet(
                f"QPushButton {{ background: {C.PRI_GHO if is_act else C.PANEL2}; color: {C.PRI if is_act else C.TEXT}; "
                f"border: 1px solid {C.PRI if is_act else C.BORDER}; border-radius: 5px; }}"
            )

        for chk, key in (
            (self._chk_set_overlay, "ambient_wave_overlay"),
            (self._chk_set_tray, "minimize_to_tray"),
            (self._chk_set_barge, "voice_barge_in"),
            (self._chk_set_autoupdate, "auto_check_updates"),
        ):
            chk.blockSignals(True)
            chk.setChecked(bool(get_setting(key, True)))
            chk.blockSignals(False)

        if hasattr(self, "_sync_update_controls"):
            self._sync_update_controls()

    def _refresh_settings_tab(self):
        """Backwards-compatible fast in-place sync for Settings and AI Brain views."""
        if self._closing:
            return
        if hasattr(self, "_sync_settings_state"):
            self._sync_settings_state()
        if hasattr(self, "_sync_brain_state"):
            self._sync_brain_state()
