"""
Windows File Association Helper for MixTrix Composer:
Registers .tcp (MixTrix Composer Project) file extension in Windows Registry (HKCU)
so double-clicking any .tcp file in Windows Explorer opens it directly in MixTrix Composer.
Uses HKEY_CURRENT_USER so no Administrator elevation is required!
"""

import sys
import os
import winreg

def register_tcp_association(exe_path: str = None) -> bool:
    """
    Registers .tcp file extension in HKCU and Windows Shell so double-clicking
    any .tcp file in Windows Explorer opens it directly in MixTrix Composer.
    """
    if sys.platform != "win32":
        return False

    try:
        exe_name = os.path.basename(sys.executable).lower()
        is_compiled = bool(getattr(sys, "frozen", False) or "__compiled__" in globals() or exe_name not in ("python.exe", "pythonw.exe"))
        if not exe_path:
            if is_compiled:
                exe_path = os.path.abspath(sys.executable)
            else:
                main_py = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "main.py"))
                exe_path = f'"{sys.executable}" "{main_py}"'

        cmd_str = f'"{exe_path}" "%1"' if not exe_path.startswith('"') else f'{exe_path} "%1"'

        # 1. Register .mtcp (and legacy .tcp) extension mapping to ProgId "MixtrixComposer.Project"
        prog_id = "MixtrixComposer.Project"
        for ext in (".mtcp", ".tcp"):
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, rf"Software\Classes\{ext}") as key:
                winreg.SetValue(key, "", winreg.REG_SZ, prog_id)
                winreg.SetValueEx(key, "Content Type", 0, winreg.REG_SZ, "application/x-mixtrix-project")
                winreg.SetValueEx(key, "PerceivedType", 0, winreg.REG_SZ, "document")

            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, rf"Software\Classes\{ext}\OpenWithProgids") as key:
                winreg.SetValueEx(key, prog_id, 0, winreg.REG_NONE, b"")

        # 2. Register ProgId details, description, icon, and open command
        prog_key_path = rf"Software\Classes\{prog_id}"
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, prog_key_path) as key:
            winreg.SetValue(key, "", winreg.REG_SZ, "MixTrix Composer Project File")
            winreg.SetValueEx(key, "FriendlyTypeName", 0, winreg.REG_SZ, "MixTrix Composer Project")

        # Default Icon (prefer .ico with explicit icon index ,0 for Windows Explorer compatibility)
        from .path_utils import get_resource_path
        app_icon = get_resource_path(os.path.join("assets", "icons", "app_icon.ico"))
        if not os.path.exists(app_icon):
            app_icon = get_resource_path(os.path.join("assets", "icons", "app_icon.png"))
        if os.path.exists(app_icon):
            icon_val = f'"{app_icon}",0' if app_icon.lower().endswith(".ico") else f'"{app_icon}"'
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, rf"{prog_key_path}\DefaultIcon") as key:
                winreg.SetValue(key, "", winreg.REG_SZ, icon_val)

        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, rf"{prog_key_path}\shell\open\command") as key:
            winreg.SetValue(key, "", winreg.REG_SZ, cmd_str)

        # 3. Register Applications\Mixtrix Composer.exe
        app_key_path = r"Software\Classes\Applications\Mixtrix Composer.exe"
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, app_key_path) as key:
            winreg.SetValueEx(key, "FriendlyAppName", 0, winreg.REG_SZ, "MixTrix Composer")
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, rf"{app_key_path}\SupportedTypes") as key:
            winreg.SetValueEx(key, ".mtcp", 0, winreg.REG_SZ, "")
            winreg.SetValueEx(key, ".tcp", 0, winreg.REG_SZ, "")
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, rf"{app_key_path}\shell\open\command") as key:
            winreg.SetValue(key, "", winreg.REG_SZ, cmd_str)

        # 4. Windows 10/11 Explorer FileExts OpenWithProgids & OpenWithList (skip UserChoice as Explorer ACL protects it)
        try:
            for ext in (".mtcp", ".tcp"):
                with winreg.CreateKey(winreg.HKEY_CURRENT_USER, rf"Software\Microsoft\Windows\CurrentVersion\Explorer\FileExts\{ext}\OpenWithProgids") as key:
                    winreg.SetValueEx(key, prog_id, 0, winreg.REG_NONE, b"")

                with winreg.CreateKey(winreg.HKEY_CURRENT_USER, rf"Software\Microsoft\Windows\CurrentVersion\Explorer\FileExts\{ext}\OpenWithList") as key:
                    winreg.SetValueEx(key, "a", 0, winreg.REG_SZ, "Mixtrix Composer.exe")
                    winreg.SetValueEx(key, "MRUList", 0, winreg.REG_SZ, "a")
        except Exception:
            pass

        # 5. Notify Windows Shell about association change
        try:
            import ctypes
            ctypes.windll.shell32.SHChangeNotify(0x08000000, 0x0000, None, None) # SHCNE_ASSOCCHANGED
        except Exception:
            pass

        return True
    except Exception as e:
        print(f"[FileAssociation] Error: {e}")
        return False

if __name__ == "__main__":
    if register_tcp_association():
        print("Sukses mendaftarkan ekstensi file .tcp ke MixTrix Composer!")
    else:
        print("Gagal mendaftarkan ekstensi file .tcp.")
