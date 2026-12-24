"""
Per-song "small video" layout, shared by the applet preview and the renderers.

When it is on, the picture is shrunk and pushed to the top of the frame, leaving a
black band underneath for the karaoke lyrics, so they don't cover text that is
already part of the video. The frame size itself does not change.

Black bars that are part of the video file (wide films in a 16:9 file) are cut off first,
unless "cut_bars" is false in layout.json.

The choice is stored in <song folder>/layout.json. The size comes from
"SmallVideoScale" in ass_settings.json (0.75 = 75% of the frame).
"""
import functools
import os
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor

import lyric_style
from km_config import FFMPEG, FFPROBE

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


def cuts_bars(song_folder):
    return lyric_style.read_json(os.path.join(song_folder, lyric_style.LAYOUT_FILE)).get("cut_bars", True) is not False


def set_cut_bars(song_folder, enabled):
    lyric_style.update_layout(song_folder, cut_bars=None if enabled else False)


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


def find_picture(video_path, samples=16):
    """(x, y, width, height) of the picture without black bars, or None if there are none.
    Looks at moments all over the video and keeps everything that is ever not black."""
    size = frame_size(video_path)
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    try:
        length = float(subprocess.run(
            [FFPROBE, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", video_path],
            capture_output=True, text=True, creationflags=flags).stdout)
    except (OSError, ValueError):
        return None
    if not size:
        return None

    def look(i):
        out = subprocess.run(
            [FFMPEG, "-hide_banner", "-nostats", "-threads", "2", "-ss", f"{length * (i + 0.5) / samples:.2f}",
             "-i", video_path, "-an", "-frames:v", "8", "-vf", "cropdetect=limit=24:round=2:skip=0", "-f", "null", "-"],
            capture_output=True, text=True, errors="replace", creationflags=flags).stderr
        return [tuple(map(int, m)) for m in re.findall(r"crop=(\d+):(\d+):(\d+):(\d+)", out)[-1:]]

    with ThreadPoolExecutor(4) as pool:
        found = [c for r in pool.map(look, range(samples)) for c in r if c[0] > 0 and c[1] > 0]
    if not found:
        return None
    width, height = size
    left, top = min(c[2] for c in found), min(c[3] for c in found)
    right, bottom = max(c[2] + c[0] for c in found), max(c[3] + c[1] for c in found)
    # Under 1% is an encoding edge; under half the frame is a very dark video, not bars
    if left + width - right < 0.01 * width:
        left, right = 0, width
    if top + height - bottom < 0.01 * height:
        top, bottom = 0, height
    x, y, w, h = left, top, (right - left) // 2 * 2, (bottom - top) // 2 * 2
    if (w, h) == (width, height) or w < 0.5 * width or h < 0.5 * height:
        return None
    return x, y, w, h


def picture(video_path):
    """find_picture, remembered in layout.json until the video changes"""
    folder = os.path.dirname(video_path)
    if not cuts_bars(folder):
        return None
    try:
        info = os.stat(video_path)
    except OSError:
        return None
    key = [os.path.basename(video_path), info.st_size, int(info.st_mtime)]
    known = lyric_style.read_json(os.path.join(folder, lyric_style.LAYOUT_FILE)).get("picture") or {}
    if known.get("video") != key:
        known = {"video": key, "area": find_picture(video_path)}
        lyric_style.update_layout(folder, picture=known)
    return tuple(known["area"]) if known.get("area") else None


def geometry(video_path):
    """
    How the video is shown -> None if it is shown as it is, otherwise
    (crop area, frame width, frame height) in pixels of the original video.
    Small video: the picture is at the top centre of the frame, black below.
    """
    size = frame_size(video_path)
    if not size:
        return None
    area = picture(video_path)
    small = is_small(os.path.dirname(video_path))
    if not area and not small:
        return None
    x, y, w, h = area or (0, 0, *size)
    if not small:
        return (x, y, w, h), w, h
    # As large as fits with room for the lyrics; a wide picture can keep its full width
    scale = min(get_scale() * size[1] / h, size[0] / w)
    return (x, y, w, h), max(w, round(size[0] / scale / 2) * 2), max(h, round(size[1] / scale / 2) * 2)


def shown_size(video_path):
    """(width, height) the lyrics are drawn on, for their proportions"""
    shape = geometry(video_path)
    return shape[1:] if shape else frame_size(video_path)


def ffmpeg_filter(video_path):
    """Filter to put before the subtitles: '' or 'crop=...,scale=...,pad=...,'"""
    shape = geometry(video_path)
    if not shape:
        return ""
    (x, y, w, h), fw, fh = shape
    out = f"crop={w}:{h}:{x}:{y},"
    if (fw, fh) == (w, h):
        return out
    width, height = (v // 2 * 2 for v in frame_size(video_path))
    pw, ph = min(width, round(w * width / fw / 2) * 2), min(height, round(h * height / fh / 2) * 2)
    return out + f"scale={pw}:{ph},setsar=1,pad={width}:{height}:(ow-iw)/2:0:black,"


def preview_padding(video_path):
    """(crop left, top, right, bottom, pad left and right, pad bottom) for VLC's croppadd, or None"""
    shape = geometry(video_path)
    if not shape:
        return None
    (x, y, w, h), fw, fh = shape
    width, height = frame_size(video_path)
    return x, y, width - x - w, height - y - h, (fw - w) // 4 * 2, (fh - h) // 2 * 2
