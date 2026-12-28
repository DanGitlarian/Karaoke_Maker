"""
Runs the chosen steps for songs that already have a folder, and skips what is done.

    python run_pipeline.py "<song folder>" [--steps separate,lyrics,time,singers] [--method best] [--redo]
    python run_pipeline.py --all --steps separate,time

    separate   song_video.mp4 -> vocals.wav + accompaniment.wav
    lyrics     finds lyrics online, if the folder has none
    time       a start and end for every word (time_lyrics.py)
    singers    tags who sings which line (find_singers.py)
    check      video with lyrics and the original sound
    karaoke    video with lyrics and only the music

--redo also repeats finished steps. Lines starting with @ are for the applet.
"""
import argparse
import os
import re
import shutil
import subprocess
import sys
import time
import zlib

import find_singers
import lyric_sources as ls
import lyric_style
import time_lyrics
from km_config import SCRIPTS_DIR, SONGS_INPUT

STEPS = {
    "separate": "Separate vocals",
    "lyrics": "Find lyrics online",
    "time": "Time every word",
    "singers": "Find singers",
    "check": "Lyric check video",
    "karaoke": "Karaoke video",
}
DEFAULT_STEPS = ["separate", "lyrics", "time", "singers"]


class NotFound(Exception):
    """Nothing went wrong, but there was nothing to find"""


def lyrics_path(folder):
    return os.path.join(folder, "applet_lyrics.txt")


def output_video(folder, step):
    name = os.path.basename(os.path.normpath(folder))
    return os.path.join(folder, "karaoke_video.mp4" if step == "karaoke" else f"{name}_lyric_video.mp4")


def words_id(folder):
    """Changes when words are corrected, not when only times or singers change"""
    if not os.path.exists(lyrics_path(folder)):
        return None
    lines = ls.read_file(lyrics_path(folder))
    return zlib.crc32(" ".join(w.lower() for l in lines for w in l["words"]).encode("utf-8"))


def mark_timed(folder, method):
    """Remembers how the words were timed. method=None: not timed by us."""
    lyric_style.update_layout(folder, timed={"method": method, "words": words_id(folder)} if method else None)


def is_done(folder, step, method="best"):
    has = lambda name: os.path.exists(os.path.join(folder, name))
    if step == "separate":
        return has("vocals.wav") and has("accompaniment.wav")
    if step == "lyrics":
        return bool(time_lyrics.find_sources(folder))
    if step == "time" and method == "srt" and has("applet_lyrics.txt"):
        # nothing to gain from spreading words evenly once all of them have a time
        rows = find_singers.read_rows(lyrics_path(folder))
        return bool(rows) and all(None not in w for _, r in rows for w in r)
    if step == "time":
        timed = lyric_style.read_json(os.path.join(folder, lyric_style.LAYOUT_FILE)).get("timed")
        return bool(timed) and timed == {"method": method, "words": words_id(folder)}
    if step == "singers":
        # "side" comes from brackets in the lyrics, so it does not mean the singers are known
        return has("applet_lyrics.txt") and any(l.get("singer") not in (None, "side")
                                                for l in ls.read_file(lyrics_path(folder)))
    video = output_video(folder, step)
    if not os.path.exists(video):
        return False
    made_from = [lyrics_path(folder), os.path.join(folder, lyric_style.LAYOUT_FILE), lyric_style.USER_DEFAULTS,
                 os.path.join(folder, "song_video_cut.mp4")]
    return all(os.path.getmtime(video) >= os.path.getmtime(p) for p in made_from if os.path.exists(p))


# ---------------------------------------------------------------- steps
def run_script(name, folder):
    if subprocess.run([sys.executable, "-u", os.path.join(SCRIPTS_DIR, name), folder]).returncode:
        raise RuntimeError(f"{name} failed.")


def artist_and_song(folder):
    artist, _, song = os.path.basename(os.path.normpath(folder)).partition(" - ")
    if not song:
        raise NotFound("The folder must be named 'Artist - Song' to search online.")
    return artist, song


def find_lyrics(folder):
    if time_lyrics.find_sources(folder):
        print("✔ Keeping the lyrics that are already in the folder")
        return
    artist, song = artist_and_song(folder)
    print(f"🔎 Looking for lyrics: {artist} - {song}")
    audio = time_lyrics.load_vocals(folder)
    sources = ls.lrclib(artist, song, len(audio) / time_lyrics.la.SAMPLE_RATE if audio is not None else None)
    if not sources:
        raise NotFound("No lyrics found online. " + (
            "Put an .srt or lyrics.txt in the folder; otherwise WhisperX writes the words itself."
            if time_lyrics.HAS_WHISPERX else "Put an .srt in the folder."))
    print(f"📝 {sources[0][0]}: {len(sources[0][1])} lines")
    from get_song import save_sources
    save_sources(folder, sources)


def time_words(folder, method):
    before = ""
    if os.path.exists(lyrics_path(folder)):
        with open(lyrics_path(folder), encoding="utf-8") as f:
            before = f.read()
    if before.strip():
        backup = time.strftime("applet_lyrics_backup_%Y%m%d_%H%M%S.txt")
        shutil.copy2(lyrics_path(folder), os.path.join(folder, backup))
        print(f"💾 Previous lyrics saved as {backup}")
    time_lyrics.run(folder, method, keep_edits=before)


def tag_singers(folder):
    artist, song = artist_and_song(folder)
    if not os.path.exists(lyrics_path(folder)):
        raise RuntimeError("There is no applet_lyrics.txt yet. Time the words first.")
    print(f"🔎 Looking for lyrics that name the singers: {artist} - {song}")
    best = find_singers.best_source(find_singers.search_youtube(artist, song), lyrics_path(folder))
    if not best or not find_singers.tag_file(lyrics_path(folder), best[1], f"a video description by {best[0]}"):
        raise NotFound("Nobody names the singers online. That is normal for a song with one singer.")


def run_step(folder, step, method):
    if step == "separate":
        run_script("separator.py", folder)
    elif step == "lyrics":
        find_lyrics(folder)
    elif step == "time":
        time_words(folder, method)
    elif step == "singers":
        tag_singers(folder)
    elif step == "check":
        run_script("make_karaoke_videos.py", folder)
    elif step == "karaoke":
        run_script("finalize_karaoke.py", folder)


def run_song(folder, steps, method="best", redo=False, stop=lambda: False):
    """-> True if every step worked. A failed step ends the song, the later ones need it."""
    for step in steps:
        if stop():
            return False
        if not redo and is_done(folder, step, method):
            print(f"✔ {STEPS[step]}: already done")
            print(f"@STEP {step} done")
            continue
        print(f"▶ {STEPS[step]}")
        print(f"@STEP {step} running")
        try:
            run_step(folder, step, method)
            print(f"@STEP {step} done")
        except NotFound as e:
            print(f"⚠ {e}")
            print(f"@STEP {step} nothing")
        except Exception as e:
            print(f"❌ {STEPS[step]}: {e}")
            print(f"@STEP {step} failed")
            return False
    return True


def all_songs():
    return [d for d in (os.path.join(SONGS_INPUT, n) for n in sorted(os.listdir(SONGS_INPUT)))
            if os.path.exists(os.path.join(d, "song_video.mp4"))]


def main():
    ap = argparse.ArgumentParser(description="Runs the chosen steps for songs that already have a folder")
    ap.add_argument("folder", nargs="*")
    ap.add_argument("--all", action="store_true", help="every song in Songs/input")
    ap.add_argument("--steps", default=",".join(DEFAULT_STEPS), help="from: " + ",".join(STEPS))
    ap.add_argument("--method", choices=time_lyrics.METHODS, default=time_lyrics.DEFAULT_METHOD)
    ap.add_argument("--redo", action="store_true", help="also repeat finished steps")
    ap.add_argument("--stop-file", help="stops before the next step once this file exists")
    args = ap.parse_args()
    chosen = re.split(r"[,\s]+", args.steps.strip())
    if set(chosen) - set(STEPS):
        ap.error("unknown step: " + ", ".join(set(chosen) - set(STEPS)))
    steps = [s for s in STEPS if s in chosen]
    folders = all_songs() if args.all else [os.path.abspath(f) for f in args.folder]
    if not folders:
        ap.error("give a song folder or --all")

    stop = lambda: bool(args.stop_file) and os.path.exists(args.stop_file)
    t0, failed, finished = time.time(), [], 0
    for i, folder in enumerate(folders, 1):
        if stop():
            break
        name = os.path.basename(folder)
        print(f"\n📁 {name}" + (f"  ({i} of {len(folders)})" if len(folders) > 1 else ""))
        print(f"@SONG {i} {len(folders)}")
        if run_song(folder, steps, args.method, args.redo, stop):
            finished += 1
        elif not stop():
            failed.append(name)
    if stop():
        print("⏹ Stopped")
    for name in failed:
        print(f"❌ Not finished: {name}")
    print(f"🎉 {finished} of {len(folders)} songs finished in {time.time() - t0:.0f} s" if len(folders) > 1
          else f"⏱ {time.time() - t0:.0f} s")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
