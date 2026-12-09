# -*- coding: utf-8 -*-
"""
Algora 2.0 — Notification Monitor
Windows notification history পড়ে নতুন message detect করে।
Background thread এ চলে।
"""

import threading
import time
import subprocess
import re
from utils.logger import log


class NotificationMonitor:
    """
    Windows 10/11 এর notification toast monitor।
    PowerShell দিয়ে notification history পড়ে।
    """

    CHECK_INTERVAL = 15  # seconds
    APPS_TO_WATCH = [
        "whatsapp", "messenger", "telegram",
        "facebook", "instagram", "gmail",
        "discord", "slack", "teams",
        "sms", "message", "mail"
    ]

    def __init__(self, callback):
        """
        callback: function(app_name, sender, message) — নতুন notification এলে call হবে
        """
        self.callback = callback
        self._seen = set()
        self._running = False
        self._thread = None

    def start(self):
        self._running = True
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()
        log("Notification monitor started.")

    def stop(self):
        self._running = False
        log("Notification monitor stopped.")

    def _loop(self):
        while self._running:
            try:
                self._check()
            except Exception as e:
                log(f"[Notifier] {e}", "ERROR")
            time.sleep(self.CHECK_INTERVAL)

    def _check(self):
        """PowerShell দিয়ে Windows notification history পড়ো।"""
        ps_script = r"""
$notifications = @()
try {
    $path = "$env:LOCALAPPDATA\Microsoft\Windows\Notifications\wpndatabase.db"
    if (Test-Path $path) {
        Add-Type -AssemblyName System.Data
        $conn = New-Object System.Data.SQLite.SQLiteConnection
        # SQLite not available via PS directly, use alternative
    }
} catch {}

# Alternative: Read from Action Center via COM
try {
    [Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null
    $apps = [Windows.UI.Notifications.ToastNotificationManager]::GetDefault().GetHistory().GetHistory()
    foreach ($n in $apps) {
        $content = $n.Content.GetXml()
        Write-Output "NOTIF:$content"
    }
} catch {
    Write-Output "NO_NOTIF"
}
"""
        # Simpler approach: watch for window title changes of messaging apps
        self._check_window_titles()

    def _check_window_titles(self):
        """
        Messaging app window title এ unread count দেখায়।
        e.g. "WhatsApp (3)" → 3 unread messages
        """
        try:
            result = subprocess.run(
                ["powershell", "-Command",
                 "Get-Process | Where-Object {$_.MainWindowTitle -ne ''} | Select-Object ProcessName, MainWindowTitle | ConvertTo-Json"],
                capture_output=True, text=True, timeout=5
            )
            if result.returncode != 0:
                return

            import json
            processes = json.loads(result.stdout or "[]")
            if isinstance(processes, dict):
                processes = [processes]

            for proc in processes:
                name = proc.get("ProcessName", "").lower()
                title = proc.get("MainWindowTitle", "")

                if not title:
                    continue

                # Check if it's a messaging app
                for app in self.APPS_TO_WATCH:
                    if app in name or app in title.lower():
                        # Look for unread count pattern: "(3)" or "3 new"
                        match = re.search(r'\((\d+)\)', title)
                        if match:
                            count = int(match.group(1))
                            key = f"{name}:{count}"
                            if key not in self._seen:
                                self._seen.add(key)
                                # Remove old keys for same app
                                self._seen = {k for k in self._seen
                                              if not k.startswith(f"{name}:")}
                                self._seen.add(key)
                                self.callback(name, title, count)
        except Exception as e:
            log(f"[Window check] {e}", "DEBUG")
