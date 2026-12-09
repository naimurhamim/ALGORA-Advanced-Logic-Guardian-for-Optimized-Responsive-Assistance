# -*- coding: utf-8 -*-
"""
A.L.G.O.R.A 2.0 -- Midnight-Navy Glass Update Available Dialog (Zero Emojis)
Shows version comparison, GitHub Release changelog, SHA-256 status, live download progress,
and 1-click in-place Windows update actions.
"""

from __future__ import annotations

import threading
import webbrowser

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QTextBrowser,
    QVBoxLayout,
)

from config import is_frozen_app
from core.updater import UpdateInfo, download_update_setup
from ui.guidebook_dialog import format_help_tip
from ui.icons import svg_icon, svg_pixmap
from ui.qt_theme import C, FONT_MONO, FONT_UI, SCROLLBAR_CSS, TOOLTIP_CSS


def _fmt_mb(num_bytes: int) -> str:
    if num_bytes <= 0:
        return "Size unknown"
    mb = num_bytes / (1024 * 1024)
    return f"{mb:.1f} MB"


class UpdateAvailableDialog(QDialog):
    """Popup showing release notes, verification badge, optional live download, and Update action."""

    _prog_sig = pyqtSignal(int, int)
    _dl_done_sig = pyqtSignal(bool, str)

    def __init__(
        self,
        info: UpdateInfo,
        on_install_now=None,
        on_skip_version=None,
        is_frozen: bool | None = None,
        parent=None,
    ):
        super().__init__(parent)
        self.info = info
        self._on_install_now = on_install_now
        self._on_skip_version = on_skip_version
        self._is_frozen = is_frozen_app() if is_frozen is None else bool(is_frozen)
        self._cancel_ev = threading.Event()
        self._downloading = False

        self.setObjectName("AlgoraUpdateDialog")
        self.setWindowTitle(f"A.L.G.O.R.A Update — v{info.latest_version}")
        self.setMinimumSize(540, 440)
        self.resize(580, 490)
        self.setStyleSheet(
            f"""
            QDialog#AlgoraUpdateDialog {{
                background: {C.BG};
                color: {C.TEXT};
                border: 1px solid {C.BORDER_B};
            }}
            {TOOLTIP_CSS}
            """
        )

        self._prog_sig.connect(self._on_dl_progress)
        self._dl_done_sig.connect(self._on_dl_finished)

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 14, 16, 14)
        root.setSpacing(12)

        # Header Card
        hdr = QFrame()
        hdr.setStyleSheet(
            f"QFrame {{ background: {C.PANEL}; border: 1px solid {C.BORDER_B}; border-radius: 12px; }}"
        )
        hl = QHBoxLayout(hdr)
        hl.setContentsMargins(14, 12, 14, 12)
        hl.setSpacing(12)

        ico_wrap = QFrame()
        ico_wrap.setFixedSize(40, 40)
        ico_wrap.setStyleSheet(
            "QFrame { background: rgba(0, 212, 255, 26); border: 1px solid rgba(0, 212, 255, 95); border-radius: 10px; }"
        )
        iw = QVBoxLayout(ico_wrap)
        iw.setContentsMargins(0, 0, 0, 0)
        ico = QLabel()
        ico.setPixmap(svg_pixmap("download", C.PRI, 20))
        ico.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ico.setStyleSheet("background: transparent; border: none;")
        iw.addWidget(ico)
        hl.addWidget(ico_wrap)

        tcol = QVBoxLayout()
        tcol.setSpacing(4)
        self._title_lbl = QLabel()
        self._title_lbl.setFont(QFont(FONT_UI, 12, QFont.Weight.Bold))
        self._title_lbl.setStyleSheet(f"color: {C.WHITE}; background: transparent; border: none;")
        tcol.addWidget(self._title_lbl)

        pills_row = QHBoxLayout()
        pills_row.setSpacing(8)
        ver_lbl = QLabel(f"v{info.current_version}  ->  v{info.latest_version}")
        ver_lbl.setFont(QFont(FONT_MONO, 8, QFont.Weight.Bold))
        ver_lbl.setStyleSheet(
            f"color: {C.PRI}; background: rgba(0, 212, 255, 22); "
            "border: 1px solid rgba(0, 212, 255, 80); border-radius: 8px; padding: 2px 9px;"
        )
        pills_row.addWidget(ver_lbl)

        self._status_pill = QLabel()
        self._status_pill.setFont(QFont(FONT_MONO, 8, QFont.Weight.Bold))
        pills_row.addWidget(self._status_pill)
        pills_row.addStretch()
        tcol.addLayout(pills_row)
        hl.addLayout(tcol, stretch=1)
        root.addWidget(hdr)

        # Release Notes Section
        sec_lbl = QLabel("WHAT'S NEW IN THIS RELEASE")
        sec_lbl.setFont(QFont(FONT_UI, 8, QFont.Weight.Bold))
        sec_lbl.setStyleSheet(f"color: {C.GREEN}; background: transparent; letter-spacing: 0.6px;")
        root.addWidget(sec_lbl)

        self._notes_view = QTextBrowser()
        self._notes_view.setOpenExternalLinks(True)
        self._notes_view.setFont(QFont(FONT_UI, 9))
        self._notes_view.setStyleSheet(
            f"""
            QTextBrowser {{
                background: {C.DARK};
                color: {C.TEXT};
                border: 1px solid {C.BORDER};
                border-radius: 10px;
                padding: 10px 12px;
            }}
            {SCROLLBAR_CSS}
            """
        )
        notes_md = (info.notes or "").strip() or "New improvements, optimizations, and fixes included."
        self._notes_view.setMarkdown(notes_md)
        root.addWidget(self._notes_view, stretch=1)

        # Live Download Progress Row (hidden if setup already downloaded)
        self._dl_wrap = QFrame()
        self._dl_wrap.setStyleSheet("background: transparent; border: none;")
        dl_lay = QVBoxLayout(self._dl_wrap)
        dl_lay.setContentsMargins(0, 0, 0, 0)
        dl_lay.setSpacing(4)

        self._dl_status_lbl = QLabel("Downloading verified setup...")
        self._dl_status_lbl.setFont(QFont(FONT_MONO, 8))
        self._dl_status_lbl.setStyleSheet(f"color: {C.PRI}; background: transparent;")
        dl_lay.addWidget(self._dl_status_lbl)

        self._dl_bar = QProgressBar()
        self._dl_bar.setRange(0, 100)
        self._dl_bar.setValue(0)
        self._dl_bar.setTextVisible(False)
        self._dl_bar.setFixedHeight(8)
        self._dl_bar.setStyleSheet(
            f"""
            QProgressBar {{
                background: {C.BAR_BG};
                border: 1px solid {C.BORDER};
                border-radius: 4px;
            }}
            QProgressBar::chunk {{
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {C.PRI}, stop:1 {C.GREEN});
                border-radius: 4px;
            }}
            """
        )
        dl_lay.addWidget(self._dl_bar)
        self._dl_wrap.setVisible(False)
        root.addWidget(self._dl_wrap)

        # Data Preservation Note
        preserve_lbl = QLabel(
            "Privacy & Data Note: Your DPAPI API keys, Neural RL XP/weights, notes, and offline documents stay 100% preserved across updates."
        )
        preserve_lbl.setFont(QFont(FONT_UI, 8))
        preserve_lbl.setWordWrap(True)
        preserve_lbl.setStyleSheet(
            f"color: {C.TEXT_MED}; background: rgba(10, 26, 54, 175); "
            f"border: 1px solid {C.BORDER}; border-radius: 8px; padding: 7px 10px;"
        )
        root.addWidget(preserve_lbl)

        # Bottom Action Buttons
        act_row = QHBoxLayout()
        act_row.setSpacing(8)

        self._skip_btn = QPushButton(f"Skip v{info.latest_version}")
        self._skip_btn.setFixedHeight(32)
        self._skip_btn.setFont(QFont(FONT_UI, 8))
        self._skip_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._skip_btn.setToolTip(
            format_help_tip(
                "Skip This Release",
                f"Stops silent popups for v{info.latest_version}. You can still check manually anytime in Settings or About.",
                "Click only if you prefer waiting for a later version.",
            )
        )
        self._skip_btn.setStyleSheet(
            f"QPushButton {{ background: transparent; color: {C.TEXT_DIM}; border: 1px solid {C.BORDER}; border-radius: 7px; padding: 0 11px; }}"
            f"QPushButton:hover {{ color: {C.WHITE}; border-color: {C.BORDER_B}; }}"
        )
        self._skip_btn.clicked.connect(self._handle_skip)
        act_row.addWidget(self._skip_btn)

        self._later_btn = QPushButton("Remind Me Later")
        self._later_btn.setFixedHeight(32)
        self._later_btn.setFont(QFont(FONT_UI, 8, QFont.Weight.DemiBold))
        self._later_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._later_btn.setStyleSheet(
            f"QPushButton {{ background: {C.PANEL2}; color: {C.TEXT_MED}; border: 1px solid {C.BORDER}; border-radius: 7px; padding: 0 12px; }}"
            f"QPushButton:hover {{ color: {C.WHITE}; border-color: {C.PRI}; }}"
        )
        self._later_btn.clicked.connect(self.reject)
        act_row.addWidget(self._later_btn)

        act_row.addStretch()

        self._open_web_btn = QPushButton(" Release Page")
        self._open_web_btn.setIcon(svg_icon("external-link", C.PRI, 13))
        self._open_web_btn.setFixedHeight(32)
        self._open_web_btn.setFont(QFont(FONT_UI, 8, QFont.Weight.DemiBold))
        self._open_web_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._open_web_btn.setStyleSheet(
            f"QPushButton {{ background: {C.PANEL2}; color: {C.PRI}; border: 1px solid {C.BORDER_B}; border-radius: 7px; padding: 0 11px; }}"
            f"QPushButton:hover {{ border-color: {C.PRI}; color: {C.WHITE}; }}"
        )
        self._open_web_btn.clicked.connect(self._open_release_page)
        act_row.addWidget(self._open_web_btn)

        self._install_btn = QPushButton()
        self._install_btn.setFixedHeight(34)
        self._install_btn.setFont(QFont(FONT_UI, 9, QFont.Weight.Bold))
        self._install_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._install_btn.setStyleSheet(
            f"QPushButton {{ background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {C.PRI}, stop:1 {C.GREEN}); "
            f"color: #02111F; border: none; border-radius: 8px; padding: 0 16px; }}"
            f"QPushButton:disabled {{ background: {C.PANEL2}; color: {C.TEXT_DIM}; }}"
        )
        self._install_btn.clicked.connect(self._handle_primary_action)
        act_row.addWidget(self._install_btn)
        root.addLayout(act_row)

        self._sync_ui()

    def _sync_ui(self):
        ready = bool(self.info.local_setup_path)
        if ready:
            self._title_lbl.setText("Update Ready to Install")
            if self.info.sha256_verified:
                pill_txt = "Setup Downloaded & SHA-256 Verified"
                pill_fg, pill_bg, pill_bd = C.GREEN, "rgba(34, 229, 139, 22)", "rgba(34, 229, 139, 85)"
            else:
                pill_txt = "Setup Downloaded & Ready"
                pill_fg, pill_bg, pill_bd = C.PRI, "rgba(0, 212, 255, 22)", "rgba(0, 212, 255, 85)"
            self._install_btn.setIcon(svg_icon("zap", "#02111F", 14))
            self._install_btn.setText(" Update && Restart Now")
            self._install_btn.setEnabled(True)
        elif self.info.setup_url:
            self._title_lbl.setText("New Version Available")
            pill_txt = _fmt_mb(self.info.setup_size)
            pill_fg, pill_bg, pill_bd = C.ACC2, "rgba(245, 158, 11, 22)", "rgba(245, 158, 11, 85)"
            self._install_btn.setIcon(svg_icon("download", "#02111F", 14))
            self._install_btn.setText(" Download && Update")
            self._install_btn.setEnabled(not self._downloading)
        else:
            self._title_lbl.setText("New Version Available")
            pill_txt = "View on GitHub Releases"
            pill_fg, pill_bg, pill_bd = C.ACC, "rgba(56, 189, 248, 22)", "rgba(56, 189, 248, 80)"
            self._install_btn.setIcon(svg_icon("external-link", "#02111F", 14))
            self._install_btn.setText(" Open Release Page")
            self._install_btn.setEnabled(True)

        self._status_pill.setText(pill_txt)
        self._status_pill.setStyleSheet(
            f"color: {pill_fg}; background: {pill_bg}; border: 1px solid {pill_bd}; border-radius: 8px; padding: 2px 9px;"
        )

    def _open_release_page(self):
        if self.info.release_page_url:
            try:
                webbrowser.open(self.info.release_page_url)
            except Exception:
                pass

    def _handle_skip(self):
        self._cancel_ev.set()
        if callable(self._on_skip_version):
            self._on_skip_version(self.info.latest_version)
        self.reject()

    def _handle_primary_action(self):
        if self._downloading:
            return
        if self.info.local_setup_path:
            if callable(self._on_install_now):
                self._on_install_now(self.info)
            self.accept()
            return

        if not self.info.setup_url:
            self._open_release_page()
            return

        self._downloading = True
        self._cancel_ev.clear()
        self._dl_wrap.setVisible(True)
        self._dl_bar.setValue(0)
        self._dl_status_lbl.setText("Downloading verified setup package...")
        self._dl_status_lbl.setStyleSheet(f"color: {C.PRI}; background: transparent;")
        self._sync_ui()
        self._install_btn.setText(" Downloading...")
        self._install_btn.setEnabled(False)

        def _bg():
            ok, res = download_update_setup(
                self.info,
                on_progress=lambda d, t: self._prog_sig.emit(int(d), int(t)),
                cancel_event=self._cancel_ev,
            )
            self._dl_done_sig.emit(bool(ok), str(res))

        threading.Thread(target=_bg, daemon=True).start()

    def _on_dl_progress(self, downloaded: int, total: int):
        if total > 0:
            pct = max(0, min(100, int(downloaded * 100 / total)))
            self._dl_bar.setValue(pct)
            self._dl_status_lbl.setText(
                f"Downloading setup... {pct}% ({_fmt_mb(downloaded)} / {_fmt_mb(total)})"
            )
        else:
            self._dl_status_lbl.setText(f"Downloading setup... {_fmt_mb(downloaded)}")

    def _on_dl_finished(self, ok: bool, res: str):
        self._downloading = False
        if ok:
            self._dl_bar.setValue(100)
            self._dl_status_lbl.setText(
                "Download complete & SHA-256 verified." if self.info.sha256_verified else "Download complete."
            )
            self._dl_status_lbl.setStyleSheet(f"color: {C.GREEN}; background: transparent;")
            self._sync_ui()
            if callable(self._on_install_now):
                self._on_install_now(self.info)
            self.accept()
        else:
            self._dl_status_lbl.setText(f"[FAIL] {res}")
            self._dl_status_lbl.setStyleSheet(f"color: {C.RED}; background: transparent;")
            self._sync_ui()

    def closeEvent(self, event):
        self._cancel_ev.set()
        super().closeEvent(event)
