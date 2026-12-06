"""
Resource path resolution helper for development and PyInstaller frozen runtime.
"""

import sys
import os

def get_base_dir() -> str:
    if "__compiled__" in globals() or getattr(sys, 'frozen', False):
        # Nuitka standalone or PyInstaller bundle
        if hasattr(sys, '_MEIPASS'):
            return sys._MEIPASS
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

def get_resource_path(relative_path: str) -> str:
    base = get_base_dir()
    candidate = os.path.join(base, relative_path)
    if os.path.exists(candidate):
        return candidate
    # Fallback to local cwd
    local_candidate = os.path.join(os.getcwd(), relative_path)
    if os.path.exists(local_candidate):
        return local_candidate
    return candidate

def get_user_writable_dir(subdir: str) -> str:
    """
    Returns a writable directory for user media, thumbnails, or custom assets.
    First tries base directory (e.g. assets/<subdir>). If not writable (e.g. in Program Files),
    falls back cleanly to %APPDATA%\\MixTrix Composer\\<subdir>.
    """
    res_path = get_resource_path(os.path.join("assets", subdir))
    try:
        os.makedirs(res_path, exist_ok=True)
        test_file = os.path.join(res_path, ".perm_test")
        with open(test_file, "w") as f:
            f.write("ok")
        os.remove(test_file)
        return res_path
    except Exception:
        pass

    appdata = os.environ.get("APPDATA", os.path.expanduser("~"))
    fallback_dir = os.path.join(appdata, "Mixtrix Composer", subdir)
    try:
        os.makedirs(fallback_dir, exist_ok=True)
    except Exception:
        pass
    return fallback_dir


def _is_app_install_dir(path_str: str) -> bool:
    """Returns True if path_str points inside the application installation folder (e.g., Program Files)."""
    if not path_str:
        return False
    try:
        norm = os.path.normcase(os.path.abspath(path_str))
        base = os.path.normcase(os.path.abspath(get_base_dir()))
        if norm == base or norm.startswith(base + os.sep):
            return True
        for pf_env in ("PROGRAMFILES", "PROGRAMFILES(X86)"):
            pf = os.environ.get(pf_env, "")
            if pf:
                pf_norm = os.path.normcase(os.path.abspath(pf))
                if norm == pf_norm or norm.startswith(pf_norm + os.sep):
                    return True
    except Exception:
        pass
    return False


def get_last_dialog_dir(category: str = "default", default_filename: str = "") -> str:
    """
    Returns the last directory chosen by the user for the given File Explorer category
    ('firmware', 'media', 'project', 'audio', 'export', 'image', 'default').
    Never falls back to Program Files / MixTrix installation directory.
    If default_filename is provided, joins it cleanly with the resolved directory.
    """
    chosen_dir = ""
    try:
        from PySide6.QtCore import QSettings
        qs = QSettings("Mixtrix", "Composer")
        for key in (f"last_dir/{category}", "last_dir/default"):
            val = str(qs.value(key, "") or "").strip()
            if val and os.path.isdir(val) and not _is_app_install_dir(val):
                chosen_dir = val
                break
    except Exception:
        pass

    if not chosen_dir:
        home = os.path.expanduser("~")
        if category == "firmware":
            candidates = [os.path.join(home, "Downloads"), os.path.join(home, "Documents"), home]
        else:
            candidates = [os.path.join(home, "Documents"), os.path.join(home, "Downloads"), home]
        for c in candidates:
            if c and os.path.isdir(c):
                chosen_dir = c
                break
        if not chosen_dir:
            chosen_dir = home

    if default_filename:
        return os.path.join(chosen_dir, default_filename)
    return chosen_dir


def remember_dialog_dir(path: str, category: str = "default") -> None:
    """Persists the directory of a user-selected file or folder for subsequent File Explorer opens."""
    if not path:
        return
    try:
        p = str(path).strip()
        if not p:
            return
        folder = p if os.path.isdir(p) else os.path.dirname(os.path.abspath(p))
        if not folder or not os.path.isdir(folder) or _is_app_install_dir(folder):
            return
        from PySide6.QtCore import QSettings
        qs = QSettings("Mixtrix", "Composer")
        qs.setValue(f"last_dir/{category}", folder)
        qs.setValue("last_dir/default", folder)
        qs.sync()
    except Exception:
        pass
