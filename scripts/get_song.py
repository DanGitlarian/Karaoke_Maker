"""
Song name or link -> song folder with timed lyrics, in one go.

    python get_song.py "Artist - Song"
    python get_song.py "https://www.youtube.com/watch?v=..." [--method best] [--render] [--download-only]

1. yt-dlp finds and downloads the video, plus any English captions
2. LRCLIB supplies time-synced lyrics
3. applet_lyrics.txt is written straight away with interpolated words, ready to edit
4. vocals are separated and the words are timed properly (see time_lyrics.py)
5. duets: lines are tagged with who sings them, if a lyrics video names the singers (see find_singers.py)
"""
import argparse
import json
import os
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import find_singers
import lyric_sources as ls
import time_lyrics
from km_config import FFMPEG, SCRIPTS_DIR, SONGS_INPUT

MIN_WORDS = 20


class Log:
    """Keeps the console readable: a progress line every 10%, plus warnings and errors."""
    last = -1

    def debug(self, msg):
        pass

    info = debug

    def warning(self, msg):
        print("⚠", msg)

    def error(self, msg):
        print("❌", msg)

    def progress(self, d):
        total = d.get("total_bytes") or d.get("total_bytes_estimate")
        if d["status"] == "downloading" and total:
            step = int(d["downloaded_bytes"] / total * 10)
            if step != self.last:
                self.last = step
                print(f"   {step * 10}% of {total / 1e6:.0f} MB")


def ydl_options(browser):
    log = Log()
    opts = {
        "logger": log, "progress_hooks": [log.progress], "noplaylist": True,
        # 1080p H.264 plays smoothly in the applet and renders much faster than 4K
        "format": "bv*+ba/b", "format_sort": ["res:1080", "vcodec:h264", "acodec:aac"],
        "merge_output_format": "mp4", "concurrent_fragment_downloads": 8, "retries": 5,
        "postprocessors": [{"key": "FFmpegVideoRemuxer", "preferedformat": "mp4"}],
    }
    if os.path.isabs(FFMPEG):
        opts["ffmpeg_location"] = os.path.dirname(FFMPEG)
    if browser and browser != "none":
        opts["cookiesfrombrowser"] = (browser,)
    return opts


def pick_result(entries, query):
    """Prefers the studio version over live, cover, karaoke and reaction videos."""
    bad = re.compile(r"\b(live|cover|karaoke|instrumental|reaction|remix|sped up|slowed|nightcore|8d|tutorial|"
                     r"acoustic|concert|unplugged|full album)\b", re.I)
    def rank(item):
        i, e = item
        title, score = e.get("title") or "", -i
        extra = [w for w in bad.findall(title) if w.lower() not in query.lower()]
        score -= 10 * len(extra)
        score += 3 * bool(re.search(r"official", title, re.I))
        artist, song = ls.split_title(title, e.get("channel"))
        score += 6 * ls.similar(f"{artist} {song}", query)
        if not 60 < (e.get("duration") or 200) < 900:
            score -= 10
        return score
    return max(enumerate(entries), key=rank)[1]


def captions(ydl, info):
    """-> [(name, lines)]: captions made by people, or automatic ones if there are none"""
    for key, label in (("subtitles", "YouTube captions"), ("automatic_captions", "YouTube automatic captions")):
        tracks = info.get(key) or {}
        for lang in ("en", "en-US", "en-GB", "en-orig") + tuple(k for k in tracks if k.startswith("en-") and key == "subtitles"):
            fmt = next((f for f in tracks.get(lang) or [] if f.get("ext") == "json3"), None)
            if not fmt:
                continue
            try:
                lines = ls.parse_json3(json.loads(ydl.urlopen(fmt["url"]).read()))
            except Exception as e:
                print(f"⚠ Could not read {label}: {e}")
                break
            if sum(len(l["words"]) for l in lines) >= MIN_WORDS:
                return [(label, lines)]
            break
    return []


def save_sources(folder, sources):
    """line_lyrics.txt / lyrics.txt, for the other buttons in the applet. Never overwrites."""
    lines = sources[0][1]
    plain = os.path.join(folder, "lyrics.txt")
    if not os.path.exists(plain):
        with open(plain, "w", encoding="utf-8") as f:
            f.writelines(" ".join(l["words"]) + "\n" for l in lines)
    timed = next((s[1] for s in sources if time_lyrics.has_times(s[1])), None)
    path = os.path.join(folder, "line_lyrics.txt")
    if timed and not os.path.exists(path):
        ls.write_timed_txt(path, [[(w, l["start"] if i == 0 else None, l["end"] if i == len(l["words"]) - 1 else None)
                                   for i, w in enumerate(l["words"])] for l in timed],
                           [l["singer"] for l in timed])


def tag_singers(search, path):
    """search: the find_singers.search_youtube job that was started earlier"""
    try:
        best = find_singers.best_source(search.result(timeout=60), path)
        if best:
            find_singers.tag_file(path, best[1], f"a video description by {best[0]}", backup=False)
    except Exception as e:
        print(f"⚠ Could not look up the singers: {e}")


def get_song(query, method="best", browser=None, download_only=False):
    import yt_dlp
    t0 = time.time()
    is_url = re.match(r"https?://", query)
    options = ydl_options(browser)

    if not is_url:
        print(f"🔎 Searching YouTube for: {query}")
        with yt_dlp.YoutubeDL({**options, "extract_flat": True}) as ydl:
            hits = [e for e in ydl.extract_info(f"ytsearch8:{query}", download=False)["entries"] if e]
        if not hits:
            raise RuntimeError("Nothing found on YouTube.")
        hit = pick_result(hits, query)
        query = f"https://www.youtube.com/watch?v={hit['id']}"
        print(f"   Picked: {hit['title']}  {query}")

    with yt_dlp.YoutubeDL(options) as ydl:
        info = ydl.extract_info(query, download=False)
        artist, song = ls.split_title(info["title"], info.get("channel"))
        if info.get("artist") and info.get("track"):
            artist, song = info["artist"].split(",")[0], ls.split_title(info["track"])[1]
        name = f"{artist} - {song}" if artist and song else info["title"]
        name = re.sub(r'[\\/*?:"<>|]', "", name).strip().rstrip(".") or info["id"]
        folder = os.path.join(SONGS_INPUT, name)
        os.makedirs(folder, exist_ok=True)
        video = os.path.join(folder, "song_video.mp4")
        print(f"📁 {folder}")

        # Lyrics first: they take a second, and tell us early if something is off
        sources = captions(ydl, info)
        try:
            found = ls.lrclib(artist, song, info.get("duration"))
        except Exception as e:
            found = []
            print(f"⚠ LRCLIB not reachable: {e}")
        # People-made captions fit this exact video; automatic ones are often misheard
        sources = found + sources if sources and "automatic" in sources[0][0] else sources + found
        for label, lines in sources:
            print(f"📝 {label}: {len(lines)} lines")
        inserts = sum(l["singer"] == "side" for l in sources[0][1]) if sources else 0
        if inserts:
            print(f"👥 {inserts} backing lines (in brackets) go on the side")
        if not sources:
            print("⚠ No captions or lyrics found online.")

        if os.path.exists(video):
            print("✔ song_video.mp4 is already there, not downloading again")
        else:
            print(f"⬇ Downloading ({(info.get('duration') or 0) // 60:.0f} min video)...")
            # A string template: % in a folder name must be escaped
            ydl.params["outtmpl"]["default"] = os.path.join(folder.replace("%", "%%"), "song_video.%(ext)s")
            ydl.process_ie_result(info, download=True)
            if not os.path.exists(video):
                raise RuntimeError("The download failed. Click 'Update yt-dlp' and try again.")

    draft = None
    target = os.path.join(folder, "applet_lyrics.txt")
    existing = os.path.exists(target) and os.path.getsize(target) > 10
    if sources:
        save_sources(folder, sources)
        timed = next((s for s in sources if time_lyrics.has_times(s[1])), None)
        if not existing:
            search = ThreadPoolExecutor(1).submit(find_singers.search_youtube, artist, song)
        if existing:
            print("✋ This song already has an applet_lyrics.txt, keeping it. Use 'Time every word' in the Pipeline to redo it.")
        elif timed:
            time_lyrics.run(folder, "srt", [timed])
            with open(target, encoding="utf-8") as f:
                draft = f.read()
    if method == "srt" and draft is None and not existing:
        print("⚠ No lyrics with line times were found. Put an .srt in the song folder, then run "
              "'Time every word' in the Pipeline.")
    if draft is not None and (download_only or method == "srt"):
        tag_singers(search, target)     # otherwise at the end, after the real timing
    print(f"SONG_FOLDER={folder}")       # the applet opens the song when it sees this
    print(f"⚡ Ready to edit after {time.time() - t0:.0f} s")
    if download_only:
        return folder

    if not os.path.exists(os.path.join(folder, "vocals.wav")):
        print("🎤 Separating vocals...")
        if subprocess.run([sys.executable, "-u", os.path.join(SCRIPTS_DIR, "separator.py"), folder]).returncode:
            raise RuntimeError("Vocal separation failed.")
    if method != "srt" and not existing:
        written = time_lyrics.run(folder, method, sources, keep_edits=draft if draft is not None else "")
        if sources and written == target:
            tag_singers(search, target)
    print(f"🎉 Finished in {time.time() - t0:.0f} s")
    return folder


def main():
    ap = argparse.ArgumentParser(description="Song name or link -> song folder with timed lyrics")
    ap.add_argument("query", help="YouTube link, or 'Artist - Song'")
    ap.add_argument("--method", choices=time_lyrics.METHODS, default=time_lyrics.DEFAULT_METHOD)
    ap.add_argument("--cookies-from", help="browser to borrow cookies from, if YouTube asks for a login")
    ap.add_argument("--download-only", action="store_true")
    ap.add_argument("--render", action="store_true", help="also make karaoke_video.mp4")
    args = ap.parse_args()
    try:
        folder = get_song(args.query, args.method, args.cookies_from, args.download_only)
    except Exception as e:
        print(f"❌ {e}")
        sys.exit(1)
    if args.render and not args.download_only:
        sys.exit(subprocess.run([sys.executable, "-u", os.path.join(SCRIPTS_DIR, "finalize_karaoke.py"), folder]).returncode)


if __name__ == "__main__":
    main()
