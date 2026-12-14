@echo off
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0build.ps1" -Semantic -Installer
if errorlevel 1 echo Build failed. See messages above.
pause
