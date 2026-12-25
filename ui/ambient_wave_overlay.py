# -*- coding: utf-8 -*-
"""
A.L.G.O.R.A 2.0 -- Bottom-Right 3D Jarvis-Style Holographic Desktop Sphere
Transparent, non-activating, 100% click-through 3D holographic core floating cleanly in the
bottom-right corner whenever the user leaves or minimizes ALGORA:
- Electric Cyan / Azure normally while ready or listening
- Smooth transition to Jarvis Holographic Gold while speaking
- Real-time volume/RMS expansion & contraction ("facial expression" reactivity) synced to TTS & mic
(Zero Emojis)
"""

import math
import sys

from PyQt6.QtCore import QPointF, QRect, QRectF, Qt, QTimer
from PyQt6.QtGui import (
    QColor,
    QFont,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)
from PyQt6.QtWidgets import QApplication, QWidget

from ui.hex_hud import draw_orbital_guardian_mark
from ui.qt_theme import FONT_UI


def should_show_ambient_overlay(
    *,
    window_active: bool,
    window_minimized: bool,
    window_visible: bool,
    enabled: bool,
    closing: bool,
    window_shown_once: bool = True,
) -> bool:
    """Return True when the ambient desktop hologram should be visible to the user."""
    if closing or not enabled or not window_shown_once:
        return False
    if window_visible and not window_minimized and window_active:
        return False
    return True


# State -> (hot_core_hex, primary_hex, deep_hex, base_scale, spin_speed, micro_label)
_STATE_PALETTES: dict[str, tuple[str, str, str, float, float, str]] = {
    "READY": ("#7CF3FF", "#00D4FF", "#0077CC", 0.78, 0.65, "ALGORA  READY"),
    "LISTENING": ("#B8F9FF", "#00E5FF", "#0095D9", 0.88, 1.15, "ALGORA  LISTENING"),
    "VOICE_DETECTED": ("#E0FFFF", "#22E58B", "#00D4FF", 1.00, 1.75, "ALGORA  HEARING"),
    "RECOGNIZING": ("#E0F2FE", "#38BDF8", "#2563EB", 0.92, 1.50, "ALGORA  RECOGNIZING"),
    "THINKING": ("#E9D5FF", "#A855F7", "#00D4FF", 0.95, 1.95, "ALGORA  THINKING"),
    "SPEAKING": ("#FFF3B0", "#FFB020", "#FF6B00", 0.96, 1.55, "ALGORA  SPEAKING"),
    "MUTED": ("#FDA4AF", "#F43F5E", "#64748B", 0.70, 0.35, "ALGORA  MUTED"),
}


def _lerp_color(cur: QColor, target: QColor, t: float) -> QColor:
    return QColor(
        int(round(cur.red() + (target.red() - cur.red()) * t)),
        int(round(cur.green() + (target.green() - cur.green()) * t)),
        int(round(cur.blue() + (target.blue() - cur.blue()) * t)),
    )


def _rot_proj_3d(x: float, y: float, z: float, rx: float, ry: float, rz: float) -> tuple[float, float, float]:
    """Rotate 3D point by (rx, ry, rz) and apply subtle perspective foreshortening."""
    cx, sx = math.cos(rx), math.sin(rx)
    y1, z1 = y * cx - z * sx, y * sx + z * cx

    cy, sy = math.cos(ry), math.sin(ry)
    x2, z2 = x * cy + z1 * sy, -x * sy + z1 * cy

    cz, sz = math.cos(rz), math.sin(rz)
    x3, y3 = x2 * cz - y1 * sz, x2 * sz + y1 * cz

    persp = 2.7 / max(1.3, 2.7 - z2 * 0.65)
    return x3 * persp, y3 * persp, z2


def _fibonacci_sphere(n: int) -> tuple[tuple[float, float, float], ...]:
    pts: list[tuple[float, float, float]] = []
    golden = math.pi * (3.0 - math.sqrt(5.0))
    for i in range(n):
        y = 1.0 - (i / max(1, n - 1)) * 2.0
        r = math.sqrt(max(0.0, 1.0 - y * y))
        theta = golden * i
        pts.append((math.cos(theta) * r, y, math.sin(theta) * r))
    return tuple(pts)


class AmbientWaveOverlay(QWidget):
    """Transparent, non-activating, click-through 3D Jarvis holographic energy sphere."""

    _OVERLAY_SIZE = 224
    _SPHERE_NODES = _fibonacci_sphere(36)

    # 3D orbital gyro rings: (radius_ratio, rx0, ry0, rz0, spin_x, spin_y, spin_z, seg_count, gap_frac, width)
    _ORBITAL_RINGS = (
        (1.00, 1.08, 0.28, 0.10, 0.18, 0.85, 0.35, 5, 0.24, 1.8),
        (0.90, -0.82, 0.55, 0.45, -0.22, -0.70, 0.50, 4, 0.28, 1.6),
        (0.79, 0.42, -0.96, 0.20, 0.30, 0.55, -0.90, 6, 0.30, 1.4),
        (0.67, -0.35, 0.25, -0.60, 0.12, -1.15, 0.75, 3, 0.22, 1.5),
    )

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowDoesNotAcceptFocus
            | Qt.WindowType.WindowTransparentForInput
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

        self._state = "READY"
        self._muted = False
        self._audio_level = 0.0
        self._target_level = 0.0
        self._speech_level = 0.0
        self._target_speech_level = 0.0
        self._phase = 0.0
        self._vis_alpha = 0.0
        self._target_alpha = 0.0
        self._target_visible = False

        c1, c2, c3, base_scale, base_spd, lbl = _STATE_PALETTES["READY"]
        self._tgt_c1 = QColor(c1)
        self._tgt_c2 = QColor(c2)
        self._tgt_c3 = QColor(c3)
        self._cur_c1 = QColor(c1)
        self._cur_c2 = QColor(c2)
        self._cur_c3 = QColor(c3)
        self._cur_scale = base_scale
        self._tgt_scale = base_scale
        self._cur_speed = base_spd
        self._tgt_speed = base_spd
        self._label = lbl

        self._tmr = QTimer(self)
        self._tmr.timeout.connect(self._step)
        self.sync_geometry()

    def _apply_win32_clickthrough(self):
        """Ensure Windows extended styles enforce layered click-through and no-activate behavior."""
        if sys.platform != "win32":
            return
        app = QApplication.instance()
        if app is not None and app.platformName().lower() in ("offscreen", "minimal"):
            return
        try:
            import ctypes
            from ctypes import wintypes

            hwnd = int(self.winId())
            if not hwnd:
                return
            user32 = ctypes.windll.user32
            user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
            user32.GetWindowLongW.restype = ctypes.c_long
            user32.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_long]
            user32.SetWindowLongW.restype = ctypes.c_long

            GWL_EXSTYLE = -20
            WS_EX_TRANSPARENT = 0x00000020
            WS_EX_TOOLWINDOW = 0x00000080
            WS_EX_LAYERED = 0x00080000
            WS_EX_NOACTIVATE = 0x08000000

            style = user32.GetWindowLongW(wintypes.HWND(hwnd), GWL_EXSTYLE)
            desired = style | WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE
            if desired != style:
                user32.SetWindowLongW(wintypes.HWND(hwnd), GWL_EXSTYLE, desired)
        except Exception:
            pass

    def showEvent(self, event):
        super().showEvent(event)
        self._apply_win32_clickthrough()
        try:
            app_inst = QApplication.instance()
            if app_inst is not None and app_inst.platformName().lower() not in ("offscreen", "minimal"):
                from core.desktop_engine import exclude_window_from_capture

                exclude_window_from_capture(int(self.winId()))
        except Exception:
            pass

    def sync_geometry(self):
        """Place the 3D holographic core cleanly in the bottom-right corner above the taskbar."""
        screen = QApplication.primaryScreen()
        avail = screen.availableGeometry() if screen is not None else QRect(0, 0, 1280, 720)
        sz = self._OVERLAY_SIZE
        self.setGeometry(avail.right() - sz - 16, avail.bottom() - sz - 12, sz, sz)

    def set_state(self, state: str):
        eff = "MUTED" if self._muted else (state or "READY").upper()
        self._state = eff
        c1, c2, c3, base_scale, base_spd, lbl = _STATE_PALETTES.get(eff, _STATE_PALETTES["READY"])
        self._tgt_c1 = QColor(c1)
        self._tgt_c2 = QColor(c2)
        self._tgt_c3 = QColor(c3)
        self._tgt_scale = base_scale
        self._tgt_speed = base_spd
        self._label = lbl
        if eff != "SPEAKING":
            self._target_speech_level = 0.0
        if self.isVisible():
            self.update()

    def set_muted(self, muted: bool):
        self._muted = bool(muted)
        if self._muted:
            self.set_state("MUTED")

    def set_audio_level(self, level: float):
        """Set live microphone input amplitude (0.0..1.0)."""
        lv = max(0.0, min(1.0, float(level)))
        self._target_level = lv
        if lv > self._audio_level:
            self._audio_level = self._audio_level * 0.4 + lv * 0.6

    def set_speech_level(self, level: float):
        """Set live TTS playback RMS amplitude (0.0..1.0) for Jarvis-style speech reactivity."""
        lv = max(0.0, min(1.0, float(level)))
        self._target_speech_level = lv
        if lv > self._speech_level:
            self._speech_level = self._speech_level * 0.42 + lv * 0.58

    def appear(self):
        """Show holographic sphere smoothly without stealing window focus."""
        self._target_visible = True
        self._target_alpha = 1.0
        if self._vis_alpha < 0.25:
            self._vis_alpha = 0.25
        self.sync_geometry()
        if not self.isVisible():
            self.show()
        if not self._tmr.isActive():
            self._tmr.start(33)

    def disappear(self, immediate: bool = False):
        """Fade out and stop animation timer completely (0% CPU while inside ALGORA)."""
        self._target_visible = False
        self._target_alpha = 0.0
        if immediate:
            self._vis_alpha = 0.0
            if self._tmr.isActive():
                self._tmr.stop()
            if self.isVisible():
                self.hide()
        elif self.isVisible() and not self._tmr.isActive():
            self._tmr.start(33)

    def stop_timer(self):
        self.disappear(immediate=True)

    def _step(self):
        self._phase += 0.033 * self._cur_speed
        self._cur_c1 = _lerp_color(self._cur_c1, self._tgt_c1, 0.22)
        self._cur_c2 = _lerp_color(self._cur_c2, self._tgt_c2, 0.22)
        self._cur_c3 = _lerp_color(self._cur_c3, self._tgt_c3, 0.22)
        self._cur_scale += (self._tgt_scale - self._cur_scale) * 0.20
        self._cur_speed += (self._tgt_speed - self._cur_speed) * 0.18

        if self._target_level > self._audio_level:
            self._audio_level = self._audio_level * 0.45 + self._target_level * 0.55
        else:
            self._audio_level *= 0.86
            self._target_level *= 0.84

        if self._target_speech_level > self._speech_level:
            self._speech_level = self._speech_level * 0.38 + self._target_speech_level * 0.62
        else:
            self._speech_level *= 0.78
            if self._target_speech_level == 0.0 and self._speech_level < 0.01:
                self._speech_level = 0.0

        self._vis_alpha += (self._target_alpha - self._vis_alpha) * 0.22
        if not self._target_visible and self._vis_alpha <= 0.01:
            self._vis_alpha = 0.0
            if self._tmr.isActive():
                self._tmr.stop()
            if self.isVisible():
                self.hide()
            return
        self.update()

    def _effective_voice_energy(self) -> float:
        if self._state == "SPEAKING":
            return max(0.06, min(1.0, max(self._speech_level, self._target_speech_level * 0.55)))
        if self._state in ("LISTENING", "VOICE_DETECTED"):
            floor = 0.10 if self._state == "LISTENING" else 0.24
            return max(floor, min(1.0, self._audio_level))
        if self._state in ("THINKING", "RECOGNIZING"):
            return 0.20 + 0.08 * math.sin(self._phase * 2.6)
        if self._state == "MUTED":
            return 0.03
        return 0.08 + 0.03 * math.sin(self._phase * 1.4)

    def _effective_scale(self) -> float:
        energy = self._effective_voice_energy()
        return max(0.65, min(1.42, self._cur_scale + energy * 0.40))

    def _draw_3d_ring(
        self,
        p: QPainter,
        cx: float,
        cy: float,
        radius: float,
        rx: float,
        ry: float,
        rz: float,
        seg_count: int,
        gap_frac: float,
        width: float,
        col: QColor,
        alpha: float,
    ):
        pts_per_arc = 14
        step_ang = (2.0 * math.pi) / seg_count
        arc_span = step_ang * (1.0 - gap_frac)

        for seg in range(seg_count):
            a0 = seg * step_ang
            pts: list[tuple[float, float, float]] = []
            z_sum = 0.0
            for j in range(pts_per_arc + 1):
                ang = a0 + (j / pts_per_arc) * arc_span
                px, py, pz = _rot_proj_3d(math.cos(ang), math.sin(ang), 0.0, rx, ry, rz)
                pts.append((cx + px * radius, cy + py * radius, pz))
                z_sum += pz
            z_avg = z_sum / (pts_per_arc + 1)
            depth = max(0.32, min(1.0, 0.66 + 0.34 * z_avg))

            path = QPainterPath()
            path.moveTo(pts[0][0], pts[0][1])
            for sx, sy, _ in pts[1:]:
                path.lineTo(sx, sy)

            glow_c = QColor(col)
            glow_c.setAlpha(int(min(130, 72 * depth * alpha)))
            p.setPen(QPen(glow_c, width * 3.1, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(path)

            core_c = QColor(col).lighter(115 if z_avg > 0.0 else 100)
            core_c.setAlpha(int(min(245, 225 * depth * alpha)))
            p.setPen(QPen(core_c, width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            p.drawPath(path)

            # End-cap node accent
            if depth > 0.55:
                cap_c = QColor(self._cur_c1)
                cap_c.setAlpha(int(210 * depth * alpha))
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(cap_c)
                p.drawEllipse(QPointF(pts[-1][0], pts[-1][1]), width * 1.05, width * 1.05)

    def paintEvent(self, event):
        alpha = max(0.0, min(1.0, self._vis_alpha))
        if alpha <= 0.005:
            return

        w = max(96, self.width())
        h = max(96, self.height())
        cx = w * 0.5
        cy = h * 0.46
        scale = self._effective_scale()
        energy = self._effective_voice_energy()
        R = min(w, h) * 0.275 * scale
        ph = self._phase

        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        # Pass 1: Volumetric outer spherical glow (strictly inside widget bounds so corners stay alpha=0)
        halo_r = min(min(cx, cy) - 4.0, R * 1.24)
        rad = QRadialGradient(QPointF(cx, cy), halo_r)
        g_hot = QColor(self._cur_c1)
        g_hot.setAlpha(int((75 + 65 * energy) * alpha))
        g_mid = QColor(self._cur_c2)
        g_mid.setAlpha(int((42 + 38 * energy) * alpha))
        g_deep = QColor(self._cur_c3)
        g_deep.setAlpha(int(16 * alpha))
        g_zero = QColor(self._cur_c3)
        g_zero.setAlpha(0)
        rad.setColorAt(0.0, g_hot)
        rad.setColorAt(0.32, g_mid)
        rad.setColorAt(0.70, g_deep)
        rad.setColorAt(1.0, g_zero)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(rad)
        p.drawEllipse(QPointF(cx, cy), halo_r, halo_r)

        # Pass 2: 3D tilted concentric holographic orbital gyro shells
        for idx, (r_ratio, rx0, ry0, rz0, sx, sy, sz, segs, gap, lw) in enumerate(self._ORBITAL_RINGS):
            shell_r = R * r_ratio * (0.94 + 0.08 * energy)
            col = self._cur_c2 if idx % 2 == 0 else self._cur_c1
            self._draw_3d_ring(
                p,
                cx,
                cy,
                shell_r,
                rx0 + ph * sx,
                ry0 + ph * sy,
                rz0 + ph * sz,
                segs,
                gap,
                lw,
                col,
                alpha,
            )

        # Pass 3: Radiating holographic energy crown & voice spikes (expands outward on spoken audio)
        n_spikes = 44
        for i in range(n_spikes):
            ang = (2.0 * math.pi * i / n_spikes) + ph * 0.22
            harm = 0.5 + 0.5 * math.sin(i * 2.1 + ph * 3.8) * math.cos(i * 0.9 - ph * 2.1)
            r_in = R * (0.52 + 0.08 * (i % 3))
            r_out = R * min(1.08, 0.80 + energy * (0.14 + 0.16 * harm))
            x1 = cx + math.cos(ang) * r_in
            y1 = cy + math.sin(ang) * r_in
            x2 = cx + math.cos(ang) * r_out
            y2 = cy + math.sin(ang) * r_out

            sp_c = QColor(self._cur_c1 if harm > 0.6 else self._cur_c2)
            sp_c.setAlpha(int((55 + 145 * energy * harm) * alpha))
            p.setPen(QPen(sp_c, 1.35 if harm > 0.65 else 0.95, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawLine(QPointF(x1, y1), QPointF(x2, y2))

            if harm > 0.62 and (i % 2 == 0):
                tip_c = QColor(self._cur_c1)
                tip_c.setAlpha(int((115 + 115 * energy) * alpha))
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(tip_c)
                p.drawEllipse(QPointF(x2, y2), 1.5 + 1.0 * energy, 1.5 + 1.0 * energy)

        # Pass 4: Fast counter-rotating inner gyro rings & incandescent spherical plasma core
        self._draw_3d_ring(p, cx, cy, R * 0.50, ph * 1.4, 0.75 + ph * 0.9, -ph * 0.8, 3, 0.26, 1.5, self._cur_c1, alpha)
        self._draw_3d_ring(p, cx, cy, R * 0.37, -ph * 1.7, -0.65 + ph * 1.2, ph * 1.1, 2, 0.20, 1.7, self._cur_c2, alpha)

        core_r = R * (0.28 + 0.12 * energy)
        core_grad = QRadialGradient(QPointF(cx, cy), core_r)
        c_white = QColor("#FFFFFF")
        c_white.setAlpha(int((210 + 45 * energy) * alpha))
        c_inner = QColor(self._cur_c1)
        c_inner.setAlpha(int((195 + 50 * energy) * alpha))
        c_mid_core = QColor(self._cur_c2)
        c_mid_core.setAlpha(int(120 * alpha))
        c_outer_core = QColor(self._cur_c3)
        c_outer_core.setAlpha(0)
        core_grad.setColorAt(0.0, c_white)
        core_grad.setColorAt(0.28, c_inner)
        core_grad.setColorAt(0.62, c_mid_core)
        core_grad.setColorAt(1.0, c_outer_core)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(core_grad)
        p.drawEllipse(QPointF(cx, cy), core_r, core_r)

        draw_orbital_guardian_mark(
            p,
            cx,
            cy,
            R * 0.44,
            orbit_angle=ph * 28.0,
            energy=energy,
            pulse_phase=ph * 2.2,
            state=self._state,
            speaking=(self._state == "SPEAKING"),
            muted=self._muted,
            alpha=alpha * 0.92,
            draw_orbit=False,
            show_ripples=False,
        )

        # Pass 5: Orbiting 3D neural hologram particles & close-range front-hemisphere links
        rx_n, ry_n, rz_n = ph * 0.45, ph * 0.70, ph * 0.25
        node_r = R * (0.76 + 0.26 * energy)
        proj_nodes: list[tuple[float, float, float]] = []
        for idx, (nx, ny, nz) in enumerate(self._SPHERE_NODES):
            jx, jy, jz = _rot_proj_3d(nx, ny, nz, rx_n + (idx % 3) * 0.04, ry_n, rz_n)
            proj_nodes.append((cx + jx * node_r, cy + jy * node_r, jz))
        proj_nodes.sort(key=lambda it: it[2])

        front = [(x, y, z) for (x, y, z) in proj_nodes if z > 0.15]
        for i in range(len(front)):
            x1, y1, _ = front[i]
            for j in range(i + 1, min(i + 5, len(front))):
                x2, y2, _ = front[j]
                if (x1 - x2) ** 2 + (y1 - y2) ** 2 < (R * 0.42) ** 2:
                    lc = QColor(self._cur_c1)
                    lc.setAlpha(int(58 * alpha))
                    p.setPen(QPen(lc, 0.85))
                    p.drawLine(QPointF(x1, y1), QPointF(x2, y2))

        for x, y, z in proj_nodes:
            depth = max(0.28, min(1.0, 0.62 + 0.38 * z))
            dot_c = QColor(self._cur_c1 if z > 0.0 else self._cur_c2)
            dot_c.setAlpha(int((145 + 90 * energy) * depth * alpha))
            dot_sz = (1.1 + 1.3 * depth) * (0.9 + 0.3 * energy)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(dot_c)
            p.drawEllipse(QPointF(x, y), dot_sz, dot_sz)

        # Pass 6: Subtle backgroundless state whisper below the 3D sphere
        lbl_font = QFont(FONT_UI, 7, QFont.Weight.DemiBold)
        lbl_font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.8)
        p.setFont(lbl_font)
        lbl_rect = QRectF(0.0, h - 22.0, float(w), 16.0)

        p.setPen(QColor(4, 11, 24, int(195 * alpha)))
        p.drawText(lbl_rect.translated(0.0, 1.0), Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter, self._label)

        ink = QColor(self._cur_c1).lighter(115)
        ink.setAlpha(int(215 * alpha))
        p.setPen(ink)
        p.drawText(lbl_rect, Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter, self._label)
        p.end()
