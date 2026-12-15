@echo off
cd /d "%~dp0"
if exist "venv_whisperx\Scripts\python.exe" (
    "venv_whisperx\Scripts\python.exe" download_models.py %*
) else (
    python download_models.py %*
)
pause
