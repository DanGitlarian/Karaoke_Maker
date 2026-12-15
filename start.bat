@echo off
setlocal
cd /d "%~dp0"
title Karaoke Maker

set "VPY=%~dp0venv_whisperx\Scripts\python.exe"
if not exist "%VPY%" (
    echo venv_whisperx was not found - run install.bat first.
    pause
    exit /b 1
)

if not exist "Songs\input" mkdir "Songs\input"

rem Missing models/tools are only reported here; download them with download_models.bat
"%VPY%" download_models.py --check

"%VPY%" "%~dp0applet\main.py"
if errorlevel 1 (
    echo.
    echo The applet closed with an error - see the messages above.
    pause
)
