# -*- coding: utf-8 -*-
"""
A.L.G.O.R.A 2.0 -- About View Mixin (Zero Emojis)
"""

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import QLabel, QVBoxLayout, QWidget

from config import BOT_ALT_MEANING, BOT_FULL_NAME, CREATOR_NAME
from ui.dashboard_widgets import GlassCard
from ui.icons import logo_pixmap
from ui.qt_theme import C, FONT_UI


class AboutViewMixin:
    """Builds the About A.L.G.O.R.A OS v2.0 view."""

    # ── Page 7: About ─────────────────────────────────────────────
    def _build_about_view(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(24, 24, 24, 24)
        lay.setAlignment(Qt.AlignmentFlag.AlignCenter)

        card = GlassCard("About A.L.G.O.R.A OS v2.0", "info")
        card.setMaximumWidth(640)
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
            f"Other Meaning: {BOT_ALT_MEANING}\n"
            f"Created & Developed by: {CREATOR_NAME}\n\n"
            "Architecture: Zero-LLM First Rule Engine + 155+ Bangla/English Offline Intents\n"
            "Fallback Router: 3-Level Auto-Failover (Multi-Key -> Multi-Model -> Multi-Provider)\n\n"
            "Shortcuts: [F4] Mute Mic | [F11] Fullscreen | [Esc] Stop Voice | [Ctrl+Q] Quit"
        )
        desc.setFont(QFont(FONT_UI, 9))
        desc.setAlignment(Qt.AlignmentFlag.AlignCenter)
        desc.setWordWrap(True)
        desc.setStyleSheet(f"color: {C.TEXT}; background: transparent; padding: 6px;")
        cl.addWidget(desc)

        card.body.addLayout(cl)
        lay.addWidget(card)
        return page
