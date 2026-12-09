# -*- coding: utf-8 -*-
"""
A.L.G.O.R.A 2.0 -- Silent GitHub Releases Auto-Updater & In-Place Windows Installer (Zero Emojis)
Supports:
  - Semantic version comparison (`v2.1` / `2.0.1` vs `2.0.0`)
  - Setup `.exe` + `SHA256SUMS.txt` asset selection from GitHub Releases
  - Atomic background `.part` download + SHA-256 verification + local cache reuse
  - Detached Windows Inno Setup in-place launch (`/SILENT /CLOSEAPPLICATIONS /RESTARTAPPLICATIONS /NORESTART`)
"""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import os
import re
import subprocess
import sys

import httpx

from config import APP_VERSION, GITHUB_REPO_NAME, GITHUB_REPO_OWNER, UPDATES_DIR
from utils.logger import log

RELEASES_PAGE_URL = f"https://github.com/{GITHUB_REPO_OWNER}/{GITHUB_REPO_NAME}/releases"
LATEST_RELEASE_API_URL = (
    f"https://api.github.com/repos/{GITHUB_REPO_OWNER}/{GITHUB_REPO_NAME}/releases/latest"
)
_SHA256_LINE_RE = re.compile(r"^\s*([a-fA-F0-9]{64})\s+\*?(.+?)\s*$")
_DEFAULT_MIN_SETUP_BYTES = 1024 * 1024


@dataclass
class UpdateInfo:
    current_version: str
    latest_version: str
    tag_name: str
    release_title: str
    notes: str
    setup_url: str
    setup_name: str
    setup_size: int
    sha256_url: str
    expected_sha256: str
    release_page_url: str
    local_setup_path: str = ""
    sha256_verified: bool = False


def parse_version_parts(raw: str) -> tuple[int, ...]:
    """Parse semantic version string like 'v2.1.0+1' into integer tuple (2, 1, 0)."""
    cleaned = str(raw or "").strip()
    if cleaned[:1].lower() == "v":
        cleaned = cleaned[1:]
    cleaned = cleaned.split("+", 1)[0].split("-", 1)[0].strip()
    if not cleaned:
        return (0,)
    parts: list[int] = []
    for seg in cleaned.split("."):
        digits = re.match(r"^(\d+)", seg.strip())
        parts.append(int(digits.group(1)) if digits else 0)
    return tuple(parts) or (0,)


def is_newer_version(latest_raw: str, current_raw: str) -> bool:
    """Return True strictly when latest_raw is semantically higher than current_raw."""
    latest = parse_version_parts(latest_raw)
    current = parse_version_parts(current_raw)
    max_len = max(len(latest), len(current))
    for i in range(max_len):
        lv = latest[i] if i < len(latest) else 0
        cv = current[i] if i < len(current) else 0
        if lv > cv:
            return True
        if lv < cv:
            return False
    return False


def select_release_assets(assets: list[dict]) -> tuple[str, str, int, str]:
    """Pick preferred Windows Setup .exe URL/name/size plus SHA256SUMS.txt URL."""
    setup_pref: tuple[str, str, int] | None = None
    first_exe: tuple[str, str, int] | None = None
    sha_url = ""

    for asset in assets or ():
        if not isinstance(asset, dict):
            continue
        url = str(asset.get("browser_download_url") or "").strip()
        name = str(asset.get("name") or "").strip()
        try:
            size = int(asset.get("size") or 0)
        except (TypeError, ValueError):
            size = 0
        low_name = name.lower()
        low_url = url.lower()

        if low_name == "sha256sums.txt" or low_url.endswith("/sha256sums.txt"):
            if not sha_url:
                sha_url = url
            continue

        if low_name.endswith(".exe") or low_url.endswith(".exe"):
            if first_exe is None:
                first_exe = (url, name or os.path.basename(url), size)
            if "setup" in low_name or "installer" in low_name:
                if setup_pref is None:
                    setup_pref = (url, name or os.path.basename(url), size)

    chosen = setup_pref or first_exe or ("", "", 0)
    return chosen[0], chosen[1], chosen[2], sha_url


def parse_sha256sums(text: str, filename: str) -> str:
    """Return lowercase SHA-256 hex digest matching filename from SHA256SUMS.txt content."""
    target = os.path.basename(str(filename or "").strip()).lower()
    if not text or not target:
        return ""
    for line in str(text).splitlines():
        m = _SHA256_LINE_RE.match(line)
        if not m:
            continue
        digest, entry_name = m.group(1).lower(), os.path.basename(m.group(2).strip()).lower()
        if entry_name == target:
            return digest
    return ""


def parse_release_payload(data: dict, current_version: str = APP_VERSION) -> UpdateInfo | None:
    """Parse GitHub Release JSON payload and return UpdateInfo only if newer than current_version."""
    if not isinstance(data, dict):
        return None
    if data.get("draft") or data.get("prerelease"):
        return None

    tag_name = str(data.get("tag_name") or "0.0.0").strip()
    latest_version = tag_name[1:] if tag_name[:1].lower() == "v" else tag_name
    if not is_newer_version(latest_version, current_version):
        return None

    release_title = str(data.get("name") or tag_name).strip()
    notes = str(data.get("body") or "Improvements and stability fixes included.").strip()
    release_page_url = str(data.get("html_url") or RELEASES_PAGE_URL).strip()
    assets = data.get("assets") if isinstance(data.get("assets"), list) else []
    setup_url, setup_name, setup_size, sha256_url = select_release_assets(assets)

    return UpdateInfo(
        current_version=str(current_version),
        latest_version=latest_version,
        tag_name=tag_name,
        release_title=release_title,
        notes=notes,
        setup_url=setup_url,
        setup_name=setup_name,
        setup_size=setup_size,
        sha256_url=sha256_url,
        expected_sha256="",
        release_page_url=release_page_url,
    )


def _default_http_get(url: str, headers: dict, timeout: float):
    return httpx.get(url, headers=headers, timeout=timeout, follow_redirects=True)


def fetch_latest_update(
    current_version: str = APP_VERSION,
    timeout: float = 12.0,
    http_get=None,
) -> tuple[UpdateInfo | None, str]:
    """Check GitHub Releases API quietly. Returns (UpdateInfo | None, status_code)."""
    getter = http_get or _default_http_get
    headers = {
        "Accept": "application/vnd.github.v3+json",
        "User-Agent": f"ALGORA/{current_version}",
    }
    try:
        resp = getter(LATEST_RELEASE_API_URL, headers, timeout)
    except Exception as e:
        log(f"[Updater] Check network error: {e}", "DEBUG")
        return None, "network_error"

    status = int(getattr(resp, "status_code", 0) or 0)
    if status == 404:
        return None, "up_to_date"
    if status != 200:
        return None, f"http_error:{status}"

    try:
        payload = resp.json()
    except Exception as e:
        log(f"[Updater] Invalid JSON payload: {e}", "DEBUG")
        return None, "parse_error"

    info = parse_release_payload(payload, current_version=current_version)
    if info is None:
        return None, "up_to_date"

    if info.sha256_url and info.setup_name:
        try:
            sha_resp = getter(info.sha256_url, {"User-Agent": f"ALGORA/{current_version}"}, 8.0)
            if int(getattr(sha_resp, "status_code", 0) or 0) == 200:
                sha_text = getattr(sha_resp, "text", "") or ""
                info.expected_sha256 = parse_sha256sums(sha_text, info.setup_name)
        except Exception as e:
            log(f"[Updater] Optional SHA256 fetch skipped: {e}", "DEBUG")

    return info, "update_available"


def compute_file_sha256(file_path: str) -> str:
    """Compute lowercase hex SHA-256 checksum for a local file."""
    h = hashlib.sha256()
    with open(file_path, "rb") as f:
        while True:
            chunk = f.read(262144)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest().lower()


def get_cached_setup_path(info: UpdateInfo, updates_dir: str = UPDATES_DIR) -> str:
    """Return safe destination path inside updates_dir for this release's Setup EXE."""
    raw_name = os.path.basename(info.setup_name or f"ALGORA-{info.latest_version}-Windows-Setup.exe")
    safe_name = re.sub(r"[^A-Za-z0-9._-]+", "_", raw_name) or f"ALGORA-{info.latest_version}-Setup.exe"
    if not safe_name.lower().endswith(".exe"):
        safe_name += ".exe"
    return os.path.join(updates_dir, safe_name)


def is_cached_setup_ready(
    path: str,
    expected_sha256: str = "",
    min_bytes: int = _DEFAULT_MIN_SETUP_BYTES,
) -> bool:
    """Return True when cached installer exists, meets size threshold, and passes SHA-256 (if known)."""
    if not path or not os.path.isfile(path):
        return False
    try:
        sz = os.path.getsize(path)
    except OSError:
        return False
    if sz <= 0:
        return False
    exp = (expected_sha256 or "").strip().lower()
    if exp:
        try:
            return compute_file_sha256(path) == exp
        except OSError:
            return False
    return sz >= max(1, int(min_bytes))


def download_update_setup(
    info: UpdateInfo,
    updates_dir: str = UPDATES_DIR,
    on_progress=None,
    cancel_event=None,
    stream_get=None,
    min_bytes: int = _DEFAULT_MIN_SETUP_BYTES,
) -> tuple[bool, str]:
    """Download Setup EXE atomically via .part file and verify SHA-256 if available."""
    if not info or not info.setup_url:
        return False, "No Windows setup installer URL found in this release."

    os.makedirs(updates_dir, exist_ok=True)
    dest_path = get_cached_setup_path(info, updates_dir=updates_dir)
    exp = (info.expected_sha256 or "").strip().lower()

    if is_cached_setup_ready(dest_path, expected_sha256=exp, min_bytes=min_bytes):
        info.local_setup_path = dest_path
        info.sha256_verified = bool(exp)
        try:
            sz = os.path.getsize(dest_path)
            if callable(on_progress):
                on_progress(sz, sz)
        except OSError:
            pass
        return True, dest_path

    part_path = dest_path + ".part"
    if os.path.exists(part_path):
        try:
            os.remove(part_path)
        except OSError:
            pass

    headers = {"User-Agent": f"ALGORA/{info.current_version}"}

    def _stream_ctx():
        if stream_get is not None:
            return stream_get(info.setup_url, headers)
        return httpx.stream("GET", info.setup_url, headers=headers, follow_redirects=True, timeout=30.0)

    downloaded = 0
    total = int(info.setup_size or 0)
    cancelled = False

    try:
        with _stream_ctx() as resp:
            status = int(getattr(resp, "status_code", 200) or 200)
            if status != 200:
                return False, f"Download failed with HTTP {status}."
            if total <= 0:
                try:
                    hdrs = getattr(resp, "headers", {}) or {}
                    total = int(hdrs.get("content-length") or hdrs.get("Content-Length") or 0)
                except (TypeError, ValueError):
                    total = 0

            with open(part_path, "wb") as out_f:
                for chunk in resp.iter_bytes(chunk_size=131072):
                    if cancel_event is not None and cancel_event.is_set():
                        cancelled = True
                        break
                    if not chunk:
                        continue
                    out_f.write(chunk)
                    downloaded += len(chunk)
                    if callable(on_progress):
                        on_progress(downloaded, total)
    except Exception as e:
        if os.path.exists(part_path):
            try:
                os.remove(part_path)
            except OSError:
                pass
        return False, f"Download error: {e}"

    if cancelled:
        if os.path.exists(part_path):
            try:
                os.remove(part_path)
            except OSError:
                pass
        return False, "Download cancelled."

    if downloaded <= 0 or (not exp and downloaded < max(1, int(min_bytes))):
        if os.path.exists(part_path):
            try:
                os.remove(part_path)
            except OSError:
                pass
        return False, "Downloaded installer file was incomplete."

    if exp:
        actual = compute_file_sha256(part_path)
        if actual != exp:
            try:
                os.remove(part_path)
            except OSError:
                pass
            return False, "SHA-256 verification failed."

    os.replace(part_path, dest_path)
    info.local_setup_path = dest_path
    info.sha256_verified = bool(exp)
    log(f"[Updater] Verified setup ready: {dest_path} ({downloaded} bytes)")
    return True, dest_path


def launch_windows_updater(setup_path: str, silent: bool = True) -> tuple[bool, str]:
    """Launch downloaded Windows Setup EXE detached so it can replace and relaunch ALGORA."""
    path = os.path.abspath(str(setup_path or "").strip())
    if not path or not os.path.isfile(path) or not path.lower().endswith(".exe"):
        return False, "Downloaded Windows Setup executable not found."

    cmd = [path]
    if silent:
        cmd.extend(["/SILENT", "/CLOSEAPPLICATIONS", "/RESTARTAPPLICATIONS", "/NORESTART"])

    creationflags = 0
    if sys.platform.startswith("win"):
        creationflags = (
            getattr(subprocess, "DETACHED_PROCESS", 0x00000008)
            | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200)
        )

    try:
        subprocess.Popen(cmd, creationflags=creationflags, close_fds=True)
        return True, f"Launched installer: {os.path.basename(path)}"
    except Exception as e:
        return False, f"Could not launch installer: {e}"
