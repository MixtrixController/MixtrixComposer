"""
MixTrix Composer Setup Wizard (setup.exe)
Modern Windows Installer with Neon Cyber Theme, Custom Shortcuts, and Registration
"""

import os
import sys
import time
import zipfile
import shutil
import subprocess
import winreg
import tempfile
import uuid
from typing import Optional

from PySide6.QtCore import Qt, QThread, Signal, QTimer, QPoint, QSettings
from PySide6.QtGui import QIcon, QPixmap, QFont, QColor
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QGridLayout,
    QLabel, QPushButton, QProgressBar, QStackedWidget, QLineEdit,
    QFileDialog, QCheckBox, QFrame, QMessageBox, QTextEdit, QDialog
)

def get_resource_path(relative_path: str) -> str:
    """Get absolute path to resource, works for dev, PyInstaller, and Nuitka onefile bundle."""
    base_path = getattr(sys, '_MEIPASS', os.environ.get("NUITKA_ONEFILE_DIRECTORY", os.path.dirname(os.path.abspath(__file__))))
    p = os.path.join(base_path, relative_path)
    if not os.path.exists(p):
        # Fallback to current directory or assets directory
        parent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        p2 = os.path.join(parent_dir, relative_path)
        if os.path.exists(p2):
            return p2
        exe_dir = os.path.dirname(os.path.abspath(sys.executable))
        p3 = os.path.join(exe_dir, relative_path)
        if os.path.exists(p3):
            return p3
    return p


def get_setup_version() -> str:
    """Reads installer target version dynamically from updater.py or bundled setup_version.txt."""
    try:
        root_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        upd_py = os.path.join(root_dir, "src", "core", "updater.py")
        if os.path.exists(upd_py):
            with open(upd_py, "r", encoding="utf-8") as f:
                for line in f:
                    if line.strip().startswith("APP_VERSION"):
                        val = line.split("=", 1)[1].strip().strip('"\'')
                        if val:
                            return val
    except Exception:
        pass
    try:
        ver_txt = get_resource_path("setup_version.txt")
        if os.path.exists(ver_txt):
            with open(ver_txt, "r", encoding="utf-8") as f:
                val = f.read().strip().lstrip("vV")
                if val:
                    return val
    except Exception:
        pass
    return "3.5.3"


def get_installed_version(install_dir: str) -> Optional[str]:
    """Detects previously installed MixTrix Composer version if present."""
    try:
        exe_p = os.path.join(install_dir, "Mixtrix Composer.exe")
        if not os.path.exists(exe_p):
            return None
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Uninstall\Mixtrix Composer") as k:
            val, _ = winreg.QueryValueEx(k, "DisplayVersion")
            return str(val).strip() or None
    except Exception:
        return None


def is_composer_running() -> bool:
    """Checks whether Mixtrix Composer.exe is currently running."""
    if sys.platform != "win32":
        return False
    try:
        res = subprocess.run(
            ["tasklist", "/FI", "IMAGENAME eq Mixtrix Composer.exe", "/NH"],
            capture_output=True,
            text=True,
            creationflags=subprocess.CREATE_NO_WINDOW if hasattr(subprocess, "CREATE_NO_WINDOW") else 0,
            timeout=3,
        )
        return "mixtrix composer.exe" in (res.stdout or "").lower()
    except Exception:
        return False


def launch_non_elevated(exe_path: str, work_dir: str) -> bool:
    """Launches MixTrix Composer under standard user token (via Windows Explorer) even when Setup ran as UAC Admin."""
    if not os.path.exists(exe_path):
        return False
    try:
        if sys.platform == "win32":
            # explorer.exe always runs at medium integrity and spawns the child app non-elevated
            subprocess.Popen(["explorer.exe", os.path.abspath(exe_path)], cwd=work_dir)
            return True
    except Exception:
        pass
    try:
        subprocess.Popen([exe_path], cwd=work_dir)
        return True
    except Exception as e:
        print(f"Error launching application: {e}")
        return False

def get_desktop_directories() -> list[str]:
    """Returns all resolved desktop paths including OneDrive and standard UserProfile."""
    dirs = []
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as k:
            val, _ = winreg.QueryValueEx(k, "Desktop")
            exp_val = os.path.expandvars(val)
            if os.path.exists(exp_val):
                dirs.append(exp_val)
    except Exception:
        pass

    up = os.environ.get("USERPROFILE", "")
    if up:
        p1 = os.path.join(up, "Desktop")
        if os.path.exists(p1) and p1 not in dirs:
            dirs.append(p1)
        p2 = os.path.join(up, "OneDrive", "Desktop")
        if os.path.exists(p2) and p2 not in dirs:
            dirs.append(p2)

    pub = os.environ.get("PUBLIC", "")
    if pub:
        p3 = os.path.join(pub, "Desktop")
        if os.path.exists(p3) and p3 not in dirs:
            dirs.append(p3)

    return dirs

def create_windows_shortcut(target_exe: str, shortcut_path: str, icon_path: Optional[str] = None):
    """Creates a Windows shortcut (.lnk) using native WScript.Shell via VBScript & PowerShell."""
    try:
        os.makedirs(os.path.dirname(shortcut_path), exist_ok=True)
        target_dir = os.path.dirname(target_exe)
        
        # Method 1: Native Windows Script Host (cscript.exe) - works everywhere without PowerShell execution restrictions
        vbs_lines = [
            'Set ws = CreateObject("WScript.Shell")',
            f'Set sc = ws.CreateShortcut("{shortcut_path}")',
            f'sc.TargetPath = "{target_exe}"',
            f'sc.WorkingDirectory = "{target_dir}"'
        ]
        if icon_path and os.path.exists(icon_path):
            vbs_lines.append(f'sc.IconLocation = "{icon_path}"')
        vbs_lines.append('sc.Save')
        
        vbs_content = "\r\n".join(vbs_lines)
        vbs_file = os.path.join(tempfile.gettempdir(), f"sc_{uuid.uuid4().hex[:6]}.vbs")
        with open(vbs_file, "w", encoding="utf-8") as f:
            f.write(vbs_content)
        
        subprocess.run(
            ["cscript.exe", "//Nologo", vbs_file],
            capture_output=True,
            creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
        )
        try:
            os.remove(vbs_file)
        except Exception:
            pass
            
        # Verify if .lnk was created
        if os.path.exists(shortcut_path):
            return

        # Method 2: Fallback to PowerShell WScript.Shell
        target_dir_esc = target_dir.replace("'", "''")
        target_exe_esc = target_exe.replace("'", "''")
        shortcut_path_esc = shortcut_path.replace("'", "''")
        ps_cmd = (
            f"$ws = New-Object -ComObject WScript.Shell; "
            f"$s = $ws.CreateShortcut('{shortcut_path_esc}'); "
            f"$s.TargetPath = '{target_exe_esc}'; "
            f"$s.WorkingDirectory = '{target_dir_esc}'; "
        )
        if icon_path and os.path.exists(icon_path):
            icon_esc = icon_path.replace("'", "''")
            ps_cmd += f"$s.IconLocation = '{icon_esc}'; "
        ps_cmd += "$s.Save()"

        subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps_cmd],
            capture_output=True,
            creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
        )
    except Exception as e:
        print(f"Warning: Failed to create shortcut at {shortcut_path}: {e}")

def register_file_association(target_exe: str, icon_path: str):
    """
    Registers .tcp file extension in Windows Registry (both HKLM and HKCU)
    and shell association so double clicking any .tcp file immediately opens MixTrix Composer.
    """
    try:
        cmd_str = f'"{target_exe}" "%1"'
        if icon_path and os.path.exists(icon_path):
            icon_str = f'"{icon_path}",0' if icon_path.lower().endswith(".ico") else f'"{icon_path}"'
        else:
            icon_str = f'"{target_exe}",0'

        roots = [winreg.HKEY_CURRENT_USER]
        try:
            with winreg.CreateKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Classes") as _:
                roots.append(winreg.HKEY_LOCAL_MACHINE)
        except Exception:
            pass

        prog_id = "MixtrixComposer.Project"
        for root in roots:
            try:
                # 1. Classes\.mtcp (and legacy .tcp)
                for ext in (".mtcp", ".tcp"):
                    with winreg.CreateKey(root, rf"Software\Classes\{ext}") as k:
                        winreg.SetValue(k, "", winreg.REG_SZ, prog_id)
                        winreg.SetValueEx(k, "Content Type", 0, winreg.REG_SZ, "application/x-mixtrix-project")
                        winreg.SetValueEx(k, "PerceivedType", 0, winreg.REG_SZ, "document")

                    with winreg.CreateKey(root, rf"Software\Classes\{ext}\OpenWithProgids") as k:
                        winreg.SetValueEx(k, prog_id, 0, winreg.REG_NONE, b"")

                # 2. Classes\MixtrixComposer.Project
                prog_path = rf"Software\Classes\{prog_id}"
                with winreg.CreateKey(root, prog_path) as k:
                    winreg.SetValue(k, "", winreg.REG_SZ, "MixTrix Composer Project")
                    winreg.SetValueEx(k, "FriendlyTypeName", 0, winreg.REG_SZ, "MixTrix Composer Project")

                with winreg.CreateKey(root, rf"{prog_path}\DefaultIcon") as k:
                    winreg.SetValue(k, "", winreg.REG_SZ, icon_str)

                with winreg.CreateKey(root, rf"{prog_path}\shell\open\command") as k:
                    winreg.SetValue(k, "", winreg.REG_SZ, cmd_str)

                # 3. Classes\Applications\Mixtrix Composer.exe
                app_path = r"Software\Classes\Applications\Mixtrix Composer.exe"
                with winreg.CreateKey(root, app_path) as k:
                    winreg.SetValueEx(k, "FriendlyAppName", 0, winreg.REG_SZ, "MixTrix Composer")
                with winreg.CreateKey(root, rf"{app_path}\SupportedTypes") as k:
                    winreg.SetValueEx(k, ".mtcp", 0, winreg.REG_SZ, "")
                    winreg.SetValueEx(k, ".tcp", 0, winreg.REG_SZ, "")
                with winreg.CreateKey(root, rf"{app_path}\shell\open\command") as k:
                    winreg.SetValue(k, "", winreg.REG_SZ, cmd_str)
            except Exception as e:
                print(f"Warning on root {root}: {e}")

        # 4. Windows 10/11 Explorer FileExts (skip protected UserChoice key)
        try:
            for ext in (".mtcp", ".tcp"):
                with winreg.CreateKey(winreg.HKEY_CURRENT_USER, rf"Software\Microsoft\Windows\CurrentVersion\Explorer\FileExts\{ext}\OpenWithProgids") as k:
                    winreg.SetValueEx(k, prog_id, 0, winreg.REG_NONE, b"")

                with winreg.CreateKey(winreg.HKEY_CURRENT_USER, rf"Software\Microsoft\Windows\CurrentVersion\Explorer\FileExts\{ext}\OpenWithList") as k:
                    winreg.SetValueEx(k, "a", 0, winreg.REG_SZ, "Mixtrix Composer.exe")
                    winreg.SetValueEx(k, "MRUList", 0, winreg.REG_SZ, "a")
        except Exception as e:
            print(f"Warning on FileExts: {e}")

        # 5. Windows native assoc and ftype commands
        try:
            subprocess.run(["cmd", "/c", f"assoc .mtcp={prog_id}"], capture_output=True, creationflags=0x08000000)
            subprocess.run(["cmd", "/c", f"assoc .tcp={prog_id}"], capture_output=True, creationflags=0x08000000)
            subprocess.run(["cmd", "/c", f'ftype {prog_id}="{target_exe}" "%1"'], capture_output=True, creationflags=0x08000000)
        except Exception:
            pass

        # 6. Windows Shell Change Notification
        try:
            import ctypes
            ctypes.windll.shell32.SHChangeNotify(0x08000000, 0x0000, None, None)
        except Exception:
            pass
    except Exception as e:
        print(f"Warning: Failed to register file association: {e}")

def register_uninstaller(install_dir: str, target_exe: str, icon_path: str, app_version: str = ""):
    """Registers in Windows Add/Remove Programs (Installed Apps)."""
    try:
        ver_str = (app_version or get_setup_version()).strip()
        uninstall_key = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\Mixtrix Composer"
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, uninstall_key) as k:
            winreg.SetValueEx(k, "DisplayName", 0, winreg.REG_SZ, "MixTrix Composer")
            winreg.SetValueEx(k, "DisplayVersion", 0, winreg.REG_SZ, ver_str)
            winreg.SetValueEx(k, "Publisher", 0, winreg.REG_SZ, "MixTrix Controller Team")
            winreg.SetValueEx(k, "InstallLocation", 0, winreg.REG_SZ, install_dir)
            if icon_path and os.path.exists(icon_path):
                winreg.SetValueEx(k, "DisplayIcon", 0, winreg.REG_SZ, icon_path)

            uninstaller_exe = os.path.join(install_dir, "uninstall.exe")
            uninstaller_bat = os.path.join(install_dir, "uninstall.bat")
            if os.path.exists(uninstaller_exe):
                winreg.SetValueEx(k, "UninstallString", 0, winreg.REG_SZ, f'"{uninstaller_exe}"')
            else:
                winreg.SetValueEx(k, "UninstallString", 0, winreg.REG_SZ, f'cmd.exe /c "{uninstaller_bat}"')
            winreg.SetValueEx(k, "NoModify", 0, winreg.REG_DWORD, 1)
            winreg.SetValueEx(k, "NoRepair", 0, winreg.REG_DWORD, 1)
    except Exception as e:
        print(f"Warning: Failed to register uninstaller: {e}")


class ExtractWorker(QThread):
    progress = Signal(int, str)     # pct (0-100), status_text
    milestone = Signal(int, str)    # step_idx (0..3), "active"|"done"
    finished = Signal(bool, str)    # success, message

    def __init__(self, payload_zip_path: str, install_dir: str, create_desktop: bool, create_startmenu: bool, associate_tcp: bool, lang: str = "en", app_version: str = ""):
        super().__init__()
        self.payload_zip_path = payload_zip_path
        self.install_dir = install_dir
        self.create_desktop = create_desktop
        self.create_startmenu = create_startmenu
        self.associate_tcp = associate_tcp
        self.lang = "en" if str(lang).lower() == "en" else "id"
        self.app_version = (app_version or get_setup_version()).strip()

    def _msg(self, id_text: str, en_text: str) -> str:
        return en_text if self.lang == "en" else id_text

    def run(self):
        old_temp_files = []
        try:
            if not os.path.exists(self.payload_zip_path):
                self.finished.emit(False, self._msg(
                    f"File paket instalasi tidak ditemukan: {self.payload_zip_path}",
                    f"Installation payload package not found: {self.payload_zip_path}",
                ))
                return

            # Stage 0: Close any running instance safely
            self.milestone.emit(0, "active")
            self.progress.emit(3, self._msg(
                "Menutup proses MixTrix Composer yang masih berjalan...",
                "Closing any active MixTrix Composer instance...",
            ))
            for _ in range(3):
                try:
                    subprocess.run(
                        ["taskkill", "/F", "/IM", "Mixtrix Composer.exe"],
                        capture_output=True,
                        creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
                    )
                except Exception:
                    pass
                time.sleep(0.2)
            self.milestone.emit(0, "done")

            # Stage 1: Safe extraction with lock verification & temp cleanup
            self.milestone.emit(1, "active")
            self.progress.emit(6, self._msg(
                "Menyiapkan direktori instalasi...",
                "Preparing installation directory...",
            ))
            os.makedirs(self.install_dir, exist_ok=True)

            # Sweep stale .old_* files from previous interrupted installs
            for root_d, _, files_d in os.walk(self.install_dir):
                for fn in files_d:
                    if ".old_" in fn:
                        try:
                            os.remove(os.path.join(root_d, fn))
                        except Exception:
                            pass

            failed_files = []
            with zipfile.ZipFile(self.payload_zip_path, 'r') as zf:
                file_list = zf.infolist()
                total_files = len(file_list)
                if total_files == 0:
                    self.finished.emit(False, self._msg("Paket instalasi kosong.", "Installation package is empty."))
                    return

                for i, item in enumerate(file_list):
                    dest_file = os.path.join(self.install_dir, item.filename)
                    extracted = False
                    for attempt in range(5):
                        try:
                            zf.extract(item, self.install_dir)
                            extracted = True
                            break
                        except (PermissionError, OSError):
                            if os.path.exists(dest_file) and not item.is_dir():
                                try:
                                    old_path = dest_file + f".old_{int(time.time())}_{attempt}"
                                    os.rename(dest_file, old_path)
                                    old_temp_files.append(old_path)
                                    zf.extract(item, self.install_dir)
                                    extracted = True
                                    break
                                except Exception:
                                    pass
                            time.sleep(0.25)

                    if not extracted and not item.is_dir():
                        failed_files.append(item.filename)

                    if i % 15 == 0 or i == total_files - 1:
                        pct = 8 + int((i / float(total_files)) * 74)
                        self.progress.emit(
                            pct,
                            self._msg(
                                f"Mengekstrak ({i + 1}/{total_files}): {os.path.basename(item.filename)}",
                                f"Extracting ({i + 1}/{total_files}): {os.path.basename(item.filename)}",
                            ),
                        )

            if failed_files:
                sample = ", ".join(failed_files[:3])
                more = f" (+{len(failed_files) - 3})" if len(failed_files) > 3 else ""
                self.finished.emit(False, self._msg(
                    f"Gagal mengekstrak file karena sedang terkunci program lain/antivirus:\n{sample}{more}\n\nTutup MixTrix Composer sepenuhnya lalu coba lagi.",
                    f"Failed to extract locked files (blocked by another process or antivirus):\n{sample}{more}\n\nPlease close MixTrix Composer completely and retry.",
                ))
                return

            # Clean temporary .old_* backup files after successful extraction
            for old_p in old_temp_files:
                try:
                    if os.path.exists(old_p):
                        os.remove(old_p)
                except Exception:
                    pass

            # App paths & runtime DLL redundancy
            target_exe = os.path.join(self.install_dir, "Mixtrix Composer.exe")
            internal_dir = os.path.join(self.install_dir, "_internal")
            os.makedirs(internal_dir, exist_ok=True)
            py_dll = os.path.join(internal_dir, "python311.dll")
            root_py_dll = os.path.join(self.install_dir, "python311.dll")

            if not os.path.exists(py_dll):
                for root, _, files in os.walk(self.install_dir):
                    if "python311.dll" in files:
                        found_path = os.path.join(root, "python311.dll")
                        try:
                            shutil.copy2(found_path, py_dll)
                        except Exception:
                            pass
                        break

            if os.path.exists(py_dll) and not os.path.exists(root_py_dll):
                try:
                    shutil.copy2(py_dll, root_py_dll)
                except Exception:
                    pass
            elif os.path.exists(root_py_dll) and not os.path.exists(py_dll):
                try:
                    shutil.copy2(root_py_dll, py_dll)
                except Exception:
                    pass

            vc_dll = os.path.join(internal_dir, "VCRUNTIME140.dll")
            root_vc_dll = os.path.join(self.install_dir, "VCRUNTIME140.dll")
            if os.path.exists(vc_dll) and not os.path.exists(root_vc_dll):
                try:
                    shutil.copy2(vc_dll, root_vc_dll)
                except Exception:
                    pass
            elif os.path.exists(root_vc_dll) and not os.path.exists(vc_dll):
                try:
                    shutil.copy2(root_vc_dll, vc_dll)
                except Exception:
                    pass

            if not os.path.exists(py_dll):
                self.finished.emit(False, self._msg(
                    "Gagal menginstal python311.dll ke _internal. Pastikan aplikasi tidak sedang berjalan.",
                    "Failed to install python311.dll into _internal. Make sure the app is not running.",
                ))
                return

            # Grant Modify permissions to Users so non-admin runs smoothly
            try:
                subprocess.run(
                    ["icacls", self.install_dir, "/grant", "*S-1-5-32-545:(OI)(CI)M", "/T", "/Q"],
                    capture_output=True,
                    creationflags=0x08000000
                )
            except Exception:
                pass
            self.milestone.emit(1, "done")

            # Stage 2: Shortcuts & .mtcp association
            self.milestone.emit(2, "active")
            icon_ico = os.path.join(self.install_dir, "assets", "icons", "app_icon.ico")
            if not os.path.exists(icon_ico):
                icon_ico = target_exe

            desktop_dirs = get_desktop_directories()
            if self.create_desktop:
                self.progress.emit(86, self._msg(
                    "Membuat pintasan Desktop...",
                    "Creating Desktop shortcut...",
                ))
                for d_dir in desktop_dirs:
                    for old_name in ("Trisuka Controller.lnk", "Mixtrix Composer.lnk"):
                        legacy_sc = os.path.join(d_dir, old_name)
                        if os.path.exists(legacy_sc):
                            try:
                                os.remove(legacy_sc)
                            except Exception:
                                pass
                if desktop_dirs:
                    sc_path = os.path.join(desktop_dirs[0], "MixTrix Composer.lnk")
                    create_windows_shortcut(target_exe, sc_path, icon_ico)

            appdata = os.environ.get("APPDATA", "")
            sm_dir = os.path.join(appdata, "Microsoft", "Windows", "Start Menu", "Programs", "Mixtrix Composer")
            legacy_sm_dir = os.path.join(appdata, "Microsoft", "Windows", "Start Menu", "Programs", "Trisuka")
            if os.path.exists(legacy_sm_dir):
                for legacy_name in ("Trisuka Controller.lnk", "Mixtrix Composer.lnk"):
                    lpath = os.path.join(legacy_sm_dir, legacy_name)
                    if os.path.exists(lpath):
                        try:
                            os.remove(lpath)
                        except Exception:
                            pass
                try:
                    if not os.listdir(legacy_sm_dir):
                        os.rmdir(legacy_sm_dir)
                except Exception:
                    pass

            if self.create_startmenu:
                self.progress.emit(90, self._msg(
                    "Membuat pintasan Start Menu...",
                    "Creating Start Menu shortcut...",
                ))
                sc_start = os.path.join(sm_dir, "MixTrix Composer.lnk")
                create_windows_shortcut(target_exe, sc_start, icon_ico)

            if self.associate_tcp:
                self.progress.emit(94, self._msg(
                    "Mendaftarkan asosiasi file project (.mtcp)...",
                    "Registering MixTrix project (.mtcp) file association...",
                ))
                register_file_association(target_exe, icon_ico)
            self.milestone.emit(2, "done")

            # Stage 3: Registry, Uninstaller & GPU Optimization
            self.milestone.emit(3, "active")
            self.progress.emit(97, self._msg(
                "Mendaftarkan program ke Windows & optimasi GPU...",
                "Registering app in Windows & GPU preferences...",
            ))
            register_uninstaller(self.install_dir, target_exe, icon_ico, app_version=self.app_version)

            try:
                with winreg.CreateKey(
                    winreg.HKEY_CURRENT_USER,
                    r"Software\Microsoft\DirectX\UserGpuPreferences",
                ) as k_gpu:
                    winreg.SetValueEx(k_gpu, os.path.abspath(target_exe), 0, winreg.REG_SZ, "GpuPreference=2;")
            except Exception:
                pass

            # Complete uninstaller script covering OneDrive desktops, Start Menu, HKCU + HKLM, GPU prefs, & self-cleanup
            uninstaller_bat = os.path.join(self.install_dir, "uninstall.bat")
            del_desktop_lines = []
            for d_dir in desktop_dirs:
                del_desktop_lines.append(f'del /f /q "{os.path.join(d_dir, "Mixtrix Composer.lnk")}" 2>nul')
                del_desktop_lines.append(f'del /f /q "{os.path.join(d_dir, "Trisuka Controller.lnk")}" 2>nul')
            del_desktop_block = "\n".join(del_desktop_lines)
            abs_exe = os.path.abspath(target_exe)

            with open(uninstaller_bat, "w", encoding="utf-8") as f:
                f.write(f'''@echo off
title Uninstall MixTrix Composer
echo ========================================================
echo Menghapus / Uninstalling MixTrix Composer...
echo ========================================================
taskkill /F /IM "Mixtrix Composer.exe" 2>nul
{del_desktop_block}
rmdir /s /q "{sm_dir}" 2>nul
rmdir /s /q "{legacy_sm_dir}" 2>nul
reg delete "HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\Mixtrix Composer" /f 2>nul
reg delete "HKCU\\Software\\Classes\\.mtcp" /f 2>nul
reg delete "HKCU\\Software\\Classes\\.tcp" /f 2>nul
reg delete "HKCU\\Software\\Classes\\MixtrixComposer.Project" /f 2>nul
reg delete "HKCU\\Software\\Classes\\TrisukaComposer.Project" /f 2>nul
reg delete "HKCU\\Software\\Classes\\Applications\\Mixtrix Composer.exe" /f 2>nul
reg delete "HKCU\\Software\\Microsoft\\DirectX\\UserGpuPreferences" /v "{abs_exe}" /f 2>nul
reg delete "HKLM\\Software\\Classes\\.mtcp" /f 2>nul
reg delete "HKLM\\Software\\Classes\\.tcp" /f 2>nul
reg delete "HKLM\\Software\\Classes\\MixtrixComposer.Project" /f 2>nul
reg delete "HKLM\\Software\\Classes\\Applications\\Mixtrix Composer.exe" /f 2>nul
echo Pintasan dan registry berhasil dibersihkan.
echo Menghapus folder instalasi...
start "" /b cmd /c "timeout /t 2 >nul & rmdir /s /q ""{os.path.abspath(self.install_dir)}"""
''')

            self.milestone.emit(3, "done")
            self.progress.emit(100, self._msg("Instalasi selesai!", "Installation complete!"))
            time.sleep(0.25)
            self.finished.emit(True, self._msg("Instalasi berhasil.", "Installation completed successfully."))
        except Exception as e:
            self.finished.emit(False, self._msg(
                f"Terjadi kesalahan saat instalasi: {str(e)}",
                f"An error occurred during installation: {str(e)}",
            ))


class _CyberSetupDialog(QDialog):
    """Frameless dark-glass modal dialog matching MixTrix Setup Wizard aesthetics."""

    def __init__(self, parent, title: str, message: str, ok_text: str = "OK", cancel_text: Optional[str] = None, accent: str = "#38bdf8"):
        super().__init__(parent)
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Dialog)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setModal(True)
        self._drag_pos: Optional[QPoint] = None
        if parent:
            self.setGeometry(parent.geometry())
        else:
            self.resize(460, 220)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setAlignment(Qt.AlignmentFlag.AlignCenter)

        dim = QFrame(self)
        dim.setStyleSheet("background-color: rgba(5, 8, 16, 165); border-radius: 16px;")
        dl = QVBoxLayout(dim)
        dl.setContentsMargins(24, 24, 24, 24)
        dl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        if parent:
            dim.setFixedSize(parent.size())
        outer.addWidget(dim)

        self.card = QFrame(dim)
        self.card.setObjectName("cyberModalCard")
        self.card.setFixedWidth(440)
        self.card.setStyleSheet(f"""
            QFrame#cyberModalCard {{
                background-color: #0d1424;
                border: 1.5px solid {accent};
                border-radius: 14px;
            }}
            QLabel {{ background: transparent; border: none; color: #dbe7f8; }}
        """)
        cl = QVBoxLayout(self.card)
        cl.setContentsMargins(20, 16, 20, 16)
        cl.setSpacing(12)

        lbl_t = QLabel(title, self.card)
        lbl_t.setStyleSheet(f"color: {accent}; font-size: 14px; font-weight: 800;")
        cl.addWidget(lbl_t)

        lbl_m = QLabel(message, self.card)
        lbl_m.setWordWrap(True)
        lbl_m.setStyleSheet("color: #b7c8e2; font-size: 11px; line-height: 145%;")
        cl.addWidget(lbl_m)

        br = QHBoxLayout()
        br.setSpacing(8)
        br.addStretch()
        if cancel_text:
            b_cancel = QPushButton(cancel_text, self.card)
            b_cancel.setCursor(Qt.CursorShape.PointingHandCursor)
            b_cancel.setStyleSheet(
                "QPushButton { background: #141d32; color: #b7c8e2; border: 1px solid #28385a; border-radius: 14px; padding: 6px 16px; font-weight: 600; font-size: 11px; }"
                "QPushButton:hover { border-color: #38bdf8; color: #fff; }"
            )
            b_cancel.clicked.connect(self.reject)
            br.addWidget(b_cancel)

        b_ok = QPushButton(ok_text, self.card)
        b_ok.setCursor(Qt.CursorShape.PointingHandCursor)
        b_ok.setStyleSheet(
            "QPushButton { background: qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #06b6d4,stop:1 #7c3aed); color: #fff; border: 1px solid rgba(165,243,252,0.7); border-radius: 14px; padding: 6px 20px; font-weight: 700; font-size: 11px; }"
            "QPushButton:hover { border-color: #fff; }"
        )
        b_ok.clicked.connect(self.accept)
        br.addWidget(b_ok)
        cl.addLayout(br)
        dl.addWidget(self.card)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.reject()
            return
        super().keyPressEvent(event)


class SetupWizard(QMainWindow):
    def __init__(self):
        super().__init__()
        self.app_version = get_setup_version()
        self.setWindowTitle(f"MixTrix Composer v{self.app_version} - Setup Wizard")
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setFixedSize(800, 520)
        self._drag_pos: Optional[QPoint] = None
        self.worker: Optional[ExtractWorker] = None

        # Center on primary screen
        screen = QApplication.primaryScreen()
        if screen:
            sg = screen.availableGeometry()
            self.move(sg.x() + (sg.width() - self.width()) // 2, sg.y() + (sg.height() - self.height()) // 2)

        # Look for payload zip (compatible with dev, PyInstaller, and Nuitka onefile)
        candidate_dirs = [
            getattr(sys, '_MEIPASS', None),
            os.environ.get("NUITKA_ONEFILE_DIRECTORY", None),
            os.path.dirname(os.path.abspath(__file__)),
            os.path.dirname(os.path.abspath(sys.executable)),
            os.path.join(os.path.dirname(os.path.abspath(__file__)), "installer"),
        ]
        self.payload_zip = None
        for d in candidate_dirs:
            if not d:
                continue
            p = os.path.join(d, "app_payload.zip")
            if os.path.exists(p):
                self.payload_zip = p
                break
            p_alt = os.path.join(d, "installer", "app_payload.zip")
            if os.path.exists(p_alt):
                self.payload_zip = p_alt
                break
        if not self.payload_zip:
            self.payload_zip = os.path.join(os.path.dirname(os.path.abspath(__file__)), "app_payload.zip")

        # App icon
        icon_path = get_resource_path("assets/icons/app_icon.ico")
        if os.path.exists(icon_path):
            self.setWindowIcon(QIcon(icon_path))

        # Default Destination Folder: C:\Program Files\MixTrix Composer
        prog_files = os.environ.get("ProgramFiles", r"C:\Program Files")
        self.default_install_dir = os.path.join(prog_files, "Mixtrix Composer")
        self.required_mb = self._compute_payload_size_mb()

        self._step_items = []
        self._milestone_items = []
        self._init_ui()

    def _compute_payload_size_mb(self) -> int:
        try:
            if self.payload_zip and os.path.exists(self.payload_zip):
                with zipfile.ZipFile(self.payload_zip, "r") as zf:
                    total_bytes = sum(info.file_size for info in zf.infolist())
                if total_bytes > 0:
                    return max(20, int(round(total_bytes / (1024.0 * 1024.0))))
        except Exception:
            pass
        return 210

    def closeEvent(self, event):
        if getattr(self, "worker", None) and self.worker.isRunning():
            event.ignore()
            return
        super().closeEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and event.position().y() <= 54:
            self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag_pos is not None and (event.buttons() & Qt.MouseButton.LeftButton):
            self.move(event.globalPosition().toPoint() - self._drag_pos)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._drag_pos = None
        super().mouseReleaseEvent(event)

    def _init_ui(self):
        chk_ico = get_resource_path("assets/icons/checkmark.png").replace("\\", "/")
        sheet = """
            QWidget {
                font-family: 'Segoe UI', 'Inter', Arial, sans-serif;
                color: #dce6f7;
            }
            QFrame#setupShell {
                background-color: #0b101d;
                border: 1px solid #243352;
                border-radius: 16px;
            }
            QFrame#leftSidebar {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                    stop:0.0 #0d1528, stop:0.55 #0b1122, stop:1.0 #120c24);
                border-right: 1px solid #1e2a45;
                border-top-left-radius: 15px;
                border-bottom-left-radius: 15px;
            }
            QLabel {
                background: transparent;
                border: none;
            }
            QPushButton {
                background-color: #131b2e;
                color: #d6e2f5;
                border: 1px solid #253454;
                border-radius: 14px;
                padding: 0px 18px;
                font-size: 11px;
                font-weight: 600;
                min-height: 30px;
            }
            QPushButton:hover {
                background-color: #1a2540;
                border-color: #38bdf8;
                color: #ffffff;
            }
            QPushButton:disabled {
                background-color: #0d1220;
                color: #46536e;
                border-color: #182136;
            }
            QPushButton#primarySetupBtn {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                    stop:0.0 #06b6d4, stop:0.5 #7c3aed, stop:1.0 #d946ef);
                color: #ffffff;
                border: 1px solid rgba(165, 243, 252, 0.72);
                border-radius: 15px;
                padding: 0px 22px;
                font-size: 11.5px;
                font-weight: 700;
                min-height: 32px;
            }
            QPushButton#primarySetupBtn:hover {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                    stop:0.0 #22d3ee, stop:0.5 #8b5cf6, stop:1.0 #e879f9);
                border-color: #ffffff;
            }
            QPushButton#primarySetupBtn:disabled {
                background: #141a2b;
                color: #55627d;
                border-color: #202a42;
            }
            QPushButton#quickInstallBtn {
                background-color: rgba(6, 182, 212, 0.14);
                color: #38bdf8;
                border: 1px solid rgba(56, 189, 248, 0.45);
                border-radius: 15px;
                padding: 0px 16px;
                font-size: 11px;
                font-weight: 700;
                min-height: 32px;
            }
            QPushButton#quickInstallBtn:hover {
                background-color: rgba(6, 182, 212, 0.28);
                border-color: #38bdf8;
                color: #ffffff;
            }
            QPushButton#winCtrlBtn {
                background-color: rgba(255, 255, 255, 0.05);
                color: #93a7c7;
                border: 1px solid transparent;
                border-radius: 13px;
                padding: 0px;
                min-height: 26px;
                font-size: 11px;
                font-weight: 700;
            }
            QPushButton#winCtrlBtn:hover {
                background-color: rgba(56, 189, 248, 0.18);
                color: #ffffff;
            }
            QPushButton#winCloseBtn {
                background-color: rgba(255, 255, 255, 0.05);
                color: #93a7c7;
                border: 1px solid transparent;
                border-radius: 13px;
                padding: 0px;
                min-height: 26px;
                font-size: 11px;
                font-weight: 700;
            }
            QPushButton#winCloseBtn:hover {
                background-color: #e11d48;
                color: #ffffff;
            }
            QLineEdit {
                background-color: #080c17;
                border: 1px solid #253454;
                border-radius: 10px;
                padding: 7px 12px;
                color: #eef5ff;
                font-size: 11px;
                font-family: 'JetBrains Mono', Consolas, monospace;
            }
            QLineEdit:focus {
                border-color: #38bdf8;
            }
            QCheckBox {
                color: #d6e2f5;
                font-size: 11.5px;
                font-weight: 600;
                spacing: 10px;
                background: transparent;
            }
            QCheckBox::indicator {
                width: 17px;
                height: 17px;
                border: 1.5px solid #2e4066;
                border-radius: 5px;
                background-color: #080c17;
            }
            QCheckBox::indicator:hover {
                border-color: #38bdf8;
            }
            QCheckBox::indicator:checked {
                background-color: #13223e;
                border: 1.5px solid #38bdf8;
                image: url("__CHK_ICO__");
            }
            QProgressBar {
                background-color: #0d1424;
                border: 1px solid #22304f;
                border-radius: 7px;
                height: 14px;
                text-align: center;
                color: transparent;
            }
            QProgressBar::chunk {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                    stop:0.0 #06b6d4, stop:0.5 #7c3aed, stop:1.0 #e879f9);
                border-radius: 6px;
            }
        """.replace("__CHK_ICO__", chk_ico)
        self.setStyleSheet(sheet)

        central = QWidget(self)
        central.setObjectName("setupCentral")
        central.setStyleSheet("QWidget#setupCentral { background: transparent; }")
        self.setCentralWidget(central)
        outer = QVBoxLayout(central)
        outer.setContentsMargins(10, 10, 10, 10)
        outer.setSpacing(0)

        # Rounded Floating Shell
        shell = QFrame(central)
        shell.setObjectName("setupShell")
        shell.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        shell.setStyleSheet("""
            QFrame#setupShell {
                background-color: #0b101d;
                border: 1px solid #243352;
                border-radius: 16px;
            }
        """)
        shell_layout = QHBoxLayout(shell)
        shell_layout.setContentsMargins(0, 0, 0, 0)
        shell_layout.setSpacing(0)

        # =====================================================================
        # LEFT SIDEBAR: BRANDING + VISUAL STEPPER
        # =====================================================================
        sidebar = QFrame(shell)
        sidebar.setObjectName("leftSidebar")
        sidebar.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        sidebar.setStyleSheet("""
            QFrame#leftSidebar {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                    stop:0.0 #0f172a, stop:0.55 #0c1222, stop:1.0 #140d26);
                border-right: 1px solid #1e2a45;
                border-top-left-radius: 15px;
                border-bottom-left-radius: 15px;
            }
        """)
        sidebar.setFixedWidth(252)
        sb_lay = QVBoxLayout(sidebar)
        sb_lay.setContentsMargins(20, 22, 20, 18)
        sb_lay.setSpacing(10)

        # Brand Banner PNG
        banner_path = get_resource_path("assets/icons/header_banner.png")
        lbl_brand = QLabel(sidebar)
        lbl_brand.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        if os.path.exists(banner_path):
            pix = QPixmap(banner_path)
            if not pix.isNull():
                lbl_brand.setPixmap(pix.scaledToHeight(34, Qt.TransformationMode.SmoothTransformation))
            else:
                lbl_brand.setText("MixTrix Composer")
                lbl_brand.setStyleSheet("color: #38bdf8; font-size: 16px; font-weight: 800;")
        else:
            lbl_brand.setText("MixTrix Composer")
            lbl_brand.setStyleSheet("color: #38bdf8; font-size: 16px; font-weight: 800;")
        sb_lay.addWidget(lbl_brand)

        lbl_ver = QLabel(f"v{self.app_version} Studio Pro  •  Official Setup", sidebar)
        lbl_ver.setStyleSheet(
            "color: #8fb4df; font-size: 10px; font-weight: 600; "
            "background-color: rgba(56, 189, 248, 0.10); border: 1px solid rgba(56, 189, 248, 0.25); "
            "border-radius: 10px; padding: 3px 10px;"
        )
        lbl_ver.setFixedHeight(22)
        sb_lay.addWidget(lbl_ver)

        sb_lay.addSpacing(14)

        # 5-Step Vertical Stepper
        steps_meta = [
            ("01", "Selamat Datang"),
            ("02", "Lokasi Instalasi"),
            ("03", "Opsi & Pintasan"),
            ("04", "Memasang"),
            ("05", "Selesai"),
        ]
        self._step_items.clear()
        for num, label in steps_meta:
            row_f = QFrame(sidebar)
            row_f.setObjectName(f"stepRow_{num}")
            row_f.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
            row_f.setFixedHeight(38)
            rl = QHBoxLayout(row_f)
            rl.setContentsMargins(10, 4, 10, 4)
            rl.setSpacing(10)
            badge = QLabel(num, row_f)
            badge.setFixedSize(24, 24)
            badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
            txt = QLabel(label, row_f)
            rl.addWidget(badge)
            rl.addWidget(txt, 1)
            sb_lay.addWidget(row_f)
            self._step_items.append((row_f, badge, txt, num))

        sb_lay.addStretch()

        # Subtle bottom info card
        self.lbl_copy = QLabel("© 2026 MixTrix Controller Team\nLED Umbrella & Costume Sequencer", sidebar)
        self.lbl_copy.setStyleSheet("color: #5b6d8c; font-size: 9.5px; line-height: 140%;")
        sb_lay.addWidget(self.lbl_copy)

        shell_layout.addWidget(sidebar)

        # =====================================================================
        # RIGHT CONTENT WORKSPACE: CUSTOM TITLEBAR + STACK + FOOTER
        # =====================================================================
        right_col = QWidget(shell)
        right_col.setStyleSheet("background: transparent;")
        rc_lay = QVBoxLayout(right_col)
        rc_lay.setContentsMargins(0, 0, 0, 0)
        rc_lay.setSpacing(0)

        # Top Gradient Accent Line
        accent_line = QFrame(right_col)
        accent_line.setFixedHeight(2)
        accent_line.setStyleSheet(
            "background: qlineargradient(x1:0, y1:0, x2:1, y2:0, "
            "stop:0.0 #06b6d4, stop:0.5 #7c3aed, stop:1.0 #e879f9); border: none;"
        )
        rc_lay.addWidget(accent_line)

        # Custom Window Titlebar (Draggable + Min/Close Rounded Buttons)
        title_bar = QFrame(right_col)
        title_bar.setFixedHeight(44)
        title_bar.setStyleSheet("background: transparent; border: none;")
        tb_lay = QHBoxLayout(title_bar)
        tb_lay.setContentsMargins(24, 8, 14, 4)
        tb_lay.setSpacing(6)

        self.lbl_step_tag = QLabel("STEP 1 OF 5", title_bar)
        self.lbl_step_tag.setStyleSheet("color: #6b7fa3; font-size: 9.5px; font-weight: 700; letter-spacing: 1px;")
        tb_lay.addWidget(self.lbl_step_tag)
        tb_lay.addStretch()

        # Language Selector Pills (English Default | Bahasa Indonesia) with crisp vector flags
        self.lang = "en"
        lang_pill_qss = """
            QPushButton {
                background-color: rgba(18, 26, 46, 200);
                color: #93a7c7;
                border: 1px solid #243352;
                border-radius: 10px;
                padding: 2px 9px;
                font-size: 10px;
                font-weight: 700;
                min-height: 22px;
            }
            QPushButton:hover { border-color: #38bdf8; color: #ffffff; }
            QPushButton:checked {
                background-color: rgba(56, 189, 248, 0.22);
                color: #ffffff;
                border-color: #38bdf8;
            }
        """
        self.btn_lang_en = QPushButton("English", title_bar)
        self.btn_lang_en.setIcon(self._make_flag_icon("en"))
        self.btn_lang_en.setCheckable(True)
        self.btn_lang_en.setChecked(True)
        self.btn_lang_en.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_lang_en.setStyleSheet(lang_pill_qss)
        self.btn_lang_en.clicked.connect(lambda: self._apply_setup_language("en"))
        tb_lay.addWidget(self.btn_lang_en)

        self.btn_lang_id = QPushButton("Indonesia", title_bar)
        self.btn_lang_id.setIcon(self._make_flag_icon("id"))
        self.btn_lang_id.setCheckable(True)
        self.btn_lang_id.setChecked(False)
        self.btn_lang_id.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_lang_id.setStyleSheet(lang_pill_qss)
        self.btn_lang_id.clicked.connect(lambda: self._apply_setup_language("id"))
        tb_lay.addWidget(self.btn_lang_id)

        tb_lay.addSpacing(6)

        btn_min = QPushButton("—", title_bar)
        btn_min.setObjectName("winCtrlBtn")
        btn_min.setFixedSize(26, 26)
        btn_min.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_min.clicked.connect(self.showMinimized)
        tb_lay.addWidget(btn_min)

        self.btn_win_close = QPushButton("✕", title_bar)
        self.btn_win_close.setObjectName("winCloseBtn")
        self.btn_win_close.setFixedSize(26, 26)
        self.btn_win_close.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_win_close.clicked.connect(self.close)
        tb_lay.addWidget(self.btn_win_close)
        rc_lay.addWidget(title_bar)

        # Stacked Pages
        self.stack = QStackedWidget(right_col)
        self.stack.setStyleSheet("background: transparent;")
        rc_lay.addWidget(self.stack, 1)

        self._create_welcome_page()
        self._create_directory_page()
        self._create_options_page()
        self._create_progress_page()
        self._create_finish_page()

        # Footer Navigation Bar
        footer_frame = QFrame(right_col)
        footer_frame.setFixedHeight(62)
        footer_frame.setStyleSheet(
            "background-color: #0a0f1c; border-top: 1px solid #1b263d; "
            "border-bottom-right-radius: 15px;"
        )
        self.footer_layout = QHBoxLayout(footer_frame)
        self.footer_layout.setContentsMargins(24, 12, 22, 12)
        self.footer_layout.setSpacing(8)

        self.btn_cancel = QPushButton("Batal", footer_frame)
        self.btn_cancel.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_cancel.clicked.connect(self.close)
        self.footer_layout.addWidget(self.btn_cancel)

        self.footer_layout.addStretch()

        self.btn_quick_install = QPushButton("⚡ Pasang Cepat", footer_frame)
        self.btn_quick_install.setObjectName("quickInstallBtn")
        self.btn_quick_install.setToolTip("Langsung pasang ke folder default dengan pintasan Desktop & Start Menu")
        self.btn_quick_install.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_quick_install.clicked.connect(self._quick_install)
        self.footer_layout.addWidget(self.btn_quick_install)

        self.btn_back = QPushButton("← Kembali", footer_frame)
        self.btn_back.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_back.clicked.connect(self._go_back)
        self.footer_layout.addWidget(self.btn_back)

        self.btn_next = QPushButton("Lanjut →", footer_frame)
        self.btn_next.setObjectName("primarySetupBtn")
        self.btn_next.setFixedHeight(32)
        self.btn_next.setStyleSheet("""
            QPushButton#primarySetupBtn {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                    stop:0.0 #06b6d4, stop:0.5 #7c3aed, stop:1.0 #d946ef);
                color: #ffffff;
                border: 1px solid rgba(165, 243, 252, 0.72);
                border-radius: 16px;
                padding: 0px 22px;
                font-size: 11.5px;
                font-weight: 700;
            }
            QPushButton#primarySetupBtn:hover {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                    stop:0.0 #22d3ee, stop:0.5 #8b5cf6, stop:1.0 #e879f9);
                border-color: #ffffff;
            }
            QPushButton#primarySetupBtn:disabled {
                background: #141a2b;
                color: #55627d;
                border-color: #202a42;
            }
        """)
        self.btn_next.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_next.clicked.connect(self._go_next)
        self.footer_layout.addWidget(self.btn_next)

        rc_lay.addWidget(footer_frame)
        shell_layout.addWidget(right_col, 1)
        outer.addWidget(shell)

        self._update_navigation()
        try:
            saved_lang = str(QSettings("Mixtrix", "Composer").value("ui/language", "en") or "en").lower()
        except Exception:
            saved_lang = "en"
        self._apply_setup_language("en" if saved_lang == "en" else "id", persist=False)

    @staticmethod
    def _make_flag_icon(code: str) -> QIcon:
        from PySide6.QtGui import QPainter, QColor, QPen, QPainterPath
        from PySide6.QtCore import QRectF, QPointF
        w, h, dpr = 18, 12, 2
        pix = QPixmap(w * dpr, h * dpr)
        pix.setDevicePixelRatio(dpr)
        pix.fill(Qt.GlobalColor.transparent)
        p = QPainter(pix)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r = QRectF(0.5, 0.5, w - 1.0, h - 1.0)
        cp = QPainterPath()
        cp.addRoundedRect(r, 2.2, 2.2)
        p.save()
        p.setClipPath(cp)
        if code == "id":
            p.fillRect(QRectF(0, 0, w, h * 0.5), QColor("#e11d48"))
            p.fillRect(QRectF(0, h * 0.5, w, h * 0.5), QColor("#f8fafc"))
        else:
            p.fillRect(r, QColor("#1d4ed8"))
            p.setPen(QPen(QColor("#ffffff"), 2.2))
            p.drawLine(QPointF(0, 0), QPointF(w, h))
            p.drawLine(QPointF(w, 0), QPointF(0, h))
            p.setPen(QPen(QColor("#e11d48"), 0.9))
            p.drawLine(QPointF(0, 0), QPointF(w, h))
            p.drawLine(QPointF(w, 0), QPointF(0, h))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#ffffff"))
            p.drawRect(QRectF(0, h * 0.5 - 1.8, w, 3.6))
            p.drawRect(QRectF(w * 0.5 - 1.8, 0, 3.6, h))
            p.setBrush(QColor("#e11d48"))
            p.drawRect(QRectF(0, h * 0.5 - 1.0, w, 2.0))
            p.drawRect(QRectF(w * 0.5 - 1.0, 0, 2.0, h))
        p.restore()
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(255, 255, 255, 90), 0.8))
        p.drawRoundedRect(r, 2.2, 2.2)
        p.end()
        return QIcon(pix)

    def _apply_setup_language(self, lang: str, persist: bool = True):
        self.lang = "en" if str(lang).lower() == "en" else "id"
        en = (self.lang == "en")
        self.btn_lang_en.setChecked(en)
        self.btn_lang_id.setChecked(not en)

        # Save user's chosen language to QSettings only when explicitly selected/installed
        if persist:
            try:
                qs = QSettings("Mixtrix", "Composer")
                qs.setValue("ui/language", self.lang)
                qs.sync()
            except Exception:
                pass

        if hasattr(self, "lbl_copy"):
            self.lbl_copy.setText(
                "© 2026 MixTrix Controller Team\nLED Umbrella & Costume Sequencer"
                if en else
                "© 2026 MixTrix Controller Team\nSequencer Payung LED & Kostum LED"
            )

        step_labels = (
            ["Welcome", "Install Location", "Options & Shortcuts", "Installing", "Finish"]
            if en else
            ["Selamat Datang", "Lokasi Instalasi", "Opsi & Pintasan", "Memasang", "Selesai"]
        )
        for idx, (_, _, txt_lbl, _) in enumerate(self._step_items):
            if idx < len(step_labels):
                txt_lbl.setText(step_labels[idx])

        # Welcome Page
        if hasattr(self, "lbl_welcome_title"):
            self.lbl_welcome_title.setText("Welcome to MixTrix Composer" if en else "Selamat Datang di MixTrix Composer")
            self.lbl_welcome_sub.setText(
                "Professional LED lighting & spatial choreography studio for LED Umbrella and LED Costume performances. "
                "Click Quick Install to install immediately, or Next to customize."
                if en else
                "Studio koreografi cahaya LED profesional untuk pertunjukan Payung LED dan Kostum LED. "
                "Klik Pasang Cepat untuk langsung menginstall, atau Lanjut untuk kustomisasi."
            )
            feat_meta = (
                [
                    ("◈", "#38bdf8", "Advance 3D Stage", "Interactive 3D/2D stage blocking, GPU OpenGL & 1080p MP4 export."),
                    ("◉", "#a78bfa", "Multi-Device Core", "Supports 1,352-LED Umbrella & 320-LED Volumetric Costume."),
                    ("⚡", "#34d399", "Direct USB Sync", "Fast render & direct USB upload to MixTrix Controller Bank."),
                    ("♪", "#f472b6", "Smart Timeline", "Auto Beat Marking, Multi-Clip Preset Combo & Live Mirror."),
                ]
                if en else
                [
                    ("◈", "#38bdf8", "Panggung 3D Advance", "Blocking formasi 3D/2D interaktif, GPU OpenGL & export 1080p."),
                    ("◉", "#a78bfa", "Multi-Device Core", "Mendukung Payung 1.352 LED & Kostum LED 320 LED."),
                    ("⚡", "#34d399", "Direct USB Sync", "Render & upload cepat langsung ke MixTrix Controller Bank."),
                    ("♪", "#f472b6", "Timeline Pintar", "Auto Beat Marking, Multi-Clip Preset Combo & Live Mirror."),
                ]
            )
            for h_lbl, b_lbl, (ico, col, ft_title, ft_desc) in zip(
                getattr(self, "_feat_headers", []),
                getattr(self, "_feat_bodies", []),
                feat_meta,
            ):
                h_lbl.setText(
                    f"<span style='color:{col}; font-size:13px;'>{ico}</span>  "
                    f"<span style='color:#eef5ff; font-size:11.5px; font-weight:700;'>{ft_title}</span>"
                )
                b_lbl.setText(ft_desc)

        # Directory Page
        if hasattr(self, "lbl_dir_title"):
            self.lbl_dir_title.setText("Choose Install Location" if en else "Pilih Lokasi Instalasi")
            self.lbl_dir_desc.setText(
                "MixTrix Composer will be installed in the folder below. Click 'Browse...' to choose another location."
                if en else
                "MixTrix Composer akan dipasang ke folder berikut. Klik 'Jelajah...' jika ingin memilih lokasi lain."
            )
            self.lbl_dir_fld.setText("Destination Folder" if en else "Folder Tujuan")
            if hasattr(self, "btn_browse_dir"):
                self.btn_browse_dir.setText("Browse..." if en else "Jelajah...")

        # Options Page
        if hasattr(self, "lbl_opt_title"):
            self.lbl_opt_title.setText("Options & Shortcuts" if en else "Opsi & Pintasan Tambahan")
            self.lbl_opt_desc.setText(
                "Select your preferred Windows shortcuts and file associations:"
                if en else
                "Pilih pintasan dan integrasi sistem Windows yang diinginkan:"
            )
            self.chk_desktop.setText("Create Desktop Shortcut" if en else "Buat pintasan di Desktop (Desktop Shortcut)")
            self.lbl_opt_desk_sub.setText(
                "Quick access to MixTrix Composer right from your Desktop."
                if en else
                "Akses cepat MixTrix Composer langsung dari layar utama Desktop."
            )
            self.chk_startmenu.setText("Create Start Menu Shortcut" if en else "Buat pintasan di Menu Start (Start Menu)")
            self.lbl_opt_sm_sub.setText(
                "Add MixTrix Composer to the Windows Start Menu app list."
                if en else
                "Tambahkan ke daftar aplikasi Windows Start Menu."
            )
            self.chk_assoc.setText("Associate MixTrix Project Files (.mtcp)" if en else "Daftarkan asosiasi file project MixTrix (.mtcp)")
            self.lbl_opt_assoc_sub.setText(
                "Open .mtcp project files directly by double-clicking in Windows Explorer."
                if en else
                "Buka file project .mtcp langsung dengan double-click di Windows Explorer."
            )

        # Progress & Finish Pages
        if hasattr(self, "lbl_prog_title"):
            self.lbl_prog_title.setText("Installing MixTrix Composer..." if en else "Memasang MixTrix Composer...")
        if hasattr(self, "btn_toggle_log") and hasattr(self, "txt_install_log"):
            arrow = "▾" if self.txt_install_log.isVisible() else "▸"
            self.btn_toggle_log.setText(f"{arrow} Technical Log" if en else f"{arrow} Lihat Detail Log")
        ms_titles = (
            [
                "Prepare & close active instance",
                "Extract files & verify runtime",
                "Create shortcuts & .mtcp integration",
                "Register Windows & GPU preferences",
            ]
            if en else
            [
                "Siapkan & tutup aplikasi aktif",
                "Ekstrak file & verifikasi runtime",
                "Buat pintasan & asosiasi .mtcp",
                "Registrasi Windows & optimasi GPU",
            ]
        )
        for idx_m, (_, _, mlbl) in enumerate(getattr(self, "_milestone_items", [])):
            if idx_m < len(ms_titles):
                mlbl.setText(ms_titles[idx_m])

        if hasattr(self, "lbl_fin_title"):
            self.lbl_fin_title.setText("Installation Complete!" if en else "Instalasi Berhasil!")
            self.lbl_fin_sub.setText(
                f"MixTrix Composer v{self.app_version} Studio Pro is ready to use."
                if en else
                f"MixTrix Composer v{self.app_version} Studio Pro siap digunakan."
            )
            self.lbl_finish_desc.setText(
                "MixTrix Composer and shortcuts have been installed cleanly on your computer.\n"
                "Connect your MixTrix Controller via USB to try Live Mirror & Render Bank right away."
                if en else
                "Aplikasi dan pintasan telah terpasang dengan bersih di komputer Anda.\n"
                "Hubungkan MixTrix Controller melalui USB untuk langsung mencoba Live Mirror & Render Bank."
            )
            self.chk_launch.setText("Launch MixTrix Composer now" if en else "Jalankan MixTrix Composer sekarang")

        self._update_disk_space_label()
        self._refresh_upgrade_badges()

        # Footer buttons
        self.btn_cancel.setText("Cancel" if en else "Batal")
        self.btn_quick_install.setText("⚡ Quick Install" if en else "⚡ Pasang Cepat")
        self.btn_quick_install.setToolTip(
            "Install right away to default folder with Desktop & Start Menu shortcuts"
            if en else
            "Langsung pasang ke folder default dengan pintasan Desktop & Start Menu"
        )
        self.btn_back.setText("← Back" if en else "← Kembali")
        self._update_navigation()

    def _update_stepper(self, active_idx: int):
        en = (getattr(self, "lang", "en") == "en")
        self.lbl_step_tag.setText(f"STEP {active_idx + 1} OF 5" if en else f"LANGKAH {active_idx + 1} DARI 5")
        for i, (row_f, badge, txt, num) in enumerate(self._step_items):
            obj = row_f.objectName()
            if i < active_idx:
                row_f.setStyleSheet(
                    f"QFrame#{obj} {{ background: rgba(16, 185, 129, 0.12); border: 1px solid rgba(16, 185, 129, 0.30); border-radius: 10px; }}"
                )
                badge.setText("✓")
                badge.setStyleSheet("background: #10b981; color: #041510; border: none; border-radius: 12px; font-size: 11px; font-weight: 800;")
                txt.setStyleSheet("color: #6ee7b7; background: transparent; border: none; font-size: 11px; font-weight: 600;")
            elif i == active_idx:
                row_f.setStyleSheet(
                    f"QFrame#{obj} {{ background: qlineargradient(x1:0, y1:0, x2:1, y2:0, "
                    "stop:0 rgba(6, 182, 212, 0.22), stop:1 rgba(124, 58, 237, 0.24)); "
                    "border: 1px solid rgba(56, 189, 248, 0.55); border-radius: 10px; }}"
                )
                badge.setText(num)
                badge.setStyleSheet(
                    "background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #06b6d4, stop:1 #8b5cf6); "
                    "color: #ffffff; border: none; border-radius: 12px; font-size: 10px; font-weight: 800;"
                )
                txt.setStyleSheet("color: #ffffff; background: transparent; border: none; font-size: 11.5px; font-weight: 700;")
            else:
                row_f.setStyleSheet(f"QFrame#{obj} {{ background: transparent; border: 1px solid transparent; border-radius: 10px; }}")
                badge.setText(num)
                badge.setStyleSheet("background: #162036; color: #6e83a8; border: none; border-radius: 12px; font-size: 10px; font-weight: 700;")
                txt.setStyleSheet("color: #7b90b5; background: transparent; border: none; font-size: 11px; font-weight: 500;")

    def _create_welcome_page(self):
        page = QWidget(self)
        layout = QVBoxLayout(page)
        layout.setContentsMargins(26, 8, 26, 16)
        layout.setSpacing(12)

        hdr_w_row = QHBoxLayout()
        hdr_w_row.setSpacing(8)
        self.lbl_welcome_title = QLabel("Welcome to MixTrix Composer", page)
        self.lbl_welcome_title.setStyleSheet("color: #f1f6ff; font-size: 18px; font-weight: 800;")
        hdr_w_row.addWidget(self.lbl_welcome_title)
        hdr_w_row.addStretch()

        self.lbl_welcome_upgrade = QLabel("", page)
        self.lbl_welcome_upgrade.setVisible(False)
        self.lbl_welcome_upgrade.setStyleSheet(
            "color: #34d399; font-size: 10px; font-weight: 700; "
            "background-color: rgba(16, 185, 129, 0.14); border: 1px solid rgba(52, 211, 153, 0.45); "
            "border-radius: 10px; padding: 3px 10px;"
        )
        hdr_w_row.addWidget(self.lbl_welcome_upgrade)
        layout.addLayout(hdr_w_row)

        self.lbl_welcome_sub = QLabel(
            "Professional LED & POV sequencing studio for LED Umbrella and Leviwand performances. "
            "Click Quick Install to install immediately, or Next to customize.",
            page
        )
        self.lbl_welcome_sub.setWordWrap(True)
        self.lbl_welcome_sub.setStyleSheet("color: #93a7c7; font-size: 11px; line-height: 145%;")
        layout.addWidget(self.lbl_welcome_sub)

        # 2x2 Rounded Feature Cards
        grid = QGridLayout()
        grid.setSpacing(10)
        self._feat_headers = []
        self._feat_bodies = []
        features = [
            ("◈", "#38bdf8", "Advance 3D Stage", "Interactive 3D/2D stage blocking, GPU OpenGL & 1080p MP4 export."),
            ("◉", "#a78bfa", "Multi-Device Core", "Supports 1,352-LED Umbrella & 320-LED Volumetric Costume."),
            ("⚡", "#34d399", "Direct USB Sync", "Fast render & direct USB upload to MixTrix Controller Bank."),
            ("♪", "#f472b6", "Smart Timeline", "Auto Beat Marking, Multi-Clip Preset Combo & Live Mirror."),
        ]
        for idx, (ico, col, title, desc) in enumerate(features):
            card = QFrame(page)
            card.setObjectName("featCard")
            card.setStyleSheet(
                "QFrame#featCard { background-color: #111829; border: 1px solid #1f2d47; border-radius: 12px; } "
                "QFrame#featCard QLabel { background: transparent; border: none; }"
            )
            cl = QVBoxLayout(card)
            cl.setContentsMargins(13, 11, 13, 11)
            cl.setSpacing(4)
            hdr = QLabel(f"<span style='color:{col}; font-size:13px;'>{ico}</span>  "
                         f"<span style='color:#eef5ff; font-size:11.5px; font-weight:700;'>{title}</span>", card)
            cl.addWidget(hdr)
            self._feat_headers.append(hdr)
            body = QLabel(desc, card)
            body.setWordWrap(True)
            body.setStyleSheet("color: #889cb8; font-size: 10px; line-height: 135%;")
            cl.addWidget(body)
            self._feat_bodies.append(body)
            grid.addWidget(card, idx // 2, idx % 2)

        layout.addLayout(grid)
        layout.addStretch()
        self.stack.addWidget(page)

    def _create_directory_page(self):
        page = QWidget(self)
        layout = QVBoxLayout(page)
        layout.setContentsMargins(26, 8, 26, 16)
        layout.setSpacing(14)

        self.lbl_dir_title = QLabel("Choose Install Location", page)
        self.lbl_dir_title.setStyleSheet("color: #f1f6ff; font-size: 18px; font-weight: 800;")
        layout.addWidget(self.lbl_dir_title)

        self.lbl_dir_desc = QLabel(
            "MixTrix Composer will be installed in the folder below. Click 'Browse...' to choose another location.",
            page
        )
        self.lbl_dir_desc.setWordWrap(True)
        self.lbl_dir_desc.setStyleSheet("color: #93a7c7; font-size: 11px;")
        layout.addWidget(self.lbl_dir_desc)

        # Rounded Path Card
        path_card = QFrame(page)
        path_card.setObjectName("setupCard")
        path_card.setStyleSheet(
            "QFrame#setupCard { background-color: #111829; border: 1px solid #1f2d47; border-radius: 12px; } "
            "QFrame#setupCard QLabel { background: transparent; border: none; }"
        )
        pl = QVBoxLayout(path_card)
        pl.setContentsMargins(16, 14, 16, 14)
        pl.setSpacing(10)

        self.lbl_dir_fld = QLabel("Destination Folder", path_card)
        self.lbl_dir_fld.setStyleSheet("color: #8fa5c8; font-size: 10px; font-weight: 700; letter-spacing: 0.5px;")
        pl.addWidget(self.lbl_dir_fld)

        dir_box = QHBoxLayout()
        dir_box.setSpacing(8)
        self.txt_install_dir = QLineEdit(self.default_install_dir, path_card)
        self.txt_install_dir.textChanged.connect(self._on_install_dir_changed)
        dir_box.addWidget(self.txt_install_dir, 1)

        self.btn_browse_dir = QPushButton("Browse...", path_card)
        self.btn_browse_dir.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_browse_dir.clicked.connect(self._browse_directory)
        dir_box.addWidget(self.btn_browse_dir)
        pl.addLayout(dir_box)

        space_row = QHBoxLayout()
        self.lbl_space = QLabel("", path_card)
        self.lbl_space.setStyleSheet("color: #6ee7b7; font-size: 10.5px; font-weight: 600;")
        space_row.addWidget(self.lbl_space, 1)

        self.lbl_dir_upgrade = QLabel("", path_card)
        self.lbl_dir_upgrade.setVisible(False)
        self.lbl_dir_upgrade.setStyleSheet(
            "color: #38bdf8; font-size: 10px; font-weight: 700; "
            "background-color: rgba(56, 189, 248, 0.14); border: 1px solid rgba(56, 189, 248, 0.45); "
            "border-radius: 8px; padding: 2px 8px;"
        )
        space_row.addWidget(self.lbl_dir_upgrade)
        pl.addLayout(space_row)

        layout.addWidget(path_card)
        layout.addStretch()
        self.stack.addWidget(page)

    def _create_options_page(self):
        page = QWidget(self)
        layout = QVBoxLayout(page)
        layout.setContentsMargins(26, 8, 26, 16)
        layout.setSpacing(12)

        self.lbl_opt_title = QLabel("Options & Shortcuts", page)
        self.lbl_opt_title.setStyleSheet("color: #f1f6ff; font-size: 18px; font-weight: 800;")
        layout.addWidget(self.lbl_opt_title)

        self.lbl_opt_desc = QLabel("Select your preferred Windows shortcuts and file associations:", page)
        self.lbl_opt_desc.setStyleSheet("color: #93a7c7; font-size: 11px;")
        layout.addWidget(self.lbl_opt_desc)

        def _mk_opt_card(chk_text: str, sub_text: str):
            c = QFrame(page)
            c.setObjectName("optCard")
            c.setStyleSheet(
                "QFrame#optCard { background-color: #111829; border: 1px solid #1f2d47; border-radius: 12px; } "
                "QFrame#optCard QLabel { background: transparent; border: none; }"
            )
            cl = QVBoxLayout(c)
            cl.setContentsMargins(14, 11, 14, 11)
            cl.setSpacing(3)
            chk = QCheckBox(chk_text, c)
            chk.setChecked(True)
            chk.setCursor(Qt.CursorShape.PointingHandCursor)
            cl.addWidget(chk)
            sub = QLabel(sub_text, c)
            sub.setStyleSheet("color: #7c91b2; font-size: 10px; padding-left: 27px;")
            cl.addWidget(sub)
            layout.addWidget(c)
            return chk, sub

        self.chk_desktop, self.lbl_opt_desk_sub = _mk_opt_card(
            "Create Desktop Shortcut",
            "Quick access to MixTrix Composer right from your Desktop."
        )
        self.chk_startmenu, self.lbl_opt_sm_sub = _mk_opt_card(
            "Create Start Menu Shortcut",
            "Add MixTrix Composer to the Windows Start Menu app list."
        )
        self.chk_assoc, self.lbl_opt_assoc_sub = _mk_opt_card(
            "Associate MixTrix Project Files (.mtcp)",
            "Open .mtcp project files directly by double-clicking in Windows Explorer."
        )

        layout.addStretch()
        self.stack.addWidget(page)

    def _create_progress_page(self):
        page = QWidget(self)
        layout = QVBoxLayout(page)
        layout.setContentsMargins(26, 8, 26, 16)
        layout.setSpacing(12)

        top_row = QHBoxLayout()
        self.lbl_prog_title = QLabel("Installing MixTrix Composer...", page)
        self.lbl_prog_title.setStyleSheet("color: #f1f6ff; font-size: 18px; font-weight: 800;")
        top_row.addWidget(self.lbl_prog_title)
        top_row.addStretch()

        self.lbl_pct_big = QLabel("0%", page)
        self.lbl_pct_big.setStyleSheet(
            "color: #38bdf8; font-size: 20px; font-weight: 800; font-family: 'JetBrains Mono', Consolas, monospace;"
        )
        top_row.addWidget(self.lbl_pct_big)
        layout.addLayout(top_row)

        self.lbl_extract_status = QLabel("Preparing installation...", page)
        self.lbl_extract_status.setStyleSheet("color: #93a7c7; font-size: 11px;")
        layout.addWidget(self.lbl_extract_status)

        self.progress_bar = QProgressBar(page)
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        layout.addWidget(self.progress_bar)

        # 4 Clean Milestone Cards
        ms_container = QFrame(page)
        ms_container.setObjectName("milestoneBox")
        ms_container.setStyleSheet(
            "QFrame#milestoneBox { background-color: #0e1526; border: 1px solid #1e2c48; border-radius: 10px; } "
            "QFrame#milestoneBox QLabel { background: transparent; border: none; }"
        )
        ms_lay = QVBoxLayout(ms_container)
        ms_lay.setContentsMargins(12, 10, 12, 10)
        ms_lay.setSpacing(6)
        self._milestone_items = []
        default_ms = [
            "Prepare & close active instance",
            "Extract files & verify runtime",
            "Create shortcuts & .mtcp integration",
            "Register Windows & GPU preferences",
        ]
        for idx_m, m_title in enumerate(default_ms):
            mr = QFrame(ms_container)
            mr.setFixedHeight(26)
            mrl = QHBoxLayout(mr)
            mrl.setContentsMargins(6, 2, 6, 2)
            mrl.setSpacing(10)
            mbadge = QLabel(f"{idx_m + 1}", mr)
            mbadge.setFixedSize(20, 20)
            mbadge.setAlignment(Qt.AlignmentFlag.AlignCenter)
            mlbl = QLabel(m_title, mr)
            mrl.addWidget(mbadge)
            mrl.addWidget(mlbl, 1)
            ms_lay.addWidget(mr)
            self._milestone_items.append((mr, mbadge, mlbl))
        layout.addWidget(ms_container)

        # Collapsible Technical Log Toggle
        log_hdr = QHBoxLayout()
        self.btn_toggle_log = QPushButton("▸ Technical Log", page)
        self.btn_toggle_log.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_toggle_log.setStyleSheet(
            "QPushButton { background: transparent; color: #7fa0c9; border: none; padding: 2px 4px; font-size: 10px; font-weight: 700; min-height: 20px; } "
            "QPushButton:hover { color: #38bdf8; }"
        )
        self.btn_toggle_log.clicked.connect(self._toggle_install_log)
        log_hdr.addWidget(self.btn_toggle_log)
        log_hdr.addStretch()
        layout.addLayout(log_hdr)

        self.txt_install_log = QTextEdit(page)
        self.txt_install_log.setReadOnly(True)
        self.txt_install_log.setFixedHeight(104)
        self.txt_install_log.setVisible(False)
        self.txt_install_log.setStyleSheet("""
            QTextEdit {
                background-color: #080c17;
                color: #7c96bd;
                border: 1px solid #1c2842;
                border-radius: 10px;
                padding: 6px 10px;
                font-family: 'JetBrains Mono', Consolas, monospace;
                font-size: 9px;
            }
        """)
        layout.addWidget(self.txt_install_log)

        layout.addStretch()
        self.stack.addWidget(page)

    def _create_finish_page(self):
        page = QWidget(self)
        layout = QVBoxLayout(page)
        layout.setContentsMargins(26, 16, 26, 16)
        layout.setSpacing(14)

        # Glowing Success Checkmark Badge
        badge_row = QHBoxLayout()
        lbl_ok = QLabel("✓", page)
        lbl_ok.setFixedSize(56, 56)
        lbl_ok.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl_ok.setStyleSheet(
            "background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #10b981, stop:1 #06b6d4); "
            "color: #031512; font-size: 26px; font-weight: 900; border-radius: 28px;"
        )
        badge_row.addWidget(lbl_ok)
        badge_row.addSpacing(12)

        t_col = QVBoxLayout()
        t_col.setSpacing(3)
        self.lbl_fin_title = QLabel("Installation Complete!", page)
        self.lbl_fin_title.setStyleSheet("color: #6ee7b7; font-size: 20px; font-weight: 800;")
        t_col.addWidget(self.lbl_fin_title)
        self.lbl_fin_sub = QLabel(f"MixTrix Composer v{self.app_version} Studio Pro is ready to use.", page)
        self.lbl_fin_sub.setStyleSheet("color: #93a7c7; font-size: 11.5px;")
        t_col.addWidget(self.lbl_fin_sub)
        badge_row.addLayout(t_col)
        badge_row.addStretch()
        layout.addLayout(badge_row)

        info_card = QFrame(page)
        info_card.setObjectName("finishCard")
        info_card.setStyleSheet(
            "QFrame#finishCard { background-color: #111829; border: 1px solid #1f2d47; border-radius: 12px; } "
            "QFrame#finishCard QLabel { background: transparent; border: none; }"
        )
        il = QVBoxLayout(info_card)
        il.setContentsMargins(16, 14, 16, 14)
        il.setSpacing(10)

        self.lbl_finish_desc = QLabel(
            "Aplikasi dan pintasan telah terpasang dengan bersih di komputer Anda.\n"
            "Hubungkan MixTrix Controller melalui USB untuk langsung mencoba Live Mirror & Render Bank.",
            info_card
        )
        self.lbl_finish_desc.setWordWrap(True)
        self.lbl_finish_desc.setStyleSheet("color: #a9bad6; font-size: 11px; line-height: 145%;")
        il.addWidget(self.lbl_finish_desc)

        self.chk_launch = QCheckBox("Jalankan MixTrix Composer sekarang", info_card)
        self.chk_launch.setChecked(True)
        self.chk_launch.setCursor(Qt.CursorShape.PointingHandCursor)
        self.chk_launch.setStyleSheet("color: #38bdf8; font-weight: 700; font-size: 11.5px;")
        il.addWidget(self.chk_launch)

        layout.addWidget(info_card)
        layout.addStretch()
        self.stack.addWidget(page)

    def _on_install_dir_changed(self, _text: str):
        self._update_disk_space_label()
        self._refresh_upgrade_badges()

    def _update_disk_space_label(self):
        if not hasattr(self, "lbl_space") or not hasattr(self, "txt_install_dir"):
            return
        en = (getattr(self, "lang", "en") == "en")
        dest = self.txt_install_dir.text().strip() or self.default_install_dir
        req_mb = getattr(self, "required_mb", 210)
        free_str = ""
        low_space = False
        try:
            drive = os.path.splitdrive(os.path.abspath(dest))[0] or "C:"
            probe_root = drive + "\\"
            if os.path.exists(probe_root):
                free_gb = shutil.disk_usage(probe_root).free / (1024 ** 3)
                low_space = (free_gb * 1024.0) < (req_mb + 40)
                free_str = (
                    f"  •  Available: {free_gb:.1f} GB on {drive}"
                    if en else
                    f"  •  Tersedia: {free_gb:.1f} GB di {drive}"
                )
        except Exception:
            pass
        base_txt = (
            f"Space required: ~{req_mb} MB{free_str}"
            if en else
            f"Ruang dibutuhkan: ~{req_mb} MB{free_str}"
        )
        self.lbl_space.setText(base_txt)
        self.lbl_space.setStyleSheet(
            f"color: {'#fb7185' if low_space else '#6ee7b7'}; font-size: 10.5px; font-weight: 600;"
        )

    def _refresh_upgrade_badges(self):
        en = (getattr(self, "lang", "en") == "en")
        dest = self.txt_install_dir.text().strip() if hasattr(self, "txt_install_dir") else self.default_install_dir
        old_ver = get_installed_version(dest)
        has_exe = os.path.exists(os.path.join(dest, "Mixtrix Composer.exe")) if dest else False
        is_upgrade = bool(old_ver or has_exe)
        if is_upgrade:
            ver_part = f" (v{old_ver} → v{self.app_version})" if old_ver else f" (→ v{self.app_version})"
            txt = f"✦ Upgrade Detected{ver_part}" if en else f"✦ Update Terdeteksi{ver_part}"
        else:
            txt = ""
        for lbl_name in ("lbl_welcome_upgrade", "lbl_dir_upgrade"):
            lbl = getattr(self, lbl_name, None)
            if lbl is not None:
                lbl.setVisible(bool(is_upgrade))
                lbl.setText(txt)

    def _toggle_install_log(self):
        vis = not self.txt_install_log.isVisible()
        self.txt_install_log.setVisible(vis)
        en = (getattr(self, "lang", "en") == "en")
        arrow = "▾" if vis else "▸"
        self.btn_toggle_log.setText(f"{arrow} Technical Log" if en else f"{arrow} Lihat Detail Log")

    def _reset_milestones(self):
        for idx_m, (_, mbadge, mlbl) in enumerate(getattr(self, "_milestone_items", [])):
            mbadge.setText(f"{idx_m + 1}")
            mbadge.setStyleSheet("background: #162036; color: #6e83a8; border-radius: 10px; font-size: 9.5px; font-weight: 700;")
            mlbl.setStyleSheet("color: #7b90b5; font-size: 10.5px; font-weight: 500;")

    def _on_install_milestone(self, step_idx: int, state: str):
        items = getattr(self, "_milestone_items", [])
        if not (0 <= step_idx < len(items)):
            return
        _, mbadge, mlbl = items[step_idx]
        if state == "done":
            mbadge.setText("✓")
            mbadge.setStyleSheet("background: #10b981; color: #041510; border-radius: 10px; font-size: 10px; font-weight: 900;")
            mlbl.setStyleSheet("color: #6ee7b7; font-size: 10.5px; font-weight: 600;")
        else:
            mbadge.setText(f"{step_idx + 1}")
            mbadge.setStyleSheet("background: #0ea5e9; color: #ffffff; border-radius: 10px; font-size: 9.5px; font-weight: 800;")
            mlbl.setStyleSheet("color: #ffffff; font-size: 10.5px; font-weight: 700;")

    def _validate_install_dir(self, dest: str) -> bool:
        en = (getattr(self, "lang", "en") == "en")
        if not dest:
            _CyberSetupDialog(
                self,
                "Install Folder" if en else "Folder Instalasi",
                "Please choose an installation folder." if en else "Silakan tentukan folder instalasi.",
                ok_text="OK",
                accent="#f59e0b",
            ).exec()
            return False
        norm = os.path.normpath(dest)
        drive, tail = os.path.splitdrive(norm)
        if tail in ("", "\\", "/"):
            _CyberSetupDialog(
                self,
                "Invalid Folder" if en else "Folder Tidak Valid",
                f"Cannot install directly to drive root ({drive}\\). Please use a subfolder such as {drive}\\MixTrix Composer."
                if en else
                f"Tidak dapat memasang langsung ke root drive ({drive}\\). Pilih subfolder seperti {drive}\\MixTrix Composer.",
                ok_text="OK",
                accent="#f59e0b",
            ).exec()
            return False
        return True

    def _confirm_install_preconditions(self) -> bool:
        dest = self.txt_install_dir.text().strip()
        if not self._validate_install_dir(dest):
            return False
        if is_composer_running():
            en = (getattr(self, "lang", "en") == "en")
            dlg = _CyberSetupDialog(
                self,
                "MixTrix Composer is Running" if en else "MixTrix Composer Sedang Aktif",
                "MixTrix Composer is currently open. Please save your project first, then click 'Close & Continue' to proceed with installation."
                if en else
                "MixTrix Composer sedang terbuka. Simpan proyek Anda terlebih dahulu, lalu klik 'Tutup & Lanjutkan' untuk meneruskan instalasi.",
                ok_text="Close & Continue" if en else "Tutup & Lanjutkan",
                cancel_text="Cancel" if en else "Batal",
                accent="#38bdf8",
            )
            if dlg.exec() != QDialog.DialogCode.Accepted:
                return False
        return True

    def _quick_install(self):
        """1-Click Quick Install directly using default folder & standard shortcuts."""
        if not self._confirm_install_preconditions():
            return
        self.stack.setCurrentIndex(3)
        self._update_navigation()
        self._start_installation()

    def _browse_directory(self):
        en = (getattr(self, "lang", "en") == "en")
        d = QFileDialog.getExistingDirectory(
            self,
            "Choose Install Folder" if en else "Pilih Folder Instalasi",
            self.txt_install_dir.text(),
        )
        if d:
            norm = os.path.normpath(d)
            if os.path.basename(norm).lower() != "mixtrix composer":
                norm = os.path.join(norm, "Mixtrix Composer")
            self.txt_install_dir.setText(norm)

    def _go_next(self):
        cur = self.stack.currentIndex()
        if cur == 0:
            self.stack.setCurrentIndex(1)
        elif cur == 1:
            dest = self.txt_install_dir.text().strip()
            if not self._validate_install_dir(dest):
                return
            self.stack.setCurrentIndex(2)
        elif cur == 2:
            if not self._confirm_install_preconditions():
                return
            self.stack.setCurrentIndex(3)
            self._start_installation()
        elif cur == 4:
            # Finish button clicked -> launch cleanly as standard non-elevated user!
            if self.chk_launch.isChecked():
                install_dir = self.txt_install_dir.text().strip()
                exe_path = os.path.join(install_dir, "Mixtrix Composer.exe")
                launch_non_elevated(exe_path, install_dir)
            self.close()

        self._update_navigation()

    def _go_back(self):
        cur = self.stack.currentIndex()
        if cur in (1, 2):
            self.stack.setCurrentIndex(cur - 1)
        self._update_navigation()

    def _update_navigation(self):
        cur = self.stack.currentIndex()
        en = (getattr(self, "lang", "en") == "en")
        self._update_stepper(cur)
        self.btn_quick_install.setVisible(cur == 0)
        if cur == 0:
            self.btn_back.setVisible(False)
            self.btn_cancel.setVisible(True)
            self.btn_cancel.setEnabled(True)
            self.btn_win_close.setEnabled(True)
            self.btn_next.setText("Next →" if en else "Lanjut →")
            self.btn_next.setEnabled(True)
        elif cur == 1:
            self.btn_back.setVisible(True)
            self.btn_back.setEnabled(True)
            self.btn_cancel.setVisible(True)
            self.btn_cancel.setEnabled(True)
            self.btn_next.setText("Next →" if en else "Lanjut →")
            self.btn_next.setEnabled(True)
        elif cur == 2:
            self.btn_back.setVisible(True)
            self.btn_back.setEnabled(True)
            self.btn_cancel.setVisible(True)
            self.btn_cancel.setEnabled(True)
            self.btn_next.setText("Install Now" if en else "Pasang Sekarang")
            self.btn_next.setEnabled(True)
        elif cur == 3:
            self.btn_back.setVisible(False)
            self.btn_cancel.setEnabled(False)
            self.btn_win_close.setEnabled(False)
            self.btn_next.setText("Installing..." if en else "Memasang...")
            self.btn_next.setEnabled(False)
        elif cur == 4:
            self.btn_back.setVisible(False)
            self.btn_cancel.setVisible(False)
            self.btn_win_close.setEnabled(True)
            self.btn_next.setText("Launch MixTrix Composer" if en else "Mulai MixTrix Composer")
            self.btn_next.setEnabled(True)

    def _start_installation(self):
        try:
            qs = QSettings("Mixtrix", "Composer")
            qs.setValue("ui/language", getattr(self, "lang", "en"))
            qs.sync()
        except Exception:
            pass
        dest = self.txt_install_dir.text().strip()
        self._reset_milestones()
        self.progress_bar.setValue(0)
        if hasattr(self, "lbl_pct_big"):
            self.lbl_pct_big.setText("0%")
        if hasattr(self, "txt_install_log"):
            self.txt_install_log.clear()
            self.txt_install_log.append(f"[Setup] Target: {dest}")
        self.worker = ExtractWorker(
            payload_zip_path=self.payload_zip,
            install_dir=dest,
            create_desktop=self.chk_desktop.isChecked(),
            create_startmenu=self.chk_startmenu.isChecked(),
            associate_tcp=self.chk_assoc.isChecked(),
            lang=getattr(self, "lang", "en"),
            app_version=self.app_version,
        )
        self.worker.progress.connect(self._on_install_progress)
        self.worker.milestone.connect(self._on_install_milestone)
        self.worker.finished.connect(self._on_install_finished)
        self.worker.start()

    def _on_install_progress(self, pct: int, status: str):
        self.progress_bar.setValue(pct)
        if hasattr(self, "lbl_pct_big"):
            self.lbl_pct_big.setText(f"{int(pct)}%")
        self.lbl_extract_status.setText(status)
        if hasattr(self, "txt_install_log"):
            self.txt_install_log.append(f"[{int(pct):3d}%] {status}")

    def _on_install_finished(self, success: bool, message: str):
        if success:
            self.stack.setCurrentIndex(4)
            self._update_navigation()
        else:
            en = (getattr(self, "lang", "en") == "en")
            _CyberSetupDialog(
                self,
                "Installation Failed" if en else "Instalasi Gagal",
                message,
                ok_text="OK",
                accent="#fb7185",
            ).exec()
            self.stack.setCurrentIndex(2)
            self._update_navigation()


class SetupSplashScreen(QWidget):
    """Frameless MixTrix Setup Splash Screen (Header PNG + Animated Neon Loading Bar)."""
    ready = Signal()

    def __init__(self):
        super().__init__()
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.WindowStaysOnTopHint |
            Qt.WindowType.SplashScreen
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setFixedSize(520, 220)

        screen = QApplication.primaryScreen().geometry()
        self.move((screen.width() - 520) // 2, (screen.height() - 220) // 2)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(10, 10, 10, 10)

        card = QFrame(self)
        card.setStyleSheet("""
            QFrame {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                    stop:0.0 #060b18, stop:0.5 #090d1e, stop:1.0 #140924);
                border: 1.5px solid rgba(139, 92, 246, 0.70);
                border-radius: 14px;
            }
        """)
        lay = QVBoxLayout(card)
        lay.setContentsMargins(28, 22, 28, 20)
        lay.setSpacing(12)

        lbl_banner = QLabel(card)
        lbl_banner.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl_banner.setStyleSheet("background: transparent; border: none;")
        hdr_path = get_resource_path("assets/icons/header_banner.png")
        if os.path.exists(hdr_path):
            lbl_banner.setPixmap(QPixmap(hdr_path).scaledToHeight(74, Qt.TransformationMode.SmoothTransformation))
        else:
            lbl_banner.setText("MixTrix Composer")
            lbl_banner.setStyleSheet("color: #38f6ff; font-size: 22px; font-weight: bold; background: transparent; border: none;")
        lay.addWidget(lbl_banner)

        lay.addStretch()

        try:
            self._en = (str(QSettings("Mixtrix", "Composer").value("ui/language", "en") or "en").lower() == "en")
        except Exception:
            self._en = True

        self.lbl_status = QLabel("Preparing MixTrix Composer Setup..." if self._en else "Menyiapkan MixTrix Composer Setup...", card)
        self.lbl_status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_status.setStyleSheet("color: #a6b8d8; font-size: 11px; background: transparent; border: none;")
        lay.addWidget(self.lbl_status)

        self.pbar = QProgressBar(card)
        self.pbar.setFixedHeight(6)
        self.pbar.setTextVisible(False)
        self.pbar.setRange(0, 100)
        self.pbar.setStyleSheet("""
            QProgressBar {
                background-color: #11182c;
                border: none;
                border-radius: 3px;
            }
            QProgressBar::chunk {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #00e5ff, stop:0.5 #7c4dff, stop:1 #e040fb);
                border-radius: 3px;
            }
        """)
        lay.addWidget(self.pbar)
        outer.addWidget(card)

        self._val = 0
        self._timer = QTimer(self)
        self._timer.setInterval(20)
        self._timer.timeout.connect(self._tick)

    def start(self):
        self.show()
        self._timer.start()

    def _tick(self):
        self._val += 4
        if self._val < 40:
            self.lbl_status.setText("Preparing MixTrix Composer Setup..." if getattr(self, "_en", True) else "Menyiapkan MixTrix Composer Setup...")
        elif self._val < 80:
            self.lbl_status.setText("Verifying installation package & assets..." if getattr(self, "_en", True) else "Memeriksa paket instalasi & aset...")
        else:
            self.lbl_status.setText("Opening Setup Wizard..." if getattr(self, "_en", True) else "Membuka Setup Wizard...")
        self.pbar.setValue(min(100, self._val))
        if self._val >= 100:
            self._timer.stop()
            self.ready.emit()
            self.close()


def _close_native_bootstrap_splash():
    """Close Nuitka onefile native splash sentinel or PyInstaller splash cleanly so no 2nd window freezes."""
    try:
        parent_pid = os.environ.get("NUITKA_ONEFILE_PARENT")
        if parent_pid:
            splash_file = os.path.join(
                tempfile.gettempdir(),
                f"onefile_{int(parent_pid)}_splash_feedback.tmp",
            )
            if os.path.exists(splash_file):
                os.unlink(splash_file)
    except Exception:
        pass
    try:
        import pyi_splash
        if pyi_splash.is_alive():
            pyi_splash.close()
    except Exception:
        pass


def main():
    _close_native_bootstrap_splash()
    app = QApplication(sys.argv)
    wizard = SetupWizard()
    wizard.show()
    wizard.raise_()
    wizard.activateWindow()
    sys.exit(app.exec())

if __name__ == "__main__":
    main()
