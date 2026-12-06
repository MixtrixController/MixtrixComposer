@echo off
title Asosiasi File .tcp ke Trisuka Composer
echo Mendaftarkan asosiasi file .tcp ke Windows...

set "EXE_PATH=%~dp0dist\Trisuka Composer\Trisuka Composer.exe"
if exist "%EXE_PATH%" (
    reg add "HKCU\Software\Classes\.tcp" /ve /d "TrisukaComposer.Project" /f >nul
    reg add "HKCU\Software\Classes\TrisukaComposer.Project" /ve /d "Trisuka Composer Project" /f >nul
    reg add "HKCU\Software\Classes\TrisukaComposer.Project\shell\open\command" /ve /d "\"%EXE_PATH%\" \"%%1\"" /f >nul
    echo Asosiasi berhasil untuk: %EXE_PATH%
) else (
    python "%~dp0src\core\file_association.py"
)

echo Selesai! File .tcp sekarang akan otomatis terbuka di Trisuka Composer.
pause
