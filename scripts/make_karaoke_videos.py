from km_config import FFMPEG, SONGS_INPUT
import os
import subprocess
import video_layout
from finalize_karaoke import ensure_preview_ass

# === CONFIG ===
ROOT_DIR = SONGS_INPUT
FFMPEG_PATH = FFMPEG
VIDEO_NAME = "song_video.mp4"
LYRICS_NAME = "lyrics.ass" # Changed to match your file name
OUTPUT_SUFFIX = "_lyric_video.mp4"

def burn_karaoke_video(video_path, ass_path, out_path):
    layout = video_layout.ffmpeg_filter(video_path)
    video_path = video_path.replace("\\", "/")
    ass_path = ass_path.replace("\\", "/")
    out_path = out_path.replace("\\", "/")

    if ass_path[1:3] == ":/":
        ass_path = ass_path[0] + "\\:" + ass_path[2:]

    # vf_filter changes: 
    # 1. format=yuv420p ensures compatibility with all players
    # 2. setpts=PTS-STARTPTS fixes the 'starting halfway' sync issue
    vf_filter = f"setpts=PTS-STARTPTS,{layout}ass='{ass_path}',format=yuv420p"

    cmd = [
        FFMPEG_PATH, "-y",
        "-i", video_path,
        "-vf", vf_filter,
        "-c:a", "copy",
        "-c:v", "libx264",    # Back to CPU for maximum stability
        "-preset", "medium",  # Slower but much more accurate
        "-crf", "20",         # Constant quality
        "-movflags", "+faststart", # Fixes playback issues in many players
        out_path
    ]

    print(f"🛠️ Stabilizing and Encoding Video...")
    result = subprocess.run(cmd, capture_output=True, text=True)
    
    if result.returncode != 0:
        print("FFmpeg Error Output:", result.stderr)
        raise RuntimeError("FFmpeg failed")

def process_single_folder(song_folder):
    song_name = os.path.basename(os.path.normpath(song_folder))
    video = os.path.join(song_folder, "song_video_cut.mp4")     # the lyrics were cut with it
    if not os.path.exists(video):
        video = os.path.join(song_folder, VIDEO_NAME)
    ass = os.path.join(song_folder, "preview_lyrics.ass")   # what the applet editor exports
    ensure_preview_ass(song_folder, ass)
    if not os.path.exists(ass):
        ass = os.path.join(song_folder, LYRICS_NAME)
    output = os.path.join(song_folder, song_name + OUTPUT_SUFFIX)
    if not (os.path.exists(video) and os.path.exists(ass)):
        print(f"Skipping {song_name}: Missing {VIDEO_NAME} or .ass file")
        return False
    print(f"🎬 Processing: {song_name} (subs: {os.path.basename(ass)})")
    burn_karaoke_video(video, ass, output)
    print(f"✅ Success: {output}\n")
    return True


def main():
    import sys
    if len(sys.argv) > 1:
        sys.exit(0 if process_single_folder(sys.argv[1]) else 1)
    for song_name in os.listdir(ROOT_DIR):
        song_folder = os.path.join(ROOT_DIR, song_name)
        if not os.path.isdir(song_folder):
            continue

        video = os.path.join(song_folder, VIDEO_NAME)
        ass = os.path.join(song_folder, LYRICS_NAME)
        output = os.path.join(song_folder, song_name + OUTPUT_SUFFIX)

        if os.path.exists(video) and os.path.exists(ass):
            print(f"🎬 Processing: {song_name}")
            try:
                burn_karaoke_video(video, ass, output)
                print(f"✅ Success: {output}\n")
            except Exception as e:
                print(f"❌ Failed: {e}")
        else:
            print(f"Skipping {song_name}: Missing video or .ass file")

if __name__ == "__main__":
    main()