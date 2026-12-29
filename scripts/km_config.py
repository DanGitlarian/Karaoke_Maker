"""
Shared paths & settings for Karaoke Maker.

Every script and the applet import from here instead of hard-coding
C:\\Programs\\Karaoke_Maker, so the project works from any folder
(e.g. a fresh `git clone`).
"""
import importlib.util
import os
import shutil
import sys

# scripts/ -> project root
SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SCRIPTS_DIR)

APPLET_DIR = os.path.join(PROJECT_ROOT, "applet")
SONGS_DIR = os.path.join(PROJECT_ROOT, "Songs")
SONGS_INPUT = os.path.join(SONGS_DIR, "input")
MODELS_DIR = os.path.join(PROJECT_ROOT, "models")
TOOLS_DIR = os.path.join(PROJECT_ROOT, "tools")

WHISPER_MODEL_DIR = os.path.join(MODELS_DIR, "faster-whisper-large-v2")

VOCAL_SEPARATE_DIR = os.path.join(PROJECT_ROOT, "vocal-separate-v0.0.4")
VOCAL_SEPARATE_EXE = os.path.join(VOCAL_SEPARATE_DIR, "start.exe")
VOCAL_SEPARATE_URL = "http://127.0.0.1:9999"
VOCAL_SEPARATE_OUTPUT = os.path.join(VOCAL_SEPARATE_DIR, "static", "files")

# What was chosen in the applet: ticked steps, video quality... (git-ignored)
SETTINGS_FILE = os.path.join(APPLET_DIR, "pipeline_settings.json")

# The light install (install.bat light) has neither, and can only spread words evenly over a line.
# light.txt switches both off on a weak PC that does have the packages.
LIGHT = os.path.exists(os.path.join(PROJECT_ROOT, "light.txt"))
HAS_ALIGNER = not LIGHT and all(importlib.util.find_spec(m) for m in ("torch", "torchaudio"))
HAS_WHISPERX = HAS_ALIGNER and importlib.util.find_spec("whisperx") is not None

TIMING_VIDEO = os.path.join(PROJECT_ROOT, "timing_video.mp4")

# Optional local secrets file (git-ignored). Example contents:
#   GENIUS_API_TOKEN=xxxxxxxx
SECRETS_FILE = os.path.join(PROJECT_ROOT, "secrets.env")


def _load_secrets():
    if not os.path.exists(SECRETS_FILE):
        return
    with open(SECRETS_FILE, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, val = line.split("=", 1)
            os.environ.setdefault(key.strip(), val.strip().strip('"'))


_load_secrets()


def _find_tool(name):
    """Look in tools/, then the vocal-separate bundle, then PATH."""
    exe = name + (".exe" if os.name == "nt" else "")
    for folder in (TOOLS_DIR, os.path.join(TOOLS_DIR, "bin"), VOCAL_SEPARATE_DIR):
        candidate = os.path.join(folder, exe)
        if os.path.exists(candidate):
            return candidate
    return shutil.which(name) or name


FFMPEG = _find_tool("ffmpeg")
FFPROBE = _find_tool("ffprobe")


def ensure_tools_on_path():
    """Put tools/ and the bundled ffmpeg folder on PATH for child processes
    (yt-dlp, whisperx, etc. look up ffmpeg/deno by name)."""
    extra = [TOOLS_DIR, os.path.join(TOOLS_DIR, "bin")]
    if os.path.isabs(FFMPEG):
        extra.append(os.path.dirname(FFMPEG))
    current = os.environ.get("PATH", "").split(os.pathsep)
    for p in reversed(extra):
        if os.path.isdir(p) and p not in current:
            current.insert(0, p)
    os.environ["PATH"] = os.pathsep.join(current)


def python_exe():
    """The interpreter that has whisperx etc. installed (the project venv)."""
    venv_py = os.path.join(PROJECT_ROOT, "venv_whisperx", "Scripts", "python.exe")
    if os.path.exists(venv_py):
        return venv_py
    return sys.executable


ensure_tools_on_path()

# Scripts print emoji; don't crash when run from a plain cp1252 console.
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
