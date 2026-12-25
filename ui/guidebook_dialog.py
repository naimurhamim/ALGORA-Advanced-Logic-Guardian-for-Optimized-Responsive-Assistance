# -*- coding: utf-8 -*-
"""
A.L.G.O.R.A 2.0 -- English In-App Help Tooltips & Interactive User Guidebook (Zero Emojis)
Provides:
  - format_help_tip(title, what, how)
  - make_help_badge(tip_text, title="", how="", size=18)
  - make_guidebook_btn(topic_key, on_open, tip="", compact=True)
  - GUIDEBOOK_SECTIONS
  - GuidebookDialog
"""

from __future__ import annotations

import html
import textwrap

from PyQt6.QtCore import QSize, Qt
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QTextBrowser,
    QToolTip,
    QVBoxLayout,
)

from ui.icons import svg_icon, svg_pixmap
from ui.qt_theme import C, FONT_UI, INPUT_CSS, SCROLLBAR_CSS, TOOLTIP_CSS


def _wrap_html_lines(text: str, width: int = 58) -> str:
    clean = " ".join(str(text or "").split())
    if not clean:
        return ""
    lines = textwrap.wrap(clean, width=width, break_long_words=False, break_on_hyphens=False)
    return "<br>".join(html.escape(ln) for ln in lines)


def format_help_tip(title: str, what: str, how: str = "") -> str:
    """Format a crisp Midnight-Navy English hover explanation showing what it does + what to do."""
    blocks: list[str] = []
    t_clean = str(title or "").strip()
    if t_clean:
        blocks.append(f"<b style='color:#F8FBFF;'>{html.escape(t_clean)}</b>")

    what_html = _wrap_html_lines(what)
    if what_html:
        blocks.append(f"<span style='color:#E2F1FF;'>{what_html}</span>")

    how_clean = " ".join(str(how or "").split())
    if how_clean:
        how_lines = textwrap.wrap(
            how_clean, width=54, break_long_words=False, break_on_hyphens=False
        )
        first = html.escape(how_lines[0])
        rest = "<br>".join(html.escape(ln) for ln in how_lines[1:])
        how_html = (
            f"<span style='color:#00D4FF;'><b>What to do:</b></span> "
            f"<span style='color:#CFE7FF;'>{first}</span>"
        )
        if rest:
            how_html += f"<br><span style='color:#CFE7FF;'>{rest}</span>"
        blocks.append(how_html)

    return "<br>".join(blocks)


def make_help_badge(
    tip_text: str,
    title: str = "",
    how: str = "",
    size: int = 18,
) -> QPushButton:
    """Create a subtle circular '?' badge that reveals English guidance on hover or click."""
    btn = QPushButton()
    btn.setObjectName("HelpTipBadge")
    btn.setFixedSize(size, size)
    btn.setIcon(svg_icon("help-circle", C.TEXT_MED, max(12, size - 4)))
    btn.setIconSize(QSize(max(12, size - 4), max(12, size - 4)))
    btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    btn.setCursor(Qt.CursorShape.WhatsThisCursor)

    raw = str(tip_text or "").strip()
    how_txt = str(how or "").strip()
    if not how_txt and "What to do:" in raw and not raw.startswith("<"):
        raw_part, how_part = raw.split("What to do:", 1)
        raw = raw_part.strip()
        how_txt = how_part.strip()
    if title or how_txt:
        tip = format_help_tip(title, raw, how_txt)
    elif raw.startswith("<"):
        tip = raw
    else:
        tip = format_help_tip("", raw)
    btn.setToolTip(tip)

    btn.setStyleSheet(f"""
        QPushButton#HelpTipBadge {{
            background: rgba(14, 32, 62, 165);
            border: 1px solid rgba(56, 189, 248, 55);
            border-radius: {size // 2}px;
            padding: 0px;
        }}
        QPushButton#HelpTipBadge:hover {{
            background: rgba(0, 212, 255, 36);
            border: 1px solid {C.PRI};
        }}
    """)

    def _show_on_click():
        QToolTip.showText(btn.mapToGlobal(btn.rect().bottomLeft()), btn.toolTip(), btn)

    btn.clicked.connect(_show_on_click)
    return btn


def make_guidebook_btn(
    topic_key: str,
    on_open,
    tip: str = "",
    compact: bool = True,
) -> QPushButton:
    """Create a contextual 'book-open' Guidebook icon button wired to a specific guide topic."""
    btn = QPushButton("" if compact else " Guide")
    btn.setObjectName("GuidebookIconBtn")
    btn.setIcon(svg_icon("book-open", C.PRI, 13))
    btn.setIconSize(QSize(13, 13))
    if compact:
        btn.setFixedSize(24, 24)
    else:
        btn.setFixedHeight(24)
    btn.setFont(QFont(FONT_UI, 7, QFont.Weight.Bold))
    btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    btn.setCursor(Qt.CursorShape.PointingHandCursor)

    tip_msg = tip or "Open the step-by-step English Guidebook for this section."
    btn.setToolTip(
        format_help_tip(
            "Open User Guidebook",
            tip_msg,
            "Click to open detailed setup steps, examples, and tips.",
        )
    )

    pad = "0px" if compact else "0 9px"
    btn.setStyleSheet(f"""
        QPushButton#GuidebookIconBtn {{
            background: rgba(0, 212, 255, 22);
            color: {C.PRI};
            border: 1px solid rgba(0, 212, 255, 80);
            border-radius: 7px;
            padding: {pad};
        }}
        QPushButton#GuidebookIconBtn:hover {{
            background: rgba(0, 212, 255, 45);
            border: 1px solid {C.PRI};
            color: {C.WHITE};
        }}
    """)

    if callable(on_open):
        btn.clicked.connect(lambda _c=False, tk=topic_key: on_open(tk))
    return btn


GUIDEBOOK_SECTIONS: list[dict] = [
    {
        "key": "quick_start",
        "title": "Quick Start & Shortcuts",
        "subtitle": "Everyday flow, bilingual speech, barge-in interrupt, and keyboard controls",
        "icon": "home",
        "summary": (
            "A.L.G.O.R.A runs system tools, apps, timers, notes, math, and web shortcuts locally at 0 API cost. "
            "Whenever a request needs reasoning or conversation, Auto Router picks your fastest connected Cloud API "
            "and falls back cleanly to Local GPU (Ollama) if offline or rate-limited."
        ),
        "steps": [
            "Open the Home tab and either type in the bottom command bar or click 'Click to Speak'.",
            "Keep the topbar language button on AUTO so you can speak naturally in English or Bangla anytime.",
            "Smart Desktop Automation (v2.2.0): UI clicks check Grounding Cache -> Windows UI Automation -> Local OCR first at 0 API cost before using Vision, and verify results locally.",
            "Instant Physical Takeover & Policy Gate: Moving your physical mouse or pressing Esc twice stops multi-step automation immediately; password fields and irreversible delete/pay actions ask confirmation first.",
            "While A.L.G.O.R.A is talking, click Interrupt (or press Esc) to stop speech immediately — or keep speaking with Voice Barge-In enabled.",
            "After any reply on Home, click Good or Wrong once to teach A.L.G.O.R.A whether the action matched what you wanted.",
            "Use keyboard shortcuts anytime: F1 (Guidebook), Ctrl+K (Quick Command Palette), Ctrl+M (Compact Mini-Mode), Ctrl+B (Sidebar), F4 (Mute Mic), Esc (Stop Speech/Scrolling), Ctrl+Q (Quit).",
        ],
        "examples": [
            '"open youtube"  or  "notepad kholo"',
            '"self check"  (runs 0-API capture, UIA & cache diagnostics)',
            '"volume 40%"  /  "brightness 70%"',
            '"scroll down slowly"  then later  "stop scrolling"',
            '"remind me to stretch in 15 minutes"',
            '"what is the brain status"',
        ],
        "tips": [
            "Compact Mini-Mode (Ctrl+M) turns A.L.G.O.R.A into a slim floating chat bar while you work or code.",
            "Press Alt+Space when minimized to the system tray to summon the Quick Command Bar anywhere on Windows.",
        ],
    },
    {
        "key": "api_and_gpu",
        "title": "Cloud APIs & Local GPU",
        "subtitle": "Connect free Cloud APIs in 30 seconds or set up 100% offline GPU inference",
        "icon": "brain",
        "summary": (
            "In Brain, you control how A.L.G.O.R.A thinks. All API keys are encrypted locally on your PC using "
            "Windows DPAPI and never leave your machine except to authenticate with that chosen provider."
        ),
        "steps": [
            "Get a free API key from Groq (console.groq.com/keys, starts with gsk_), Google Gemini (aistudio.google.com/apikey, starts with AIza or AQ.), or OpenRouter (openrouter.ai/keys, starts with sk-or-v1-).",
            "Go to Brain -> Smart Quick-Add Any API Key, paste 1 or more keys (comma or newline separated for automatic rate-limit backup), and click 'Auto-Detect & Connect'.",
            "A.L.G.O.R.A automatically identifies each provider, pings it live, picks the best free model, and adds its card under Connected Cloud AI Providers.",
            "Optional Offline AI: Open Settings -> PC Hardware Analyzer (or Setup Wizard Step 2) to scan your CPU, RAM, GPU VRAM, and free disk drives automatically before choosing a local model.",
            "Auto-Scan Existing LLMs: Already have Ollama, LM Studio, Jan, or .gguf models on your PC? Click 'Browse Model Folder...' or 'Link / Use Selected' to reuse them at 0 GB extra disk cost.",
            "Low-End PC Warning & Custom Storage Drive: PCs with <= 8 GB RAM and no dedicated GPU show a clear advisory recommending Free Cloud APIs (Groq/Gemini) + Zero-API Core to avoid lag, and you can switch model storage off C: to another drive anytime.",
            "Keep AUTO FAILOVER selected so A.L.G.O.R.A uses fast cloud APIs when available and switches to backup keys or Local GPU automatically if limits hit.",
        ],
        "examples": [
            "Paste multiple backup keys together: gsk_key1, gsk_key2",
            "Enable Strict Provider Lock if you only want one specific provider used without failover.",
            "Click 'Reset Cooldowns' if a rate-limited provider is ready again.",
            "Click 'Free GPU VRAM' when launching heavy games or GPU tools.",
        ],
        "tips": [
            "ZERO-LLM (0 API) mode disables all cloud/GPU chat calls and runs instant local rules + Neural RL actions only.",
            "You can connect a custom OpenAI-compatible server via '+ Add Provider Manually / Custom OpenAI Endpoint' in Box 3.",
        ],
    },
    {
        "key": "rl_brain",
        "title": "Neural RL & Teaching",
        "subtitle": "Train the local Student policy to handle your phrases at 0-LLM & 0-VRAM",
        "icon": "sparkles",
        "summary": (
            "A.L.G.O.R.A uses a Teacher-Student architecture: your LLM helps on unfamiliar commands while a tiny "
            "CPU-only Neural RL Brain (NumPy MLP + Contextual Bandit) learns your habits and takes over routine tasks at 0.01s."
        ),
        "steps": [
            "Every successful action earns +10 XP (+5 bonus when you click Good), while clicking Wrong or correcting within 5 seconds gives -15 penalty and prevents bad habits.",
            "Bandit Preferences learn choices like Spotify vs YouTube for music based on your active app, time of day, and Good/Wrong feedback.",
            "To teach your own slang or Banglish phrase immediately: go to Brain -> Neural RL Brain -> Quick Teach, enter your phrase (e.g. 'awaj komao') + the exact command (e.g. 'volume down'), and click Teach.",
            "You can also teach by voice or chat using 'teach: <your phrase> equals <command>'.",
            "Click 'Sleep Train Now' after collecting 10+ commands to retrain the local neural network in a few seconds on CPU and watch your stage grow from Infant -> Toddler -> Explorer -> Autonomous.",
        ],
        "examples": [
            'Voice teach: "teach: start coding equals coding mode"',
            'Check progress: "what is the brain status"',
            "Click Good under a reply on Home when music/app choice was right.",
            "Click Wrong immediately if A.L.G.O.R.A opened the wrong tool.",
        ],
        "tips": [
            "Your rl_brain.db stays private inside your local data/ folder and can be reset cleanly with 'Reset RL' anytime.",
            "Autonomy (0-LLM)% shows how much of your daily work runs directly from the local Student policy without calling any LLM.",
        ],
    },
    {
        "key": "routines_plugins",
        "title": "Routines, Linked Macros & Plugins",
        "subtitle": "Automate multi-step workflows and drop in custom .py commands",
        "icon": "zap",
        "summary": (
            "Smart Tools lets you trigger multi-app workflows in one command with zero LLM tokens, translate or "
            "calculate offline, and extend A.L.G.O.R.A with your own Python plugins."
        ),
        "steps": [
            "Open Smart Tools -> Zero-Token Preset Routines & Linked Macros and click any preset tile (Coding Mode, Study Mode, Gaming Mode, Privacy Mode) to launch its actions immediately.",
            "To create a custom routine: enter a short trigger phrase in the left input box (e.g. 'morning desk') and chain steps separated by 'then' in the right box (e.g. 'volume 35 then open youtube then open notepad'), then click Save Macro.",
            "Run your saved routine anytime from Home by typing or speaking its trigger phrase.",
            "To add custom Python extensions: click 'Open plugins/ Folder' in Community Plugins, drop a .py plugin file into plugins/, and click 'Reload Plugins'.",
        ],
        "examples": [
            "Linked macro: open vscode then open terminal then volume 40",
            "Quick utilities: 20% of 500  |  100 c to f  |  stopwatch",
            "Voice macro: 'coding mode' or your custom trigger phrase",
        ],
        "tips": [
            "Linked macros support English ('then'), Bangla ('তারপর'), or Banglish ('... kore') connectors.",
            "Use Calculator, Translator, Weather & Wikipedia cards in Smart Tools without spending any cloud API tokens.",
        ],
    },
    {
        "key": "knowledge_rag",
        "title": "Memory, RAG & Studio",
        "subtitle": "Teach permanent facts, index PDFs/DOCX locally, and build your personal model",
        "icon": "database",
        "summary": (
            "Knowledge Hub stores long-term personal facts, lets you search your own PDFs/DOCX/code completely "
            "offline (RAG), and packages your style into a custom Ollama persona or Colab QLoRA dataset."
        ),
        "steps": [
            "Self-Learning Memory: pick a category (identity, preferences, projects, notes), type a Key + Value (e.g. city = Dhaka), and click Save Fact — or say 'remember my favorite IDE is VS Code'.",
            "Local Offline RAG: click 'Add File' or 'Add Folder' in the right panel to index PDF, DOCX, TXT, Markdown, or source code files with 0 API usage.",
            "Use 'Search Docs' to query your indexed files offline, or ask A.L.G.O.R.A questions referencing your documents.",
            "Personal Model Studio: click 'Build Persona Model' to generate a local 'algora-personal' Ollama model reflecting your memory rules, or click 'Export Dataset + Colab' to fine-tune with Free Colab T4 QLoRA and later 'Import GGUF'.",
        ],
        "examples": [
            'Voice memory: "remember my github username is ..."',
            'Search offline docs: enter keywords inside Search Docs box',
            "Delete stale entry: type #ID or key name and click Delete",
        ],
        "tips": [
            "Built-in privacy filters block passwords and API keys (such as gsk_, AIza, AQ.) from being written into long-term memory or exported datasets.",
        ],
    },
    {
        "key": "voice_mic",
        "title": "Voice, Mic & Screen Vision",
        "subtitle": "Test your microphone, pick 302+ neural voices, and inspect your screen",
        "icon": "mic",
        "summary": (
            "Fine-tune microphone capture, separate English and Bangla Edge Neural voices, barge-in behavior, "
            "and instant screen analysis."
        ),
        "steps": [
            "Open Voice Assistant (or click the small arrow next to the Home microphone icon) to choose your active microphone device.",
            "Click 'Test Mic Live (3.5s)' and speak normally — confirm the live audio bar rises clearly into the cyan/green range.",
            "In Voice Engine Catalog (Voice Assistant or Settings), filter by English / Bangla / Female / Male, preview voices with Play, and click 'Set EN' or 'Set BN' separately.",
            "Keep 'Barge-In' enabled if you want your voice to interrupt A.L.G.O.R.A mid-sentence automatically.",
            "Click 'Screen' in the topbar (or say 'what is on my screen') to analyze your current window with Vision AI.",
        ],
        "examples": [
            "Switch listening language: click AUTO / EN / BN in the topbar",
            "Choose a Bangla voice: filter 'Bangla' -> pick Nabanita or Pradeep -> Set BN",
            "Choose an English voice: filter 'English' -> pick Ana or Jenny -> Set EN",
        ],
        "tips": [
            "Headphones prevent speaker audio from looping back into the microphone during continuous listening.",
            "Separate EN and BN voice selections make sure switching languages never picks the wrong voice gender.",
        ],
    },
]

_SECTIONS_BY_KEY: dict[str, dict] = {sec["key"]: sec for sec in GUIDEBOOK_SECTIONS}


def _render_section_html(sec: dict) -> str:
    title = html.escape(sec["title"])
    subtitle = html.escape(sec["subtitle"])
    summary = html.escape(sec["summary"])

    steps_html = "".join(
        f"<li style='margin-bottom:7px; color:#E2F1FF;'>{html.escape(step)}</li>"
        for step in sec.get("steps", [])
    )
    examples_html = "".join(
        f"<div style='background:#061124; border:1px solid #163963; border-radius:6px; "
        f"padding:6px 10px; margin-bottom:5px; font-family:Consolas, monospace; color:#00D4FF; "
        f"font-size:12px;'>{html.escape(ex)}</div>"
        for ex in sec.get("examples", [])
    )
    tips_html = "".join(
        f"<li style='margin-bottom:5px; color:#A8C4E0;'>{html.escape(tip)}</li>"
        for tip in sec.get("tips", [])
    )

    return f"""
    <div style="font-family:'Nirmala UI', 'Segoe UI', sans-serif; color:#E2F1FF; line-height:1.48;">
        <h2 style="color:#F8FBFF; margin:0 0 4px 0; font-size:18px;">{title}</h2>
        <div style="color:#8BB2D9; font-size:12px; margin-bottom:12px;">{subtitle}</div>

        <div style="background:#0A172D; border:1px solid #1F5691; border-radius:8px; padding:10px 12px; margin-bottom:14px;">
            <div style="color:#00D4FF; font-weight:700; font-size:11px; letter-spacing:0.6px; margin-bottom:4px;">OVERVIEW</div>
            <div style="color:#E2F1FF; font-size:13px;">{summary}</div>
        </div>

        <div style="color:#22E58B; font-weight:700; font-size:12px; letter-spacing:0.5px; margin:8px 0 6px 0;">
            WHAT YOU NEED TO DO (STEP BY STEP)
        </div>
        <ol style="margin:0 0 14px 18px; padding:0; font-size:13px;">
            {steps_html}
        </ol>

        <div style="color:#00D4FF; font-weight:700; font-size:12px; letter-spacing:0.5px; margin:8px 0 6px 0;">
            EXAMPLE COMMANDS &amp; ACTIONS
        </div>
        <div style="margin-bottom:14px;">
            {examples_html}
        </div>

        <div style="background:#08162C; border:1px solid #163963; border-radius:8px; padding:10px 12px;">
            <div style="color:#F59E0B; font-weight:700; font-size:11px; letter-spacing:0.6px; margin-bottom:5px;">PRO TIPS</div>
            <ul style="margin:0 0 0 16px; padding:0; font-size:12px;">
                {tips_html}
            </ul>
        </div>
    </div>
    """


class GuidebookDialog(QDialog):
    """Interactive Midnight-Navy Glass English User Guidebook with topic navigation and live search."""

    def __init__(self, initial_topic: str = "quick_start", parent=None):
        super().__init__(parent)
        self.setObjectName("AlgoraGuidebookDialog")
        self.setWindowTitle("A.L.G.O.R.A — User Guidebook (English)")
        self.setMinimumSize(840, 560)
        self.resize(920, 620)
        self.setStyleSheet(
            f"""
            QDialog#AlgoraGuidebookDialog {{
                background: {C.BG};
                color: {C.TEXT};
                border: 1px solid {C.BORDER_B};
            }}
            {TOOLTIP_CSS}
            """
        )

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 14, 16, 14)
        root.setSpacing(12)

        # Header Bar
        hdr = QFrame()
        hdr.setStyleSheet(
            f"QFrame {{ background: {C.PANEL}; border: 1px solid {C.BORDER_B}; border-radius: 12px; }}"
        )
        hl = QHBoxLayout(hdr)
        hl.setContentsMargins(14, 10, 14, 10)
        hl.setSpacing(10)

        ico_wrap = QFrame()
        ico_wrap.setFixedSize(36, 36)
        ico_wrap.setStyleSheet(
            "QFrame { background: rgba(0, 212, 255, 26); border: 1px solid rgba(0, 212, 255, 90); border-radius: 9px; }"
        )
        iw = QVBoxLayout(ico_wrap)
        iw.setContentsMargins(0, 0, 0, 0)
        ico_lbl = QLabel()
        ico_lbl.setPixmap(svg_pixmap("book-open", C.PRI, 18))
        ico_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ico_lbl.setStyleSheet("background: transparent; border: none;")
        iw.addWidget(ico_lbl)
        hl.addWidget(ico_wrap)

        tcol = QVBoxLayout()
        tcol.setSpacing(1)
        title_lbl = QLabel("A.L.G.O.R.A User Guidebook")
        title_lbl.setFont(QFont(FONT_UI, 12, QFont.Weight.Bold))
        title_lbl.setStyleSheet(f"color: {C.WHITE}; background: transparent; border: none;")
        tcol.addWidget(title_lbl)

        sub_lbl = QLabel("Step-by-step English setup instructions for every manual setting and workflow.")
        sub_lbl.setFont(QFont(FONT_UI, 8))
        sub_lbl.setStyleSheet(f"color: {C.TEXT_MED}; background: transparent; border: none;")
        tcol.addWidget(sub_lbl)
        hl.addLayout(tcol, stretch=1)

        self._search_inp = QLineEdit()
        self._search_inp.setPlaceholderText("Search guide (e.g. ollama, api, teach, macro, mic)...")
        self._search_inp.setFixedSize(290, 32)
        self._search_inp.setFont(QFont(FONT_UI, 9))
        self._search_inp.setStyleSheet(INPUT_CSS)
        self._search_inp.textChanged.connect(self.filter_topics)
        hl.addWidget(self._search_inp)
        root.addWidget(hdr)

        # Body Split: Topic List (Left) + Rich Guide Viewer (Right)
        body = QHBoxLayout()
        body.setSpacing(12)

        self._topic_list = QListWidget()
        self._topic_list.setFixedWidth(258)
        self._topic_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._topic_list.setFont(QFont(FONT_UI, 9, QFont.Weight.DemiBold))
        self._topic_list.setStyleSheet(
            f"""
            QListWidget {{
                background: {C.PANEL};
                color: {C.TEXT};
                border: 1px solid {C.BORDER};
                border-radius: 10px;
                padding: 6px;
                outline: none;
            }}
            QListWidget::item {{
                padding: 10px 10px;
                border-radius: 7px;
                margin-bottom: 3px;
            }}
            QListWidget::item:hover {{
                background: {C.PANEL2};
                color: {C.WHITE};
            }}
            QListWidget::item:selected {{
                background: {C.PRI_GHO};
                color: {C.PRI};
                border: 1px solid {C.PRI_DIM};
            }}
            {SCROLLBAR_CSS}
            """
        )
        self._topic_list.currentItemChanged.connect(self._on_topic_item_changed)
        body.addWidget(self._topic_list)

        self._content_view = QTextBrowser()
        self._content_view.setOpenExternalLinks(True)
        self._content_view.setFont(QFont(FONT_UI, 9))
        self._content_view.setStyleSheet(
            f"""
            QTextBrowser {{
                background: {C.DARK};
                color: {C.TEXT};
                border: 1px solid {C.BORDER};
                border-radius: 10px;
                padding: 14px;
            }}
            {SCROLLBAR_CSS}
            """
        )
        body.addWidget(self._content_view, stretch=1)
        root.addLayout(body, stretch=1)

        # Footer Bar
        foot = QHBoxLayout()
        foot.setSpacing(8)
        hint = QLabel("Tip: Hover any '?' badge in A.L.G.O.R.A for quick inline help, or press F1 anytime for this Guidebook.")
        hint.setFont(QFont(FONT_UI, 8))
        hint.setStyleSheet(f"color: {C.TEXT_DIM}; background: transparent;")
        foot.addWidget(hint, stretch=1)

        close_btn = QPushButton("Close Guidebook")
        close_btn.setFixedHeight(32)
        close_btn.setFont(QFont(FONT_UI, 9, QFont.Weight.Bold))
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.setStyleSheet(
            f"QPushButton {{ background: {C.PRI_GHO}; color: {C.PRI}; border: 1px solid {C.PRI_DIM}; border-radius: 7px; padding: 0 16px; }}"
            f"QPushButton:hover {{ background: {C.PRI}; color: {C.BG}; }}"
        )
        close_btn.clicked.connect(self.close)
        foot.addWidget(close_btn)
        root.addLayout(foot)

        self._active_key = ""
        self.filter_topics("")
        if not self.select_topic(initial_topic):
            self.select_topic("quick_start")

    def filter_topics(self, query: str):
        q = (query or "").strip().lower()
        prev_key = self._active_key
        self._topic_list.blockSignals(True)
        self._topic_list.clear()

        for sec in GUIDEBOOK_SECTIONS:
            haystack = " ".join(
                [
                    sec["title"],
                    sec["subtitle"],
                    sec["summary"],
                    " ".join(sec.get("steps", [])),
                    " ".join(sec.get("examples", [])),
                    " ".join(sec.get("tips", [])),
                ]
            ).lower()
            if q and q not in haystack:
                continue
            item = QListWidgetItem(sec["title"])
            item.setIcon(svg_icon(sec.get("icon", "book-open"), C.PRI, 15))
            item.setData(Qt.ItemDataRole.UserRole, sec["key"])
            self._topic_list.addItem(item)

        self._topic_list.blockSignals(False)

        if self._topic_list.count() == 0:
            self._active_key = ""
            self._content_view.setHtml(
                "<div style='color:#8BB2D9; padding:20px; font-family:Nirmala UI;'>"
                "<b style='color:#F8FBFF;'>No matching guide topic found.</b><br>"
                "Clear the search box to see all setup sections."
                "</div>"
            )
            return

        if prev_key and self.select_topic(prev_key):
            return
        first_item = self._topic_list.item(0)
        if first_item is not None:
            self._topic_list.setCurrentItem(first_item)
            self._render_key(str(first_item.data(Qt.ItemDataRole.UserRole) or ""))

    def select_topic(self, topic_key: str) -> bool:
        target = (topic_key or "").strip()
        for row in range(self._topic_list.count()):
            item = self._topic_list.item(row)
            if item is not None and item.data(Qt.ItemDataRole.UserRole) == target:
                self._topic_list.setCurrentRow(row)
                self._render_key(target)
                return True
        if target in _SECTIONS_BY_KEY and self._search_inp.text().strip():
            self._search_inp.blockSignals(True)
            self._search_inp.clear()
            self._search_inp.blockSignals(False)
            self.filter_topics("")
            return self.select_topic(target)
        return False

    def current_topic_key(self) -> str:
        return self._active_key

    def _on_topic_item_changed(self, current: QListWidgetItem | None, _previous):
        if current is None:
            return
        key = str(current.data(Qt.ItemDataRole.UserRole) or "")
        self._render_key(key)

    def _render_key(self, topic_key: str):
        sec = _SECTIONS_BY_KEY.get(topic_key)
        if sec is None:
            return
        self._active_key = topic_key
        self._content_view.setHtml(_render_section_html(sec))
        self._content_view.verticalScrollBar().setValue(0)
