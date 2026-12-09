# -*- coding: utf-8 -*-
"""
A.L.G.O.R.A 2.0 -- Minimalist 2-Column Companion Home View Mixin (Zero Emojis)
"""

from PyQt6.QtCore import QSize, Qt
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QStackedWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from ui.dashboard_widgets import VoiceEqualizerWidget
from ui.guidebook_dialog import format_help_tip, make_help_badge
from ui.hex_hud import AlgoraReactorHUD, OrbitalLogoWidget
from ui.icons import svg_icon, svg_pixmap
from ui.qt_theme import C, FONT_MONO, FONT_UI, SCROLLBAR_CSS


class HomeViewMixin:
    """Builds the calm, uncluttered 2-column companion Home view + shared tile helpers."""

    def _build_home_view(self) -> QWidget:
        page = QWidget()
        root = QHBoxLayout(page)
        root.setContentsMargins(16, 12, 16, 14)
        root.setSpacing(14)

        self._home_hero_card = self._build_home_hero_card()
        root.addWidget(self._home_hero_card, stretch=4)

        self._home_right_col = self._build_home_workspace_col()
        root.addWidget(self._home_right_col, stretch=6)
        return page

    def _build_home_hero_card(self) -> QFrame:
        card = QFrame()
        card.setObjectName("HeroGlassCard")
        card.setMinimumWidth(360)
        card.setMaximumWidth(430)
        card.setStyleSheet(f"""
            QFrame#HeroGlassCard {{
                background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                    stop:0 rgba(13, 30, 60, 232), stop:1 rgba(6, 16, 35, 245));
                border: 1px solid rgba(56, 189, 248, 68);
                border-top: 1px solid rgba(125, 211, 252, 95);
                border-radius: 18px;
            }}
        """)

        lay = QVBoxLayout(card)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.setSpacing(8)

        # Top micro-badges
        hdr = QHBoxLayout()
        hdr.setSpacing(8)
        core_badge = QLabel("ALGORA CORE")
        core_badge.setFont(QFont(FONT_MONO, 7, QFont.Weight.Bold))
        core_badge.setStyleSheet(
            f"color: {C.PRI}; background: rgba(0, 212, 255, 20); "
            "border: 1px solid rgba(0, 212, 255, 65); border-radius: 10px; padding: 3px 9px;"
        )
        hdr.addWidget(core_badge)
        hdr.addStretch()

        self._hero_mic_pill = QLabel("Mic ready")
        self._hero_mic_pill.setFont(QFont(FONT_UI, 8, QFont.Weight.DemiBold))
        self._hero_mic_pill.setStyleSheet(
            f"color: {C.TEXT_MED}; background: rgba(14, 32, 62, 190); "
            f"border: 1px solid {C.BORDER}; border-radius: 10px; padding: 3px 10px;"
        )
        hdr.addWidget(self._hero_mic_pill)
        lay.addLayout(hdr)

        # Central Interactive Voice-Reactive Orbital Emblem
        self.hud = AlgoraReactorHUD()
        self.hud.setMinimumHeight(210)
        self.hud.clicked.connect(self._on_hud_logo_clicked)
        lay.addWidget(self.hud, stretch=1)

        # Identity + 2-Line Live Subtitle
        hello_lbl = QLabel("Hey, I'm Algora.")
        hello_lbl.setFont(QFont(FONT_UI, 14, QFont.Weight.Bold))
        hello_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hello_lbl.setStyleSheet(f"color: {C.WHITE}; background: transparent; border: none;")
        lay.addWidget(hello_lbl)

        self._console_caption = QLabel("Click the core or type below — I'm ready.")
        self._console_caption.setFont(QFont(FONT_UI, 9))
        self._console_caption.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._console_caption.setWordWrap(True)
        self._console_caption.setTextFormat(Qt.TextFormat.AutoText)
        self._console_caption.setFixedHeight(46)
        self._console_caption.setStyleSheet(f"color: {C.TEXT_MED}; background: transparent; padding: 2px 10px;")
        lay.addWidget(self._console_caption)

        # Compact Real-Time Voice Equalizer + Slim Mic Meter
        self._equalizer = VoiceEqualizerWidget(bar_count=25)
        self._equalizer.setFixedHeight(28)
        self._audio_wave = self._equalizer
        lay.addWidget(self._equalizer)

        self._mic_meter = QProgressBar()
        self._mic_meter.setRange(0, 100)
        self._mic_meter.setValue(0)
        self._mic_meter.setTextVisible(False)
        self._mic_meter.setFixedSize(190, 3)
        self._mic_meter.setToolTip("Live microphone input level")
        self._mic_meter.setStyleSheet(f"""
            QProgressBar {{ background: {C.BAR_BG}; border: none; border-radius: 1px; }}
            QProgressBar::chunk {{
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {C.BLUE}, stop:0.6 {C.PRI}, stop:1 {C.GREEN});
                border-radius: 1px;
            }}
        """)
        lay.addWidget(self._mic_meter, alignment=Qt.AlignmentFlag.AlignCenter)

        # Voice Action Row: Click to Speak + Interrupt
        act_row = QHBoxLayout()
        act_row.setSpacing(8)
        act_row.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self._center_voice_btn = QPushButton("  Click to Speak")
        self._center_voice_btn.setIcon(svg_icon("mic", C.PRI, 16))
        self._center_voice_btn.setIconSize(QSize(16, 16))
        self._center_voice_btn.setFixedHeight(38)
        self._center_voice_btn.setMinimumWidth(146)
        self._center_voice_btn.setFont(QFont(FONT_UI, 9, QFont.Weight.DemiBold))
        self._center_voice_btn.setToolTip(
            format_help_tip(
                "Voice Listening Toggle",
                "Starts or pauses hands-free speech listening in English or Bangla.",
                "Click once and speak naturally; click again to stop.",
            )
        )
        self._center_voice_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._center_voice_btn.clicked.connect(self._toggle_mic)
        act_row.addWidget(self._center_voice_btn)

        self._interrupt_btn = QPushButton("Interrupt")
        self._interrupt_btn.setFixedHeight(38)
        self._interrupt_btn.setToolTip(
            format_help_tip(
                "Interrupt Speech (Esc)",
                "Stops A.L.G.O.R.A voice playback and active scrolling right away.",
                "Click anytime while A.L.G.O.R.A is talking or press Esc.",
            )
        )
        self._interrupt_btn.setFont(QFont(FONT_UI, 8, QFont.Weight.DemiBold))
        self._interrupt_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._interrupt_btn.setStyleSheet(f"""
            QPushButton {{
                background: rgba(14, 32, 62, 185); color: {C.TEXT_MED};
                border: 1px solid {C.BORDER}; border-radius: 19px; padding: 0 14px;
            }}
            QPushButton:hover {{ border-color: {C.PRI}; color: {C.WHITE}; background: {C.PRI_GHO}; }}
        """)
        self._interrupt_btn.clicked.connect(self._stop_tts)
        act_row.addWidget(self._interrupt_btn)
        lay.addLayout(act_row)

        # Bottom Minimal Prompt Chips
        chips_row = QHBoxLayout()
        chips_row.setSpacing(6)
        chips_row.setAlignment(Qt.AlignmentFlag.AlignCenter)
        for label, slot in (
            ("Screen Help", self._run_screen_vision_now),
            ("Coding Mode", lambda: self._run_text("coding mode")),
            ("Today's Tasks", lambda: self._switch_home_tab(2)),
        ):
            chip = QPushButton(label)
            chip.setFixedHeight(26)
            chip.setFont(QFont(FONT_UI, 8))
            chip.setCursor(Qt.CursorShape.PointingHandCursor)
            chip.setStyleSheet(f"""
                QPushButton {{
                    background: rgba(12, 27, 52, 190); color: {C.TEXT_MED};
                    border: 1px solid {C.BORDER}; border-radius: 13px; padding: 0 11px;
                }}
                QPushButton:hover {{ border-color: {C.PRI_DIM}; color: {C.WHITE}; background: {C.PRI_GHO}; }}
            """)
            chip.clicked.connect(slot)
            chips_row.addWidget(chip)
        lay.addLayout(chips_row)
        return card

    def _build_home_workspace_col(self) -> QWidget:
        col = QWidget()
        lay = QVBoxLayout(col)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)

        card_css = f"""
            QFrame#HomeInfoCard {{
                background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                    stop:0 rgba(12, 28, 56, 215), stop:1 rgba(7, 18, 38, 232));
                border: 1px solid {C.BORDER};
                border-radius: 14px;
            }}
        """

        # 0. Compact Mini-Mode Header (shown ONLY when Compact Mini-Mode is active)
        self._compact_header = QFrame()
        self._compact_header.setObjectName("HomeInfoCard")
        self._compact_header.setStyleSheet(card_css)
        self._compact_header.setFixedHeight(50)
        ch_lay = QHBoxLayout(self._compact_header)
        ch_lay.setContentsMargins(10, 6, 10, 6)
        ch_lay.setSpacing(8)

        self._compact_logo = OrbitalLogoWidget(size=34)
        self._compact_logo.clicked.connect(self._on_hud_logo_clicked)
        ch_lay.addWidget(self._compact_logo)

        ch_title_col = QVBoxLayout()
        ch_title_col.setSpacing(0)
        ct = QLabel("A.L.G.O.R.A")
        ct.setFont(QFont(FONT_UI, 9, QFont.Weight.Bold))
        ct.setStyleSheet(f"color: {C.WHITE}; background: transparent; border: none;")
        ch_title_col.addWidget(ct)
        self._compact_status_lbl = QLabel("Ready to Assist")
        self._compact_status_lbl.setFont(QFont(FONT_UI, 7))
        self._compact_status_lbl.setStyleSheet(f"color: {C.PRI}; background: transparent; border: none;")
        ch_title_col.addWidget(self._compact_status_lbl)
        ch_lay.addLayout(ch_title_col, stretch=1)

        expand_btn = QPushButton("Full View")
        expand_btn.setFixedHeight(26)
        expand_btn.setFont(QFont(FONT_UI, 7, QFont.Weight.Bold))
        expand_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        expand_btn.setStyleSheet(
            f"QPushButton {{ background: {C.PRI_GHO}; color: {C.PRI}; border: 1px solid {C.BORDER_B}; border-radius: 7px; padding: 0 9px; }}"
        )
        expand_btn.clicked.connect(self._toggle_compact_mode)
        ch_lay.addWidget(expand_btn)
        self._compact_header.hide()
        lay.addWidget(self._compact_header)

        # 1. Top Strip (Clock/Brain Card + Private Space Card)
        self._home_top_strip = QWidget()
        ts_lay = QHBoxLayout(self._home_top_strip)
        ts_lay.setContentsMargins(0, 0, 0, 0)
        ts_lay.setSpacing(10)

        # Card A: Clock, Active Brain Pill & Live RL Growth Pill
        c_left = QFrame()
        c_left.setObjectName("HomeInfoCard")
        c_left.setStyleSheet(card_css)
        c_left.setFixedHeight(78)
        cl_lay = QHBoxLayout(c_left)
        cl_lay.setContentsMargins(16, 8, 14, 8)
        cl_lay.setSpacing(10)

        time_col = QVBoxLayout()
        time_col.setSpacing(1)
        self._clock_lbl = QLabel("10:45 PM")
        self._clock_lbl.setFont(QFont(FONT_UI, 16, QFont.Weight.Bold))
        self._clock_lbl.setStyleSheet(f"color: {C.WHITE}; background: transparent; border: none;")
        time_col.addWidget(self._clock_lbl)

        self._date_lbl = QLabel("Tue, Dec 08, 2026")
        self._date_lbl.setFont(QFont(FONT_UI, 8))
        self._date_lbl.setStyleSheet(f"color: {C.TEXT_MED}; background: transparent; border: none;")
        time_col.addWidget(self._date_lbl)
        cl_lay.addLayout(time_col, stretch=1)

        pill_col = QVBoxLayout()
        pill_col.setContentsMargins(0, 0, 0, 0)
        pill_col.setSpacing(4)

        self._home_engine_lbl = QPushButton("Auto Router")
        self._home_engine_lbl.setFixedHeight(25)
        self._home_engine_lbl.setFont(QFont(FONT_MONO, 8, QFont.Weight.Bold))
        self._home_engine_lbl.setToolTip(
            format_help_tip(
                "Active AI Engine",
                "Shows whether requests route via Auto Failover, Local Ollama GPU, or Zero-LLM local rules.",
                "Click to configure API keys, Ollama, or routing modes in Brain.",
            )
        )
        self._home_engine_lbl.setCursor(Qt.CursorShape.PointingHandCursor)
        self._home_engine_lbl.setStyleSheet(f"""
            QPushButton {{
                background: rgba(0, 212, 255, 22); color: {C.PRI};
                border: 1px solid rgba(0, 212, 255, 80); border-radius: 12px; padding: 0 11px;
            }}
            QPushButton:hover {{ border-color: {C.PRI}; color: {C.WHITE}; }}
        """)
        self._home_engine_lbl.clicked.connect(lambda: self._switch_page(self._brain_page_idx))
        pill_col.addWidget(self._home_engine_lbl)

        self._home_rl_pill = QPushButton("Infant · 0 XP · 0% 0-LLM")
        self._home_rl_pill.setFixedHeight(22)
        self._home_rl_pill.setFont(QFont(FONT_MONO, 7, QFont.Weight.Bold))
        self._home_rl_pill.setToolTip(
            format_help_tip(
                "Neural RL Brain Growth",
                "Shows your local Student policy's current Stage, XP earned, and percentage of commands handled with 0 LLM calls.",
                "Click to open the RL Growth Dashboard, Sleep Train, or Quick Teach.",
            )
        )
        self._home_rl_pill.setCursor(Qt.CursorShape.PointingHandCursor)
        self._home_rl_pill.setStyleSheet(f"""
            QPushButton {{
                background: rgba(34, 229, 139, 18); color: {C.GREEN};
                border: 1px solid rgba(34, 229, 139, 75); border-radius: 11px; padding: 0 9px;
            }}
            QPushButton:hover {{ border-color: {C.GREEN}; color: {C.WHITE}; background: rgba(34, 229, 139, 34); }}
        """)
        self._home_rl_pill.clicked.connect(lambda: self._switch_page(self._brain_page_idx))
        pill_col.addWidget(self._home_rl_pill)
        cl_lay.addLayout(pill_col)
        ts_lay.addWidget(c_left, stretch=1)

        # Card B: Private Local Core + Counts + Live System Summary
        c_right = QFrame()
        c_right.setObjectName("HomeInfoCard")
        c_right.setStyleSheet(card_css)
        c_right.setFixedHeight(78)
        cr_lay = QHBoxLayout(c_right)
        cr_lay.setContentsMargins(14, 10, 14, 10)
        cr_lay.setSpacing(10)

        sh_ico = QLabel()
        sh_ico.setPixmap(svg_pixmap("shield", C.GREEN, 20))
        sh_ico.setFixedSize(28, 28)
        sh_ico.setAlignment(Qt.AlignmentFlag.AlignCenter)
        sh_ico.setStyleSheet(
            "background: rgba(34, 229, 139, 20); border: 1px solid rgba(34, 229, 139, 65); border-radius: 8px;"
        )
        cr_lay.addWidget(sh_ico)

        p_col = QVBoxLayout()
        p_col.setSpacing(1)
        p_title_row = QHBoxLayout()
        p_title_row.setContentsMargins(0, 0, 0, 0)
        p_title_row.setSpacing(6)
        p_title = QLabel("Your private space")
        p_title.setFont(QFont(FONT_UI, 9, QFont.Weight.DemiBold))
        p_title.setStyleSheet(f"color: {C.WHITE}; background: transparent; border: none;")
        p_title_row.addWidget(p_title)
        p_title_row.addWidget(
            make_help_badge(
                "All tasks, notes, memory, and RL experience stay encrypted/stored locally on your PC, alongside live CPU and RAM telemetry.",
                title="Private Local Workspace",
                how="Click Memory -> to inspect saved facts or index private documents for offline RAG.",
                size=16,
            )
        )
        p_title_row.addStretch()
        p_col.addLayout(p_title_row)

        self._home_private_lbl = QLabel("Local Core · 0 tasks · 0 notes\nCPU --% · RAM --%")
        self._home_private_lbl.setFont(QFont(FONT_UI, 8))
        self._home_private_lbl.setStyleSheet(f"color: {C.TEXT_MED}; background: transparent; border: none;")
        p_col.addWidget(self._home_private_lbl)
        cr_lay.addLayout(p_col, stretch=1)

        mem_link = QPushButton("Memory ->")
        mem_link.setFixedHeight(26)
        mem_link.setFont(QFont(FONT_UI, 8))
        mem_link.setCursor(Qt.CursorShape.PointingHandCursor)
        mem_link.setStyleSheet(
            f"QPushButton {{ background: transparent; color: {C.ACC}; border: none; }}"
            f"QPushButton:hover {{ color: {C.WHITE}; text-decoration: underline; }}"
        )
        mem_link.clicked.connect(lambda: self._switch_page(5))
        cr_lay.addWidget(mem_link)
        ts_lay.addWidget(c_right, stretch=1)
        lay.addWidget(self._home_top_strip)

        # 2. Single-Row Quick Controls (6 clean mini-tiles)
        self._home_quick_card = QFrame()
        self._home_quick_card.setObjectName("HomeInfoCard")
        self._home_quick_card.setStyleSheet(card_css)
        qk_outer = QVBoxLayout(self._home_quick_card)
        qk_outer.setContentsMargins(14, 10, 14, 10)
        qk_outer.setSpacing(8)

        qk_hdr = QHBoxLayout()
        qk_hdr.setSpacing(6)
        z_ico = QLabel()
        z_ico.setPixmap(svg_pixmap("zap", C.PRI, 14))
        z_ico.setStyleSheet("background: transparent; border: none;")
        qk_hdr.addWidget(z_ico)
        qt = QLabel("Quick Controls")
        qt.setFont(QFont(FONT_UI, 9, QFont.Weight.DemiBold))
        qt.setStyleSheet(f"color: {C.WHITE}; background: transparent; border: none;")
        qk_hdr.addWidget(qt)
        qk_hdr.addWidget(
            make_help_badge(
                "1-click shortcuts to jump to Voice settings, analyze your screen, view Notes/Tasks, open Knowledge Memory, or launch YouTube.",
                title="Quick Controls",
                how="Click any tile below, or use Tools -> / System -> for routines and PC hardware controls.",
                size=16,
            )
        )
        qk_hdr.addStretch()

        for lbl_txt, pg_idx in (("Tools ->", 3), ("System ->", 4)):
            lk = QPushButton(lbl_txt)
            lk.setFont(QFont(FONT_UI, 8))
            lk.setCursor(Qt.CursorShape.PointingHandCursor)
            lk.setStyleSheet(
                f"QPushButton {{ background: transparent; color: {C.ACC}; border: none; padding: 0 4px; }}"
                f"QPushButton:hover {{ color: {C.WHITE}; }}"
            )
            lk.clicked.connect(lambda _c=False, i=pg_idx: self._switch_page(i))
            qk_hdr.addWidget(lk)
        qk_outer.addLayout(qk_hdr)

        qk_row = QHBoxLayout()
        qk_row.setSpacing(8)
        quick_items = [
            ("mic", "Voice", lambda: self._switch_page(1)),
            ("eye", "Screen", self._run_screen_vision_now),
            ("file-text", "Notes", lambda: self._switch_home_tab(1)),
            ("list-checks", "Tasks", lambda: self._switch_home_tab(2)),
            ("book-open", "Memory", lambda: self._switch_page(5)),
            ("play", "YouTube", lambda: self._run_text("open youtube")),
        ]
        for ico_n, lbl_n, slot in quick_items:
            tile = self._card_tile_btn(ico_n, lbl_n, slot)
            tile.setFixedHeight(54)
            qk_row.addWidget(tile, stretch=1)
        qk_outer.addLayout(qk_row)
        lay.addWidget(self._home_quick_card)

        # 3. Main Bottom Workspace Card: Inline Conversation | Notes | Tasks + Sleek Input Box
        self._home_workspace_card = QFrame()
        self._home_workspace_card.setObjectName("HomeWorkspaceCard")
        self._home_workspace_card.setStyleSheet(f"""
            QFrame#HomeWorkspaceCard {{
                background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                    stop:0 rgba(11, 25, 50, 228), stop:1 rgba(6, 15, 34, 240));
                border: 1px solid {C.BORDER_B};
                border-radius: 16px;
            }}
        """)
        ws_lay = QVBoxLayout(self._home_workspace_card)
        ws_lay.setContentsMargins(14, 10, 14, 12)
        ws_lay.setSpacing(8)

        # Workspace Tabs Header
        tabs_hdr = QHBoxLayout()
        tabs_hdr.setSpacing(10)
        self._home_tab_btns: list[QPushButton] = []
        for t_idx, t_lbl in enumerate(("Conversation", "Notes", "Tasks")):
            tb = QPushButton(t_lbl)
            tb.setFixedHeight(28)
            tb.setFont(QFont(FONT_UI, 9, QFont.Weight.DemiBold))
            tb.setCursor(Qt.CursorShape.PointingHandCursor)
            tb.clicked.connect(lambda _c=False, i=t_idx: self._switch_home_tab(i))
            tabs_hdr.addWidget(tb)
            self._home_tab_btns.append(tb)
        tabs_hdr.addStretch()

        clr_btn = QPushButton("Clear")
        clr_btn.setFixedHeight(24)
        clr_btn.setFont(QFont(FONT_UI, 7, QFont.Weight.DemiBold))
        clr_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        clr_btn.setStyleSheet(
            f"QPushButton {{ background: transparent; color: {C.TEXT_DIM}; border: 1px solid {C.BORDER}; border-radius: 6px; padding: 0 8px; }}"
            f"QPushButton:hover {{ color: {C.WHITE}; border-color: {C.PRI}; }}"
        )
        clr_btn.clicked.connect(self._clear_all_chats)
        tabs_hdr.addWidget(clr_btn)
        ws_lay.addLayout(tabs_hdr)

        self._home_tab_stack = QStackedWidget()

        # Tab 0: Live Conversation + Feedback + Sleek Input Box
        conv_page = QWidget()
        conv_lay = QVBoxLayout(conv_page)
        conv_lay.setContentsMargins(0, 0, 0, 0)
        conv_lay.setSpacing(7)

        self._home_chat = QTextEdit()
        self._home_chat.setReadOnly(True)
        chat_font = QFont(FONT_UI, 10)
        self._home_chat.setFont(chat_font)
        self._home_chat.document().setDefaultFont(chat_font)
        self._home_chat.setStyleSheet(f"""
            QTextEdit {{
                background: {C.DARK}; color: {C.TEXT};
                border: 1px solid {C.BORDER}; border-radius: 10px; padding: 10px;
            }}
            {SCROLLBAR_CSS}
        """)
        conv_lay.addWidget(self._home_chat, stretch=1)

        self._home_stream_lbl = QLabel("")
        self._home_stream_lbl.setWordWrap(True)
        self._home_stream_lbl.setFont(QFont(FONT_UI, 9))
        self._home_stream_lbl.setStyleSheet(
            f"background: {C.PANEL2}; color: {C.TEXT}; border: 1px solid {C.BORDER_B};"
            f"border-left: 3px solid {C.PRI}; border-radius: 6px; padding: 6px 10px;"
        )
        self._home_stream_lbl.hide()
        conv_lay.addWidget(self._home_stream_lbl)

        # Quick Feedback & Utility Row
        self._home_feedback_bar = QWidget()
        fb_lay = QHBoxLayout(self._home_feedback_bar)
        fb_lay.setContentsMargins(0, 0, 0, 0)
        fb_lay.setSpacing(6)
        fb_hint = QLabel("Last reply:")
        fb_hint.setFont(QFont(FONT_UI, 7))
        fb_hint.setStyleSheet(f"color: {C.TEXT_DIM}; background: transparent; border: none;")
        fb_lay.addWidget(fb_hint)

        fb_css = f"""
            QPushButton {{
                background: rgba(14, 32, 62, 180); color: {C.TEXT_MED};
                border: 1px solid {C.BORDER}; border-radius: 7px; padding: 0 9px;
            }}
            QPushButton:hover {{ border-color: {C.PRI}; color: {C.WHITE}; background: {C.PRI_GHO}; }}
        """
        good_btn = QPushButton(" Good")
        good_btn.setIcon(svg_icon("thumbs-up", C.GREEN, 12))
        good_btn.setFixedHeight(24)
        good_btn.setFont(QFont(FONT_UI, 7, QFont.Weight.DemiBold))
        good_btn.setToolTip(
            format_help_tip(
                "Positive Reinforcement (+5 XP)",
                "Confirms the last action or answer was right and boosts its Neural RL confidence & Bandit preference.",
                "Click when A.L.G.O.R.A did exactly what you expected.",
            )
        )
        good_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        good_btn.setStyleSheet(fb_css)
        good_btn.clicked.connect(self._ui_good_feedback)
        fb_lay.addWidget(good_btn)

        self._flag_last_btn = QPushButton(" Wrong")
        self._flag_last_btn.setIcon(svg_icon("thumbs-down", C.ACC2, 12))
        self._flag_last_btn.setFixedHeight(24)
        self._flag_last_btn.setToolTip(
            format_help_tip(
                "Correction Penalty (-15 XP)",
                "Marks the last reply/action as wrong and logs it for correction so the Neural RL Brain avoids repeating the mistake.",
                "Click whenever A.L.G.O.R.A picked the wrong tool or misunderstood you.",
            )
        )
        self._flag_last_btn.setFont(QFont(FONT_UI, 7, QFont.Weight.DemiBold))
        self._flag_last_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._flag_last_btn.setStyleSheet(fb_css)
        self._flag_last_btn.clicked.connect(self._ui_flag_last_command)
        fb_lay.addWidget(self._flag_last_btn)

        copy_btn = QPushButton(" Copy")
        copy_btn.setIcon(svg_icon("copy", C.PRI, 12))
        copy_btn.setFixedHeight(24)
        copy_btn.setToolTip(
            format_help_tip(
                "Copy Last Reply",
                "Copies A.L.G.O.R.A's most recent answer to your Windows clipboard.",
                "Click to copy without manually selecting text.",
            )
        )
        copy_btn.setFont(QFont(FONT_UI, 7, QFont.Weight.DemiBold))
        copy_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        copy_btn.setStyleSheet(fb_css)
        copy_btn.clicked.connect(self._ui_copy_last_reply)
        fb_lay.addWidget(copy_btn)
        fb_lay.addStretch()

        self._dock_test_btn = QPushButton(" Mic Test")
        self._dock_test_btn.setIcon(svg_icon("audio-lines", C.PRI, 12))
        self._dock_test_btn.setFixedHeight(24)
        self._dock_test_btn.setToolTip(
            format_help_tip(
                "Live 3.5s Microphone Check",
                "Tests whether your active microphone receives clean voice input.",
                "Click and speak a sentence to see live signal quality.",
            )
        )
        self._dock_test_btn.setFont(QFont(FONT_UI, 7, QFont.Weight.DemiBold))
        self._dock_test_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._dock_test_btn.setStyleSheet(fb_css)
        self._dock_test_btn.clicked.connect(self._test_mic)
        fb_lay.addWidget(self._dock_test_btn)
        conv_lay.addWidget(self._home_feedback_bar)

        # Integrated Sleek Glass Input Pill
        inp_box = QFrame()
        inp_box.setObjectName("HomeInputBox")
        inp_box.setFixedHeight(46)
        inp_box.setStyleSheet(f"""
            QFrame#HomeInputBox {{
                background: {C.PANEL};
                border: 1px solid {C.BORDER_B};
                border-radius: 14px;
            }}
        """)
        ib_lay = QHBoxLayout(inp_box)
        ib_lay.setContentsMargins(6, 4, 6, 4)
        ib_lay.setSpacing(4)

        self._mic_btn = QPushButton()
        self._mic_btn.setFixedSize(36, 36)
        self._mic_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._mic_btn.setToolTip("Toggle Voice Listening")
        self._mic_btn.clicked.connect(self._toggle_mic)
        ib_lay.addWidget(self._mic_btn)

        self._mic_arrow_btn = QPushButton()
        self._mic_arrow_btn.setFixedSize(18, 36)
        self._mic_arrow_btn.setIcon(svg_icon("chevron-down", C.TEXT_MED, 11))
        self._mic_arrow_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._mic_arrow_btn.setToolTip(
            format_help_tip(
                "Microphone Picker",
                "Lists detected input microphones and quick mic diagnostics.",
                "Click to switch your active microphone device or test the signal.",
            )
        )
        self._mic_arrow_btn.setStyleSheet(
            f"QPushButton {{ background: transparent; border: none; border-radius: 6px; }}"
            f"QPushButton:hover {{ background: {C.PRI_GHO}; }}"
        )
        self._mic_arrow_btn.clicked.connect(self._show_mic_menu)
        ib_lay.addWidget(self._mic_arrow_btn)

        self._input = QLineEdit()
        self._input.setPlaceholderText("Ask or command Algora (Bangla / English)...")
        self._input.setFixedHeight(34)
        self._input.setFont(QFont(FONT_UI, 10))
        self._input.setStyleSheet(
            f"QLineEdit {{ background: transparent; color: {C.WHITE}; border: none; padding: 0 6px; }}"
        )
        self._input.returnPressed.connect(self._send)
        ib_lay.addWidget(self._input, stretch=1)

        self._mute_btn = QPushButton()
        self._mute_btn.setIcon(svg_icon("volume-2", C.TEXT_MED, 15))
        self._mute_btn.setFixedSize(34, 34)
        self._mute_btn.setToolTip(
            format_help_tip(
                "Mute / Unmute Microphone (F4)",
                "Temporarily silences continuous mic capture without stopping text chat.",
                "Click or press F4 anytime to toggle mute.",
            )
        )
        self._mute_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._mute_btn.setStyleSheet(
            f"QPushButton {{ background: transparent; border: none; border-radius: 8px; }}"
            f"QPushButton:hover {{ background: {C.PRI_GHO}; }}"
        )
        self._mute_btn.clicked.connect(self._toggle_mute)
        ib_lay.addWidget(self._mute_btn)

        send_btn = QPushButton()
        send_btn.setFixedSize(38, 34)
        send_btn.setIcon(svg_icon("send", C.WHITE, 16))
        send_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        send_btn.setToolTip("Send Command")
        send_btn.setStyleSheet(f"""
            QPushButton {{
                background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {C.BLUE}, stop:1 {C.PRI_DIM});
                border: 1px solid {C.PRI}; border-radius: 10px;
            }}
            QPushButton:hover {{ background: {C.PRI}; }}
        """)
        send_btn.clicked.connect(self._send)
        ib_lay.addWidget(send_btn)
        conv_lay.addWidget(inp_box)
        self._home_tab_stack.addWidget(conv_page)

        # Tab 1: Inline Notes
        notes_page = QWidget()
        n_lay = QVBoxLayout(notes_page)
        n_lay.setContentsMargins(0, 0, 0, 0)
        n_lay.setSpacing(8)
        n_add = QHBoxLayout()
        n_add.setSpacing(6)
        self._home_note_inp = QLineEdit()
        self._home_note_inp.setPlaceholderText("Write a quick note...")
        self._home_note_inp.setFixedHeight(32)
        self._home_note_inp.setFont(QFont(FONT_UI, 9))
        self._home_note_inp.setStyleSheet(
            f"QLineEdit {{ background: {C.DARK}; color: {C.WHITE}; border: 1px solid {C.BORDER_B}; border-radius: 8px; padding: 0 10px; }}"
        )
        self._home_note_inp.returnPressed.connect(self._ui_home_add_note)
        n_add.addWidget(self._home_note_inp, stretch=1)
        n_save = QPushButton("Save Note")
        n_save.setFixedHeight(32)
        n_save.setFont(QFont(FONT_UI, 8, QFont.Weight.Bold))
        n_save.setCursor(Qt.CursorShape.PointingHandCursor)
        n_save.setStyleSheet(f"QPushButton {{ background: {C.PRI_GHO}; color: {C.PRI}; border: 1px solid {C.PRI_DIM}; border-radius: 8px; padding: 0 12px; }}")
        n_save.clicked.connect(self._ui_home_add_note)
        n_add.addWidget(n_save)
        n_lay.addLayout(n_add)

        self._home_notes_view = QTextEdit()
        self._home_notes_view.setReadOnly(True)
        self._home_notes_view.setFont(QFont(FONT_UI, 9))
        self._home_notes_view.setStyleSheet(
            f"QTextEdit {{ background: {C.DARK}; color: {C.TEXT}; border: 1px solid {C.BORDER}; border-radius: 10px; padding: 10px; }} {SCROLLBAR_CSS}"
        )
        n_lay.addWidget(self._home_notes_view, stretch=1)

        n_foot = QPushButton("Open Full Notes & Tasks ->")
        n_foot.setFixedHeight(26)
        n_foot.setFont(QFont(FONT_UI, 8))
        n_foot.setCursor(Qt.CursorShape.PointingHandCursor)
        n_foot.setStyleSheet(f"QPushButton {{ background: transparent; color: {C.ACC}; border: none; text-align: right; }}")
        n_foot.clicked.connect(lambda: self._switch_page(2))
        n_lay.addWidget(n_foot)
        self._home_tab_stack.addWidget(notes_page)

        # Tab 2: Inline Tasks
        tasks_page = QWidget()
        t_lay = QVBoxLayout(tasks_page)
        t_lay.setContentsMargins(0, 0, 0, 0)
        t_lay.setSpacing(8)
        t_add = QHBoxLayout()
        t_add.setSpacing(6)
        self._home_task_inp = QLineEdit()
        self._home_task_inp.setPlaceholderText("Add a quick task or reminder...")
        self._home_task_inp.setFixedHeight(32)
        self._home_task_inp.setFont(QFont(FONT_UI, 9))
        self._home_task_inp.setStyleSheet(
            f"QLineEdit {{ background: {C.DARK}; color: {C.WHITE}; border: 1px solid {C.BORDER_B}; border-radius: 8px; padding: 0 10px; }}"
        )
        self._home_task_inp.returnPressed.connect(self._ui_home_add_task)
        t_add.addWidget(self._home_task_inp, stretch=1)
        t_save = QPushButton("Add Task")
        t_save.setFixedHeight(32)
        t_save.setFont(QFont(FONT_UI, 8, QFont.Weight.Bold))
        t_save.setCursor(Qt.CursorShape.PointingHandCursor)
        t_save.setStyleSheet(f"QPushButton {{ background: {C.PRI_GHO}; color: {C.GREEN}; border: 1px solid {C.GREEN_D}; border-radius: 8px; padding: 0 12px; }}")
        t_save.clicked.connect(self._ui_home_add_task)
        t_add.addWidget(t_save)
        t_lay.addLayout(t_add)

        self._home_tasks_view = QTextEdit()
        self._home_tasks_view.setReadOnly(True)
        self._home_tasks_view.setFont(QFont(FONT_UI, 9))
        self._home_tasks_view.setStyleSheet(
            f"QTextEdit {{ background: {C.DARK}; color: {C.TEXT}; border: 1px solid {C.BORDER}; border-radius: 10px; padding: 10px; }} {SCROLLBAR_CSS}"
        )
        t_lay.addWidget(self._home_tasks_view, stretch=1)

        t_foot = QPushButton("Manage All Tasks & Timers ->")
        t_foot.setFixedHeight(26)
        t_foot.setFont(QFont(FONT_UI, 8))
        t_foot.setCursor(Qt.CursorShape.PointingHandCursor)
        t_foot.setStyleSheet(f"QPushButton {{ background: transparent; color: {C.ACC}; border: none; text-align: right; }}")
        t_foot.clicked.connect(lambda: self._switch_page(2))
        t_lay.addWidget(t_foot)
        self._home_tab_stack.addWidget(tasks_page)

        ws_lay.addWidget(self._home_tab_stack, stretch=1)
        lay.addWidget(self._home_workspace_card, stretch=1)

        self._switch_home_tab(0)
        return col

    def _switch_home_tab(self, idx: int):
        if not hasattr(self, "_home_tab_stack"):
            return
        safe_i = max(0, min(idx, self._home_tab_stack.count() - 1))
        self._home_tab_stack.setCurrentIndex(safe_i)
        for i, btn in enumerate(getattr(self, "_home_tab_btns", [])):
            active = (i == safe_i)
            btn.setStyleSheet(f"""
                QPushButton {{
                    background: transparent;
                    color: {C.WHITE if active else C.TEXT_DIM};
                    border: none;
                    border-bottom: 2px solid {C.PRI if active else 'transparent'};
                    padding: 0 4px;
                }}
                QPushButton:hover {{ color: {C.WHITE}; }}
            """)

    def _ui_home_add_note(self):
        txt = self._home_note_inp.text().strip()
        if not txt:
            return
        from tools.productivity import add_note
        add_note(txt)
        self._home_note_inp.clear()
        self._refresh_tasks_view()
        if hasattr(self, "_show_toast"):
            self._show_toast("Note saved", tone="ok")

    def _ui_home_add_task(self):
        txt = self._home_task_inp.text().strip()
        if not txt:
            return
        from tools.productivity import add_todo
        add_todo(txt)
        self._home_task_inp.clear()
        self._refresh_tasks_view()
        if hasattr(self, "_show_toast"):
            self._show_toast("Task added", tone="ok")

    def _card_tile_btn(self, icon_name: str, title: str, slot) -> QPushButton:
        b = QPushButton()
        b.setObjectName("CardTile")
        b.setAccessibleName(title)
        b.setFixedHeight(64)
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.setStyleSheet(f"""
            QPushButton#CardTile {{
                background: {C.PANEL2};
                border: 1px solid {C.BORDER};
                border-radius: 10px;
            }}
            QPushButton#CardTile:hover {{
                background: {C.CARD_HOVER};
                border: 1px solid {C.PRI_DIM};
            }}
            QPushButton#CardTile QLabel {{
                color: {C.TEXT};
                background: transparent;
                border: none;
            }}
            QPushButton#CardTile:hover QLabel {{
                color: {C.WHITE};
            }}
        """)
        vl = QVBoxLayout(b)
        vl.setContentsMargins(6, 6, 6, 6)
        vl.setSpacing(4)
        vl.setAlignment(Qt.AlignmentFlag.AlignCenter)

        ico = QLabel()
        ico.setPixmap(svg_pixmap(icon_name, C.PRI, 18))
        ico.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ico.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        vl.addWidget(ico)

        lbl = QLabel(title)
        lbl.setFont(QFont(FONT_UI, 8, QFont.Weight.Medium))
        lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        vl.addWidget(lbl)

        b.clicked.connect(slot)
        return b

    def _focus_search_prompt(self):
        self._switch_page(0)
        self._switch_home_tab(0)
        self._input.setFocus()
        self._input.setText("search ")
        self._input.setCursorPosition(len("search "))
