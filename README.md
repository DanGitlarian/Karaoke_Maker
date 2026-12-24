# 🎤 Karaoke Maker

Turn a YouTube link (or any song video) into a karaoke video: vocals removed, word-by-word highlighted lyrics, with a GUI editor to fix the timing by hand.

- **Vocal separation** – bundled [vocal-separate](https://github.com/jianchang512/vocal-separate) (Spleeter) server, started automatically.
- **Word timing** – [WhisperX](https://github.com/m-bain/whisperX) with the `faster-whisper-large-v2` model, forced to your lyrics when you have them.
- **YouTube download** – [yt-dlp](https://github.com/yt-dlp/yt-dlp) installed inside the project venv, one click to update.
- **Applet** – CustomTkinter + VLC editor to play lines/words and nudge timings, then render.

Windows only for now (the launchers are `.bat` files and vocal-separate is a Windows build).

---

## Install

You need **Python 3.11**, **VLC media player (64-bit)** and ideally an **NVIDIA GPU** (CPU works, slowly).

```bat
git clone https://github.com/DanGitlarian/Karaoke_Maker.git
cd Karaoke_Maker
install.bat
```

`install.bat` creates `venv_whisperx`, installs the pinned packages from `requirements-lock.txt` (CUDA 12.4 build of torch), installs yt-dlp, then opens the downloader.

### Models & tools (downloaded separately)

The large files are **not in git**. Get them one at a time with:

```bat
download_models.bat
```

| Key | What | Size | Needed? |
|-----|------|------|---------|
| `whisper` | faster-whisper-large-v2 → `models\` | ~3 GB | yes |
| `separate` | vocal-separate v0.0.4 (+ ffmpeg, 2-stem model) | ~0.8 GB | yes |
| `stems` | Spleeter 4/5-stem models | ~0.4 GB | optional |
| `align` | WhisperX English alignment model | ~360 MB | optional (auto on first use) |
| `ffmpeg` | ffmpeg only → `tools\` | ~100 MB | only if you skip `separate` |
| `deno` | JS runtime yt-dlp needs for full YouTube quality → `tools\` | ~45 MB | recommended |
| `ytdlp` | install / update yt-dlp in the venv | small | — |

You can also run e.g. `download_models.bat whisper deno`. The applet has the same menu under **📦 Models & Tools**.

### Secrets

Copy `secrets.env.example` to `secrets.env` and add a [Genius API token](https://genius.com/api-clients) if you want **Fetch Lyrics**. `secrets.env` is git-ignored.

---

## Use

```bat
start.bat
```

**Fast path:** paste a YouTube URL → **🚀 Download & Auto-Build**. It downloads `song_video.mp4` + English captions into `Songs\input\<title>\`, separates vocals, times the words with WhisperX, builds `applet_lyrics.txt` and loads it in the editor. Tick **Render** to also produce `karaoke_video.mp4`.

**Step by step** (buttons in the *Creator* tab, on the selected song or on all songs):

| Button | Script | In → Out |
|---|---|---|
| 1. Separate Vocals | `separator.py` | `song_video.mp4` → `vocals.wav`, `accompaniment.wav` |
| 2. Fetch Lyrics (Genius) | `lyric_fetcher.py` | folder `Artist - Title` → `lyrics.txt` |
| 3. Transcribe (WhisperX) | `transcribe_lyrics.py` | `vocals.wav` (+`lyrics.txt`) → `vocals.json` |
| 4. Align lyrics.txt | `generate_timestamped_lyrics.py` | `vocals.json` + `lyrics.txt` → `timestamped_lyrics.txt` |
| 5. Align Line Lyrics | `align_line_lyrics.py` | `line_lyrics.txt` + `vocals.wav` → `aligned_lyrics.txt` |
| Clean file names / Organize | `preprocess_filenames.py` / `organize_songs.py` | loose files in `Songs\input` → song folders |
| 🎞 Lyric Check Video | `make_karaoke_videos.py` | video + subtitles, original audio |
| 🎬 Make Karaoke Video | `finalize_karaoke.py` | video + `accompaniment.wav` + lyrics → `karaoke_video.mp4` |

**Small video** (checkbox above the preview) shrinks the video and moves it to the top, so the lyrics sit in a black band instead of on top of text that is already in the video. It is saved per song and used by both video buttons. Change the size with `SmallVideoScale` in `scripts\ass_settings.json`.

Then in **Lyrics Sources** pick the best source → *Create main lyrics file* (`applet_lyrics.txt`), and fine-tune in the editor on the right. See `readme.txt` for the editor controls and `applet\readme.txt` for the architecture. Every other script in `scripts\` can be run from the *Other scripts* dropdown.

---

## Layout

```
applet\          GUI (start with start.bat)
scripts\         pipeline scripts; km_config.py holds all paths
Songs\input\     one folder per song                      (git-ignored)
models\          faster-whisper model                     (git-ignored, download)
vocal-separate-v0.0.4\  separation server + ffmpeg        (git-ignored, download)
tools\           deno / ffmpeg if downloaded              (git-ignored)
venv_whisperx\   Python environment                       (git-ignored, install.bat)
```

The project no longer needs to live in `C:\Programs\Karaoke_Maker` – all paths are relative to the folder.

## License

MIT
