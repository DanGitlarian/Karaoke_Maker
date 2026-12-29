"""
Karaoke Maker - model & tool downloader.

The big files (AI models, vocal-separate, ffmpeg...) are NOT stored in git.
Run this (or download_models.bat) and pick what you need, one at a time.

    python download_models.py            interactive menu
    python download_models.py whisper    download one item by key
    python download_models.py --check    just print what is missing
"""
import os
import sys
import shutil
import zipfile
import tempfile
import subprocess
import urllib.request

ROOT = os.path.dirname(os.path.abspath(__file__))
MODELS = os.path.join(ROOT, "models")
TOOLS = os.path.join(ROOT, "tools")
VS_DIR = os.path.join(ROOT, "vocal-separate-v0.0.4")
VENV_PY = os.path.join(ROOT, "venv_whisperx", "Scripts", "python.exe")

WHISPER_DIR = os.path.join(MODELS, "faster-whisper-large-v2")
WHISPER_REPO = "https://huggingface.co/Systran/faster-whisper-large-v2/resolve/main/"
WHISPER_FILES = ["config.json", "tokenizer.json", "vocabulary.txt", "model.bin"]

VS_URL = "https://github.com/jianchang512/vocal-separate/releases/download/v0.0.4/vocal-separate-v0.0.4.7z"
VS_MODELS_URL = "https://github.com/jianchang512/vocal-separate/releases/download/0.0/models-all.7z"
FFMPEG_URL = "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip"
DENO_URL = "https://github.com/denoland/deno/releases/latest/download/deno-x86_64-pc-windows-msvc.zip"

TIMING_URL = "https://download.pytorch.org/torchaudio/models/wav2vec2_fairseq_large_lv60k_asr_ls960.pth"
TIMING_CKPT = os.path.join(os.path.expanduser("~"), ".cache", "torch", "hub", "checkpoints",
                           "wav2vec2_fairseq_large_lv60k_asr_ls960.pth")
ALIGN_CKPT = os.path.join(os.path.expanduser("~"), ".cache", "torch", "hub", "checkpoints",
                          "wav2vec2_fairseq_base_ls960_asr_ls960.pth")


# ------------------------------------------------------------------ helpers
def download(url, dest):
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    tmp = dest + ".part"
    req = urllib.request.Request(url, headers={"User-Agent": "karaoke-maker-downloader"})
    print(f"  Downloading {url}")
    with urllib.request.urlopen(req) as r, open(tmp, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        done = 0
        while True:
            chunk = r.read(1024 * 1024)
            if not chunk:
                break
            f.write(chunk)
            done += len(chunk)
            if total:
                pct = done * 100 // total
                sys.stdout.write(f"\r  {done / 1e6:8.1f} / {total / 1e6:.1f} MB  ({pct}%)")
            else:
                sys.stdout.write(f"\r  {done / 1e6:8.1f} MB")
            sys.stdout.flush()
    print()
    os.replace(tmp, dest)
    return dest


def extract_7z(archive, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    for exe in (r"C:\Program Files\7-Zip\7z.exe", r"C:\Program Files (x86)\7-Zip\7z.exe",
                shutil.which("7z") or "", shutil.which("7za") or ""):
        if exe and os.path.exists(exe):
            subprocess.check_call([exe, "x", "-y", f"-o{out_dir}", archive])
            return
    # Fallback: py7zr (pure python)
    py = VENV_PY if os.path.exists(VENV_PY) else sys.executable
    subprocess.check_call([py, "-m", "pip", "install", "-q", "py7zr"])
    subprocess.check_call([py, "-c", "import py7zr,sys; py7zr.SevenZipFile(sys.argv[1]).extractall(sys.argv[2])",
                           archive, out_dir])


def find_dir_containing(root, filename):
    for dirpath, _dirs, files in os.walk(root):
        if filename in files:
            return dirpath
    return None


def size_of(path):
    if os.path.isfile(path):
        return os.path.getsize(path)
    total = 0
    for dp, _d, fs in os.walk(path):
        total += sum(os.path.getsize(os.path.join(dp, f)) for f in fs)
    return total


# ------------------------------------------------------------------ installers
def have_whisper():
    return all(os.path.exists(os.path.join(WHISPER_DIR, f)) for f in WHISPER_FILES) and \
        os.path.getsize(os.path.join(WHISPER_DIR, "model.bin")) > 1_000_000_000


def get_whisper():
    for name in WHISPER_FILES:
        dest = os.path.join(WHISPER_DIR, name)
        if os.path.exists(dest) and (name != "model.bin" or os.path.getsize(dest) > 1_000_000_000):
            print(f"  {name} already present")
            continue
        download(WHISPER_REPO + name, dest)


def have_vocal_separate():
    return os.path.exists(os.path.join(VS_DIR, "start.exe")) and \
        os.path.isdir(os.path.join(VS_DIR, "pretrained_models", "2stems"))


def get_vocal_separate():
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        archive = download(VS_URL, os.path.join(tmp, "vs.7z"))
        print("  Extracting (this takes a while)...")
        extract_7z(archive, os.path.join(tmp, "x"))
        src = find_dir_containing(os.path.join(tmp, "x"), "start.exe")
        if not src:
            raise RuntimeError("start.exe not found in the archive")
        os.makedirs(VS_DIR, exist_ok=True)
        for item in os.listdir(src):
            dst = os.path.join(VS_DIR, item)
            if os.path.isdir(dst):
                shutil.rmtree(dst)
            elif os.path.exists(dst):
                os.remove(dst)
            shutil.move(os.path.join(src, item), dst)
    if not os.path.isdir(os.path.join(VS_DIR, "pretrained_models", "2stems")):
        print("  The app archive has no 2stems model - fetching the model pack too.")
        get_vs_models()


def have_vs_models():
    pm = os.path.join(VS_DIR, "pretrained_models")
    return all(os.path.isdir(os.path.join(pm, s)) for s in ("2stems", "4stems", "5stems"))


def get_vs_models():
    if not os.path.isdir(VS_DIR):
        print("  Install vocal-separate first.")
        return
    pm = os.path.join(VS_DIR, "pretrained_models")
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        archive = download(VS_MODELS_URL, os.path.join(tmp, "models.7z"))
        print("  Extracting...")
        extract_7z(archive, os.path.join(tmp, "x"))
        for dirpath, dirs, _files in os.walk(os.path.join(tmp, "x")):
            for d in list(dirs):
                if d in ("2stems", "4stems", "5stems"):
                    dst = os.path.join(pm, d)
                    if os.path.isdir(dst):
                        shutil.rmtree(dst)
                    os.makedirs(pm, exist_ok=True)
                    shutil.move(os.path.join(dirpath, d), dst)
                    dirs.remove(d)
                    print(f"  installed {d}")


def have_ffmpeg():
    return any(os.path.exists(os.path.join(p, "ffmpeg.exe")) for p in (TOOLS, VS_DIR)) or bool(shutil.which("ffmpeg"))


def get_ffmpeg():
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        archive = download(FFMPEG_URL, os.path.join(tmp, "ffmpeg.zip"))
        with zipfile.ZipFile(archive) as z:
            for member in z.namelist():
                base = os.path.basename(member)
                if base in ("ffmpeg.exe", "ffprobe.exe"):
                    os.makedirs(TOOLS, exist_ok=True)
                    with z.open(member) as src, open(os.path.join(TOOLS, base), "wb") as dst:
                        shutil.copyfileobj(src, dst)
                    print(f"  installed tools\\{base}")


def have_deno():
    return os.path.exists(os.path.join(TOOLS, "deno.exe")) or bool(shutil.which("deno"))


def get_deno():
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        archive = download(DENO_URL, os.path.join(tmp, "deno.zip"))
        with zipfile.ZipFile(archive) as z:
            os.makedirs(TOOLS, exist_ok=True)
            with z.open("deno.exe") as src, open(os.path.join(TOOLS, "deno.exe"), "wb") as dst:
                shutil.copyfileobj(src, dst)
    print("  installed tools\\deno.exe")


def have_timing():
    return os.path.exists(TIMING_CKPT)


def get_timing():
    if have_timing():
        print("  already present")
        return
    download(TIMING_URL, TIMING_CKPT)


def have_align():
    return os.path.exists(ALIGN_CKPT)


def get_align():
    if not os.path.exists(VENV_PY):
        print("  Run install.bat first (needs the venv).")
        return
    subprocess.check_call([VENV_PY, "-c",
                           "import whisperx; whisperx.load_align_model(language_code='en', device='cpu'); print('ok')"])


def have_ytdlp():
    if not os.path.exists(VENV_PY):
        return False
    return subprocess.run([VENV_PY, "-c", "import yt_dlp"], capture_output=True).returncode == 0


def get_ytdlp():
    py = VENV_PY if os.path.exists(VENV_PY) else sys.executable
    subprocess.check_call([py, "-m", "pip", "install", "-U", "--pre", "yt-dlp[default,curl-cffi]"])


# key: (label, size, required, have, get)
FULL_ONLY = ("timing", "whisper", "align")     # useless without torch, see install.bat


def is_light():
    return os.path.exists(os.path.join(ROOT, "light.txt")) or os.path.exists(VENV_PY) and not os.path.isdir(os.path.join(ROOT, "venv_whisperx", "Lib", "site-packages", "torch"))


ITEMS = {
    "timing": ("Word timing model for the 'Best' method (auto-downloads on first use otherwise)", "~1.3 GB", False,
               have_timing, get_timing),
    "whisper": ("faster-whisper-large-v2 (WhisperX; for its methods and songs without lyrics)", "~3.0 GB", False, have_whisper, get_whisper),
    "separate": ("vocal-separate v0.0.4 (vocal/instrumental splitter, includes ffmpeg)", "~0.8 GB download", True,
                 have_vocal_separate, get_vocal_separate),
    "stems": ("Extra Spleeter models 4stems/5stems (optional)", "~0.4 GB", False, have_vs_models, get_vs_models),
    "align": ("WhisperX English alignment model (auto-downloads on first use otherwise)", "~360 MB", False,
              have_align, get_align),
    "ffmpeg": ("ffmpeg (only if you skip vocal-separate)", "~100 MB", False, have_ffmpeg, get_ffmpeg),
    "deno": ("deno (lets yt-dlp solve YouTube's JS challenges)", "~45 MB", False, have_deno, get_deno),
    "ytdlp": ("yt-dlp (install / update inside the venv)", "small", False, have_ytdlp, get_ytdlp),
}


def status_line(key):
    label, size, required, have, _get = ITEMS[key]
    ok = have()
    mark = "[x]" if ok else ("[ ]" if not required else "[!]")
    return ok, f"{mark} {key:9s} {label}  ({size})"


def check():
    missing = [k for k, v in ITEMS.items() if v[2] and not v[3]()]
    if missing:
        print("Missing required downloads: " + ", ".join(missing))
        print("Run download_models.bat to get them.\n")
    return not missing


def install(key):
    label = ITEMS[key][0]
    print(f"\n=== {label} ===")
    try:
        ITEMS[key][4]()
        print(f"=== done: {key} ===")
    except Exception as e:
        print(f"!!! {key} failed: {e}")


def menu():
    while True:
        print("\nKaraoke Maker - models & tools   ([x] installed, [!] required & missing)\n")
        keys = [k for k in ITEMS if not (is_light() and k in FULL_ONLY)]
        for i, k in enumerate(keys, 1):
            print(f" {i}. " + status_line(k)[1])
        print("\nEnter a number (or several, e.g. 1 2), 'r' for all required, or 'q' to quit.")
        choice = input("> ").strip().lower()
        if choice in ("q", "quit", "exit", ""):
            return
        if choice == "r":
            for k in keys:
                if ITEMS[k][2] and not ITEMS[k][3]():
                    install(k)
            continue
        for tok in choice.replace(",", " ").split():
            if tok.isdigit() and 1 <= int(tok) <= len(keys):
                install(keys[int(tok) - 1])
            elif tok in ITEMS:
                install(tok)
            else:
                print(f"? {tok}")


if __name__ == "__main__":
    args = sys.argv[1:]
    if args == ["--check"]:
        check()
    elif args:
        for a in args:
            if a in ITEMS:
                install(a)
            else:
                print(f"Unknown item '{a}'. Choices: {', '.join(ITEMS)}")
    else:
        menu()
