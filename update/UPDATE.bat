@echo off
setlocal
cd /d "%~dp0"
title Karaoke Maker - Update

if not exist "%~dp0new_files\applet\main.py" (
    echo Please unzip first: right-click the zip, "Extract All", then open UPDATE.bat in the new folder.
    pause
    exit /b 1
)

rem The old folder: given as an argument, the usual place, or the folder this was unzipped into
set "ROOT=%~1"
if defined ROOT goto :check
for %%D in ("C:\Programs\Karaoke_Maker" "%~dp0." "%~dp0..") do (
    if not defined ROOT if exist "%%~fD\venv_whisperx\Scripts\python.exe" set "ROOT=%%~fD"
)
:check
if defined ROOT if exist "%ROOT%\venv_whisperx\Scripts\python.exe" goto :found
echo Your Karaoke Maker folder was not found. It is the one with "venv_whisperx" inside.
echo Drag that folder into this window and press Enter.
set "ROOT="
set /p "ROOT=> "
if not defined ROOT exit /b 1
set "ROOT=%ROOT:"=%"
goto :check

:found
set "VPY=%ROOT%\venv_whisperx\Scripts\python.exe"
"%VPY%" -c "import pip" >nul 2>&1
if errorlevel 1 (
    echo [ERROR] The Python in "%ROOT%\venv_whisperx" does not start. Nothing was changed.
    pause
    exit /b 1
)
echo This updates: %ROOT%
echo Your songs stay as they are. Close Karaoke Maker first if it is open.
echo.
pause
"%VPY%" -X utf8 "%~dp0update.py" "%ROOT%" %2 %3
echo.
pause
