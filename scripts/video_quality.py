"""
How rendered videos are encoded. Chosen in the applet, kept per computer in applet/pipeline_settings.json.
Times are for the same video on 4 processor threads, with "best" as 1x.
"""
import lyric_style
from km_config import HAS_ALIGNER, SETTINGS_FILE

# key: (name in the applet, largest size or None, x264 preset)
QUALITIES = {
    "best": ("Best (slowest)", None, "medium"),
    "fast": ("Fast (2x faster)", None, "veryfast"),
    "weak": ("Weak PC: 720p (4x faster)", (1280, 720), "veryfast"),
}


def current():
    saved = lyric_style.read_json(SETTINGS_FILE).get("quality")
    return saved if saved in QUALITIES else "best" if HAS_ALIGNER else "weak"


def scale_filter():
    """'' or 'scale=...,' to put before the subtitles, which adapt to any size. Never enlarges."""
    size = QUALITIES[current()][1]
    if not size:
        return ""
    return (f"scale=w='min({size[0]},iw)':h='min({size[1]},ih)'"
            ":force_original_aspect_ratio=decrease:force_divisible_by=2,setsar=1,")


def encoder():
    return ["-c:v", "libx264", "-preset", QUALITIES[current()][2], "-crf", "20"]
