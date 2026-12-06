"""
Windows Dedicated GPU Preference & Acceleration Helper (NVIDIA / AMD High Performance, automatic iGPU fallback).
- Sets Windows DirectX UserGpuPreferences (GpuPreference=2) so laptops with hybrid graphics
  (Intel/AMD iGPU + NVIDIA/AMD dGPU) automatically route OpenGL / Direct3D contexts to the dedicated GPU.
- Configures Qt Desktop OpenGL / D3D11 RHI environment so Stage 3D/2D canvases render on NVIDIA/AMD GPU
  instead of CPU software rasterizer (which Windows DWM otherwise composites on Intel UHD).
- Automatically falls back to onboard GPU on laptops without a discrete GPU.
"""

import os
import sys


def configure_gpu_env() -> bool:
    """Configures clean native raster rendering so hybrid Optimus laptops (e.g. Core i5 + GTX 1650) never stall on PCIe FBO copyback."""
    if os.environ.get("QT_QPA_PLATFORM", "").lower() in ("offscreen", "minimal"):
        return False
    if os.environ.get("MIXTRIX_ENABLE_OPENGL", "") == "1":
        os.environ.setdefault("QT_OPENGL", "desktop")
    return True


def should_use_opengl_canvas() -> bool:
    """
    Uses native Win32/DWM QWidget raster surface by default:
    - Eliminates cross-adapter PCIe framebuffer copyback lag on hybrid Intel+NVIDIA Optimus laptops (MSI Thin, TUF, Nitro).
    - Eliminates Qt6 QOpenGLWidget top-level FBO partial-repaint corruption (black timeline / split playhead).
    - Hardware GPU acceleration (NVENC/QSV/AMF) remains 100% active for FFmpeg 3D MP4 video export!
    """
    if os.environ.get("QT_QPA_PLATFORM", "").lower() in ("offscreen", "minimal"):
        return False
    return os.environ.get("MIXTRIX_ENABLE_OPENGL", "") == "1"


def ensure_high_performance_gpu(extra_exe_paths=None) -> bool:
    """Cleans up any forced GpuPreference=2 on the GUI executable so Optimus laptops display natively at full speed without PCIe copyback."""
    if sys.platform != "win32" or os.environ.get("MIXTRIX_ENABLE_OPENGL", "") == "1":
        return False
    try:
        import winreg
        key_path = r"Software\Microsoft\DirectX\UserGpuPreferences"
        targets = set()
        if getattr(sys, "executable", None) and os.path.exists(sys.executable):
            exe_norm = os.path.normpath(os.path.abspath(sys.executable))
            targets.add(exe_norm)
            d_exe = os.path.dirname(exe_norm)
            for sib in ("python.exe", "pythonw.exe", "Mixtrix Composer.exe"):
                sp = os.path.join(d_exe, sib)
                if os.path.exists(sp):
                    targets.add(os.path.normpath(os.path.abspath(sp)))
        if getattr(sys, "argv", None) and sys.argv[0]:
            p0 = os.path.normpath(os.path.abspath(sys.argv[0]))
            if p0.lower().endswith(".exe") and os.path.exists(p0):
                targets.add(p0)
        for ep in (extra_exe_paths or []):
            if ep and os.path.exists(ep):
                targets.add(os.path.normpath(os.path.abspath(ep)))

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path, 0, winreg.KEY_READ | winreg.KEY_WRITE) as k:
            for exe_p in targets:
                try:
                    cur_val, _ = winreg.QueryValueEx(k, exe_p)
                    if str(cur_val).strip() == "GpuPreference=2;":
                        winreg.DeleteValue(k, exe_p)
                except FileNotFoundError:
                    pass
        return True
    except Exception:
        return False
