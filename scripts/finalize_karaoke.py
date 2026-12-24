from km_config import FFMPEG, SONGS_INPUT
import os
import sys
import argparse
import subprocess
import video_layout

# === CONFIG ===
ROOT_DIR = SONGS_INPUT
FFMPEG_PATH = FFMPEG
OUTPUT_NAME = "karaoke_video.mp4"

def burn_karaoke_video(video_path, audio_path, ass_path, out_path):
    layout = video_layout.ffmpeg_filter(os.path.dirname(video_path))
    video_path = video_path.replace("\\", "/")
    audio_path = audio_path.replace("\\", "/")
    ass_path = ass_path.replace("\\", "/")
    out_path = out_path.replace("\\", "/")

    if ass_path[1:3] == ":/":
        ass_path = ass_path[0] + "\\:" + ass_path[2:]

    vf_filter = f"setpts=PTS-STARTPTS,{layout}ass='{ass_path}',format=yuv420p"

    cmd = [
        FFMPEG_PATH, "-y",
        "-i", video_path,
        "-i", audio_path,
        "-vf", vf_filter,
        "-map", "0:v:0",
        "-map", "1:a:0",
        "-c:v", "libx264",
        "-preset", "medium",
        "-crf", "20",
        "-c:a", "aac",
        "-b:a", "192k",
        "-shortest",
        "-movflags", "+faststart",
        out_path
    ]

    print("🛠️ Merging Instrumental + Video + Lyrics...")
    result = subprocess.run(cmd, capture_output=True, text=True)
    
    if result.returncode != 0:
        print("FFmpeg Error Output:", result.stderr)
        raise RuntimeError("FFmpeg failed")


def ensure_preview_ass(target_folder, lyrics_ass):
    """(Re)build preview_lyrics.ass from applet_lyrics.txt if it is missing or older."""
    applet_lyrics = os.path.join(target_folder, "applet_lyrics.txt")
    if not os.path.exists(applet_lyrics):
        return
    if os.path.exists(lyrics_ass) and os.path.getmtime(lyrics_ass) >= os.path.getmtime(applet_lyrics):
        return
    try:
        from km_config import APPLET_DIR
        if APPLET_DIR not in sys.path:
            sys.path.append(APPLET_DIR)
        from filled_lyrics_handler import FilledLyricsHandler
        import generate_ass
        lines = FilledLyricsHandler.parse_filled_lyrics(applet_lyrics)
        generate_ass.build_ass_from_editor(lines, lyrics_ass)
        print("📝 Built preview_lyrics.ass from applet_lyrics.txt")
    except Exception as e:
        print(f"⚠ Could not build preview_lyrics.ass: {e}")


def process_single_folder(target_folder):
    video_path = os.path.join(target_folder, "song_video_cut.mp4")
    if not os.path.exists(video_path):
        video_path = os.path.join(target_folder, "song_video.mp4")

    audio_path = os.path.join(target_folder, "accompaniment_cut.wav")
    if not os.path.exists(audio_path):
        audio_path = os.path.join(target_folder, "accompaniment.wav")

    lyrics_ass = os.path.join(target_folder, "preview_lyrics.ass")
    ensure_preview_ass(target_folder, lyrics_ass)
    out_path = os.path.join(target_folder, OUTPUT_NAME)

    print(f"Using Video: {os.path.basename(video_path)}")
    print(f"Using Audio: {os.path.basename(audio_path)}")
    print(f"Using Subtitles: {os.path.basename(lyrics_ass)}")

    if not os.path.exists(lyrics_ass):
        print(f"❌ Cannot build video: {lyrics_ass} does not exist.")
        return False
    if not os.path.exists(audio_path):
        print(f"❌ Cannot build video: no accompaniment.wav (run Separate Vocals first).")
        return False

    try:
        burn_karaoke_video(video_path, audio_path, lyrics_ass, out_path)
        print(f"✅ Successfully created: {out_path}")
        return True
    except Exception as e:
        print(f"❌ Failed to process {target_folder}: {e}")
        return False


def main():
    parser = argparse.ArgumentParser(description="Burn Karaoke Video")
    parser.add_argument("--folder", type=str, help="Path to a specific song folder")
    args, unknown = parser.parse_known_args() if hasattr(argparse.ArgumentParser, 'parse_known_args') else (parser.parse_args(), [])

    target_folder = args.folder
    if not target_folder and len(sys.argv) > 1 and not sys.argv[1].startswith("-"):
        target_folder = sys.argv[1]

    if target_folder:
        print(f"Target Folder Specified: {target_folder}")
        sys.exit(0 if process_single_folder(target_folder) else 1)
    else:
        print(f"📁 Processing all folders inside: {ROOT_DIR}")
        for song_name in os.listdir(ROOT_DIR):
            song_folder = os.path.join(ROOT_DIR, song_name)
            if os.path.isdir(song_folder):
                process_single_folder(song_folder)

if __name__ == "__main__":
    main()