@echo off
REM Toro Seduto installer. Options: -WithKG -WithOllama -Dev
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1" %*
