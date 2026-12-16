# -*- coding: utf-8 -*-
"""
A.L.G.O.R.A 2.0 — Uncluttered Midnight-Navy & Electric-Cyan Command Deck
8 organized views + Real-time Voice Equalizer + Thread-safe Signals + Echo Guard (Zero Emojis).
"""

from collections import deque
import datetime
import html
import sys
import threading
import time

from PyQt6.QtCore import QEvent, QPoint, QSize, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QFont, QFontMetrics, QKeySequence, QShortcut
from PyQt6.QtWidgets import (
    QApplication,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QPushButton,
    QStackedWidget,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from config import APP_VERSION, BOT_NAME, USER_NAME
from ui.ambient_wave_overlay import AmbientWaveOverlay, should_show_ambient_overlay
from ui.dashboard_widgets import TelemetryWorker
from ui.guidebook_dialog import GuidebookDialog, format_help_tip
from ui.hex_hud import OrbitalLogoWidget
from ui.icons import logo_icon, mark_pixmap, svg_icon, svg_pixmap
from ui.qt_theme import C, FONT_UI, TOOLTIP_CSS, configure_bangla_fonts
from ui.quick_command_bar import GlobalHotkeyManager, QuickCommandBar, attach_command_completer
from ui.views import (
    AboutViewMixin,
    BrainViewMixin,
    HomeViewMixin,
    KnowledgeViewMixin,
    SettingsViewMixin,
    SystemViewMixin,
    TasksViewMixin,
    ToolsViewMixin,
    VoiceViewMixin,
)

def _is_interrupt_only_phrase(text: str) -> bool:
    """Return True when the user only asked Algora to stop speaking without a follow-up command."""
    from utils.nlp import is_interrupt_only_phrase
    return is_interrupt_only_phrase(text)


def _clip_caption(text: str, limit: int = 120, from_tail: bool = False) -> str:
    """Collapse whitespace and trim only on word boundaries so Bengali conjuncts never split."""
    clean = " ".join((text or "").split())
    if not clean or limit <= 4 or len(clean) <= limit:
        return clean[:limit] if limit > 0 else ""

    budget = limit - 3
    if not from_tail:
        head = clean[:budget]
        sp = head.rfind(" ")
        if sp > budget // 3:
            head = head[:sp]
        return head.rstrip(" ,;:") + "..."

    start = len(clean) - budget
    tail = clean[start:]
    if start > 0 and not clean[start - 1].isspace():
        sp = tail.find(" ")
        if 0 <= sp < len(tail) - 1:
            tail = tail[sp + 1 :]
    return "..." + tail.lstrip()


def _pack_subtitle_lines(
    words: list[str],
    max_line_chars: int = 52,
    max_line_px: int | None = None,
    measure_fn=None,
) -> list[list[int]]:
    """Pack word indices into greedy visual lines without overflowing horizontally."""
    if not words:
        return []

    def _fits(line_indices: list[int]) -> bool:
        if len(line_indices) <= 1:
            return True
        candidate = " ".join(words[idx] for idx in line_indices)
        if measure_fn is not None and max_line_px and max_line_px > 0:
            # Leave ~7% headroom for bold highlight & padding on the active word
            return float(measure_fn(candidate)) * 1.07 <= float(max_line_px)
        weighted = sum((1.15 if "\u0980" <= ch <= "\u09FF" else 1.0) for ch in candidate)
        return weighted <= float(max_line_chars)

    lines: list[list[int]] = []
    cur: list[int] = []
    for idx in range(len(words)):
        trial = cur + [idx]
        if cur and not _fits(trial):
            lines.append(cur)
            cur = [idx]
        else:
            cur = trial
    if cur:
        lines.append(cur)
    return lines


def build_karaoke_subtitle_html(
    words: list[str],
    active_idx: int = -1,
    max_line_chars: int = 52,
    max_line_px: int | None = None,
    measure_fn=None,
) -> str:
    """Render a 2-line rolling karaoke subtitle HTML block with the active spoken word highlighted."""
    if not words:
        return ""
    lines = _pack_subtitle_lines(
        words,
        max_line_chars=max_line_chars,
        max_line_px=max_line_px,
        measure_fn=measure_fn,
    )
    if len(lines) <= 2:
        visible = lines
    elif active_idx < 0:
        visible = lines[-2:]
    else:
        active_line = len(lines) - 1
        for li, idxs in enumerate(lines):
            if active_idx in idxs:
                active_line = li
                break
        page_start = (active_line // 2) * 2
        if page_start >= len(lines) - 1:
            visible = lines[-2:]
        else:
            visible = lines[page_start : page_start + 2]

    rendered_lines: list[str] = []
    for idxs in visible:
        parts: list[str] = []
        for idx in idxs:
            esc = html.escape(words[idx])
            if idx == active_idx:
                parts.append(
                    f'<span style="background-color:#0C3B59;color:#22E58B;font-weight:700;">&nbsp;{esc}&nbsp;</span>'
                )
            elif active_idx >= 0 and idx < active_idx:
                parts.append(f'<span style="color:#E2F1FF;">{esc}</span>')
            elif active_idx >= 0 and idx > active_idx:
                parts.append(f'<span style="color:#7D99BA;">{esc}</span>')
            else:
                parts.append(f'<span style="color:#A8C4E0;">{esc}</span>')
        rendered_lines.append(" ".join(parts))

    body = "<br>".join(rendered_lines)
    return f'<div style="line-height:135%;text-align:center;">{body}</div>'


class AlgoraWindow(
    QMainWindow,
    HomeViewMixin,
    VoiceViewMixin,
    TasksViewMixin,
    ToolsViewMixin,
    SystemViewMixin,
    KnowledgeViewMixin,
    BrainViewMixin,
    SettingsViewMixin,
    AboutViewMixin,
):
    # All worker/background thread UI updates must flow through these Qt signals
    _log_sig = pyqtSignal(str, str)
    _state_sig = pyqtSignal(str)
    _audio_level_sig = pyqtSignal(float)
    _speech_level_sig = pyqtSignal(float)
    _stats_sig = pyqtSignal(dict)
    _mem_refresh_sig = pyqtSignal()
    _hud_info_sig = pyqtSignal(str, str, str)
    _mic_style_sig = pyqtSignal()
    _settings_refresh_sig = pyqtSignal()
    _mic_test_done_sig = pyqtSignal(dict)
    _dl_btn_sig = pyqtSignal(object, str, bool)
    _verify_done_sig = pyqtSignal(str, object)
    _ollama_snap_sig = pyqtSignal(dict)
    _smart_detect_prog_sig = pyqtSignal(str, str)
    _smart_detect_done_sig = pyqtSignal(object)
    _weather_sig = pyqtSignal(object)
    _telemetry_sig = pyqtSignal(dict)
    _stream_chunk_sig = pyqtSignal(str)
    _stream_clear_sig = pyqtSignal()
    _subtitle_sig = pyqtSignal(str, int, object)
    _rl_train_done_sig = pyqtSignal(dict)
    _update_check_done_sig = pyqtSignal(object, str, bool)
    _update_ready_sig = pyqtSignal(object, bool)
    _ui_call_sig = pyqtSignal(object)

    NAV_ITEMS = [
        ("home", "Home"),
        ("mic", "Voice Assistant"),
        ("list-checks", "Tasks & Reminders"),
        ("wrench", "Smart Tools"),
        ("monitor", "System Control"),
        ("book-open", "Knowledge Hub"),
        ("brain", "Brain"),
        ("settings", "Settings"),
        ("info", "About"),
    ]
    _PRIMARY_NAV_INDICES = (0, 1, 2, 5, 6, 7)
    _MORE_NAV_INDICES = (3, 4, 8)

    def __init__(self, on_command=None, learner=None):
        super().__init__()
        configure_bangla_fonts()
        self.on_command = on_command
        self.learner = learner

        from core.app_settings import get_setting

        self._muted = False
        self._listening = False
        self._busy = False
        self._closing = False
        self._state = "READY"
        self._window_shown_once = False
        self._ambient_overlay = AmbientWaveOverlay()
        self._force_quit = False
        self._tray_hint_shown = False
        self._tray_icon: QSystemTrayIcon | None = None

        sb_mode = str(get_setting("ui_sidebar_mode", "expanded") or "expanded").strip().lower()
        self._sidebar_mode = sb_mode if sb_mode in ("expanded", "rail", "hidden") else "expanded"
        self._more_nav_expanded = False
        self._compact_mode = False
        self._normal_geom = None
        self._pre_compact_sidebar = self._sidebar_mode
        self._last_bot_reply = ""
        self._last_feedback_rating = ""
        self._last_sys_summary = "CPU --% · RAM --%"
        self._last_counts_summary = "0 tasks · 0 notes"
        self._toast_lbl: QLabel | None = None
        self._toast_tmr: QTimer | None = None
        self._guidebook_dlg: GuidebookDialog | None = None
        self._pending_update = None
        self._update_check_inflight = False
        self._update_cancel_ev = threading.Event()
        self._update_dlg = None

        app_inst_css = QApplication.instance()
        if app_inst_css is not None and "QToolTip" not in (app_inst_css.styleSheet() or ""):
            cur_css = app_inst_css.styleSheet() or ""
            app_inst_css.setStyleSheet(f"{cur_css}\n{TOOLTIP_CSS}")
        self.setStyleSheet(TOOLTIP_CSS)

        # Echo & concurrency protection for voice loop
        self._cmd_lock = threading.Lock()
        self._processing_cmd = False
        self._command_in_flight = False
        self._tts_cooldown_until = 0.0
        self._recent_bot_replies: deque[tuple[str, float]] = deque(maxlen=4)
        self._last_cmd_text = ""
        self._last_cmd_ts = 0.0
        self._mic_session_id = 0
        self._mic_test_active = False
        self._stream_buf = ""
        self._subtitle_active = False
        self._last_subtitle_words: list[str] = []

        self._recent_activity_items: list[tuple[str, str, str]] = []
        self._telemetry_worker: TelemetryWorker | None = None
        self._weather_init_tmr: QTimer | None = None

        self.setWindowTitle("A.L.G.O.R.A — Advanced Logic Guardian for Optimized Responsive Assistance")
        self.setWindowIcon(logo_icon())
        self.setMinimumSize(390, 520)

        scr = QApplication.primaryScreen()
        if scr is not None:
            geom = scr.availableGeometry()
            w = min(1340, int(geom.width() * 0.92))
            h = min(780, int(geom.height() * 0.90))
            self.resize(max(1060, w), max(660, h))
            self.move(
                geom.x() + (geom.width() - self.width()) // 2,
                geom.y() + (geom.height() - self.height()) // 2,
            )
        else:
            self.resize(1340, 760)

        central = QWidget()
        self._central_widget = central
        central.setStyleSheet(f"background: {C.BG}; color: {C.TEXT};")
        self.setCentralWidget(central)

        outer = QHBoxLayout(central)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # Left Collapsible Navigation Sidebar
        outer.addWidget(self._build_sidebar())

        # Right Workspace (Minimal Topbar + Stacked Pages + Contextual Subpage Dock)
        right = QWidget()
        right.setStyleSheet(f"background: {C.BG};")
        rl = QVBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.setSpacing(0)

        rl.addWidget(self._build_topbar())

        self._stack = QStackedWidget()
        self._stack.setStyleSheet(f"background: {C.BG};")
        self._stack.addWidget(self._build_home_view())       # 0
        self._stack.addWidget(self._build_voice_view())      # 1
        self._stack.addWidget(self._build_tasks_view())      # 2
        self._stack.addWidget(self._build_tools_view())      # 3
        self._stack.addWidget(self._build_system_view())     # 4
        self._stack.addWidget(self._build_knowledge_view())  # 5
        self._brain_page_idx = self._stack.addWidget(self._build_brain_view())  # 6
        self._llm_page_idx = self._brain_page_idx
        self._settings_page_idx = self._stack.addWidget(self._build_settings_view())  # 7
        self._stack.addWidget(self._build_about_view())      # 8
        rl.addWidget(self._stack, stretch=1)

        rl.addWidget(self._build_command_dock())
        self._refresh_command_completer()
        self._style_mic()
        outer.addWidget(right, stretch=1)

        self._init_toast()

        # Clock timer
        self._clock_tmr = QTimer(self)
        self._clock_tmr.timeout.connect(self._tick_clock)
        self._clock_tmr.start(1000)
        self._tick_clock()

        # Connect thread-safe signals
        self._log_sig.connect(self._add_chat)
        self._state_sig.connect(self._apply_state)
        self._audio_level_sig.connect(self._apply_audio_level)
        self._speech_level_sig.connect(self._apply_speech_level)
        self._stats_sig.connect(lambda _: self._refresh_stats())
        self._mem_refresh_sig.connect(self._refresh_memory_view)
        self._hud_info_sig.connect(self._apply_hud_info)
        self._mic_style_sig.connect(self._style_mic)
        self._settings_refresh_sig.connect(self._refresh_settings_tab)
        self._mic_test_done_sig.connect(self._on_mic_test_done)
        self._dl_btn_sig.connect(self._update_dl_btn)
        self._verify_done_sig.connect(self._on_provider_verified)
        self._ollama_snap_sig.connect(self._apply_ollama_snapshot)
        self._smart_detect_prog_sig.connect(self._on_smart_detect_progress)
        self._smart_detect_done_sig.connect(self._on_smart_detect_done)
        self._weather_sig.connect(self._apply_weather)
        self._telemetry_sig.connect(self._apply_telemetry)
        self._stream_chunk_sig.connect(self._on_stream_chunk)
        self._stream_clear_sig.connect(self._on_stream_clear)
        self._subtitle_sig.connect(self._apply_live_subtitle)
        self._rl_train_done_sig.connect(self._on_rl_sleep_train_done)
        self._update_check_done_sig.connect(self._on_update_check_done)
        self._update_ready_sig.connect(self._on_update_ready_popup)
        self._ui_call_sig.connect(self._run_ui_callback)

        # Keyboard shortcuts
        QShortcut(QKeySequence("F1"), self).activated.connect(lambda: self._open_guidebook("quick_start"))
        QShortcut(QKeySequence("F4"), self).activated.connect(self._toggle_mute)
        QShortcut(QKeySequence("F11"), self).activated.connect(self._toggle_fullscreen)
        QShortcut(QKeySequence("Escape"), self).activated.connect(self._stop_tts)
        QShortcut(QKeySequence("Ctrl+Q"), self).activated.connect(self._quit_app)
        QShortcut(QKeySequence("Ctrl+B"), self).activated.connect(self._cycle_sidebar_mode)
        QShortcut(QKeySequence("Ctrl+M"), self).activated.connect(self._toggle_compact_mode)
        QShortcut(QKeySequence("Ctrl+K"), self).activated.connect(self._open_command_palette)

        self._apply_sidebar_mode(self._sidebar_mode, persist=False)
        self._switch_page(0)
        self._restore_saved_ui_state()
        self._apply_state("READY")
        self._refresh_memory_view()
        self._refresh_stats()
        self._refresh_tasks_view()
        self._seed_recent_activity()
        self.add_message("system", "A.L.G.O.R.A OS v2.0 initialized. Zero-API Core active.")

        # Live hardware telemetry + deferred weather lookup
        self._telemetry_worker = TelemetryWorker(interval_sec=2.0, parent=self)
        self._telemetry_worker.updated.connect(self._telemetry_sig.emit)
        self._weather_init_tmr = QTimer(self)
        self._weather_init_tmr.setSingleShot(True)
        self._weather_init_tmr.timeout.connect(self._fetch_weather_async)
        self._weather_init_tmr.start(500)

        app_inst = QApplication.instance()
        if app_inst is not None:
            app_inst.applicationStateChanged.connect(self._on_app_state_changed)

        self._quick_bar = QuickCommandBar(
            on_command=self._run_text,
            on_toggle_mic=self._toggle_mic,
            on_open_main=self._restore_from_tray,
        )
        self._hotkey_mgr = GlobalHotkeyManager(on_trigger=self.toggle_quick_bar)
        bound_hk = self._hotkey_mgr.start()
        self._quick_bar.set_hotkey_hint(bound_hk)
        self._init_system_tray()

        self._setup_wizard_tmr = QTimer(self)
        self._setup_wizard_tmr.setSingleShot(True)
        self._setup_wizard_tmr.timeout.connect(self._maybe_show_setup_wizard)
        self._setup_wizard_tmr.start(650)

        self._update_init_tmr = QTimer(self)
        self._update_init_tmr.setSingleShot(True)
        self._update_init_tmr.timeout.connect(self._maybe_auto_check_updates)
        self._ollama_init_tmr = QTimer(self)
        self._ollama_init_tmr.setSingleShot(True)
        self._ollama_init_tmr.timeout.connect(self._probe_ollama_async)
        if app_inst is not None and app_inst.platformName().lower() not in ("offscreen", "minimal"):
            self._ollama_init_tmr.start(800)
            self._update_init_tmr.start(2800)

    def _maybe_show_setup_wizard(self):
        if self._closing:
            return
        app_inst = QApplication.instance()
        if app_inst is not None and app_inst.platformName().lower() in ("offscreen", "minimal"):
            return
        from ui.setup_wizard import should_show_first_run_wizard

        if should_show_first_run_wizard():
            self._open_setup_wizard()

    def _open_setup_wizard(self):
        from core.app_settings import get_setting
        from core.llm import get_provider
        from ui.setup_wizard import SetupWizardDialog
        from voice.stt import get_stt_language

        self._setup_wizard_open = True
        try:
            dlg = SetupWizardDialog(parent=self)
            accepted = bool(dlg.exec())
        finally:
            self._setup_wizard_open = False

        if accepted:
            prov = get_provider()
            lang = get_stt_language()
            self._sync_mode_pill(prov)
            self._apply_lang_ui(lang)
            self._apply_tray_mode_btn_style(bool(get_setting("minimize_to_tray", True)))
            self.hud.set_info(llm=prov, stt=lang)
            self._sync_ambient_overlay()
            self._refresh_settings_tab()
            self.add_message("system", "[OK] Setup Wizard configuration saved.")

        deferred = getattr(self, "_deferred_update_popup", None)
        if deferred is not None and not self._closing:
            self._deferred_update_popup = None
            QTimer.singleShot(350, lambda inf=deferred: self._on_update_ready_popup(inf, False))

    def _open_guidebook(self, topic: str = "quick_start", show: bool = True) -> GuidebookDialog:
        """Open (or reuse) the English User Guidebook focused on a specific setup topic."""
        dlg = getattr(self, "_guidebook_dlg", None)
        if dlg is None:
            dlg = GuidebookDialog(initial_topic=topic, parent=self)
            self._guidebook_dlg = dlg
        else:
            if not dlg.select_topic(topic):
                dlg.select_topic("quick_start")
        if show and not self._closing:
            dlg.show()
            dlg.raise_()
            dlg.activateWindow()
        return dlg

    def _maybe_auto_check_updates(self):
        if self._closing:
            return
        app_inst = QApplication.instance()
        if app_inst is not None and app_inst.platformName().lower() in ("offscreen", "minimal"):
            return
        from core.app_settings import get_setting

        if bool(get_setting("auto_check_updates", True)):
            self._check_for_updates(manual=False)

    def _check_for_updates(self, manual: bool = True):
        if self._closing:
            return
        if self._pending_update is not None and self._pending_update.local_setup_path and manual:
            self._show_update_dialog(self._pending_update)
            return
        if self._update_check_inflight:
            if manual:
                self._show_toast("Update check already running...", tone="info")
            return
        self._update_check_inflight = True
        if manual:
            self._set_update_status_text("Checking GitHub Releases for updates...", tone="info")

        def _bg():
            from core.app_settings import get_setting
            from core.updater import (
                download_update_setup,
                fetch_latest_update,
                get_cached_setup_path,
                is_cached_setup_ready,
            )

            info, status = fetch_latest_update(current_version=APP_VERSION)
            if self._closing:
                return
            if info is None:
                self._update_check_done_sig.emit(None, status, bool(manual))
                return

            skipped = str(get_setting("skipped_update_version", "") or "").strip()
            if not manual and skipped and info.latest_version == skipped:
                self._update_check_done_sig.emit(info, "skipped_silent", False)
                return

            cached_path = get_cached_setup_path(info)
            if is_cached_setup_ready(cached_path, expected_sha256=info.expected_sha256):
                info.local_setup_path = cached_path
                info.sha256_verified = bool(info.expected_sha256)
                self._update_ready_sig.emit(info, bool(manual))
                return

            if not manual and info.setup_url and bool(get_setting("auto_download_updates", True)):
                ok, _res = download_update_setup(info, cancel_event=self._update_cancel_ev)
                if self._closing:
                    return
                if ok:
                    self._update_ready_sig.emit(info, False)
                else:
                    self._update_check_done_sig.emit(info, "update_download_failed", False)
                return

            self._update_check_done_sig.emit(info, status, bool(manual))

        threading.Thread(target=_bg, daemon=True).start()

    def _set_update_status_text(self, message: str, tone: str = "info"):
        col = {"ok": C.GREEN, "warn": C.ACC2, "err": C.RED}.get(tone, C.PRI)
        for attr in ("_update_status_lbl", "_about_update_lbl"):
            lbl = getattr(self, attr, None)
            if lbl is not None:
                lbl.setText(message)
                lbl.setStyleSheet(f"color: {col}; background: transparent;")

    def _sync_update_controls(self):
        pending = getattr(self, "_pending_update", None)
        if pending is not None and pending.local_setup_path:
            btn_txt = f" Install Update (v{pending.latest_version})"
            msg = f"v{pending.latest_version} downloaded & ready to install."
            tone = "ok"
        elif pending is not None:
            btn_txt = f" Update Available (v{pending.latest_version})"
            msg = f"Update available: v{pending.current_version} -> v{pending.latest_version}"
            tone = "warn"
        else:
            btn_txt = " Check for Updates"
            msg = f"Current version: v{APP_VERSION}"
            tone = "info"

        for attr in ("_check_update_btn", "_about_check_update_btn"):
            b = getattr(self, attr, None)
            if b is not None:
                b.setText(btn_txt)
        if pending is not None:
            self._set_update_status_text(msg, tone=tone)

    def _on_update_ready_popup(self, info, manual: bool):
        self._update_check_inflight = False
        if self._closing or info is None:
            return
        from core.app_settings import get_setting, set_setting

        self._pending_update = info
        self._sync_update_controls()
        if not manual and getattr(self, "_setup_wizard_open", False):
            # Wait cleanly until onboarding Setup Wizard closes before popping update dialog
            self._deferred_update_popup = info
            return
        if not manual:
            last_notified = str(get_setting("last_notified_update_version", "") or "").strip()
            if last_notified == info.latest_version:
                return
            set_setting("last_notified_update_version", info.latest_version)

        self.add_message("system", f"Update v{info.latest_version} downloaded and ready to install.")
        self._show_update_dialog(info, show=True)

    def _on_update_check_done(self, info, status: str, manual: bool):
        self._update_check_inflight = False
        if self._closing:
            return
        if info is not None:
            self._pending_update = info
            self._sync_update_controls()
            if manual:
                self._show_update_dialog(info, show=True)
            return

        self._sync_update_controls()
        if not manual:
            return
        if status == "up_to_date":
            msg = f"You are running the latest version (v{APP_VERSION})."
            self._set_update_status_text(msg, tone="ok")
            self._show_toast(msg, tone="ok")
        else:
            msg = "Could not reach GitHub Releases right now."
            self._set_update_status_text(msg, tone="warn")
            self._show_toast(msg, tone="warn")

    def _show_update_dialog(self, info, show: bool = True):
        from ui.update_dialog import UpdateAvailableDialog

        old = getattr(self, "_update_dlg", None)
        if old is not None:
            try:
                old.close()
            except Exception:
                pass
        dlg = UpdateAvailableDialog(
            info=info,
            on_install_now=self._apply_downloaded_update,
            on_skip_version=self._skip_update_version,
            parent=self,
        )
        self._update_dlg = dlg
        if show and not self._closing:
            dlg.show()
            dlg.raise_()
            dlg.activateWindow()
        return dlg

    def _skip_update_version(self, ver: str):
        from core.app_settings import set_setting

        set_setting("skipped_update_version", str(ver or "").strip())
        self._show_toast(f"Skipped update reminders for v{ver}.", tone="info")

    def _apply_downloaded_update(self, info):
        from core.updater import launch_windows_updater

        path = getattr(info, "local_setup_path", "") or ""
        ok, msg = launch_windows_updater(path, silent=True)
        if not ok:
            self.add_message("system", f"[WARN] {msg}")
            self._show_toast(msg, tone="err")
            return
        self.add_message("system", f"Launching installer v{info.latest_version} and restarting...")
        self._quit_app()

    def _init_system_tray(self):
        app_inst = QApplication.instance()
        is_headless = app_inst is not None and app_inst.platformName().lower() in ("offscreen", "minimal")
        if is_headless or not QSystemTrayIcon.isSystemTrayAvailable():
            return
        tray = QSystemTrayIcon(logo_icon(), self)
        tray.setToolTip(f"A.L.G.O.R.A 2.0 ({self._hotkey_mgr.bound_label})")
        menu = QMenu()
        menu.addAction("Open A.L.G.O.R.A", self._restore_from_tray)
        menu.addAction(f"Quick Command ({self._hotkey_mgr.bound_label})", self.toggle_quick_bar)
        menu.addAction("Analyze Screen Now", self._run_screen_vision_now)
        menu.addAction("Toggle Voice Listening", self._toggle_mic)
        menu.addAction("Toggle Wave Overlay", self._toggle_wave_overlay)
        menu.addSeparator()
        menu.addAction("Quit A.L.G.O.R.A", self._quit_app)
        tray.setContextMenu(menu)
        tray.activated.connect(
            lambda reason: self._restore_from_tray()
            if reason in (QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick)
            else None
        )
        tray.show()
        self._tray_icon = tray

    def toggle_quick_bar(self):
        if hasattr(self, "_quick_bar") and self._quick_bar is not None:
            self._quick_bar.set_listening(self._listening and not self._muted)
            self._quick_bar.toggle_bar()

    def _restore_from_tray(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()
        self._sync_ambient_overlay()

    def _quit_app(self):
        self._force_quit = True
        self.shutdown()
        self.close()
        app_inst = QApplication.instance()
        if app_inst is not None and app_inst.platformName().lower() not in ("offscreen", "minimal"):
            app_inst.quit()

    def _run_screen_vision_now(self, question: str = ""):
        q = (question or "").strip() or "আমার স্ক্রিন দেখে হেল্প করো"
        app_inst = QApplication.instance()
        is_headless = app_inst is not None and app_inst.platformName().lower() in ("offscreen", "minimal")
        if not is_headless and self.isVisible() and not self.isMinimized():
            self.showMinimized()
            QTimer.singleShot(340, lambda cmd=q: self._run_text(cmd))
        else:
            self._run_text(q)

    def _run_ui_callback(self, fn):
        if self._closing or not callable(fn):
            return
        try:
            fn()
        except Exception:
            pass

    def shutdown(self):
        """Stop all timers, audio threads, and background workers cleanly before closing."""
        if self._closing:
            return
        self._closing = True
        self._listening = False
        self._mic_session_id += 1
        on_sd = getattr(self, "on_shutdown", None)
        if callable(on_sd):
            try:
                on_sd()
            except Exception:
                pass
        try:
            from voice.tts import stop_speaking
            stop_speaking()
        except Exception:
            pass
        hw_panel = getattr(self, "_hw_panel", None)
        if hw_panel is not None and hasattr(hw_panel, "_cancel_ev"):
            try:
                hw_panel._cancel_ev.set()
            except Exception:
                pass
        uc = getattr(self, "_update_cancel_ev", None)
        if uc is not None:
            uc.set()
        udlg = getattr(self, "_update_dlg", None)
        if udlg is not None:
            udlg.hide()
            udlg.close()
        app_inst = QApplication.instance()
        if app_inst is not None:
            try:
                app_inst.applicationStateChanged.disconnect(self._on_app_state_changed)
            except (TypeError, RuntimeError):
                pass
        hk = getattr(self, "_hotkey_mgr", None)
        if hk is not None:
            hk.stop()
        qb = getattr(self, "_quick_bar", None)
        if qb is not None:
            qb.hide()
            qb.close()
        gb = getattr(self, "_guidebook_dlg", None)
        if gb is not None:
            gb.hide()
            gb.close()
        tray = getattr(self, "_tray_icon", None)
        if tray is not None:
            tray.hide()
        for tmr_attr in (
            "_clock_tmr",
            "_weather_init_tmr",
            "_setup_wizard_tmr",
            "_update_init_tmr",
            "_ollama_init_tmr",
            "_toast_tmr",
        ):
            tmr = getattr(self, tmr_attr, None)
            if tmr is not None and tmr.isActive():
                tmr.stop()
        for owner in (
            getattr(self, "hud", None),
            getattr(self, "_sidebar_logo", None),
            getattr(self, "_compact_logo", None),
            getattr(self, "_equalizer", None),
            getattr(self, "_neural_core", None),
            getattr(self, "_ambient_overlay", None),
        ):
            if owner is not None and hasattr(owner, "stop_timer"):
                owner.stop_timer()
        overlay = getattr(self, "_ambient_overlay", None)
        if overlay is not None:
            overlay.disappear(immediate=True)
            overlay.close()
        try:
            from tools.browser import Browser
            Browser().stop_scroll()
        except Exception:
            pass
        try:
            import core.rl_brain as _rl_mod

            inst = getattr(_rl_mod, "_RL_INSTANCE", None)
            if inst is not None:
                inst.close()
        except Exception:
            pass
        if self._telemetry_worker is not None:
            try:
                self._telemetry_worker.updated.disconnect(self._telemetry_sig.emit)
            except (TypeError, RuntimeError):
                pass
            self._telemetry_worker.stop(wait=0.6)

    def closeEvent(self, event):
        from core.app_settings import get_setting

        app_inst = QApplication.instance()
        is_headless = app_inst is not None and app_inst.platformName().lower() in ("offscreen", "minimal")
        if (
            not self._force_quit
            and not is_headless
            and bool(get_setting("minimize_to_tray", True))
            and self._tray_icon is not None
            and self._tray_icon.isVisible()
        ):
            event.ignore()
            self.hide()
            self._sync_ambient_overlay()
            if not self._tray_hint_shown:
                self._tray_hint_shown = True
                try:
                    self._tray_icon.showMessage(
                        "A.L.G.O.R.A 2.0",
                        f"Still active in System Tray. Press {self._hotkey_mgr.bound_label} anytime.",
                        QSystemTrayIcon.MessageIcon.Information,
                        2500,
                    )
                except Exception:
                    pass
            return
        self.shutdown()
        super().closeEvent(event)

    def _on_app_state_changed(self, _app_state):
        self._sync_ambient_overlay()

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() in (QEvent.Type.WindowStateChange, QEvent.Type.ActivationChange):
            self._sync_ambient_overlay()

    def showEvent(self, event):
        super().showEvent(event)
        self._window_shown_once = True
        self._sync_ambient_overlay()

    def hideEvent(self, event):
        super().hideEvent(event)
        self._sync_ambient_overlay()

    def _sync_ambient_overlay(
        self,
        force_active: bool | None = None,
        force_minimized: bool | None = None,
    ) -> bool:
        from core.app_settings import get_setting

        overlay = getattr(self, "_ambient_overlay", None)
        if overlay is None:
            return False
        enabled = bool(get_setting("ambient_wave_overlay", True))
        app_inst = QApplication.instance()
        app_active = (
            bool(force_active)
            if force_active is not None
            else (
                app_inst is not None
                and app_inst.applicationState() == Qt.ApplicationState.ApplicationActive
            )
        )
        is_min = bool(self.isMinimized()) if force_minimized is None else bool(force_minimized)
        is_vis = bool(self.isVisible()) if force_active is None else True
        want_show = should_show_ambient_overlay(
            window_active=app_active,
            window_minimized=is_min,
            window_visible=is_vis,
            enabled=enabled,
            closing=self._closing,
            window_shown_once=self._window_shown_once,
        )
        if want_show:
            overlay.appear()
        else:
            overlay.disappear()
        return want_show

    # ── Left Collapsible Navigation Sidebar ───────────────────────
    def _build_sidebar(self) -> QWidget:
        sb = QFrame()
        sb.setFixedWidth(196)
        sb.setStyleSheet(f"""
            QFrame {{
                background: {C.DARK};
                border-right: 1px solid {C.BORDER};
            }}
        """)
        self._sidebar = sb
        lay = QVBoxLayout(sb)
        lay.setContentsMargins(10, 14, 10, 12)
        lay.setSpacing(6)

        # Compact Interactive Identity Emblem
        logo_box = QVBoxLayout()
        logo_box.setSpacing(4)
        logo_box.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self._sidebar_logo = OrbitalLogoWidget(size=52)
        self._sidebar_logo.clicked.connect(self._on_hud_logo_clicked)
        logo_box.addWidget(self._sidebar_logo, alignment=Qt.AlignmentFlag.AlignCenter)

        self._sidebar_brand_lbl = QLabel("A.L.G.O.R.A")
        self._sidebar_brand_lbl.setFont(QFont(FONT_UI, 10, QFont.Weight.Bold))
        self._sidebar_brand_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._sidebar_brand_lbl.setStyleSheet(f"color: {C.WHITE}; background: transparent; border: none; letter-spacing: 2px;")
        logo_box.addWidget(self._sidebar_brand_lbl)
        lay.addLayout(logo_box)

        sep = QFrame()
        sep.setFixedHeight(1)
        sep.setStyleSheet(f"background: {C.BORDER}; margin: 4px 0px;")
        lay.addWidget(sep)

        # Navigation Buttons: 6 Primary + Collapsible "More" Group
        self._nav_btns: list[tuple[QPushButton, str, str, int]] = []

        def _make_nav_btn(idx: int) -> QPushButton:
            ico_name, label = self.NAV_ITEMS[idx]
            btn = QPushButton(f"  {label.replace('&', '&&')}")
            btn.setIcon(svg_icon(ico_name, C.TEXT_MED, 16))
            btn.setIconSize(QSize(16, 16))
            btn.setFixedHeight(36)
            btn.setFont(QFont(FONT_UI, 9, QFont.Weight.Medium))
            btn.setToolTip(label)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _chk, i=idx: self._switch_page(i))
            self._nav_btns.append((btn, ico_name, label, idx))
            return btn

        for idx in self._PRIMARY_NAV_INDICES:
            lay.addWidget(_make_nav_btn(idx))

        self._more_nav_btn = QPushButton("  More")
        self._more_nav_btn.setIcon(svg_icon("chevron-right", C.TEXT_DIM, 14))
        self._more_nav_btn.setIconSize(QSize(14, 14))
        self._more_nav_btn.setFixedHeight(32)
        self._more_nav_btn.setFont(QFont(FONT_UI, 8, QFont.Weight.DemiBold))
        self._more_nav_btn.setToolTip("Show / Hide Tools, System Control & About")
        self._more_nav_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._more_nav_btn.setStyleSheet(f"""
            QPushButton {{
                text-align: left; padding: 0 11px; border-radius: 8px;
                color: {C.TEXT_DIM}; background: transparent; border: 1px solid transparent;
            }}
            QPushButton:hover {{ color: {C.WHITE}; background: {C.PANEL}; }}
        """)
        self._more_nav_btn.clicked.connect(self._toggle_more_nav)
        lay.addWidget(self._more_nav_btn)

        self._more_nav_box = QWidget()
        self._more_nav_box.setStyleSheet("background: transparent;")
        mlay = QVBoxLayout(self._more_nav_box)
        mlay.setContentsMargins(0, 0, 0, 0)
        mlay.setSpacing(4)
        for idx in self._MORE_NAV_INDICES:
            mlay.addWidget(_make_nav_btn(idx))
        self._more_nav_box.hide()
        lay.addWidget(self._more_nav_box)

        lay.addStretch()

        # Minimal Bottom Status Pill
        self._sidebar_status_pill = QFrame()
        self._sidebar_status_pill.setStyleSheet(f"""
            QFrame {{
                background: {C.PANEL};
                border: 1px solid {C.BORDER};
                border-radius: 10px;
            }}
        """)
        sp_lay = QHBoxLayout(self._sidebar_status_pill)
        sp_lay.setContentsMargins(10, 7, 10, 7)
        sp_lay.setSpacing(7)

        self._sb_dot = QFrame()
        self._sb_dot.setFixedSize(8, 8)
        self._sb_dot.setStyleSheet(f"background: {C.GREEN}; border-radius: 4px; border: none;")
        sp_lay.addWidget(self._sb_dot)

        self._sidebar_status_lbl = QLabel("Algora Online")
        self._sidebar_status_lbl.setFont(QFont(FONT_UI, 8, QFont.Weight.DemiBold))
        self._sidebar_status_lbl.setStyleSheet(f"color: {C.TEXT}; background: transparent; border: none;")
        sp_lay.addWidget(self._sidebar_status_lbl, stretch=1)
        lay.addWidget(self._sidebar_status_pill)
        return sb

    def _toggle_more_nav(self):
        self._set_more_nav_expanded(not self._more_nav_expanded)

    def _set_more_nav_expanded(self, expanded: bool):
        self._more_nav_expanded = bool(expanded)
        if self._sidebar_mode == "rail":
            self._more_nav_box.setVisible(True)
            self._more_nav_btn.setVisible(False)
            return
        self._more_nav_btn.setVisible(True)
        self._more_nav_box.setVisible(self._more_nav_expanded)
        self._more_nav_btn.setIcon(svg_icon("chevron-down" if self._more_nav_expanded else "chevron-right", C.TEXT_DIM, 14))

    def _refresh_nav_styles(self):
        cur_idx = self._stack.currentIndex() if hasattr(self, "_stack") else 0
        rail = (self._sidebar_mode == "rail")
        for btn, ico_name, label, pg_idx in getattr(self, "_nav_btns", []):
            active = (pg_idx == cur_idx)
            btn.setIcon(svg_icon(ico_name, C.PRI if active else C.TEXT_MED, 16))
            btn.setText("" if rail else f"  {label.replace('&', '&&')}")
            if rail:
                pad_rule = "text-align: center; padding: 0px;"
            else:
                pad_rule = "text-align: left; padding: 0 11px;"
            if active:
                btn.setStyleSheet(f"""
                    QPushButton {{
                        {pad_rule}
                        border-radius: 8px;
                        color: {C.WHITE};
                        background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                            stop:0 rgba(0, 212, 255, 58), stop:1 rgba(46, 139, 255, 22));
                        border: 1px solid {C.PRI_DIM};
                        border-left: 3px solid {C.PRI};
                        font-weight: 600;
                    }}
                """)
            else:
                btn.setStyleSheet(f"""
                    QPushButton {{
                        {pad_rule}
                        border-radius: 8px;
                        color: {C.TEXT_MED};
                        background: transparent;
                        border: 1px solid transparent;
                    }}
                    QPushButton:hover {{
                        background: {C.PANEL};
                        color: {C.WHITE};
                        border: 1px solid {C.BORDER};
                    }}
                """)

    def _cycle_sidebar_mode(self):
        order = ("expanded", "rail", "hidden")
        nxt = order[(order.index(self._sidebar_mode) + 1) % len(order)] if self._sidebar_mode in order else "expanded"
        self._apply_sidebar_mode(nxt, persist=True)
        labels = {"expanded": "Sidebar: Full", "rail": "Sidebar: Compact Icons", "hidden": "Sidebar: Hidden"}
        self._show_toast(labels.get(nxt, nxt), tone="info")

    def _apply_sidebar_mode(self, mode: str, persist: bool = True):
        m = mode if mode in ("expanded", "rail", "hidden") else "expanded"
        self._sidebar_mode = m
        if persist:
            from core.app_settings import set_setting
            set_setting("ui_sidebar_mode", m)

        if m == "hidden":
            self._sidebar.hide()
        elif m == "rail":
            self._sidebar.show()
            self._sidebar.setFixedWidth(64)
            self._sidebar_logo.setFixedSize(38, 38)
            self._sidebar_brand_lbl.hide()
            self._sidebar_status_lbl.hide()
            self._set_more_nav_expanded(self._more_nav_expanded)
        else:
            self._sidebar.show()
            self._sidebar.setFixedWidth(196)
            self._sidebar_logo.setFixedSize(52, 52)
            self._sidebar_brand_lbl.show()
            self._sidebar_status_lbl.show()
            self._set_more_nav_expanded(self._more_nav_expanded)

        if hasattr(self, "_menu_toggle_btn"):
            tip_map = {
                "expanded": "Sidebar: Full — Click for Compact Rail (Ctrl+B)",
                "rail": "Sidebar: Icon Rail — Click to Hide Menu (Ctrl+B)",
                "hidden": "Sidebar: Hidden — Click to Show Menu (Ctrl+B)",
            }
            self._menu_toggle_btn.setToolTip(tip_map[m])
        self._refresh_nav_styles()

    def _switch_page(self, idx: int):
        if idx < 0 or idx >= self._stack.count():
            return
        self._stack.setCurrentIndex(idx)
        if idx in self._MORE_NAV_INDICES and self._sidebar_mode == "expanded" and not self._more_nav_expanded:
            self._set_more_nav_expanded(True)
        self._refresh_nav_styles()
        if hasattr(self, "_cmd_dock") and self._cmd_dock is not None:
            self._cmd_dock.setVisible(idx != 0)
        if idx == 2:
            self._refresh_tasks_view()
        elif idx == 3:
            self._refresh_presets_ui()
            self._refresh_plugins_ui()
        elif idx == 5:
            self._refresh_memory_view()
            self._refresh_stats()
        elif idx == self._brain_page_idx:
            self._sync_brain_state()
            app_inst = QApplication.instance()
            if app_inst is not None and app_inst.platformName().lower() not in ("offscreen", "minimal"):
                self._probe_ollama_async()
        elif idx == self._settings_page_idx:
            self._sync_settings_state()

    # ── Minimal Top Header Bar ────────────────────────────────────
    def _build_topbar(self) -> QWidget:
        bar = QFrame()
        bar.setFixedHeight(44)
        bar.setStyleSheet(f"""
            QFrame {{
                background: {C.DARK};
                border-bottom: 1px solid {C.BORDER};
            }}
        """)
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(12, 0, 12, 0)
        lay.setSpacing(8)

        # Collapsible Menu Trigger
        self._menu_toggle_btn = self._icon_btn(
            "panel-left",
            "Toggle Sidebar (Full / Icon Rail / Hidden) [Ctrl+B]",
            self._cycle_sidebar_mode,
            color=C.PRI,
            size=30,
        )
        lay.addWidget(self._menu_toggle_btn)

        # Live Status Indicator
        self._online_dot = QFrame()
        self._online_dot.setFixedSize(8, 8)
        self._online_dot.setStyleSheet(f"background: {C.GREEN}; border-radius: 4px; border: none;")
        lay.addWidget(self._online_dot)

        self._top_status_lbl = QLabel("Ready to Assist")
        self._top_status_lbl.setFont(QFont(FONT_UI, 9, QFont.Weight.DemiBold))
        self._top_status_lbl.setStyleSheet(f"color: {C.TEXT}; background: transparent; border: none;")
        lay.addWidget(self._top_status_lbl)

        # Active Brain / Mode Quick Pill
        self._mode_pill = QPushButton("AUTO ROUTER")
        self._mode_pill.setFixedHeight(24)
        self._mode_pill.setFont(QFont(FONT_UI, 7, QFont.Weight.Bold))
        self._mode_pill.setToolTip(
            format_help_tip(
                "AI Routing Mode Pill",
                "Shows how A.L.G.O.R.A routes requests: AUTO Failover (Cloud API + Local GPU backup) or ZERO-LLM (offline rules + RL only).",
                "Click to quickly toggle between AUTO Failover and ZERO-LLM mode.",
            )
        )
        self._mode_pill.setCursor(Qt.CursorShape.PointingHandCursor)
        self._mode_pill.setStyleSheet(f"""
            QPushButton {{
                background: {C.PRI_GHO}; color: {C.PRI};
                border: 1px solid {C.BORDER_B}; border-radius: 12px; padding: 0 10px;
            }}
            QPushButton:hover {{ border-color: {C.PRI}; color: {C.WHITE}; }}
        """)
        self._mode_pill.clicked.connect(self._toggle_zero_llm_quick)
        lay.addWidget(self._mode_pill)

        lay.addStretch()

        # Minimal Right Action Cluster
        self._lang_btn = QPushButton("AUTO")
        self._lang_btn.setIcon(svg_icon("globe", C.PRI, 13))
        self._lang_btn.setFixedSize(64, 28)
        self._lang_btn.setFont(QFont(FONT_UI, 7, QFont.Weight.Bold))
        self._lang_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._lang_btn.setStyleSheet(f"""
            QPushButton {{
                background: {C.PANEL}; color: {C.PRI};
                border: 1px solid {C.BORDER}; border-radius: 8px; padding: 0 6px;
            }}
            QPushButton:hover {{ border-color: {C.PRI}; }}
        """)
        self._lang_btn.clicked.connect(self._toggle_lang)
        lay.addWidget(self._lang_btn)

        self._vision_btn = QPushButton(" Screen")
        self._vision_btn.setIcon(svg_icon("eye", C.PRI, 13))
        self._vision_btn.setFixedHeight(28)
        self._vision_btn.setFont(QFont(FONT_UI, 7, QFont.Weight.DemiBold))
        self._vision_btn.setToolTip(
            format_help_tip(
                "Screen Vision AI",
                "Captures your active screen and explains errors, code, or UI elements on display.",
                "Click to minimize briefly and let Vision AI inspect your screen.",
            )
        )
        self._vision_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._vision_btn.setStyleSheet(f"""
            QPushButton {{
                background: {C.PANEL}; color: {C.TEXT};
                border: 1px solid {C.BORDER}; border-radius: 8px; padding: 0 9px;
            }}
            QPushButton:hover {{ border-color: {C.PRI}; color: {C.WHITE}; background: {C.PRI_GHO}; }}
        """)
        self._vision_btn.clicked.connect(self._run_screen_vision_now)
        lay.addWidget(self._vision_btn)

        self._top_guide_btn = self._icon_btn(
            "book-open",
            format_help_tip(
                "User Guidebook (F1)",
                "Step-by-step English manual covering API keys, Local Ollama GPU, Neural RL training, routines, RAG docs, and voice settings.",
                "Click or press F1 anytime for setup instructions.",
            ),
            lambda: self._open_guidebook("quick_start"),
            color=C.PRI,
            size=28,
        )
        lay.addWidget(self._top_guide_btn)

        self._palette_btn = self._icon_btn(
            "search",
            format_help_tip(
                "Quick Command Palette (Ctrl+K)",
                "Instant launcher to jump to any page, routine, or action by typing.",
                "Click or press Ctrl+K, then type what you want.",
            ),
            self._open_command_palette,
            color=C.TEXT_MED,
            size=28,
        )
        lay.addWidget(self._palette_btn)

        self._compact_btn = self._icon_btn(
            "minimize-2",
            format_help_tip(
                "Compact Mini-Mode (Ctrl+M)",
                "Shrinks A.L.G.O.R.A into a slim corner chat window while you work.",
                "Click or press Ctrl+M to toggle between Compact and Full view.",
            ),
            self._toggle_compact_mode,
            color=C.PRI,
            size=28,
        )
        lay.addWidget(self._compact_btn)

        self._top_settings_btn = self._icon_btn(
            "settings",
            format_help_tip(
                "Settings",
                "Configure your nickname, city, 302+ neural voices, desktop sphere overlay, and diagnostics.",
                "Click to open General Settings.",
            ),
            lambda: self._switch_page(self._settings_page_idx),
            color=C.TEXT_MED,
            size=28,
        )
        lay.addWidget(self._top_settings_btn)

        self._top_quit_btn = self._icon_btn(
            "power",
            format_help_tip(
                "Quit A.L.G.O.R.A (Ctrl+Q)",
                "Stops all voice loops, timers, and background workers and closes A.L.G.O.R.A completely.",
                "Click or press Ctrl+Q to exit the application.",
            ),
            self._quit_app,
            color=C.RED,
            size=28,
        )
        self._top_quit_btn.setStyleSheet(f"""
            QPushButton {{
                background: transparent;
                border: 1px solid transparent;
                border-radius: 7px;
            }}
            QPushButton:hover {{
                background: rgba(255, 71, 87, 36);
                border: 1px solid {C.RED};
            }}
        """)
        lay.addWidget(self._top_quit_btn)

        return bar

    # ── Contextual Sub-Page Command Dock (Hidden on Home) ─────────
    def _build_command_dock(self) -> QWidget:
        dock = QFrame()
        dock.setFixedHeight(50)
        dock.setStyleSheet(f"""
            QFrame {{
                background: {C.DARK};
                border-top: 1px solid {C.BORDER};
            }}
        """)
        self._cmd_dock = dock
        lay = QHBoxLayout(dock)
        lay.setContentsMargins(14, 7, 14, 7)
        lay.setSpacing(8)

        self._dock_input = QLineEdit()
        self._dock_input.setPlaceholderText("Quick command from any page (Bangla / English)...")
        self._dock_input.setFixedHeight(34)
        self._dock_input.setFont(QFont(FONT_UI, 9))
        self._dock_input.setStyleSheet(f"""
            QLineEdit {{
                background: {C.PANEL};
                color: {C.WHITE};
                border: 1px solid {C.BORDER_B};
                border-radius: 17px;
                padding: 0 14px;
            }}
            QLineEdit:focus {{ border: 1px solid {C.PRI}; background: {C.PANEL2}; }}
        """)
        self._dock_input.returnPressed.connect(self._send_from_dock)
        lay.addWidget(self._dock_input, stretch=1)

        send_dock = QPushButton()
        send_dock.setFixedSize(38, 34)
        send_dock.setIcon(svg_icon("send", C.WHITE, 15))
        send_dock.setCursor(Qt.CursorShape.PointingHandCursor)
        send_dock.setToolTip("Send Command")
        send_dock.setStyleSheet(f"""
            QPushButton {{
                background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {C.BLUE}, stop:1 {C.PRI_DIM});
                border: 1px solid {C.PRI}; border-radius: 10px;
            }}
            QPushButton:hover {{ background: {C.PRI}; }}
        """)
        send_dock.clicked.connect(self._send_from_dock)
        lay.addWidget(send_dock)

        home_btn = QPushButton("Home")
        home_btn.setFixedHeight(34)
        home_btn.setFont(QFont(FONT_UI, 8, QFont.Weight.DemiBold))
        home_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        home_btn.setStyleSheet(
            f"QPushButton {{ background: {C.PANEL}; color: {C.TEXT_MED}; border: 1px solid {C.BORDER}; border-radius: 9px; padding: 0 12px; }}"
            f"QPushButton:hover {{ border-color: {C.PRI}; color: {C.WHITE}; }}"
        )
        home_btn.clicked.connect(lambda: self._switch_page(0))
        lay.addWidget(home_btn)
        return dock

    def _send_from_dock(self):
        txt = self._dock_input.text().strip()
        if not txt:
            return
        self._dock_input.clear()
        self._run_text(txt)

    def _refresh_command_completer(self):
        if hasattr(self, "_input") and self._input is not None:
            self._cmd_completer = attach_command_completer(self._input, parent=self)
        if hasattr(self, "_dock_input") and self._dock_input is not None:
            attach_command_completer(self._dock_input, parent=self)

    def _init_toast(self):
        lbl = QLabel("", self._central_widget)
        lbl.setFont(QFont(FONT_UI, 8, QFont.Weight.DemiBold))
        lbl.setStyleSheet(
            f"background: rgba(11, 29, 58, 240); color: {C.WHITE}; "
            f"border: 1px solid {C.PRI}; border-radius: 9px; padding: 6px 12px;"
        )
        lbl.hide()
        self._toast_lbl = lbl
        self._toast_tmr = QTimer(self)
        self._toast_tmr.setSingleShot(True)
        self._toast_tmr.timeout.connect(lbl.hide)

    def _show_toast(self, message: str, tone: str = "info", duration_ms: int = 2400):
        lbl = getattr(self, "_toast_lbl", None)
        if lbl is None or self._closing:
            return
        border_col = {"ok": C.GREEN, "warn": C.ACC2, "err": C.OFF}.get(tone, C.PRI)
        lbl.setStyleSheet(
            f"background: rgba(11, 29, 58, 242); color: {C.WHITE}; "
            f"border: 1px solid {border_col}; border-radius: 9px; padding: 6px 12px;"
        )
        cw = getattr(self, "_central_widget", None)
        max_w = max(180, (cw.width() - 36) if cw is not None else 360)
        lbl.setWordWrap(True)
        lbl.setMaximumWidth(max_w)
        lbl.setText(str(message or "").strip())
        lbl.adjustSize()
        self._position_toast()
        lbl.show()
        lbl.raise_()
        if self._toast_tmr is not None:
            self._toast_tmr.start(max(600, int(duration_ms)))

    def _position_toast(self):
        lbl = getattr(self, "_toast_lbl", None)
        cw = getattr(self, "_central_widget", None)
        if lbl is None or cw is None:
            return
        x = max(12, (cw.width() - lbl.width()) // 2)
        y = 52
        lbl.move(x, y)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._position_toast()

    def _toggle_compact_mode(self):
        entering = not self._compact_mode
        if entering:
            self._normal_geom = self.geometry()
            self._pre_compact_sidebar = self._sidebar_mode
            self._compact_mode = True
            self._switch_page(0)
            if hasattr(self, "_switch_home_tab"):
                self._switch_home_tab(0)
            self._apply_sidebar_mode("hidden", persist=False)
            for attr, vis in (
                ("_home_hero_card", False),
                ("_home_top_strip", False),
                ("_home_quick_card", False),
                ("_compact_header", True),
                ("_top_status_lbl", False),
                ("_vision_btn", False),
            ):
                w = getattr(self, attr, None)
                if w is not None:
                    w.setVisible(vis)
            self.resize(440, 620)
            self._show_toast("Compact Mini-Mode (Ctrl+M)", tone="info")
        else:
            self._compact_mode = False
            for attr, vis in (
                ("_compact_header", False),
                ("_home_hero_card", True),
                ("_home_top_strip", True),
                ("_home_quick_card", True),
                ("_top_status_lbl", True),
                ("_vision_btn", True),
            ):
                w = getattr(self, attr, None)
                if w is not None:
                    w.setVisible(vis)
            self._apply_sidebar_mode(self._pre_compact_sidebar, persist=False)
            if self._normal_geom is not None:
                self.setGeometry(self._normal_geom)
            else:
                self.resize(1280, 760)
            self._show_toast("Full View restored", tone="info")

    def _open_command_palette(self):
        dlg = QDialog(self)
        dlg.setWindowTitle("Quick Command Palette")
        dlg.setMinimumWidth(440)
        dlg.setStyleSheet(f"QDialog {{ background: {C.PANEL}; color: {C.TEXT}; border: 1px solid {C.BORDER_B}; }}")
        dl = QVBoxLayout(dlg)
        dl.setContentsMargins(14, 14, 14, 14)
        dl.setSpacing(10)

        search_inp = QLineEdit()
        search_inp.setPlaceholderText("Jump to page, routine, or action (e.g. Brain, Coding, Compact)...")
        search_inp.setFixedHeight(34)
        search_inp.setFont(QFont(FONT_UI, 9))
        search_inp.setStyleSheet(
            f"QLineEdit {{ background: {C.DARK}; color: {C.WHITE}; border: 1px solid {C.PRI_DIM}; border-radius: 8px; padding: 0 10px; }}"
        )
        dl.addWidget(search_inp)

        lst = QListWidget()
        lst.setMinimumHeight(240)
        lst.setFont(QFont(FONT_UI, 9))
        lst.setStyleSheet(f"""
            QListWidget {{ background: {C.DARK}; color: {C.TEXT}; border: 1px solid {C.BORDER}; border-radius: 8px; padding: 4px; }}
            QListWidget::item {{ padding: 6px 10px; border-radius: 5px; }}
            QListWidget::item:selected {{ background: {C.PRI_GHO}; color: {C.PRI}; }}
        """)
        dl.addWidget(lst)

        entries: list[tuple[str, object]] = [
            (f"Page: {lbl}", lambda _i=idx: self._switch_page(_i))
            for idx, (_ico, lbl) in enumerate(self.NAV_ITEMS)
        ] + [
            ("Routine: Coding Mode", lambda: self._run_text("coding mode")),
            ("Routine: Study Mode", lambda: self._run_text("study mode")),
            ("Routine: Gaming Mode", lambda: self._run_text("gaming mode")),
            ("Routine: Privacy Mode", lambda: self._run_text("privacy mode")),
            ("Action: Analyze Screen (Vision AI)", self._run_screen_vision_now),
            ("Action: Toggle Sidebar (Ctrl+B)", self._cycle_sidebar_mode),
            ("Action: Toggle Compact Mini-Mode (Ctrl+M)", self._toggle_compact_mode),
            ("Action: Toggle Zero-LLM / Auto Router", self._toggle_zero_llm_quick),
            ("Action: Test Microphone Live", self._test_mic),
            ("System: Check for Updates", lambda: self._check_for_updates(manual=True)),
            ("Help: Open English User Guidebook (F1)", lambda: self._open_guidebook("quick_start")),
            ("Action: Quit A.L.G.O.R.A (Ctrl+Q)", self._quit_app),
        ]

        def _populate(query: str = ""):
            q = (query or "").strip().lower()
            lst.clear()
            for title, fn in entries:
                if not q or q in title.lower():
                    it = QListWidgetItem(title)
                    it.setData(Qt.ItemDataRole.UserRole, fn)
                    lst.addItem(it)
            if lst.count() > 0:
                lst.setCurrentRow(0)

        def _trigger_selected():
            cur = lst.currentItem()
            if cur is None:
                return
            fn = cur.data(Qt.ItemDataRole.UserRole)
            dlg.accept()
            if callable(fn):
                fn()

        search_inp.textChanged.connect(_populate)
        search_inp.returnPressed.connect(_trigger_selected)
        lst.itemActivated.connect(lambda _it: _trigger_selected())
        _populate("")
        search_inp.setFocus()
        dlg.exec()

    def _icon_btn(self, icon_name: str, tip: str, slot, color: str = C.TEXT_MED, size: int = 34) -> QPushButton:
        b = QPushButton()
        b.setIcon(svg_icon(icon_name, color, 16))
        b.setIconSize(QSize(16, 16))
        b.setFixedSize(size, size)
        b.setToolTip(tip)
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.setStyleSheet(f"""
            QPushButton {{
                background: {C.PANEL}; border: 1px solid {C.BORDER}; border-radius: 8px;
            }}
            QPushButton:hover {{ background: {C.PRI_GHO}; border-color: {C.PRI}; }}
        """)
        b.clicked.connect(slot)
        return b

    # ── Telemetry & Weather ───────────────────────────────────────
    def _tick_clock(self):
        now = datetime.datetime.now()
        self._clock_lbl.setText(now.strftime("%I:%M %p").lstrip("0"))
        self._date_lbl.setText(now.strftime("%a, %b %d, %Y"))

    def _refresh_home_private_summary(self, pending_count: int | None = None, notes_count: int | None = None):
        if pending_count is not None or notes_count is not None:
            p = int(pending_count or 0)
            n = int(notes_count or 0)
            self._last_counts_summary = f"{p} task{'s' if p != 1 else ''} · {n} note{'s' if n != 1 else ''}"
        if hasattr(self, "_home_private_lbl") and self._home_private_lbl is not None:
            self._home_private_lbl.setText(f"Local Core · {self._last_counts_summary}\n{self._last_sys_summary}")

    def _apply_telemetry(self, snap: dict):
        if self._closing:
            return
        cpu = snap.get("cpu", 0.0)
        ram = snap.get("ram", 0.0)
        disk = snap.get("disk", 0.0)
        gpu = snap.get("gpu", -1.0)
        temp = snap.get("temp", -1.0)
        net_kbps = snap.get("net_kbps", 0.0)
        used_gb = snap.get("ram_used_gb", 0.0)
        tot_gb = snap.get("ram_total_gb", 0.0)
        bat = snap.get("battery", -1.0)
        plugged = snap.get("plugged", True)
        ip = snap.get("ip", "127.0.0.1")

        self._last_sys_summary = f"CPU {cpu:.0f}% · RAM {ram:.0f}% · Disk {disk:.0f}%"
        self._refresh_home_private_summary()

        if hasattr(self, "_gauge_cpu"):
            self._gauge_cpu.set_value(cpu)
        if hasattr(self, "_gauge_ram"):
            self._gauge_ram.set_value(ram)
        if hasattr(self, "_gauge_disk"):
            self._gauge_disk.set_value(disk)
        if hasattr(self, "_gauge_gpu"):
            self._gauge_gpu.set_value(gpu if gpu >= 0 else 0.0)
        if hasattr(self, "_cpu_spark"):
            self._cpu_spark.push(cpu)

        if bat >= 0 and hasattr(self, "_top_bat_lbl"):
            self._top_bat_lbl.setText(f"{bat:.0f}%{'+' if plugged else ''}")
        if hasattr(self, "_top_wifi_ico"):
            self._top_wifi_ico.setToolTip(f"Local IP: {ip} | Net: {net_kbps:.0f} KB/s")

        if hasattr(self, "_sys_ram_donut"):
            self._sys_ram_donut.set_value(ram)
            net_str = f"{net_kbps / 1024:.1f} MB/s" if net_kbps >= 1024 else f"{net_kbps:.0f} KB/s"
            gpu_str = f"{gpu:.0f}% ({temp:.0f} C)" if gpu >= 0 else "N/A"
            self._sys_details_lbl.setText(
                f"CPU Load:   {cpu:.0f}% ({snap.get('cores', 4)} threads)\n"
                f"RAM Used:   {used_gb:.1f} / {tot_gb:.1f} GB ({ram:.0f}%)\n"
                f"Storage:    {disk:.0f}% used\n"
                f"GPU:        {gpu_str}\n"
                f"Network:    {ip}  ({net_str})"
            )

        self.hud.update_telemetry(snap)

    def _fetch_weather_async(self):
        if self._closing:
            return

        def _bg():
            if self._closing:
                return
            from tools.web_qa import get_weather_info
            info = get_weather_info("Dhaka")
            if not self._closing:
                try:
                    self._weather_sig.emit(info)
                except RuntimeError:
                    pass

        threading.Thread(target=_bg, daemon=True).start()

    def _apply_weather(self, info):
        if self._closing or not info:
            return
        txt = f"{info['city']}: {info['temp_c']} C (Feels {info['feels_c']} C) · {info['desc']} · Wind {info['wind_kmph']} km/h"
        if hasattr(self, "_tools_weather_lbl"):
            self._tools_weather_lbl.setText(txt)

    # ── Chat & Recent Activity Updates ────────────────────────────
    def _seed_recent_activity(self):
        if not self.learner:
            return
        try:
            recent = list(self.learner.history or [])[-4:]
            now_s = datetime.datetime.now().strftime("%I:%M %p").lstrip("0")
            for h in recent:
                cmd = (h.get("input") or "").strip()
                if cmd:
                    self._push_activity("sparkles", cmd[:28], h.get("time", now_s)[-8:])
        except Exception:
            pass

    def _push_activity(self, ico_name: str, text: str, ts: str):
        self._recent_activity_items.insert(0, (ico_name, text, ts))
        self._recent_activity_items = self._recent_activity_items[:4]
        for idx, (ico_lbl, txt_lbl, tm_lbl) in enumerate(getattr(self, "_act_rows", ())):
            if idx < len(self._recent_activity_items):
                ic, tx, tm = self._recent_activity_items[idx]
                ico_lbl.setPixmap(svg_pixmap(ic, C.PRI, 14))
                txt_lbl.setText(tx)
                tm_lbl.setText(tm)

    def _clear_all_chats(self):
        if hasattr(self, "_chat") and self._chat is not None:
            self._chat.clear()
        if hasattr(self, "_home_chat") and self._home_chat is not None:
            self._home_chat.clear()
        self._last_bot_reply = ""
        self._show_toast("Conversation cleared", tone="info")

    def _add_chat(self, role: str, text: str):
        now = datetime.datetime.now().strftime("%I:%M %p").lstrip("0")
        text_html = self._esc(text)
        r = (role or "system").strip().lower()

        if r in ("user", "you", "boss"):
            chat_html = (
                f'<table width="100%" cellpadding="0" cellspacing="0" style="margin-top:8px;font-family:\'{FONT_UI}\';">'
                f'<tr><td width="18%"></td><td width="82%" align="right">'
                f'<div style="display:inline-block;background:{C.PRI_GHO};color:{C.WHITE};padding:8px 12px;'
                f'border:1px solid {C.PRI_DIM};border-radius:10px;text-align:left;font-family:\'{FONT_UI}\';">{text_html}</div><br>'
                f'<span style="color:{C.TEXT_DIM};font-size:7pt;">{USER_NAME} · {now}</span></td></tr></table>'
            )
            self._push_activity("mic", f"Asked: {_clip_caption(text, 28)}", now)
            self._subtitle_active = False
            self._console_caption.setText(f'You: "{_clip_caption(text, 90)}"')
        elif r in ("bot", "algora", "assistant"):
            self._last_bot_reply = str(text or "").strip()
            chat_html = (
                f'<table width="100%" cellpadding="0" cellspacing="0" style="margin-top:8px;font-family:\'{FONT_UI}\';">'
                f'<tr><td width="82%" align="left">'
                f'<div style="display:inline-block;background:{C.PANEL2};color:{C.TEXT};padding:8px 12px;'
                f'border:1px solid {C.BORDER_B};border-radius:10px;text-align:left;font-family:\'{FONT_UI}\';">{text_html}</div><br>'
                f'<span style="color:{C.PRI};font-size:7pt;font-weight:bold;">{BOT_NAME.upper()}</span>'
                f' <span style="color:{C.TEXT_DIM};font-size:7pt;">· {now}</span></td><td width="18%"></td></tr></table>'
            )
            short_cap = _clip_caption(text, 120, from_tail=False)
            if not self._subtitle_active:
                self._console_caption.setText(f'"{short_cap}"')
            self._push_activity("check-circle", _clip_caption(text, 28), now)
            if hasattr(self, "_quick_bar") and self._quick_bar is not None:
                self._quick_bar.set_status(short_cap)
        else:
            chat_html = (
                f'<div align="center" style="margin:6px 0;color:{C.ACC};font-size:8pt;font-family:\'{FONT_UI}\';">'
                f'{text_html}</div>'
            )

        if hasattr(self, "_chat") and self._chat is not None:
            self._chat.append(chat_html)
            self._chat.ensureCursorVisible()
        if hasattr(self, "_home_chat") and self._home_chat is not None:
            self._home_chat.append(chat_html)
            self._home_chat.ensureCursorVisible()

    def _esc(self, s: str) -> str:
        return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("\n", "<br>")

    def _send(self):
        text = self._input.text().strip()
        if not text:
            return
        self._input.clear()
        self._run_text(text)

    def _run_text(self, text: str):
        clean = (text or "").strip()
        if not clean:
            return
        now = time.monotonic()
        with self._cmd_lock:
            if clean == self._last_cmd_text and (now - self._last_cmd_ts) < 1.2:
                return
            self._last_cmd_text = clean
            self._last_cmd_ts = now
        self.mark_command_busy(True)
        self.add_message("user", clean)
        if self.on_command:
            self.on_command(clean)

    def _ui_good_feedback(self):
        self._last_feedback_rating = "good"
        toast = "Feedback saved: Good"
        try:
            from core.rl_brain import get_rl_brain

            res = get_rl_brain().record_user_feedback("good")
            if res.get("ok"):
                toast = f"Feedback saved: Good (+{res.get('delta', 5)} XP, {res.get('stage_name', 'Infant')})"
        except Exception:
            pass
        if hasattr(self, "_sync_rl_dashboard"):
            self._sync_rl_dashboard()
        self._show_toast(toast, tone="ok")

    def _ui_copy_last_reply(self):
        txt = (self._last_bot_reply or "").strip()
        if not txt:
            self._show_toast("Nothing to copy yet", tone="warn")
            return
        cb = QApplication.clipboard()
        if cb is not None:
            cb.setText(txt)
        self._show_toast("Copied last reply", tone="ok")

    def _ui_flag_last_command(self):
        from core.command_diagnostics import flag_last_turn

        flagged = flag_last_turn()
        rl_res = {}
        try:
            from core.rl_brain import get_rl_brain

            rl_res = get_rl_brain().record_user_feedback("wrong")
        except Exception:
            rl_res = {}
        if not flagged and not rl_res.get("ok"):
            self.add_message("system", "[WARN] No recent command found to flag yet.")
            self._show_toast("No recent turn to flag", tone="warn")
            return
        self._last_feedback_rating = "wrong"
        if flagged:
            self.add_message(
                "system",
                f"[FLAGGED] Logged '{flagged.get('raw', '')}' ({flagged.get('route', '')}/{flagged.get('intent', '')}) "
                f"into data/command_diagnostics.jsonl for future upgrades.",
            )
        if hasattr(self, "_sync_rl_dashboard"):
            self._sync_rl_dashboard()
        self._show_toast("Feedback logged (-15 XP penalty)", tone="warn")

    def _ui_show_diagnostics(self):
        from PyQt6.QtWidgets import QMessageBox
        from core.command_diagnostics import format_diagnostics_report

        report = format_diagnostics_report(limit=15)
        self.add_message("system", report)
        app_inst = QApplication.instance()
        is_headless = app_inst is not None and app_inst.platformName().lower() in ("offscreen", "minimal")
        if not is_headless:
            QMessageBox.information(self, "A.L.G.O.R.A Command Diagnostics", report)

    # ── Quick Actions / Language / Live Audio & Mic Loop ──────────
    def _sync_mode_pill(self, mode: str):
        m = (mode or "auto").upper()
        if m == "OFF":
            label = "ZERO-LLM"
            short_lbl = "Zero-LLM (0 API)"
        elif m == "OLLAMA":
            label = "LOCAL GPU (0 API)"
            short_lbl = "Local Ollama"
        else:
            label = f"{m} ROUTER"
            short_lbl = f"{m.title()} Router"
        self._mode_pill.setText(label)
        if hasattr(self, "_home_engine_lbl") and self._home_engine_lbl is not None:
            self._home_engine_lbl.setText(short_lbl)

    def _toggle_zero_llm_quick(self):
        from core.llm import get_provider, set_provider
        cur = get_provider()
        nxt = "off" if cur != "off" else "auto"
        set_provider(nxt)
        self._sync_mode_pill(nxt)
        self.hud.set_info(llm=nxt)
        self.add_message("system", "Mode switched: ZERO-LLM (0 API credits)" if nxt == "off" else "Mode switched: AUTO FAILOVER")
        self._refresh_settings_tab()

    def _toggle_lang(self):
        from voice.stt import get_stt_language, set_stt_language
        order = ("auto", "bn", "en")
        cur = get_stt_language()
        nxt = order[(order.index(cur) + 1) % len(order)] if cur in order else "auto"
        set_stt_language(nxt)
        self._apply_lang_ui(nxt)
        self.hud.set_info(stt=nxt)
        label = {"auto": "Auto (Bangla + English)", "bn": "Bangla Only", "en": "English Only"}[nxt]
        self.add_message("system", f"Language: {label}")

    def _apply_lang_ui(self, mode: str):
        code, tip_desc = {
            "auto": ("AUTO", "Bilingual Auto mode: listens for both Bangla and English automatically."),
            "bn": ("BN", "Bangla Only mode: forces speech recognition to expect Bengali."),
            "en": ("EN", "English Only mode: forces speech recognition to expect English."),
        }.get(mode, ("AUTO", "Auto voice listening mode."))
        self._lang_btn.setText(code)
        self._lang_btn.setToolTip(
            format_help_tip(
                f"Voice Recognition Language ({code})",
                tip_desc,
                "Click to cycle between AUTO, BN, and EN.",
            )
        )

    def _restore_saved_ui_state(self):
        try:
            from core.llm import get_provider
            from voice.stt import get_mic_device_name, get_stt_language
            from voice.tts import get_voice

            lang = get_stt_language()
            self._apply_lang_ui(lang)
            self._mic_btn.setToolTip(f"Mic: {get_mic_device_name()}")
            prov = get_provider()
            self._sync_mode_pill(prov)
            self.hud.set_info(voice=get_voice(), stt=lang, llm=prov)
        except Exception:
            pass

    def _show_mic_menu(self):
        from voice.stt import get_mic_device, get_mic_list, set_mic_device
        cur_idx = get_mic_device()
        menu = QMenu(self)
        menu.setStyleSheet(f"""
            QMenu {{
                background: {C.PANEL}; color: {C.TEXT}; border: 1px solid {C.BORDER_B};
                border-radius: 8px; padding: 4px; font-family: '{FONT_UI}'; font-size: 9pt;
            }}
            QMenu::item {{ padding: 6px 18px 6px 12px; border-radius: 4px; }}
            QMenu::item:selected {{ background: {C.PRI_GHO}; color: {C.PRI}; }}
        """)

        hdr = menu.addAction("Select Microphone")
        hdr.setEnabled(False)
        menu.addSeparator()

        d_act = menu.addAction(("* " if cur_idx is None else "  ") + "System Default")
        d_act.setData(None)
        menu.addSeparator()

        for idx, name in get_mic_list():
            short = name[:44] + "..." if len(name) > 44 else name
            act = menu.addAction(("* " if idx == cur_idx else "  ") + f"#{idx}  {short}")
            act.setData(idx)

        menu.addSeparator()
        t_act = menu.addAction("Test Microphone Live")
        t_act.setIcon(svg_icon("audio-lines", C.PRI, 14))
        t_act.setData("TEST")

        pos = self._mic_arrow_btn.mapToGlobal(self._mic_arrow_btn.rect().topLeft())
        chosen = menu.exec(QPoint(pos.x(), pos.y() - menu.sizeHint().height() - 4))
        if not chosen or not chosen.isEnabled():
            return

        data = chosen.data()
        if data == "TEST":
            self._test_mic()
        else:
            res = set_mic_device(data)
            self._mic_btn.setToolTip(res)
            self.add_message("system", res)
            if hasattr(self, "_mic_combo"):
                self._populate_mic_combo()

    def _test_mic(self):
        if self._mic_test_active:
            return
        self._mic_test_active = True
        self._mic_test_lbl.setText("Testing mic (3.5s) — speak normally now...")
        self._console_caption.setText("Testing microphone — speak now...")
        self.set_state("LISTENING")

        def _do_test():
            try:
                from voice.stt import test_mic_live
                res = test_mic_live(
                    duration_sec=3.5,
                    on_level=self.set_audio_level,
                    on_state=lambda st: self.set_state(st),
                )
            except Exception as e:
                res = {"ok": False, "peak_pct": 0, "text": "", "message": f"Mic test error: {e}"}
            if not self._closing:
                try:
                    self._mic_test_done_sig.emit(res)
                except RuntimeError:
                    pass

        threading.Thread(target=_do_test, daemon=True).start()

    def _on_mic_test_done(self, res: dict):
        self._mic_test_active = False
        msg = res.get("message", "Mic test finished.")
        self._mic_test_lbl.setText(msg)
        self._mic_test_lbl.setStyleSheet(f"color: {C.GREEN if res.get('ok') else C.ACC2}; background: transparent;")
        self._console_caption.setText(msg)
        self.add_message("system", msg)
        self.set_audio_level(0.0)
        self.set_state("LISTENING" if self._listening else "READY")

    def _toggle_mic(self):
        if self._listening:
            self._listening = False
            self._mic_session_id += 1
            self.set_audio_level(0.0)
            self.set_state("READY")
            self.add_message("system", "Voice listening stopped.")
        else:
            self._listening = True
            self._mic_session_id += 1
            sid = self._mic_session_id
            self.set_state("LISTENING")
            self.add_message("system", "Voice listening active — speak Bangla or English.")
            threading.Thread(target=self._mic_loop, args=(sid,), daemon=True).start()
        self._style_mic()

    def _is_echo(self, heard: str) -> bool:
        """Prevent Algora's own active/recent TTS output from triggering a self-conversation loop."""
        h = (heard or "").strip().lower()
        if not h:
            return True
        speaking_now = False
        try:
            from voice.tts import is_speaking
            speaking_now = bool(is_speaking())
        except Exception:
            speaking_now = False

        now = time.monotonic()
        with self._cmd_lock:
            entries = list(self._recent_bot_replies)

        for item in entries:
            if isinstance(item, tuple):
                rep, ts = item
            else:
                rep, ts = str(item), now
            if not speaking_now and (now - float(ts)) > 4.0:
                continue
            r = rep.lower()
            if len(h) >= 12 and (h in r or r in h):
                return True
            try:
                from rapidfuzz import fuzz
                if len(h) >= 10 and fuzz.partial_ratio(h, r) >= 80:
                    return True
            except Exception:
                pass
        return False

    def _interrupt_tts_for_barge_in(self):
        try:
            from voice.tts import stop_speaking
            stop_speaking()
            with self._cmd_lock:
                self._tts_cooldown_until = 0.0
            self.set_state("VOICE_DETECTED")
        except Exception:
            pass

    def _apply_barge_in_btn_style(self, enabled: bool):
        if not hasattr(self, "_barge_in_btn"):
            return
        self._barge_in_btn.setText(" Barge-In: ON" if enabled else " Barge-In: OFF")
        self._barge_in_btn.setIcon(svg_icon("mic" if enabled else "mic-off", C.GREEN if enabled else C.TEXT_DIM, 14))
        self._barge_in_btn.setStyleSheet(
            f"QPushButton {{ background: {C.PRI_GHO if enabled else C.PANEL2}; "
            f"color: {C.GREEN if enabled else C.TEXT_DIM}; "
            f"border: 1px solid {C.GREEN_D if enabled else C.BORDER}; border-radius: 6px; padding: 0 10px; }}"
        )

    def _toggle_barge_in(self):
        from core.app_settings import get_setting, set_setting

        nxt = not bool(get_setting("voice_barge_in", True))
        set_setting("voice_barge_in", nxt)
        self._apply_barge_in_btn_style(nxt)
        self.add_message("system", "Voice barge-in ON: you can interrupt while Algora speaks." if nxt else "Voice barge-in OFF.")

    def _apply_wave_overlay_btn_style(self, enabled: bool):
        if not hasattr(self, "_wave_overlay_btn"):
            return
        self._wave_overlay_btn.setText(" Wave Overlay: ON" if enabled else " Wave Overlay: OFF")
        self._wave_overlay_btn.setIcon(svg_icon("activity", C.PRI if enabled else C.TEXT_DIM, 14))
        self._wave_overlay_btn.setStyleSheet(
            f"QPushButton {{ background: {C.PRI_GHO if enabled else C.PANEL2}; "
            f"color: {C.PRI if enabled else C.TEXT_DIM}; "
            f"border: 1px solid {C.PRI_DIM if enabled else C.BORDER}; border-radius: 6px; padding: 0 10px; }}"
        )

    def _toggle_wave_overlay(self):
        from core.app_settings import get_setting, set_setting

        nxt = not bool(get_setting("ambient_wave_overlay", True))
        set_setting("ambient_wave_overlay", nxt)
        self._apply_wave_overlay_btn_style(nxt)
        self._sync_ambient_overlay()
        self.add_message(
            "system",
            "Ambient fluid wave overlay ON (auto-shows outside ALGORA)." if nxt else "Ambient fluid wave overlay OFF.",
        )

    def _apply_tray_mode_btn_style(self, enabled: bool):
        if not hasattr(self, "_tray_mode_btn"):
            return
        self._tray_mode_btn.setText(" Tray Mode: ON" if enabled else " Tray Mode: OFF")
        self._tray_mode_btn.setIcon(svg_icon("monitor", C.PRI if enabled else C.TEXT_DIM, 14))
        self._tray_mode_btn.setStyleSheet(
            f"QPushButton {{ background: {C.PRI_GHO if enabled else C.PANEL2}; "
            f"color: {C.PRI if enabled else C.TEXT_DIM}; "
            f"border: 1px solid {C.PRI_DIM if enabled else C.BORDER}; border-radius: 6px; padding: 0 10px; }}"
        )

    def _toggle_tray_mode(self):
        from core.app_settings import get_setting, set_setting

        nxt = not bool(get_setting("minimize_to_tray", True))
        set_setting("minimize_to_tray", nxt)
        self._apply_tray_mode_btn_style(nxt)
        self.add_message(
            "system",
            "System Tray Mode ON: closing window keeps ALGORA running in background."
            if nxt
            else "System Tray Mode OFF: closing window exits ALGORA.",
        )

    def _handle_recognized_voice(self, text: str, exit_words: tuple[str, ...]) -> bool:
        """Process recognized voice text; returns True if the listening loop should stop."""
        if any(w in text.lower() for w in exit_words):
            self._listening = False
            self._mic_session_id += 1
            try:
                self._mic_style_sig.emit()
            except RuntimeError:
                pass
            self.set_state("READY")
            return True
        self._run_text(text)
        return False

    def _mic_loop(self, session_id: int):
        try:
            from core.app_settings import get_setting
            from voice.stt import listen, listen_barge_in
            from voice.tts import is_audio_playing, is_speaking
        except Exception:
            return

        exit_words = ("বন্ধ হও", "exit", "quit", "stop listening")
        on_lvl = lambda lvl: self.set_audio_level(lvl) if (session_id == self._mic_session_id and self._listening) else None
        on_st = lambda st: self.set_state(st) if (session_id == self._mic_session_id and self._listening and not self._processing_cmd) else None
        on_barge_st = lambda st: self.set_state(st) if (session_id == self._mic_session_id and self._listening and (not self._processing_cmd or st in ("VOICE_DETECTED", "RECOGNIZING"))) else None

        while not self._closing and self._listening and session_id == self._mic_session_id:
            if self._muted or self._mic_test_active:
                self.set_audio_level(0.0)
                time.sleep(0.15)
                continue

            if is_speaking():
                if not get_setting("voice_barge_in", True):
                    self.set_audio_level(0.0)
                    time.sleep(0.15)
                    continue

                interrupted, text = listen_barge_in(
                    is_speaking_fn=is_speaking,
                    is_audio_playing_fn=is_audio_playing,
                    on_interrupt=self._interrupt_tts_for_barge_in,
                    on_level=on_lvl,
                    on_state=on_barge_st,
                    should_abort=lambda: (
                        self._closing
                        or session_id != self._mic_session_id
                        or not self._listening
                        or self._muted
                    ),
                )
                self.set_audio_level(0.0)
                if self._closing or not self._listening or session_id != self._mic_session_id:
                    break
                if not interrupted:
                    continue
                if not text or self._is_echo(text):
                    self.set_state("LISTENING")
                    continue
                if _is_interrupt_only_phrase(text):
                    stopped_scroll = False
                    try:
                        from tools.browser import Browser
                        br = Browser()
                        if br.is_scrolling():
                            br.stop_scroll()
                            stopped_scroll = True
                    except Exception:
                        pass
                    self.add_message("system", "Stopped scrolling — listening." if stopped_scroll else "Interrupted — listening.")
                    self.set_state("LISTENING")
                    continue
                from utils.nlp import strip_leading_interrupt_prefix
                cleaned_text = strip_leading_interrupt_prefix(text)
                if cleaned_text:
                    text = cleaned_text
                if self._handle_recognized_voice(text, exit_words):
                    break
                continue

            if self._processing_cmd or self._state == "THINKING":
                self.set_audio_level(0.0)
                time.sleep(0.12)
                continue

            if time.monotonic() < self._tts_cooldown_until:
                self.set_audio_level(0.0)
                time.sleep(0.10)
                continue

            self.set_state("LISTENING")
            text = listen(
                prompt=False,
                on_level=on_lvl,
                on_state=on_st,
                should_abort=lambda: (
                    self._closing
                    or session_id != self._mic_session_id
                    or not self._listening
                    or self._muted
                    or is_speaking()
                    or self._processing_cmd
                ),
            )
            self.set_audio_level(0.0)

            if self._closing or not self._listening or session_id != self._mic_session_id:
                break
            if not text or is_speaking() or (time.monotonic() < self._tts_cooldown_until):
                continue
            if self._is_echo(text):
                try:
                    from core.command_diagnostics import record_turn
                    record_turn(
                        raw_input=text,
                        normalized_input=text,
                        route="stt_echo_dropped",
                        intent="dropped",
                        response="",
                        source="voice",
                        status="dropped",
                    )
                except Exception:
                    pass
                continue
            if self._handle_recognized_voice(text, exit_words):
                break

    def _on_hud_logo_clicked(self):
        if self._closing:
            return
        if self._state == "SPEAKING":
            self._stop_tts()
        else:
            self._toggle_mic()

    def _toggle_mute(self):
        self._muted = not self._muted
        self.hud.muted = self._muted
        if hasattr(self, "_sidebar_logo"):
            self._sidebar_logo.set_muted(self._muted)
        if hasattr(self, "_compact_logo"):
            self._compact_logo.set_muted(self._muted)
        if hasattr(self, "_ambient_overlay"):
            self._ambient_overlay.set_muted(self._muted)
        if self._muted:
            self.set_audio_level(0.0)
            self.set_state("MUTED")
            self._mute_btn.setIcon(svg_icon("volume-x", C.OFF, 16))
            self.add_message("system", "Microphone muted.")
        else:
            self.set_state("LISTENING" if self._listening else "READY")
            self._mute_btn.setIcon(svg_icon("volume-2", C.TEXT_MED, 16))
            self.add_message("system", "Microphone active.")
        self._style_mic()

    def _toggle_fullscreen(self):
        if self.isFullScreen():
            self.showNormal()
        else:
            self.showFullScreen()

    def _stop_tts(self):
        try:
            from voice.tts import stop_speaking
            stop_speaking()
            try:
                from tools.browser import Browser
                br = Browser()
                if br.is_scrolling():
                    br.stop_scroll()
            except Exception:
                pass
            self.mark_command_done(cooldown_sec=0.4)
            self.set_state("LISTENING" if self._listening else "READY")
        except Exception:
            pass

    def _style_mic(self):
        if self._muted:
            bg, bd, ico_name, col = C.OFF_GHO, C.OFF, "mic-off", C.OFF
        elif self._listening:
            bg, bd, ico_name, col = C.PRI_GHO, C.PRI, "mic", C.PRI
        else:
            bg, bd, ico_name, col = C.PANEL, C.BORDER_B, "mic", C.PRI_DIM

        self._mic_btn.setIcon(svg_icon(ico_name, col, 17))
        self._mic_btn.setStyleSheet(f"""
            QPushButton {{
                background: {bg}; border: 2px solid {bd}; border-radius: 18px;
            }}
            QPushButton:hover {{ border-color: {C.PRI}; background: {C.PRI_GHO}; }}
        """)
        if hasattr(self, "_quick_bar") and self._quick_bar is not None:
            self._quick_bar.set_listening(self._listening and not self._muted)
        self._sync_center_voice_pill()
        if self._state != "SPEAKING" and self._subtitle_active:
            self._subtitle_active = False
            if self._last_subtitle_words:
                self._apply_live_subtitle(" ".join(self._last_subtitle_words), -1, self._last_subtitle_words)

    def _sync_center_voice_pill(self):
        st = self._state
        if self._muted:
            text, bd, bg, fg = "  Muted (F4)", C.OFF, C.OFF_GHO, C.OFF
        elif st == "VOICE_DETECTED":
            text, bd, bg, fg = "  Hearing You...", "#7CF3FF", C.PRI_GHO, C.WHITE
        elif st == "RECOGNIZING":
            text, bd, bg, fg = "  Recognizing...", C.ACC2, C.PRI_GHO, C.ACC2
        elif st == "THINKING":
            text, bd, bg, fg = "  Thinking...", C.VIOLET, C.PANEL2, C.WHITE
        elif st == "SPEAKING":
            text, bd, bg, fg = "  Speaking...", C.GREEN, C.PRI_GHO, C.GREEN
        elif self._listening or st == "LISTENING":
            text, bd, bg, fg = "  Listening...", C.PRI, C.PRI_GHO, C.WHITE
        else:
            text, bd, bg, fg = "  Click to Speak", C.PRI_DIM, C.PANEL, C.TEXT

        self._center_voice_btn.setText(text)
        self._center_voice_btn.setIcon(svg_icon("mic-off" if self._muted else "mic", fg, 17))
        self._center_voice_btn.setStyleSheet(f"""
            QPushButton {{
                background: {bg}; color: {fg};
                border: 2px solid {bd}; border-radius: 19px; padding: 0 18px;
            }}
            QPushButton:hover {{ border-color: {C.PRI}; color: {C.WHITE}; }}
        """)

    def _apply_state(self, state: str):
        if self._closing:
            return
        self._state = state or "READY"
        self._busy = self._state in ("THINKING", "SPEAKING")
        self.hud.state = self._state
        self.hud.speaking = (self._state == "SPEAKING")
        self._equalizer.set_mode(self._state)
        if hasattr(self, "_sidebar_logo"):
            self._sidebar_logo.set_state("MUTED" if self._muted else self._state)
        if hasattr(self, "_compact_logo"):
            self._compact_logo.set_state("MUTED" if self._muted else self._state)
        if hasattr(self, "_ambient_overlay"):
            self._ambient_overlay.set_state("MUTED" if self._muted else self._state)

        status_map = {
            "READY": ("Ready to Assist", C.TEXT),
            "LISTENING": ("Listening for Voice...", C.PRI),
            "VOICE_DETECTED": ("Hearing Voice Input...", "#7CF3FF"),
            "RECOGNIZING": ("Recognizing Speech...", C.ACC2),
            "THINKING": ("Processing Request...", C.VIOLET),
            "SPEAKING": ("Speaking Response...", C.GREEN),
            "MUTED": ("Microphone Muted", C.OFF),
        }
        msg, col = status_map.get(self._state, ("Ready to Assist", C.TEXT))
        self._top_status_lbl.setText(msg)
        self._top_status_lbl.setStyleSheet(f"color: {col}; background: transparent; border: none;")
        if hasattr(self, "_compact_status_lbl"):
            self._compact_status_lbl.setText(msg)
            self._compact_status_lbl.setStyleSheet(f"color: {col}; background: transparent; border: none;")
        if hasattr(self, "_hero_mic_pill"):
            pill_lbl = {
                "READY": "Mic ready",
                "LISTENING": "Listening",
                "VOICE_DETECTED": "Hearing voice",
                "RECOGNIZING": "Recognizing",
                "THINKING": "Thinking",
                "SPEAKING": "Speaking",
                "MUTED": "Mic muted",
            }.get(self._state, "Mic ready")
            self._hero_mic_pill.setText(pill_lbl)
            self._hero_mic_pill.setStyleSheet(
                f"color: {col}; background: rgba(14, 32, 62, 190); "
                f"border: 1px solid {C.BORDER}; border-radius: 10px; padding: 3px 10px;"
            )
        if hasattr(self, "_sb_dot") and hasattr(self, "_sidebar_status_lbl"):
            dot_c = C.OFF if self._muted else (C.PRI if self._listening else C.GREEN)
            self._sb_dot.setStyleSheet(f"background: {dot_c}; border-radius: 4px; border: none;")
            self._sidebar_status_lbl.setText("Muted" if self._muted else ("Listening" if self._listening else "Algora Online"))
        if hasattr(self, "_quick_bar") and self._quick_bar is not None:
            self._quick_bar.set_listening(self._listening and not self._muted)
            if self._state in ("LISTENING", "VOICE_DETECTED", "RECOGNIZING", "THINKING", "SPEAKING", "MUTED"):
                self._quick_bar.set_status(f"{self._state}  |  {msg}")
        self._sync_center_voice_pill()
        if self._state != "SPEAKING" and self._subtitle_active:
            self._subtitle_active = False
            if self._last_subtitle_words:
                self._apply_live_subtitle(" ".join(self._last_subtitle_words), -1, self._last_subtitle_words)

    def _apply_audio_level(self, level: float):
        if self._closing:
            return
        lv = max(0.0, min(1.0, float(level)))
        pct = int(round(lv * 100))
        self.hud.set_audio_level(lv)
        self._equalizer.set_level(lv)
        if hasattr(self, "_sidebar_logo"):
            self._sidebar_logo.set_audio_level(lv)
        if hasattr(self, "_compact_logo"):
            self._compact_logo.set_audio_level(lv)
        if hasattr(self, "_ambient_overlay"):
            self._ambient_overlay.set_audio_level(lv)
        self._mic_meter.setValue(pct)
        if hasattr(self, "_voice_page_meter"):
            self._voice_page_meter.setValue(pct)

    def _apply_speech_level(self, level: float):
        if self._closing:
            return
        lv = max(0.0, min(1.0, float(level)))
        self.hud.set_speech_level(lv)
        if hasattr(self, "_sidebar_logo"):
            self._sidebar_logo.set_speech_level(lv)
        if hasattr(self, "_compact_logo"):
            self._compact_logo.set_speech_level(lv)
        if hasattr(self, "_ambient_overlay"):
            self._ambient_overlay.set_speech_level(lv)
        if self._state == "SPEAKING":
            self.hud.set_audio_level(lv)
            self._equalizer.set_level(lv)

    def _apply_hud_info(self, voice: str, stt: str, llm: str):
        if self._closing:
            return
        self.hud.set_info(voice=voice, stt=stt, llm=llm)
        self._sync_mode_pill(llm)

    def _on_stream_chunk(self, delta: str):
        if self._closing or not delta:
            return
        self._stream_buf += delta
        if hasattr(self, "_stream_lbl"):
            self._stream_lbl.setText(self._stream_buf)
            if not self._stream_lbl.isVisible():
                self._stream_lbl.show()
        if hasattr(self, "_home_stream_lbl"):
            self._home_stream_lbl.setText(self._stream_buf)
            if not self._home_stream_lbl.isVisible():
                self._home_stream_lbl.show()
        short_cap = _clip_caption(self._stream_buf, 110, from_tail=True)
        if short_cap.strip() and not self._subtitle_active:
            self._console_caption.setText(f'Streaming: "{short_cap}"')

    def _apply_live_subtitle(self, text: str, word_index: int, words_obj):
        if self._closing:
            return
        words = list(words_obj) if words_obj else (text or "").split()
        if not words:
            self._subtitle_active = False
            return
        self._last_subtitle_words = words
        self._subtitle_active = (word_index >= 0)
        cap_w = self._console_caption.width()
        max_px = max(280, cap_w - 36) if cap_w > 120 else None
        fm = QFontMetrics(self._console_caption.font())
        html_cap = build_karaoke_subtitle_html(
            words,
            active_idx=word_index,
            max_line_px=max_px,
            measure_fn=fm.horizontalAdvance if max_px else None,
        )
        self._console_caption.setText(html_cap)

    def _on_stream_clear(self):
        self._stream_buf = ""
        if hasattr(self, "_stream_lbl"):
            self._stream_lbl.clear()
            self._stream_lbl.hide()
        if hasattr(self, "_home_stream_lbl"):
            self._home_stream_lbl.clear()
            self._home_stream_lbl.hide()

    # ── Public Thread-Safe API ────────────────────────────────────
    def stream_bot_chunk(self, delta: str):
        if self._closing or not delta:
            return
        try:
            self._stream_chunk_sig.emit(delta)
        except RuntimeError:
            pass

    def clear_bot_stream(self):
        if self._closing:
            return
        try:
            self._stream_clear_sig.emit()
        except RuntimeError:
            pass

    def add_message(self, role: str, text: str):
        if self._closing:
            return
        try:
            self._log_sig.emit(role, text)
        except RuntimeError:
            pass

    def set_state(self, state: str):
        if self._closing:
            return
        try:
            self._state_sig.emit(state)
        except RuntimeError:
            pass

    def set_audio_level(self, level: float):
        if self._closing:
            return
        try:
            self._audio_level_sig.emit(float(level))
        except RuntimeError:
            pass

    def set_speech_level(self, level: float):
        if self._closing:
            return
        try:
            self._speech_level_sig.emit(float(level))
        except RuntimeError:
            pass

    def set_live_subtitle(self, text: str, word_index: int, words: list[str] | None = None):
        if self._closing:
            return
        try:
            self._subtitle_sig.emit(str(text or ""), int(word_index), list(words) if words else [])
        except RuntimeError:
            pass

    def update_stats(self):
        if self._closing:
            return
        try:
            self._stats_sig.emit({})
        except RuntimeError:
            pass

    def refresh_memory(self):
        if self._closing:
            return
        try:
            self._mem_refresh_sig.emit()
        except RuntimeError:
            pass

    def sync_hud_info(self, voice: str = "", stt: str = "", llm: str = ""):
        if self._closing:
            return
        try:
            self._hud_info_sig.emit(voice, stt, llm)
        except RuntimeError:
            pass

    def mark_processing(self, busy: bool = True):
        with self._cmd_lock:
            self._processing_cmd = bool(busy)
            self._command_in_flight = bool(busy)

    def mark_command_busy(self, busy: bool = True):
        self.mark_processing(busy)

    def record_speaking_reply(self, reply: str):
        clean = (reply or "").strip()
        if not clean:
            return
        now = time.monotonic()
        with self._cmd_lock:
            if not self._recent_bot_replies or self._recent_bot_replies[-1][0] != clean:
                self._recent_bot_replies.append((clean, now))
            else:
                self._recent_bot_replies[-1] = (clean, now)

    def mark_command_done(self, last_reply: str = "", cooldown_sec: float = 0.8):
        now = time.monotonic()
        with self._cmd_lock:
            self._processing_cmd = False
            self._command_in_flight = False
            self._tts_cooldown_until = now + max(0.0, float(cooldown_sec))
            clean = (last_reply or "").strip()
            if clean:
                if not self._recent_bot_replies or self._recent_bot_replies[-1][0] != clean:
                    self._recent_bot_replies.append((clean, now))
                else:
                    self._recent_bot_replies[-1] = (clean, now)


class AlgoraQtApp:
    def __init__(self, on_command=None, learner=None):
        self.app = QApplication.instance() or QApplication(sys.argv)
        self.app.setStyle("Fusion")
        configure_bangla_fonts()
        self.window = AlgoraWindow(on_command=on_command, learner=learner)
        self.window.show()

    def add_message(self, role: str, text: str):
        self.window.add_message(role, text)

    def stream_bot_chunk(self, delta: str):
        self.window.stream_bot_chunk(delta)

    def clear_bot_stream(self):
        self.window.clear_bot_stream()

    def set_state(self, state: str):
        self.window.set_state(state)

    def set_audio_level(self, level: float):
        self.window.set_audio_level(level)

    def set_speech_level(self, level: float):
        self.window.set_speech_level(level)

    def set_live_subtitle(self, text: str, word_index: int, words: list[str] | None = None):
        self.window.set_live_subtitle(text, word_index, words)

    def update_stats(self):
        self.window.update_stats()

    def refresh_memory(self):
        self.window.refresh_memory()

    def sync_hud_info(self, voice: str = "", stt: str = "", llm: str = ""):
        self.window.sync_hud_info(voice=voice, stt=stt, llm=llm)

    def mark_processing(self, busy: bool = True):
        self.window.mark_processing(busy)

    def mark_command_busy(self, busy: bool = True):
        self.window.mark_command_busy(busy)

    def record_speaking_reply(self, reply: str):
        self.window.record_speaking_reply(reply)

    def mark_command_done(self, last_reply: str = "", cooldown_sec: float = 0.8):
        self.window.mark_command_done(last_reply=last_reply, cooldown_sec=cooldown_sec)

    def run(self):
        self.app.exec()
