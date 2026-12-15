@echo off
cd /d "%~dp0"
"venv_whisperx\Scripts\python.exe" scripts\make_karaoke_videos.py %*
pause
