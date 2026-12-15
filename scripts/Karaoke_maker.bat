@echo off
cd /d "%~dp0"


::initiation start 
call %~dp0..\venv_whisperx\Scripts\activate.bat
::call %~dp0..\lyrics-transcriber-venv\Scripts\activate.bat
::%~dp0..\venv_whisperx\Scripts\python.exe preprocess_filenames.py  ::Useful to get rid of (Music video ) Official etc...  

::!!!IMPORTANT FOR SEPARATING           ::This one needs to be unblocked at the start
%~dp0..\venv_whisperx\Scripts\python.exe separator.py
robocopy "%~dp0..\vocal-separate-v0.0.4\static\files" "%~dp0..\Songs\input" * /E /MOVE

pause ::For adding the lyrics after videos were placed.

:: Makes json
::%~dp0..\venv_whisperx\Scripts\python.exe bulk_transcribe.py 

::Makes json with forced lyrics
%~dp0..\venv_whisperx\Scripts\python.exe transcribe_lyrics.py

::We need a song_video.mp4 added to input/songname
%~dp0..\venv_whisperx\Scripts\python.exe organize_songs.py 
::from here you can edit this

%~dp0..\venv_whisperx\Scripts\python.exe generate_vocal_chunks.py :: chunks up vocals.json
call %~dp0..\venv_whisperx\Scripts\python.exe chunks_to_karaoke.py :: turns chunks to karaoke ass file. These two or the one below.
::call %~dp0..\venv_whisperx\Scripts\python.exe json_to_karaoke.py ::turns json lyrics file into .ass lyric file

%~dp0..\venv_whisperx\Scripts\python.exe make_karaoke_videos.py ::makes a video that is the full music video whith karaoke lyrics using ffmpeg
::%~dp0..\venv_whisperx\Scripts\python.exe finalize_karaoke.py ::creates the music video without vocals

pause