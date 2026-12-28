# 🎤 Karaoke Maker

Turn a song name or YouTube link (or any song video) into a karaoke video: vocals removed, word-by-word highlighted lyrics, with a GUI editor to fix the timing by hand.

- **Vocal separation** – bundled [vocal-separate](https://github.com/jianchang512/vocal-separate) (Spleeter) server, started automatically.
- **Word timing** – line times from [LRCLIB](https://lrclib.net) or captions, refined by a letter-level aligner (wav2vec2). [WhisperX](https://github.com/m-bain/whisperX) methods are selectable too.
- **Duets** – each singer has a colour and a side, harmonies in the middle, inserts on the side.
- **YouTube download** – [yt-dlp](https://github.com/yt-dlp/yt-dlp) installed inside the project venv, one click to update.
- **Applet** – CustomTkinter + VLC editor to play lines/words and nudge timings, then render.

Windows only for now (the launchers are `.bat` files and vocal-separate is a Windows build).

---

## Install

You need **Python 3.11** and **VLC media player (64-bit)**.

```bat
git clone https://github.com/DanGitlarian/Karaoke_Maker.git
cd Karaoke_Maker
install.bat
```

`install.bat` asks which install you want, then opens the downloader for models and tools:

| | Full | Light (weak PCs) |
|---|---|---|
| Packages | about 2.5 GB (CUDA 12.4 build of torch) | under 200 MB |
| Graphics card | NVIDIA recommended; without one it works, slowly | not needed |
| Word timing | all methods, **Best** by default | words spread evenly over each line (SRT + interpolation) |
| Songs without line-timed lyrics online | WhisperX can write the words | need an `.srt` file in the song folder |
| Videos | **Best** quality by default | **Weak PC** by default |

Everything else is the same. Run `install.bat` again and choose Full to upgrade. `install.bat light` or `install.bat full` skips the question.

**Sharing the work:** time a song on a strong PC and copy its folder to `Songs\input` on the weak one. Light keeps the exact timing, and only re-times a line if you change its words.

**Updating an old copy:** download the new version into a *new* folder and run `install.bat` there. Then copy over `Songs\input` and, if you have them, `vocal-separate-v0.0.4`, `models` and `secrets.env`. Don't copy `venv_whisperx`: it may not work in another folder.

### Models & tools (downloaded separately)

The large files are **not in git**. Get them one at a time with:

```bat
download_models.bat
```

| Key | What | Size | Needed? |
|-----|------|------|---------|
| `timing` | Word timing model for the **Best** method | ~1.3 GB | recommended (auto on first use), Full only |
| `whisper` | faster-whisper-large-v2 → `models\` | ~3 GB | only for the WhisperX methods and songs without lyrics, Full only |
| `separate` | vocal-separate v0.0.4 (+ ffmpeg, 2-stem model) | ~0.8 GB | yes |
| `stems` | Spleeter 4/5-stem models | ~0.4 GB | optional |
| `align` | WhisperX English alignment model | ~360 MB | optional (auto on first use), Full only |
| `ffmpeg` | ffmpeg only → `tools\` | ~100 MB | only if you skip `separate` |
| `deno` | JS runtime yt-dlp needs for full YouTube quality → `tools\` | ~45 MB | recommended |
| `ytdlp` | install / update yt-dlp in the venv | small | — |

You can also run e.g. `download_models.bat whisper deno`. The applet has the same menu under **📦 Models & Tools**.

### Secrets

Copy `secrets.env.example` to `secrets.env` and add a [Genius API token](https://genius.com/api-clients) if you want **Fetch Lyrics**. `secrets.env` is git-ignored.

---

## Use

Double-click **`Karaoke_Maker.exe`**. It is only a small starter, so it has to stay in this folder; make a shortcut to it for the desktop. `start.bat` does the same with a console window, which helps if something goes wrong. The source is in `launcher\`; `launcher\build.bat` rebuilds it.

**Fast path:** type `Artist - Song` or paste a YouTube link → **🚀 Download & Auto-Build**. One run finds the song, downloads `song_video.mp4` and lyrics into `Songs\input\<Artist - Song>\`, and opens a first draft in the editor within seconds. It then separates the vocals and times every word. If you edit the draft meanwhile, your version is kept and the new timing goes to `aligned_lyrics.txt`. Tick **Render** to also produce `karaoke_video.mp4`.

Same thing from a terminal: `venv_whisperx\Scripts\python scripts\get_song.py "Artist - Song"`.

**A song you already have:** open it, tick what you want under **Pipeline** and press **▶ Run ticked steps**:

| Step | What it does | Ticked at first |
|---|---|---|
| 1. Separate vocals | `song_video.mp4` → `vocals.wav`, `accompaniment.wav` | yes |
| 2. Find lyrics online | only if the folder has no lyrics | yes |
| 3. Time every word | keeps your words and singers, saves the old version as `applet_lyrics_backup_<date>.txt` | yes |
| 4. Find singers | tags who sings what, if a lyrics video names them | yes |
| 5. Lyric check video | video + lyrics, original sound | no |
| 6. Karaoke video | video + lyrics, music only → `karaoke_video.mp4` | no |

A ✔ marks what the song already has. **Skip finished steps** leaves those alone; untick it to do them again. Correcting a word makes step 3 unfinished again. Click a step's name to run just that one. **All songs** does the same for every song in `Songs\input`, and **Stop** ends after the current step. Your ticks are remembered. From a terminal: `venv_whisperx\Scripts\python scripts\run_pipeline.py "<song folder>" --steps time,karaoke`.

Step 3 uses the timing method chosen in the Quick Karaoke box.

**Video** (under the steps) sets how videos are made. Measured on 4 processor threads:

| Choice | Size | Speed |
|---|---|---|
| Best | as the original | 1x |
| Fast | as the original | about 2x faster, looks nearly the same |
| Weak PC | at most 1280x720 | about 4x faster |

The preview in the applet already shows the lyrics on the video, so you only need to make a video at the end.

**Timing methods.** Words within 0.3 s of a human, measured on 2,805 words in 10 songs from [JamendoLyrics](https://github.com/f90/jamendolyrics), with line times that are about 0.25 s off:

| Method | Within 0.3 s | More than 1 s off |
| --- | --- | --- |
| **Best: all combined** | 93% | 2.5% |
| SRT + WhisperX | 69% | 13% |
| WhisperX + interpolation | 63% | 29% |
| SRT + interpolation (instant) | 49% | 12% |

Best also works from plain `lyrics.txt` without line times (89%). It is English only. *WhisperX only* writes its own words, for songs with no lyrics online.

**Duets and several singers:** tag lines with the **Singer** buttons above the notepad (select several lines to tag them together). The tag is stored at the start of the line in `applet_lyrics.txt`:

| Tag | Who | Look |
| --- | --- | --- |
| `[1]` / `[2]` | first / second singer | left, blue / right, green |
| `[both]` | harmony | middle, yellow |
| `[side]` | inserts such as "(Turn around)" | own row on the side; lines in brackets online get this automatically |
| `[3]` / `[4]` | more singers | left, orange / right, pink |
| none | lead singer | middle, yellow |

**Who sings what** is filled in automatically where possible (`find_singers.py`, *Lyrics Sources* tab):

- **Find singers** looks for a lyrics video whose description names the singers. *Download & Auto-Build* does this by itself. It often only says who is in a verse, not in which line; the log lists the lines to check.
- **From Genius page** is the most exact. Open the song on genius.com, press Ctrl+A and Ctrl+C, then click the button. Genius marks each singer's lines, and the word times stay as they are. (Genius blocks automatic downloads, so the copying is up to you.)

Two singers may overlap: each line has its own row. **✂** splits a line where the other singer takes over.

**⇄ Move** gives all lines of one singer, or a range of lines, to another singer. To recolour a singer instead, change the colour next to *Singer 1*, *Singer 2*... in Lyrics settings.

**Lyrics settings** (Lyrics Sources tab) opens in place of the notepad: font, size, outline, height, colours, each singer's colour and side, and a **shift** that shows the lyrics earlier or later without touching the saved word times. Settings are per song; **Use for all songs** makes them your default.

**Other buttons** in the *Creator* tab. The first four are the old way of timing, under **Older steps, by hand**:

| Button | Script | In → Out |
|---|---|---|
| Fetch Lyrics (Genius) | `lyric_fetcher.py` | folder `Artist - Title` → `lyrics.txt` |
| Transcribe (WhisperX) | `transcribe_lyrics.py` | `vocals.wav` (+`lyrics.txt`) → `vocals.json` |
| Align lyrics.txt to WhisperX | `generate_timestamped_lyrics.py` | `vocals.json` + `lyrics.txt` → `timestamped_lyrics.txt` |
| Align Line Lyrics | `align_line_lyrics.py` | `line_lyrics.txt` + `vocals.wav` → `aligned_lyrics.txt` |
| One-time fixes: Clean file names / Make folders | `preprocess_filenames.py` / `organize_songs.py` | loose files in `Songs\input` → song folders |
| One-time fixes: ✂ Cut From Start | `cut_start.py` | trims video, music and lyrics → `song_video_cut.mp4`, `accompaniment_cut.wav`; can be repeated, originals are kept |

**Small video** (checkbox above the preview) shrinks the video and moves it to the top, so the lyrics sit in a black band instead of on top of text that is already in the video. It is saved per song and used by both video buttons. Change the size with `SmallVideoScale` in `scripts\ass_settings.json`.

**Cut bars** (next to it, on by default) removes black bars that are part of the video file, as in many wide-screen music videos. A wide picture with *Small video* on keeps its full width, with the lyrics underneath.

Then in **Lyrics Sources** pick the best source → *Create main lyrics file* (`applet_lyrics.txt`), and fine-tune in the editor on the right. See `readme.txt` for the editor controls and `applet\readme.txt` for the architecture. Every other script in `scripts\` can be run from the *Other scripts* dropdown.

---

## Layout

```
Karaoke_Maker.exe  starts the applet
launcher\        source and icon of Karaoke_Maker.exe
applet\          GUI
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
