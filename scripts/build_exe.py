"""
PyInstaller Build Script for Mixtrix Composer
Compiles the Python desktop application into a standalone Windows .exe
"""

import os
import sys
import subprocess
import shutil

def build():
    print("=" * 60)
    print("Building Mixtrix Composer Standalone Executable (.exe)")
    print("=" * 60)

    # Terminate any running instances of Mixtrix Composer
    try:
        subprocess.run(["taskkill", "/F", "/IM", "Mixtrix Composer.exe"], capture_output=True)
    except Exception:
        pass

    python_exe = sys.executable
    base_dir = os.path.dirname(os.path.abspath(__file__))
    script_path = os.path.join(base_dir, "main.py")
    icon_path = os.path.join(base_dir, "assets", "icons", "app_icon.ico")
    assets_dir = os.path.join(base_dir, "assets")

    # Target folders
    dist_release_dir = os.path.join(base_dir, "dist_release", "Mixtrix Composer")
    dist_dir = os.path.join(base_dir, "dist", "Mixtrix Composer")

    cmd = [
        python_exe, "-m", "PyInstaller",
        "--name=Mixtrix Composer",
        "--noconsole",
        "--noconfirm",
        "--distpath=dist_release",
        f"--add-data={assets_dir};assets",
        "--collect-all=PySide6",
        "--collect-all=cv2",
        "--collect-all=serial",
        "--collect-all=PIL",
        "--hidden-import=serial",
        "--hidden-import=serial.tools.list_ports",
    ]

    if os.path.exists(icon_path):
        cmd.append(f"--icon={icon_path}")

    cmd.append(script_path)

    print("Running PyInstaller command:")
    print(" ".join(cmd))
    print()

    res = subprocess.run(cmd)

    # Ensure runtime DLLs are also present in root folder next to executable
    internal_py_dll = os.path.join(dist_release_dir, "_internal", "python311.dll")
    if os.path.exists(internal_py_dll):
        try:
            shutil.copy2(internal_py_dll, os.path.join(dist_release_dir, "python311.dll"))
        except Exception:
            pass
    internal_vc = os.path.join(dist_release_dir, "_internal", "VCRUNTIME140.dll")
    if os.path.exists(internal_vc):
        try:
            shutil.copy2(internal_vc, os.path.join(dist_release_dir, "VCRUNTIME140.dll"))
        except Exception:
            pass

    # Sync to dist/Mixtrix Composer as well
    dist_release_exe = os.path.join(dist_release_dir, "Mixtrix Composer.exe")
    dist_exe = os.path.join(dist_dir, "Mixtrix Composer.exe")

    if os.path.exists(dist_release_exe):
        try:
            os.makedirs(dist_dir, exist_ok=True)
            # Copy all files from dist_release to dist
            for item in os.listdir(dist_release_dir):
                s = os.path.join(dist_release_dir, item)
                d = os.path.join(dist_dir, item)
                if os.path.isdir(s):
                    if os.path.exists(d):
                        try:
                            shutil.rmtree(d)
                        except Exception:
                            pass
                    try:
                        shutil.copytree(s, d, dirs_exist_ok=True)
                    except Exception:
                        pass
                else:
                    try:
                        shutil.copy2(s, d)
                    except Exception:
                        pass
        except Exception as e:
            print(f"Warning during sync to dist: {e}")

        # Also sync directly to installed AppData location if it exists
        local_app_dir = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Mixtrix Composer")
        if os.path.exists(local_app_dir):
            try:
                for item in os.listdir(dist_release_dir):
                    s = os.path.join(dist_release_dir, item)
                    d = os.path.join(local_app_dir, item)
                    if os.path.isdir(s):
                        shutil.copytree(s, d, dirs_exist_ok=True)
                    else:
                        shutil.copy2(s, d)
            except Exception as e:
                print(f"Notice syncing to local app dir: {e}")

        print("\n" + "=" * 60)
        print("BUILD SUCCESSFUL!")
        print(f"Executable ready in:")
        print(f"1) {dist_exe}")
        print(f"2) {dist_release_exe}")
        if os.path.exists(local_app_dir):
            print(f"3) {os.path.join(local_app_dir, 'Mixtrix Composer.exe')}")
        print("=" * 60)
    else:
        print("\n" + "=" * 60)
        print("BUILD FAILED with return code:", res.returncode)
        print("=" * 60)

if __name__ == "__main__":
    build()
