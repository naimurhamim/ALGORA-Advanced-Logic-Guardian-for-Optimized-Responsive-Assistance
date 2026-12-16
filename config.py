import os
import shutil
import sys
from dotenv import load_dotenv


def is_frozen_app() -> bool:
    """Return True when running from a packaged/frozen executable bundle."""
    return bool(getattr(sys, "frozen", False))


def get_bundle_root() -> str:
    """Return read-only root directory for bundled assets and defaults."""
    if is_frozen_app():
        return str(getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(sys.executable))))
    return os.path.dirname(os.path.abspath(__file__))


def get_user_data_root() -> str:
    """Return writable user-data root (%LOCALAPPDATA%\\ALGORA when frozen, else repo root)."""
    override = (os.getenv("ALGORA_HOME", "") or "").strip()
    if override:
        return os.path.abspath(override)
    if is_frozen_app():
        base = (os.getenv("LOCALAPPDATA", "") or "").strip() or os.path.expanduser("~")
        return os.path.join(base, "ALGORA")
    return os.path.dirname(os.path.abspath(__file__))


APP_ROOT = get_bundle_root()
USER_DATA_ROOT = get_user_data_root()

ASSETS_DIR = os.path.join(APP_ROOT, "assets")
VOICES_TXT_PATH = os.path.join(APP_ROOT, "voice_engine", "voices.txt")
BUNDLED_PLUGINS_DIR = os.path.join(APP_ROOT, "plugins")
USER_PLUGINS_DIR = (
    os.path.join(USER_DATA_ROOT, "plugins")
    if (is_frozen_app() or (os.getenv("ALGORA_HOME", "") or "").strip())
    else BUNDLED_PLUGINS_DIR
)

ENV_PATH = os.path.join(USER_DATA_ROOT, ".env")
DATA_DIR = os.path.join(USER_DATA_ROOT, "data")

if is_frozen_app():
    os.makedirs(USER_DATA_ROOT, exist_ok=True)
    os.makedirs(DATA_DIR, exist_ok=True)
    _tpl_env = os.path.join(APP_ROOT, ".env.example")
    if not os.path.exists(ENV_PATH) and os.path.exists(_tpl_env):
        try:
            shutil.copy2(_tpl_env, ENV_PATH)
        except Exception:
            pass

load_dotenv(ENV_PATH)

# User & Bot
USER_NAME       = os.getenv("USER_NAME", "")
USER_GENDER     = os.getenv("USER_GENDER", "male")
BOT_NAME        = os.getenv("BOT_NAME", "Algora")
BOT_FULL_NAME   = "Advanced Logic Guardian for Optimized Responsive Assistance"
BOT_ALT_MEANING = "Algorithmic Oral / Algorithmic Voice"
CREATOR_NAME    = "MD Naimur Rashid"
APP_VERSION       = "2.1.0"
GITHUB_REPO_OWNER = "naimurhamim"
GITHUB_REPO_NAME  = "ALGORA-Advanced-Logic-Guardian-for-Optimized-Responsive-Assistance"
UPDATES_DIR       = os.path.join(USER_DATA_ROOT, "updates")

# LLM
LLM_PROVIDER   = os.getenv("LLM_PROVIDER", "ollama")   # "openai" or "ollama"
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
OLLAMA_MODEL   = os.getenv("OLLAMA_MODEL", "qwen3:4b-instruct-2507-q4_K_M")
LOCAL_LLM_GPU_LAYERS = int(os.getenv("LOCAL_LLM_GPU_LAYERS", 0))

# STT
STT_LANGUAGE     = os.getenv("STT_LANGUAGE", "bn-BD")
STT_PHRASE_LIMIT = int(os.getenv("STT_PHRASE_LIMIT", 25))

# TTS
TTS_ENGINE  = os.getenv("TTS_ENGINE", "edge")    # "edge", "gtts", "pyttsx3"
TTS_VOICE   = os.getenv("TTS_VOICE", "en-US-AnaNeural")
TTS_RATE    = int(os.getenv("TTS_RATE", 160))
TTS_VOLUME  = float(os.getenv("TTS_VOLUME", 1.0))

# Browser
BROWSER_PATH   = os.getenv("BROWSER_PATH", r"C:\Program Files\Google\Chrome\Application\chrome.exe")
CHROME_PROFILE = os.getenv("CHROME_PROFILE", "Default")

# Paths
SCREENSHOT_DIR = os.path.expandvars(os.getenv("SCREENSHOT_DIR", os.path.join(os.path.expanduser("~"), "Pictures", "Screenshots")))
MEMORY_FILE    = os.path.join(DATA_DIR, "memory.json")
FILE_LOG       = os.path.join(DATA_DIR, "file_log.json")
LOG_FILE       = os.path.join(DATA_DIR, "logs.txt")
