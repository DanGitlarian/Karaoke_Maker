@echo off
setlocal
cd /d "%~dp0"
title Karaoke Maker - Install

echo ============================================
echo   Karaoke Maker - one-time installation
echo ============================================
echo.
echo Needs: Python 3.11 (python.org) and VLC media player (64-bit).
echo.

rem install.bat full / install.bat light skips the question
set "KIND=%~1"
if /i "%KIND%"=="full" goto :chosen
if /i "%KIND%"=="light" goto :chosen
echo  1. Full  - exact word timing. About 2.5 GB of packages, NVIDIA graphics card recommended.
echo  2. Light - for weak PCs. Small download, no WhisperX, rougher word timing.
echo.
set "ANSWER="
set /p "ANSWER=Type 1 or 2 and press Enter [1]: "
set "KIND=full"
if "%ANSWER%"=="2" set "KIND=light"
:chosen
echo.
echo Chosen: %KIND%
if /i "%KIND%"=="light" (echo Light mode. Delete this file to use WhisperX and exact timing.>light.txt) else if exist light.txt del light.txt
echo.

if exist "venv_whisperx\Scripts\python.exe" (
    echo venv_whisperx already exists - updating packages in it.
    goto :packages
)

set "PY="
py -3.11 --version >nul 2>&1 && set "PY=py -3.11"
if not defined PY (
    python --version 2>nul | findstr /b /c:"Python 3.11" >nul && set "PY=python"
)
if not defined PY (
    echo [ERROR] Python 3.11 was not found. Install it from https://www.python.org/downloads/release/python-3119/
    echo         and tick "Add python.exe to PATH" / keep the "py launcher" option.
    pause
    exit /b 1
)

echo Creating virtual environment with %PY% ...
%PY% -m venv venv_whisperx
if errorlevel 1 (
    echo [ERROR] Could not create venv_whisperx
    pause
    exit /b 1
)

:packages
set "VPY=%~dp0venv_whisperx\Scripts\python.exe"
"%VPY%" -m pip install --upgrade pip setuptools wheel

echo.
if /i "%KIND%"=="light" (
    echo Installing the light packages...
    "%VPY%" -m pip install -r requirements-light.txt
) else (
    echo Installing pinned packages, about 2.5 GB, be patient...
    "%VPY%" -m pip install --no-deps -r requirements-lock.txt
)
if errorlevel 1 (
    echo [ERROR] Package install failed. See messages above.
    pause
    exit /b 1
)

echo.
echo Installing / updating yt-dlp...
"%VPY%" -m pip install -U --pre "yt-dlp[default,curl-cffi]"

if not exist "Songs\input" mkdir "Songs\input"
if not exist "secrets.env" copy /y "secrets.env.example" "secrets.env" >nul

echo.
echo ============================================
echo  Packages installed. Next: download the models / tools you need.
echo ============================================
"%VPY%" download_models.py

echo.
echo ALL DONE - start the app with Karaoke_Maker.exe
pause
