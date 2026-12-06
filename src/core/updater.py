"""
GitHub Releases Auto-Updater for MixTrix Composer:
- Background version check via GitHub Releases API (zero UI lag, silent when offline)
- Streamed in-app installer download with progress bar, speed indicator & cancel support
- Safe atomic write (.part -> .exe) and automatic UAC launch + clean exit
"""

import os
import re
import sys
import ssl
import json
import time
import urllib.request
import urllib.error
from typing import Tuple, Optional, Dict, Any

from PySide6.QtCore import QThread, Signal, QSettings


APP_VERSION = "3.7.2"
# Official GitHub Releases repositories for MixTrix Composer & MixTrix Controller Firmware
DEFAULT_GITHUB_REPO = "MixtrixController/MixtrixComposer"
DEFAULT_FIRMWARE_REPO = "MixtrixController/MixtrixFirmware"


def get_configured_github_repo() -> str:
    qs = QSettings("Mixtrix", "Composer")
    val = str(qs.value("updater/github_repo", DEFAULT_GITHUB_REPO) or "").strip()
    # Migrate legacy default repo values automatically to the new official org repo
    if val in ("", "trisuka/mixtrix-composer", "mikailalamsyah/MixtrixComposer"):
        return DEFAULT_GITHUB_REPO
    return val if ("/" in val and len(val) >= 3) else DEFAULT_GITHUB_REPO


def set_configured_github_repo(repo: str) -> str:
    clean = repo.strip()
    # Accept full GitHub URLs like https://github.com/user/repo
    m = re.search(r"github\.com/([^/\s]+/[^/\s#?]+)", clean, re.IGNORECASE)
    if m:
        clean = m.group(1)
    clean = clean.strip("/").removesuffix(".git")
    if "/" in clean:
        qs = QSettings("Mixtrix", "Composer")
        qs.setValue("updater/github_repo", clean)
        return clean
    return get_configured_github_repo()


def parse_version(version_str: str) -> Tuple[int, ...]:
    """Parses semantic version strings like 'v3.2.1', '3.3', 'v3.10-beta' -> (3, 2, 1)."""
    if not version_str:
        return (0, 0, 0)
    nums = [int(x) for x in re.findall(r"\d+", str(version_str))[:4]]
    while len(nums) < 3:
        nums.append(0)
    return tuple(nums)


def is_newer_version(remote_ver: str, local_ver: str = APP_VERSION) -> bool:
    return parse_version(remote_ver) > parse_version(local_ver)


def get_updates_download_dir() -> str:
    d = os.path.join(os.path.expanduser("~"), "Downloads", "Mixtrix")
    try:
        os.makedirs(d, exist_ok=True)
        return d
    except Exception:
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
        fb = os.path.join(base, "Mixtrix Composer", "updates")
        os.makedirs(fb, exist_ok=True)
        return fb


def _pick_installer_asset(assets: list) -> Optional[Dict[str, Any]]:
    """Picks the best Windows setup .exe asset from a GitHub Release."""
    if not assets:
        return None
    exe_assets = [
        a for a in assets
        if isinstance(a, dict) and str(a.get("name", "")).lower().endswith(".exe")
        and a.get("browser_download_url")
    ]
    if not exe_assets:
        return None
    # Prioritize Mixtrix_Composer_Setup.exe / setup.exe
    for a in exe_assets:
        nl = str(a.get("name", "")).lower()
        if "setup" in nl or "installer" in nl:
            return a
    return exe_assets[0]


def _make_ssl_context() -> ssl.SSLContext:
    try:
        return ssl.create_default_context()
    except Exception:
        return ssl._create_unverified_context()


class UpdateCheckWorker(QThread):
    """Checks GitHub Releases API in a background thread without blocking UI."""
    check_finished = Signal(dict)

    def __init__(self, repo: Optional[str] = None, current_version: str = APP_VERSION, parent=None):
        super().__init__(parent)
        self.repo = (repo or get_configured_github_repo()).strip("/")
        self.current_version = current_version

    def run(self):
        url = f"https://api.github.com/repos/{self.repo}/releases/latest"
        headers = {
            "Accept": "application/vnd.github+json",
            "User-Agent": f"MixTrix-Composer/{self.current_version}",
        }
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=6.5, context=_make_ssl_context()) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
                data = json.loads(raw)

            tag = str(data.get("tag_name") or data.get("name") or "").strip()
            latest_clean = tag.lstrip("vV") if tag else self.current_version
            notes = str(data.get("body") or "").strip()
            html_url = str(data.get("html_url") or f"https://github.com/{self.repo}/releases").strip()
            asset = _pick_installer_asset(data.get("assets") or [])

            download_url = str(asset.get("browser_download_url", "")) if asset else ""
            asset_name = str(asset.get("name", "Mixtrix_Composer_Setup.exe")) if asset else "Mixtrix_Composer_Setup.exe"
            asset_size = int(asset.get("size", 0) or 0) if asset else 0

            if is_newer_version(latest_clean, self.current_version):
                status = "update_available"
            else:
                status = "up_to_date"

            self.check_finished.emit({
                "status": status,
                "repo": self.repo,
                "current_version": self.current_version,
                "latest_version": latest_clean,
                "tag_name": tag or f"v{latest_clean}",
                "release_notes": notes or "Pembaruan performa, perbaikan bug, dan peningkatan stabilitas terbaru.",
                "download_url": download_url,
                "asset_name": asset_name,
                "asset_size": asset_size,
                "html_url": html_url,
                "error_msg": "",
            })
        except urllib.error.HTTPError as he:
            if he.code == 404:
                msg = f"Belum ada rilis publik di repository GitHub '{self.repo}'."
            elif he.code == 403:
                msg = "Batas permintaan GitHub API sementara tercapai. Coba lagi beberapa menit lagi."
            else:
                msg = f"Server GitHub mengembalikan HTTP {he.code}."
            self.check_finished.emit({
                "status": "error",
                "repo": self.repo,
                "current_version": self.current_version,
                "latest_version": self.current_version,
                "error_msg": msg,
            })
        except (urllib.error.URLError, TimeoutError, OSError):
            self.check_finished.emit({
                "status": "offline",
                "repo": self.repo,
                "current_version": self.current_version,
                "latest_version": self.current_version,
                "error_msg": "Tidak ada koneksi internet atau server GitHub tidak dapat dijangkau.",
            })
        except Exception as e:
            self.check_finished.emit({
                "status": "error",
                "repo": self.repo,
                "current_version": self.current_version,
                "latest_version": self.current_version,
                "error_msg": f"Gagal memeriksa pembaruan: {e}",
            })


class UpdateDownloadWorker(QThread):
    """Downloads the Setup Installer .exe in chunks with real-time progress and cancel support."""
    progress = Signal(int, int, float)  # downloaded_bytes, total_bytes, speed_kbps
    finished_download = Signal(bool, str)  # success, file_path_or_error

    def __init__(self, download_url: str, asset_name: str = "Mixtrix_Composer_Setup.exe", expected_size: int = 0, parent=None):
        super().__init__(parent)
        self.download_url = download_url
        self.asset_name = re.sub(r"[^A-Za-z0-9._-]", "_", asset_name or "Mixtrix_Composer_Setup.exe")
        if not self.asset_name.lower().endswith(".exe"):
            self.asset_name += ".exe"
        self.expected_size = int(expected_size or 0)
        self._cancelled = False

    def cancel(self):
        self._cancelled = True

    def run(self):
        dest_dir = get_updates_download_dir()
        final_path = os.path.join(dest_dir, self.asset_name)
        part_path = final_path + ".part"
        headers = {"User-Agent": f"MixTrix-Composer/{APP_VERSION}"}
        try:
            req = urllib.request.Request(self.download_url, headers=headers)
            with urllib.request.urlopen(req, timeout=20, context=_make_ssl_context()) as resp:
                hdr_len = int(resp.headers.get("Content-Length") or 0)
                total = hdr_len if hdr_len > 0 else self.expected_size
                downloaded = 0
                t_start = time.perf_counter()
                last_emit = 0.0

                with open(part_path, "wb") as f:
                    while True:
                        if self._cancelled:
                            break
                        chunk = resp.read(65536)
                        if not chunk:
                            break
                        f.write(chunk)
                        downloaded += len(chunk)
                        now = time.perf_counter()
                        if now - last_emit >= 0.08 or (total > 0 and downloaded >= total):
                            elapsed = max(0.05, now - t_start)
                            kbps = (downloaded / 1024.0) / elapsed
                            self.progress.emit(downloaded, total, kbps)
                            last_emit = now

            if self._cancelled:
                try:
                    if os.path.exists(part_path):
                        os.remove(part_path)
                except Exception:
                    pass
                self.finished_download.emit(False, "Unduhan dibatalkan.")
                return

            if os.path.exists(final_path):
                try:
                    os.remove(final_path)
                except Exception:
                    pass
            os.replace(part_path, final_path)
            self.finished_download.emit(True, final_path)
        except Exception as e:
            try:
                if os.path.exists(part_path):
                    os.remove(part_path)
            except Exception:
                pass
            self.finished_download.emit(False, f"Gagal mengunduh installer: {e}")


def launch_installer(installer_path: str) -> bool:
    """Launches the downloaded Setup .exe with Windows UAC elevation support."""
    if not installer_path or not os.path.exists(installer_path):
        return False
    try:
        if sys.platform == "win32":
            os.startfile(installer_path)
            return True
        else:
            import subprocess
            subprocess.Popen([installer_path])
            return True
    except Exception as e:
        print(f"Error launching installer: {e}")
        return False


def is_internet_available(timeout: float = 2.5) -> bool:
    """Fast online connectivity check before allowing online-only firmware upgrades."""
    import socket
    for host, port in (("api.github.com", 443), ("1.1.1.1", 443)):
        try:
            with socket.create_connection((host, port), timeout=timeout):
                return True
        except OSError:
            continue
    return False


def get_firmware_download_dir() -> str:
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    d = os.path.join(base, "Mixtrix Composer", "firmware_updates")
    os.makedirs(d, exist_ok=True)
    return d


REGISTERED_CONTROLLER_TYPES = frozenset({"PAYUNG", "PAYUNG_V1", "COSTUME", "LEVIWAND", "REMOTE"})


def resolve_controller_device_type(port_info: Optional[Dict[str, Any]]) -> str:
    """
    Normalizes a scanned controller port dict into a canonical hardware device type
    ('PAYUNG_V1', 'PAYUNG', 'COSTUME', 'LEVIWAND', 'REMOTE', or 'UNKNOWN').
    Reads 'dev_type' (and legacy 'device_type') plus hardware LED count fallback.
    """
    if not isinstance(port_info, dict):
        return ""
    raw_dt = str(port_info.get("dev_type") or port_info.get("device_type") or "").upper().strip()
    total_leds = 0
    try:
        total_leds = int(port_info.get("total_leds") or 0)
    except Exception:
        total_leds = 0

    if "REMOTE" in raw_dt:
        return "REMOTE"
    if "PAYUNG_V1" in raw_dt or "UMBRELLA_V1" in raw_dt or "UMBRELLAV1" in raw_dt or "PAYUNGV1" in raw_dt or raw_dt.endswith("_V1") or " V1" in raw_dt or raw_dt == "V1":
        return "PAYUNG_V1"
    if "COSTUME" in raw_dt or "KOSTUM" in raw_dt or total_leds == 450:
        return "COSTUME"
    if "LEVI" in raw_dt or total_leds == 58:
        return "LEVIWAND"
    if total_leds in (1108, 1826, 1832):
        return "PAYUNG_V1"
    if total_leds == 1352:
        return "PAYUNG"
    if "PAYUNG" in raw_dt or "UMBRELLA" in raw_dt:
        return "PAYUNG"
    return raw_dt


def is_registered_mixtrix_device(port_info: Optional[Dict[str, Any]]) -> bool:
    """Returns True only for USB serial ports verified via MixTrix handshake with a registered hardware type."""
    if not isinstance(port_info, dict):
        return False
    if not port_info.get("is_trzk"):
        return False
    return resolve_controller_device_type(port_info) in REGISTERED_CONTROLLER_TYPES


def is_remote_controller_device(port_info: Optional[Dict[str, Any]]) -> bool:
    """Returns True when a scanned port dict is a registered MixTrix Remote unit."""
    return resolve_controller_device_type(port_info) == "REMOTE"


def _strip_firmware_version_suffix(filename: str) -> str:
    """Strips extension and trailing version suffix (_v0.2.5, -v1.0.0) so v1.x releases aren't confused with V1 hardware."""
    low = str(filename or "").strip().lower()
    low = re.sub(r"\.(mtfw|trzk|bin)$", "", low)
    low = re.sub(r"[_-]v\d+(?:\.\d+)*(?:[_-]?[a-z0-9]+)?$", "", low)
    return low


def classify_firmware_asset_variant(filename: str) -> str:
    """Returns canonical hardware variant ('PAYUNG_V1', 'PAYUNG', 'COSTUME', 'LEVIWAND', 'REMOTE') inferred from asset filename."""
    stem = _strip_firmware_version_suffix(filename)
    if "remote" in stem:
        return "REMOTE"
    if re.search(r"(?:^|[_-])(?:umbrella|payung)[_-]?v1(?:$|[_-])|(?:^|[_-])v1(?:$|[_-])", stem):
        return "PAYUNG_V1"
    if "costume" in stem or "kostum" in stem:
        return "COSTUME"
    if "levi" in stem:
        return "LEVIWAND"
    return "PAYUNG"


def pick_firmware_asset_for_device(
    assets: list,
    device_type: str = "",
    total_leds: int = 0,
    port_info: Optional[Dict[str, Any]] = None,
) -> Optional[Dict[str, Any]]:
    """
    Picks the matching encrypted MixTrix Firmware package (.mtfw preferred, then .trzk or .bin)
    for a specific hardware `device_type` / `port_info` (e.g. 'PAYUNG_V1' vs 'PAYUNG' vs 'COSTUME' vs 'LEVIWAND').
    Prevents flashing Payung Default firmware onto Payung V1 hardware or vice versa.
    Returns None (fail-safe) if device variant cannot be determined cleanly.
    """
    if not assets:
        return None
    valid = [
        a for a in assets
        if isinstance(a, dict) and a.get("browser_download_url")
        and str(a.get("name", "")).lower().endswith((".mtfw", ".trzk", ".bin"))
    ]
    if not valid:
        return None

    probe = dict(port_info) if isinstance(port_info, dict) else {"dev_type": device_type, "total_leds": total_leds}
    if device_type and not (probe.get("dev_type") or probe.get("device_type")):
        probe["dev_type"] = device_type
    if total_leds and not probe.get("total_leds"):
        probe["total_leds"] = total_leds
    target_variant = resolve_controller_device_type(probe)
    if not target_variant or target_variant == "UNKNOWN":
        return None

    filtered = [
        a for a in valid
        if classify_firmware_asset_variant(str(a.get("name", ""))) == target_variant
    ]
    if not filtered:
        return None

    for ext in (".mtfw", ".trzk", ".bin"):
        for a in filtered:
            if str(a.get("name", "")).lower().endswith(ext):
                return a
    return filtered[0]


def _pick_firmware_asset(assets: list, device_type: str = "") -> Optional[Dict[str, Any]]:
    """Backward-compatible wrapper around pick_firmware_asset_for_device()."""
    if not device_type:
        return None
    return pick_firmware_asset_for_device(assets, device_type=device_type)


class FirmwareUpdateCheckWorker(QThread):
    """Checks MixtrixController/MixtrixFirmware GitHub Releases in background."""
    check_finished = Signal(dict)

    def __init__(self, repo: str = DEFAULT_FIRMWARE_REPO, parent=None):
        super().__init__(parent)
        self.repo = (repo or DEFAULT_FIRMWARE_REPO).strip("/")

    def run(self):
        url = f"https://api.github.com/repos/{self.repo}/releases/latest"
        headers = {
            "Accept": "application/vnd.github+json",
            "User-Agent": f"MixTrix-Composer/{APP_VERSION}",
        }
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=6.5, context=_make_ssl_context()) as resp:
                data = json.loads(resp.read().decode("utf-8", errors="replace"))

            tag = str(data.get("tag_name") or data.get("name") or "").strip()
            latest_clean = tag.lstrip("vV") if tag else ""
            notes = str(data.get("body") or "").strip()
            raw_assets = [
                {
                    "name": str(a.get("name", "")),
                    "browser_download_url": str(a.get("browser_download_url", "")),
                    "size": int(a.get("size", 0) or 0),
                }
                for a in (data.get("assets") or [])
                if isinstance(a, dict) and a.get("browser_download_url")
                and str(a.get("name", "")).lower().endswith((".mtfw", ".trzk", ".bin"))
            ]
            asset = pick_firmware_asset_for_device(raw_assets, device_type="") or (raw_assets[0] if raw_assets else None)
            dl_url = str(asset.get("browser_download_url", "")) if asset else ""
            asset_name = str(asset.get("name", "Mixtrix_Firmware.mtfw")) if asset else "Mixtrix_Firmware.mtfw"
            asset_size = int(asset.get("size", 0) or 0) if asset else 0

            self.check_finished.emit({
                "status": "ok" if (latest_clean and dl_url) else "no_asset",
                "latest_version": latest_clean,
                "tag_name": tag or f"v{latest_clean}",
                "release_notes": notes or "Pembaruan firmware terbaru untuk MixTrix Controller.",
                "download_url": dl_url,
                "asset_name": asset_name,
                "asset_size": asset_size,
                "assets": raw_assets,
            })
        except Exception as e:
            self.check_finished.emit({
                "status": "error",
                "latest_version": "",
                "error_msg": str(e),
            })


class FirmwareDownloadWorker(QThread):
    """Downloads an encrypted .mtfw/.bin firmware package with progress reporting."""
    progress = Signal(int, str)  # percent (0..100), status_text
    finished_download = Signal(bool, str)  # success, local_path_or_error

    def __init__(self, download_url: str, asset_name: str = "Mixtrix_Firmware.mtfw", expected_size: int = 0, parent=None):
        super().__init__(parent)
        self.download_url = download_url
        self.asset_name = re.sub(r"[^A-Za-z0-9._-]", "_", asset_name or "Mixtrix_Firmware.mtfw")
        self.expected_size = int(expected_size or 0)

    def run(self):
        dest_dir = get_firmware_download_dir()
        final_path = os.path.join(dest_dir, self.asset_name)
        part_path = final_path + ".part"
        headers = {"User-Agent": f"MixTrix-Composer/{APP_VERSION}"}
        try:
            req = urllib.request.Request(self.download_url, headers=headers)
            with urllib.request.urlopen(req, timeout=20, context=_make_ssl_context()) as resp:
                hdr_len = int(resp.headers.get("Content-Length") or 0)
                total = hdr_len if hdr_len > 0 else self.expected_size
                downloaded = 0
                with open(part_path, "wb") as f:
                    while True:
                        chunk = resp.read(32768)
                        if not chunk:
                            break
                        f.write(chunk)
                        downloaded += len(chunk)
                        pct = min(99, int((downloaded * 100) / total)) if total > 0 else 50
                        self.progress.emit(pct, f"Mengunduh firmware {self.asset_name}... {downloaded / 1024:.0f} KB ({pct}%)")
            if os.path.exists(final_path):
                try:
                    os.remove(final_path)
                except Exception:
                    pass
            os.replace(part_path, final_path)
            self.progress.emit(100, "Unduhan firmware selesai! Memulai instalasi ke MixTrix Controller...")
            self.finished_download.emit(True, final_path)
        except Exception as e:
            try:
                if os.path.exists(part_path):
                    os.remove(part_path)
            except Exception:
                pass
            self.finished_download.emit(False, f"Gagal mengunduh firmware: {e}")
