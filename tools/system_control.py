# -*- coding: utf-8 -*-
"""
Algora 2.0 — System Control Tool (Zero-API, Shell-Safe)
App launching/closing, keyboard/mouse, system telemetry (CPU/RAM/Battery/IP),
brightness, window management, folder launcher, clipboard helpers.
"""

import ctypes
import datetime
import os
import platform
import re
import socket
import subprocess
import time

import psutil
import pyautogui

from config import SCREENSHOT_DIR

pyautogui.FAILSAFE = True
pyautogui.PAUSE = 0.08


def _desktop_dir() -> str:
    home = os.path.expanduser("~")
    onedrive_desk = os.path.join(home, "OneDrive", "Desktop")
    if os.path.isdir(onedrive_desk) and os.listdir(onedrive_desk):
        return onedrive_desk
    return os.path.join(home, "Desktop")


class SystemControl:

    # ── Time / Date ───────────────────────────────────────────────
    def get_time(self, lang: str = "bn") -> str:
        now = datetime.datetime.now()
        if lang == "en":
            return f"It's {now.strftime('%I:%M %p')}."
        return f"এখন {now.strftime('%I:%M')} বাজে।"

    def get_date(self, lang: str = "bn") -> str:
        now = datetime.datetime.now()
        if lang == "en":
            return f"Today is {now.strftime('%A, %d %B %Y')}."
        days_bn = ["সোমবার", "মঙ্গলবার", "বুধবার", "বৃহস্পতিবার", "শুক্রবার", "শনিবার", "রবিবার"]
        day = days_bn[now.weekday()]
        return f"আজকে {day}, {now.strftime('%d/%m/%Y')}।"

    # ── System Telemetry (0 API) ──────────────────────────────────
    def get_system_status(self, lang: str = "bn") -> str:
        cpu = psutil.cpu_percent(interval=0.2)
        mem = psutil.virtual_memory()
        disk = psutil.disk_usage(os.path.abspath(os.sep))
        ram_used = mem.used / (1024 ** 3)
        ram_tot = mem.total / (1024 ** 3)
        bat = psutil.sensors_battery()
        bat_part = ""
        if bat:
            plug = "Charging" if bat.power_plugged else "On battery"
            bat_part = f" | Battery: {bat.percent:.0f}% ({plug})"
        if lang == "en":
            return (
                f"CPU: {cpu:.0f}% | RAM: {ram_used:.1f}/{ram_tot:.1f} GB ({mem.percent:.0f}%) "
                f"| Disk: {disk.percent:.0f}%{bat_part}"
            )
        return (
            f"CPU: {cpu:.0f}%, RAM: {ram_used:.1f}/{ram_tot:.1f} GB ({mem.percent:.0f}%), "
            f"Disk: {disk.percent:.0f}%{bat_part}।"
        )

    def get_battery(self, lang: str = "bn") -> str:
        bat = psutil.sensors_battery()
        if not bat:
            return "Battery info unavailable on this PC." if lang == "en" else "এই পিসিতে ব্যাটারি তথ্য পাওয়া যায়নি।"
        if lang == "en":
            state = "charging" if bat.power_plugged else "discharging"
            return f"Battery is at {bat.percent:.0f}% ({state})."
        state_bn = "চার্জ হচ্ছে" if bat.power_plugged else "ব্যাটারিতে চলছে"
        return f"ব্যাটারি {bat.percent:.0f}% ({state_bn})।"

    def get_ip_info(self, lang: str = "bn") -> str:
        local_ip = "127.0.0.1"
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.settimeout(1.0)
            s.connect(("8.8.8.8", 80))
            local_ip = s.getsockname()[0]
            s.close()
        except Exception:
            try:
                local_ip = socket.gethostbyname(socket.gethostname())
            except Exception:
                pass
        if lang == "en":
            return f"Local IP: {local_ip}"
        return f"আপনার লোকাল IP: {local_ip}"

    # ── App Launch (Shell-safe, no os.system) ─────────────────────
    def open_app(self, app_name: str) -> str:
        """Open Windows app safely without shell=True and verify/focus window."""
        if not app_name:
            return "App name missing."

        name = app_name.strip()
        key = name.lower()

        # Direct executable / URI shortcuts
        direct_cmds: dict[str, list[str] | str] = {
            "notepad": ["notepad.exe"],
            "নোটপ্যাড": ["notepad.exe"],
            "calculator": ["calc.exe"],
            "calc": ["calc.exe"],
            "ক্যালকুলেটর": ["calc.exe"],
            "task_manager": ["taskmgr.exe"],
            "task manager": ["taskmgr.exe"],
            "টাস্ক ম্যানেজার": ["taskmgr.exe"],
            "cmd": ["cmd.exe"],
            "command prompt": ["cmd.exe"],
            "powershell": ["powershell.exe"],
            "file_explorer": ["explorer.exe"],
            "file explorer": ["explorer.exe"],
            "explorer": ["explorer.exe"],
            "paint": ["mspaint.exe"],
            "mspaint": ["mspaint.exe"],
            "snipping tool": ["SnippingTool.exe"],
            "snip": ["SnippingTool.exe"],
            "control panel": ["control.exe"],
            "vscode": ["cmd", "/c", "start", "", "code"],
            "vs code": ["cmd", "/c", "start", "", "code"],
            "code": ["cmd", "/c", "start", "", "code"],
            "settings": "ms-settings:",
            "camera": "microsoft.windows.camera:",
            "whatsapp": "whatsapp:",
        }

        expected_titles = {
            "notepad": ["Notepad", "Untitled"],
            "নোটপ্যাড": ["Notepad", "Untitled"],
            "calculator": ["Calculator"],
            "calc": ["Calculator"],
            "ক্যালকুলেটর": ["Calculator"],
            "task_manager": ["Task Manager"],
            "task manager": ["Task Manager"],
            "টাস্ক ম্যানেজার": ["Task Manager"],
            "file_explorer": ["File Explorer", "This PC", "Home"],
            "file explorer": ["File Explorer", "This PC", "Home"],
            "explorer": ["File Explorer", "This PC", "Home"],
            "paint": ["Paint"],
            "mspaint": ["Paint"],
            "vscode": ["Visual Studio Code"],
            "vs code": ["Visual Studio Code"],
            "code": ["Visual Studio Code"],
            "whatsapp": ["WhatsApp"],
        }

        shortcut = direct_cmds.get(key)
        if shortcut is not None:
            try:
                if isinstance(shortcut, str):
                    os.startfile(shortcut)
                else:
                    subprocess.Popen(
                        shortcut,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0)
                        if shortcut[0] in ("cmd.exe", "powershell.exe")
                        else 0,
                    )
                time.sleep(0.5)
                try:
                    from tools.window_manager import focus_window, wait_for_window

                    exp = expected_titles.get(key, [name])
                    w = wait_for_window(exp, timeout=3.5)
                    if w:
                        focus_window(w)
                except Exception:
                    pass
                return f"{name} opened."
            except Exception:
                # Fall through to Start menu search
                pass

        # Fallback: Windows Start menu launch
        pyautogui.press("win")
        time.sleep(0.75)
        pyautogui.typewrite(name, interval=0.04)
        time.sleep(0.9)
        pyautogui.press("enter")

        try:
            from tools.window_manager import focus_window, wait_for_window

            candidates = expected_titles.get(key, [name, name.title(), name.upper()])
            w = wait_for_window(candidates, timeout=6.5)
            if w:
                focus_window(w)
                return f"{name} opened."
        except Exception:
            pass

        return f"Opening: {name}"

    def close_app(self, app_name: str = None) -> str:
        """Close app gracefully via window manager, then taskkill (never closes Algora)."""
        if not app_name:
            return "App name missing for close."

        name = app_name.strip().lower()
        if "algora" in name:
            return "Cannot close Algora itself."

        try:
            from tools.window_manager import close_window, find_window

            w = find_window(name)
            if w and "algora" not in w.title.lower():
                if close_window(w):
                    return f"{name} closed."
        except Exception:
            pass

        exe_map = {
            "whatsapp": "WhatsApp.exe",
            "spotify": "Spotify.exe",
            "notepad": "notepad.exe",
            "calculator": "CalculatorApp.exe",
            "calc": "CalculatorApp.exe",
            "chrome": "chrome.exe",
            "edge": "msedge.exe",
            "firefox": "firefox.exe",
            "brave": "brave.exe",
            "vscode": "Code.exe",
            "code": "Code.exe",
            "vs code": "Code.exe",
            "discord": "Discord.exe",
            "telegram": "Telegram.exe",
            "messenger": "Messenger.exe",
            "word": "WINWORD.EXE",
            "excel": "EXCEL.EXE",
            "powerpoint": "POWERPNT.EXE",
            "task manager": "Taskmgr.exe",
            "file explorer": "explorer.exe",
            "paint": "mspaint.exe",
            "vlc": "vlc.exe",
            "obsidian": "Obsidian.exe",
            "cmd": "cmd.exe",
            "powershell": "powershell.exe",
        }

        exe = exe_map.get(name)
        candidates = [exe] if exe else [f"{name}.exe"]
        if name in ("calculator", "calc"):
            candidates.append("Calculator.exe")

        for target_exe in candidates:
            if not target_exe:
                continue
            try:
                res = subprocess.run(
                    ["taskkill", "/F", "/IM", target_exe],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=5,
                )
                if res.returncode == 0:
                    return f"{app_name} closed."
            except Exception:
                pass
        return f"{app_name} বন্ধ করার চেষ্টা করেছি।"

    # ── Folders & Clipboard ───────────────────────────────────────
    def open_folder(self, folder_key: str) -> str:
        home = os.path.expanduser("~")
        folders = {
            "desktop": _desktop_dir(),
            "downloads": os.path.join(home, "Downloads"),
            "documents": os.path.join(home, "Documents"),
            "pictures": os.path.join(home, "Pictures"),
            "screenshots": SCREENSHOT_DIR,
            "music": os.path.join(home, "Music"),
            "videos": os.path.join(home, "Videos"),
        }
        path = folders.get(folder_key.lower().strip())
        if path and os.path.exists(path):
            os.startfile(path)
            return f"{folder_key} folder খুলে দিলাম!"
        return f"'{folder_key}' folder খুঁজে পাইনি।"

    def read_clipboard(self, lang: str = "bn") -> str:
        try:
            import pyperclip

            txt = pyperclip.paste() or ""
            if not txt.strip():
                return "Clipboard is empty." if lang == "en" else "Clipboard খালি আছে।"
            preview = txt[:300] + ("…" if len(txt) > 300 else "")
            return f"Clipboard:\n{preview}"
        except Exception as e:
            return f"Clipboard error: {e}"

    def clear_clipboard(self, lang: str = "bn") -> str:
        try:
            import pyperclip

            pyperclip.copy("")
            return "Clipboard cleared." if lang == "en" else "Clipboard খালি করে দিলাম!"
        except Exception as e:
            return f"Clipboard error: {e}"

    # ── Window & Desktop helpers ──────────────────────────────────
    def show_desktop(self) -> str:
        pyautogui.hotkey("win", "d")
        return "Desktop দেখাচ্ছি!"

    def switch_window(self) -> str:
        pyautogui.hotkey("alt", "tab")
        return "Window পরিবর্তন করলাম!"

    def minimize_active(self) -> str:
        pyautogui.hotkey("win", "down")
        return "Window minimize করলাম!"

    def maximize_active(self) -> str:
        pyautogui.hotkey("win", "up")
        return "Window maximize করলাম!"

    def close_active_window(self) -> str:
        try:
            from tools.window_manager import get_active_window_title

            if "algora" in get_active_window_title().lower():
                return "Algora নিজেকে বন্ধ করবে না।"
        except Exception:
            pass
        pyautogui.hotkey("alt", "f4")
        return "Active window বন্ধ করেছি!"

    # ── Screenshot ────────────────────────────────────────────────
    def screenshot(self) -> str:
        os.makedirs(SCREENSHOT_DIR, exist_ok=True)
        ts = time.strftime("%Y%m%d_%H%M%S")
        path = os.path.join(SCREENSHOT_DIR, f"algora_{ts}.png")
        img = pyautogui.screenshot()
        img.save(path)
        return f"স্ক্রিনশট সেভ হয়েছে: {path}"

    # ── Scroll ────────────────────────────────────────────────────
    def scroll_up(self, amount: int = 5) -> str:
        pyautogui.scroll(amount * 100)
        return "উপরে স্ক্রল করা হয়েছে।"

    def scroll_down(self, amount: int = 5) -> str:
        pyautogui.scroll(-amount * 100)
        return "নিচে স্ক্রল করা হয়েছে।"

    def scroll_top(self) -> str:
        pyautogui.hotkey("ctrl", "Home")
        return "একদম উপরে চলে গেছি।"

    def scroll_bottom(self) -> str:
        pyautogui.hotkey("ctrl", "End")
        return "একদম নিচে চলে গেছি।"

    # ── Keyboard ──────────────────────────────────────────────────
    def type_text(self, text: str) -> str:
        """Type text reliably (clipboard paste for Unicode/Bangla, typewrite for ASCII)."""
        if " " in text:
            parts = text.split()
            single_chars = [p for p in parts if len(p) <= 2 and p not in (".", "-", "_")]
            if len(single_chars) >= 3 and len(single_chars) >= len(parts) * 0.7:
                text = "".join(parts)

        has_unicode = any(ord(c) > 127 for c in text)
        if has_unicode:
            try:
                import pyperclip

                try:
                    saved = pyperclip.paste()
                except Exception:
                    saved = None
                pyperclip.copy(text)
                time.sleep(0.15)
                pyautogui.hotkey("ctrl", "v")
                time.sleep(0.2)
                if saved is not None:
                    try:
                        pyperclip.copy(saved)
                    except Exception:
                        pass
                return f"Pasted: {text[:40]}"
            except Exception:
                pass

        pyautogui.typewrite(text, interval=0.04)
        return f"Typed: {text}"

    def press_enter(self) -> str:
        pyautogui.press("enter")
        return "Enter চাপা হয়েছে।"

    def press_backspace(self) -> str:
        pyautogui.press("backspace")
        return "Backspace চাপা হয়েছে।"

    def copy(self) -> str:
        pyautogui.hotkey("ctrl", "c")
        return "কপি করা হয়েছে।"

    def paste(self) -> str:
        pyautogui.hotkey("ctrl", "v")
        return "পেস্ট করা হয়েছে।"

    def select_all(self) -> str:
        pyautogui.hotkey("ctrl", "a")
        return "সব সিলেক্ট করা হয়েছে।"

    def undo(self) -> str:
        pyautogui.hotkey("ctrl", "z")
        return "আনডু করা হয়েছে।"

    def redo(self, lang: str = "bn") -> str:
        pyautogui.hotkey("ctrl", "y")
        return "Redone." if lang == "en" else "রিডু করা হয়েছে।"

    def cut(self, lang: str = "bn") -> str:
        pyautogui.hotkey("ctrl", "x")
        return "Cut." if lang == "en" else "কাট করা হয়েছে।"

    def save_file(self, lang: str = "bn") -> str:
        pyautogui.hotkey("ctrl", "s")
        return "Saved." if lang == "en" else "সেভ করা হয়েছে।"

    def print_page(self, lang: str = "bn") -> str:
        pyautogui.hotkey("ctrl", "p")
        return "Print dialog opened." if lang == "en" else "প্রিন্ট ডায়ালগ খোলা হয়েছে।"

    def find_in_page(self, query: str = "", lang: str = "bn") -> str:
        pyautogui.hotkey("ctrl", "f")
        if query and query.strip():
            time.sleep(0.25)
            self.type_text(query.strip())
            return f"Searching for '{query.strip()}'." if lang == "en" else f"'{query.strip()}' খোঁজা হচ্ছে।"
        return "Find bar opened." if lang == "en" else "ফাইন্ড বার খোলা হয়েছে।"

    def open_clipboard_history(self, lang: str = "bn") -> str:
        pyautogui.hotkey("win", "v")
        return "Clipboard history opened." if lang == "en" else "ক্লিপবোর্ড হিস্ট্রি খোলা হয়েছে।"

    def zoom_reset(self, lang: str = "bn") -> str:
        pyautogui.hotkey("ctrl", "0")
        return "Zoom reset." if lang == "en" else "জুম রিসেট করা হয়েছে।"

    # ── Window Snapping & Virtual Desktops ────────────────────────
    def snap_window(self, side: str = "left", lang: str = "bn") -> str:
        s = (side or "left").strip().lower()
        key = "right" if s == "right" else "left"
        pyautogui.hotkey("win", key)
        if lang == "en":
            return f"Window snapped {key}."
        return "উইন্ডো ডানে সেট করা হয়েছে।" if key == "right" else "উইন্ডো বামে সেট করা হয়েছে।"

    def new_virtual_desktop(self, lang: str = "bn") -> str:
        pyautogui.hotkey("win", "ctrl", "d")
        return "New virtual desktop created." if lang == "en" else "নতুন ভার্চুয়াল ডেস্কটপ তৈরি হয়েছে।"

    def close_virtual_desktop(self, lang: str = "bn") -> str:
        pyautogui.hotkey("win", "ctrl", "f4")
        return "Virtual desktop closed." if lang == "en" else "ভার্চুয়াল ডেস্কটপ বন্ধ করা হয়েছে।"

    def switch_virtual_desktop(self, direction: str = "next", lang: str = "bn") -> str:
        d = (direction or "next").strip().lower()
        key = "left" if d in ("prev", "previous", "left", "আগের") else "right"
        pyautogui.hotkey("win", "ctrl", key)
        return "Switched desktop." if lang == "en" else "ডেস্কটপ পরিবর্তন করা হয়েছে।"

    # ── Volume & Media & Brightness ───────────────────────────────
    def volume_up(self, steps: int = 5) -> str:
        for _ in range(steps):
            pyautogui.press("volumeup")
        return "ভলিউম বাড়ানো হয়েছে।"

    def volume_down(self, steps: int = 5) -> str:
        for _ in range(steps):
            pyautogui.press("volumedown")
        return "ভলিউম কমানো হয়েছে।"

    def set_volume_percent(self, pct: int, lang: str = "bn") -> str:
        """Set Windows master volume approximately via fast keybd_event step calibration (0-100)."""
        val = max(0, min(100, int(pct)))
        steps_up = round(val / 2)
        try:
            user32 = getattr(getattr(ctypes, "windll", None), "user32", None)
            if user32 is not None:
                VK_VOLUME_DOWN = 0xAE
                VK_VOLUME_UP = 0xAF
                KEYEVENTF_KEYUP = 0x0002
                for _ in range(50):
                    user32.keybd_event(VK_VOLUME_DOWN, 0, 0, 0)
                    user32.keybd_event(VK_VOLUME_DOWN, 0, KEYEVENTF_KEYUP, 0)
                    time.sleep(0.002)
                for _ in range(steps_up):
                    user32.keybd_event(VK_VOLUME_UP, 0, 0, 0)
                    user32.keybd_event(VK_VOLUME_UP, 0, KEYEVENTF_KEYUP, 0)
                    time.sleep(0.002)
                return f"Volume set to {val}%." if lang == "en" else f"ভলিউম {val}% সেট করা হয়েছে।"
        except Exception:
            pass
        return "Volume adjustment applied." if lang == "en" else "ভলিউম সেট করা হয়েছে।"

    def mute(self) -> str:
        pyautogui.press("volumemute")
        return "মিউট করা হয়েছে।"

    def play_pause(self) -> str:
        pyautogui.press("playpause")
        return "Play/Pause করা হয়েছে।"

    def media_next(self) -> str:
        pyautogui.press("nexttrack")
        return "পরের ট্র্যাক!"

    def media_prev(self) -> str:
        pyautogui.press("prevtrack")
        return "আগের ট্র্যাক!"

    def set_brightness(self, delta: int = 15, absolute: int | None = None) -> str:
        """Adjust or set screen brightness via PowerShell WMI (0-100)."""
        if absolute is not None:
            lvl = max(5, min(100, int(absolute)))
            ps = (
                f"(Get-WmiObject -Namespace root/WMI -Class WmiMonitorBrightnessMethods)"
                f".WmiSetBrightness(1,{lvl})"
            )
        else:
            ps = (
                f"$cur=(Get-WmiObject -Namespace root/WMI -Class WmiMonitorBrightness).CurrentBrightness;"
                f"$nxt=[Math]::Max(5,[Math]::Min(100,$cur+({int(delta)})));"
                f"(Get-WmiObject -Namespace root/WMI -Class WmiMonitorBrightnessMethods).WmiSetBrightness(1,$nxt);"
                f"Write-Output $nxt"
            )
        try:
            res = subprocess.run(
                ["powershell", "-NoProfile", "-Command", ps],
                capture_output=True,
                text=True,
                timeout=4,
            )
            if res.returncode == 0:
                out = res.stdout.strip()
                val = out if out else (str(absolute) if absolute is not None else "updated")
                return f"Brightness: {val}%"
        except Exception:
            pass
        return "এই ডিসপ্লেতে brightness পরিবর্তন করা যায়নি।"

    # ── Diagnostics, Disks, Processes & Network Telemetry ─────────
    def get_disk_space(self, lang: str = "bn") -> str:
        lines: list[str] = []
        seen_devs: set[str] = set()
        for part in psutil.disk_partitions(all=False):
            if "cdrom" in (part.opts or "").lower() or not part.mountpoint:
                continue
            if part.mountpoint in seen_devs:
                continue
            try:
                usage = psutil.disk_usage(part.mountpoint)
            except Exception:
                continue
            seen_devs.add(part.mountpoint)
            free_gb = usage.free / (1024 ** 3)
            tot_gb = usage.total / (1024 ** 3)
            lines.append(f"{part.mountpoint.rstrip(os.sep)} {free_gb:.1f}/{tot_gb:.1f} GB free ({usage.percent:.0f}% used)")
        if not lines:
            return "No disk info available." if lang == "en" else "ডিস্কের তথ্য পাওয়া যায়নি।"
        hdr = "Disk Storage:" if lang == "en" else "ডিস্ক স্টোরেজ:"
        return hdr + " " + " | ".join(lines)

    def get_top_processes(self, by: str = "ram", limit: int = 5, lang: str = "bn") -> str:
        """Summarize top running processes grouped by app name."""
        agg_mem: dict[str, float] = {}
        agg_cpu: dict[str, float] = {}
        for proc in psutil.process_iter(["name", "memory_info", "cpu_percent"]):
            try:
                name = (proc.info.get("name") or "").strip()
                if not name or name.lower() in ("system idle process", "idle"):
                    continue
                mem_mb = ((proc.info.get("memory_info").rss) / (1024 ** 2)) if proc.info.get("memory_info") else 0.0
                cpu_p = float(proc.info.get("cpu_percent") or 0.0)
                agg_mem[name] = agg_mem.get(name, 0.0) + mem_mb
                agg_cpu[name] = agg_cpu.get(name, 0.0) + cpu_p
            except Exception:
                continue
        if not agg_mem:
            return "Could not list running apps." if lang == "en" else "চলমান অ্যাপের তালিকা আনা যায়নি।"
        sort_map = agg_cpu if by == "cpu" else agg_mem
        top = sorted(sort_map.keys(), key=lambda n: sort_map[n], reverse=True)[: max(1, min(10, limit))]
        items = [f"{n} ({agg_mem[n]:.0f} MB)" for n in top]
        if lang == "en":
            return f"Top running apps: {', '.join(items)}."
        return f"বেশি মেমোরি ব্যবহারকারী অ্যাপ: {', '.join(items)}।"

    def get_uptime(self, lang: str = "bn") -> str:
        up_sec = max(0, int(time.time() - psutil.boot_time()))
        days, rem = divmod(up_sec, 86400)
        hrs, rem = divmod(rem, 3600)
        mins = rem // 60
        if lang == "en":
            d_part = f"{days}d " if days else ""
            return f"PC uptime: {d_part}{hrs}h {mins}m."
        d_bn = f"{days} দিন " if days else ""
        return f"পিসি চালু আছে: {d_bn}{hrs} ঘণ্টা {mins} মিনিট ধরে।"

    def get_pc_specs(self, lang: str = "bn") -> str:
        os_str = f"{platform.system()} {platform.release()}"
        cpu_name = (platform.processor() or "").strip()
        phys = psutil.cpu_count(logical=False) or "?"
        logi = psutil.cpu_count(logical=True) or "?"
        ram_gb = psutil.virtual_memory().total / (1024 ** 3)
        gpu_name = ""
        try:
            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            res = subprocess.run(
                [
                    "powershell",
                    "-NoProfile",
                    "-Command",
                    "(Get-CimInstance Win32_VideoController | Select-Object -ExpandProperty Name) -join ', '",
                ],
                capture_output=True,
                text=True,
                timeout=3,
                creationflags=flags,
            )
            if res.returncode == 0 and res.stdout.strip():
                gpu_name = res.stdout.strip()
        except Exception:
            pass
        gpu_part = f" | GPU: {gpu_name}" if gpu_name else ""
        cpu_lbl = cpu_name or "CPU"
        if lang == "en":
            return f"OS: {os_str} | {cpu_lbl} ({phys}C/{logi}T) | RAM: {ram_gb:.1f} GB{gpu_part}"
        return f"সিস্টেম: {os_str} | {cpu_lbl} ({phys} কোর/{logi} থ্রেড) | RAM: {ram_gb:.1f} GB{gpu_part}।"

    def get_wifi_info(self, lang: str = "bn") -> str:
        try:
            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            res = subprocess.run(
                ["netsh", "wlan", "show", "interfaces"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=4,
                creationflags=flags,
            )
            out = res.stdout or ""
            m_ssid = re.search(r"^\s*SSID\s*:\s*(.+)$", out, re.MULTILINE)
            m_sig = re.search(r"^\s*Signal\s*:\s*(.+)$", out, re.MULTILINE)
            m_state = re.search(r"^\s*State\s*:\s*(.+)$", out, re.MULTILINE)
            if m_ssid:
                ssid = m_ssid.group(1).strip()
                sig = m_sig.group(1).strip() if m_sig else "?"
                if lang == "en":
                    return f"Connected to Wi-Fi '{ssid}' (Signal: {sig})."
                return f"সংযুক্ত Wi-Fi: '{ssid}' (সিগন্যাল: {sig})।"
            if m_state and "disconnected" in m_state.group(1).lower():
                return "Wi-Fi is disconnected." if lang == "en" else "Wi-Fi সংযুক্ত নেই।"
        except Exception:
            pass
        return "Wi-Fi details unavailable." if lang == "en" else "Wi-Fi তথ্য পাওয়া যায়নি।"

    def check_internet(self, lang: str = "bn") -> str:
        t0 = time.monotonic()
        try:
            sock = socket.create_connection(("1.1.1.1", 443), timeout=3.0)
            sock.close()
            ms = int((time.monotonic() - t0) * 1000)
            if lang == "en":
                return f"Internet is online (latency ~{ms} ms)."
            return f"ইন্টারনেট সংযোগ সচল আছে (লেটেন্সি ~{ms} ms)।"
        except Exception:
            return "No internet connection detected." if lang == "en" else "ইন্টারনেট সংযোগ পাওয়া যাচ্ছে না।"

    def get_public_ip(self, lang: str = "bn") -> str:
        local_ip_msg = self.get_ip_info(lang=lang)
        try:
            import httpx
            r = httpx.get("https://api.ipify.org", params={"format": "json"}, timeout=4.0)
            r.raise_for_status()
            pub = (r.json() or {}).get("ip", "")
            if pub:
                if lang == "en":
                    return f"Public IP: {pub} | {local_ip_msg}"
                return f"পাবলিক IP: {pub} | {local_ip_msg}"
        except Exception:
            pass
        return local_ip_msg

    # ── Windows Quick Settings, Theme & Recycle Bin ───────────────
    def open_windows_setting(self, page: str, lang: str = "bn") -> str:
        uri_map = {
            "wifi": "ms-settings:network-wifi",
            "bluetooth": "ms-settings:bluetooth",
            "sound": "ms-settings:sound",
            "display": "ms-settings:display",
            "nightlight": "ms-settings:nightlight",
            "updates": "ms-settings:windowsupdate",
            "storage": "ms-settings:storagesense",
            "apps": "ms-settings:appsfeatures",
            "startup": "ms-settings:startupapps",
        }
        uri = uri_map.get((page or "").strip().lower(), "ms-settings:")
        try:
            os.startfile(uri)
            return f"Opened {page} settings." if lang == "en" else f"{page} সেটিংস খোলা হয়েছে।"
        except Exception as e:
            return f"Could not open settings: {e}"

    def set_windows_theme(self, mode: str = "dark", lang: str = "bn") -> str:
        """Toggle Windows Apps & System theme via HKCU Personalize registry keys."""
        is_light = 1 if (mode or "dark").strip().lower() == "light" else 0
        try:
            import winreg
            key_path = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path, 0, winreg.KEY_SET_VALUE) as k:
                winreg.SetValueEx(k, "AppsUseLightTheme", 0, winreg.REG_DWORD, is_light)
                winreg.SetValueEx(k, "SystemUsesLightTheme", 0, winreg.REG_DWORD, is_light)
            try:
                user32 = getattr(getattr(ctypes, "windll", None), "user32", None)
                if user32 is not None:
                    user32.SendMessageTimeoutW(0xFFFF, 0x001A, 0, "ImmersiveColorSet", 0x0002, 1000, None)
            except Exception:
                pass
            lbl_en = "Light" if is_light else "Dark"
            lbl_bn = "লাইট" if is_light else "ডার্ক"
            return f"Windows {lbl_en} mode enabled." if lang == "en" else f"Windows {lbl_bn} মোড চালু করা হয়েছে।"
        except Exception as e:
            return f"Could not change Windows theme: {e}" if lang == "en" else f"থিম পরিবর্তন করা যায়নি: {e}"

    def open_recycle_bin(self, lang: str = "bn") -> str:
        try:
            subprocess.Popen(["explorer.exe", "shell:RecycleBinFolder"])
            return "Recycle Bin opened." if lang == "en" else "রিসাইকেল বিন খোলা হয়েছে।"
        except Exception as e:
            return f"Could not open Recycle Bin: {e}"

    def empty_recycle_bin(self, lang: str = "bn") -> str:
        """Empty Recycle Bin silently (MUST only be called after user confirmation)."""
        try:
            shell32 = getattr(getattr(ctypes, "windll", None), "shell32", None)
            if shell32 is not None:
                # SHERB_NOCONFIRMATION (1) | SHERB_NOPROGRESSUI (2) | SHERB_NOSOUND (4) = 0x07
                shell32.SHEmptyRecycleBinW(None, None, 0x07)
                return "Recycle Bin emptied." if lang == "en" else "রিসাইকেল বিন খালি করা হয়েছে।"
        except Exception:
            pass
        return "Could not empty Recycle Bin." if lang == "en" else "রিসাইকেল বিন খালি করা যায়নি।"

    # ── System Power (Shell-safe) ─────────────────────────────────
    def schedule_shutdown(self, seconds: int, restart: bool = False, lang: str = "bn") -> str:
        secs = max(5, min(86400, int(seconds)))
        flag = "/r" if restart else "/s"
        try:
            res = subprocess.run(
                ["shutdown", flag, "/t", str(secs)],
                capture_output=True,
                text=True,
                timeout=4,
            )
            if res.returncode != 0:
                err = (res.stderr or res.stdout or "").strip()
                return f"Could not schedule power action: {err}" if lang == "en" else "শিডিউল করা যায়নি (আগে থেকেই একটি টাইমার থাকতে পারে)।"
            mins = max(1, round(secs / 60))
            act_en = "restart" if restart else "shutdown"
            act_bn = "রিস্টার্ট" if restart else "শাটডাউন"
            return (
                f"PC {act_en} scheduled in {mins} minute(s)."
                if lang == "en"
                else f"পিসি {mins} মিনিট পর {act_bn} হবে।"
            )
        except Exception as e:
            return f"Power schedule error: {e}"

    def cancel_shutdown(self, lang: str = "bn") -> str:
        try:
            res = subprocess.run(
                ["shutdown", "/a"],
                capture_output=True,
                text=True,
                timeout=4,
            )
            if res.returncode == 0:
                return "Scheduled shutdown cancelled." if lang == "en" else "নির্ধারিত শাটডাউন বাতিল করা হয়েছে।"
            return "No active scheduled shutdown." if lang == "en" else "কোনো নির্ধারিত শাটডাউন চালু নেই।"
        except Exception as e:
            return f"Cancel shutdown failed: {e}"

    def shutdown(self) -> str:
        subprocess.Popen(["shutdown", "/s", "/t", "5"])
        return "৫ সেকেন্ডের মধ্যে কম্পিউটার বন্ধ হবে।"

    def restart(self) -> str:
        subprocess.Popen(["shutdown", "/r", "/t", "5"])
        return "৫ সেকেন্ডের মধ্যে রিস্টার্ট হবে।"

    def sleep(self) -> str:
        subprocess.Popen(["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"])
        return "কম্পিউটার ঘুমাচ্ছে।"

    def lock(self) -> str:
        subprocess.Popen(["rundll32.exe", "user32.dll,LockWorkStation"])
        return "কম্পিউটার লক করা হয়েছে।"
