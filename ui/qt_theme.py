# -*- coding: utf-8 -*-
"""
A.L.G.O.R.A 2.0 — Deep Midnight Navy & Electric Cyan Design Tokens
Clean, uncluttered futuristic command deck palette & reusable stylesheets.
"""

from PyQt6.QtGui import QColor, QFont

FONT_UI = "Nirmala UI"
FONT_MONO = "Consolas"


def configure_bangla_fonts():
    """Register Bengali-capable font fallbacks so conjuncts never split under Qt6 on Windows."""
    QFont.insertSubstitutions("Segoe UI", ["Nirmala UI", "Vrinda"])
    QFont.insertSubstitutions("Consolas", ["Nirmala UI", "Vrinda"])


class C:
    # ── Midnight Navy Glass Surfaces ──────────────────────────────
    BG         = "#040B18"
    DARK       = "#061124"
    PANEL      = "#0A172D"
    PANEL2     = "#0E203E"
    CARD_HOVER = "#12294D"

    # ── Luminous Cyan / Navy Borders ──────────────────────────────
    BORDER     = "#163963"
    BORDER_B   = "#1F5691"
    BORDER_A   = "#123055"

    # ── Electric Cyan & Azure Glow ────────────────────────────────
    PRI        = "#00D4FF"
    PRI_DIM    = "#0095D9"
    PRI_GHO    = "#0A2A4A"
    BLUE       = "#2E8BFF"
    VIOLET     = "#A855F7"

    # ── Status & Semantic Accents ─────────────────────────────────
    GREEN      = "#22E58B"
    GREEN_D    = "#149E60"
    ACC        = "#38BDF8"
    ACC2       = "#F59E0B"
    OFF        = "#F43F5E"
    OFF_DIM    = "#B82945"
    OFF_GHO    = "#2B0D18"
    RED        = "#F43F5E"
    MUTED_C    = "#F43F5E"

    # ── Clean Crisp Typography ────────────────────────────────────
    TEXT       = "#E2F1FF"
    TEXT_MED   = "#8BB2D9"
    TEXT_DIM   = "#527499"
    WHITE      = "#F8FBFF"

    BAR_BG     = "#0C1D36"


SCROLLBAR_CSS = f"""
    QScrollBar:vertical {{
        background: {C.BG};
        width: 6px;
        border: none;
        margin: 0px;
    }}
    QScrollBar::handle:vertical {{
        background: {C.BORDER_B};
        border-radius: 3px;
        min-height: 24px;
    }}
    QScrollBar::handle:vertical:hover {{
        background: {C.PRI};
    }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
        height: 0px;
    }}
"""

INPUT_CSS = f"""
    QLineEdit {{
        background: {C.PANEL2};
        color: {C.WHITE};
        border: 1px solid {C.BORDER_B};
        border-radius: 8px;
        padding: 6px 12px;
    }}
    QLineEdit:focus {{
        border: 1px solid {C.PRI};
    }}
"""

TOOLTIP_CSS = f"""
    QToolTip {{
        background-color: #07162B;
        color: {C.TEXT};
        border: 1px solid {C.PRI};
        border-radius: 8px;
        padding: 7px 10px;
        font-family: '{FONT_UI}';
        font-size: 9pt;
    }}
"""


def qcol(hex_str: str, alpha: int = 255) -> QColor:
    c = QColor(hex_str)
    c.setAlpha(alpha)
    return c
