# -*- coding: utf-8 -*-
"""
A.L.G.O.R.A 2.0 -- Tasks, Reminders & Notes View Mixin (Zero Emojis)
"""

import datetime
import json
import os

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import (
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from ui.dashboard_widgets import GlassCard
from ui.icons import svg_icon
from ui.qt_theme import C, FONT_UI, INPUT_CSS, SCROLLBAR_CSS


class TasksViewMixin:
    """Builds the Tasks & Reminders page and manages notes/todos refresh & actions."""

    # ── Page 2: Tasks & Reminders ─────────────────────────────────
    def _build_tasks_view(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(16, 12, 16, 12)
        lay.setSpacing(12)

        top_row = QHBoxLayout()
        top_row.setSpacing(12)

        # Left: Quick Note & Todo Adder + Timers
        left_card = GlassCard(
            "Add Task, Note or Timer",
            "plus",
            help_tip=(
                "Quickly saves personal notes, scheduled tasks/reminders (Bangla or English times supported), or countdown timers. "
                "What to do: Type your task or note above, optionally enter a time (e.g. '10:30 PM'), and click Add Task or Save Note."
            ),
        )
        self._note_inp = QLineEdit()
        self._note_inp.setPlaceholderText("Write a task or note (e.g. ব্যায়াম করা 10:30 PM)...")
        self._note_inp.setFixedHeight(34)
        self._note_inp.setFont(QFont(FONT_UI, 9))
        self._note_inp.setStyleSheet(INPUT_CSS)
        self._note_inp.returnPressed.connect(self._ui_add_todo)
        left_card.body.addWidget(self._note_inp)

        self._task_time_inp = QLineEdit()
        self._task_time_inp.setPlaceholderText("Optional time (e.g. 10:30 PM, কাল সকাল 8টা)")
        self._task_time_inp.setFixedHeight(30)
        self._task_time_inp.setFont(QFont(FONT_UI, 8))
        self._task_time_inp.setStyleSheet(INPUT_CSS)
        self._task_time_inp.returnPressed.connect(self._ui_add_todo)
        left_card.body.addWidget(self._task_time_inp)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(6)
        for txt, ico, slot in [
            ("Save Note", "file-text", self._ui_add_note),
            ("Add Task", "list-checks", self._ui_add_todo),
            ("Clear Done", "check", self._ui_clear_done_todos),
            ("Clear Notes", "trash-2", self._ui_clear_notes),
        ]:
            b = QPushButton(f" {txt}")
            b.setIcon(svg_icon(ico, C.PRI, 14))
            b.setFixedHeight(32)
            b.setFont(QFont(FONT_UI, 8, QFont.Weight.DemiBold))
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setStyleSheet(f"""
                QPushButton {{ background: {C.PANEL2}; color: {C.WHITE}; border: 1px solid {C.BORDER_B}; border-radius: 6px; padding: 0 9px; }}
                QPushButton:hover {{ border-color: {C.PRI}; background: {C.PRI_GHO}; }}
            """)
            b.clicked.connect(slot)
            btn_row.addWidget(b)
        left_card.body.addLayout(btn_row)

        # Quick Timer Row
        t_lbl = QLabel("Quick Timers & Reminders:")
        t_lbl.setFont(QFont(FONT_UI, 8, QFont.Weight.DemiBold))
        t_lbl.setStyleSheet(f"color: {C.TEXT_MED}; background: transparent; margin-top: 6px;")
        left_card.body.addWidget(t_lbl)

        tmr_row = QHBoxLayout()
        tmr_row.setSpacing(6)
        for label, cmd in [
            ("1 min", "1 minute timer"),
            ("5 min", "5 minute timer"),
            ("10 min", "10 minute timer"),
            ("Cancel All", "cancel timers"),
        ]:
            tb = QPushButton(label)
            tb.setFixedHeight(28)
            tb.setFont(QFont(FONT_UI, 8))
            tb.setCursor(Qt.CursorShape.PointingHandCursor)
            tb.setStyleSheet(f"QPushButton {{ background: {C.PANEL2}; color: {C.PRI}; border: 1px solid {C.BORDER}; border-radius: 6px; padding: 0 10px; }}")
            tb.clicked.connect(lambda _c, s=cmd: self._run_text(s))
            tmr_row.addWidget(tb)
        left_card.body.addLayout(tmr_row)

        # Complete Todo by text/number
        done_row = QHBoxLayout()
        done_row.setSpacing(6)
        self._done_inp = QLineEdit()
        self._done_inp.setPlaceholderText("Complete task (# or name)...")
        self._done_inp.setFixedHeight(30)
        self._done_inp.setFont(QFont(FONT_UI, 8))
        self._done_inp.setStyleSheet(INPUT_CSS)
        done_row.addWidget(self._done_inp, stretch=1)
        done_btn = QPushButton("Complete")
        done_btn.setFixedHeight(30)
        done_btn.setFont(QFont(FONT_UI, 8, QFont.Weight.Bold))
        done_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        done_btn.setStyleSheet(f"QPushButton {{ background: {C.GREEN_D}; color: {C.WHITE}; border: none; border-radius: 6px; padding: 0 12px; }}")
        done_btn.clicked.connect(self._ui_complete_todo)
        done_row.addWidget(done_btn)
        left_card.body.addLayout(done_row)
        left_card.body.addStretch()

        top_row.addWidget(left_card, stretch=1)

        # Right: Interactive Task Cards + Saved Notes
        list_card = GlassCard(
            "Tasks & Saved Notes",
            "list-checks",
            help_tip=(
                "Shows your pending reminders and saved notes synced with voice commands and the Home workspace tabs. "
                "What to do: Check off completed tasks directly or use the Done/Delete controls."
            ),
        )

        todo_hdr = QLabel("PENDING & SCHEDULED TASKS")
        todo_hdr.setFont(QFont(FONT_UI, 8, QFont.Weight.Bold))
        todo_hdr.setStyleSheet(f"color: {C.PRI}; background: transparent; letter-spacing: 0.5px;")
        list_card.body.addWidget(todo_hdr)

        self._todo_scroll = QScrollArea()
        self._todo_scroll.setWidgetResizable(True)
        self._todo_scroll.setStyleSheet(
            f"QScrollArea {{ background: {C.DARK}; border: 1px solid {C.BORDER}; border-radius: 8px; }} {SCROLLBAR_CSS}"
        )
        self._todo_list_widget = QWidget()
        self._todo_list_widget.setStyleSheet("background: transparent;")
        self._todo_list_layout = QVBoxLayout(self._todo_list_widget)
        self._todo_list_layout.setContentsMargins(8, 8, 8, 8)
        self._todo_list_layout.setSpacing(6)
        self._todo_list_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        self._todo_scroll.setWidget(self._todo_list_widget)
        self._todo_row_count = 0
        list_card.body.addWidget(self._todo_scroll, stretch=3)

        notes_hdr = QLabel("SAVED NOTES")
        notes_hdr.setFont(QFont(FONT_UI, 8, QFont.Weight.Bold))
        notes_hdr.setStyleSheet(f"color: {C.TEXT_MED}; background: transparent; margin-top: 4px; letter-spacing: 0.5px;")
        list_card.body.addWidget(notes_hdr)

        self._tasks_view = QTextEdit()
        self._tasks_view.setReadOnly(True)
        self._tasks_view.setFont(QFont(FONT_UI, 9))
        self._tasks_view.setStyleSheet(f"""
            QTextEdit {{ background: {C.DARK}; color: {C.TEXT}; border: 1px solid {C.BORDER}; border-radius: 8px; padding: 8px; }}
            {SCROLLBAR_CSS}
        """)
        list_card.body.addWidget(self._tasks_view, stretch=2)
        top_row.addWidget(list_card, stretch=1)

        lay.addLayout(top_row, stretch=1)
        return page

    def _ui_add_note(self):
        txt = self._note_inp.text().strip()
        if not txt:
            return
        from tools.productivity import add_note

        self._note_inp.clear()
        self.add_message("system", add_note(txt))
        self._refresh_tasks_view()
        self._refresh_stats()

    def _ui_add_todo(self):
        txt = self._note_inp.text().strip()
        time_txt = self._task_time_inp.text().strip() if hasattr(self, "_task_time_inp") else ""
        if not txt:
            return
        full_txt = f"{txt} {time_txt}".strip() if time_txt else txt
        from tools.productivity import add_todo

        self._note_inp.clear()
        if hasattr(self, "_task_time_inp"):
            self._task_time_inp.clear()
        self.add_message("system", add_todo(full_txt))
        self._refresh_tasks_view()
        self._refresh_stats()

    def _ui_clear_notes(self):
        from tools.productivity import clear_notes

        self.add_message("system", clear_notes())
        self._refresh_tasks_view()
        self._refresh_stats()

    def _ui_complete_todo(self):
        txt = self._done_inp.text().strip()
        if not txt:
            return
        from tools.productivity import complete_todo

        self._done_inp.clear()
        self.add_message("system", complete_todo(txt))
        self._refresh_tasks_view()
        self._refresh_stats()

    def _ui_toggle_todo(self, task_id: int):
        from tools.productivity import toggle_todo

        toggle_todo(task_id, by_id=True)
        self._refresh_tasks_view()
        self._refresh_stats()

    def _ui_delete_todo(self, task_id: int):
        from tools.productivity import delete_todo

        msg, _ = delete_todo(task_id, by_id=True)
        self.add_message("system", msg)
        self._refresh_tasks_view()
        self._refresh_stats()

    def _ui_clear_done_todos(self):
        from tools.productivity import clear_completed_todos

        self.add_message("system", clear_completed_todos())
        self._refresh_tasks_view()
        self._refresh_stats()

    def _refresh_tasks_view(self):
        if self._closing:
            return
        try:
            from config import DATA_DIR
            from tools.productivity import format_due_label, get_todos

            notes_path = os.path.join(DATA_DIR, "notes.json")
            notes = []
            if os.path.exists(notes_path):
                with open(notes_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    if isinstance(data, dict):
                        notes = data.get("notes", [])

            todos = get_todos()
            pending = [t for t in todos if not t.get("done")]
            total_t = len(todos)
            pct = int(round(((total_t - len(pending)) / total_t) * 100)) if total_t > 0 else 100
            if hasattr(self, "_ov_tasks_lbl"):
                self._ov_tasks_lbl.setText(str(len(pending)))
            if hasattr(self, "_ov_notes_lbl"):
                self._ov_notes_lbl.setText(str(len(notes)))
            if hasattr(self, "_ov_prog"):
                self._ov_prog.setValue(pct)
            if hasattr(self, "_ov_status_lbl"):
                self._ov_status_lbl.setText("All tasks done!" if len(pending) == 0 else f"{len(pending)} pending task(s)")
            if hasattr(self, "_refresh_home_private_summary"):
                self._refresh_home_private_summary(pending_count=len(pending), notes_count=len(notes))

            if hasattr(self, "_todo_list_layout"):
                while self._todo_list_layout.count():
                    child = self._todo_list_layout.takeAt(0)
                    w = child.widget()
                    if w is not None:
                        w.deleteLater()

                now_dt = datetime.datetime.now()
                indexed = list(enumerate(todos, 1))[-20:]
                ordered = sorted(
                    indexed,
                    key=lambda pair: (
                        bool(pair[1].get("done")),
                        pair[1].get("due_at") or "9999-99-99 99:99",
                    ),
                )
                self._todo_row_count = len(ordered)

                if not ordered:
                    empty_lbl = QLabel(
                        "No tasks added yet. Say 'রাত ১০:৩০ এ ব্যায়াম করা টাস্ক বানাও' or add one on the left."
                    )
                    empty_lbl.setFont(QFont(FONT_UI, 9))
                    empty_lbl.setWordWrap(True)
                    empty_lbl.setStyleSheet(f"color: {C.TEXT_DIM}; background: transparent; padding: 8px;")
                    self._todo_list_layout.addWidget(empty_lbl)
                else:
                    for orig_idx, t in ordered:
                        tid = int(t.get("id") or orig_idx)
                        done = bool(t.get("done"))
                        title = str(t.get("title") or t.get("text") or "").strip()
                        due_lbl = format_due_label(t, lang="bn", now=now_dt)

                        is_overdue = False
                        if not done and t.get("due_at"):
                            try:
                                is_overdue = datetime.datetime.strptime(t["due_at"], "%Y-%m-%d %H:%M") < now_dt
                            except Exception:
                                pass

                        row_f = QFrame()
                        row_f.setStyleSheet(
                            f"QFrame {{ background: {C.PANEL}; border: 1px solid {C.BORDER}; border-radius: 7px; }}"
                        )
                        row_l = QHBoxLayout(row_f)
                        row_l.setContentsMargins(10, 7, 8, 7)
                        row_l.setSpacing(8)

                        chk = QCheckBox()
                        chk.setChecked(done)
                        chk.setCursor(Qt.CursorShape.PointingHandCursor)
                        chk.setStyleSheet(
                            f"QCheckBox {{ background: transparent; }} "
                            f"QCheckBox::indicator {{ width: 15px; height: 15px; border-radius: 4px; "
                            f"border: 1px solid {C.BORDER_B}; background: {C.DARK}; }} "
                            f"QCheckBox::indicator:checked {{ background: {C.GREEN_D}; border-color: {C.GREEN}; }}"
                        )
                        chk.clicked.connect(lambda _c, _id=tid: self._ui_toggle_todo(_id))
                        row_l.addWidget(chk)

                        title_lbl = QLabel(f"{orig_idx}. {title}")
                        tf = QFont(FONT_UI, 9, QFont.Weight.Normal if done else QFont.Weight.DemiBold)
                        tf.setStrikeOut(done)
                        title_lbl.setFont(tf)
                        title_lbl.setWordWrap(True)
                        title_lbl.setStyleSheet(
                            f"color: {C.TEXT_DIM if done else C.WHITE}; background: transparent; border: none;"
                        )
                        row_l.addWidget(title_lbl, stretch=1)

                        if due_lbl:
                            pill = QLabel(due_lbl)
                            pill.setFont(QFont(FONT_UI, 8, QFont.Weight.DemiBold))
                            if done:
                                p_fg, p_bg, p_bd = C.TEXT_DIM, C.DARK, C.BORDER
                            elif is_overdue:
                                p_fg, p_bg, p_bd = C.ACC2, C.PANEL2, C.ACC2
                            else:
                                p_fg, p_bg, p_bd = C.PRI, C.PRI_GHO, C.BORDER_B
                            pill.setStyleSheet(
                                f"color: {p_fg}; background: {p_bg}; border: 1px solid {p_bd}; "
                                f"border-radius: 5px; padding: 2px 7px;"
                            )
                            row_l.addWidget(pill)

                        del_btn = QPushButton()
                        del_btn.setIcon(svg_icon("trash-2", C.RED, 13))
                        del_btn.setToolTip("Delete task")
                        del_btn.setFixedSize(26, 26)
                        del_btn.setCursor(Qt.CursorShape.PointingHandCursor)
                        del_btn.setStyleSheet(
                            f"QPushButton {{ background: transparent; border: 1px solid transparent; border-radius: 5px; }} "
                            f"QPushButton:hover {{ background: {C.OFF_GHO}; border-color: {C.OFF}; }}"
                        )
                        del_btn.clicked.connect(lambda _c, _id=tid: self._ui_delete_todo(_id))
                        row_l.addWidget(del_btn)

                        self._todo_list_layout.addWidget(row_f)

            note_lines = []
            if notes:
                for idx, n in enumerate(notes[-15:], 1):
                    note_lines.append(f"{idx}. {n.get('text', '')} ({n.get('time', '')})")
            else:
                note_lines.append("No notes saved yet.")
            notes_txt = "\n".join(note_lines)

            if hasattr(self, "_tasks_view"):
                self._tasks_view.setPlainText(notes_txt)
            if hasattr(self, "_home_notes_view"):
                self._home_notes_view.setPlainText(notes_txt)
            if hasattr(self, "_home_tasks_view"):
                task_lines = []
                if todos:
                    for orig_i, t in enumerate(todos[-15:], 1):
                        mark = "[DONE]" if t.get("done") else "[TODO]"
                        title_s = str(t.get("title") or t.get("text") or "").strip()
                        due_s = str(t.get("due_at") or "").strip()
                        task_lines.append(f"{orig_i}. {mark} {title_s}" + (f" ({due_s})" if due_s else ""))
                else:
                    task_lines.append("No tasks added yet.")
                self._home_tasks_view.setPlainText("\n".join(task_lines))
        except Exception:
            pass
