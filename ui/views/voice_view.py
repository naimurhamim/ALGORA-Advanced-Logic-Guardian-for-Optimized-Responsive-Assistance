# -*- coding: utf-8 -*-
"""
A.L.G.O.R.A 2.0 -- Voice Assistant & Transcript View Mixin (Zero Emojis)
"""

import threading

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from ui.dashboard_widgets import GlassCard
from ui.guidebook_dialog import format_help_tip
from ui.icons import svg_icon
from ui.qt_theme import C, FONT_MONO, FONT_UI, INPUT_CSS, SCROLLBAR_CSS


class VoiceViewMixin:
    """Builds the Voice Assistant & Live Conversation view and voice/mic helpers."""

    # ── Page 1: Voice Assistant & Live Conversation ───────────────
    def _build_voice_view(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(16, 12, 16, 12)
        lay.setSpacing(10)

        # Live Voice Diagnostics & Control Strip
        diag = GlassCard(
            "Voice Input & Live Microphone Check",
            "mic",
            help_tip=(
                "Lets you select your input microphone, run a 3.5-second live audio check, toggle Barge-In / Desktop Sphere / System Tray, "
                "and choose separate English & Bangla neural speech voices. "
                "What to do: Pick your mic, click Test Mic Live to check the meter, then filter & set your EN and BN voices."
            ),
            guide_cb=self._open_guidebook,
            guide_topic="voice_mic",
            guide_tip="Open Voice, Microphone & Screen Vision setup instructions.",
        )
        row1 = QHBoxLayout()
        row1.setSpacing(8)

        lbl_m = QLabel("Microphone:")
        lbl_m.setFont(QFont(FONT_UI, 9))
        lbl_m.setStyleSheet(f"color: {C.TEXT_MED}; background: transparent; border: none;")
        row1.addWidget(lbl_m)

        self._mic_combo = QComboBox()
        self._mic_combo.setFixedHeight(32)
        self._mic_combo.setFont(QFont(FONT_UI, 9))
        self._mic_combo.setStyleSheet(f"""
            QComboBox {{
                background: {C.PANEL2}; color: {C.WHITE};
                border: 1px solid {C.BORDER_B}; border-radius: 6px; padding: 0 10px;
            }}
        """)
        self._populate_mic_combo()
        self._mic_combo.currentIndexChanged.connect(self._on_mic_combo_changed)
        row1.addWidget(self._mic_combo, stretch=1)

        self._test_mic_btn = QPushButton("  Test Mic Live (3.5s)")
        self._test_mic_btn.setIcon(svg_icon("audio-lines", C.PRI, 15))
        self._test_mic_btn.setFixedHeight(32)
        self._test_mic_btn.setFont(QFont(FONT_UI, 9, QFont.Weight.DemiBold))
        self._test_mic_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._test_mic_btn.setStyleSheet(f"""
            QPushButton {{
                background: {C.PRI_GHO}; color: {C.PRI};
                border: 1px solid {C.PRI_DIM}; border-radius: 6px; padding: 0 14px;
            }}
            QPushButton:hover {{ border-color: {C.PRI}; color: {C.WHITE}; }}
        """)
        self._test_mic_btn.clicked.connect(self._test_mic)
        row1.addWidget(self._test_mic_btn)

        from core.app_settings import get_setting

        self._barge_in_btn = QPushButton()
        self._barge_in_btn.setFixedHeight(32)
        self._barge_in_btn.setFont(QFont(FONT_UI, 8, QFont.Weight.DemiBold))
        self._barge_in_btn.setToolTip("Allow speaking while Algora talks to interrupt and listen immediately")
        self._barge_in_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._apply_barge_in_btn_style(bool(get_setting("voice_barge_in", True)))
        self._barge_in_btn.clicked.connect(self._toggle_barge_in)
        row1.addWidget(self._barge_in_btn)

        self._wave_overlay_btn = QPushButton()
        self._wave_overlay_btn.setFixedHeight(32)
        self._wave_overlay_btn.setFont(QFont(FONT_UI, 8, QFont.Weight.DemiBold))
        self._wave_overlay_btn.setToolTip("Show transparent fluid wave on desktop whenever you switch away from ALGORA")
        self._wave_overlay_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._apply_wave_overlay_btn_style(bool(get_setting("ambient_wave_overlay", True)))
        self._wave_overlay_btn.clicked.connect(self._toggle_wave_overlay)
        row1.addWidget(self._wave_overlay_btn)

        self._tray_mode_btn = QPushButton()
        self._tray_mode_btn.setFixedHeight(32)
        self._tray_mode_btn.setFont(QFont(FONT_UI, 8, QFont.Weight.DemiBold))
        self._tray_mode_btn.setToolTip("Keep ALGORA running in System Tray when window closes")
        self._tray_mode_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._apply_tray_mode_btn_style(bool(get_setting("minimize_to_tray", True)))
        self._tray_mode_btn.clicked.connect(self._toggle_tray_mode)
        row1.addWidget(self._tray_mode_btn)

        clr_btn = QPushButton("  Clear Log")
        clr_btn.setIcon(svg_icon("trash-2", C.TEXT_MED, 14))
        clr_btn.setFixedHeight(32)
        clr_btn.setFont(QFont(FONT_UI, 8))
        clr_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        clr_btn.setStyleSheet(f"QPushButton {{ background: {C.PANEL2}; color: {C.TEXT_MED}; border: 1px solid {C.BORDER}; border-radius: 6px; padding: 0 10px; }}")
        clr_btn.clicked.connect(lambda: self._chat.clear())
        row1.addWidget(clr_btn)
        diag.body.addLayout(row1)

        # TTS Voice Engine Catalog Row (302+ voices from voice_engine/voices.txt)
        from voice.tts import get_bangla_voice, get_english_voice

        tts_hdr = QHBoxLayout()
        tts_hdr.setSpacing(8)
        lbl_v = QLabel("Voice Engine:")
        lbl_v.setFont(QFont(FONT_UI, 9, QFont.Weight.DemiBold))
        lbl_v.setStyleSheet(f"color: {C.TEXT_MED}; background: transparent; border: none;")
        tts_hdr.addWidget(lbl_v)

        self._active_voices_lbl = QLabel(f"EN: {get_english_voice()}  |  BN: {get_bangla_voice()}")
        self._active_voices_lbl.setFont(QFont(FONT_MONO, 8))
        self._active_voices_lbl.setStyleSheet(f"color: {C.PRI}; background: transparent; border: none;")
        tts_hdr.addWidget(self._active_voices_lbl)
        tts_hdr.addStretch()
        diag.body.addLayout(tts_hdr)

        tts_row = QHBoxLayout()
        tts_row.setSpacing(6)

        self._voice_filter_combo = QComboBox()
        self._voice_filter_combo.setFixedSize(96, 32)
        self._voice_filter_combo.setFont(QFont(FONT_UI, 8))
        self._voice_filter_combo.setStyleSheet(f"QComboBox {{ background: {C.PANEL2}; color: {C.TEXT}; border: 1px solid {C.BORDER}; border-radius: 6px; padding: 0 6px; }}")
        for flabel, fkey in [("All", "all"), ("English", "en"), ("Bangla", "bn"), ("Female", "female"), ("Male", "male")]:
            self._voice_filter_combo.addItem(flabel, fkey)
        tts_row.addWidget(self._voice_filter_combo)

        self._voice_search_inp = QLineEdit()
        self._voice_search_inp.setPlaceholderText("Search voices (e.g. Ana, Sonia, bn-BD)...")
        self._voice_search_inp.setFixedHeight(32)
        self._voice_search_inp.setFont(QFont(FONT_UI, 8))
        self._voice_search_inp.setStyleSheet(INPUT_CSS)
        tts_row.addWidget(self._voice_search_inp, stretch=1)

        self._voice_combo = QComboBox()
        self._voice_combo.setFixedHeight(32)
        self._voice_combo.setFont(QFont(FONT_UI, 8))
        self._voice_combo.setStyleSheet(f"""
            QComboBox {{
                background: {C.PANEL2}; color: {C.WHITE};
                border: 1px solid {C.BORDER_B}; border-radius: 6px; padding: 0 8px;
            }}
        """)
        tts_row.addWidget(self._voice_combo, stretch=2)

        self._voice_filter_combo.currentIndexChanged.connect(self._populate_voice_combo)
        self._voice_search_inp.textChanged.connect(self._populate_voice_combo)
        self._populate_voice_combo()

        set_en_b = QPushButton("Set EN")
        set_en_b.setFixedHeight(32)
        set_en_b.setFont(QFont(FONT_UI, 8, QFont.Weight.Bold))
        set_en_b.setToolTip("Use selected voice as English TTS")
        set_en_b.setCursor(Qt.CursorShape.PointingHandCursor)
        set_en_b.setStyleSheet(f"QPushButton {{ background: {C.PRI_GHO}; color: {C.PRI}; border: 1px solid {C.PRI_DIM}; border-radius: 6px; padding: 0 10px; }}")
        set_en_b.clicked.connect(lambda: self._apply_picked_voice(self._voice_combo.currentData(), target="en"))
        tts_row.addWidget(set_en_b)

        set_bn_b = QPushButton("Set BN")
        set_bn_b.setFixedHeight(32)
        set_bn_b.setFont(QFont(FONT_UI, 8, QFont.Weight.Bold))
        set_bn_b.setToolTip("Use selected voice as Bangla TTS")
        set_bn_b.setCursor(Qt.CursorShape.PointingHandCursor)
        set_bn_b.setStyleSheet(f"QPushButton {{ background: {C.PRI_GHO}; color: {C.GREEN}; border: 1px solid {C.GREEN_D}; border-radius: 6px; padding: 0 10px; }}")
        set_bn_b.clicked.connect(lambda: self._apply_picked_voice(self._voice_combo.currentData(), target="bn"))
        tts_row.addWidget(set_bn_b)

        prev_btn = QPushButton(" Preview")
        prev_btn.setIcon(svg_icon("play", C.PRI, 13))
        prev_btn.setFixedHeight(32)
        prev_btn.setFont(QFont(FONT_UI, 8, QFont.Weight.DemiBold))
        prev_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        prev_btn.setStyleSheet(f"QPushButton {{ background: {C.PANEL2}; color: {C.WHITE}; border: 1px solid {C.BORDER_B}; border-radius: 6px; padding: 0 10px; }}")
        prev_btn.clicked.connect(lambda: self._preview_voice(self._voice_combo.currentData()))
        tts_row.addWidget(prev_btn)

        stop_v_btn = QPushButton()
        stop_v_btn.setIcon(svg_icon("volume-x", C.OFF_DIM, 14))
        stop_v_btn.setFixedSize(32, 32)
        stop_v_btn.setToolTip("Stop Speaking")
        stop_v_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        stop_v_btn.setStyleSheet(f"QPushButton {{ background: {C.PANEL2}; border: 1px solid {C.BORDER}; border-radius: 6px; }}")
        stop_v_btn.clicked.connect(self._stop_tts)
        tts_row.addWidget(stop_v_btn)
        diag.body.addLayout(tts_row)

        row2 = QHBoxLayout()
        row2.setSpacing(10)
        sig_txt = QLabel("Live Audio Level:")
        sig_txt.setFont(QFont(FONT_UI, 8))
        sig_txt.setStyleSheet(f"color: {C.TEXT_DIM}; background: transparent; border: none;")
        row2.addWidget(sig_txt)

        self._voice_page_meter = QProgressBar()
        self._voice_page_meter.setRange(0, 100)
        self._voice_page_meter.setValue(0)
        self._voice_page_meter.setFixedHeight(10)
        self._voice_page_meter.setTextVisible(False)
        self._voice_page_meter.setStyleSheet(f"""
            QProgressBar {{ background: {C.BAR_BG}; border: 1px solid {C.BORDER}; border-radius: 5px; }}
            QProgressBar::chunk {{
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {C.BLUE}, stop:0.6 {C.PRI}, stop:1 {C.GREEN});
                border-radius: 4px;
            }}
        """)
        row2.addWidget(self._voice_page_meter, stretch=1)

        self._mic_test_lbl = QLabel("Press Test Mic Live or Click to Speak — meter responds in real time.")
        self._mic_test_lbl.setFont(QFont(FONT_UI, 8))
        self._mic_test_lbl.setStyleSheet(f"color: {C.TEXT_MED}; background: transparent; border: none;")
        row2.addWidget(self._mic_test_lbl, stretch=1)
        diag.body.addLayout(row2)
        lay.addWidget(diag)

        # Full Chat Transcript
        chat_card = GlassCard(
            "Conversation Transcript",
            "message-square",
            help_tip=(
                "Complete scrollable log of your voice/text commands, replies, and system events in this session. "
                "What to do: Scroll through previous responses here, or click Clear Log above to start fresh."
            ),
        )
        self._chat = QTextEdit()
        self._chat.setReadOnly(True)
        chat_font = QFont(FONT_UI, 10)
        self._chat.setFont(chat_font)
        self._chat.document().setDefaultFont(chat_font)
        self._chat.setStyleSheet(f"""
            QTextEdit {{
                background: {C.DARK}; color: {C.TEXT}; border: 1px solid {C.BORDER};
                border-radius: 8px; padding: 10px;
            }}
            {SCROLLBAR_CSS}
        """)
        chat_card.body.addWidget(self._chat, stretch=1)

        self._stream_lbl = QLabel("")
        self._stream_lbl.setWordWrap(True)
        self._stream_lbl.setFont(QFont(FONT_UI, 9))
        self._stream_lbl.setStyleSheet(
            f"background: {C.PANEL2}; color: {C.TEXT}; border: 1px solid {C.BORDER_B};"
            f"border-left: 3px solid {C.PRI}; border-radius: 6px; padding: 8px 10px;"
        )
        self._stream_lbl.hide()
        chat_card.body.addWidget(self._stream_lbl)

        lay.addWidget(chat_card, stretch=1)
        return page

    def _populate_mic_combo(self):
        from voice.stt import get_mic_device, get_mic_list

        self._mic_combo.blockSignals(True)
        self._mic_combo.clear()
        self._mic_combo.addItem("System Default Microphone", None)
        cur = get_mic_device()
        sel_row = 0
        for idx, name in get_mic_list():
            self._mic_combo.addItem(f"#{idx} {name}", idx)
            if idx == cur:
                sel_row = self._mic_combo.count() - 1
        self._mic_combo.setCurrentIndex(sel_row)
        self._mic_combo.blockSignals(False)

    def _on_mic_combo_changed(self, combo_idx: int):
        if combo_idx < 0:
            return
        from voice.stt import set_mic_device

        dev_idx = self._mic_combo.itemData(combo_idx)
        res = set_mic_device(dev_idx)
        self.add_message("system", res)
        self._mic_btn.setToolTip(res)

    def _fill_voice_combo(self, combo: QComboBox, filter_mode: str, query: str, selected_id: str | None = None):
        from voice.tts import get_english_voice, load_voice_catalog

        q = (query or "").strip().lower()
        target = selected_id or get_english_voice()
        combo.blockSignals(True)
        combo.clear()
        sel_row = 0
        for item in load_voice_catalog():
            if filter_mode == "en" and item["lang"] != "en":
                continue
            if filter_mode == "bn" and item["lang"] != "bn":
                continue
            if filter_mode == "female" and item["gender"] != "female":
                continue
            if filter_mode == "male" and item["gender"] != "male":
                continue
            if q and q not in item["label"].lower() and q not in item["short_name"].lower():
                continue
            combo.addItem(item["label"], item["short_name"])
            if item["short_name"] == target:
                sel_row = combo.count() - 1
        if combo.count() > 0:
            combo.setCurrentIndex(sel_row)
        combo.blockSignals(False)

    def _populate_voice_combo(self, *_args):
        if not hasattr(self, "_voice_combo"):
            return
        from voice.tts import get_english_voice

        fmode = self._voice_filter_combo.currentData() if hasattr(self, "_voice_filter_combo") else "all"
        q = self._voice_search_inp.text() if hasattr(self, "_voice_search_inp") else ""
        self._fill_voice_combo(self._voice_combo, fmode or "all", q, get_english_voice())

    def _apply_picked_voice(self, voice_id: str | None, target: str = "auto"):
        if not voice_id:
            return
        from core.llm import get_provider
        from voice.stt import get_stt_language
        from voice.tts import get_bangla_voice, get_english_voice, set_bangla_voice, set_english_voice, set_voice

        if target == "en":
            msg = set_english_voice(voice_id)
        elif target == "bn":
            msg = set_bangla_voice(voice_id)
        else:
            msg = set_voice(voice_id)

        en_v, bn_v = get_english_voice(), get_bangla_voice()
        if hasattr(self, "_active_voices_lbl"):
            self._active_voices_lbl.setText(f"EN: {en_v}  |  BN: {bn_v}")
        self.sync_hud_info(voice=en_v, stt=get_stt_language(), llm=get_provider())
        self.add_message("system", msg)

    def _preview_voice(self, profile_key: str | None = None):
        if self._closing:
            return

        def _bg():
            if self._closing:
                return
            try:
                from voice.tts import preview_voice

                self.mark_command_busy(True)
                self.set_state("SPEAKING")
                preview_voice(profile_key or "")
            except Exception as e:
                if not self._closing:
                    self.add_message("system", f"Preview error: {e}")
            finally:
                self.mark_command_done(cooldown_sec=0.7)
                if not self._closing:
                    self.set_state("LISTENING" if self._listening else "READY")

        threading.Thread(target=_bg, daemon=True).start()
