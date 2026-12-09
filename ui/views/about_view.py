# -*- coding: utf-8 -*-
"""
A.L.G.O.R.A 2.0 -- About View Mixin (Zero Emojis)
"""

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from config import APP_VERSION, BOT_ALT_MEANING, BOT_FULL_NAME, CREATOR_NAME
from ui.dashboard_widgets import GlassCard
from ui.guidebook_dialog import format_help_tip
from ui.icons import logo_pixmap, svg_icon
from ui.qt_theme import C, FONT_MONO, FONT_UI


class AboutViewMixin:
    """Builds the About A.L.G.O.R.A OS v2.0 view."""

    # ── Page 8: About ─────────────────────────────────────────────
    def _build_about_view(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(24, 24, 24, 24)
        lay.setAlignment(Qt.AlignmentFlag.AlignCenter)

        card = GlassCard(
            f"About A.L.G.O.R.A OS v{APP_VERSION}",
            "info",
            help_tip=(
                "Shows A.L.G.O.R.A version info, architecture summary, keyboard shortcuts, and manual update checking. "
                "What to do: Click Check for Updates below to compare against GitHub Releases and review release notes."
            ),
            guide_cb=self._open_guidebook,
            guide_topic="quick_start",
            guide_tip="Open A.L.G.O.R.A Quick Start & Shortcuts Guidebook.",
        )
        card.setMaximumWidth(660)
        cl = QVBoxLayout()
        cl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        cl.setSpacing(10)

        emb = QLabel()
        emb.setPixmap(logo_pixmap(170))
        emb.setAlignment(Qt.AlignmentFlag.AlignCenter)
        emb.setStyleSheet("background: transparent;")
        cl.addWidget(emb)

        desc = QLabel(
            f"A.L.G.O.R.A ({BOT_FULL_NAME})\n"
            f"Other Meaning: {BOT_ALT_MEANING}  |  Version: v{APP_VERSION}\n"
            f"Created & Developed by: {CREATOR_NAME}\n\n"
            "Core: Zero-LLM First Engine + Local Neural RL Brain + 245 Bangla/English Offline Intents\n"
            "Fallback Router: 3-Level Auto-Failover Across 15 Cloud & Local GPU Engines\n\n"
            "Shortcuts: [F1] Guidebook | [Ctrl+K] Palette | [Ctrl+M] Compact | [F4] Mute | [Esc] Stop | [Ctrl+Q] Quit"
        )
        desc.setFont(QFont(FONT_UI, 9))
        desc.setAlignment(Qt.AlignmentFlag.AlignCenter)
        desc.setWordWrap(True)
        desc.setStyleSheet(f"color: {C.TEXT}; background: transparent; padding: 6px;")
        cl.addWidget(desc)

        upd_row = QHBoxLayout()
        upd_row.setSpacing(10)
        upd_row.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self._about_check_update_btn = QPushButton(" Check for Updates")
        self._about_check_update_btn.setIcon(svg_icon("download", "#02111F", 14))
        self._about_check_update_btn.setFixedHeight(32)
        self._about_check_update_btn.setFont(QFont(FONT_UI, 8, QFont.Weight.Bold))
        self._about_check_update_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._about_check_update_btn.setToolTip(
            format_help_tip(
                "Check GitHub Releases",
                "Checks if a newer version of A.L.G.O.R.A is available and lets you review new features before installing.",
                "Click to run a live version check now.",
            )
        )
        self._about_check_update_btn.setStyleSheet(
            f"QPushButton {{ background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {C.PRI}, stop:1 {C.GREEN}); "
            f"color: #02111F; border: none; border-radius: 7px; padding: 0 16px; }}"
        )
        self._about_check_update_btn.clicked.connect(lambda: self._check_for_updates(manual=True))
        upd_row.addWidget(self._about_check_update_btn)
        cl.addLayout(upd_row)

        self._about_update_lbl = QLabel(f"Installed Version: v{APP_VERSION}")
        self._about_update_lbl.setFont(QFont(FONT_MONO, 8))
        self._about_update_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._about_update_lbl.setStyleSheet(f"color: {C.TEXT_MED}; background: transparent;")
        cl.addWidget(self._about_update_lbl)

        card.body.addLayout(cl)
        lay.addWidget(card)
        return page
