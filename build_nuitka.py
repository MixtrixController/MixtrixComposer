"""
Nuitka Build Script for Mixtrix Composer
Compiles the application into a high-performance C-compiled standalone Windows .exe using Nuitka.
"""

import os
import sys
import subprocess
import shutil

def build():
    print("=" * 65)
    print("Building Mixtrix Composer Standalone Executable with Nuitka")
    print("=" * 65)

    # 1. Terminate any running instances of Mixtrix Composer
    try:
        subprocess.run(["taskkill", "/F", "/IM", "Mixtrix Composer.exe"], capture_output=True)
    except Exception:
        pass

    python_exe = sys.executable
    base_dir = os.path.dirname(os.path.abspath(__file__))
    main_script = os.path.join(base_dir, "main.py")
    icon_path = os.path.join(base_dir, "assets", "icons", "app_icon.ico")
    assets_dir = os.path.join(base_dir, "assets")
    output_dir = os.path.join(base_dir, "dist_nuitka")

    # Clean previous build artifacts
    if os.path.exists(output_dir):
        try:
            shutil.rmtree(output_dir)
            print(f"Cleaned previous output directory: {output_dir}")
        except Exception as e:
            print(f"Note on cleaning output dir: {e}")

    old_build = os.path.join(base_dir, "build_nuitka")
    if os.path.exists(old_build):
        try:
            shutil.rmtree(old_build)
        except Exception:
            pass

    # 2. Assemble Nuitka Command
    cmd = [
        python_exe, "-m", "nuitka",
        "--mode=standalone",
        "--assume-yes-for-downloads",
        "--windows-console-mode=disable",
        "--enable-plugin=pyside6",
        "--include-qt-plugins=sensible,multimedia",
        "--include-module=PySide6.QtOpenGLWidgets",
        f"--include-data-dir={assets_dir}=assets",
        "--include-package=serial",
        "--include-package=serial.tools",
        "--include-package=esptool",
        "--include-package-data=esptool",
        "--include-package=esp_pylib",
        "--include-package=cryptography",
        "--include-package=intelhex",
        "--include-package=reedsolo",
        "--include-package=yaml",
        "--include-package=cv2",
        "--include-package=PIL",
        "--nofollow-import-to=*.tests",
        "--nofollow-import-to=scipy",
        f"--output-dir={output_dir}",
        "--output-filename=Mixtrix Composer.exe",
    ]

    if os.path.exists(icon_path):
        cmd.append(f"--windows-icon-from-ico={icon_path}")

    cmd.append(main_script)

    print("\nRunning Nuitka Command:")
    print(" ".join(cmd))
    print("\nStarting compilation (translating Python to C and compiling via GCC)...\n")

    res = subprocess.run(cmd)
    if res.returncode != 0:
        print(f"\n[ERROR] Nuitka compilation failed with exit code {res.returncode}")
        sys.exit(res.returncode)

    # 3. Post-build folder organization
    raw_dist = os.path.join(output_dir, "main.dist")
    final_dist = os.path.join(output_dir, "Mixtrix Composer")

    if os.path.exists(raw_dist):
        if os.path.exists(final_dist):
            try:
                shutil.rmtree(final_dist)
            except Exception:
                pass
        try:
            os.rename(raw_dist, final_dist)
            print(f"Renamed {raw_dist} -> {final_dist}")
        except Exception:
            final_dist = raw_dist

    # Verify assets copied
    dest_assets = os.path.join(final_dist, "assets")
    if not os.path.exists(dest_assets) and os.path.exists(assets_dir):
        try:
            shutil.copytree(assets_dir, dest_assets, dirs_exist_ok=True)
            print(f"Copied assets to {dest_assets}")
        except Exception as e:
            print(f"Warning copying assets: {e}")

    # Guarantee PySide6 multimedia plugins (FFmpeg / Windows Media) and FFmpeg DLLs exist in standalone dist
    try:
        import PySide6
        pyside_dir = os.path.dirname(PySide6.__file__)
        src_mm_plugin = os.path.join(pyside_dir, "plugins", "multimedia")
        dst_mm_plugin = os.path.join(final_dist, "PySide6", "qt-plugins", "multimedia")
        if os.path.exists(src_mm_plugin):
            shutil.copytree(src_mm_plugin, dst_mm_plugin, dirs_exist_ok=True)
            print(f"Verified Qt multimedia plugins in {dst_mm_plugin}")

        for fname in os.listdir(pyside_dir):
            fl = fname.lower()
            if fl.endswith(".dll") and any(
                fl.startswith(prefix)
                for prefix in ("avcodec", "avformat", "avutil", "swresample", "swscale", "qt6multimedia", "qt6spatialaudio")
            ):
                src_dll = os.path.join(pyside_dir, fname)
                dst_root = os.path.join(final_dist, fname)
                if not os.path.exists(dst_root):
                    shutil.copy2(src_dll, dst_root)
                dst_ps = os.path.join(final_dist, "PySide6", fname)
                if not os.path.exists(dst_ps) and os.path.exists(os.path.join(final_dist, "PySide6")):
                    shutil.copy2(src_dll, dst_ps)
        print("Verified FFmpeg & Qt6Multimedia shared DLLs in standalone package.")
    except Exception as e_mm:
        print(f"Warning verifying multimedia DLLs: {e_mm}")

    # Bundle standalone static ffmpeg.exe (from imageio-ffmpeg) so 1-pass GPU/CPU 3D MP4 + Audio export works on EVERY PC!
    try:
        import imageio_ffmpeg
        src_ff = imageio_ffmpeg.get_ffmpeg_exe()
        if src_ff and os.path.exists(src_ff):
            dst_ff = os.path.join(final_dist, "ffmpeg.exe")
            shutil.copy2(src_ff, dst_ff)
            print(f"Bundled standalone static ffmpeg.exe ({os.path.getsize(dst_ff) / (1024*1024):.1f} MB) -> {dst_ff}")
    except Exception as e_ff:
        print(f"Note: imageio-ffmpeg not bundled ({e_ff})")

    final_exe = os.path.join(final_dist, "Mixtrix Composer.exe")
    if not os.path.exists(final_exe):
        alt_exe = os.path.join(final_dist, "main.exe")
        if os.path.exists(alt_exe):
            os.rename(alt_exe, final_exe)

    print("\n" + "=" * 65)
    print("NUITKA BUILD SUCCESSFUL!")
    print("Standalone Executable ready at:")
    print(f"-> {final_exe}")
    print("=" * 65 + "\n")

if __name__ == "__main__":
    build()
