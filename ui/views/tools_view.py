# -*- coding: utf-8 -*-
"""
A.L.G.O.R.A 2.0 -- Smart Tools, Presets & Plugins View Mixin (Zero Emojis)
"""

import os
import threading

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import (
    QApplication,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ui.dashboard_widgets import GlassCard
from ui.guidebook_dialog import format_help_tip
from ui.icons import svg_icon
from ui.qt_theme import C, FONT_UI, INPUT_CSS, SCROLLBAR_CSS


class ToolsViewMixin:
    """Builds the Smart Tools view (Presets, Calculator, Translator, Weather/Wiki, Plugins)."""

    # ── Page 3: Smart Tools ───────────────────────────────────────
    def _build_tools_view(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet(f"QScrollArea {{ background: transparent; border: none; }} {SCROLLBAR_CSS}")

        container = QWidget()
        container.setStyleSheet("background: transparent;")
        outer = QVBoxLayout(container)
        outer.setContentsMargins(16, 12, 16, 14)
        outer.setSpacing(12)

        # Top Section: Zero-Token Preset Routines & Custom Macro Builder
        preset_card = GlassCard(
            "Zero-Token Preset Routines & Linked Macros",
            "zap",
            help_tip=(
                "1-click desktop workflows and custom multi-step routines that run with zero LLM tokens. "
                "What to do: Click any preset to run it, or type a Trigger phrase + commands separated by 'then' below and click Save Macro."
            ),
            guide_cb=self._open_guidebook,
            guide_topic="routines_plugins",
            guide_tip="Open step-by-step instructions for creating custom multi-step macros & plugins.",
        )
        hint_lbl = QLabel(
            "1-click routines and voice triggers (0 API tokens). Chain tasks in Bangla, Banglish, or English using 'then', 'তারপর', or '... kore'."
        )
        hint_lbl.setFont(QFont(FONT_UI, 8))
        hint_lbl.setWordWrap(True)
        hint_lbl.setStyleSheet(f"color: {C.TEXT_DIM}; background: transparent;")
        preset_card.body.addWidget(hint_lbl)

        self._preset_grid_host = QWidget()
        self._preset_grid_host.setStyleSheet("background: transparent;")
        self._preset_grid = QGridLayout(self._preset_grid_host)
        self._preset_grid.setContentsMargins(0, 2, 0, 2)
        self._preset_grid.setSpacing(8)
        preset_card.body.addWidget(self._preset_grid_host)

        creator_row = QHBoxLayout()
        creator_row.setSpacing(8)
        self._preset_name_inp = QLineEdit()
        self._preset_name_inp.setPlaceholderText("Trigger phrase (e.g. project mode / প্রজেক্ট মোড)")
        self._preset_name_inp.setFixedWidth(250)
        self._preset_name_inp.setFixedHeight(34)
        self._preset_name_inp.setFont(QFont(FONT_UI, 9))
        self._preset_name_inp.setStyleSheet(INPUT_CSS)
        creator_row.addWidget(self._preset_name_inp)

        self._preset_cmd_inp = QLineEdit()
        self._preset_cmd_inp.setPlaceholderText(
            "Linked workflow (e.g. open vscode then play lofi playlist then minimize window)"
        )
        self._preset_cmd_inp.setFixedHeight(34)
        self._preset_cmd_inp.setFont(QFont(FONT_UI, 9))
        self._preset_cmd_inp.setStyleSheet(INPUT_CSS)
        self._preset_cmd_inp.returnPressed.connect(self._ui_save_preset)
        creator_row.addWidget(self._preset_cmd_inp, stretch=1)

        save_macro_btn = QPushButton("Save Macro")
        save_macro_btn.setIcon(svg_icon("plus", C.PRI, 14))
        save_macro_btn.setFixedHeight(34)
        save_macro_btn.setFont(QFont(FONT_UI, 8, QFont.Weight.Bold))
        save_macro_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        save_macro_btn.setStyleSheet(
            f"QPushButton {{ background: {C.PRI_GHO}; color: {C.PRI}; border: 1px solid {C.PRI_DIM}; border-radius: 6px; padding: 0 14px; }}"
            f"QPushButton:hover {{ background: #13395E; border-color: {C.PRI}; }}"
        )
        save_macro_btn.clicked.connect(self._ui_save_preset)
        creator_row.addWidget(save_macro_btn)
        preset_card.body.addLayout(creator_row)

        self._preset_status_lbl = QLabel("")
        self._preset_status_lbl.setFont(QFont(FONT_UI, 8))
        self._preset_status_lbl.setStyleSheet(f"color: {C.GREEN}; background: transparent;")
        self._preset_status_lbl.hide()
        preset_card.body.addWidget(self._preset_status_lbl)

        outer.addWidget(preset_card)
        self._refresh_presets_ui()

        # Bottom Section: 2x2 Utility Tools Grid
        grid = QGridLayout()
        grid.setSpacing(12)

        # 1. Calculator & Unit Converter
        calc_card = GlassCard(
            "Calculator & Unit Converter",
            "calculator",
            help_tip=(
                "Evaluates math expressions, percentages, and unit conversions locally with zero API calls. "
                "What to do: Type an expression (e.g. '20% of 500' or '100 c to f') and press Enter or click Calculate."
            ),
        )
        calc_card.setMinimumHeight(175)
        c_row = QHBoxLayout()
        self._calc_inp = QLineEdit()
        self._calc_inp.setPlaceholderText("e.g. 20% of 500, 100 c to f, 15 * 48")
        self._calc_inp.setFixedHeight(34)
        self._calc_inp.setFont(QFont(FONT_UI, 9))
        self._calc_inp.setStyleSheet(INPUT_CSS)
        self._calc_inp.returnPressed.connect(self._ui_calc)
        c_row.addWidget(self._calc_inp, stretch=1)
        cb = QPushButton("Calculate")
        cb.setFixedHeight(34)
        cb.setFont(QFont(FONT_UI, 8, QFont.Weight.Bold))
        cb.setCursor(Qt.CursorShape.PointingHandCursor)
        cb.setStyleSheet(f"QPushButton {{ background: {C.PRI_GHO}; color: {C.PRI}; border: 1px solid {C.PRI_DIM}; border-radius: 6px; padding: 0 12px; }}")
        cb.clicked.connect(self._ui_calc)
        c_row.addWidget(cb)
        calc_card.body.addLayout(c_row)
        self._calc_out = QLabel("Zero-API instant math & Bangla/English unit conversions.")
        self._calc_out.setFont(QFont(FONT_UI, 10, QFont.Weight.DemiBold))
        self._calc_out.setWordWrap(True)
        self._calc_out.setStyleSheet(f"color: {C.PRI}; background: {C.DARK}; border: 1px solid {C.BORDER}; border-radius: 8px; padding: 10px;")
        calc_card.body.addWidget(self._calc_out, stretch=1)
        grid.addWidget(calc_card, 0, 0)

        # 2. Translator
        tr_card = GlassCard(
            "Bangla <-> English Translator",
            "languages",
            help_tip=(
                "Translates text between Bangla and English and caches translations locally in SQLite for instant reuse. "
                "What to do: Enter text above and click To Bangla or To English."
            ),
        )
        tr_card.setMinimumHeight(175)
        self._tr_inp = QLineEdit()
        self._tr_inp.setPlaceholderText("Enter Bangla or English text...")
        self._tr_inp.setFixedHeight(34)
        self._tr_inp.setFont(QFont(FONT_UI, 9))
        self._tr_inp.setStyleSheet(INPUT_CSS)
        tr_card.body.addWidget(self._tr_inp)
        tr_btns = QHBoxLayout()
        for label, tgt in [("To Bangla", "bn"), ("To English", "en")]:
            tb = QPushButton(label)
            tb.setFixedHeight(30)
            tb.setFont(QFont(FONT_UI, 8, QFont.Weight.Bold))
            tb.setCursor(Qt.CursorShape.PointingHandCursor)
            tb.setStyleSheet(f"QPushButton {{ background: {C.PANEL2}; color: {C.PRI}; border: 1px solid {C.BORDER_B}; border-radius: 6px; }}")
            tb.clicked.connect(lambda _c, t=tgt: self._ui_translate(t))
            tr_btns.addWidget(tb)
        tr_card.body.addLayout(tr_btns)
        self._tr_out = QLabel("Cached SQLite translation ready.")
        self._tr_out.setFont(QFont(FONT_UI, 9))
        self._tr_out.setWordWrap(True)
        self._tr_out.setStyleSheet(f"color: {C.TEXT}; background: {C.DARK}; border: 1px solid {C.BORDER}; border-radius: 8px; padding: 10px;")
        tr_card.body.addWidget(self._tr_out, stretch=1)
        grid.addWidget(tr_card, 0, 1)

        # 3. Live Weather & Wikipedia Quick Answer
        qa_card = GlassCard(
            "Weather & Instant Web Knowledge",
            "cloud-sun",
            action_text="Refresh",
            on_action=self._fetch_weather_async,
            help_tip=(
                "Displays live weather for your configured city and runs quick zero-API Wikipedia/DuckDuckGo factual lookups. "
                "What to do: Type any topic question and click Lookup, or change your default city inside Settings."
            ),
        )
        qa_card.setMinimumHeight(175)
        self._tools_weather_lbl = QLabel("Fetching weather for Dhaka...")
        self._tools_weather_lbl.setFont(QFont(FONT_UI, 9, QFont.Weight.DemiBold))
        self._tools_weather_lbl.setStyleSheet(f"color: {C.PRI}; background: transparent;")
        qa_card.body.addWidget(self._tools_weather_lbl)

        wq_row = QHBoxLayout()
        self._wiki_inp = QLineEdit()
        self._wiki_inp.setPlaceholderText("Ask factual question (Zero-API Wikipedia)...")
        self._wiki_inp.setFixedHeight(32)
        self._wiki_inp.setFont(QFont(FONT_UI, 9))
        self._wiki_inp.setStyleSheet(INPUT_CSS)
        self._wiki_inp.returnPressed.connect(self._ui_wiki)
        wq_row.addWidget(self._wiki_inp, stretch=1)
        wb = QPushButton("Lookup")
        wb.setFixedHeight(32)
        wb.setFont(QFont(FONT_UI, 8, QFont.Weight.Bold))
        wb.setStyleSheet(f"QPushButton {{ background: {C.PANEL2}; color: {C.WHITE}; border: 1px solid {C.BORDER_B}; border-radius: 6px; padding: 0 12px; }}")
        wb.clicked.connect(self._ui_wiki)
        wq_row.addWidget(wb)
        qa_card.body.addLayout(wq_row)

        self._wiki_out = QLabel("Zero-API Wikipedia & DuckDuckGo instant lookup.")
        self._wiki_out.setFont(QFont(FONT_UI, 8))
        self._wiki_out.setWordWrap(True)
        self._wiki_out.setStyleSheet(f"color: {C.TEXT}; background: {C.DARK}; border: 1px solid {C.BORDER}; border-radius: 8px; padding: 8px;")
        qa_card.body.addWidget(self._wiki_out, stretch=1)
        grid.addWidget(qa_card, 1, 0)

        # 4. File Manager & Utility Actions
        fm_card = GlassCard(
            "Files, Screenshot & News",
            "folder",
            help_tip=(
                "Instant desktop utility actions running completely locally. "
                "What to do: Click any tile to capture a screenshot, open Downloads, organize Desktop clutter, or read headlines."
            ),
        )
        fm_card.setMinimumHeight(175)
        fm_grid = QGridLayout()
        fm_grid.setSpacing(8)
        for idx, (ico, lbl, cmd) in enumerate([
            ("camera", "Take Screenshot", "screenshot"),
            ("folder", "Open Downloads", "downloads folder"),
            ("layers", "Organize Desktop", "organize desktop"),
            ("newspaper", "Latest News", "আজকের খবর"),
        ]):
            fm_grid.addWidget(self._card_tile_btn(ico, lbl, lambda _c=False, s=cmd: self._run_text(s)), idx // 2, idx % 2)
        fm_card.body.addLayout(fm_grid)
        grid.addWidget(fm_card, 1, 1)

        outer.addLayout(grid, stretch=1)

        # Bottom Section: Community Drop-In Plugins (plugins/)
        plug_card = GlassCard(
            "Community Plugins (plugins/)",
            "layers",
            action_text="Reload Plugins",
            on_action=self._ui_reload_plugins,
            help_tip=(
                "Extends A.L.G.O.R.A with your own zero-API Python command scripts dropped into the plugins/ directory. "
                "What to do: Click Open plugins/ Folder, place your .py plugin file inside, and click Reload Plugins."
            ),
            guide_cb=self._open_guidebook,
            guide_topic="routines_plugins",
            guide_tip="Open guide for adding custom drop-in .py plugins.",
        )
        plug_top = QHBoxLayout()
        plug_top.setSpacing(8)
        plug_hint = QLabel(
            "Drop any .py plugin file inside plugins/ for instant Zero-API commands."
        )
        plug_hint.setFont(QFont(FONT_UI, 8))
        plug_hint.setWordWrap(True)
        plug_hint.setStyleSheet(f"color: {C.TEXT_DIM}; background: transparent;")
        plug_top.addWidget(plug_hint, stretch=1)

        open_plug_btn = QPushButton(" Open plugins/ Folder")
        open_plug_btn.setIcon(svg_icon("folder", C.PRI, 13))
        open_plug_btn.setFixedHeight(28)
        open_plug_btn.setFont(QFont(FONT_UI, 8, QFont.Weight.DemiBold))
        open_plug_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        open_plug_btn.setStyleSheet(
            f"QPushButton {{ background: {C.PANEL2}; color: {C.PRI}; border: 1px solid {C.BORDER_B}; border-radius: 6px; padding: 0 10px; }}"
            f"QPushButton:hover {{ border-color: {C.PRI}; background: {C.PRI_GHO}; }}"
        )
        open_plug_btn.clicked.connect(self._ui_open_plugins_folder)
        plug_top.addWidget(open_plug_btn)
        plug_card.body.addLayout(plug_top)

        self._plugins_list_host = QWidget()
        self._plugins_list_host.setStyleSheet("background: transparent;")
        self._plugins_list_lay = QVBoxLayout(self._plugins_list_host)
        self._plugins_list_lay.setContentsMargins(0, 4, 0, 2)
        self._plugins_list_lay.setSpacing(6)
        plug_card.body.addWidget(self._plugins_list_host)

        self._plugins_status_lbl = QLabel("")
        self._plugins_status_lbl.setFont(QFont(FONT_UI, 8))
        self._plugins_status_lbl.setStyleSheet(f"color: {C.GREEN}; background: transparent;")
        self._plugins_status_lbl.hide()
        plug_card.body.addWidget(self._plugins_status_lbl)

        self._refresh_plugins_ui()
        outer.addWidget(plug_card)

        scroll.setWidget(container)
        return scroll

    def _refresh_presets_ui(self):
        if not hasattr(self, "_preset_grid"):
            return
        from core.presets import list_all_presets

        while self._preset_grid.count():
            item = self._preset_grid.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()

        presets = list_all_presets()
        cols = 4
        for idx, p in enumerate(presets):
            cell = QFrame()
            cell.setStyleSheet(
                f"QFrame {{ background: {C.DARK}; border: 1px solid {C.BORDER_B}; border-radius: 8px; }}"
                f"QFrame:hover {{ background: {C.PANEL2}; border-color: {C.PRI_DIM}; }}"
            )
            cl = QHBoxLayout(cell)
            cl.setContentsMargins(8, 5, 6, 5)
            cl.setSpacing(4)

            trig = (p.get("triggers") or [p.get("name", "")])[0]
            label_safe = str(p.get("name", "Preset")).replace("&", "&&")
            run_btn = QPushButton(f"  {label_safe}")
            run_btn.setIcon(svg_icon(p.get("icon", "zap"), C.PRI, 15))
            run_btn.setFixedHeight(28)
            run_btn.setFont(QFont(FONT_UI, 8, QFont.Weight.DemiBold))
            run_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            tip_triggers = ", ".join(p.get("triggers", [])[:3])
            run_btn.setToolTip(f"{p.get('description', '')}\nVoice triggers: {tip_triggers}")
            run_btn.setStyleSheet(
                f"QPushButton {{ background: transparent; color: {C.WHITE}; border: none; text-align: left; padding: 0 2px; }}"
                f"QPushButton:hover {{ color: {C.PRI}; }}"
            )
            run_btn.clicked.connect(lambda _c=False, cmd=trig: self._run_text(cmd))
            cl.addWidget(run_btn, stretch=1)

            if not p.get("builtin", False):
                del_btn = QPushButton()
                del_btn.setIcon(svg_icon("x", C.TEXT_DIM, 12))
                del_btn.setFixedSize(20, 20)
                del_btn.setCursor(Qt.CursorShape.PointingHandCursor)
                del_btn.setToolTip("Delete custom macro")
                del_btn.setStyleSheet(
                    "QPushButton { background: transparent; border: none; border-radius: 4px; }"
                    "QPushButton:hover { background: #3A1622; }"
                )
                pid = p.get("id", "")
                del_btn.clicked.connect(lambda _c=False, k=pid: self._ui_delete_preset(k))
                cl.addWidget(del_btn)

            self._preset_grid.addWidget(cell, idx // cols, idx % cols)

    def _ui_save_preset(self):
        from core.presets import add_custom_preset

        name = self._preset_name_inp.text().strip()
        cmds = self._preset_cmd_inp.text().strip()
        if not name or not cmds:
            self._preset_status_lbl.setStyleSheet(f"color: {C.ACC2}; background: transparent;")
            self._preset_status_lbl.setText("[WARN] Enter both a trigger phrase and linked commands.")
            self._preset_status_lbl.show()
            return
        entry = add_custom_preset(name, name, cmds)
        self._preset_name_inp.clear()
        self._preset_cmd_inp.clear()
        self._refresh_presets_ui()
        self._preset_status_lbl.setStyleSheet(f"color: {C.GREEN}; background: transparent;")
        self._preset_status_lbl.setText(f"[OK] Saved custom macro '{entry['name']}' (0 API tokens).")
        self._preset_status_lbl.show()
        self.add_message("system", f"[OK] Custom preset saved: {entry['name']} -> {cmds}")

    def _ui_delete_preset(self, preset_id: str):
        from core.presets import delete_custom_preset

        if delete_custom_preset(preset_id):
            self._refresh_presets_ui()
            self._preset_status_lbl.setStyleSheet(f"color: {C.PRI}; background: transparent;")
            self._preset_status_lbl.setText("[OK] Custom macro removed.")
            self._preset_status_lbl.show()

    def _refresh_plugins_ui(self):
        if not hasattr(self, "_plugins_list_lay"):
            return
        from core.plugin_manager import get_plugin_manager

        while self._plugins_list_lay.count():
            item = self._plugins_list_lay.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()

        mgr = get_plugin_manager()
        plugins = mgr.list_plugins()
        if not plugins:
            empty = QLabel("No plugins found in plugins/ yet. Drop a .py plugin and click Reload.")
            empty.setFont(QFont(FONT_UI, 8))
            empty.setStyleSheet(f"color: {C.TEXT_DIM}; background: transparent; padding: 6px;")
            self._plugins_list_lay.addWidget(empty)
            return

        for p in plugins:
            row_card = QFrame()
            row_card.setStyleSheet(
                f"QFrame {{ background: {C.DARK}; border: 1px solid {C.BORDER_B}; border-radius: 8px; }}"
            )
            rl = QHBoxLayout(row_card)
            rl.setContentsMargins(10, 7, 10, 7)
            rl.setSpacing(10)

            info_col = QVBoxLayout()
            info_col.setSpacing(2)
            title_lbl = QLabel(f"{p['name']}  v{p['version']}  ({p['id']})")
            title_lbl.setFont(QFont(FONT_UI, 9, QFont.Weight.DemiBold))
            title_lbl.setStyleSheet(f"color: {C.WHITE}; background: transparent; border: none;")
            info_col.addWidget(title_lbl)

            trig_preview = ", ".join((p.get("triggers") or [])[:4])
            sub_txt = p.get("description") or "Custom voice/text command plugin."
            if trig_preview:
                sub_txt = f"{sub_txt}  |  Triggers: {trig_preview}"
            desc_lbl = QLabel(sub_txt)
            desc_lbl.setFont(QFont(FONT_UI, 8))
            desc_lbl.setWordWrap(True)
            desc_lbl.setStyleSheet(f"color: {C.TEXT_DIM}; background: transparent; border: none;")
            info_col.addWidget(desc_lbl)
            rl.addLayout(info_col, stretch=1)

            enabled = bool(p.get("enabled", True))
            tog_btn = QPushButton("[ON]" if enabled else "[OFF]")
            tog_btn.setFixedSize(64, 26)
            tog_btn.setFont(QFont(FONT_UI, 8, QFont.Weight.Bold))
            tog_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            c_fg = C.GREEN if enabled else C.TEXT_DIM
            c_bd = C.GREEN if enabled else C.BORDER
            tog_btn.setStyleSheet(
                f"QPushButton {{ background: {C.PANEL2}; color: {c_fg}; border: 1px solid {c_bd}; border-radius: 5px; }}"
                f"QPushButton:hover {{ border-color: {C.PRI}; color: {C.PRI}; }}"
            )
            pid = p["id"]
            tog_btn.clicked.connect(lambda _c=False, plugin_id=pid: self._ui_toggle_plugin(plugin_id))
            rl.addWidget(tog_btn)

            self._plugins_list_lay.addWidget(row_card)

    def _ui_reload_plugins(self):
        from core.plugin_manager import get_plugin_manager

        mgr = get_plugin_manager()
        loaded = mgr.reload_plugins()
        errs = mgr.get_errors()
        self._refresh_plugins_ui()
        if errs:
            self._plugins_status_lbl.setStyleSheet(f"color: {C.ACC2}; background: transparent;")
            self._plugins_status_lbl.setText(
                f"[WARN] Loaded {len(loaded)} plugin(s), {len(errs)} error(s): {', '.join(errs.keys())}"
            )
        else:
            self._plugins_status_lbl.setStyleSheet(f"color: {C.GREEN}; background: transparent;")
            self._plugins_status_lbl.setText(f"[OK] Reloaded {len(loaded)} plugin(s) from plugins/.")
        self._plugins_status_lbl.show()

    def _ui_toggle_plugin(self, plugin_id: str):
        from core.plugin_manager import get_plugin_manager

        mgr = get_plugin_manager()
        new_state = not mgr.is_enabled(plugin_id)
        mgr.set_enabled(plugin_id, new_state)
        self._refresh_plugins_ui()
        self._plugins_status_lbl.setStyleSheet(f"color: {C.PRI}; background: transparent;")
        self._plugins_status_lbl.setText(
            f"[OK] Plugin '{plugin_id}' set to {'ON' if new_state else 'OFF'}."
        )
        self._plugins_status_lbl.show()

    def _ui_open_plugins_folder(self):
        from core.plugin_manager import PLUGINS_DIR

        os.makedirs(PLUGINS_DIR, exist_ok=True)
        app_inst = QApplication.instance()
        if app_inst is not None and app_inst.platformName().lower() in ("offscreen", "minimal"):
            return
        try:
            os.startfile(PLUGINS_DIR)
        except Exception as e:
            self.add_message("system", f"[WARN] Could not open plugins folder: {e}")

    def _ui_calc(self):
        expr = self._calc_inp.text().strip()
        if not expr:
            return
        from tools.calculator import calculate

        self._calc_out.setText(calculate(expr))

    def _ui_translate(self, target: str):
        txt = self._tr_inp.text().strip()
        if not txt:
            return
        from core.translator import translate_text

        self._tr_out.setText(translate_text(txt, target_lang=target))

    def _ui_wiki(self):
        q = self._wiki_inp.text().strip()
        if not q:
            return
        self._wiki_out.setText("Searching Wikipedia...")

        def _bg():
            from tools.web_qa import answer_factual
            from voice.stt import get_stt_language

            ans = answer_factual(q, lang="en" if get_stt_language() == "en" else "bn") or "No instant summary found."
            if not self._closing:
                self._ui_call_sig.emit(lambda a=ans: self._wiki_out.setText(a))

        threading.Thread(target=_bg, daemon=True).start()
