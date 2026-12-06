"""
Build Script for Mixtrix Composer Setup Installer (setup.exe)
Creates the full Windows Setup installer executable (.exe)
"""

import os
import sys
import subprocess
import shutil
import zipfile
import time

def compress_payload(src_dir: str, out_zip: str):
    print("=" * 60)
    print(f"Step 1: Compressing application files from {src_dir}...")
    print(f"Destination archive: {out_zip}")
    t0 = time.time()
    os.makedirs(os.path.dirname(out_zip), exist_ok=True)
    
    total_files = 0
    with zipfile.ZipFile(out_zip, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for root, dirs, files in os.walk(src_dir):
            for file in files:
                if file.endswith(".old") or file.endswith(".tmp"):
                    continue
                full_path = os.path.join(root, file)
                rel_path = os.path.relpath(full_path, src_dir)
                zf.write(full_path, rel_path)
                total_files += 1

    size_mb = os.path.getsize(out_zip) / (1024 * 1024)
    elapsed = time.time() - t0
    print(f"Archived {total_files} files ({size_mb:.1f} MB) in {elapsed:.1f} seconds.")

    # Strict Verification
    found_dll = False
    found_exe = False
    with zipfile.ZipFile(out_zip, 'r') as zf:
        for n in zf.namelist():
            nl = n.lower()
            if "python311.dll" in nl:
                found_dll = True
            if "mixtrix composer.exe" in nl:
                found_exe = True

    if not found_dll:
        raise RuntimeError("CRITICAL ERROR: python311.dll is missing from app_payload.zip!")
    if not found_exe:
        raise RuntimeError("CRITICAL ERROR: Mixtrix Composer.exe is missing from app_payload.zip!")
    print("VERIFICATION: python311.dll & Mixtrix Composer.exe are present in app_payload.zip (OK)")
    print("=" * 60)

def build_installer(target: str = "nuitka"):
    base_dir = os.path.dirname(os.path.abspath(__file__))
    use_nuitka = (target.lower() == "nuitka" or "--nuitka" in sys.argv or "--pyinstaller" not in sys.argv)

    if use_nuitka:
        dist_app = os.path.join(base_dir, "dist_nuitka", "Mixtrix Composer")
        app_exe = os.path.join(dist_app, "Mixtrix Composer.exe")
        target_label = "Nuitka (C-Compiled Turbo Binary)"
        if not os.path.exists(app_exe):
            print(f"Step 0: Compiling latest Mixtrix Composer standalone with {target_label}...")
            import build_nuitka
            build_nuitka.build()
        else:
            print(f"Step 0: Standalone Mixtrix Composer.exe ({target_label}) is ready (OK)")
    else:
        dist_app = os.path.join(base_dir, "dist_release", "Mixtrix Composer")
        app_exe = os.path.join(dist_app, "Mixtrix Composer.exe")
        target_label = "PyInstaller (Standard Python Package)"
        if not os.path.exists(app_exe) or (time.time() - os.path.getmtime(app_exe) > 900):
            print(f"Step 0: Compiling latest Mixtrix Composer standalone with {target_label}...")
            import build_exe
            build_exe.build()
        else:
            print(f"Step 0: Standalone Mixtrix Composer.exe ({target_label}) is already freshly compiled (OK)")

    payload_zip = os.path.join(base_dir, "installer", "app_payload.zip")
    compress_payload(dist_app, payload_zip)

    # Write bundled version metadata from src/core/updater.py for setup_gui.py
    version_file = os.path.join(base_dir, "installer", "setup_version.txt")
    try:
        sys.path.insert(0, base_dir)
        from src.core.updater import APP_VERSION
        with open(version_file, "w", encoding="utf-8") as vf:
            vf.write(str(APP_VERSION).strip())
    except Exception:
        if not os.path.exists(version_file):
            with open(version_file, "w", encoding="utf-8") as vf:
                vf.write("3.5.3")

    python_exe = sys.executable
    setup_script = os.path.join(base_dir, "installer", "setup_gui.py")
    icon_path = os.path.join(base_dir, "assets", "icons", "app_icon.ico")
    assets_dir = os.path.join(base_dir, "assets")
    splash_path = os.path.join(base_dir, "assets", "setup_splash.png")
    dist_installer_dir = os.path.join(base_dir, "dist_installer")

    setup_use_nuitka = ("--pyinstaller" not in sys.argv)

    if setup_use_nuitka:
        print("\n" + "=" * 60)
        print("Step 2: Compiling Mixtrix_Composer_Setup.exe with Nuitka (Onefile mode)...")
        print("=" * 60)

        cmd = [
            python_exe, "-m", "nuitka",
            "--mode=onefile",
            "--assume-yes-for-downloads",
            "--windows-uac-admin",
            "--windows-console-mode=disable",
            "--enable-plugin=pyside6",
            f"--include-data-files={payload_zip}=app_payload.zip",
            f"--include-data-files={version_file}=setup_version.txt",
            f"--include-data-dir={assets_dir}=assets",
            f"--output-dir={dist_installer_dir}",
            "--output-filename=Mixtrix_Composer_Setup.exe",
        ]
        if os.path.exists(icon_path):
            cmd.append(f"--windows-icon-from-ico={icon_path}")
        if os.path.exists(splash_path):
            cmd.append(f"--onefile-windows-splash-screen-image={splash_path}")
        cmd.append(setup_script)
    else:
        print("\n" + "=" * 60)
        print("Step 2: Compiling setup.exe with PyInstaller...")
        print("=" * 60)

        cmd = [
            python_exe, "-m", "PyInstaller",
            "--name=setup",
            "--onefile",
            "--noconsole",
            "--noconfirm",
            f"--distpath={dist_installer_dir}",
            f"--add-data={payload_zip};.",
            f"--add-data={assets_dir};assets",
            "--collect-all=PySide6",
            f"--add-data={version_file};.",
        ]
        if os.path.exists(splash_path):
            cmd.append(f"--splash={splash_path}")
        cmd.append("--uac-admin")
        if os.path.exists(icon_path):
            cmd.append(f"--icon={icon_path}")
        cmd.append(setup_script)

    print("Running command:")
    print(" ".join(cmd))
    print()

    res = subprocess.run(cmd)

    setup_exe = os.path.join(dist_installer_dir, "setup.exe")
    named_setup_exe = os.path.join(dist_installer_dir, "Mixtrix_Composer_Setup.exe")
    dist_setup = os.path.join(base_dir, "dist", "setup.exe")
    dist_named_setup = os.path.join(base_dir, "dist", "Mixtrix_Composer_Setup.exe")
    root_named_setup = os.path.join(base_dir, "Mixtrix_Composer_Setup.exe")

    target_exe = None
    if os.path.exists(named_setup_exe):
        target_exe = named_setup_exe
    elif os.path.exists(setup_exe):
        target_exe = setup_exe

    if target_exe and os.path.exists(target_exe):
        try:
            if target_exe != named_setup_exe:
                shutil.copy2(target_exe, named_setup_exe)
            if target_exe != setup_exe:
                shutil.copy2(target_exe, setup_exe)
            os.makedirs(os.path.join(base_dir, "dist"), exist_ok=True)
            shutil.copy2(target_exe, dist_setup)
            shutil.copy2(target_exe, dist_named_setup)
            shutil.copy2(target_exe, root_named_setup)
        except Exception as e:
            print(f"Notice during copy: {e}")

        size_mb = os.path.getsize(target_exe) / (1024 * 1024)
        print("\n" + "=" * 60)
        print(f"INSTALLER BUILD SUCCESSFUL! ({size_mb:.1f} MB)")
        print(f"Available setup files:")
        print(f"1) {setup_exe}")
        print(f"2) {named_setup_exe}")
        print(f"3) {dist_setup}")
        print(f"4) {dist_named_setup}")
        print(f"5) {root_named_setup}")
        print("=" * 60)
    else:
        print("\n" + "=" * 60)
        print("INSTALLER BUILD FAILED with return code:", res.returncode)
        print("=" * 60)

if __name__ == "__main__":
    build_installer()
