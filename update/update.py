"""
Brings an older Karaoke Maker folder up to date. Started by UPDATE.bat, with the old folder's own Python:
    python update.py <karaoke maker folder> [--full] [--no-shortcut]

Replaces applet/ and scripts/ completely. The old ones are moved to old_version_<date>/.
Never touches Songs/, venv_whisperx/ (only adds what is missing), models/ or vocal-separate.
Without --full the PC is set to light: quick timing and 720p videos, also if WhisperX is installed.
"""
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
NEW = os.path.join(HERE, "new_files")
REPLACED = ("applet", "scripts")        # whole folders
KEEP = (os.path.join("applet", "pipeline_settings.json"), os.path.join("scripts", "lyrics_defaults.json"))
# Only what is missing gets installed, so the packages that already work there stay as they are
PACKAGES = ["customtkinter>=5.2", "python-vlc>=3", "beautifulsoup4", "requests", "pillow", "numpy"]


def pip(*args):
    return subprocess.run([sys.executable, "-m", "pip", "install", "--disable-pip-version-check", *args]).returncode == 0


def replace_files(root):
    """Old files go to a backup folder. If one can't be moved, everything is put back."""
    backup = os.path.join(root, time.strftime("old_version_%Y-%m-%d_%H%M%S"))
    os.makedirs(backup)
    moved = []
    items = [i for i in os.listdir(NEW) if i != "timing_video.mp4" or not os.path.exists(os.path.join(root, i))]
    try:
        for item in items:
            old = os.path.join(root, item)
            if not os.path.exists(old):
                continue
            if os.path.isdir(old) and item not in REPLACED:
                shutil.copytree(old, os.path.join(backup, item))
            else:
                os.rename(old, os.path.join(backup, item))      # all or nothing, unlike shutil.move
                moved.append(item)
    except OSError as e:
        for item in moved:
            os.rename(os.path.join(backup, item), os.path.join(root, item))
        print(f"\n[ERROR] {e}\nNothing was changed. Close Karaoke Maker and any open files from it, then try again.")
        return None
    for item in items:
        src, dst = os.path.join(NEW, item), os.path.join(root, item)
        if os.path.isdir(src):
            shutil.copytree(src, dst, dirs_exist_ok=True)
        else:
            shutil.copyfile(src, dst)
    for name in KEEP:
        if os.path.exists(os.path.join(backup, name)):
            shutil.copyfile(os.path.join(backup, name), os.path.join(root, name))
    return backup


def desktop_shortcut(root):
    env = dict(os.environ, KM_ROOT=root)
    subprocess.run(["powershell", "-NoProfile", "-Command",
                    "$s = (New-Object -ComObject WScript.Shell).CreateShortcut("
                    "[Environment]::GetFolderPath('Desktop') + '\\Karaoke Maker.lnk');"
                    "$s.TargetPath = $env:KM_ROOT + '\\Karaoke_Maker.exe'; $s.WorkingDirectory = $env:KM_ROOT; $s.Save()"],
                   env=env)


def main():
    root = os.path.abspath(sys.argv[1])
    print(f"Updating {root}\n\n1/4  Adding missing packages...")
    if not pip(*PACKAGES):
        print("\n[ERROR] The packages could not be installed, see above. Nothing was changed.\n"
              "Check the internet connection and try again.")
        return 1
    print("\n     Installing the newest yt-dlp (downloads the songs from YouTube)...")
    if not pip("-U", "--pre", "yt-dlp[default,curl-cffi]"):
        pip("-U", "yt-dlp")     # plain version: enough for most videos

    print("\n2/4  Replacing the old applet and scripts...")
    backup = replace_files(root)
    if not backup:
        return 1
    print(f"     The old ones are in {backup}")

    print("\n3/4  Settings and tools...")
    light = os.path.join(root, "light.txt")
    if "--full" in sys.argv:
        if os.path.exists(light):
            os.remove(light)
    else:
        with open(light, "w") as f:
            f.write("This PC uses the light mode. Delete this file to use WhisperX and exact timing.\n")
    os.makedirs(os.path.join(root, "Songs", "input"), exist_ok=True)
    if not os.path.exists(os.path.join(root, "secrets.env")):
        shutil.copyfile(os.path.join(root, "secrets.env.example"), os.path.join(root, "secrets.env"))

    sys.path.insert(0, root)
    import download_models
    if not download_models.have_deno():
        download_models.install("deno")

    print("\n4/4  Checking...")
    problems = []
    if not download_models.have_ytdlp():
        problems.append("yt-dlp (downloads songs from YouTube) could not be installed: check the internet and run UPDATE.bat again.")
    if not download_models.have_deno():
        problems.append("deno (helps yt-dlp with YouTube) is missing: run download_models.bat and pick 'deno'.")
    if not download_models.have_vocal_separate():
        problems.append("vocal-separate (splits off the vocals) is missing: run download_models.bat and pick 'separate'.")
    if not download_models.have_ffmpeg():
        problems.append("ffmpeg (makes the videos) is missing: run download_models.bat and pick 'ffmpeg'.")
    if subprocess.run([sys.executable, "-c", "import vlc; vlc.Instance()"], capture_output=True).returncode:
        problems.append("VLC media player (64-bit) is missing: get it from https://www.videolan.org/vlc/")
    if "--no-shortcut" not in sys.argv:
        desktop_shortcut(root)
    print("\n============================================\n  DONE. Your songs were not touched.\n"
          "  Start it with Karaoke_Maker.exe, or 'Karaoke Maker' on the desktop.\n"
          "============================================")
    for p in problems:
        print(f"\n[!] {p}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
