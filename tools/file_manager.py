# -*- coding: utf-8 -*-
"""
Algora 2.0 — File Manager (Desktop Organizer + Fuzzy File Search + Windows CF_HDROP File Clipboard)
OneDrive-aware folder resolution, fuzzy filename matching, and native Windows file-object copy for WhatsApp/Telegram/Email pasting.
"""

import json
import os
import re
import shutil
import struct
import subprocess
import time
from threading import Lock

from rapidfuzz import fuzz

from config import DATA_DIR, FILE_LOG, SCREENSHOT_DIR

DOWNLOADS_FILE_LOG = os.path.join(DATA_DIR, "downloads_file_log.json")

_SKIP_EXTENSIONS = {"lnk", "url", "ini", "tmp", "crdownload", "part"}

_FOLDER_ALIASES = {
    "desktop": "desktop", "ডেস্কটপ": "desktop", "desk": "desktop",
    "downloads": "downloads", "download": "downloads", "ডাউনলোড": "downloads", "ডাউনলোডস": "downloads",
    "documents": "documents", "document": "documents", "docs": "documents", "doc": "documents", "ডকুমেন্টস": "documents", "ডকুমেন্ট": "documents",
    "pictures": "pictures", "picture": "pictures", "photos": "pictures", "photo": "pictures", "পিকচার্স": "pictures", "ছবি": "pictures",
    "screenshots": "screenshots", "screenshot": "screenshots", "স্ক্রিনশট": "screenshots",
    "music": "music", "মিউজিক": "music", "গান": "music",
    "videos": "videos", "video": "videos", "ভিডিও": "videos",
}


def _get_desktop_path() -> str:
    home = os.path.expanduser("~")
    onedrive = os.path.join(home, "OneDrive", "Desktop")
    if os.path.isdir(onedrive) and os.listdir(onedrive):
        return onedrive
    return os.path.join(home, "Desktop")


def _get_onedrive_or_home(sub: str) -> str:
    home = os.path.expanduser("~")
    od = os.path.join(home, "OneDrive", sub)
    if os.path.isdir(od) and os.listdir(od):
        return od
    return os.path.join(home, sub)


def resolve_folder_path(folder_hint: str = "downloads") -> str:
    """Resolve English/Bangla/Banglish folder name or direct directory path."""
    raw = (folder_hint or "downloads").strip().strip("\"'")
    if os.path.isdir(raw):
        return os.path.abspath(raw)

    low = raw.lower()
    for phrase in ("folder", "ফোল্ডার", "ফোল্ডারে", "directory", "dir", "amar", "আমার", "my", "the"):
        low = low.replace(phrase, " ")
    low = " ".join(low.split()).strip()

    norm = _FOLDER_ALIASES.get(low)
    if not norm:
        for k, v in _FOLDER_ALIASES.items():
            if k in low:
                norm = v
                break
    norm = norm or "downloads"

    home = os.path.expanduser("~")
    mapping = {
        "desktop": _get_desktop_path(),
        "downloads": os.path.join(home, "Downloads"),
        "documents": _get_onedrive_or_home("Documents"),
        "pictures": _get_onedrive_or_home("Pictures"),
        "screenshots": SCREENSHOT_DIR,
        "music": os.path.join(home, "Music"),
        "videos": os.path.join(home, "Videos"),
    }
    return mapping.get(norm, os.path.join(home, "Downloads"))


class FileManager:

    def __init__(self):
        self._lock = Lock()
        os.makedirs(os.path.dirname(FILE_LOG), exist_ok=True)
        if not os.path.exists(FILE_LOG):
            self._write_log([])
        else:
            try:
                with open(FILE_LOG, "r", encoding="utf-8") as f:
                    json.load(f)
            except Exception:
                self._write_log([])

    def _write_log_file(self, path: str, data: list):
        with self._lock:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            tmp = f"{path}.tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=4, ensure_ascii=False)
            os.replace(tmp, path)

    def _read_log_file(self, path: str) -> list:
        with self._lock:
            try:
                with open(path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                return data if isinstance(data, list) else []
            except Exception:
                return []

    def _write_log(self, data: list):
        self._write_log_file(FILE_LOG, data)

    def _read_log(self) -> list:
        return self._read_log_file(FILE_LOG)

    def _unique_dest(self, folder: str, filename: str) -> str:
        candidate = os.path.join(folder, filename)
        if not os.path.exists(candidate):
            return candidate
        stem, ext = os.path.splitext(filename)
        n = 1
        while True:
            cand = os.path.join(folder, f"{stem}_{n}{ext}")
            if not os.path.exists(cand):
                return cand
            n += 1

    # ── Smart File Search & Clipboard Drop (0 LLM) ───────────────
    def find_file(self, name_query: str, folder: str = "downloads") -> str | None:
        """Find best matching file by exact, substring, or fuzzy match (newest tie-breaker)."""
        q = (name_query or "").strip().strip("\"'“”‘’")
        if not q:
            return None

        base_dir = resolve_folder_path(folder)
        if not os.path.isdir(base_dir):
            return None

        candidates: list[tuple[str, str, str, float]] = []  # (full_path, fname_low, stem_low, mtime)
        try:
            for entry in os.scandir(base_dir):
                if entry.name.startswith(".") or entry.name.lower() == "desktop.ini":
                    continue
                if entry.is_file():
                    ext = entry.name.rsplit(".", 1)[-1].lower() if "." in entry.name else ""
                    if ext in ("tmp", "crdownload", "part", "ini"):
                        continue
                    stem = os.path.splitext(entry.name)[0].lower()
                    candidates.append((entry.path, entry.name.lower(), stem, entry.stat().st_mtime))
                elif entry.is_dir():
                    # Also scan 1 subfolder deep (e.g. organized pdf_files/ or extracted folder)
                    try:
                        for sub in os.scandir(entry.path):
                            if sub.is_file() and not sub.name.startswith("."):
                                ext = sub.name.rsplit(".", 1)[-1].lower() if "." in sub.name else ""
                                if ext in ("tmp", "crdownload", "part", "ini"):
                                    continue
                                stem = os.path.splitext(sub.name)[0].lower()
                                candidates.append((sub.path, sub.name.lower(), stem, sub.stat().st_mtime))
                    except Exception:
                        pass
        except Exception:
            return None

        if not candidates:
            return None

        ql = q.lower()
        q_stem = os.path.splitext(ql)[0]

        # 1. Exact filename or exact stem match (newest first)
        exact = [c for c in candidates if c[1] == ql or c[2] == ql or (q_stem and c[2] == q_stem)]
        if exact:
            exact.sort(key=lambda x: x[3], reverse=True)
            return exact[0][0]

        # 2. Substring match (newest first, shorter name preferred on near ties)
        subs = [c for c in candidates if ql in c[1] or (len(q_stem) >= 2 and q_stem in c[2])]
        if subs:
            subs.sort(key=lambda x: x[3], reverse=True)
            return subs[0][0]

        # 3. Fuzzy match via rapidfuzz (>= 68 score)
        scored: list[tuple[float, float, str]] = []
        for path, fname_l, stem_l, mtime in candidates:
            sc = max(fuzz.WRatio(ql, stem_l), fuzz.WRatio(ql, fname_l))
            if sc >= 68:
                scored.append((sc, mtime, path))
        if scored:
            scored.sort(key=lambda x: (x[0], x[1]), reverse=True)
            return scored[0][2]

        return None

    def copy_file_to_clipboard(self, file_path: str) -> bool:
        """Place a real Windows CF_HDROP file object onto the clipboard so Ctrl+V attaches/pastes the file."""
        if not file_path or not os.path.isfile(file_path):
            return False
        abs_path = os.path.abspath(file_path)

        # Fast native win32clipboard CF_HDROP (DROPFILES struct, UTF-16LE wide path)
        for _ in range(3):
            try:
                import win32clipboard
                import win32con

                dropfiles_header = struct.pack("IIIIi", 20, 0, 0, 0, 1)
                utf16_files = (abs_path + "\0\0").encode("utf-16le")
                payload = dropfiles_header + utf16_files

                win32clipboard.OpenClipboard()
                try:
                    win32clipboard.EmptyClipboard()
                    win32clipboard.SetClipboardData(win32con.CF_HDROP, payload)
                finally:
                    win32clipboard.CloseClipboard()
                return True
            except Exception:
                time.sleep(0.08)

        # Fallback: shell-safe PowerShell Set-Clipboard via environment variable
        try:
            env = os.environ.copy()
            env["ALGORA_CLIP_FILE"] = abs_path
            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            res = subprocess.run(
                ["powershell", "-NoProfile", "-Command", "Set-Clipboard -LiteralPath $env:ALGORA_CLIP_FILE"],
                env=env,
                capture_output=True,
                timeout=5,
                creationflags=flags,
            )
            return res.returncode == 0
        except Exception:
            return False

    def select_file_in_explorer(self, file_path: str) -> str:
        """Open Windows Explorer with the target file highlighted."""
        if not file_path or not os.path.exists(file_path):
            return "File not found."
        abs_path = os.path.abspath(file_path)
        try:
            subprocess.Popen(["explorer.exe", f"/select,{abs_path}"])
            return f"Selected in Explorer: {os.path.basename(abs_path)}"
        except Exception as e:
            return f"Explorer error: {e}"

    @staticmethod
    def _format_size(num_bytes: int) -> str:
        val = float(max(0, num_bytes))
        for unit in ("B", "KB", "MB", "GB"):
            if val < 1024.0 or unit == "GB":
                return f"{int(val)} {unit}" if unit == "B" else f"{val:.1f} {unit}"
            val /= 1024.0
        return f"{num_bytes} B"

    def search_files_across_folders(
        self,
        query: str,
        folder: str | None = None,
        limit: int = 5,
    ) -> list[dict]:
        """Search user folders for files matching `query` by exact, substring, or fuzzy match."""
        q = (query or "").strip().strip("\"'“”‘’")
        if not q:
            return []
        ql = q.lower()
        q_stem = os.path.splitext(ql)[0]
        folders = [folder] if folder else ["downloads", "documents", "desktop", "pictures"]
        seen_dirs: set[str] = set()
        matches: list[tuple[float, float, dict]] = []

        for fkey in folders:
            base_dir = resolve_folder_path(fkey)
            abs_dir = os.path.abspath(base_dir)
            if abs_dir in seen_dirs or not os.path.isdir(abs_dir):
                continue
            seen_dirs.add(abs_dir)
            scan_dirs = [abs_dir]
            try:
                for entry in os.scandir(abs_dir):
                    if entry.is_dir() and not entry.name.startswith("."):
                        scan_dirs.append(entry.path)
            except Exception:
                pass

            for dpath in scan_dirs:
                try:
                    for entry in os.scandir(dpath):
                        if not entry.is_file() or entry.name.startswith("."):
                            continue
                        nl = entry.name.lower()
                        if nl == "desktop.ini":
                            continue
                        ext = nl.rsplit(".", 1)[-1] if "." in nl else ""
                        if ext in ("tmp", "crdownload", "part", "ini"):
                            continue
                        stem = os.path.splitext(nl)[0]
                        if nl == ql or stem == ql or (q_stem and stem == q_stem):
                            score = 100.0
                        elif ql in nl or (len(q_stem) >= 2 and q_stem in stem):
                            score = 88.0
                        else:
                            score = float(max(fuzz.WRatio(ql, stem), fuzz.WRatio(ql, nl)))
                        if score >= 65.0:
                            st = entry.stat()
                            matches.append((
                                score,
                                st.st_mtime,
                                {
                                    "name": entry.name,
                                    "path": entry.path,
                                    "folder": fkey,
                                    "size_str": self._format_size(st.st_size),
                                    "mtime": st.st_mtime,
                                },
                            ))
                except Exception:
                    continue

        matches.sort(key=lambda x: (x[0], x[1]), reverse=True)
        return [item[2] for item in matches[: max(1, min(20, limit))]]

    def get_recent_downloads(self, limit: int = 5) -> list[dict]:
        """Return newest files in user Downloads folder."""
        dl_dir = resolve_folder_path("downloads")
        if not os.path.isdir(dl_dir):
            return []
        files: list[dict] = []
        try:
            for entry in os.scandir(dl_dir):
                if not entry.is_file() or entry.name.startswith("."):
                    continue
                nl = entry.name.lower()
                ext = nl.rsplit(".", 1)[-1] if "." in nl else ""
                if nl == "desktop.ini" or ext in ("tmp", "crdownload", "part", "ini"):
                    continue
                st = entry.stat()
                files.append({
                    "name": entry.name,
                    "path": entry.path,
                    "size_str": self._format_size(st.st_size),
                    "mtime": st.st_mtime,
                })
        except Exception:
            return []
        files.sort(key=lambda x: x["mtime"], reverse=True)
        return files[: max(1, min(20, limit))]

    def open_latest_download(self, lang: str = "bn") -> str:
        recent = self.get_recent_downloads(limit=1)
        if not recent:
            return "Downloads folder is empty." if lang == "en" else "ডাউনলোড ফোল্ডারে কোনো ফাইল নেই।"
        item = recent[0]
        try:
            os.startfile(item["path"])
            return f"Opened: {item['name']}." if lang == "en" else f"খোলা হয়েছে: {item['name']}।"
        except Exception as e:
            return f"Could not open '{item['name']}': {e}"

    def create_folder(self, name: str, parent_folder: str = "desktop", lang: str = "bn") -> str:
        """Create a sanitized folder inside Desktop/Downloads/Documents without path traversal."""
        raw = (name or "").strip().strip("\"'“”‘’")
        parts = [p for p in re.split(r"[\\/]+", raw) if p and p not in (".", "..")]
        base = parts[-1] if parts else ""
        clean = re.sub(r'[<>:"/\\|?*]+', "_", base).strip(" .")
        if not clean or clean in (".", ".."):
            return "Provide a valid folder name." if lang == "en" else "একটি বৈধ ফোল্ডারের নাম বলুন।"

        parent_dir = os.path.abspath(resolve_folder_path(parent_folder))
        target_path = os.path.abspath(os.path.join(parent_dir, clean))
        if os.path.commonpath([parent_dir, target_path]) != parent_dir:
            return "Invalid folder path." if lang == "en" else "অবৈধ ফোল্ডার পাথ।"

        os.makedirs(target_path, exist_ok=True)
        if lang == "en":
            return f"Created folder '{clean}' in {parent_folder}."
        return f"{parent_folder} ফোল্ডারে '{clean}' ফোল্ডার তৈরি হয়েছে।"

    # ── Shared Organize & Restore (Desktop & Downloads) ───────────
    def _organize_dir(self, target_dir: str, log_path: str, missing_msg: str) -> tuple[int, str]:
        if not os.path.isdir(target_dir):
            return 0, missing_msg
        logs = self._read_log_file(log_path)
        moved = 0
        for file in os.listdir(target_dir):
            if file.lower() == "desktop.ini" or file.startswith("."):
                continue
            file_path = os.path.join(target_dir, file)
            if os.path.isfile(file_path):
                ext = file.rsplit(".", 1)[-1].lower() if "." in file else "misc"
                if ext in _SKIP_EXTENSIONS:
                    continue
                folder = os.path.join(target_dir, f"{ext}_files")
                os.makedirs(folder, exist_ok=True)
                new_path = self._unique_dest(folder, file)
                shutil.move(file_path, new_path)
                logs.append({
                    "file_name": os.path.basename(new_path),
                    "original_name": file,
                    "original_path": target_dir,
                    "moved_to": folder,
                })
                moved += 1
        self._write_log_file(log_path, logs)
        return moved, ""

    def _restore_dir(self, log_path: str) -> int:
        logs = self._read_log_file(log_path)
        restored = 0
        for entry in logs:
            src = os.path.join(entry["moved_to"], entry["file_name"])
            orig_name = entry.get("original_name", entry["file_name"])
            dst = self._unique_dest(entry["original_path"], orig_name)
            if os.path.exists(src):
                shutil.move(src, dst)
                restored += 1
        self._write_log_file(log_path, [])
        return restored

    def organize_desktop(self) -> str:
        desktop = _get_desktop_path()
        moved, err = self._organize_dir(desktop, FILE_LOG, "ডেস্কটপ ফোল্ডার খুঁজে পাওয়া যায়নি।")
        if err:
            return err
        return f"ডেস্কটপ গুছানো হয়েছে। {moved}টি ফাইল সরানো হয়েছে (shortcuts অক্ষত আছে)।"

    def restore_desktop(self) -> str:
        restored = self._restore_dir(FILE_LOG)
        return f"ডেস্কটপ আগের মত করা হয়েছে। {restored}টি ফাইল ফিরিয়ে আনা হয়েছে।"

    def organize_downloads(self, lang: str = "bn") -> str:
        dl = resolve_folder_path("downloads")
        missing = "Downloads folder not found." if lang == "en" else "ডাউনলোড ফোল্ডার খুঁজে পাওয়া যায়নি।"
        moved, err = self._organize_dir(dl, DOWNLOADS_FILE_LOG, missing)
        if err:
            return err
        if lang == "en":
            return f"Organized Downloads ({moved} files moved by extension)."
        return f"ডাউনলোড ফোল্ডার গুছানো হয়েছে ({moved}টি ফাইল সরানো হয়েছে)।"

    def restore_downloads(self, lang: str = "bn") -> str:
        restored = self._restore_dir(DOWNLOADS_FILE_LOG)
        if lang == "en":
            return f"Restored Downloads ({restored} files moved back)."
        return f"ডাউনলোড ফোল্ডার আগের মতো করা হয়েছে ({restored}টি ফাইল ফিরে এসেছে)।"
