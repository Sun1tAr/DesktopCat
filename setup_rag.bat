@echo off
setlocal
cd /d "%~dp0"
set PYTHONUTF8=1
if not exist ".venv\Scripts\python.exe" py -3 -m venv .venv
if errorlevel 1 goto failed
".venv\Scripts\python.exe" -m pip install -r requirements.txt -r requirements-semantic.txt
if errorlevel 1 goto failed
".venv\Scripts\python.exe" setup_rag.py
if errorlevel 1 goto failed
pause
exit /b 0
:failed
echo RAG setup failed. FTS5 still works.
pause
exit /b 1
