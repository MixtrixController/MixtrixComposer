@echo off
echo Starting Trisuka Composer...
"C:\Users\mikai\AppData\Local\Programs\Python\Python311\python.exe" main.py
if %ERRORLEVEL% NEQ 0 (
    pause
)
