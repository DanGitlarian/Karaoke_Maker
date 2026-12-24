"""
Vocal / instrumental separation using the bundled vocal-separate server
(vocal-separate-v0.0.4\\start.exe, a Spleeter web app on port 9999).

Usage:
    python separator.py                 # every loose audio/video file in Songs\\input
                                        # + every song folder missing vocals.wav
    python separator.py "<song folder>" # just that folder (uses song_video.mp4)

The server is started automatically if it is not already running.
Results (vocals.wav, accompaniment.wav) are copied straight into the song folder.
"""
import os
import sys
import time
import shutil
import subprocess
from urllib.parse import urlparse, unquote

import requests

from km_config import (SONGS_INPUT, VOCAL_SEPARATE_DIR, VOCAL_SEPARATE_EXE,
                       VOCAL_SEPARATE_URL, VOCAL_SEPARATE_OUTPUT)

API_URL = VOCAL_SEPARATE_URL + "/api"
MODEL = "2stems"  # change to 4stems or 5stems

VALID_EXTENSIONS = (".mp3", ".wav", ".mp4", ".m4a", ".flac", ".aac", ".ogg", ".wma", ".webm", ".mkv")
SONG_SOURCES = ("song_video.mp4", "song.mp3", "song.wav", "song.m4a")


# ---------------------------------------------------------------- server
_started = None     # the server process, if this script started it


def server_running():
    try:
        requests.get(VOCAL_SEPARATE_URL, timeout=2)
        return True
    except requests.RequestException:
        return False


def stop_server():
    """The idle server keeps most of the GPU memory, which makes WhisperX crawl.
    Only stops a server this script started."""
    if _started and _started.poll() is None:
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(_started.pid)], capture_output=True)
        print("Stopped vocal-separate to free the GPU.")


def ensure_server(timeout=180):
    global _started
    if server_running():
        return True
    if not os.path.exists(VOCAL_SEPARATE_EXE):
        print(f"ERROR: vocal-separate not found at {VOCAL_SEPARATE_EXE}")
        print("Run download_models.bat and install 'vocal-separate'.")
        return False

    print("Starting vocal-separate server (first start can take a minute)...")
    flags = subprocess.CREATE_NEW_CONSOLE if os.name == "nt" else 0
    _started = subprocess.Popen([VOCAL_SEPARATE_EXE], cwd=VOCAL_SEPARATE_DIR, creationflags=flags)

    start = time.time()
    while time.time() - start < timeout:
        if server_running():
            print("vocal-separate server is up.")
            return True
        time.sleep(2)
    print("ERROR: vocal-separate server did not start in time.")
    return False


# ---------------------------------------------------------------- separation
def _fetch_result(url, dest_folder):
    """Copy a result file from the server's static folder (or download it)."""
    path = unquote(urlparse(url).path)            # /static/files/<name>/vocals.wav
    filename = os.path.basename(path)
    dest = os.path.join(dest_folder, filename)

    local = os.path.join(VOCAL_SEPARATE_DIR, *path.lstrip("/").split("/"))
    if os.path.exists(local):
        shutil.copyfile(local, dest)
    else:
        r = requests.get(url if url.startswith("http") else VOCAL_SEPARATE_URL + path, timeout=600)
        r.raise_for_status()
        with open(dest, "wb") as f:
            f.write(r.content)
    print("   ->", dest)
    return local if os.path.exists(local) else None


def process_file(filepath, dest_folder=None, upload_name=None):
    print(f"\nProcessing: {filepath}")
    upload_name = upload_name or os.path.basename(filepath)

    with open(filepath, "rb") as f:
        response = requests.post(API_URL, timeout=1800,
                                 data={"model": MODEL},
                                 files={"file": (upload_name, f)})
    try:
        result = response.json()
    except ValueError:
        print("Invalid response from server.")
        return False

    if result.get("code") != 0:
        print("Error:", result.get("msg"))
        return False

    print("Separation successful!")
    if dest_folder is None:
        # Old batch behaviour: result folders are moved into Songs\input afterwards
        for url in result["data"]:
            print("   ->", url)
        return True

    os.makedirs(dest_folder, exist_ok=True)
    leftovers = set()
    for url in result["data"]:
        local = _fetch_result(url, dest_folder)
        if local:
            leftovers.add(os.path.dirname(local))
    # tidy up the server's copy so static\files doesn't grow forever
    for d in leftovers:
        shutil.rmtree(d, ignore_errors=True)
    return True


def find_song_source(folder):
    for name in SONG_SOURCES:
        p = os.path.join(folder, name)
        if os.path.exists(p):
            return p
    return None


def process_folder(folder):
    src = find_song_source(folder)
    if not src:
        print(f"Skipping {folder}: no song_video.mp4 / song audio found.")
        return False
    ext = os.path.splitext(src)[1]
    upload_name = os.path.basename(os.path.normpath(folder)) + ext
    return process_file(src, dest_folder=folder, upload_name=upload_name)


def move_server_output_to_input():
    """Equivalent of the old robocopy step in Karaoke_maker.bat."""
    if not os.path.isdir(VOCAL_SEPARATE_OUTPUT):
        return
    for item in os.listdir(VOCAL_SEPARATE_OUTPUT):
        src = os.path.join(VOCAL_SEPARATE_OUTPUT, item)
        if os.path.isdir(src):
            shutil.copytree(src, os.path.join(SONGS_INPUT, item), dirs_exist_ok=True)
            shutil.rmtree(src, ignore_errors=True)


def main():
    if not ensure_server():
        sys.exit(1)

    if len(sys.argv) > 1:
        ok = process_folder(sys.argv[1])
        sys.exit(0 if ok else 1)

    print("Scanning folder:", SONGS_INPUT)
    for name in os.listdir(SONGS_INPUT):
        full = os.path.join(SONGS_INPUT, name)
        if os.path.isfile(full) and name.lower().endswith(VALID_EXTENSIONS):
            process_file(full)
        elif os.path.isdir(full) and not os.path.exists(os.path.join(full, "vocals.wav")):
            if find_song_source(full):
                process_folder(full)
    move_server_output_to_input()
    print("\nDone!")


if __name__ == "__main__":
    try:
        main()
    finally:
        stop_server()
