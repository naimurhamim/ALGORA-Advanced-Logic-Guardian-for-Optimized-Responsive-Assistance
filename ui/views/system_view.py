# -*- coding: utf-8 -*-
"""
A.L.G.O.R.A 2.0 -- System Control View Mixin (Zero Emojis)
"""

from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import (
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from ui.dashboard_widgets import GlassCard, MemoryDonutWidget
from ui.qt_theme import C, FONT_MONO


class SystemViewMixin:
    """Builds the System Control view (Hardware Telemetry, AV Controls, Quick Launcher)."""

    # ── Page 4: System Control ────────────────────────────────────
    def _build_system_view(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(16, 12, 16, 12)
        lay.setSpacing(12)

        top = QHBoxLayout()
        top.setSpacing(12)

        hw = GlassCard(
            "Live Hardware & Network Telemetry",
            "cpu",
            help_tip=(
                "Real-time read-only monitor of RAM usage, CPU load, disk free space, GPU utilization (when available), and local IP throughput. "
                "What to do: Check here to verify system headroom before loading heavy local Ollama models."
            ),
        )
        hw_row = QHBoxLayout()
        hw_row.setSpacing(12)
        self._sys_ram_donut = MemoryDonutWidget()
        hw_row.addWidget(self._sys_ram_donut)

        self._sys_details_lbl = QLabel("Sampling system sensors...")
        self._sys_details_lbl.setFont(QFont(FONT_MONO, 9))
        self._sys_details_lbl.setStyleSheet(f"color: {C.TEXT}; background: transparent;")
        hw_row.addWidget(self._sys_details_lbl, stretch=1)
        hw.body.addLayout(hw_row)
        top.addWidget(hw, stretch=1)

        av = GlassCard(
            "Volume, Brightness & Display",
            "sliders",
            help_tip=(
                "Instant zero-API Windows audio, screen brightness, and fullscreen display controls. "
                "What to do: Click any tile below, or speak 'volume 40%' / 'brightness 70%' from anywhere."
            ),
        )
        av_grid = QGridLayout()
        av_grid.setSpacing(8)
        for idx, (ico, lbl, cmd) in enumerate([
            ("volume-2", "Volume Up", "volume up"),
            ("volume-1", "Volume Down", "volume down"),
            ("volume-x", "Mute Sound", "mute"),
            ("sun", "Bright Up", "brightness up"),
            ("moon", "Bright Down", "brightness down"),
            ("maximize-2", "Fullscreen UI", "UI_FULLSCREEN"),
        ]):
            slot = self._toggle_fullscreen if cmd == "UI_FULLSCREEN" else (lambda _c=False, s=cmd: self._run_text(s))
            av_grid.addWidget(self._card_tile_btn(ico, lbl, slot), idx // 3, idx % 3)
        av.body.addLayout(av_grid)
        top.addWidget(av, stretch=1)
        lay.addLayout(top)

        apps_card = GlassCard(
            "Quick App Launcher & Safe Power Controls",
            "monitor",
            help_tip=(
                "Launches common desktop tools and locks your Windows session cleanly at zero API cost. "
                "What to do: Click any tile to launch that app or lock the screen safely."
            ),
        )
        ag = QGridLayout()
        ag.setSpacing(10)
        for idx, (ico, lbl, cmd) in enumerate([
            ("compass", "Chrome", "chrome খোলো"),
            ("code", "VS Code", "vscode খোলো"),
            ("edit", "Notepad", "notepad খোলো"),
            ("calculator", "Calculator", "calculator খোলো"),
            ("terminal", "Terminal", "cmd খোলো"),
            ("lock", "Lock Screen", "লক করো"),
        ]):
            ag.addWidget(self._card_tile_btn(ico, lbl, lambda _c=False, s=cmd: self._run_text(s)), idx // 6, idx % 6)
        apps_card.body.addLayout(ag)
        lay.addWidget(apps_card)
        lay.addStretch()
        return page
