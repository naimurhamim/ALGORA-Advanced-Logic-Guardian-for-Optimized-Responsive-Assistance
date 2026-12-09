# -*- coding: utf-8 -*-
"""
A.L.G.O.R.A 2.0 — Midnight-Navy Glass Cards, Telemetry Worker & Audio-Reactive Widgets
Provides: TelemetryWorker, GlassCard (DashCard), MiniDonutGauge, AreaSparklineWidget (SparklineWidget),
VoiceEqualizerWidget (AudioWaveWidget), BrainGlowWidget (NeuralCoreWidget), MemoryDonutWidget.
"""

from collections import deque
import math
import os
import socket
import subprocess
import threading
import time

import psutil
from PyQt6.QtCore import QObject, QPointF, QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import (
    QColor,
    QFont,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)
from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ui.guidebook_dialog import make_guidebook_btn, make_help_badge
from ui.icons import svg_pixmap
from ui.qt_theme import C, FONT_UI, qcol


class TelemetryWorker(QObject):
    """Background system telemetry sampler emitting thread-safe dict snapshots."""

    updated = pyqtSignal(dict)

    def __init__(self, interval_sec: float = 2.0, parent=None):
        super().__init__(parent)
        self._interval = interval_sec
        self._stop_event = threading.Event()
        self._last_net = psutil.net_io_counters()
        self._last_net_t = time.time()
        self._cores = os.cpu_count() or 4
        try:
            psutil.cpu_percent(interval=None)
        except Exception:
            pass
        self._nvidia_ok = True
        self._cached_ip = self._detect_ip()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self, wait: float = 0.6):
        self._stop_event.set()
        if self._thread.is_alive() and threading.current_thread() is not self._thread:
            self._thread.join(timeout=wait)

    def _detect_ip(self) -> str:
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.settimeout(0.8)
            s.connect(("8.8.8.8", 80))
            ip = s.getsockname()[0]
            s.close()
            return ip
        except Exception:
            try:
                return socket.gethostbyname(socket.gethostname())
            except Exception:
                return "127.0.0.1"

    def _sample_nvidia(self) -> tuple[float, float]:
        if not self._nvidia_ok:
            return -1.0, -1.0
        try:
            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            res = subprocess.run(
                [
                    "nvidia-smi",
                    "--query-gpu=utilization.gpu,temperature.gpu",
                    "--format=csv,noheader,nounits",
                ],
                capture_output=True,
                text=True,
                timeout=2,
                creationflags=flags,
            )
            if res.returncode == 0 and res.stdout.strip():
                first = res.stdout.strip().splitlines()[0]
                parts = [p.strip() for p in first.split(",")]
                util = float(parts[0]) if len(parts) >= 1 else -1.0
                temp = float(parts[1]) if len(parts) >= 2 else -1.0
                return util, temp
        except FileNotFoundError:
            self._nvidia_ok = False
        except Exception:
            pass
        return -1.0, -1.0

    def sample_once(self) -> dict:
        cpu = psutil.cpu_percent(interval=None)
        vm = psutil.virtual_memory()
        disk = psutil.disk_usage(os.path.abspath(os.sep))

        nc = psutil.net_io_counters()
        now = time.time()
        dt = max(0.1, now - self._last_net_t)
        down_kbps = max(0.0, (nc.bytes_recv - self._last_net.bytes_recv) / dt / 1024.0)
        up_kbps = max(0.0, (nc.bytes_sent - self._last_net.bytes_sent) / dt / 1024.0)
        self._last_net = nc
        self._last_net_t = now

        bat = psutil.sensors_battery()
        bat_pct = float(bat.percent) if bat else -1.0
        plugged = bool(bat.power_plugged) if bat else True

        gpu, temp = self._sample_nvidia()

        try:
            conns = len(psutil.net_connections(kind="inet"))
        except Exception:
            conns = 0

        return {
            "cpu": float(cpu),
            "cores": self._cores,
            "ram": float(vm.percent),
            "ram_used_gb": vm.used / (1024 ** 3),
            "ram_total_gb": vm.total / (1024 ** 3),
            "disk": float(disk.percent),
            "gpu": gpu,
            "temp": temp,
            "net_kbps": down_kbps + up_kbps,
            "net_down_kbps": down_kbps,
            "net_up_kbps": up_kbps,
            "battery": bat_pct,
            "plugged": plugged,
            "ip": self._cached_ip,
            "conns": conns,
        }

    def _loop(self):
        if not self._stop_event.wait(0.25):
            try:
                snap = self.sample_once()
                if not self._stop_event.is_set():
                    self.updated.emit(snap)
            except (RuntimeError, Exception):
                pass
        while not self._stop_event.wait(self._interval):
            try:
                snap = self.sample_once()
                if not self._stop_event.is_set():
                    self.updated.emit(snap)
            except (RuntimeError, Exception):
                break


class GlassCard(QFrame):
    """Spacious rounded midnight-navy card with crisp cyan hairline border & optional header action."""

    def __init__(
        self,
        title: str,
        icon_name: str = "activity",
        action_text: str | None = None,
        on_action=None,
        right_widget: QWidget | None = None,
        parent=None,
        help_tip: str = "",
        guide_cb=None,
        guide_topic: str = "",
        guide_tip: str = "",
    ):
        super().__init__(parent)
        self._title = title
        self.help_badge = None
        self.guide_btn = None
        self.setObjectName("GlassCard")
        self.setStyleSheet(f"""
            QFrame#GlassCard {{
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                    stop:0 rgba(12, 27, 54, 232), stop:1 rgba(7, 16, 33, 235));
                border: 1px solid {C.BORDER};
                border-radius: 12px;
            }}
        """)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(12, 10, 12, 11)
        outer.setSpacing(8)

        hdr = QHBoxLayout()
        hdr.setSpacing(7)

        ico = QLabel()
        ico.setPixmap(svg_pixmap(icon_name, C.PRI, 15))
        ico.setFixedSize(16, 16)
        ico.setStyleSheet("background: transparent; border: none;")
        hdr.addWidget(ico)

        t_lbl = QLabel(title)
        t_lbl.setFont(QFont(FONT_UI, 9, QFont.Weight.DemiBold))
        t_lbl.setStyleSheet(f"color: {C.WHITE}; background: transparent; border: none;")
        hdr.addWidget(t_lbl)

        if help_tip:
            self.help_badge = make_help_badge(help_tip, title=title, size=17)
            hdr.addWidget(self.help_badge)

        hdr.addStretch()

        if callable(guide_cb) and guide_topic:
            self.guide_btn = make_guidebook_btn(
                guide_topic, guide_cb, tip=guide_tip, compact=True
            )
            hdr.addWidget(self.guide_btn)

        if action_text and on_action is not None:
            act_btn = QPushButton(action_text)
            act_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            act_btn.setFont(QFont(FONT_UI, 8))
            act_btn.setStyleSheet(f"""
                QPushButton {{
                    background: transparent; color: {C.PRI}; border: none; padding: 1px 4px;
                }}
                QPushButton:hover {{ color: {C.WHITE}; text-decoration: underline; }}
            """)
            act_btn.clicked.connect(on_action)
            hdr.addWidget(act_btn)
        elif right_widget is not None:
            hdr.addWidget(right_widget)

        outer.addLayout(hdr)

        self.body = QVBoxLayout()
        self.body.setSpacing(6)
        outer.addLayout(self.body, stretch=1)


DashCard = GlassCard


class MiniDonutGauge(QWidget):
    """Compact colored circular telemetry gauge (CPU / RAM / Storage / GPU)."""

    def __init__(self, label: str, color: str = C.PRI, size: int = 56, parent=None):
        super().__init__(parent)
        self._label = label
        self._color = color
        self._value = 0.0
        self._sz = size
        self.setFixedSize(size + 6, size + 22)

    def set_value(self, pct: float):
        self._value = max(0.0, min(100.0, float(pct)))
        self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        cx = self.width() / 2
        cy = self._sz / 2 + 1
        r = (self._sz - 10) / 2
        rect = QRectF(cx - r, cy - r, r * 2, r * 2)

        p.setPen(QPen(QColor(C.BAR_BG), 5.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawArc(rect, 0, 360 * 16)

        span = -int(round((self._value / 100.0) * 360 * 16))
        if span != 0:
            p.setPen(QPen(qcol(self._color, 75), 8.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawArc(rect, 90 * 16, span)
            p.setPen(QPen(QColor(self._color), 4.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawArc(rect, 90 * 16, span)

        p.setPen(QColor(C.WHITE))
        p.setFont(QFont(FONT_UI, 8, QFont.Weight.Bold))
        p.drawText(rect, Qt.AlignmentFlag.AlignCenter, f"{self._value:.0f}%")

        lbl_rect = QRectF(0, self._sz + 3, self.width(), 16)
        p.setPen(QColor(C.TEXT_MED))
        p.setFont(QFont(FONT_UI, 7))
        p.drawText(lbl_rect, Qt.AlignmentFlag.AlignCenter, self._label)
        p.end()


class MemoryDonutWidget(QWidget):
    """Single clean circular utilization ring for System Control view."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._value = 0.0
        self.setFixedSize(72, 72)

    def set_value(self, pct: float):
        self._value = max(0.0, min(100.0, float(pct)))
        self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(8, 8, 56, 56)

        p.setPen(QPen(QColor(C.BAR_BG), 6.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawArc(rect, 0, 360 * 16)

        span = -int(round((self._value / 100.0) * 360 * 16))
        p.setPen(QPen(QColor(C.PRI), 5.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawArc(rect, 90 * 16, span)

        p.setPen(QColor(C.WHITE))
        p.setFont(QFont(FONT_UI, 10, QFont.Weight.Bold))
        p.drawText(rect, Qt.AlignmentFlag.AlignCenter, f"{self._value:.0f}%")
        p.end()


class AreaSparklineWidget(QWidget):
    """Smooth electric-cyan area chart with translucent gradient fill and faint gridlines."""

    def __init__(self, max_points: int = 24, parent=None):
        super().__init__(parent)
        self._data: deque[float] = deque([14.0] * 12, maxlen=max_points)
        self.setMinimumHeight(40)
        self.setMaximumHeight(52)

    def push(self, val: float):
        self._data.append(max(0.0, min(100.0, float(val))))
        self.update()

    def set_data(self, values):
        self._data.clear()
        for v in values:
            self._data.append(max(0.0, min(100.0, float(v))))
        self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()

        p.fillRect(self.rect(), qcol(C.DARK, 150))
        p.setPen(QPen(qcol(C.BORDER, 90), 1))
        for frac in (0.33, 0.66):
            y = int(h * frac)
            p.drawLine(0, y, w, y)

        pts = list(self._data)
        if len(pts) < 2:
            p.end()
            return

        step = (w - 4) / max(1, len(pts) - 1)
        path = QPainterPath()
        fill = QPainterPath()
        first_y = h - 4 - (pts[0] / 100.0) * (h - 8)
        path.moveTo(2, first_y)
        fill.moveTo(2, h - 2)
        fill.lineTo(2, first_y)

        for i, v in enumerate(pts[1:], 1):
            x = 2 + i * step
            y = h - 4 - (v / 100.0) * (h - 8)
            path.lineTo(x, y)
            fill.lineTo(x, y)

        fill.lineTo(2 + (len(pts) - 1) * step, h - 2)
        fill.closeSubpath()

        grad = QLinearGradient(0, 0, 0, h)
        grad.setColorAt(0.0, qcol(C.PRI, 95))
        grad.setColorAt(1.0, qcol(C.BLUE, 10))
        p.fillPath(fill, grad)

        p.setPen(QPen(qcol(C.PRI, 220), 1.8))
        p.drawPath(path)
        p.end()


SparklineWidget = AreaSparklineWidget


class VoiceEqualizerWidget(QWidget):
    """Audio-reactive vertical glowing cyan equalizer bars (instantaneous mic RMS visualization)."""

    def __init__(self, bar_count: int = 31, parent=None):
        super().__init__(parent)
        self._bar_count = bar_count
        self._mode = "READY"
        self._target_level = 0.0
        self._level = 0.0
        self._phase = 0.0
        self._bars = [0.08] * bar_count
        self.setFixedHeight(44)
        self._tmr = QTimer(self)
        self._tmr.timeout.connect(self._step)
        self._tmr.start(32)

    def stop_timer(self):
        if self._tmr.isActive():
            self._tmr.stop()

    def set_mode(self, mode: str):
        self._mode = mode or "READY"
        if self._mode in ("READY", "MUTED"):
            self._target_level = 0.0

    def set_level(self, level: float):
        """Feed normalized live microphone RMS amplitude (0.0 .. 1.0)."""
        self._target_level = max(0.0, min(1.0, float(level)))
        if self._target_level > self._level:
            self._level = self._level * 0.3 + self._target_level * 0.7

    def _step(self):
        if not self.isVisible():
            return
        self._phase += 0.24
        # Fast attack, smooth decay so speech bursts feel crisp & alive
        if self._target_level > self._level:
            self._level = self._level * 0.35 + self._target_level * 0.65
        else:
            self._level = self._level * 0.84 + self._target_level * 0.16

        mid = (self._bar_count - 1) / 2.0
        for i in range(self._bar_count):
            dist = abs(i - mid) / max(1.0, mid)
            envelope = math.exp(-(dist * dist) * 3.1)

            if self._mode == "MUTED":
                h = 0.05
            elif self._target_level > 0.02 or self._level > 0.03:
                wave = 0.58 + 0.42 * math.sin(self._phase * 1.4 - abs(i - mid) * 0.55)
                h = 0.10 + self._level * envelope * wave * 0.90
            elif self._mode == "SPEAKING":
                wave = abs(math.sin(self._phase * 1.15 + i * 0.45)) * 0.6 + 0.25
                h = 0.12 + envelope * wave * 0.72
            elif self._mode in ("THINKING", "RECOGNIZING"):
                scan = math.exp(-((abs(i - (self._phase * 3.2) % self._bar_count)) ** 2) / 14.0)
                h = 0.10 + scan * 0.62
            elif self._mode in ("LISTENING", "VOICE_DETECTED"):
                base = 0.32 if self._mode == "VOICE_DETECTED" else 0.16
                h = 0.08 + base * envelope * (0.65 + 0.35 * math.sin(self._phase + i * 0.5))
            else:
                h = 0.07 + 0.08 * envelope * (0.5 + 0.5 * math.sin(self._phase * 0.45 + i * 0.35))

            self._bars[i] = self._bars[i] * 0.4 + h * 0.6
        self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        cy = h / 2.0

        n = self._bar_count
        span_w = min(w - 16, n * 12)
        x0 = (w - span_w) / 2.0
        step = span_w / max(1, n - 1)

        if self._mode == "MUTED":
            core_col, glow_col = C.OFF, C.OFF
        elif self._mode in ("VOICE_DETECTED", "SPEAKING") or self._level > 0.15:
            core_col, glow_col = "#7CF3FF", C.PRI
        elif self._mode in ("THINKING", "RECOGNIZING"):
            core_col, glow_col = C.ACC2, C.PRI
        else:
            core_col, glow_col = C.PRI, C.BLUE

        # Subtle horizontal baseline
        p.setPen(QPen(qcol(glow_col, 55), 1))
        p.drawLine(int(x0 - 12), int(cy), int(x0 + span_w + 12), int(cy))

        for i, val in enumerate(self._bars):
            x = x0 + i * step
            half_len = max(2.2, min(cy - 3.0, val * (cy - 2.0)))
            p.setPen(QPen(qcol(glow_col, 70), 6.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawLine(QPointF(x, cy - half_len), QPointF(x, cy + half_len))
            p.setPen(QPen(QColor(core_col), 3.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawLine(QPointF(x, cy - half_len), QPointF(x, cy + half_len))
        p.end()


AudioWaveWidget = VoiceEqualizerWidget


class BrainGlowWidget(QWidget):
    """Glowing interconnected neural mesh graphic for the AI Capabilities card."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(76, 62)
        self._phase = 0.0
        self._nodes = [
            (0.22, 0.42), (0.36, 0.22), (0.56, 0.18), (0.76, 0.30),
            (0.84, 0.54), (0.72, 0.76), (0.48, 0.78), (0.28, 0.68),
            (0.46, 0.46), (0.64, 0.50),
        ]
        self._edges = [
            (0, 1), (1, 2), (2, 3), (3, 4), (4, 5), (5, 6), (6, 7), (7, 0),
            (0, 8), (1, 8), (2, 8), (8, 6), (8, 9), (2, 9), (3, 9), (4, 9), (5, 9),
        ]
        self._tmr = QTimer(self)
        self._tmr.timeout.connect(self._step)
        self._tmr.start(55)

    def stop_timer(self):
        if self._tmr.isActive():
            self._tmr.stop()

    def _step(self):
        if not self.isVisible():
            return
        self._phase += 0.09
        self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()

        bg_grad = QRadialGradient(w * 0.52, h * 0.48, w * 0.45)
        bg_grad.setColorAt(0.0, qcol(C.PRI, 55))
        bg_grad.setColorAt(1.0, QColor(0, 0, 0, 0))
        p.fillRect(self.rect(), bg_grad)

        pts = [QPointF(nx * w, ny * h) for nx, ny in self._nodes]
        for a, b in self._edges:
            pulse = 75 + int(45 * math.sin(self._phase + a * 0.7))
            p.setPen(QPen(qcol(C.PRI, pulse), 1.0))
            p.drawLine(pts[a], pts[b])

        for i, pt in enumerate(pts):
            glow = 0.5 + 0.5 * math.sin(self._phase * 1.4 + i)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(qcol(C.PRI, int(70 + 70 * glow)))
            p.drawEllipse(pt, 4.2, 4.2)
            p.setBrush(QColor(C.WHITE if i in (8, 9) else C.PRI))
            p.drawEllipse(pt, 2.0, 2.0)
        p.end()


NeuralCoreWidget = BrainGlowWidget
