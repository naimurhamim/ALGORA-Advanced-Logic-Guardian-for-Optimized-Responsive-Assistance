# -*- mode: python ; coding: utf-8 -*-
"""
A.L.G.O.R.A 2.0 -- PyInstaller Build Specification (Windows --onedir --windowed)
Created & Developed by MD Naimur Rashid
Bundles ONLY safe application code, assets, default plugins, and .env.example.
Strictly excludes personal .env, data/, caches, tests, and virtualenvs.
"""

from PyInstaller.utils.hooks import collect_data_files, collect_submodules, copy_metadata

block_cipher = None

datas = [
    ("assets", "assets"),
    ("voice_engine/voices.txt", "voice_engine"),
    ("plugins", "plugins"),
    (".env.example", "."),
    ("LICENSE", "."),
    ("SECURITY.md", "."),
    ("PRIVACY_AND_USE_POLICY.md", "."),
    ("README.md", "."),
]

for pkg in ("certifi", "speech_recognition", "edge_tts"):
    try:
        datas += collect_data_files(pkg)
    except Exception:
        pass
try:
    datas += copy_metadata("edge-tts")
except Exception:
    pass

hiddenimports = [
    "PyQt6.QtCore",
    "PyQt6.QtGui",
    "PyQt6.QtWidgets",
    "PyQt6.QtSvg",
    "edge_tts",
    "pygame",
    "speech_recognition",
    "pyaudio",
    "pyttsx3",
    "pyttsx3.drivers",
    "pyttsx3.drivers.sapi5",
    "comtypes",
    "comtypes.client",
    "comtypes.stream",
    "comtypes.automation",
    "comtypes.typeinfo",
    "win32api",
    "win32con",
    "win32crypt",
    "win32gui",
    "win32process",
    "win32clipboard",
    "pythoncom",
    "pywintypes",
    "pyautogui",
    "pyperclip",
    "pywinctl",
    "psutil",
    "mss",
    "PIL",
    "rapidfuzz",
    "simpleeval",
    "numpy",
    "pypdf",
    "docx",
    "httpx",
    "dotenv",
    "sqlite3",
]

for pkg_prefix in ("core", "tools", "ui", "utils", "voice"):
    try:
        hiddenimports += collect_submodules(pkg_prefix)
    except Exception:
        pass

a = Analysis(
    ["run_algora.py"],
    pathex=["."],
    binaries=[],
    datas=datas,
    hiddenimports=list(dict.fromkeys(hiddenimports)),
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "tkinter",
        "unittest",
        "pytest",
    ],
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="ALGORA",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon="assets/algora_icon.ico",
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="ALGORA",
)
