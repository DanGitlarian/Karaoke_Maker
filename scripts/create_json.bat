@echo off
cd /d "%~dp0"
::initiation start 
call %~dp0..\venv_whisperx\Scripts\activate.bat
%~dp0..\venv_whisperx\Scripts\python.exe bulk_transcribe.py :: Makes json
pause
