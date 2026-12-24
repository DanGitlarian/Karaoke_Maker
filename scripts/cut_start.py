"""
Cuts seconds off the start of a song: video, music and lyrics.

    python cut_start.py "<song folder>" 12.5

Can be repeated: each cut comes off what is left now. The originals (song_video.mp4,
accompaniment.wav) stay, the shorter versions are song_video_cut.mp4 and accompaniment_cut.wav.
"""
import os
import shutil
import subprocess
import sys
import time

from km_config import APPLET_DIR, FFMPEG, FFPROBE

PAIRS = (("accompaniment.wav", "accompaniment_cut.wav", []),
         ("song_video.mp4", "song_video_cut.mp4", ["-c", "copy"]))
FLAGS = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0


def duration(path):
    out = subprocess.run([FFPROBE, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                         capture_output=True, text=True, creationflags=FLAGS).stdout
    return float(out)


def already_cut(folder):
    """Seconds that earlier cuts took off. The music is exact, so it is asked first."""
    for full, short, _ in PAIRS:
        full, short = os.path.join(folder, full), os.path.join(folder, short)
        if os.path.exists(full) and os.path.exists(short):
            return max(0.0, duration(full) - duration(short))
    return 0.0


def cut_start(folder, seconds):
    if seconds <= 0:
        raise RuntimeError("Enter more than 0 seconds.")
    jobs = [(os.path.join(folder, a), os.path.join(folder, b), how) for a, b, how in PAIRS
            if os.path.exists(os.path.join(folder, a))]
    if not jobs:
        raise RuntimeError("This folder has no song_video.mp4 or accompaniment.wav.")
    before = already_cut(folder)
    total = before + seconds
    if total >= min(duration(j[0]) for j in jobs) - 1:
        raise RuntimeError("That would cut away the whole song.")

    # Everything is made first and only then put in place, so a failure changes nothing
    made = []
    try:
        for source, target, how in jobs:
            temp = os.path.splitext(target)[0] + "_new" + os.path.splitext(target)[1]
            made.append((temp, target))
            run = subprocess.run([FFMPEG, "-v", "error", "-y", "-ss", f"{total:.3f}", "-i", source, *how, temp],
                                 capture_output=True, text=True, errors="replace", creationflags=FLAGS)
            if run.returncode:
                raise RuntimeError(f"Could not cut {os.path.basename(source)}: {run.stderr.strip()[-300:]}")
        for temp, target in made:
            for attempt in range(20):       # the player may need a moment to let go of the old file
                try:
                    os.replace(temp, target)
                    break
                except PermissionError:
                    if attempt == 19:
                        raise RuntimeError(f"{os.path.basename(target)} is open in another program. Close it and try again.")
                    time.sleep(0.25)
            print(f"✔ {os.path.basename(target)}")
    finally:
        for temp, _ in made:
            if os.path.exists(temp):
                os.remove(temp)

    lyrics = os.path.join(folder, "applet_lyrics.txt")
    if os.path.exists(lyrics):
        if APPLET_DIR not in sys.path:
            sys.path.append(APPLET_DIR)
        from filled_lyrics_handler import FilledLyricsHandler
        backup = time.strftime("applet_lyrics_backup_%Y%m%d_%H%M%S.txt")
        shutil.copy2(lyrics, os.path.join(folder, backup))
        ok, message = FilledLyricsHandler.cut_lyrics_start(folder, seconds)
        if not ok:
            raise RuntimeError(message)
        print(f"✔ applet_lyrics.txt moved {seconds:g} s earlier (previous version: {backup})")
    print(f"✂ {seconds:g} s cut from the start" + (f", {total:.2f} s in total" if before > 0.01 else ""))


if __name__ == "__main__":
    try:
        cut_start(sys.argv[1], float(sys.argv[2]))
    except (RuntimeError, OSError, ValueError, IndexError) as e:
        print(f"❌ {e}")
        sys.exit(1)
