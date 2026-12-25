# -*- coding: utf-8 -*-
"""
Algora 2.0 — Bilingual Bangla + English NLU (Zero-LLM)
- Word-boundary matching for ALL single ASCII alphanumeric tokens (prevents 'back' in 'feedback', 'play' in 'display', 'lock' in 'clock')
- No duplicate keys
- Safety-first power intents (bare 'বন্ধ করো' never triggers shutdown)
- Greeting false-positive guard ('Hello, what can you do?' -> capabilities)
- Optional rapidfuzz fallback (>= 86) for minor STT typos
- 75+ intents with clean prefix/infix/suffix target extraction
"""

import re
from rapidfuzz import fuzz

INTENT_MAP: dict[str, list[str]] = {
    # ── Screen / Vision / OCR ─────────────────────────────────────
    "screen_click": [
        "এই video চালাও", "এই video টা চালাও", "এই টা চালাও",
        "video চালাও", "এটা click করো", "এখানে click করো",
        "screen এ click করো", "এটা select করো", "এই টা খোলো",
        "এই টা দেখাও", "click on", "এটায় click", "ওটায় click",
    ],
    "screen_read": [
        "screen এ কী আছে", "screen পড়ো", "কী দেখাচ্ছে",
        "screen এ কী লেখা", "read screen", "what is on screen",
        "স্ক্রিন পড়ো", "স্ক্রিনে কী লেখা", "স্ক্রিনে কি লেখা",
    ],
    "screen_analyze": [
        "screen দেখো", "এখন কী দেখছো", "screen analyze করো",
        "screen এ কী হচ্ছে", "কী open আছে", "এখন কী চলছে",
        "screen টা দেখো", "দেখো screen এ কী আছে",
        "আমার screen দেখো", "analyze screen", "what's on my screen",
        "আমার স্ক্রিন দেখো", "স্ক্রিন দেখো", "স্ক্রিনটা দেখো", "স্ক্রিন টা দেখো",
        "স্ক্রিন দেখে হেল্প", "স্ক্রিন দেখে বলো", "স্ক্রিনে কী আছে", "স্ক্রিনে কি আছে",
        "স্ক্রিনে কী হচ্ছে", "স্ক্রিনে কি হচ্ছে", "স্ক্রিনে কী এরর", "স্ক্রিনে কি এরর",
        "এই এররটা কী", "এই এররটা কি", "এই এররটা ঠিক করো",
        "এই কোডে কী সমস্যা", "এই কোডে বাগ", "স্ক্রিনের লেখাটা বুঝিয়ে",
        "স্ক্রিন অ্যানালাইজ", "look at my screen", "help me with this screen",
        "what error is on my screen", "fix this error on screen",
        "explain my screen", "explain what's on screen", "see my screen",
        "check my screen", "amar screen dekho", "screen e ki error",
        "screen dekhe help koro", "ei error ta ki",
    ],
    "list_videos": [
        "কী কী video আছে", "video গুলো বলো", "video list করো",
        "কোন কোন video", "video গুলোর নাম বলো",
        "youtube এ কী কী আছে", "কী video দেখাচ্ছে", "list videos",
    ],

    # ── Capabilities / Help / Creator & Official Identity (Zero-LLM) ─
    "creator_info": [
        "who created you", "who made you", "who developed you", "who built you",
        "who is your creator", "who is your developer", "who is your maker",
        "who is your author", "who designed you", "your creator", "your developer",
        "your maker", "who created algora", "who made algora", "who developed algora",
        "who built algora", "তোমাকে কে বানিয়েছে", "তোমাকে কে তৈরি করেছে",
        "তোমাকে কে বানাইছে", "তোমাকে কে ডেভেলপ করেছে", "তোমার ক্রিয়েটর কে",
        "তোমার ডেভেলপার কে", "তোমার নির্মাতা কে", "তোমার স্রষ্টা কে",
        "আলগোরা কে বানিয়েছে", "আলগোরা কে তৈরি করেছে", "কে বানিয়েছে তোমাকে",
        "কে তৈরি করেছে তোমাকে", "ক্রিয়েটর কে", "ডেভেলপার কে",
        "নির্মাতা কে", "স্রষ্টা কে", "তোমার ক্রিয়েটর", "tomake ke baniyeche", "tomake ke banaisey",
        "tomake ke toiri koreche", "tomake ke develop koreche", "tomar creator ke",
        "tomar developer ke", "tomar maker ke", "creator ke", "developer ke",
        "algora ke baniyeche", "algora ke toiri koreche", "ke baniyeche tomake",
    ],
    "bot_identity": [
        "what is your full form", "your full form", "full form of algora",
        "meaning of algora", "meaning of your name", "what does algora stand for",
        "what does algora mean", "what is algora full form", "what is your name and meaning",
        "আলগোরার পূর্ণরূপ", "আলগোরা পূর্ণরূপ", "আলগোরা মানে কী", "আলগোরা মানে কি",
        "আলগোরার ফুল ফর্ম", "তোমার নামের অর্থ", "তোমার নামের মানে", "তোমার পূর্ণরূপ",
        "ফুল ফর্ম", "তোমার ফুল ফর্ম", "ফুল ফর্ম কি", "ফুল ফর্ম কী",
        "ফুল ফর্ম এর মিনিং", "নামের মিনিং",
        "algora er full form", "algora full form", "algora mane ki",
        "tomar name er meaning", "tomar namer ortho", "tomar namer mane",
        "tomar full form", "full form er meaning", "full form ki",
    ],
    "capabilities": [
        "what can you do", "what do you do", "tell me about yourself",
        "tell me about your self", "who are you", "introduce yourself",
        "what are your features", "তুমি কে", "তুমি কী কী করতে পারো",
        "কী কী করতে পারো", "তোমার সম্পর্কে বলো", "কীভাবে ব্যবহার করব",
        "tumi ke", "tumi ki ki korte paro", "ki ki korte paro",
        "tomar somporke bolo", "tomar porichoy",
        "help me", "command list", "commands দেখাও", "কমান্ড দেখাও",
    ],

    # ── Weather & System Telemetry (Zero-LLM) ─────────────────────
    "weather": [
        "weather", "আবহাওয়া", "আজকের আবহাওয়া", "বৃষ্টি হবে",
        "তাপমাত্রা কত", "temperature", "weather report", "weather today",
        "আবহাওয়ার খবর",
    ],
    "system_status": [
        "system status", "pc status", "cpu usage", "ram usage",
        "cpu কত", "ram কত", "মেমোরি কত", "কম্পিউটারের অবস্থা",
        "সিস্টেম স্ট্যাটাস", "system info", "hardware status",
    ],
    "system_diagnostics": [
        "self check", "algora self check", "system diagnostics",
        "engine diagnostics", "engine status", "uia check",
        "অ্যালগোরা চেক", "সেলফ চেক", "সিস্টেম চেক", "ইঞ্জিন স্ট্যাটাস",
    ],
    "battery_status": [
        "battery", "ব্যাটারি", "ব্যাটারি কত", "চার্জ কত",
        "battery percentage", "battery status", "charge কত",
    ],
    "ip_info": [
        "my ip", "ip address", "ip কত", "আইপি অ্যাড্রেস", "আইপি কত",
    ],

    # ── Timers, Reminders, Notes, Todos (Zero-LLM) ────────────────
    "cancel_timers": [
        "cancel timer", "cancel timers", "stop timer", "টাইমার বন্ধ",
        "টাইমার বাতিল", "timer cancel", "timer বন্ধ",
    ],
    "list_timers": [
        "list timers", "active timers", "কয়টা timer", "টাইমার দেখাও",
        "check timer", "timer status",
    ],
    "set_timer": [
        "set timer", "set a timer", "timer দাও", "timer সেট",
        "টাইমার দাও", "টাইমার সেট", "মনে করিয়ে দিও", "মনে করিয়ে দাও",
        "remind me", "মিনিটের timer", "সেকেন্ডের timer", "মিনিট পর", "সেকেন্ড পর",
    ],
    "clear_notes": [
        "clear notes", "delete notes", "delete all notes", "সব নোট মুছো", "নোট ক্লিয়ার",
    ],
    "list_notes": [
        "list notes", "show notes", "my notes", "নোট দেখাও", "আমার নোট",
        "সব নোট", "note গুলো দেখাও",
    ],
    "add_note": [
        "add note", "take a note", "note down", "নোট করো", "নোট রাখো",
        "নোট লেখো", "একটা নোট", "note রাখো",
    ],
    "list_todos": [
        "list todo", "list todos", "show todo", "show todos", "my todo",
        "কাজের তালিকা", "todo দেখাও", "todo list", "টাস্ক লিস্ট",
        "my todos", "list task", "list tasks", "show task", "show tasks",
        "my task", "my tasks", "today's tasks", "todays tasks", "today tasks",
        "what tasks", "pending tasks", "show schedule", "my schedule",
        "today's schedule", "todays schedule", "list schedule",
        "টাস্ক তালিকা", "টাস্ক দেখাও", "টাস্কগুলো দেখাও", "টাস্ক গুলো দেখাও",
        "সব টাস্ক", "আমার টাস্ক", "আজকের টাস্ক", "কি কি টাস্ক", "কী কী টাস্ক",
        "কোন কোন টাস্ক", "আজকে কি কি কাজ", "আজকে কী কী কাজ", "আজকের কাজ",
        "আজকের কাজ কি কি", "আজকের কাজ কী কী", "কি কি কাজ আছে", "কী কী কাজ আছে",
        "কোন কোন কাজ আছে", "কোন কাজ আছে", "আমার কি কাজ আছে", "আমার কী কাজ আছে",
        "আমার কাজগুলো", "সব কাজ দেখাও", "কাজগুলো দেখাও", "কাজ গুলো দেখাও",
        "শিডিউল দেখাও", "সিডিউল দেখাও", "আমার শিডিউল", "আমার সিডিউল",
        "আজকের শিডিউল", "আজকের সিডিউল", "কি কি শিডিউল", "কী কী শিডিউল",
        "কি কি সিডিউল", "কী কী সিডিউল", "ajke ki ki kaj", "amar task dekhao",
        "task dekhao", "task list", "schedule dekhao",
        "বাকি টাস্ক", "কয়টা টাস্ক আছে", "কোন কোন কাজ বাকি", "কোন কোন টাস্ক বাকি",
        "আজকে কি কি টাস্ক", "আজকে কী কী টাস্ক",
    ],
    "delete_todo": [
        "delete todo", "delete task", "remove task", "remove todo", "remove this task",
        "টাস্ক মুছো", "টাস্ক ডিলিট", "টাস্কটা মুছো", "কাজটা মুছো",
        "কাজটি মুছো", "task delete", "task mucho", "task remove",
        "টাস্ক রিমুভ", "টাস্কটা রিমুভ", "টাস্ক টা রিমুভ", "টাস্ক বাদ দাও",
    ],
    "complete_todo": [
        "complete todo", "finish todo", "done todo", "todo শেষ", "কাজ শেষ হয়েছে",
        "complete task", "finish task", "done task", "mark task done", "mark done",
        "টাস্ক শেষ করো", "টাস্ক শেষ", "টাস্ক কমপ্লিট করো", "টাস্ক কমপ্লিট",
        "টাস্ক ডান", "টাস্ক done", "কাজটা শেষ", "কাজটি শেষ",
        "শিডিউল শেষ", "সিডিউল শেষ", "task complete", "task done", "task shesh",
    ],
    "add_todo": [
        "add todo", "add to do", "add task", "todo যোগ", "todo তে রাখো",
        "কাজ যোগ করো",
        "add a task", "make task", "make a task", "create task", "create a task",
        "new task", "set task", "set a task", "task make",
        "add schedule", "add a schedule", "make schedule", "make a schedule",
        "create schedule", "create a schedule", "set schedule", "set a schedule",
        "schedule make",
        "নতুন কাজ যোগ", "টাস্ক মেক", "টাস্ক বানাও", "টাস্ক তৈরি",
        "টাস্ক যোগ", "টাস্ক অ্যাড", "টাস্ক এড", "টাস্ক সেট",
        "টাস্ক রাখো", "টাস্ক লেখো", "নতুন টাস্ক",
        "একটা টাস্ক মেক", "একটা টাস্ক বানাও", "একটা টাস্ক তৈরি",
        "একটা টাস্ক যোগ", "একটা টাস্ক দাও", "একটা টাস্ক করো", "একটা টাস্ক রাখো",
        "শিডিউল বানাও", "সিডিউল বানাও", "শিডিউল মেক", "সিডিউল মেক",
        "শিডিউল তৈরি", "সিডিউল তৈরি", "শিডিউল যোগ", "সিডিউল যোগ",
        "শিডিউল সেট", "সিডিউল সেট", "শিডিউল রাখো", "সিডিউল রাখো",
        "একটা শিডিউল দাও", "একটা সিডিউল দাও", "একটা শিডিউল করো", "একটা সিডিউল করো",
        "নতুন শিডিউল", "নতুন সিডিউল",
        "task banao", "task make koro", "task add koro",
        "schedule banao", "schedule make koro", "schedule add koro",
    ],

    # ── Browser / Websites ────────────────────────────────────────
    "open_my_website": [
        "আমার website", "আমার সাইট", "my website", "portfolio খোলো",
        "portfolio দেখাও", "আমার portfolio", "my portfolio", "পোর্টফোলিও খোলো", "পোর্টফোলিও দেখাও",
        "ওয়েবসাইট দেখাও", "আমার ওয়েবসাইট",
        "amar website", "amar site", "amar portfolio", "open my website", "my site",
    ],
    "open_github": [
        "github", "গিটহাব", "আমার github", "my github", "গিট হাব",
        "amar github", "my github link", "open github", "গিটহাব লিংক", "গিটহাবে ঢুকো",
    ],
    "open_incognito": [
        "incognito", "incognito mode", "private window", "প্রাইভেট উইন্ডো",
    ],
    "goto_url": [
        ".com", ".dev", ".org", ".io", ".net", ".edu", ".bd", "https://", "http://",
        "url এ যাও",
    ],
    "open_facebook": ["ফেসবুক", "facebook", "fb"],
    "open_youtube": ["ইউটিউব", "youtube"],
    "open_whatsapp": ["হোয়াটসঅ্যাপ", "whatsapp"],
    "open_google": ["গুগল", "google"],
    "open_chrome": ["ক্রোম", "chrome", "ব্রাউজার", "browser"],
    "open_instagram": ["ইনস্টাগ্রাম", "instagram"],
    "open_gmail": ["জিমেইল", "gmail"],
    "open_twitter": ["twitter", "টুইটার"],
    "open_linkedin": ["linkedin", "লিঙ্কডইন"],
    "open_reddit": ["reddit", "রেডিট"],
    "open_chatgpt": ["chatgpt", "চ্যাটজিপিটি"],
    "open_netflix": ["netflix", "নেটফ্লিক্স"],

    # ── Desktop Apps ──────────────────────────────────────────────
    "open_vscode": ["vscode", "ভিএস কোড", "vs code", "কোড এডিটর"],
    "open_notepad": ["নোটপ্যাড", "notepad"],
    "open_calculator": ["ক্যালকুলেটর", "calculator"],
    "open_camera": ["ক্যামেরা", "camera"],
    "open_file_explorer": ["ফাইল এক্সপ্লোরার", "file explorer", "my computer", "this pc"],
    "open_settings": ["সেটিংস", "settings", "windows settings"],
    "open_task_manager": ["টাস্ক ম্যানেজার", "task manager"],
    "open_cmd": ["cmd", "command prompt", "কমান্ড প্রম্পট"],
    "open_powershell": ["powershell", "পাওয়ারশেল"],
    "open_spotify": ["স্পটিফাই", "spotify"],
    "open_discord": ["discord", "ডিসকর্ড"],
    "open_telegram": ["telegram", "টেলিগ্রাম"],
    "open_word": ["microsoft word", "ms word", "word খোলো", "ওয়ার্ড খোলো"],
    "open_excel": ["microsoft excel", "ms excel", "excel", "এক্সেল"],
    "open_powerpoint": ["powerpoint", "পাওয়ারপয়েন্ট"],
    "open_paint": ["mspaint", "paint খোলো", "পেইন্ট খোলো", "open paint"],
    "open_snipping_tool": ["snipping tool", "স্লিপিং টুল", "স্ন্যাপিং টুল"],
    "open_control_panel": ["control panel", "কন্ট্রোল প্যানেল"],
    "open_vlc": ["vlc", "ভিএলসি"],

    # ── Folders ───────────────────────────────────────────────────
    "open_folder": [
        "downloads folder", "download folder", "ডাউনলোড ফোল্ডার", "ডাউনলোড ফোল্ডারে", "open downloads", "downloads খোলো",
        "documents folder", "document folder", "ডকুমেন্টস ফোল্ডার", "open documents", "documents খোলো",
        "pictures folder", "picture folder", "পিকচার্স ফোল্ডার", "open pictures", "screenshots folder",
        "desktop folder", "ডেস্কটপ ফোল্ডার", "music folder", "videos folder",
    ],

    # ── Content Search & Play ─────────────────────────────────────
    "play_playlist_youtube": [
        "youtube playlist", "ইউটিউব প্লেলিস্ট", "প্লেলিস্ট চালাও", "প্লেলিস্ট অন করো",
        "play playlist", "playlist on youtube", "playlist on kore", "playlist chalao",
        "প্লেলিস্ট চালিয়ে",
    ],
    "play_on_youtube": [
        "ইউটিউবে চালাও", "youtube তে চালাও", "youtube এ চালাও",
        "ইউটিউবে দেখাও", "youtube এ দেখাও", "youtube play",
        "play on youtube", "ইউটিউবে গান চালাও", "এই গানটা চালাও",
        "এই ভিডিওটা চালাও",
    ],
    "search_facebook": [
        "ফেসবুকে খোঁজো", "facebook এ খোঁজো", "fb তে সার্চ",
        "ফেসবুকে দেখাও", "facebook এ দেখাও", "ফেসবুকে সার্চ",
        "search facebook", "search on facebook",
    ],
    "search_google": [
        "গুগলে সার্চ", "গুগলে খোঁজো", "search on google",
        "google search", "গুগল করো", "google এ সার্চ",
    ],
    "search_youtube": [
        "ইউটিউবে সার্চ", "ইউটিউবে খোঁজো", "youtube এ খোঁজো",
        "youtube search", "search youtube", "search on youtube",
    ],
    "search_wikipedia": [
        "wikipedia", "উইকিপিডিয়া", "উইকিপিডিয়ায় খোঁজো",
    ],
    "search_maps": [
        "google maps", "গুগল ম্যাপ", "ম্যাপে দেখাও", "map এ দেখাও", "directions to",
    ],
    "search_github": [
        "github এ খুঁজো", "search github", "গিটহাবে সার্চ",
    ],
    "translate_text": [
        "translate করো", "অনুবাদ করো", "বাংলায় অনুবাদ", "ইংরেজিতে অনুবাদ",
        "translate to bangla", "translate to english", "translate ",
    ],
    "search_web": [
        "সার্চ করো", "খোঁজো", "খুঁজে দাও", "search",
    ],

    # ── Scroll ────────────────────────────────────────────────────
    "scroll_stop": [
        "scroll বন্ধ", "scroll বন্ধ করো", "স্ক্রল বন্ধ", "স্ক্রল বন্ধ করো",
        "স্ক্রল থামাও", "scroll থামাও", "scroll থামো", "stop scroll",
        "stop scrolling", "বন্ধ করো স্ক্রল", "stop auto scroll",
        "stop scrolling now", "scrolling stop", "scroll stop",
        "scrolling বন্ধ", "স্ক্রলিং বন্ধ", "স্ক্রলিং থামাও",
        "স্ক্রল অফ", "scroll off", "pause scroll", "pause scrolling",
        "থামো স্ক্রল", "থামাও স্ক্রল",
    ],
    "scroll_up_cont": [
        "স্ক্রল করতে থাকো উপরে", "উপরে স্ক্রল করতে থাকো",
        "ধীরে ধীরে উপরে", "আস্তে আস্তে উপরে যাও", "keep scrolling up",
        "slowly scroll up", "scroll up slowly", "slow scroll up",
        "auto scroll up", "continuous scroll up", "scroll up করতে থাকো",
        "স্ক্রল আপ করতে থাকো", "ধীরে ধীরে উপরে স্ক্রল",
        "আস্তে আস্তে উপরে স্ক্রল", "স্লোলি স্ক্রল আপ",
        "slowly scroll up karo", "slowly scroll up করো",
    ],
    "scroll_down_cont": [
        "স্ক্রল করতে থাকো", "নিচে স্ক্রল করতে থাকো",
        "ধীরে ধীরে নিচে", "আস্তে আস্তে নিচে যাও", "scroll করতে থাকো",
        "keep scrolling", "auto scroll", "slowly scroll down",
        "scroll down slowly", "slow scroll down", "auto scroll down",
        "continuous scroll down", "keep scrolling down",
        "scroll down করতে থাকো", "স্ক্রল ডাউন করতে থাকো",
        "ধীরে ধীরে নিচে স্ক্রল", "আস্তে আস্তে নিচে স্ক্রল",
        "স্লোলি স্ক্রল ডাউন", "slowly scroll down karo", "slowly scroll down করো",
    ],
    "scroll_top": ["একদম উপরে", "top এ যাও", "scroll to top", "scroll top"],
    "scroll_bottom": ["একদম নিচে", "bottom এ যাও", "scroll to bottom", "scroll bottom"],
    "scroll_up": ["উপরে স্ক্রল", "উপরে যাও", "scroll up", "উপরে স্ক্রল করো", "স্ক্রল আপ করো", "স্ক্রল আপ", "scroll up koro", "উপরে উঠো"],
    "scroll_down": ["নিচে স্ক্রল", "নিচে যাও", "scroll down", "নিচে স্ক্রল করো", "স্ক্রল ডাউন করো", "স্ক্রল ডাউন", "scroll down koro", "নিচে নামো"],

    # ── YouTube Controls ──────────────────────────────────────────
    "yt_speed_up": ["speed বাড়াও", "একটু speed বাড়াও", "দ্রুত করো", "fast করো", "speed up", "গতি বাড়াও"],
    "yt_speed_down": ["speed কমাও", "একটু slow করো", "আস্তে করো", "slow down", "গতি কমাও"],
    "yt_speed_normal": ["normal speed", "স্বাভাবিক speed", "speed ঠিক করো"],
    "yt_forward": ["এগিয়ে যাও", "forward", "সামনে এগিয়ে", "skip করো", "১০ সেকেন্ড সামনে"],
    "yt_backward": ["পিছিয়ে যাও", "backward", "পিছিয়ে দাও", "rewind", "১০ সেকেন্ড পিছনে"],
    "yt_next": ["পরের ভিডিও", "next video"],
    "yt_prev": ["আগের ভিডিও", "previous video"],
    "yt_fullscreen": ["fullscreen করো", "বড় করো দেখাও", "full screen"],
    "yt_mute": ["মিউট করো", "mute video", "চুপ করো"],
    "yt_play_pause": ["pause করো", "play করো", "ভিডিও থামাও", "ভিডিও চালাও"],

    # ── Keyboard & Edit / Clipboard Utilities ─────────────────────
    "clipboard_read": ["read clipboard", "ক্লিপবোর্ডে কী আছে", "clipboard দেখাও", "clipboard পড়ো"],
    "clipboard_clear": ["clear clipboard", "clipboard খালি করো", "ক্লিপবোর্ড মুছো"],
    "clipboard_history": ["clipboard history", "ক্লিপবোর্ড হিস্ট্রি", "কপি হিস্ট্রি", "show clipboard history"],
    "type_text": ["টাইপ করো", "লিখো", "type করো", "type"],
    "press_enter": ["এন্টার দাও", "এন্টার চাপো", "press enter"],
    "press_backspace": ["backspace", "মুছো", "delete করো"],
    "copy": ["কপি করো", "copy"],
    "cut": ["কাট করো", "cut that", "cut this"],
    "paste": ["পেস্ট করো", "paste"],
    "select_all": ["সব সিলেক্ট", "select all"],
    "undo": ["আনডু", "undo"],
    "redo": ["রিডু", "redo"],
    "save_file": ["save file", "save this file", "ফাইল সেভ করো", "সেভ করো ফাইল"],
    "print_page": ["print page", "print this", "প্রিন্ট করো"],
    "find_in_page": ["find in page", "পেজে খুঁজো", "ফাইন্ড করো", "ctrl f করো"],

    # ── Calculate & Unit Convert ──────────────────────────────────
    "calculate": [
        "calculate করো", "হিসাব করো", "calculate", "কত হয়",
        "যোগ করো", "বিয়োগ করো", "গুণ করো", "ভাগ করো",
        "কত হবে", "বলো কত", "math করো", "convert ", "percent of", "শতাংশ",
    ],

    # ── Tab & Window Controls ─────────────────────────────────────
    "reopen_tab": ["reopen tab", "আগের ট্যাব ফেরাও", "বন্ধ ট্যাব খোলো", "ctrl shift t"],
    "new_tab": ["নতুন ট্যাব", "new tab"],
    "close_tab": [
        "ট্যাব বন্ধ", "close tab", "current tab বন্ধ", "close this tab", "close current tab",
        "ট্যাবটা ক্লোজ", "ট্যাব ক্লোজ", "ট্যাবটা বন্ধ", "tab close", "tab bondho", "tab ta close",
    ],
    "next_tab": ["পরের ট্যাব", "next tab"],
    "prev_tab": ["আগের ট্যাব", "previous tab"],
    "refresh": ["রিফ্রেশ", "refresh", "reload"],
    "go_back": ["পিছনে যাও", "go back", "back"],
    "go_forward": ["সামনে যাও", "go forward"],
    "fullscreen": ["ফুলস্ক্রিন", "fullscreen"],
    "zoom_in": ["জুম ইন", "zoom in", "বড় করো"],
    "zoom_out": ["জুম আউট", "zoom out", "ছোট করো"],
    "zoom_reset": ["reset zoom", "zoom reset", "জুম রিসেট", "স্বাভাবিক জুম"],
    "browser_history": ["browser history", "chrome history", "ব্রাউজার হিস্ট্রি"],
    "browser_downloads": ["browser downloads", "chrome downloads", "ব্রাউজার ডাউনলোড"],
    "bookmark_page": ["bookmark this", "bookmark page", "বুকমার্ক করো", "পেজ বুকমার্ক"],
    "show_desktop": ["show desktop", "ডেস্কটপ দেখাও", "সব minimize করো"],
    "switch_window": ["switch window", "অন্য window", "alt tab", "উইন্ডো বদলাও"],
    "snap_window_left": ["snap left", "snap window left", "বামে রাখো উইন্ডো", "উইন্ডো বামে", "বাম পাশে সরাও"],
    "snap_window_right": ["snap right", "snap window right", "ডানে রাখো উইন্ডো", "উইন্ডো ডানে", "ডান পাশে সরাও"],
    "new_virtual_desktop": ["new desktop", "new virtual desktop", "নতুন ডেস্কটপ", "নতুন ভার্চুয়াল ডেস্কটপ"],
    "close_virtual_desktop": ["close virtual desktop", "ভার্চুয়াল ডেস্কটপ বন্ধ"],
    "switch_desktop_next": ["next desktop", "পরের ডেস্কটপ"],
    "switch_desktop_prev": ["previous desktop", "prev desktop", "আগের ডেস্কটপ"],
    "focus_window": ["switch to window", "focus window", "ফোকাস করো উইন্ডো"],
    "minimize_window": ["minimize window", "window minimize", "মিনিমাইজ করো", "মিনিমাইজ করে", "minimize kore", "minimize koro", "মিনিমাইজ"],
    "maximize_window": ["maximize window", "window maximize", "ম্যাক্সিমাইজ করো", "ম্যাক্সিমাইজ করে", "maximize kore", "maximize koro", "ম্যাক্সিমাইজ"],
    "close_window": [
        "close active window", "active window বন্ধ", "এই window বন্ধ", "ক্লোজ করো",
        "close this window", "close window", "উইন্ডো ক্লোজ", "উইন্ডো বন্ধ", "উইন্ডোটা বন্ধ", "window close", "window bondho",
    ],

    # ── Volume, Media & Brightness ────────────────────────────────
    "volume_up": [
        "ভলিউম বাড়াও", "ভলিউম বাড়িয়ে দাও", "ভলিউমটা বাড়াও", "volume up",
        "আওয়াজ বাড়াও", "আওয়াজ বাড়িয়ে দাও", "sound বাড়াও", "সাউন্ড বাড়াও",
        "সাউন্ডটা বাড়াও", "সাউন্ড বাড়িয়ে দাও", "স্পিকার বাড়াও",
        "higher the volume", "increase volume", "raise the volume", "turn up volume", "sound up",
    ],
    "volume_down": [
        "ভলিউম কমাও", "ভলিউম কমিয়ে দাও", "ভলিউমটা কমাও", "ভলিউমটা কমিয়ে দাও", "volume down",
        "আওয়াজ কমাও", "আওয়াজ কমিয়ে দাও", "sound কমাও", "সাউন্ড কমাও",
        "সাউন্ডটা কমাও", "সাউন্ড কমিয়ে দাও", "স্পিকার কমাও", "স্পিকার কমিয়ে দাও",
        "lower the volume", "decrease volume", "turn down volume", "low the volume", "sound down",
    ],
    "volume_set": ["set volume", "volume to", "ভলিউম সেট", "ভলিউম ফুল", "max volume"],
    "mute": ["মিউট", "mute"],
    "media_next": ["next song", "next track", "পরের গান"],
    "media_prev": ["previous song", "prev track", "আগের গান"],
    "play_pause": ["play pause", "play/pause", "pause video", "pause music", "resume video", "resume music", "pause", "পজ করো", "প্লে পজ"],
    "brightness_up": ["brightness up", "ব্রাইটনেস বাড়াও", "আলো বাড়াও", "brightness বাড়াও"],
    "brightness_down": ["brightness down", "ব্রাইটনেস কমাও", "আলো কমাও", "brightness কমাও"],
    "brightness_set": ["set brightness", "brightness to", "ব্রাইটনেস সেট", "ব্রাইটনেস ফুল", "max brightness"],

    # ── Screenshot / Files / GPU / Diagnostics / Settings ─────────
    "screenshot": ["স্ক্রিনশট", "screenshot", "স্ক্রিন ধরো"],
    "organize_desktop": ["ডেস্কটপ গুছাও", "organize desktop", "ডেস্কটপ অর্গানাইজ"],
    "restore_desktop": ["ডেস্কটপ আগের মত", "restore desktop"],
    "organize_downloads": ["organize downloads", "ডাউনলোড গুছাও", "ডাউনলোড অর্গানাইজ"],
    "restore_downloads": ["restore downloads", "ডাউনলোড আগের মত", "ডাউনলোড আগের মতো"],
    "find_file": ["find file", "search file", "locate file", "ফাইল খুঁজো", "ফাইল খোঁজো", "ফাইল খুঁজে দাও"],
    "open_latest_download": ["open latest download", "latest download", "সবশেষ ডাউনলোড খোলো", "নতুন ডাউনলোড খোলো"],
    "recent_downloads": ["recent downloads", "সাম্প্রতিক ডাউনলোড", "ডাউনলোড লিস্ট", "কী কী ডাউনলোড"],
    "create_folder": ["create folder", "make folder", "new folder", "নতুন ফোল্ডার বানাও", "ফোল্ডার বানাও", "ফোল্ডার তৈরি করো"],
    "delete_note": ["delete note", "remove note", "নোট মুছো", "নোট ডিলিট করো", "শেষ নোট মুছো"],
    "clear_completed_todos": ["clear completed tasks", "clear done tasks", "remove completed tasks", "শেষ হওয়া টাস্ক মুছো", "কমপ্লিট টাস্ক মুছো"],
    "disk_space": ["disk space", "storage space", "free space", "hard disk", "ডিস্ক স্পেস", "স্টোরেজ কত", "ড্রাইভ কত খালি", "জায়গা কত আছে"],
    "running_apps": ["running apps", "active apps", "top processes", "ram eating apps", "কী কী অ্যাপ চলছে", "কোন অ্যাপ বেশি র‍্যাম খাচ্ছে"],
    "system_uptime": ["uptime", "pc uptime", "পিসি কতক্ষণ চালু", "কতক্ষণ ধরে পিসি চলছে"],
    "pc_specs": ["pc specs", "system specs", "hardware specs", "কম্পিউটার কনফিগারেশন", "পিসির স্পেকস", "আমার পিসির কনফিগ"],
    "wifi_info": ["wifi status", "wifi info", "which wifi", "কোন ওয়াইফাই", "ওয়াইফাই সিগন্যাল", "wifi কানেকশন"],
    "check_internet": ["check internet", "internet status", "am i online", "ping check", "ইন্টারনেট আছে", "নেট আছে কি", "ইন্টারনেট স্পিড টেস্ট"],
    "public_ip": ["public ip", "external ip", "পাবলিক আইপি"],
    "open_wifi_settings": ["wifi settings", "ওয়াইফাই সেটিংস"],
    "open_bluetooth_settings": ["bluetooth settings", "bluetooth", "ব্লুটুথ", "ব্লুটুথ সেটিংস"],
    "open_sound_settings": ["sound settings", "audio settings", "সাউন্ড সেটিংস"],
    "open_display_settings": ["display settings", "ডিসপ্লে সেটিংস"],
    "open_night_light": ["night light", "eye care mode", "নাইট লাইট"],
    "set_dark_mode": ["windows dark mode", "dark mode", "ডার্ক মোড চালু", "ডার্ক থিম"],
    "set_light_mode": ["windows light mode", "light mode", "লাইট মোড চালু", "লাইট থিম"],
    "open_recycle_bin": ["open recycle bin", "recycle bin", "রিসাইকেল বিন খোলো", "রিসাইকেল বিন"],
    "empty_recycle_bin": ["empty recycle bin", "clear recycle bin", "রিসাইকেল বিন খালি করো"],
    "free_gpu": [
        "free gpu", "free vram", "unload model", "unload gpu", "clear vram",
        "clear gpu", "gpu clear", "gpu memory clear", "memory clear", "memory clear karo", "memory clear koro",
        "vram clear", "vram free", "gpu ফ্রি করো", "জিপিইউ ফ্রি করো", "জিপিইউ ফ্রি", "জিপিইউ ক্লিয়ার", "ফ্রি জিপিইউ",
        "মডেল আনলোড করো", "ভির‍্যাম ফ্রি করো", "gpu খালি করো",
    ],

    # ── System Power (SAFE — bare 'বন্ধ করো' removed!) ────────────
    "cancel_shutdown": ["cancel shutdown", "abort shutdown", "cancel restart", "শাটডাউন বাতিল", "বন্ধ বাতিল করো"],
    "scheduled_shutdown": ["shutdown in", "shutdown after", "restart in", "restart after", "মিনিট পর বন্ধ", "মিনিট পর শাটডাউন"],
    "shutdown": ["shutdown", "shut down", "কম্পিউটার বন্ধ", "পিসি বন্ধ", "pc বন্ধ", "ল্যাপটপ বন্ধ"],
    "restart": ["restart pc", "restart computer", "কম্পিউটার রিস্টার্ট", "পিসি রিস্টার্ট", "রিস্টার্ট করো"],
    "sleep": ["sleep pc", "computer sleep", "কম্পিউটার ঘুমাও", "স্লিপ মোড"],
    "lock": ["lock screen", "lock pc", "কম্পিউটার লক", "লক করো", "lock"],

    # ── Daily Utilities, Currency, World Time, Date, Dict, BMI ──
    "set_alarm": ["set alarm", "set an alarm", "wake me up at", "অ্যালার্ম দাও", "অ্যালার্ম সেট", "এলার্ম দাও", "alarm দাও"],
    "stopwatch_start": ["start stopwatch", "stopwatch start", "স্টপওয়াচ শুরু", "স্টপওয়াচ চালু"],
    "stopwatch_lap": ["stopwatch lap", "take lap", "record lap", "ল্যাপ নাও", "ল্যাপ করো", "ল্যাপ দাও"],
    "stopwatch_status": ["stopwatch status", "stopwatch time", "স্টপওয়াচ কত হলো", "স্টপওয়াচ দেখাও"],
    "stopwatch_stop": ["stop stopwatch", "stopwatch stop", "স্টপওয়াচ থামাও", "স্টপওয়াচ বন্ধ"],
    "currency_convert": ["currency convert", "exchange rate", "dollar rate", "euro rate", "pound rate", "ডলার রেট", "টাকার রেট", "কারেন্সি কনভার্ট"],
    "world_time": ["world time", "world clock", "অন্য দেশের সময়", "ওয়ার্ল্ড ক্লক"],
    "date_calc": ["how many days until", "days left in", "calculate age", "আমার বয়স কত", "কত দিন বাকি", "দিন পর কী তারিখ", "দিন আগে কী তারিখ"],
    "define_word": ["define ", "definition of", "meaning of", "dictionary", "শব্দের অর্থ", "মানে কী", "অর্থ কী"],
    "bmi_calc": ["calculate bmi", "check bmi", "my bmi", "bmi কত", "বিএমআই"],
    "generate_password": ["generate password", "create password", "random password", "strong password", "পাসওয়ার্ড বানাও", "শক্তিশালী পাসওয়ার্ড"],
    "generate_uuid": ["generate uuid", "new uuid", "uuid বানাও"],
    "flip_coin": ["flip a coin", "toss a coin", "coin flip", "head or tail", "কয়েন টস", "টস করো"],
    "roll_dice": ["roll a dice", "roll dice", "throw dice", "ছক্কা চালাও", "লুডু চাল"],
    "random_number": ["random number", "pick a number", "র‍্যান্ডম সংখ্যা", "একটা সংখ্যা বলো"],
    "quote": ["motivational quote", "inspire me", "quote of the day", "give me a quote", "মোটিভেশন দাও", "অনুপ্রেরণার কথা", "একটা উক্তি"],
    "word_count": ["word count", "count words", "character count", "কয়টা শব্দ", "শব্দ গোনো", "ক্লিপবোর্ডের শব্দ"],
    "clipboard_transform": [
        "uppercase clipboard", "lowercase clipboard", "title case clipboard", "reverse clipboard",
        "base64 encode", "base64 decode", "বড় হাতের করো", "ছোট হাতের করো", "বেস৬৪ করো",
    ],

    # ── Extra Web Apps & Targeted Search / Email ──────────────────
    "open_youtube_music": ["youtube music", "ইউটিউব মিউজিক"],
    "open_claude": ["open claude", "claude ai", "ক্লড খোলো"],
    "open_gemini": ["open gemini", "google gemini", "জেমিনি খোলো"],
    "open_notion": ["open notion", "notion", "নোশন"],
    "open_canva": ["open canva", "canva", "ক্যানভা"],
    "open_drive": ["google drive", "open drive", "গুগল ড্রাইভ"],
    "open_docs": ["google docs", "open docs", "গুগল ডকস"],
    "open_calendar": ["google calendar", "open calendar", "ক্যালেন্ডার খোলো"],
    "open_meet": ["google meet", "open meet", "গুগল মিট"],
    "open_zoom": ["open zoom", "zoom খোলো"],
    "open_figma": ["open figma", "figma", "ফিগমা"],
    "open_stackoverflow": ["open stackoverflow", "stackoverflow", "স্ট্যাকওভারফ্লো"],
    "open_daraz": ["open daraz", "daraz", "দারাজ"],
    "open_amazon": ["open amazon", "amazon", "অ্যামাজন"],
    "search_stackoverflow": ["search stackoverflow", "stackoverflow এ খুঁজো", "স্ট্যাকওভারফ্লোতে খুঁজো"],
    "search_scholar": ["google scholar", "search scholar", "রিসার্চ পেপার খুঁজো", "স্কলারে খুঁজো"],
    "search_images": ["search images", "google images", "ছবি খুঁজো", "ইমেজ সার্চ"],
    "search_shopping": ["search daraz", "search amazon", "দারাজে খুঁজো", "দাম দেখো", "শপিং সার্চ"],
    "search_spotify": ["search spotify", "play on spotify", "স্পটিফাইতে খুঁজো", "স্পটিফাইতে চালাও"],
    "compose_email": ["send email", "compose email", "write email", "ইমেইল পাঠাও", "ইমেইল লেখো", "মেইল পাঠাও"],

    # ── Info (Time / Date) ────────────────────────────────────────
    "tell_time": [
        "কয়টা বাজে", "কটা বাজে", "কটা বেজেছে", "ঘড়িতে কত",
        "সময় কত", "সময় বলো", "টাইম বলো", "টাইম কত",
        "what time", "time বলো", "current time",
        "টাইম ইজ ইট", "what's the time", "হুইচ টাইম", "time now", "টাইম নাও",
    ],
    "tell_date": [
        "আজকে কত তারিখ", "তারিখ কত", "date কত",
        "what date", "what's the date", "today's date", "তারিখ বলো", "আজকের তারিখ",
    ],

    # ── News ──────────────────────────────────────────────────────
    "news_bangladesh": ["বাংলাদেশের খবর", "বাংলাদেশ নিউজ", "দেশের খবর", "আজকের খবর"],
    "news_tech": ["টেক নিউজ", "প্রযুক্তির খবর", "tech news"],
    "news_world": ["বিশ্বের খবর", "world news", "আন্তর্জাতিক খবর"],
    "news_sports": ["খেলার খবর", "sports news", "ক্রিকেট খবর"],
    "news_general": ["নিউজ দাও", "খবর দাও", "news বলো", "latest news", "আজকের নিউজ"],

    # ── Messaging ─────────────────────────────────────────────────
    "send_message": ["message দাও", "message পাঠাও", "send message", "মেসেজ দাও"],
    "take_message": ["message নাও", "take message"],

    # ── Memory & Self-Learning RAG ──────────────────────────────
    "remember": [
        "মনে রাখো", "মনে রেখো", "মনে রাখ", "remember", "remember this",
        "এটা মনে রাখো", "mone rakho", "mone rekho", "save this link", "সেভ করে রাখো",
    ],
    "flag_missed_command": [
        "flag last", "mark wrong", "wrong answer", "report missed",
        "ভুল বুঝেছো", "এটা ভুল হয়েছে", "ভুল কমান্ড", "তুমি ভুল বুঝেছো",
        "eta vul hoyeche", "vul bujhecho",
    ],
    "diagnostics_report": [
        "diagnostics report", "missed commands", "show diagnostics", "command diagnostics",
        "ভুল কমান্ড দেখাও", "ডায়াগনস্টিক দেখাও",
    ],
    "rl_feedback_good": [
        "ভালো হয়েছে", "ভালো হইছে", "দারুণ হয়েছে", "চমৎকার হয়েছে",
        "good job", "well done", "nice job", "great job",
        "valo hoyeche", "bhalo hoyeche", "correct answer",
    ],
    "rl_feedback_wrong": [
        "না এটা না", "ভুল হয়েছে", "ভুল হইছে", "ভুল করছো",
        "na eta na", "vul hoyeche", "vul hoiche", "wrong action", "that was wrong", "not that",
    ],
    "rl_status": [
        "brain status", "rl status", "brain level", "brain xp", "autonomy rate",
        "ব্রেইন স্ট্যাটাস", "ব্রেইন লেভেল", "ব্রেন স্ট্যাটাস", "ব্রেন লেভেল",
        "ব্রেইন কত লেভেল", "কত পয়েন্ট হলো", "রিওয়ার্ড কত",
    ],
    "rl_sleep_train": [
        "sleep train", "train brain", "train rl",
        "ব্রেইন ট্রেইন করো", "ব্রেন ট্রেন করো", "ব্রেন ট্রেইন করো", "স্লিপ ট্রেইন", "স্লিপ ট্রেন", "ব্রেইন রিট্রেইন করো",
    ],
    "rl_reset": [
        "reset rl brain", "reset brain rl", "ব্রেইন রিসেট করো", "ব্রেন রিসেট করো", "rl রিসেট করো",
    ],
    "forget": ["ভুলে যাও", "forget", "মেমরি মুছে ফেলো"],
    "recall": ["আমার সম্পর্কে কী জানো", "what do you know about me", "আমার profile", "memory দেখাও"],
    "what_learned": [
        "what have you learned about me", "what did you learn", "my personality profile",
        "show learned habits", "আমার সম্পর্কে কী শিখেছো", "কী কী শিখেছো", "আমার অভ্যাস দেখাও", "ki ki shikhecho",
    ],
    "list_docs": [
        "list indexed docs", "list my documents", "show rag docs", "knowledge docs",
        "কোন কোন ফাইল ইনডেক্স করা আছে", "ইনডেক্স করা ফাইল দেখাও",
    ],
    "export_dataset": [
        "export dataset", "export training dataset", "export jsonl", "generate colab notebook",
        "export colab notebook", "export finetune data", "export fine tune dataset",
        "ডাটাসেট এক্সপোর্ট করো", "dataset export koro", "training data export koro",
    ],
    "build_persona_model": [
        "build persona model", "create persona model", "update persona model",
        "build algora personal", "make my personal model", "create custom ollama model",
        "পার্সোনা মডেল বানাও", "persona model banao", "amar personal model banao",
    ],

    # ── Plugins & Voice / Stats ──────────────────────────────────
    "list_plugins": [
        "list plugins", "show plugins", "my plugins", "installed plugins",
        "প্লাগইন দেখাও", "প্লাগইন লিস্ট", "কোন কোন প্লাগইন আছে", "plugin list",
    ],
    "reload_plugins": [
        "reload plugins", "refresh plugins", "প্লাগইন রিলোড", "প্লাগইন রিফ্রেশ", "reload plugin",
    ],
    "change_voice": ["voice পরিবর্তন", "voice change", "অন্য voice", "voice বদলাও"],
    "set_gender_male": [
        "call me sir", "address me as sir", "i am male",
        "স্যার বলে ডাকো", "আমাকে স্যার বলো", "sir bole dako", "ami male",
    ],
    "set_gender_female": [
        "call me madam", "call me ma'am", "address me as madam", "i am female",
        "ম্যাডাম বলে ডাকো", "আমাকে ম্যাডাম বলো", "madam bole dako", "ami female",
    ],
    "list_voices": ["voice list", "কোন কোন voice", "voice গুলো দেখাও"],
    "show_stats": ["stats দাও", "stats দেখাও", "statistics", "stats"],
    "show_history": ["history দাও", "history দেখাও", "ইতিহাস দেখাও"],

    # ── Chitchat (no duplicate keys!) ─────────────────────────────
    "greeting": [
        "হ্যালো", "হাই", "hello", "hey", "hi", "salam", "সালাম",
        "আলগোরা", "algora", "শুভ সকাল", "শুভ দুপুর", "শুভ বিকাল", "শুভ রাত",
        "good morning", "good afternoon", "good evening", "good night",
    ],
    "how_are_you": [
        "কেমন আছো", "কেমন আছ", "তুমি কেমন আছো",
        "তোমার কী খবর", "কী খবর", "কি খবর", "কী অবস্থা", "কি অবস্থা",
        "how are you", "what's up", "how r u", "hru",
        "হাউ আর ইউ", "ki khobor", "kemon acho",
    ],
    "joke": [
        "জোকস বলো", "মজার কিছু বলো", "হাসাও", "joke বলো",
        "tell me a joke", "say a joke", "make me laugh",
        "একটা জোকস", "ফানি কিছু", "joke", "জোকস",
    ],
    "thanks": [
        "ধন্যবাদ", "thanks", "thank you", "শুকরিয়া",
        "thx", "ty", "thanku", "থ্যাঙ্ক ইউ", "thanks a lot",
        "ধইন্যবাদ", "many thanks", "থ্যাঙ্কস", "থ্যাংক ইউ",
    ],
    "goodbye": ["goodbye", "good bye", "bye", "বিদায়", "আবার দেখা হবে"],
}

_NON_GREETING_SIGNALS = (
    "what", "how", "who", "why", "where", "when", "can you", "could you",
    "about", "tell", "open", "close", "play", "search", "weather", "time",
    "খোলো", "করো", "দাও", "বলো", "দেখাও", "কী", "কি", "কেমন", "কয়টা",
)

# Never allow fuzzy matching on destructive power/delete intents
_NO_FUZZY_INTENTS = {
    "shutdown", "restart", "scheduled_shutdown", "sleep", "lock",
    "forget", "clear_notes", "empty_recycle_bin",
    "rl_feedback_good", "rl_feedback_wrong", "rl_status", "rl_sleep_train", "rl_teach", "rl_reset",
}

_SITE_PREFIXES = (
    "ইউটিউবে", "ইউটিউব এ", "youtube এ", "youtube তে", "youtube",
    "ফেসবুকে", "ফেসবুক এ", "facebook এ", "facebook তে", "fb তে", "facebook",
    "গুগলে", "গুগল এ", "google এ", "google তে", "google",
    "উইকিপিডিয়ায়", "wikipedia তে", "wikipedia এ", "wikipedia",
)

_CLOSE_VERBS = ("বন্ধ করে দাও", "বন্ধ করো", "বন্ধ কর", "ক্লোজ করে দাও", "ক্লোজ করো", "ক্লোজ", "close করো", "close কর", "close koro", "bondho koro", "close")
_OPEN_VERBS = ("খোলো", "খুলে দাও", "চালু করো", "ওপেন করো", "ঢুকো", "kholo", "khule dao", "open করো", "open", "launch", "start")


def _match_kw(text: str, kw_low: str) -> bool:
    """Word-boundary check for ALL single-word ASCII alphanumeric keywords."""
    if kw_low.isascii() and re.fullmatch(r"[a-z0-9_]+", kw_low):
        return bool(re.search(rf"\b{re.escape(kw_low)}\b", text))
    # For multi-word ASCII phrases, check boundary around full phrase when ends are alphanumeric
    if kw_low.isascii() and kw_low[0].isalnum() and kw_low[-1].isalnum():
        return bool(re.search(rf"\b{re.escape(kw_low)}\b", text))
    return kw_low in text


_INTERRUPT_OPENERS = (
    r"(?:(?:আচ্ছা|ওকে|হ্যালো|হাই|শোনো|শোন|এই|ওহে|একটু|hey\s+algora|algora|hey|ok|okay|alright|well)"
    r"\s*[,।.!?\-]*\s*)*"
)
_INTERRUPT_PHRASES = (
    r"(?:বলা\s+বন্ধ\s+করো|চুপ\s+করো|অপেক্ষা\s+করো|দাঁড়াও|থামুন|থামো|থাম|চুপ|থাক|"
    r"stop\s+speaking|stop\s+talking|shut\s+up|hold\s+on|be\s+quiet|quiet|enough|wait|stop)"
)
_INTERRUPT_ONLY_RE = re.compile(
    rf"^\s*{_INTERRUPT_OPENERS}{_INTERRUPT_PHRASES}\s*[।.,!?\"'`:;\-]*\s*$",
    re.IGNORECASE,
)
_LEAD_INTERRUPT_RE = re.compile(
    rf"^\s*{_INTERRUPT_OPENERS}(?P<phrase>{_INTERRUPT_PHRASES})(?:\s*[,।.!?\-:]+\s*|\s+)(?P<rest>.+)$",
    re.IGNORECASE,
)
_INTERRUPT_STOP_PROTECTED = {
    "scroll", "scrolling", "listening", "music", "video",
    "timer", "timers", "recording", "স্ক্রল", "টাইমার", "ভিডিও", "গান",
}
_INTERRUPT_BARE_STOP_WORDS = {"থামো", "থাম", "থামুন", "stop"}


def is_interrupt_only_phrase(text: str) -> bool:
    """Return True when the utterance only asks Algora to stop speaking without a follow-up command."""
    clean = " ".join((text or "").strip().split())
    if not clean:
        return False
    return bool(_INTERRUPT_ONLY_RE.match(clean))


def strip_leading_interrupt_prefix(text: str) -> str:
    """Strip leading barge-in interrupt words while keeping legitimate stop/wait commands intact."""
    clean = " ".join((text or "").strip().split())
    if not clean:
        return ""
    m = _LEAD_INTERRUPT_RE.match(clean)
    if not m:
        return clean
    phrase = re.sub(r"\s+", " ", (m.group("phrase") or "").strip().lower())
    rem = (m.group("rest") or "").strip()
    if not rem:
        return clean
    first_tok = rem.split()[0].lower().strip(" ,।.!?:;\"'")
    if first_tok in _INTERRUPT_STOP_PROTECTED:
        return clean
    if phrase == "wait" and re.match(r"^(?:\d|for\b)", rem, re.IGNORECASE):
        return clean
    rem = re.sub(r"^(?:and|then|তারপর|আর)\s+", "", rem, flags=re.IGNORECASE).strip()
    return rem or clean


def detect_intent(text: str) -> str:
    """
    Detect intent via exact/boundary keyword match, math/url/generic-app heuristics,
    and optional rapidfuzz fallback (>=86) for minor typos.
    """
    t_raw = (text or "").lower().strip()
    if not t_raw:
        return "unknown"

    if re.sub(r"[।.,!?\"'`:;]+", "", t_raw).strip() in _INTERRUPT_BARE_STOP_WORDS:
        return "scroll_stop"

    t = strip_leading_interrupt_prefix(text).lower().strip()
    if not t:
        return "unknown"

    if re.match(
        r"^(?:(?:ok|okay|আচ্ছা)\s+)?(?:teach|শিখে\s+নাও)\s*[:\-]?\s+(?!me\b|us\b|how\b|about\b).+?(?:\s*(?:=|->|=>)\s*|\s+(?:মানে|equals|equal\s+to|means)\s+)\S+",
        t,
    ):
        return "rl_teach"

    # Continuous / stop scroll disambiguation before generic single-scroll keywords
    if re.search(r"\bscroll(?:ing)?\b|স্ক্রল(?:িং)?", t):
        if any(_match_kw(t, tok) for tok in ("stop", "pause", "off", "থাম", "থামো", "থামাও", "বন্ধ", "অফ")):
            return "scroll_stop"
        if any(
            _match_kw(t, tok)
            for tok in ("slowly", "slow", "auto", "keep", "continuous", "continuously", "স্লোলি", "ধীরে", "আস্তে", "করতে থাকো", "থাকো")
        ):
            is_up = any(_match_kw(t, tok) for tok in ("up", "উপরে", "আপ", "উঠো"))
            return "scroll_up_cont" if is_up else "scroll_down_cont"

    # Quick arithmetic detection ("15 + 25", "১৫ গুণ ৩", "500 এর 20%", "10 km to miles")
    t_digits = t.translate(str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789"))

    # 1. Cancel scheduled shutdown & scheduled shutdown/restart (before calculate/timer)
    if any(w in t_digits for w in ("cancel shutdown", "abort shutdown", "cancel restart", "শাটডাউন বাতিল", "বন্ধ বাতিল")):
        return "cancel_shutdown"
    if any(
        w in t_digits
        for w in ("shutdown", "shut down", "restart pc", "restart computer", "কম্পিউটার বন্ধ", "পিসি বন্ধ", "pc বন্ধ", "ল্যাপটপ বন্ধ", "কম্পিউটার রিস্টার্ট", "পিসি রিস্টার্ট")
    ) and re.search(r"\d+\s*(?:hour|hours|hr|hrs|ঘণ্টা|ঘন্টা|min|minute|minutes|মিনিট|sec|second|seconds|সেকেন্ড)", t_digits):
        return "scheduled_shutdown"

    # 2. Exact volume & brightness percentages BEFORE '%' arithmetic detection
    _vol_nouns = ("volume", "ভলিউম", "ভলিয়্যুম", "sound", "সাউন্ড", "আওয়াজ", "আওয়াজ", "স্পিকার", "অডিও")
    _neg_guards = (
        "settings", "সেটিংস", "not increased", "not higher", "not up", "not down", "not lower",
        "কমলো না", "বাড়লো না", "কমল না", "বাড়ল না", "হয়নি", "হলো না",
    )
    if any(w in t_digits for w in _vol_nouns) and not any(w in t_digits for w in _neg_guards):
        if re.search(r"\b\d{1,3}\b", t_digits):
            return "volume_set"
        if any(w in t_digits for w in ("max", "full", "ফুল", "সর্বোচ্চ", "zero", "জিরো")) and not any(
            w in t_digits for w in ("up", "down", "বাড়া", "কমা")
        ):
            return "volume_set"

    if any(w in t_digits for w in ("brightness", "ব্রাইটনেস", "আলো")) and not any(w in t_digits for w in _neg_guards):
        if re.search(r"\b\d{1,3}\b", t_digits):
            return "brightness_set"
        if any(w in t_digits for w in ("max", "full", "ফুল", "সর্বোচ্চ", "minimum", "সর্বনিম্ন")) and not any(
            w in t_digits for w in ("up", "down", "বাড়া", "কমা")
        ):
            return "brightness_set"

    # 3. BMI calculator BEFORE generic math/units
    if re.search(r"\bbmi\b", t_digits) or "বিএমআই" in t_digits or "body mass index" in t_digits:
        return "bmi_calc"

    # 4. World clock BEFORE local tell_time / city queries
    if any(w in t_digits for w in ("world time", "world clock", "ওয়ার্ল্ড ক্লক", "অন্য দেশের সময়")):
        return "world_time"
    if any(w in t_digits for w in ("time", "সময়", "টাইম", "কয়টা বাজে", "কটা বাজে", "বাজে")):
        try:
            from tools.utilities import _match_world_city
            wmatch = _match_world_city(t_digits)
            if wmatch and wmatch[0] != "Dhaka":
                return "world_time"
        except Exception:
            pass

    # 5. Offline date math, countdowns, day-of-week & age BEFORE unit conversion / tell_date
    if any(w in t_digits for w in ("born", "জন্ম", "dob")) and (
        re.search(r"\b(?:19\d{2}|20[0-2]\d)\b", t_digits) or any(w in t_digits for w in ("age", "বয়স", "বয়স"))
    ):
        return "date_calc"
    if any(w in t_digits for w in ("days until", "days till", "days left", "how many days", "কত দিন বাকি", "আর কত দিন")):
        return "date_calc"
    if (
        re.search(
            r"\d+\s*(?:days?|weeks?|months?|years?|দিন|সপ্তাহ|মাস|বছর)\s*(?:পর|পরে|আগে|after|ago|from now|later|before)(?![a-zA-Z\u0980-\u09FF])",
            t_digits,
        )
        or re.search(r"\b(?:in|after|before)\s+\d+\s*(?:days?|weeks?|months?|years?)\b", t_digits)
    ) and not any(w in t_digits for w in ("timer", "টাইমার", "alarm", "অ্যালার্ম", "shutdown", "বন্ধ", "রিস্টার্ট")):
        return "date_calc"
    if any(w in t_digits for w in ("what day was", "what day is", "কী বার ছিল", "কি বার ছিল", "কোন বার ছিল")) and (
        re.search(r"\b(?:1[89]\d{2}|20\d{2})\b", t_digits)
        or any(
            m in t_digits
            for m in (
                "january", "february", "march", "april", "may", "june",
                "july", "august", "september", "october", "november", "december",
                "জানুয়ারি", "ফেব্রুয়ারি", "মার্চ", "এপ্রিল", "মে", "জুন",
                "জুলাই", "আগস্ট", "সেপ্টেম্বর", "অক্টোবর", "নভেম্বর", "ডিসেম্বর",
            )
        )
    ):
        return "date_calc"

    # 6. Live currency conversion / FX rates BEFORE unit conversion (guarding discount/bill-split)
    if not any(w in t_digits for w in ("%", "percent", "শতাংশ", "discount", "ডিসকাউন্ট", "ছাড়", "split")):
        try:
            from tools.utilities import _find_currencies_in_order
            fx_codes = _find_currencies_in_order(text)
            if len(fx_codes) >= 2:
                return "currency_convert"
            if len(fx_codes) == 1 and (
                re.search(r"\d", t_digits)
                or any(w in t_digits for w in ("rate", "রেট", "দাম", "কত", "worth", "exchange", "today", "আজকের"))
            ):
                if fx_codes[0] != "BDT" or any(w in t_digits for w in ("exchange", "rate", "রেট", "currency", "কারেন্সি")):
                    return "currency_convert"
        except Exception:
            pass

    if re.search(r"\d+\s*[\+\-\*\/×x]\s*\d+", t_digits):
        return "calculate"
    if re.search(r"\d+\s*(?:যোগ|বিয়োগ|গুণ|ভাগ|plus|minus|times|divided by|এর সাথে|দিয়ে গুণ|দিয়ে ভাগ)\s*\d+", t_digits):
        return "calculate"
    if re.search(r"\d+(?:\.\d+)?\s*(?:%|percent|শতাংশ)", t_digits) and len(re.findall(r"\d+", t_digits)) >= 2:
        return "calculate"
    if re.search(r"\b(?:split|divide)\s+\d+(?:\.\d+)?\s+(?:between|among|by|into)\s+\d+", t_digits) or re.search(
        r"\d+(?:\.\d+)?\s*(?:টাকা|বিল)?\s*\d+(?:\.\d+)?\s*(?:জনে|ভাগে)\s*(?:ভাগ|স্প্লিট)",
        t_digits,
    ):
        return "calculate"
    if any(w in t_digits for w in ("sqrt", "square root", "বর্গমূল", "factorial")) or re.search(
        r"\b(?:sin|cos|tan|log10|log|ln)\s*\(?\s*-?\d+|\d+\s*!",
        t_digits,
    ):
        return "calculate"
    if re.search(
        r"\d+\s*(?:ft|feet|foot|ফুট|')\s*\d+(?:\.\d+)?\s*(?:in|inch|inches|ইঞ্চি|\")?\s*(?:to|in|into|থেকে|সমান|কত)\s+",
        t_digits,
    ):
        return "calculate"
    if re.search(
        r"\d+\s*(?:km|kilometers?|miles?|kg|kilograms?|lbs?|pounds?|g|grams?|mg|ton|tons|c|celsius|f|fahrenheit|k|kelvin|"
        r"kb|gb|mb|tb|m|meters?|ft|feet|yd|yards?|cm|mm|inch|inches|l|liter|liters|litre|litres|ml|gallon|gallons|"
        r"kmh|kph|km/h|mph|m/s|sqft|sqm|katha|bigha|decimal|shotok|acres?|hours?|hrs?|minutes?|mins?|seconds?|secs?|"
        r"days?|weeks?|ঘণ্টা|ঘন্টা|মিনিট|সেকেন্ড|দিন|সপ্তাহ|কিমি|মাইল|কেজি|গ্রাম|ফুট|গজ|ইঞ্চি|সেমি|লিটার|মিলি|গ্যালন|বর্গফুট|বর্গমিটার|কাঠা|বিঘা|শতক|ডিসিম্যাল|একর|কেবি|কেলভিন)\s+(?:to|in|into|থেকে|সমান)\s+",
        t_digits,
    ):
        return "calculate"

    # Explicit tab switch command ("youtube tab এ যাও", "switch to tab 2")
    if re.search(r"\btab\b|ট্যাব", t) and any(w in t for w in ("যাও", "switch", "tab ", "ট্যাবে", "নম্বর")):
        if not any(w in t for w in ("নতুন", "new", "বন্ধ", "close", "পরের", "next", "আগের", "prev", "reopen")):
            return "switch_tab_named"

    # YouTube Playlist playback ("play lofi playlist", "bangla song er playlist on kore", "বাংলা গানের প্লেলিস্ট চালাও")
    if ("playlist" in t or "প্লেলিস্ট" in t) and not any(w in t for w in ("pause", "stop", "বন্ধ")):
        if any(
            w in t
            for w in (
                "play", "on", "open", "চালাও", "চালিয়ে", "অন", "খোলো", "খুলে",
                "youtube", "ইউটিউব", "song", "গান", "music", "মিউজিক", "beats",
            )
        ):
            return "play_playlist_youtube"

    # Compound YouTube playback ("open youtube and play music", "youtube খোলো এবং গান চালাও")
    if ("youtube" in t or "ইউটিউব" in t) and any(_match_kw(t, v) for v in ("play", "চালাও", "শোনাও", "চালিয়ে", "on kore", "play kore")) and not any(
        w in t for w in ("pause", "stop", "বন্ধ")
    ):
        return "play_on_youtube"

    # Targeted infix platform searches ("play <q> on spotify", "search <q> on stackoverflow/daraz/amazon/scholar")
    for plat_pat, plat_intent in (
        (r"spotify", "search_spotify"),
        (r"stackoverflow", "search_stackoverflow"),
        (r"(?:daraz|amazon)", "search_shopping"),
        (r"(?:google\s+)?scholar", "search_scholar"),
    ):
        if re.search(rf"^(?:play|search|find|listen\s+to|খুঁজো|চালাও)\s+.+?\s+(?:on|in|for|এ|তে)\s+{plat_pat}\b", t):
            return plat_intent

    # Direct music/video playback ("play a music", "play lofi beats", "গান চালাও")
    _play_excl = ("play pause", "play/pause", "pause", "stop", "game", "games", "with me", "chess", "football", "cricket", "spotify", "স্পটিফাই")
    if not any(_match_kw(t, ex) for ex in _play_excl):
        if re.match(r"^(?:play|listen to|put on)\s+", t) or any(
            _match_kw(t, p) for p in ("play a music", "play music", "play a song", "play song", "গান চালাও", "একটা গান চালাও", "মিউজিক চালাও")
        ):
            return "play_on_youtube"

    words = t.split()
    has_non_greeting_signal = len(words) > 4 or any(
        _match_kw(t, sig) for sig in _NON_GREETING_SIGNALS
    )

    # Remember / bookmark instructions beat goto_url even when containing a URL
    if re.match(r"^(?:মনে\s+রাখো|মনে\s+রেখো|মনে\s+রাখ|remember(?:\s+this)?|mone\s+r[ae]kho|সেভ\s+করে\s+রাখো|save\s+this\s+link)(?![\w\u0980-\u09FF])", t):
        return "remember"

    has_close_verb = any(_match_kw(t, v) for v in _CLOSE_VERBS)
    has_open_verb = any(_match_kw(t, v) for v in _OPEN_VERBS)

    scored: list[tuple[str, int]] = []
    for intent, keywords in INTENT_MAP.items():
        if intent == "greeting" and has_non_greeting_signal:
            continue
        if intent in ("add_todo", "list_todos", "complete_todo", "delete_todo") and ("task manager" in t or "টাস্ক ম্যানেজার" in t):
            continue
        if intent == "delete_note" and any(w in t for w in ("সব", "all", "clear", "ক্লিয়ার")):
            continue
        if intent == "define_word" and any(w in t for w in ("algora", "আলগোরা", "your name", "তোমার নাম", "tomar nam", "tomar name")):
            continue
        if intent == "save_file" and any(w in t for w in ("clipboard", "ক্লিপবোর্ড", "link", "লিংক", "note", "নোট", "রাখো", "মনে")):
            continue
        # Never match open_* app/site intents when user clearly asks to close/stop
        if has_close_verb and not has_open_verb and intent.startswith("open_"):
            continue
        for kw in keywords:
            kw_low = kw.lower().strip()
            if not kw_low:
                continue
            if _match_kw(t, kw_low):
                bonus = (
                    8
                    if intent in ("creator_info", "bot_identity", "world_time", "scheduled_shutdown", "cancel_shutdown", "open_youtube_music", "scroll_up_cont", "scroll_down_cont", "scroll_stop")
                    else (
                        6
                        if intent in (
                            "open_display_settings", "open_wifi_settings", "open_bluetooth_settings", "open_sound_settings",
                            "set_dark_mode", "set_light_mode", "empty_recycle_bin", "find_file",
                            "organize_downloads", "restore_downloads", "delete_note", "clear_completed_todos", "set_alarm",
                            "search_stackoverflow", "search_scholar", "search_images", "search_shopping", "search_spotify",
                            "rl_feedback_good", "rl_feedback_wrong", "rl_status", "rl_sleep_train", "rl_teach", "rl_reset",
                        )
                        else (5 if intent in ("capabilities", "scroll_stop", "weather", "set_timer") else 0)
                    )
                )
                scored.append((intent, len(kw_low) + bonus))

    if scored:
        scored.sort(key=lambda x: x[1], reverse=True)
        return scored[0][0]

    # Generic close/open app patterns when not matched above (never hijack WH-questions)
    is_wh_question = bool(
        t.endswith(("?", "？"))
        or re.match(r"^(?:what|who|when|where|why|how|define|explain)\b", t)
    )
    if not is_wh_question:
        if any(_match_kw(t, v) for v in _CLOSE_VERBS) and len(words) >= 2:
            if not any(w in t for w in ("কম্পিউটার", "পিসি", "pc", "ল্যাপটপ", "tab", "ট্যাব", "window", "উইন্ডো")):
                return "close_app_generic"
        if any(_match_kw(t, v) for v in _OPEN_VERBS) and len(words) >= 2:
            return "open_app_generic"

    # Fuzzy fallback (score >= 86) for short commands only, never destructive
    if 1 <= len(words) <= 5 and len(t) >= 4:
        best_intent = None
        best_score = 0.0
        for intent, keywords in INTENT_MAP.items():
            if intent in _NO_FUZZY_INTENTS:
                continue
            if intent == "greeting" and has_non_greeting_signal:
                continue
            for kw in keywords:
                kw_low = kw.lower().strip()
                if len(kw_low) < 4:
                    continue
                if abs(len(t) - len(kw_low)) > max(5, len(kw_low) // 2):
                    continue
                score = fuzz.ratio(t, kw_low)
                if score >= 86 and score > best_score:
                    best_score = score
                    best_intent = intent
        if best_intent:
            return best_intent

    # Factual Q&A pattern (before hitting paid/cloud LLM)
    if re.search(r"^(?:what is|what's|who is|who's|define|explain)\s+", t) or any(
        t.endswith(s) for s in ("কাকে বলে", "কী", "সম্পর্কে বলো", "সম্পর্কে বল")
    ):
        return "factual_qa"

    return "unknown"


def _strip_prefixes_and_suffixes(raw: str, prefixes: tuple[str, ...], suffixes: tuple[str, ...]) -> str:
    s = raw.strip()
    changed = True
    while changed:
        changed = False
        sl = s.lower()
        for p in sorted(prefixes, key=len, reverse=True):
            if sl.startswith(p.lower() + " ") or sl == p.lower():
                s = s[len(p):].strip()
                changed = True
                break
        sl = s.lower()
        for suf in sorted(suffixes, key=len, reverse=True):
            if sl.endswith(" " + suf.lower()) or sl == suf.lower():
                s = s[:-len(suf)].strip()
                changed = True
                break
    return s.strip(" ,।.?")


def extract_target(text: str, intent: str) -> str:
    """Extract clean target/query/entity for the matched intent (prefix, infix, and suffix aware)."""
    raw = strip_leading_interrupt_prefix((text or "").strip())
    t = raw.lower()

    if intent == "screen_click":
        return _strip_prefixes_and_suffixes(
            raw,
            ("click on", "click", "screen এ", "এই"),
            ("এই video চালাও", "এই video টা চালাও", "এটা click করো", "click করো", "চালাও", "চালু করো", "খোলো", "select করো"),
        )

    if intent == "type_text":
        return _strip_prefixes_and_suffixes(
            raw,
            ("type", "write", "লিখো", "টাইপ করো"),
            ("type করো", "টাইপ করো", "লিখো", "টাইপ কর"),
        )

    if intent == "play_playlist_youtube":
        q_pl = re.sub(
            r"^(?:(?:open|launch|start)\s+(?:youtube|ইউটিউব)\s*(?:and|&|এবং|আর)?\s*|(?:youtube|ইউটিউবে|ইউটিউব)\s*(?:open\s+kore|open\s+koro|khule|খুলে|এ|তে|e|on)?\s*)",
            "",
            raw,
            flags=re.IGNORECASE,
        ).strip()
        q_pl = _strip_prefixes_and_suffixes(
            q_pl,
            ("play a", "play some", "play the", "play", "start", "put on", "on", "একটা"),
            (
                "playlist on youtube", "on youtube", "youtube এ", "ইউটিউবে",
                "on kore", "on koro", "play kore", "play koro", "chalao", "chaliye",
                "অন করে", "অন করো", "চালিয়ে", "চালাও", "চালু করে", "চালু করো",
                "er playlist", "এর প্লেলিস্ট", "-এর প্লেলিস্ট", "playlist", "প্লেলিস্ট",
            ),
        )
        q_pl = re.sub(r"\s+(?:er|এর|-এর)$", "", q_pl, flags=re.IGNORECASE).strip()
        if q_pl.endswith("গানের"):
            q_pl = q_pl[:-5] + "গান"
        if not q_pl or q_pl.lower() in ("a", "the", "music", "song", "songs", "গান", "মিউজিক"):
            return "bangla song" if any("\u0980" <= c <= "\u09FF" for c in raw) else "lofi beats"
        return q_pl

    if intent in (
        "search_google", "search_youtube", "search_web", "play_on_youtube",
        "search_facebook", "search_wikipedia", "search_maps", "search_github",
        "search_stackoverflow", "search_scholar", "search_images", "search_shopping", "search_spotify",
    ):
        # Handle "open youtube and play <q>" cleanly
        m_yt = re.match(
            r"^(?:open|launch|start)\s+(?:youtube|ইউটিউব)\s+(?:and|&|এবং|আর)\s+(?:play|search|চালাও|শোনাও)\s+(.+)$",
            raw,
            flags=re.IGNORECASE,
        )
        if m_yt:
            q_yt = m_yt.group(1).strip(" ,।.?")
            if q_yt.lower() in ("a music", "music", "some music", "a song", "song", "songs", "গান", "একটা গান", "মিউজিক"):
                return "bangla song" if any("\u0980" <= c <= "\u09FF" for c in raw) else "trending music"
            return q_yt

        # Handle "play <q> on youtube" / "search <q> on google"
        m = re.match(r"^(?:play|search|find|open|খোঁজো|চালাও)\s+(.+?)\s+(?:on|in|for|এ|তে)\s+(?:youtube|google|facebook|fb|wikipedia|github|maps|stackoverflow|scholar|daraz|amazon|spotify)\b", raw, flags=re.IGNORECASE)
        if m:
            q_m = m.group(1).strip()
            if intent == "play_on_youtube" and q_m.lower() in ("a music", "music", "some music", "a song", "song", "songs"):
                return "trending music"
            return q_m
        prefixes = _SITE_PREFIXES + (
            "open youtube and play", "open youtube & play", "put on", "listen to",
            "play a", "play some", "play", "search for", "search on", "search", "find",
            "youtube play", "google search", "search github", "directions to", "একটা",
            "search stackoverflow for", "search stackoverflow", "stackoverflow এ খুঁজো", "স্ট্যাকওভারফ্লোতে খুঁজো",
            "google scholar search", "search scholar for", "search scholar", "google scholar", "স্কলারে খুঁজো", "রিসার্চ পেপার খুঁজো",
            "search images of", "search images for", "search images", "google images", "ইমেজ সার্চ", "ছবি খুঁজো",
            "search daraz for", "search amazon for", "search daraz", "search amazon", "দারাজে খুঁজো", "দাম দেখো", "শপিং সার্চ",
            "play on spotify", "search spotify for", "search spotify", "স্পটিফাইতে খুঁজো", "স্পটিফাইতে চালাও",
        )
        suffixes = (
            "ইউটিউবে চালাও", "youtube তে চালাও", "youtube এ চালাও",
            "ইউটিউবে দেখাও", "youtube এ দেখাও", "ইউটিউবে সার্চ করো", "ইউটিউবে খোঁজো",
            "গুগলে সার্চ করো", "গুগলে সার্চ", "গুগলে খোঁজো", "গুগল করো",
            "ফেসবুকে খোঁজো", "facebook এ খোঁজো", "ফেসবুকে দেখাও", "facebook এ দেখাও",
            "উইকিপিডিয়ায় খোঁজো", "ম্যাপে দেখাও", "গিটহাবে সার্চ",
            "stackoverflow এ খুঁজো", "স্ট্যাকওভারফ্লোতে খুঁজো", "স্কলারে খুঁজো", "রিসার্চ পেপার খুঁজো",
            "ইমেজ সার্চ", "ছবি খুঁজো", "দারাজে খুঁজো", "দাম দেখো", "স্পটিফাইতে খুঁজো", "স্পটিফাইতে চালাও",
            "সার্চ করো", "খোঁজো", "খুঁজে দাও", "চালাও", "দেখাও", "play করো", "সার্চ", "খোলো",
            "on youtube", "on google", "on facebook", "on wikipedia", "on github",
            "on stackoverflow", "on google scholar", "on scholar", "on daraz", "on amazon", "on spotify",
            "search", "play",
        )
        extracted = _strip_prefixes_and_suffixes(raw, prefixes, suffixes)
        if intent == "play_on_youtube" and extracted.lower() in (
            "", "music", "a music", "some music", "song", "a song", "songs", "গান", "একটা গান", "মিউজিক"
        ):
            return "bangla song" if any("\u0980" <= c <= "\u09FF" for c in raw) else "trending music"
        return extracted

    if intent == "translate_text":
        return _strip_prefixes_and_suffixes(
            raw,
            ("translate to bangla", "translate to english", "translate", "অনুবাদ করো"),
            ("translate করো", "অনুবাদ করো", "বাংলায় অনুবাদ করো", "ইংরেজিতে অনুবাদ করো", "to bangla", "to english"),
        )

    if intent == "calculate":
        cleaned = _strip_prefixes_and_suffixes(
            raw,
            ("calculate করো", "হিসাব করো", "calculate", "math করো", "কত হয়", "কত হবে", "বলো কত", "convert"),
            ("কত হয়", "কত হবে", "বলো কত", "calculate করো", "হিসাব করো", "calculate"),
        )
        return cleaned or raw

    if intent == "weather":
        m_city = re.search(
            r"\b(?:in|at|of|for)\s+([a-zA-Z\u0980-\u09FF][a-zA-Z\u0980-\u09FF\s-]{1,30}?)"
            r"(?:\s+(?:today|tomorrow|now|weather|right now))?\s*[?।.]*$",
            raw,
            flags=re.IGNORECASE,
        )
        if m_city:
            return m_city.group(1).strip(" ,।.?")
        m_bn = re.match(
            r"^([\u0980-\u09FFa-zA-Z]+?)(?:এর|-এর|র)\s+(?:আজকের\s+)?আবহাওয়া",
            raw,
            flags=re.IGNORECASE,
        )
        if m_bn and m_bn.group(1).lower() not in ("আজ", "আজকে", "এখন", "বাহির"):
            return m_bn.group(1).strip()

        cleaned = _strip_prefixes_and_suffixes(
            raw,
            (
                "what is the", "what's the", "how is the", "how's the",
                "what is", "what's", "tell me the", "tell me", "check the", "check",
                "weather in", "weather of", "weather at", "weather report", "weather",
                "today's", "today", "current", "আজকের", "আজকে", "আজ",
                "আগামীকালের", "আগামীকাল", "কালকের", "কাল", "এখনকার", "এখন",
                "বাইরের", "বাইরে", "বাহিরের", "বাহির", "আবহাওয়া",
                "ajke", "aajke", "aj",
            ),
            (
                "এর আবহাওয়া", "-এর আবহাওয়া", "আবহাওয়ার খবর", "আবহাওয়া কেমন", "আবহাওয়া",
                "weather today", "weather report", "weather", "forecast", "outside",
                "right now", "today", "now", "আজকে", "আজ", "এখন", "বাইরে",
                "কেমন", "কী", "কি", "ajke", "kemon", "kemun",
            ),
        ).strip(" -এর,।.?")
        stop = {
            "what", "is", "the", "what's", "how", "how's", "a", "an", "to",
            "today", "now", "weather", "report", "please",
            "আজ", "আজকে", "আজকের", "এখন", "এখনকার", "বাইরে", "বাইরের",
            "বাহির", "বাহিরের", "কাল", "আগামীকাল",
            "ajke", "aajke", "aj", "abohawa", "kemon", "kemun", "ki", "koto",
        }
        if not cleaned or all(tok.lower() in stop for tok in cleaned.split()):
            return "Dhaka"
        return cleaned

    if intent == "add_note":
        return _strip_prefixes_and_suffixes(
            raw,
            ("take a note", "add note", "note down", "নোট করো", "নোট রাখো", "নোট লেখো", "একটা নোট", "note রাখো", "note:"),
            ("নোট করো", "নোট রাখো", "নোট লেখো", "করে রাখো", "সেভ করো"),
        )

    if intent == "add_todo":
        from tools.productivity import parse_task_command
        return parse_task_command(raw)["title"]

    if intent == "delete_todo":
        cleaned = raw.strip(" ,।.?!:")
        return _strip_prefixes_and_suffixes(
            cleaned,
            (
                "delete todo", "delete task", "remove this task", "remove task", "remove todo",
                "টাস্ক মুছো", "টাস্ক ডিলিট", "টাস্কটা মুছো", "টাস্কটা রিমুভ", "টাস্ক টা রিমুভ",
                "টাস্ক রিমুভ", "কাজটা মুছো", "কাজটি মুছো", "task delete", "task mucho", "task remove",
                "নম্বর টাস্ক", "নম্বর কাজ", "নম্বর", "নাম্বার", "number",
                "টাস্ক", "টাস্কটা", "টাস্কটি", "task", "করো",
            ),
            (
                "delete todo", "delete task", "remove this task", "remove task", "remove todo",
                "টাস্ক টা রিমুভ করে দাও", "টাস্কটা রিমুভ করে দাও", "টাস্ক রিমুভ করে দাও",
                "টাস্ক টা রিমুভ করো", "টাস্কটা রিমুভ করো", "টাস্ক রিমুভ করো",
                "টা রিমুভ করে দাও", "টি রিমুভ করে দাও", "রিমুভ করে দাও", "রিমুভ করো", "রিমুভ",
                "বাদ দাও", "টাস্ক বাদ দাও",
                "টাস্ক মুছো", "টাস্ক ডিলিট করো", "টাস্ক ডিলিট", "টাস্কটা মুছো",
                "কাজটা মুছো", "কাজটি মুছো", "টাস্কটা ডিলিট করো",
                "task delete", "task mucho", "task remove", "মুছো", "ডিলিট করো", "ডিলিট",
                "নম্বর টাস্ক", "নম্বর কাজ", "নম্বর", "নাম্বার", "number",
                "টাস্ক টা", "টাস্কটা", "টাস্কটি", "টাস্ক", "task", "করার", "করে দাও", "করো", "টা", "টি",
            ),
        )

    if intent == "complete_todo":
        cleaned = raw.strip(" ,।.?!:")
        return _strip_prefixes_and_suffixes(
            cleaned,
            (
                "complete todo", "finish todo", "done todo", "todo শেষ",
                "complete task", "finish task", "done task", "mark task done", "mark done",
                "টাস্ক শেষ করো", "টাস্ক শেষ", "টাস্ক কমপ্লিট করো", "টাস্ক কমপ্লিট",
                "টাস্ক ডান", "কাজ শেষ হয়েছে", "কাজটা শেষ", "কাজটি শেষ",
                "শিডিউল শেষ", "সিডিউল শেষ", "task complete", "task done", "task shesh",
                "নম্বর টাস্ক", "নম্বর কাজ", "নম্বর", "নাম্বার", "number",
                "টাস্ক", "টাস্কটা", "টাস্কটি", "task", "done", "করো",
            ),
            (
                "complete todo", "finish todo", "done todo", "todo শেষ",
                "complete task", "finish task", "done task", "mark task done", "mark done",
                "টাস্কটা শেষ করো", "টাস্কটি শেষ করো", "টাস্কটা শেষ", "টাস্কটি শেষ",
                "টাস্ক শেষ করো", "টাস্ক শেষ", "টাস্ক কমপ্লিট করো", "টাস্ক কমপ্লিট",
                "টাস্ক ডান", "কাজ শেষ হয়েছে", "কাজটা শেষ", "কাজটি শেষ",
                "শিডিউল শেষ", "সিডিউল শেষ", "task complete", "task done", "task shesh",
                "নম্বর টাস্ক", "নম্বর কাজ", "নম্বর", "নাম্বার", "number",
                "টাস্ক", "টাস্কটা", "টাস্কটি", "task", "শেষ করো", "কমপ্লিট করো", "done", "করো",
            ),
        )

    if intent in ("open_app_generic", "close_app_generic"):
        return _strip_prefixes_and_suffixes(
            raw,
            _OPEN_VERBS + _CLOSE_VERBS + ("app",),
            _OPEN_VERBS + _CLOSE_VERBS + ("app", "অ্যাপ"),
        )

    if intent == "open_folder":
        for folder in ("downloads", "ডাউনলোড", "documents", "ডকুমেন্টস", "pictures", "পিকচার্স", "screenshots", "স্ক্রিনশট", "desktop", "ডেস্কটপ", "music", "videos"):
            if folder in t:
                return {
                    "ডাউনলোড": "downloads",
                    "ডকুমেন্টস": "documents",
                    "পিকচার্স": "pictures",
                    "স্ক্রিনশট": "screenshots",
                    "ডেস্কটপ": "desktop",
                }.get(folder, folder)
        return "downloads"

    if intent == "switch_tab_named":
        m = re.search(r"(\d+)", t)
        if m and ("নম্বর" in t or "number" in t or re.search(r"tab\s*\d+", t)):
            return f"NUM:{m.group(1)}"
        return _strip_prefixes_and_suffixes(
            raw,
            ("switch to", "go to", "switch"),
            ("tab এ যাও", "ট্যাবে যাও", "tab খোলা", "tab", "ট্যাব", "এ যাও", "তে যাও"),
        )

    if intent in ("volume_set", "brightness_set"):
        td = t.translate(str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789"))
        if any(w in td for w in ("max", "full", "ফুল", "সর্বোচ্চ")):
            return "100"
        if any(w in td for w in ("zero", "জিরো")):
            return "0"
        if intent == "brightness_set" and any(w in td for w in ("minimum", "সর্বনিম্ন")):
            return "10"
        m_num = re.search(r"(\d{1,3})", td)
        if m_num:
            return str(max(0, min(100, int(m_num.group(1)))))
        return ""

    if intent == "scheduled_shutdown":
        from tools.productivity import parse_timer_command
        is_rst = any(w in t for w in ("restart", "রিস্টার্ট"))
        parsed_t = parse_timer_command(raw)
        secs = parsed_t[0] if parsed_t else 60
        return f"{'restart' if is_rst else 'shutdown'}:{secs}"

    if intent == "find_file":
        return _strip_prefixes_and_suffixes(
            raw,
            ("find file", "search file", "locate file", "ফাইল খুঁজো", "ফাইল খোঁজো", "ফাইল খুঁজে দাও", "খুঁজো"),
            ("ফাইল খুঁজো", "ফাইল খোঁজো", "ফাইল খুঁজে দাও", "ফাইলটা", "ফাইলটি", "ফাইল", "file", "খুঁজো"),
        )

    if intent == "create_folder":
        return _strip_prefixes_and_suffixes(
            raw,
            ("create folder", "make folder", "new folder", "নতুন ফোল্ডার বানাও", "ফোল্ডার বানাও", "ফোল্ডার তৈরি করো", "named", "নামের"),
            ("নামের ফোল্ডার", "ফোল্ডার বানাও", "ফোল্ডার তৈরি করো", "নতুন ফোল্ডার", "ফোল্ডার", "folder", "বানাও", "তৈরি করো"),
        )

    if intent == "delete_note":
        cleaned = _strip_prefixes_and_suffixes(
            raw,
            ("delete note", "remove note", "নোট মুছো", "নোট ডিলিট করো", "শেষ নোট মুছো", "নম্বর", "নাম্বার"),
            ("delete note", "remove note", "নোট মুছো", "নোট ডিলিট করো", "নোট", "note", "মুছো", "ডিলিট করো"),
        )
        if not cleaned and any(w in t for w in ("শেষ", "last", "latest")):
            return "last"
        return cleaned

    if intent == "find_in_page":
        return _strip_prefixes_and_suffixes(
            raw,
            ("find in page for", "find in page", "পেজে খুঁজো", "ফাইন্ড করো", "ctrl f করো"),
            ("পেজে খুঁজো", "ফাইন্ড করো"),
        )

    if intent == "focus_window":
        return _strip_prefixes_and_suffixes(
            raw,
            ("switch to window", "focus window", "ফোকাস করো উইন্ডো", "focus"),
            ("উইন্ডো ফোকাস করো", "উইন্ডোতে যাও", "window"),
        )

    if intent == "generate_password":
        td = t.translate(str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789"))
        m_len = re.search(r"(\d{1,2})", td)
        return m_len.group(1) if m_len else ""

    if intent == "clipboard_transform":
        if "decode" in t or "ডিকোড" in t:
            return "base64_decode"
        if "base64" in t or "বেস৬৪" in t:
            return "base64_encode"
        if "reverse" in t or "উল্টা" in t:
            return "reverse"
        if "lower" in t or "ছোট হাতের" in t:
            return "lower"
        if "title" in t:
            return "title"
        return "upper"

    if intent == "compose_email":
        m_em = re.search(r"[\w.+-]+@[\w-]+\.[\w.-]+", raw)
        return m_em.group(0) if m_em else ""

    if intent in (
        "world_time", "date_calc", "currency_convert", "define_word",
        "bmi_calc", "roll_dice", "random_number", "word_count", "set_alarm",
    ):
        return raw

    return ""
