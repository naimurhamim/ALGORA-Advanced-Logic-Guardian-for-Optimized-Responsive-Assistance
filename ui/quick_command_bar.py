# -*- coding: utf-8 -*-
"""
A.L.G.O.R.A 2.0 -- Floating Spotlight Quick Command Bar & Win32 Global Hotkey Filter
Lets users invoke ALGORA from any app via Alt+Space (with Ctrl+Shift+Space fallback)
for instant text, voice, or Screen Vision commands without opening the full dashboard.
(Zero Emojis)
"""

import ctypes
from ctypes import wintypes
import sys
from typing import Callable

from PyQt6.QtCore import QAbstractNativeEventFilter, QEvent, QSize, QStringListModel, Qt, QTimer
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import (
    QApplication,
    QCompleter,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ui.icons import mark_pixmap, svg_icon
from ui.qt_theme import C, FONT_UI


def attach_command_completer(line_edit: QLineEdit, parent=None) -> QCompleter:
    """Attach or refresh a dark-themed zero-latency command/word prediction QCompleter."""
    suggestions: list[str] = []
    try:
        from core.speech_corrector import get_command_suggestions
        suggestions = get_command_suggestions()
    except Exception:
        suggestions = []

    comp = line_edit.completer()
    if comp is None:
        comp = QCompleter(suggestions, parent or line_edit)
        comp.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        comp.setFilterMode(Qt.MatchFlag.MatchContains)
        comp.setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
        comp.setMaxVisibleItems(7)
        popup = comp.popup()
        if popup is not None:
            popup.setFont(QFont(FONT_UI, 9))
            popup.setStyleSheet(
                f"QListView {{ background: {C.PANEL}; color: {C.WHITE}; "
                f"border: 1px solid {C.BORDER_B}; border-radius: 6px; padding: 3px; }}"
                f"QListView::item {{ padding: 4px 8px; border-radius: 4px; }}"
                f"QListView::item:selected {{ background: {C.PRI_GHO}; color: {C.PRI}; }}"
            )
        line_edit.setCompleter(comp)
    else:
        comp.setModel(QStringListModel(suggestions, comp))
    return comp


def is_screen_vision_command(text: str) -> bool:
    """Return True when the command inspects the user's current screen so overlay bars hide first."""
    low = (text or "").strip().lower()
    if not low:
        return False
    return any(
        tok in low
        for tok in (
            "screen",
            "স্ক্রিন",
            "এরর",
            "error",
            "bug",
            "traceback",
            "কী দেখাচ্ছে",
            "কি দেখাচ্ছে",
            "কী চলছে",
            "কি চলছে",
            "এই কোডে",
        )
    )


class GlobalHotkeyManager(QAbstractNativeEventFilter):
    """Lightweight Win32 RegisterHotKey listener for Alt+Space (fallback Ctrl+Shift+Space)."""

    _WM_HOTKEY = 0x0312
    _MOD_ALT = 0x0001
    _MOD_CONTROL = 0x0002
    _MOD_SHIFT = 0x0004
    _MOD_NOREPEAT = 0x4000
    _VK_SPACE = 0x20

    def __init__(self, on_trigger: Callable[[], None], hotkey_id: int = 0xA160):
        super().__init__()
        self._on_trigger = on_trigger
        self._hotkey_id = int(hotkey_id)
        self._registered = False
        self._installed = False
        self.bound_label = "Alt+Space"

    def start(self) -> str:
        """Register the system-wide hotkey; safely no-ops in headless/non-Win32 environments."""
        app = QApplication.instance()
        if sys.platform != "win32" or (app is not None and app.platformName().lower() in ("offscreen", "minimal")):
            self.bound_label = "Alt+Space (headless)"
            return self.bound_label

        try:
            user32 = ctypes.windll.user32
            user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
            user32.RegisterHotKey.restype = wintypes.BOOL
            user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
            user32.UnregisterHotKey.restype = wintypes.BOOL

            candidates = (
                (self._MOD_ALT | self._MOD_NOREPEAT, self._VK_SPACE, "Alt+Space"),
                (self._MOD_CONTROL | self._MOD_SHIFT | self._MOD_NOREPEAT, self._VK_SPACE, "Ctrl+Shift+Space"),
            )
            for mods, vk, label in candidates:
                if user32.RegisterHotKey(None, self._hotkey_id, mods, vk):
                    self._registered = True
                    self.bound_label = label
                    if app is not None:
                        app.installNativeEventFilter(self)
                        self._installed = True
                    return self.bound_label
        except Exception:
            pass

        self.bound_label = "Tray Menu"
        return self.bound_label

    def nativeEventFilter(self, eventType, message):
        try:
            if eventType in (b"windows_generic_MSG", "windows_generic_MSG") and message is not None:
                msg = wintypes.MSG.from_address(int(message))
                if msg.message == self._WM_HOTKEY and int(msg.wParam) == self._hotkey_id:
                    QTimer.singleShot(0, self._on_trigger)
                    return True, 0
        except Exception:
            pass
        return False, 0

    def stop(self):
        app = QApplication.instance()
        if self._installed and app is not None:
            try:
                app.removeNativeEventFilter(self)
            except Exception:
                pass
            self._installed = False
        if self._registered and sys.platform == "win32":
            try:
                ctypes.windll.user32.UnregisterHotKey(None, self._hotkey_id)
            except Exception:
                pass
            self._registered = False


class QuickCommandBar(QWidget):
    """Floating Spotlight/Raycast-style command bar centered cleanly near the top of the screen."""

    _BAR_WIDTH = 650

    def __init__(
        self,
        on_command: Callable[[str], None],
        on_toggle_mic: Callable[[], None] | None = None,
        on_open_main: Callable[[], None] | None = None,
        parent=None,
    ):
        super().__init__(parent)
        self._on_command = on_command
        self._on_toggle_mic = on_toggle_mic
        self._on_open_main = on_open_main
        self._hotkey_label = "Alt+Space"
        self._listening = False

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setFixedWidth(self._BAR_WIDTH)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(6, 6, 6, 6)
        outer.setSpacing(0)

        shell = QFrame()
        shell.setObjectName("QuickShell")
        shell.setStyleSheet(
            f"QFrame#QuickShell {{ background: rgba(6, 17, 36, 244); "
            f"border: 1.5px solid {C.PRI}; border-radius: 16px; }}"
        )
        lay = QVBoxLayout(shell)
        lay.setContentsMargins(14, 12, 14, 10)
        lay.setSpacing(8)

        # Row 1: Emblem + Command Input + Vision + Mic + Expand Main
        row1 = QHBoxLayout()
        row1.setSpacing(8)

        emblem = QLabel()
        emblem.setPixmap(mark_pixmap(26))
        emblem.setFixedSize(28, 28)
        emblem.setAlignment(Qt.AlignmentFlag.AlignCenter)
        emblem.setStyleSheet("background: transparent; border: none;")
        row1.addWidget(emblem)

        self._inp = QLineEdit()
        self._inp.setPlaceholderText("Ask ALGORA anything or run a command... (Enter to send, Esc to close)")
        self._inp.setFixedHeight(36)
        self._inp.setFont(QFont(FONT_UI, 10))
        self._inp.setStyleSheet(
            f"QLineEdit {{ background: {C.DARK}; color: {C.WHITE}; border: 1px solid {C.BORDER_B}; "
            f"border-radius: 10px; padding: 0 12px; }}"
            f"QLineEdit:focus {{ border-color: {C.PRI}; background: {C.PANEL}; }}"
        )
        self._inp.returnPressed.connect(self._submit)
        attach_command_completer(self._inp, parent=self)
        row1.addWidget(self._inp, stretch=1)

        self._vision_btn = self._make_icon_btn("eye", "Analyze current screen with Vision AI", self._trigger_screen_vision)
        row1.addWidget(self._vision_btn)

        self._mic_btn = self._make_icon_btn("mic", "Toggle Voice Listening", self._handle_mic)
        row1.addWidget(self._mic_btn)

        self._open_btn = self._make_icon_btn("maximize-2", "Open Full ALGORA Window", self._handle_open_main)
        row1.addWidget(self._open_btn)

        lay.addLayout(row1)

        # Row 2: Quick Action Chips
        chips = QHBoxLayout()
        chips.setSpacing(6)
        for label, cmd, force_screen in (
            ("Analyze Screen", "আমার স্ক্রিন দেখে হেল্প করো", True),
            ("Fix Screen Error", "আমার স্ক্রিনে কী এরর আছে দেখো এবং সমাধান বলো", True),
            ("Pending Tasks", "আজকে কি কি টাস্ক আছে বাকি", False),
            ("Free GPU", "free gpu", False),
            ("Coding Mode", "coding mode চালু করো", False),
        ):
            chip = QPushButton(label)
            chip.setFixedHeight(24)
            chip.setFont(QFont(FONT_UI, 8))
            chip.setCursor(Qt.CursorShape.PointingHandCursor)
            chip.setStyleSheet(
                f"QPushButton {{ background: {C.PANEL}; color: {C.TEXT_MED}; "
                f"border: 1px solid {C.BORDER}; border-radius: 6px; padding: 0 9px; }}"
                f"QPushButton:hover {{ border-color: {C.PRI}; color: {C.WHITE}; background: {C.PRI_GHO}; }}"
            )
            chip.clicked.connect(
                lambda _c, c=cmd, fs=force_screen: self._submit(text_override=c, force_screen_delay=fs)
            )
            chips.addWidget(chip)
        chips.addStretch()
        lay.addLayout(chips)

        # Row 3: Compact Hotkey / Latest Reply Status Strip
        self._status_lbl = QLabel(f"Hotkey: {self._hotkey_label}  |  Esc to close")
        self._status_lbl.setFont(QFont(FONT_UI, 8))
        self._status_lbl.setStyleSheet(f"color: {C.TEXT_DIM}; background: transparent; border: none;")
        lay.addWidget(self._status_lbl)

        outer.addWidget(shell)

    def _make_icon_btn(self, icon_name: str, tip: str, slot) -> QPushButton:
        b = QPushButton()
        b.setIcon(svg_icon(icon_name, C.PRI, 16))
        b.setIconSize(QSize(16, 16))
        b.setFixedSize(34, 34)
        b.setToolTip(tip)
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.setStyleSheet(
            f"QPushButton {{ background: {C.PANEL}; border: 1px solid {C.BORDER}; border-radius: 9px; }}"
            f"QPushButton:hover {{ background: {C.PRI_GHO}; border-color: {C.PRI}; }}"
        )
        b.clicked.connect(slot)
        return b

    def _position_center(self):
        screen = QApplication.primaryScreen()
        avail = screen.availableGeometry() if screen is not None else self.geometry()
        x = avail.left() + max(0, (avail.width() - self.width()) // 2)
        y = avail.top() + int(avail.height() * 0.20)
        self.move(x, y)

    def open_bar(self):
        self.adjustSize()
        self._position_center()
        self.show()
        try:
            app_inst = QApplication.instance()
            if app_inst is not None and app_inst.platformName().lower() not in ("offscreen", "minimal"):
                from core.desktop_engine import exclude_window_from_capture

                exclude_window_from_capture(int(self.winId()))
        except Exception:
            pass
        self.raise_()
        self.activateWindow()
        self._inp.setFocus()
        self._inp.selectAll()

    def toggle_bar(self):
        if self.isVisible():
            self.hide()
        else:
            self.open_bar()

    def set_hotkey_hint(self, label: str):
        self._hotkey_label = label or "Alt+Space"
        self._status_lbl.setText(f"Hotkey: {self._hotkey_label}  |  Esc to close")

    def set_listening(self, listening: bool):
        self._listening = bool(listening)
        col = C.GREEN if self._listening else C.PRI
        bg = C.PRI_GHO if self._listening else C.PANEL
        self._mic_btn.setIcon(svg_icon("mic", col, 16))
        self._mic_btn.setStyleSheet(
            f"QPushButton {{ background: {bg}; border: 1px solid {col if self._listening else C.BORDER}; border-radius: 9px; }}"
            f"QPushButton:hover {{ background: {C.PRI_GHO}; border-color: {C.PRI}; }}"
        )

    def set_status(self, text: str):
        clean = " ".join((text or "").split())
        if len(clean) > 95:
            clean = clean[:92].rstrip() + "..."
        self._status_lbl.setText(clean or f"Hotkey: {self._hotkey_label}  |  Esc to close")

    def _trigger_screen_vision(self):
        typed = self._inp.text().strip()
        cmd = typed or "আমার স্ক্রিন দেখে হেল্প করো"
        self._inp.clear()
        self._submit(text_override=cmd, force_screen_delay=True)

    def _handle_mic(self):
        if self._on_toggle_mic is not None:
            self._on_toggle_mic()

    def _handle_open_main(self):
        self.hide()
        if self._on_open_main is not None:
            self._on_open_main()

    def _submit(self, text_override: str | None = None, force_screen_delay: bool = False):
        cmd = (text_override if text_override is not None else self._inp.text()).strip()
        if not cmd:
            return
        if text_override is None:
            self._inp.clear()
        self.hide()
        needs_delay = force_screen_delay or is_screen_vision_command(cmd)
        if needs_delay:
            QTimer.singleShot(160, lambda c=cmd: self._on_command(c))
        else:
            self._on_command(cmd)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.hide()
            return
        super().keyPressEvent(event)

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.Type.ActivationChange and self.isVisible() and not self.isActiveWindow():
            self.hide()
