# -*- coding: utf-8 -*-
"""
A.L.G.O.R.A 2.0 -- Interactive Orbital Guardian Core HUD & Sidebar Logo (Zero Emojis)
Renders the Option 3 Orbital Guardian Core vector mark natively with real-time TTS speech
reactivity, mic RMS reactivity, sonic ripple waves, and click-to-talk / click-to-interrupt.
"""

import math
from PyQt6.QtCore import QPointF, QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import (
    QColor,
    QFont,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPolygonF,
    QRadialGradient,
)
from PyQt6.QtWidgets import QWidget

from ui.qt_theme import C, FONT_UI, qcol


def _orbital_colors(state: str, speaking: bool, muted: bool) -> tuple[str, str, str]:
    """Return (orbit_start, orbit_end, core_dot) palette matching the live AI state."""
    st = "MUTED" if muted else ("SPEAKING" if speaking else (state or "READY").upper())
    if st == "MUTED":
        return C.OFF_DIM, C.OFF, C.OFF
    if st == "SPEAKING":
        return C.PRI, C.GREEN, C.GREEN
    if st == "VOICE_DETECTED":
        return C.PRI_DIM, "#7CF3FF", "#7CF3FF"
    if st == "LISTENING":
        return C.BLUE, C.PRI, C.GREEN
    if st in ("THINKING", "RECOGNIZING"):
        return C.VIOLET, C.PRI, C.PRI
    return C.BLUE, C.PRI, C.GREEN


def draw_orbital_guardian_mark(
    p: QPainter,
    cx: float,
    cy: float,
    radius: float,
    orbit_angle: float = 0.0,
    energy: float = 0.0,
    pulse_phase: float = 0.0,
    state: str = "READY",
    speaking: bool = False,
    muted: bool = False,
    hover: float = 0.0,
    alpha: float = 1.0,
    draw_orbit: bool = True,
    show_ripples: bool = True,
):
    """Draw the minimalist Option 3 Orbital Guardian Core vector mark with live voice reactivity."""
    if radius <= 2.0 or alpha <= 0.01:
        return

    e = max(0.0, min(1.0, float(energy)))
    hv = max(0.0, min(1.0, float(hover)))
    a = max(0.0, min(1.0, float(alpha)))
    orb_c1, orb_c2, dot_c = _orbital_colors(state, speaking, muted)

    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)

    # 1. Sonic Ripple Waves radiating from center core when speaking or hearing voice
    if show_ripples and (e > 0.03 or speaking):
        for w_idx in range(2):
            prog = (pulse_phase * 0.55 + w_idx * 0.5) % 1.0
            rr = radius * (0.28 + prog * (0.68 + 0.16 * e))
            fade = (1.0 - prog)
            w_alpha = int(min(220.0, (70.0 + 135.0 * e) * fade * fade * a))
            if w_alpha > 4:
                rc = QColor(dot_c if w_idx == 0 else orb_c2)
                rc.setAlpha(w_alpha)
                p.setPen(QPen(rc, max(1.0, radius * (0.022 + 0.015 * e))))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawEllipse(QPointF(cx, cy), rr, rr)

    # 2. Broken diagonal-gap Orbit Ring + voice/hover glow
    if draw_orbit:
        orbit_r = radius * (0.94 + 0.03 * e + 0.02 * hv)
        rect_o = QRectF(cx - orbit_r, cy - orbit_r, orbit_r * 2.0, orbit_r * 2.0)
        pen_w = max(2.0, radius * (0.105 + 0.018 * e))

        # Soft outer aura stroke behind arcs
        glow_alpha = int(min(180.0, (48.0 + 95.0 * e + 45.0 * hv) * a))
        if glow_alpha > 4:
            gc = QColor(orb_c2)
            gc.setAlpha(glow_alpha)
            p.setPen(QPen(gc, pen_w * 2.15, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap))
            p.setBrush(Qt.BrushStyle.NoBrush)
            for start_deg in (44.0, 224.0):
                p.drawArc(rect_o, int((orbit_angle + start_deg) * 16), int(152 * 16))

        grad_o = QLinearGradient(cx - orbit_r, cy + orbit_r, cx + orbit_r, cy - orbit_r)
        oc1 = QColor(orb_c1)
        oc1.setAlpha(int(245 * a))
        oc2 = QColor(orb_c2)
        oc2.setAlpha(int(255 * a))
        grad_o.setColorAt(0.0, oc1)
        grad_o.setColorAt(1.0, oc2)
        p.setPen(QPen(grad_o, pen_w, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap))
        p.setBrush(Qt.BrushStyle.NoBrush)
        for start_deg in (44.0, 224.0):
            p.drawArc(rect_o, int((orbit_angle + start_deg) * 16), int(152 * 16))

    # 3. Sharp Faceted Delta "A" Core (scales slightly with vocal energy & calm breathing)
    breathe = math.sin(pulse_phase) * (0.022 if speaking else 0.014)
    sc = radius * (0.66 if draw_orbit else 0.90) * (1.0 + 0.075 * e + 0.04 * hv + breathe)

    def _pt(nx: float, ny: float) -> QPointF:
        return QPointF(cx + nx * sc, cy + ny * sc)

    left_poly = QPolygonF([
        _pt(0.0, -0.92),
        _pt(-0.88, 0.56),
        _pt(-0.78, 0.72),
        _pt(0.0, 0.40),
        _pt(0.0, 0.22),
        _pt(-0.46, 0.40),
        _pt(0.0, -0.40),
    ])
    right_poly = QPolygonF([
        _pt(0.0, -0.92),
        _pt(0.88, 0.56),
        _pt(0.78, 0.72),
        _pt(0.0, 0.40),
        _pt(0.0, 0.22),
        _pt(0.46, 0.40),
        _pt(0.0, -0.40),
    ])

    left_grad = QLinearGradient(_pt(-0.6, -0.9), _pt(0.0, 0.6))
    lc1 = QColor("#FFFFFF")
    lc1.setAlpha(int(250 * a))
    lc2 = QColor("#CCF4FF" if not muted else "#FFD6DE")
    lc2.setAlpha(int(242 * a))
    left_grad.setColorAt(0.0, lc1)
    left_grad.setColorAt(1.0, lc2)

    right_grad = QLinearGradient(_pt(0.0, -0.8), _pt(0.8, 0.7))
    rc1 = QColor("#AEEBFF" if not muted else "#FF9EB0")
    rc1.setAlpha(int(245 * a))
    rc2 = QColor(orb_c2 if (speaking or e > 0.2) else "#6EDCFF")
    rc2.setAlpha(int(240 * a))
    right_grad.setColorAt(0.0, rc1)
    right_grad.setColorAt(1.0, rc2)

    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(left_grad)
    p.drawPolygon(left_poly)
    p.setBrush(right_grad)
    p.drawPolygon(right_poly)

    # 4. Voice-Reactive Glowing Emerald-Cyan Heart Core Dot inside Delta "A"
    core_cy = cy + sc * 0.03
    dot_scale = 1.0 + 0.40 * e + 0.08 * math.sin(pulse_phase * 1.8) + 0.12 * hv
    dot_r = sc * 0.185 * dot_scale
    halo_r = dot_r * (2.5 + 1.1 * e)

    halo = QRadialGradient(QPointF(cx, core_cy), halo_r)
    hc0 = QColor(dot_c)
    hc0.setAlpha(int(min(245.0, (145.0 + 95.0 * e) * a)))
    hc1 = QColor(dot_c)
    hc1.setAlpha(int(min(130.0, (48.0 + 70.0 * e) * a)))
    hc2 = QColor(dot_c)
    hc2.setAlpha(0)
    halo.setColorAt(0.0, hc0)
    halo.setColorAt(0.45, hc1)
    halo.setColorAt(1.0, hc2)
    p.setBrush(halo)
    p.drawEllipse(QPointF(cx, core_cy), halo_r, halo_r)

    dot_grad = QLinearGradient(cx - dot_r, core_cy - dot_r, cx + dot_r, core_cy + dot_r)
    dc1 = QColor("#66FFB8" if not muted else "#FF8FA3")
    dc1.setAlpha(int(255 * a))
    dc2 = QColor(dot_c)
    dc2.setAlpha(int(255 * a))
    dot_grad.setColorAt(0.0, dc1)
    dot_grad.setColorAt(1.0, dc2)
    p.setBrush(dot_grad)
    p.drawEllipse(QPointF(cx, core_cy), dot_r, dot_r)

    if e > 0.18 and not muted:
        spark = QColor("#FFFFFF")
        spark.setAlpha(int(min(220.0, (e - 0.15) * 250.0 * a)))
        p.setBrush(spark)
        p.drawEllipse(QPointF(cx, core_cy), dot_r * 0.45, dot_r * 0.45)

    p.restore()


class OrbitalLogoWidget(QWidget):
    """Compact live interactive Option 3 Orbital Guardian Core emblem for the sidebar crest."""

    clicked = pyqtSignal()

    def __init__(self, size: int = 72, parent=None):
        super().__init__(parent)
        self._sz = max(36, int(size))
        self.setFixedSize(self._sz, self._sz)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("A.L.G.O.R.A Core -- Click to toggle voice listening or interrupt speech")

        self._state = "READY"
        self._muted = False
        self._audio_level = 0.0
        self._target_audio = 0.0
        self._speech_level = 0.0
        self._target_speech = 0.0
        self._phase = 0.0
        self._orbit_a = 0.0
        self._hover = False
        self._hover_amt = 0.0

        self._tmr = QTimer(self)
        self._tmr.timeout.connect(self._step)
        self._tmr.start(33)

    def stop_timer(self):
        if self._tmr.isActive():
            self._tmr.stop()

    def set_state(self, state: str):
        self._state = (state or "READY").upper()
        if self._state != "SPEAKING":
            self._target_speech = 0.0
        if self.isVisible():
            self.update()

    def set_muted(self, muted: bool):
        self._muted = bool(muted)
        if self.isVisible():
            self.update()

    def set_audio_level(self, level: float):
        lv = max(0.0, min(1.0, float(level)))
        self._target_audio = lv
        if lv > self._audio_level:
            self._audio_level = self._audio_level * 0.4 + lv * 0.6

    def set_speech_level(self, level: float):
        lv = max(0.0, min(1.0, float(level)))
        self._target_speech = lv
        if lv > self._speech_level:
            self._speech_level = self._speech_level * 0.42 + lv * 0.58

    def enterEvent(self, event):
        self._hover = True
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hover = False
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)

    def _step(self):
        if not self.isVisible():
            return
        self._audio_level = self._audio_level * 0.80 + self._target_audio * 0.20
        self._speech_level = self._speech_level * 0.78 + self._target_speech * 0.22
        self._target_speech *= 0.88
        self._hover_amt += ((1.0 if self._hover else 0.0) - self._hover_amt) * 0.22

        speaking = (self._state == "SPEAKING")
        energy = max(self._speech_level if speaking else 0.0, self._audio_level)
        if self._muted:
            spd = 0.08
        elif speaking:
            spd = 1.65 + energy * 1.6
        elif self._state in ("VOICE_DETECTED", "THINKING", "RECOGNIZING"):
            spd = 1.35 + energy * 1.2
        elif self._state == "LISTENING":
            spd = 0.95 + energy * 1.0
        else:
            spd = 0.35 + (0.45 * self._hover_amt)

        self._phase += 0.06 + 0.06 * spd
        self._orbit_a = (self._orbit_a - 0.55 * spd) % 360.0
        self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        speaking = (self._state == "SPEAKING") and not self._muted
        energy = max(self._speech_level if speaking else 0.0, self._audio_level)
        if speaking and energy < 0.14:
            energy = 0.14 + 0.12 * abs(math.sin(self._phase * 2.1))
        draw_orbital_guardian_mark(
            p,
            w / 2.0,
            h / 2.0,
            min(w, h) * 0.44,
            orbit_angle=self._orbit_a,
            energy=energy,
            pulse_phase=self._phase,
            state=self._state,
            speaking=speaking,
            muted=self._muted,
            hover=self._hover_amt,
            alpha=1.0,
            draw_orbit=True,
            show_ripples=True,
        )
        p.end()


class AlgoraReactorHUD(QWidget):
    """Uncluttered midnight-navy & electric-cyan concentric orbital HUD with interactive Option 3 core."""

    clicked = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._state = "READY"
        self._speaking = False
        self._muted = False
        self._audio_level = 0.0
        self._target_level = 0.0
        self._speech_level = 0.0
        self._target_speech = 0.0
        self._t = 0.0

        self._a1 = 0.0
        self._a2 = 0.0
        self._a3 = 0.0
        self._orbit_a = 0.0
        self._hover = False
        self._hover_amt = 0.0

        self._telemetry: dict = {}
        self._voice_name = "NABANITA"
        self._stt_mode = "AUTO"
        self._llm_name = "AUTO"

        self.setMinimumSize(280, 230)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("Click A.L.G.O.R.A Core to toggle voice listening (or interrupt speech)")
        self._tmr = QTimer(self)
        self._tmr.timeout.connect(self._step)
        self._tmr.start(33)

    @property
    def state(self) -> str:
        return self._state

    @state.setter
    def state(self, val: str):
        self._state = val or "READY"
        if self._state != "SPEAKING":
            self._target_speech = 0.0
        self.update()

    @property
    def speaking(self) -> bool:
        return self._speaking

    @speaking.setter
    def speaking(self, val: bool):
        self._speaking = bool(val)
        if not self._speaking:
            self._target_speech = 0.0
        self.update()

    @property
    def muted(self) -> bool:
        return self._muted

    @muted.setter
    def muted(self, val: bool):
        self._muted = bool(val)
        self.update()

    def set_audio_level(self, level: float):
        """Pulse outer reactor glow and arc brightness in real time from mic amplitude."""
        lv = max(0.0, min(1.0, float(level)))
        self._target_level = lv
        if lv > self._audio_level:
            self._audio_level = self._audio_level * 0.4 + lv * 0.6

    def set_speech_level(self, level: float):
        """Pulse inner Option 3 Orbital Core in real time from spoken TTS playback amplitude."""
        lv = max(0.0, min(1.0, float(level)))
        self._target_speech = lv
        if lv > self._speech_level:
            self._speech_level = self._speech_level * 0.42 + lv * 0.58

    def set_info(self, voice: str | None = None, stt: str | None = None, llm: str | None = None):
        if voice is not None:
            self._voice_name = voice.upper()
        if stt is not None:
            self._stt_mode = stt.upper()
        if llm is not None:
            self._llm_name = llm.upper()
        self.update()

    def update_telemetry(self, snap: dict):
        self._telemetry = snap or {}

    def enterEvent(self, event):
        self._hover = True
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hover = False
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)

    def stop_timer(self):
        if self._tmr.isActive():
            self._tmr.stop()

    def _step(self):
        if not self.isVisible():
            return
        self._t += 0.033
        if self._target_level > self._audio_level:
            self._audio_level = self._audio_level * 0.45 + self._target_level * 0.55
        else:
            self._audio_level = self._audio_level * 0.85 + self._target_level * 0.15

        if self._target_speech > self._speech_level:
            self._speech_level = self._speech_level * 0.42 + self._target_speech * 0.58
        else:
            self._speech_level = self._speech_level * 0.78 + self._target_speech * 0.22
        self._target_speech *= 0.88
        self._hover_amt += ((1.0 if self._hover else 0.0) - self._hover_amt) * 0.22

        peak_lvl = max(self._audio_level, self._speech_level if (self._speaking or self._state == "SPEAKING") else 0.0)
        if self._muted:
            spd = 0.08
        elif self._state == "VOICE_DETECTED" or peak_lvl > 0.12:
            spd = 1.6 + peak_lvl * 1.4
        elif self._state in ("SPEAKING", "THINKING", "RECOGNIZING") or self._speaking:
            spd = 1.8
        elif self._state == "LISTENING":
            spd = 1.15
        else:
            spd = 0.45 + 0.35 * self._hover_amt

        self._a1 = (self._a1 + 0.55 * spd) % 360
        self._a2 = (self._a2 - 0.42 * spd) % 360
        self._a3 = (self._a3 + 0.25 * spd) % 360
        self._orbit_a = (self._orbit_a - 0.68 * spd) % 360
        self.update()

    def _palette(self) -> tuple[str, str]:
        if self._muted:
            return C.OFF, C.OFF_DIM
        if self._state == "VOICE_DETECTED" or self._audio_level > 0.14:
            return "#7CF3FF", C.PRI
        if self._state == "LISTENING":
            return C.PRI, C.BLUE
        if self._state in ("THINKING", "RECOGNIZING"):
            return C.VIOLET, C.PRI
        if self._state == "SPEAKING" or self._speaking:
            return C.GREEN, C.PRI
        return C.PRI, C.BLUE

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        cx, cy = w / 2.0, h / 2.0 - 4.0
        max_r = min(w, h) * 0.46

        primary, secondary = self._palette()
        speaking_now = (self._state == "SPEAKING" or self._speaking) and not self._muted
        voice_energy = max(self._speech_level if speaking_now else 0.0, self._audio_level if not self._muted else 0.0)
        if speaking_now and voice_energy < 0.14:
            voice_energy = 0.14 + 0.10 * abs(math.sin(self._t * 6.5))
        level_boost = voice_energy
        pulse = 0.5 + 0.5 * math.sin(self._t * 3.0)

        # Ambient radial glow behind the A.L.G.O.R.A core
        halo_r = max_r * (1.06 + level_boost * 0.18 + pulse * 0.03 + 0.05 * self._hover_amt)
        grad = QRadialGradient(cx, cy, halo_r)
        grad.setColorAt(0.0, qcol(primary, int(68 + level_boost * 95 + 25 * self._hover_amt)))
        grad.setColorAt(0.45, qcol(secondary, int(30 + level_boost * 45)))
        grad.setColorAt(1.0, QColor(0, 0, 0, 0))
        p.fillRect(self.rect(), grad)

        # Ring 1: Outer thick segmented glowing cyan arcs
        r1 = max_r * (0.94 + level_boost * 0.03)
        rect1 = QRectF(cx - r1, cy - r1, r1 * 2, r1 * 2)
        p.setPen(QPen(qcol(secondary, 45), 2.0))
        p.drawEllipse(rect1)
        for deg in (12, 112, 205, 295):
            a = int((self._a1 + deg) * 16)
            span = int(62 * 16)
            p.setPen(QPen(qcol(primary, int(75 + level_boost * 80)), 8.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawArc(rect1, a, span)
            p.setPen(QPen(qcol(primary, 235), 3.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawArc(rect1, a, span)

        # Ring 2: Counter-rotating crisp azure technical arcs
        r2 = max_r * 0.80
        rect2 = QRectF(cx - r2, cy - r2, r2 * 2, r2 * 2)
        p.setPen(QPen(qcol(secondary, 115), 1.4, Qt.PenStyle.DashLine))
        p.drawEllipse(rect2)
        for deg in (0, 90, 180, 270):
            a = int((self._a2 + deg) * 16)
            p.setPen(QPen(qcol(primary, int(190 + level_boost * 65)), 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawArc(rect2, a, int(44 * 16))

        # Ring 3: Precision inner tick marks around the logo
        r_tick_in = max_r * 0.67
        r_tick_out = max_r * 0.72
        num_ticks = 48
        for i in range(num_ticks):
            ang = math.radians(i * (360.0 / num_ticks) + self._a3)
            major = (i % 4 == 0)
            alpha = 180 if major else 75
            if level_boost > 0.12 and major:
                alpha = 240
            p.setPen(QPen(qcol(primary, alpha), 1.6 if major else 1.0))
            p.drawLine(
                int(cx + math.cos(ang) * r_tick_in),
                int(cy + math.sin(ang) * r_tick_in),
                int(cx + math.cos(ang) * (r_tick_out + (2 if major else 0))),
                int(cy + math.sin(ang) * (r_tick_out + (2 if major else 0))),
            )

        # Subtle glowing inner ring enclosure
        r4 = max_r * 0.60
        rect4 = QRectF(cx - r4, cy - r4, r4 * 2, r4 * 2)
        p.setPen(QPen(qcol(primary, int(110 + level_boost * 95 + 35 * self._hover_amt)), 1.6))
        p.drawEllipse(rect4)

        # Center interactive Option 3 Orbital Guardian Core emblem
        core_r = max(24.0, r4 * 0.44)
        draw_orbital_guardian_mark(
            p,
            cx,
            cy - r4 * 0.24,
            core_r,
            orbit_angle=self._orbit_a,
            energy=voice_energy,
            pulse_phase=self._t * 3.0,
            state=self._state,
            speaking=speaking_now,
            muted=self._muted,
            hover=self._hover_amt,
            alpha=1.0,
            draw_orbit=True,
            show_ripples=True,
        )

        title_rect = QRectF(cx - r4, cy + r4 * 0.24, r4 * 2, 22)
        p.setPen(QColor(C.WHITE))
        tf = QFont(FONT_UI, max(10, int(max_r * 0.088)), QFont.Weight.Bold)
        tf.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 3.0)
        p.setFont(tf)
        p.drawText(title_rect, Qt.AlignmentFlag.AlignCenter, "A.L.G.O.R.A")

        sub_rect = QRectF(cx - max_r * 0.72, cy + r4 * 0.56, max_r * 1.44, 28)
        p.setPen(QColor(C.TEXT_MED))
        p.setFont(QFont(FONT_UI, 7))
        p.drawText(
            sub_rect,
            Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap,
            "Advanced Logic Guardian for\nOptimized Responsive Assistance",
        )
        p.end()


HexHudWidget = AlgoraReactorHUD
