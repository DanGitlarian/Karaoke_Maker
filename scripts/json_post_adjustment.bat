@echo off
cd /d "%~dp0"
::Enable venv
call %~dp0..\venv_whisperx\Scripts\activate.bat

%~dp0..\venv_whisperx\Scripts\python.exe generate_vocal_chunks.py :: chunks up vocals.json
call %~dp0..\venv_whisperx\Scripts\python.exe chunks_to_karaoke.py :: turns chunks to karaoke ass file. These two or the one below.
::call %~dp0..\venv_whisperx\Scripts\python.exe json_to_karaoke.py ::turns json lyrics file into .ass lyric file

%~dp0..\venv_whisperx\Scripts\python.exe make_karaoke_videos.py ::makes a video that is the full music video whith karaoke lyrics using ffmpeg
::%~dp0..\venv_whisperx\Scripts\python.exe finalize_karaoke.py ::creates the music video without vocals

echo all done!  
pause