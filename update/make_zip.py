"""Makes Karaoke_Maker_update.zip for someone who has an older version: python update/make_zip.py"""
import os
import subprocess
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, "Karaoke_Maker_update.zip")
TOP = "Karaoke_Maker_update/"

# Only files git knows, so no songs, keys or settings can slip in
files = subprocess.check_output(["git", "-C", ROOT, "ls-files", "-z"], text=True, encoding="utf-8").split("\0")
files = [f for f in files if f and not f.startswith(("update/", ".git"))]
if os.path.exists(os.path.join(ROOT, "timing_video.mp4")):
    files.append("timing_video.mp4")

with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as z:
    for name in ("UPDATE.bat", "READ ME FIRST.txt", "update.py"):
        z.write(os.path.join(HERE, name), TOP + name)
    for f in files:
        z.write(os.path.join(ROOT, f), TOP + "new_files/" + f)
print(f"{OUT}\n{len(files)} files, {os.path.getsize(OUT) / 1e6:.1f} MB")
