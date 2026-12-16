# -*- coding: utf-8 -*-
"""
A.L.G.O.R.A 2.0 -- Knowledge Hub, RAG & Model Studio View Mixin (Zero Emojis)
"""

import os
import threading

from PyQt6.QtCore import QSize, Qt, QTimer
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from ui.dashboard_widgets import GlassCard
from ui.icons import svg_icon
from ui.qt_theme import C, FONT_MONO, FONT_UI, INPUT_CSS, SCROLLBAR_CSS


class KnowledgeViewMixin:
    """Builds the Knowledge Hub page (Memory Bank, Offline RAG, Analytics, Model Studio)."""

    # ── Page 5: Knowledge Hub ─────────────────────────────────────
    def _build_knowledge_view(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(16, 12, 16, 12)
        lay.setSpacing(12)

        row = QHBoxLayout()
        row.setSpacing(12)

        # Left Column: Self-Learning Memory Bank & Learned Persona
        mem_card = GlassCard(
            "Self-Learning Memory & Persona",
            "database",
            help_tip=(
                "Stores persistent personal facts, preferences, and corrections locally so A.L.G.O.R.A remembers context across chats. "
                "What to do: Pick a Category, enter Key and Value, and click Save Fact — or type an #ID/key below to delete an entry."
            ),
            guide_cb=self._open_guidebook,
            guide_topic="knowledge_rag",
            guide_tip="Open Memory, Offline RAG & Personal Model Studio instructions.",
        )
        self._persona_lbl = QLabel("Loading learned personality and habits...")
        self._persona_lbl.setFont(QFont(FONT_UI, 8, QFont.Weight.DemiBold))
        self._persona_lbl.setWordWrap(True)
        self._persona_lbl.setStyleSheet(
            f"color: {C.PRI}; background: {C.PRI_GHO}; border: 1px solid {C.BORDER_B}; border-radius: 6px; padding: 6px 8px;"
        )
        mem_card.body.addWidget(self._persona_lbl)

        add_r = QHBoxLayout()
        add_r.setSpacing(6)
        self._mem_cat_combo = QComboBox()
        self._mem_cat_combo.setFixedSize(108, 32)
        self._mem_cat_combo.setFont(QFont(FONT_UI, 8))
        self._mem_cat_combo.setStyleSheet(
            f"QComboBox {{ background: {C.PANEL2}; color: {C.TEXT}; border: 1px solid {C.BORDER_B}; border-radius: 6px; padding: 0 6px; }}"
        )
        for cat in ("identity", "preferences", "personality", "projects", "corrections", "notes"):
            self._mem_cat_combo.addItem(cat, cat)

        self._mem_k_inp = QLineEdit()
        self._mem_k_inp.setPlaceholderText("Key (e.g. city)")
        self._mem_k_inp.setFixedHeight(32)
        self._mem_k_inp.setFont(QFont(FONT_UI, 8))
        self._mem_k_inp.setStyleSheet(INPUT_CSS)

        self._mem_v_inp = QLineEdit()
        self._mem_v_inp.setPlaceholderText("Value or rule (e.g. Dhaka)")
        self._mem_v_inp.setFixedHeight(32)
        self._mem_v_inp.setFont(QFont(FONT_UI, 8))
        self._mem_v_inp.setStyleSheet(INPUT_CSS)
        self._mem_v_inp.returnPressed.connect(self._ui_save_fact)

        save_fact = QPushButton("Save Fact")
        save_fact.setFixedHeight(32)
        save_fact.setFont(QFont(FONT_UI, 8, QFont.Weight.Bold))
        save_fact.setCursor(Qt.CursorShape.PointingHandCursor)
        save_fact.setStyleSheet(
            f"QPushButton {{ background: {C.PRI_GHO}; color: {C.PRI}; border: 1px solid {C.PRI_DIM}; border-radius: 6px; padding: 0 12px; }}"
        )
        save_fact.clicked.connect(self._ui_save_fact)

        add_r.addWidget(self._mem_cat_combo)
        add_r.addWidget(self._mem_k_inp, stretch=1)
        add_r.addWidget(self._mem_v_inp, stretch=2)
        add_r.addWidget(save_fact)
        mem_card.body.addLayout(add_r)

        del_r = QHBoxLayout()
        del_r.setSpacing(6)
        self._mem_del_inp = QLineEdit()
        self._mem_del_inp.setPlaceholderText("Delete memory by #ID or key name...")
        self._mem_del_inp.setFixedHeight(30)
        self._mem_del_inp.setFont(QFont(FONT_UI, 8))
        self._mem_del_inp.setStyleSheet(INPUT_CSS)
        self._mem_del_inp.returnPressed.connect(self._ui_delete_fact)

        del_mem_btn = QPushButton(" Delete")
        del_mem_btn.setIcon(svg_icon("trash-2", C.OFF, 13))
        del_mem_btn.setFixedHeight(30)
        del_mem_btn.setFont(QFont(FONT_UI, 8, QFont.Weight.Bold))
        del_mem_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        del_mem_btn.setStyleSheet(
            f"QPushButton {{ background: {C.PANEL2}; color: {C.OFF}; border: 1px solid {C.BORDER}; border-radius: 6px; padding: 0 10px; }}"
        )
        del_mem_btn.clicked.connect(self._ui_delete_fact)

        ref_mem_btn = QPushButton(" Refresh")
        ref_mem_btn.setIcon(svg_icon("refresh-cw", C.PRI, 13))
        ref_mem_btn.setFixedHeight(30)
        ref_mem_btn.setFont(QFont(FONT_UI, 8, QFont.Weight.DemiBold))
        ref_mem_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        ref_mem_btn.setStyleSheet(
            f"QPushButton {{ background: {C.PANEL2}; color: {C.PRI}; border: 1px solid {C.BORDER_B}; border-radius: 6px; padding: 0 10px; }}"
        )
        ref_mem_btn.clicked.connect(self._refresh_memory_view)

        del_r.addWidget(self._mem_del_inp, stretch=1)
        del_r.addWidget(del_mem_btn)
        del_r.addWidget(ref_mem_btn)
        mem_card.body.addLayout(del_r)

        self._mem_view = QTextEdit()
        self._mem_view.setReadOnly(True)
        self._mem_view.setFont(QFont(FONT_MONO, 8))
        self._mem_view.setStyleSheet(
            f"QTextEdit {{ background: {C.DARK}; color: {C.TEXT}; border: 1px solid {C.BORDER}; border-radius: 8px; padding: 8px; }} {SCROLLBAR_CSS}"
        )
        mem_card.body.addWidget(self._mem_view, stretch=1)
        row.addWidget(mem_card, stretch=1)

        # Right Column: Local Offline Document RAG (top) + Analytics (bottom)
        right_col = QVBoxLayout()
        right_col.setSpacing(12)

        rag_card = GlassCard(
            "Local Offline RAG (PDF / DOCX / Notes / Code)",
            "book-open",
            help_tip=(
                "Indexes your PDFs, DOCX, Markdown, and source code folders locally so you can search documents with zero cloud API usage. "
                "What to do: Click Add File or Add Folder, then type keywords in Search Docs below."
            ),
            guide_cb=self._open_guidebook,
            guide_topic="knowledge_rag",
            guide_tip="Open step-by-step guide for indexing and querying local documents.",
        )
        rag_act = QHBoxLayout()
        rag_act.setSpacing(6)

        add_file_btn = QPushButton(" Add File")
        add_file_btn.setIcon(svg_icon("plus", C.GREEN, 13))
        add_file_btn.setFixedHeight(30)
        add_file_btn.setFont(QFont(FONT_UI, 8, QFont.Weight.Bold))
        add_file_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        add_file_btn.setStyleSheet(
            f"QPushButton {{ background: {C.PRI_GHO}; color: {C.GREEN}; border: 1px solid {C.GREEN_D}; border-radius: 6px; padding: 0 10px; }}"
        )
        add_file_btn.clicked.connect(self._ui_rag_add_file)

        add_dir_btn = QPushButton(" Add Folder")
        add_dir_btn.setIcon(svg_icon("folder", C.PRI, 13))
        add_dir_btn.setFixedHeight(30)
        add_dir_btn.setFont(QFont(FONT_UI, 8, QFont.Weight.Bold))
        add_dir_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        add_dir_btn.setStyleSheet(
            f"QPushButton {{ background: {C.PANEL2}; color: {C.PRI}; border: 1px solid {C.BORDER_B}; border-radius: 6px; padding: 0 10px; }}"
        )
        add_dir_btn.clicked.connect(self._ui_rag_add_folder)

        self._rag_del_combo = QComboBox()
        self._rag_del_combo.setFixedHeight(30)
        self._rag_del_combo.setFont(QFont(FONT_UI, 8))
        self._rag_del_combo.setStyleSheet(
            f"QComboBox {{ background: {C.PANEL2}; color: {C.TEXT}; border: 1px solid {C.BORDER}; border-radius: 6px; padding: 0 6px; }}"
        )

        rem_doc_btn = QPushButton(" Remove")
        rem_doc_btn.setIcon(svg_icon("trash-2", C.OFF, 12))
        rem_doc_btn.setFixedHeight(30)
        rem_doc_btn.setFont(QFont(FONT_UI, 8, QFont.Weight.Bold))
        rem_doc_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        rem_doc_btn.setStyleSheet(
            f"QPushButton {{ background: {C.PANEL2}; color: {C.OFF}; border: 1px solid {C.BORDER}; border-radius: 6px; padding: 0 10px; }}"
        )
        rem_doc_btn.clicked.connect(self._ui_rag_delete_doc)

        rag_act.addWidget(add_file_btn)
        rag_act.addWidget(add_dir_btn)
        rag_act.addWidget(self._rag_del_combo, stretch=1)
        rag_act.addWidget(rem_doc_btn)
        rag_card.body.addLayout(rag_act)

        rag_srch = QHBoxLayout()
        rag_srch.setSpacing(6)
        self._rag_search_inp = QLineEdit()
        self._rag_search_inp.setPlaceholderText("Search your PDFs, DOCX, notes, and code (0 API)...")
        self._rag_search_inp.setFixedHeight(30)
        self._rag_search_inp.setFont(QFont(FONT_UI, 8))
        self._rag_search_inp.setStyleSheet(INPUT_CSS)
        self._rag_search_inp.returnPressed.connect(self._ui_rag_search)

        rag_srch_btn = QPushButton(" Search Docs")
        rag_srch_btn.setIcon(svg_icon("search", C.PRI, 13))
        rag_srch_btn.setFixedHeight(30)
        rag_srch_btn.setFont(QFont(FONT_UI, 8, QFont.Weight.Bold))
        rag_srch_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        rag_srch_btn.setStyleSheet(
            f"QPushButton {{ background: {C.PANEL2}; color: {C.WHITE}; border: 1px solid {C.BORDER_B}; border-radius: 6px; padding: 0 10px; }}"
        )
        rag_srch_btn.clicked.connect(self._ui_rag_search)
        rag_srch.addWidget(self._rag_search_inp, stretch=1)
        rag_srch.addWidget(rag_srch_btn)
        rag_card.body.addLayout(rag_srch)

        self._rag_view = QTextEdit()
        self._rag_view.setReadOnly(True)
        self._rag_view.setFont(QFont(FONT_MONO, 8))
        self._rag_view.setStyleSheet(
            f"QTextEdit {{ background: {C.DARK}; color: {C.TEXT}; border: 1px solid {C.BORDER}; border-radius: 8px; padding: 8px; }} {SCROLLBAR_CSS}"
        )
        rag_card.body.addWidget(self._rag_view, stretch=1)
        right_col.addWidget(rag_card, stretch=3)

        st_card = GlassCard(
            "Usage Analytics & Token Savings",
            "activity",
            help_tip=(
                "Summarizes command volume, offline handling share, and estimated cloud API tokens saved by local execution. "
                "What to do: Check here to monitor how much work A.L.G.O.R.A completes locally."
            ),
        )
        self._stats_view = QTextEdit()
        self._stats_view.setReadOnly(True)
        self._stats_view.setFont(QFont(FONT_MONO, 8))
        self._stats_view.setStyleSheet(
            f"QTextEdit {{ background: {C.DARK}; color: {C.TEXT}; border: 1px solid {C.BORDER}; border-radius: 8px; padding: 8px; }} {SCROLLBAR_CSS}"
        )
        st_card.body.addWidget(self._stats_view, stretch=1)
        right_col.addWidget(st_card, stretch=2)

        row.addLayout(right_col, stretch=1)
        lay.addLayout(row, stretch=1)

        studio_card = GlassCard(
            "Personal AI Model Studio (Dataset, Instant Persona & QLoRA)",
            "sparkles",
            help_tip=(
                "Packages your saved facts & preferences into a personal 'algora-personal' Ollama model, or exports a privacy-filtered "
                "JSONL dataset + Free Colab T4 QLoRA notebook. "
                "What to do: Click Build Persona Model for instant local personalization, or Export Dataset + Colab -> fine-tune -> Import GGUF."
            ),
            guide_cb=self._open_guidebook,
            guide_topic="knowledge_rag",
            guide_tip="Open Personal Model Studio & QLoRA fine-tuning instructions.",
        )
        studio_card.body.setSpacing(6)
        self._studio_status_lbl = QLabel("Checking studio status...")
        self._studio_status_lbl.setFont(QFont(FONT_MONO, 8))
        self._studio_status_lbl.setWordWrap(True)
        self._studio_status_lbl.setStyleSheet(f"color: {C.TEXT_MED}; background: transparent;")
        studio_card.body.addWidget(self._studio_status_lbl)

        st_btns = QHBoxLayout()
        st_btns.setSpacing(8)

        def _make_studio_btn(ico_name: str, text: str, slot, accent: bool = False, tip: str = "") -> QPushButton:
            btn = QPushButton(f" {text.replace('&', '&&')}")
            btn.setIcon(svg_icon(ico_name, C.BG if accent else C.PRI, 14))
            btn.setIconSize(QSize(14, 14))
            btn.setFixedHeight(30)
            btn.setFont(QFont(FONT_UI, 8, QFont.Weight.Bold))
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            if tip:
                btn.setToolTip(tip)
            if accent:
                btn.setStyleSheet(
                    f"QPushButton {{ background: {C.PRI}; color: {C.BG}; border: 1px solid {C.PRI}; "
                    f"border-radius: 6px; padding: 0 12px; }}"
                    f"QPushButton:hover {{ background: {C.WHITE}; border-color: {C.WHITE}; }}"
                )
            else:
                btn.setStyleSheet(
                    f"QPushButton {{ background: {C.PANEL2}; color: {C.TEXT}; border: 1px solid {C.BORDER}; "
                    f"border-radius: 6px; padding: 0 10px; }}"
                    f"QPushButton:hover {{ background: {C.PRI_GHO}; border-color: {C.PRI_DIM}; color: {C.PRI}; }}"
                )
            btn.clicked.connect(slot)
            return btn

        st_btns.addWidget(
            _make_studio_btn(
                "download",
                "Export Dataset + Colab",
                self._ui_export_dataset,
                tip="Export privacy-filtered JSONL dataset and Free Colab T4 QLoRA notebook",
            )
        )
        st_btns.addWidget(
            _make_studio_btn(
                "sparkles",
                "Build Persona Model",
                self._ui_build_persona_model,
                accent=True,
                tip="Build or update local 'algora-personal' Ollama model from learned persona and rules",
            )
        )
        st_btns.addWidget(
            _make_studio_btn(
                "layers",
                "Import GGUF",
                self._ui_import_gguf,
                tip="Import a fine-tuned .gguf model from Colab QLoRA into local Ollama",
            )
        )
        st_btns.addWidget(
            _make_studio_btn(
                "folder",
                "Open Finetune Folder",
                self._ui_open_finetune_folder,
                tip="Open data/finetune folder",
            )
        )
        st_btns.addStretch()
        studio_card.body.addLayout(st_btns)
        lay.addWidget(studio_card)
        return page

    def _ui_save_fact(self):
        cat = self._mem_cat_combo.currentData() if hasattr(self, "_mem_cat_combo") else "identity"
        k = self._mem_k_inp.text().strip()
        v = self._mem_v_inp.text().strip()
        if not k or not v:
            return
        from core.long_memory import remember
        from core.personal_knowledge import upsert_memory

        mid = upsert_memory(cat or "notes", k, v, source="manual", confidence=1.0)
        msg = remember(cat if cat in ("identity", "preferences", "projects", "notes") else "notes", k, v)
        if mid is None:
            self.add_message("system", "[WARN] Blocked sensitive or invalid fact.")
            return
        self._mem_k_inp.clear()
        self._mem_v_inp.clear()
        self.add_message("system", msg)
        self._refresh_memory_view()

    def _ui_delete_fact(self):
        target = self._mem_del_inp.text().strip() if hasattr(self, "_mem_del_inp") else ""
        if not target:
            return
        from core.personal_knowledge import delete_memory

        ok = delete_memory(target)
        self._mem_del_inp.clear()
        self.add_message("system", f"[OK] Deleted memory '{target}'." if ok else f"[WARN] Memory '{target}' not found.")
        self._refresh_memory_view()

    def _ui_rag_add_file(self):
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Select Document or Code File for Offline RAG",
            os.path.expanduser("~"),
            "Documents & Code (*.pdf *.docx *.txt *.md *.py *.js *.ts *.json *.csv *.html);;All Files (*.*)",
        )
        if not path:
            return
        self.add_message("system", f"[RAG] Indexing {os.path.basename(path)}...")

        def _bg():
            from core.personal_knowledge import ingest_file

            res = ingest_file(path)
            if res.get("ok"):
                self.add_message("system", f"[OK] Indexed '{res['filename']}' ({res['chunks']} chunks, {res['chars']} chars).")
            else:
                self.add_message("system", f"[WARN] Failed to index '{res.get('filename', path)}': {res.get('error', '')}")
            self.refresh_memory()

        threading.Thread(target=_bg, daemon=True).start()

    def _ui_rag_add_folder(self):
        folder = QFileDialog.getExistingDirectory(
            self,
            "Select Folder for Offline RAG Indexing",
            os.path.expanduser("~"),
        )
        if not folder:
            return
        self.add_message("system", f"[RAG] Scanning folder {os.path.basename(folder)}...")

        def _bg():
            from core.personal_knowledge import ingest_folder

            res = ingest_folder(folder, max_files=40)
            if res.get("ok"):
                self.add_message("system", f"[OK] Folder indexed: {res['indexed']} file(s) added ({res['failed']} skipped).")
            else:
                self.add_message("system", f"[WARN] Folder error: {res.get('error', '')}")
            self.refresh_memory()

        threading.Thread(target=_bg, daemon=True).start()

    def _ui_rag_delete_doc(self):
        if not hasattr(self, "_rag_del_combo"):
            return
        doc_id = self._rag_del_combo.currentData()
        if not doc_id:
            return
        from core.personal_knowledge import delete_document

        if delete_document(doc_id):
            self.add_message("system", f"[OK] Removed indexed document #{doc_id}.")
            self._refresh_memory_view()

    def _ui_rag_search(self):
        q = self._rag_search_inp.text().strip() if hasattr(self, "_rag_search_inp") else ""
        if not q:
            self._refresh_memory_view()
            return
        from core.personal_knowledge import search_documents

        hits = search_documents(q, limit=5, min_score=0.10)
        if not hits:
            self._rag_view.setPlainText(f"No matching snippets found for: '{q}'")
            return
        lines = [f"=== RAG SEARCH RESULTS ({len(hits)} matches) ==="]
        for h in hits:
            snippet = " ".join(h["content"].split())[:260]
            lines.append(f"\n[{h['filename']} | score={h['score']:.2f}]\n  {snippet}")
        self._rag_view.setPlainText("\n".join(lines))

    def _refresh_studio_status(self):
        if not hasattr(self, "_studio_status_lbl"):
            return
        try:
            from core.dataset_exporter import get_finetune_status

            st = get_finetune_status()
            ds_txt = f"ready ({st['dataset_rows']} pairs)" if st["dataset_exists"] else "not exported"
            nb_txt = "ready" if st["notebook_exists"] else "missing"
            if not st["ollama_running"]:
                pm_txt = "ollama offline"
            elif st["persona_installed"]:
                pm_txt = f"{st['persona_model']} INSTALLED"
            else:
                pm_txt = "not built yet"
            self._studio_status_lbl.setText(
                f"Dataset: {ds_txt} | Colab QLoRA .ipynb: {nb_txt} | Persona Model: {pm_txt}"
            )
        except Exception as e:
            self._studio_status_lbl.setText(f"Studio status error: {e}")

    def _ui_export_dataset(self):
        try:
            from core.dataset_exporter import export_training_dataset, generate_colab_notebook

            ds_res = export_training_dataset()
            nb_res = generate_colab_notebook()
            msg = (
                f"[OK] Exported {ds_res['total_examples']} training pairs "
                f"(seed={ds_res['seed_count']}, memory={ds_res['memory_qa_count']}, "
                f"history={ds_res['history_count']}, filtered={ds_res['filtered_sensitive']}) "
                f"& Free Colab notebook -> {nb_res['path']}"
            )
            self._studio_status_lbl.setText(msg)
            self.add_message("system", msg)
            self._refresh_studio_status()
        except Exception as e:
            self._studio_status_lbl.setText(f"[FAIL] Export error: {e}")

    def _ui_build_persona_model(self):
        if getattr(self, "_studio_busy", False):
            return
        self._studio_busy = True
        self._studio_status_lbl.setText("Building 'algora-personal' on Ollama from learned profile...")

        def _bg():
            from core.dataset_exporter import build_ollama_persona_model

            res = build_ollama_persona_model()

            def _done():
                self._studio_busy = False
                if self._closing:
                    return
                if res.get("ok"):
                    try:
                        from core.llm_router import get_router

                        get_router().set_models(
                            "ollama",
                            [res["model_name"], "qwen3:4b-instruct-2507-q4_K_M", "qwen2.5:3b", "qwen3:4b"],
                        )
                        self._refresh_settings_tab()
                    except Exception:
                        pass
                    self.add_message(
                        "system",
                        f"[OK] Custom local model '{res['model_name']}' created from {res['base_model']} and activated.",
                    )
                else:
                    self.add_message("system", f"[FAIL] Persona model build failed: {res.get('error', 'unknown')}")
                self._refresh_studio_status()

            if not self._closing:
                self._ui_call_sig.emit(_done)

        threading.Thread(target=_bg, daemon=True).start()

    def _ui_import_gguf(self):
        if getattr(self, "_studio_busy", False):
            return
        from core.dataset_exporter import FINETUNE_DIR, import_gguf_to_ollama

        os.makedirs(FINETUNE_DIR, exist_ok=True)
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Select Fine-Tuned GGUF Model",
            FINETUNE_DIR,
            "GGUF Models (*.gguf);;All Files (*)",
        )
        if not path:
            return

        base_name = os.path.splitext(os.path.basename(path))[0] or "algora-qlora"
        self._studio_busy = True
        self._studio_status_lbl.setText(f"Importing GGUF '{os.path.basename(path)}' into local Ollama...")

        def _bg():
            res = import_gguf_to_ollama(path, model_name=base_name)

            def _done():
                self._studio_busy = False
                if self._closing:
                    return
                if res.get("ok"):
                    try:
                        from core.llm_router import get_router

                        get_router().set_models(
                            "ollama",
                            [res["model_name"], "algora-personal", "qwen3:4b-instruct-2507-q4_K_M", "qwen2.5:3b", "qwen3:4b"],
                        )
                        self._refresh_settings_tab()
                    except Exception:
                        pass
                    self.add_message("system", f"[OK] GGUF imported as '{res['model_name']}' in Ollama.")
                else:
                    self.add_message("system", f"[FAIL] GGUF import failed: {res.get('error', 'unknown')}")
                self._refresh_studio_status()

            if not self._closing:
                self._ui_call_sig.emit(_done)

        threading.Thread(target=_bg, daemon=True).start()

    def _ui_open_finetune_folder(self):
        try:
            from core.dataset_exporter import FINETUNE_DIR

            os.makedirs(FINETUNE_DIR, exist_ok=True)
            if hasattr(os, "startfile"):
                os.startfile(FINETUNE_DIR)
            self.add_message("system", f"[OK] Finetune directory: {FINETUNE_DIR}")
        except Exception as e:
            self.add_message("system", f"[WARN] Could not open finetune directory: {e}")

    def _refresh_memory_view(self):
        if self._closing:
            return
        try:
            from core.personal_knowledge import list_documents, list_memories, sync_from_legacy_long_memory
            from core.self_learner import get_persona_summary

            sync_from_legacy_long_memory()
            if hasattr(self, "_persona_lbl"):
                self._persona_lbl.setText(get_persona_summary())

            mems = list_memories(limit=80)
            lines = ["=== SELF-LEARNING MEMORY BANK ==="]
            if not mems:
                lines.append("\nNo learned facts yet. Just chat normally or save a fact above.")
            else:
                cur_cat = None
                for m in mems:
                    if m["category"] != cur_cat:
                        cur_cat = m["category"]
                        lines.append(f"\n[{cur_cat.upper()}]")
                    lines.append(f"  #{m['id']} | {m['key']}: {m['content']}  [{m['source']}]")
            if hasattr(self, "_mem_view"):
                self._mem_view.setPlainText("\n".join(lines))

            docs = list_documents()
            if hasattr(self, "_rag_del_combo"):
                self._rag_del_combo.blockSignals(True)
                self._rag_del_combo.clear()
                for d in docs:
                    self._rag_del_combo.addItem(f"#{d['id']} {d['filename']}", d["id"])
                self._rag_del_combo.blockSignals(False)

            if hasattr(self, "_rag_view"):
                if not docs:
                    self._rag_view.setPlainText(
                        "No local files indexed yet.\nClick '+ Add File' or '+ Add Folder' above to index PDFs, DOCX, notes, or code (0 MB VRAM, 0 API)."
                    )
                else:
                    dlines = [f"=== INDEXED LOCAL DOCUMENTS ({len(docs)}) ==="]
                    for d in docs:
                        dlines.append(f"  #{d['id']} | {d['filename']}  [{d['doc_type'].upper()} · {d['chunk_count']} chunks · {d['char_count']} chars]")
                    self._rag_view.setPlainText("\n".join(dlines))

            self._refresh_studio_status()
            self._refresh_tasks_view()
        except Exception as e:
            print(f"memory view error: {e}")

    def _refresh_stats(self):
        if self._closing:
            return
        try:
            from core.llm_router import get_router

            tstats = get_router().get_token_stats()
            zero_hits = tstats.get("zero_api_hits", 0)
            local_calls = tstats.get("local_calls", 0)
            api_calls = tstats.get("api_calls", 0)
            total_ops = zero_hits + local_calls + api_calls
            zero_pct = ((zero_hits + local_calls) / total_ops * 100.0) if total_ops > 0 else 100.0
            tot_tok = tstats.get("prompt_tokens", 0) + tstats.get("completion_tokens", 0)

            lines = [
                f"Zero-API Hits:          {zero_hits} ({zero_pct:.0f}% 0-cost total)",
                f"Local GPU Calls (0 API): {local_calls}",
                f"Cloud API Calls:        {api_calls}",
                f"Est. Tokens:            {tot_tok} ({tstats.get('prompt_tokens', 0)} in / {tstats.get('completion_tokens', 0)} out)",
            ]
            phits = tstats.get("provider_hits") or {}
            if phits:
                lines.append("Provider Hits:   " + ", ".join(f"{k}:{v}" for k, v in phits.items()))

            if self.learner:
                s = self.learner.get_stats()
                lines.extend([
                    "",
                    f"Total Sessions:  {s['total_sessions']}",
                    f"Total Commands:  {s['total_commands']}",
                    f"History entries: {s['history_count']}",
                    "",
                    "Top Commands:",
                ] + [f"  * {k}: {v}x" for k, v in s["top_commands"]])

            if hasattr(self, "_stats_view"):
                self._stats_view.setPlainText("\n".join(lines))
            if hasattr(self, "_sync_usage_stats"):
                self._sync_usage_stats()
            if hasattr(self, "_sync_rl_dashboard"):
                self._sync_rl_dashboard()
        except Exception as e:
            print(f"stats refresh error: {e}")
