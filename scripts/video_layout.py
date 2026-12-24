"""
Per-song "small video" layout, shared by the applet preview and the renderers.

When it is on, the picture is shrunk and pushed to the top of the frame, leaving a
black band underneath for the karaoke lyrics, so they don't cover text that is
already part of the video. The frame size itself does not change.

The choice is stored in <song folder>/layout.json. The size comes from
"SmallVideoScale" in ass_settings.json (0.75 = 75% of the frame).
"""
import functools
import os
import subprocess

import lyric_style
from km_config import FFPROBE

DEFAULT_SCALE = 0.75


def get_scale():
    try:
        scale = float(lyric_style.read_json(lyric_style.CONFIG_PATH).get("SmallVideoScale", DEFAULT_SCALE))
    except (TypeError, ValueError):
        return DEFAULT_SCALE
    return scale if 0.3 <= scale < 1 else DEFAULT_SCALE


def is_small(song_folder):
    return bool(lyric_style.read_json(os.path.join(song_folder, lyric_style.LAYOUT_FILE)).get("small_video"))


def set_small(song_folder, enabled):
    lyric_style.update_layout(song_folder, small_video=bool(enabled))


def ffmpeg_filter(song_folder):
    """Filter to put before the subtitles: '' or 'scale=...,pad=...,'"""
    if not is_small(song_folder):
        return ""
    s = get_scale()
    return (f"scale=trunc(iw*{s}/2)*2:trunc(ih*{s}/2)*2,"
            f"pad=ceil(iw/{s}/2)*2:ceil(ih/{s}/2)*2:(ow-iw)/2:0:black,")


@functools.lru_cache(maxsize=16)
def frame_size(video_path):
    """(width, height) or None"""
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    try:
        out = subprocess.run(
            [FFPROBE, "-v", "error", "-select_streams", "v:0",
             "-show_entries", "stream=width,height", "-of", "csv=p=0:s=x", video_path],
            capture_output=True, text=True, creationflags=flags).stdout
        width, height = (int(v) for v in out.split()[0].split("x")[:2])
        return (width, height) if width and height else None
    except (OSError, ValueError, IndexError):
        return None


def preview_padding(video_path):
    """(side, bottom) black pixels that give the VLC preview the same layout, or None."""
    size = frame_size(video_path)
    if not size:
        return None
    width, height = size
    extra = 1 / get_scale() - 1
    return round(width * extra / 4) * 2, round(height * extra / 2) * 2
