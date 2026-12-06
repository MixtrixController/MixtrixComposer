"""
MixTrix Composer - Main Application Entry Point
Full Native Python Desktop GUI for LED Umbrella & Leviwand Sequencing
"""

import sys
import os

# Ensure current folder is in Python search path & switch working directory to app root
current_dir = os.path.dirname(os.path.abspath(__file__))
if getattr(sys, 'frozen', False) or "__compiled__" in globals():
    app_dir = os.path.dirname(os.path.abspath(sys.executable))
else:
    app_dir = current_dir

if os.path.exists(app_dir):
    try:
        os.chdir(app_dir)
    except Exception:
        pass

if current_dir not in sys.path:
    sys.path.insert(0, current_dir)
if app_dir not in sys.path:
    sys.path.insert(0, app_dir)

from src.core.gpu_prefer import configure_gpu_env, ensure_high_performance_gpu, should_use_opengl_canvas
configure_gpu_env()
ensure_high_performance_gpu()

from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QIcon, QSurfaceFormat
from PySide6.QtCore import Qt

if should_use_opengl_canvas():
    try:
        QApplication.setAttribute(Qt.ApplicationAttribute.AA_UseDesktopOpenGL, True)
        QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts, True)
        _fmt = QSurfaceFormat()
        _fmt.setSwapBehavior(QSurfaceFormat.SwapBehavior.DoubleBuffer)
        _fmt.setSwapInterval(0)
        QSurfaceFormat.setDefaultFormat(_fmt)
    except Exception:
        pass

from src.ui.main_window import MainWindow
from src.ui.splash_screen import FloatingSplashScreen
from src.core.file_association import register_tcp_association

def _install_crash_guard():
    """Logs unexpected Python exceptions instead of abruptly terminating the editor."""
    def _hook(exc_type, exc_value, exc_tb):
        if issubclass(exc_type, KeyboardInterrupt):
            sys.__excepthook__(exc_type, exc_value, exc_tb)
            return
        try:
            import traceback, time
            log_dir = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "Mixtrix Composer")
            os.makedirs(log_dir, exist_ok=True)
            log_path = os.path.join(log_dir, "crash.log")
            with open(log_path, "a", encoding="utf-8") as lf:
                lf.write(f"\n--- {time.strftime('%Y-%m-%d %H:%M:%S')} ---\n")
                traceback.print_exception(exc_type, exc_value, exc_tb, file=lf)
        except Exception:
            pass
        sys.__excepthook__(exc_type, exc_value, exc_tb)
    sys.excepthook = _hook


def main():
    _install_crash_guard()
    # Bypass Windows UIPI so Drag & Drop from Windows Explorer works even if run as Administrator
    if sys.platform == "win32":
        try:
            import ctypes
            WM_DROPFILES = 0x0233
            WM_COPYDATA = 0x004A
            WM_COPYGLOBALDATA = 0x0049
            MSGFLT_ADD = 1
            ctypes.windll.user32.ChangeWindowMessageFilter(WM_DROPFILES, MSGFLT_ADD)
            ctypes.windll.user32.ChangeWindowMessageFilter(WM_COPYDATA, MSGFLT_ADD)
            ctypes.windll.user32.ChangeWindowMessageFilter(WM_COPYGLOBALDATA, MSGFLT_ADD)
        except Exception:
            pass

    app = QApplication(sys.argv)
    app.setApplicationName("MixTrix Composer")
    app.setOrganizationName("MixTrix Tech")

    # Set Application Icon
    icon_path = os.path.join(current_dir, "assets", "icons", "app_icon.png")
    if os.path.exists(icon_path):
        app.setWindowIcon(QIcon(icon_path))

    # Show Floating Header Splash Screen
    splash = FloatingSplashScreen()
    splash.start_loading()

    # Look for any .mtcp (or legacy .tcp) project file argument (e.g. double-click in Windows Explorer)
    tcp_to_open = None
    for arg in sys.argv[1:]:
        cleaned = arg.strip('\"\'')
        if cleaned.lower().endswith((".mtcp", ".tcp")) and os.path.exists(cleaned):
            tcp_to_open = os.path.abspath(cleaned)
            break

    window = MainWindow()

    def on_splash_done():
        window.showMaximized()
        window.raise_()
        window.activateWindow()
        if sys.platform == "win32":
            try:
                import ctypes
                hwnd = int(window.winId())
                user32 = ctypes.windll.user32
                HWND_TOPMOST = -1
                HWND_NOTOPMOST = -2
                SWP_NOMOVE = 0x0002
                SWP_NOSIZE = 0x0001
                SWP_SHOWWINDOW = 0x0040
                # Bring newly launched MainWindow cleanly to the front above Chrome/other apps,
                # then immediately release TOPMOST so normal window switching still works.
                user32.SetWindowPos(hwnd, HWND_TOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_SHOWWINDOW)
                user32.SetWindowPos(hwnd, HWND_NOTOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_SHOWWINDOW)
                user32.SetForegroundWindow(hwnd)
            except Exception:
                pass
        if tcp_to_open:
            try:
                window.open_project_file(tcp_to_open)
            except Exception:
                pass

    splash.finished.connect(on_splash_done)

    # Automatically register .tcp file extension in Windows HKCU registry
    try:
        register_tcp_association()
    except Exception:
        pass

    sys.exit(app.exec())

if __name__ == "__main__":
    main()
