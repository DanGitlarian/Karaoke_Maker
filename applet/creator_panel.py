import os
import re
import sys
import glob
import shutil
import threading
import subprocess
import importlib.util
from tkinter import messagebox, filedialog
import customtkinter as ctk
from script_runner import ScriptRunner, SCRIPTS_DIR
from filled_lyrics_handler import FilledLyricsHandler
from ui_components import ToolTip

import km_config

INPUT_ROOT = km_config.SONGS_INPUT


class CreatorPanel(ctk.CTkFrame):
    def __init__(self, parent):
        super().__init__(parent)
        self.runner = ScriptRunner()
        self.current_folder = ""

        # Scrollable area for all the buttons, log pinned below it
        self.body = ctk.CTkScrollableFrame(self, fg_color="transparent")
        self.body.pack(fill="both", expand=True)
        body = self.body

        # ==========================================
        # --- Quick YouTube One-Button Pipeline ---
        # ==========================================
        ctk.CTkLabel(body, text="⚡ Quick YouTube Karaoke:", font=("Arial", 12, "bold")).pack(
            padx=6, pady=(6, 3), anchor="w")

        self.ent_yt_url = ctk.CTkEntry(body, placeholder_text="Paste YouTube URL here...")
        self.ent_yt_url.pack(padx=6, pady=3, fill="x")

        self.yt_opts_frame = ctk.CTkFrame(body, fg_color="transparent")
        self.yt_opts_frame.pack(fill="x", padx=6, pady=2)

        self.var_use_whisperx = ctk.BooleanVar(value=True)
        self.chk_whisperx = ctk.CTkCheckBox(self.yt_opts_frame, text="WhisperX",
                                            variable=self.var_use_whisperx, width=80, font=("Arial", 11))
        self.chk_whisperx.pack(side="left", padx=(0, 4))
        ToolTip(self.chk_whisperx, "Use WhisperX to get word timings (needs the faster-whisper model)")

        self.var_auto_finalize = ctk.BooleanVar(value=False)
        self.chk_auto_finalize = ctk.CTkCheckBox(self.yt_opts_frame, text="Render",
                                                 variable=self.var_auto_finalize, width=70, font=("Arial", 11))
        self.chk_auto_finalize.pack(side="left", padx=(0, 4))
        ToolTip(self.chk_auto_finalize, "Render karaoke_video.mp4 automatically at the end")

        self.cbo_browser = ctk.CTkComboBox(self.yt_opts_frame,
                                           values=["none", "chrome", "edge", "firefox", "brave"],
                                           width=85, font=("Arial", 11))
        self.cbo_browser.set("none")
        self.cbo_browser.pack(side="right")
        ToolTip(self.cbo_browser, "Borrow cookies from this browser (only needed for age-gated / blocked videos)")

        yt_btns = ctk.CTkFrame(body, fg_color="transparent")
        yt_btns.pack(fill="x", padx=6, pady=(3, 2))
        self.btn_yt_go = ctk.CTkButton(yt_btns, text="🚀 Download & Auto-Build", fg_color="#8e44ad",
                                       hover_color="#9b59b6", text_color="white", font=("Arial", 12, "bold"),
                                       command=lambda: self.start_youtube_pipeline(download_only=False))
        self.btn_yt_go.pack(side="left", fill="x", expand=True, padx=(0, 3))
        self.btn_yt_dl = ctk.CTkButton(yt_btns, text="⬇ Only", width=60, fg_color="#6c3483",
                                       command=lambda: self.start_youtube_pipeline(download_only=True))
        self.btn_yt_dl.pack(side="left")
        ToolTip(self.btn_yt_dl, "Only download song_video.mp4 + captions into a new song folder")

        self.btn_yt_update = ctk.CTkButton(body, text="⟳ Update yt-dlp", height=22, fg_color="#444",
                                           font=("Arial", 11), command=self.update_ytdlp)
        self.btn_yt_update.pack(padx=6, pady=(0, 8), fill="x")
        ToolTip(self.btn_yt_update, "YouTube breaks yt-dlp often. Click this when downloads start failing.")

        # ==========================================
        # --- Pipeline steps ---
        # ==========================================
        hdr = ctk.CTkFrame(body, fg_color="transparent")
        hdr.pack(fill="x", padx=6, pady=(5, 3))
        ctk.CTkLabel(hdr, text="Pipeline:", font=("Arial", 12, "bold")).pack(side="left")
        self.seg_target = ctk.CTkSegmentedButton(hdr, values=["This song", "All songs"], width=150)
        self.seg_target.set("This song")
        self.seg_target.pack(side="right")


        self._step_btn(body, "1. Separate Vocals", "separator.py",
                       "song_video.mp4 -> vocals.wav + accompaniment.wav (vocal-separate starts automatically)")
        self._step_btn(body, "2. Fetch Lyrics (Genius)", "lyric_fetcher.py",
                       "Folder must be named 'Artist - Title'. Writes lyrics.txt. Needs GENIUS_API_TOKEN in secrets.env")
        self._step_btn(body, "3. Transcribe (WhisperX)", "transcribe_lyrics.py",
                       "vocals.wav (+ lyrics.txt if present) -> vocals.json with word timings")
        self._step_btn(body, "4. Align lyrics.txt to WhisperX", "generate_timestamped_lyrics.py",
                       "vocals.json + lyrics.txt -> timestamped_lyrics.txt", folder_flag="--folder",
                       extra_args=["--mode", "align_json"])
        self._step_btn(body, "5. Align Line Lyrics (SRT lines)", "align_line_lyrics.py",
                       "line_lyrics.txt + vocals.wav -> aligned_lyrics.txt (word timing inside each SRT line)")

        batch = ctk.CTkFrame(body, fg_color="transparent")
        batch.pack(fill="x", padx=6, pady=(6, 0))
        b1 = ctk.CTkButton(batch, text="Clean file names", fg_color="#555", font=("Arial", 11),
                           command=lambda: self.run_pipeline_step("preprocess_filenames.py"))
        b1.pack(side="left", fill="x", expand=True, padx=(0, 3))
        ToolTip(b1, "Strips '(Official Video)' etc. from loose files in Songs\\input")
        b2 = ctk.CTkButton(batch, text="Organize into folders", fg_color="#555", font=("Arial", 11),
                           command=lambda: self.run_pipeline_step("organize_songs.py"))
        b2.pack(side="left", fill="x", expand=True)
        ToolTip(b2, "Loose videos in Songs\\input -> Songs\\input\\<name>\\song_video.mp4")

        # ==========================================
        # --- Single Song Actions ---
        # ==========================================
        ctk.CTkLabel(body, text="Current Folder Output:", font=("Arial", 12, "bold")).pack(
            padx=6, pady=(12, 5), anchor="w")

        self.cut_frame = ctk.CTkFrame(body, fg_color="transparent")
        self.cut_frame.pack(fill="x", padx=6, pady=3)
        ctk.CTkLabel(self.cut_frame, text="Cut (s):", font=("Arial", 11)).pack(side="left", padx=(0, 5))
        self.ent_cut_seconds = ctk.CTkEntry(self.cut_frame, width=60, placeholder_text="0.0")
        self.ent_cut_seconds.pack(side="left", padx=(0, 5))
        self.ent_cut_seconds.insert(0, "0.0")
        self.btn_cut_start = ctk.CTkButton(self.cut_frame, text="✂ Cut From Start", fg_color="#e74c3c",
                                           hover_color="#c0392b", text_color="white", font=("Arial", 11, "bold"),
                                           command=self.handle_cut_from_start)
        self.btn_cut_start.pack(side="left", fill="x", expand=True)

        self.btn_preview_vid = ctk.CTkButton(body, text="🎞 Lyric Check Video (with vocals)", fg_color="#16a085",
                                             command=self.make_lyric_check_video)
        self.btn_preview_vid.pack(padx=6, pady=3, fill="x")
        ToolTip(self.btn_preview_vid, "song_video.mp4 + subtitles, original audio. For checking timing.")

        self.btn_karaoke = ctk.CTkButton(body, text="🎬 Make Karaoke Video", fg_color="#e67e22",
                                         hover_color="#d35400", text_color="white", font=("Arial", 12, "bold"),
                                         command=self.make_karaoke_video)
        self.btn_karaoke.pack(padx=6, pady=3, fill="x")
        ToolTip(self.btn_karaoke, "song_video.mp4 + accompaniment.wav + applet lyrics -> karaoke_video.mp4")

        # ==========================================
        # --- Advanced ---
        # ==========================================
        ctk.CTkLabel(body, text="Other scripts (batch, all songs):", font=("Arial", 11)).pack(
            padx=6, pady=(12, 2), anchor="w")
        adv = ctk.CTkFrame(body, fg_color="transparent")
        adv.pack(fill="x", padx=6, pady=(0, 4))
        scripts = sorted(f for f in os.listdir(SCRIPTS_DIR)
                         if f.endswith(".py") and f not in ("km_config.py",))
        self.cbo_script = ctk.CTkComboBox(adv, values=scripts, font=("Arial", 11))
        self.cbo_script.set(scripts[0] if scripts else "")
        self.cbo_script.pack(side="left", fill="x", expand=True, padx=(0, 3))
        ctk.CTkButton(adv, text="Run", width=50,
                      command=lambda: self.run_pipeline_step(self.cbo_script.get())).pack(side="left")

        tools = ctk.CTkFrame(body, fg_color="transparent")
        tools.pack(fill="x", padx=6, pady=(2, 6))
        ctk.CTkButton(tools, text="📦 Models & Tools", fg_color="#555", font=("Arial", 11),
                      command=self.open_model_downloader).pack(side="left", fill="x", expand=True, padx=(0, 3))
        ctk.CTkButton(tools, text="📂 Open Folder", fg_color="#555", font=("Arial", 11),
                      command=self.open_current_folder).pack(side="left", fill="x", expand=True)

        # ==========================================
        # --- Live Log Window ---
        # ==========================================
        ctk.CTkLabel(self, text="Console Output:", font=("Arial", 11)).pack(padx=10, pady=(6, 2), anchor="w")
        self.txt_log = ctk.CTkTextbox(self, height=170, font=("Consolas", 10))
        self.txt_log.pack(padx=6, pady=(0, 6), fill="x")

    # ------------------------------------------------------------------ helpers
    def _step_btn(self, parent, text, script, tip, folder_flag=None, extra_args=None):
        btn = ctk.CTkButton(parent, text=text, anchor="w",
                            command=lambda: self.run_target_step(script, folder_flag, extra_args))
        btn.pack(padx=6, pady=3, fill="x")
        ToolTip(btn, f"{script}\n{tip}")
        return btn

    def set_folder(self, folder_path):
        self.current_folder = folder_path

    def log_message(self, text):
        self.after(0, lambda: self._append_log(text))

    def _append_log(self, text):
        self.txt_log.insert("end", text)
        self.txt_log.see("end")

    def _refresh_ui(self, folder=None):
        """Reload the song folder in every panel (thread-safe)."""
        def do():
            app = self.winfo_toplevel()
            target = folder or self.current_folder
            if target and hasattr(app, "set_song_folder"):
                app.set_song_folder(target)
        self.after(0, do)

    def _require_folder(self):
        if not self.current_folder:
            messagebox.showwarning("Warning", "Please select a song folder first!")
            return False
        return True

    def run_pipeline_step(self, script_name, args=None, completion_callback=None):
        self.runner.run_script_async(script_name, args=args, log_callback=self.log_message,
                                     completion_callback=completion_callback)

    def run_target_step(self, script_name, folder_flag=None, extra_args=None):
        """Runs a step on the selected folder ('This song') or on all of Songs\\input."""
        args = list(extra_args or [])
        if self.seg_target.get() == "This song":
            if not self._require_folder():
                return
            args += ([folder_flag] if folder_flag else []) + [self.current_folder]
            done = lambda ok: self._refresh_ui()
        else:
            done = None
        self.run_pipeline_step(script_name, args=args, completion_callback=done)

    def run_chain(self, steps, on_done=None):
        """steps: list of (script, args). Stops at the first failure."""
        steps = list(steps)

        def next_step(ok=True):
            if not ok:
                self.log_message("⛔ Stopped: previous step failed.\n")
                if on_done:
                    on_done(False)
                return
            if not steps:
                if on_done:
                    on_done(True)
                return
            script, args = steps.pop(0)
            self.run_pipeline_step(script, args=args, completion_callback=next_step)

        next_step(True)

    def open_current_folder(self):
        target = self.current_folder or INPUT_ROOT
        os.makedirs(target, exist_ok=True)
        os.startfile(target)

    def open_model_downloader(self):
        script = os.path.join(km_config.PROJECT_ROOT, "download_models.py")
        flags = subprocess.CREATE_NEW_CONSOLE if os.name == "nt" else 0
        subprocess.Popen([self.runner.python_exe, script], cwd=km_config.PROJECT_ROOT, creationflags=flags)

    # ==========================================================
    # --- yt-dlp ---
    # ==========================================================
    def _ytdlp_cmd(self):
        """yt-dlp lives inside the project venv (python -m yt_dlp) so there is a
        single copy to update. Falls back to tools\\yt-dlp.exe or PATH."""
        if getattr(self, "_ytdlp_cached", None):
            return list(self._ytdlp_cached)
        self._ytdlp_cached = self._find_ytdlp()
        return list(self._ytdlp_cached)

    def _find_ytdlp(self):
        py = self.runner.python_exe
        if py == sys.executable:
            has_module = importlib.util.find_spec("yt_dlp") is not None
        else:
            has_module = subprocess.run([py, "-c", "import yt_dlp"], capture_output=True).returncode == 0
        if has_module:
            return [py, "-m", "yt_dlp"]
        exe = os.path.join(km_config.TOOLS_DIR, "yt-dlp.exe")
        if os.path.exists(exe):
            return [exe]
        return [shutil.which("yt-dlp") or "yt-dlp"]

    def _ytdlp_common_args(self):
        args = ["--no-playlist"]
        if os.path.isabs(km_config.FFMPEG):
            args += ["--ffmpeg-location", os.path.dirname(km_config.FFMPEG)]
        return args

    def update_ytdlp(self):
        self.btn_yt_update.configure(state="disabled", text="⏳ Updating yt-dlp...")
        cmd = [self.runner.python_exe, "-m", "pip", "install", "-U", "--pre", "yt-dlp[default,curl-cffi]"]

        def done(ok):
            self.after(0, lambda: self.btn_yt_update.configure(state="normal", text="⟳ Update yt-dlp"))
        self.runner.run_command_async(cmd, label="yt-dlp update", log_callback=self.log_message,
                                      completion_callback=done)

    # ==========================================================
    # --- YOUTUBE ONE-BUTTON AUTOMATION LOGIC ---
    # ==========================================================
    def start_youtube_pipeline(self, download_only=False):
        url = self.ent_yt_url.get().strip()
        if not url:
            messagebox.showwarning("Missing URL", "Please enter a YouTube video URL first.")
            return

        use_whisperx = self.var_use_whisperx.get()
        auto_render = self.var_auto_finalize.get()

        self.btn_yt_go.configure(state="disabled", text="⏳ Working...")
        self.btn_yt_dl.configure(state="disabled")
        threading.Thread(target=self._youtube_worker,
                         args=(url, use_whisperx, auto_render, download_only), daemon=True).start()

    def _run_ytdlp(self, args):
        """Run yt-dlp, streaming output to the log. Returns (code, stdout_lines)."""
        lines = []

        def cb(line):
            lines.append(line)
            self.log_message(line)
        code = self.runner.run_command(self._ytdlp_cmd() + args, log_callback=cb, cwd=km_config.PROJECT_ROOT)
        return code, lines

    def _youtube_worker(self, url, use_whisperx, auto_render, download_only):
        try:
            self.log_message(f"\n=== Starting YouTube {'Download' if download_only else 'Auto-Build'} ===\nURL: {url}\n")
            self.log_message(f"🔧 Using yt-dlp: {' '.join(self._ytdlp_cmd())}\n")
            if not shutil.which("deno"):
                self.log_message("ℹ deno not found - YouTube may only offer low-quality formats. "
                                 "Install it from 📦 Models & Tools.\n")

            browser = self.cbo_browser.get().strip().lower()
            cookie_args = ["--cookies-from-browser", browser] if browser and browser != "none" else []
            common = self._ytdlp_common_args()

            # 1. Title -> folder name
            title_args = [*common, "--ignore-no-formats-error", "--print", "title", url]
            res =subprocess.run(self._ytdlp_cmd() + cookie_args + title_args,
                                 capture_output=True, text=True, encoding="utf-8", errors="replace",
                                 creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
            if (res.returncode != 0 or not res.stdout.strip()) and cookie_args:
                self.log_message(f"⚠ Cookie attempt ({browser}) failed; retrying without cookies...\n")
                cookie_args = []
                res = subprocess.run(self._ytdlp_cmd() + title_args, capture_output=True, text=True,
                                     encoding="utf-8", errors="replace",
                                     creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
            if res.returncode != 0 or not res.stdout.strip():
                self.log_message(f"❌ Failed to fetch video info:\n{res.stderr}\n"
                                 "Tip: click '⟳ Update yt-dlp' and try again.\n")
                return

            raw_title = res.stdout.strip().splitlines()[0]
            clean_title = re.sub(r'[\\/*?:"<>|]', "", raw_title).strip().rstrip(".")
            song_folder = os.path.join(INPUT_ROOT, clean_title)
            os.makedirs(song_folder, exist_ok=True)
            self.log_message(f"📁 Song folder: {song_folder}\n")

            # 2. Download video + English captions
            video_out = os.path.join(song_folder, "song_video.mp4")
            dl_args = [
                *cookie_args, *common,
                "-f", "bv*[ext=mp4]+ba[ext=m4a]/bv*+ba/b",
                "--merge-output-format", "mp4",
                "--remux-video", "mp4",
                "-o", os.path.join(song_folder, "song_video.%(ext)s"),
                "--write-subs", "--write-auto-subs",
                # explicit list: "en.*" also matches auto-translations (en-de...) -> HTTP 429 aborts
                "--sub-langs", "en,en-orig,en-US,en-GB",
                "--convert-subs", "srt",
                "--ignore-errors",  # a failed caption download must not kill the video download
                "--newline",
                url,
            ]
            self.log_message("⬇ Downloading video & captions...\n")
            self._run_ytdlp(dl_args)
            if not os.path.exists(video_out):
                self.log_message("❌ Video download failed (see log above).\n")
                return
            self.log_message("✔ Downloaded song_video.mp4\n")

            # 3. Captions -> lyrics.txt + line_lyrics.txt
            srt_files = glob.glob(os.path.join(song_folder, "*.srt"))
            lyrics_txt_path = os.path.join(song_folder, "lyrics.txt")
            if srt_files:
                self.log_message(f"✔ Found subtitle file: {os.path.basename(srt_files[0])}\n")
                FilledLyricsHandler._convert_srt_to_line_lyrics(srt_files[0], os.path.join(song_folder, "line_lyrics.txt"))
                if not os.path.exists(lyrics_txt_path):
                    self._extract_plain_text_from_srt(srt_files[0], lyrics_txt_path)
            else:
                self.log_message("⚠ No YouTube captions found.\n")

            if download_only:
                self.log_message("🎉 Download finished.\n")
                self._refresh_ui(song_folder)
                return

            if not srt_files and not use_whisperx and not os.path.exists(lyrics_txt_path):
                chosen_file = self._prompt_for_lyrics_file(clean_title)
                if not chosen_file:
                    self.log_message("❌ Cancelled: WhisperX is off and no lyrics file was provided.\n")
                    return
                if chosen_file.lower().endswith(".srt"):
                    FilledLyricsHandler._convert_srt_to_line_lyrics(chosen_file, os.path.join(song_folder, "line_lyrics.txt"))
                    self._extract_plain_text_from_srt(chosen_file, lyrics_txt_path)
                else:
                    shutil.copyfile(chosen_file, lyrics_txt_path)
                self.log_message(f"✔ Loaded user lyrics: {os.path.basename(chosen_file)}\n")

            # 4. Separation -> timing -> applet_lyrics.txt
            self.after(0, lambda: self._run_automated_scripts(song_folder, use_whisperx, auto_render))
            return  # button is reset when the chain finishes

        except Exception as e:
            self.log_message(f"❌ Pipeline Error: {e}\n")
        self._reset_yt_button()

    def _prompt_for_lyrics_file(self, song_title):
        """Synchronously asks the user on the UI thread to select a lyrics file."""
        result_holder = {"path": None}
        event = threading.Event()

        def ask():
            messagebox.showinfo(
                "Lyrics Required",
                f"No captions were found on YouTube for:\n'{song_title}'\n\n"
                "Since WhisperX is disabled, please select a downloaded lyrics file (.txt or .srt)."
            )
            path = filedialog.askopenfilename(
                title=f"Select Lyrics for {song_title}",
                filetypes=[("Lyrics / Subtitles", "*.txt *.srt"), ("All Files", "*.*")]
            )
            result_holder["path"] = path if path else None
            event.set()

        self.after(0, ask)
        event.wait()
        return result_holder["path"]

    def _extract_plain_text_from_srt(self, srt_path, txt_out_path):
        """Strips timestamps from an SRT file to produce a clean lyrics.txt for alignment."""
        with open(srt_path, "r", encoding="utf-8") as f:
            lines = f.readlines()

        clean_lines = []
        for line in lines:
            s = line.strip()
            if not s or s.isdigit() or "-->" in s:
                continue
            s = re.sub(r"<[^>]+>", "", s)
            s = re.sub(r"^[-\s♪]+|[♪\s]+$", "", s).strip()
            if s and (not clean_lines or clean_lines[-1] != s):
                clean_lines.append(s)

        with open(txt_out_path, "w", encoding="utf-8") as f:
            f.write("\n".join(clean_lines) + "\n")

    def _build_applet_lyrics(self, song_folder):
        """Pick the best timing source available and write applet_lyrics.txt."""
        candidates = ["aligned_lyrics.txt", "timestamped_lyrics.txt", "vocals.json", "line_lyrics.txt", "lyrics.txt"]
        target = os.path.join(song_folder, "applet_lyrics.txt")
        for name in candidates:
            src = os.path.join(song_folder, name)
            if os.path.exists(src):
                if FilledLyricsHandler.convert_to_applet_lyrics(src, target):
                    self.log_message(f"✔ applet_lyrics.txt built from {name}\n")
                    return True
        self.log_message("⚠ No lyrics source found to build applet_lyrics.txt\n")
        return False

    def _run_automated_scripts(self, song_folder, use_whisperx, auto_render):
        has_lines = os.path.exists(os.path.join(song_folder, "line_lyrics.txt"))
        has_lyrics = os.path.exists(os.path.join(song_folder, "lyrics.txt"))

        steps = [("separator.py", [song_folder])]
        if use_whisperx:
            if has_lines:
                # Captions give line timing; WhisperX fills in word timing inside each line
                steps.append(("align_line_lyrics.py", [song_folder]))
            else:
                steps.append(("transcribe_lyrics.py", [song_folder]))
                if has_lyrics:
                    steps.append(("generate_timestamped_lyrics.py",
                                  ["--mode", "align_json", "--folder", song_folder]))
        else:
            self.log_message("⏭ Skipping WhisperX (using captions / provided lyrics)...\n")

        def on_done(ok):
            self._build_applet_lyrics(song_folder)
            self.log_message("\n🎉 Quick YouTube Build Complete!\n" if ok else "\n⚠ Build finished with errors.\n")
            self._reset_yt_button()

            def after_ui():
                app = self.winfo_toplevel()
                if hasattr(app, "set_song_folder"):
                    app.set_song_folder(song_folder)
                else:
                    self.set_folder(song_folder)
                if auto_render and ok:
                    self.make_karaoke_video()
            self.after(0, after_ui)

        self.run_chain(steps, on_done=on_done)

    def _reset_yt_button(self):
        def do():
            self.btn_yt_go.configure(state="normal", text="🚀 Download & Auto-Build")
            self.btn_yt_dl.configure(state="normal")
        self.after(0, do)

    # ==========================================================
    # --- CURRENT FOLDER ACTIONS ---
    # ==========================================================
    def handle_cut_from_start(self):
        if not self._require_folder():
            return

        try:
            cut_sec = float(self.ent_cut_seconds.get().strip())
            if cut_sec <= 0:
                messagebox.showwarning("Warning", "Please enter a cut duration greater than 0 seconds.")
                return
        except ValueError:
            messagebox.showerror("Error", "Please enter a valid numeric value for seconds (e.g. 20.0).")
            return

        self.log_message(f"\n--- Cutting {cut_sec}s from start of: {self.current_folder} ---\n")
        ffmpeg = km_config.FFMPEG

        input_video = os.path.join(self.current_folder, "song_video.mp4")
        output_video = os.path.join(self.current_folder, "song_video_cut.mp4")
        if os.path.exists(input_video):
            subprocess.run([ffmpeg, "-y", "-ss", str(cut_sec), "-i", input_video, "-c", "copy", output_video],
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            self.log_message("✔ Created song_video_cut.mp4\n")

        input_audio = os.path.join(self.current_folder, "accompaniment.wav")
        output_audio = os.path.join(self.current_folder, "accompaniment_cut.wav")
        if os.path.exists(input_audio):
            subprocess.run([ffmpeg, "-y", "-ss", str(cut_sec), "-i", input_audio, output_audio],
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            self.log_message("✔ Created accompaniment_cut.wav\n")

        success, msg = FilledLyricsHandler.cut_lyrics_start(self.current_folder, cut_sec)
        self.log_message(f"✔ {msg}\n\n")

        editor = getattr(self.winfo_toplevel(), "right_panel", None)
        if editor:
            if hasattr(editor, "refresh_notepad"):
                editor.refresh_notepad()
            elif hasattr(editor, "set_folder"):
                editor.set_folder(self.current_folder)

        if success:
            messagebox.showinfo("Success", f"Trimmed {cut_sec}s from start!\n\nAll lyric timestamps reduced by {cut_sec}s.\nNotepad reloaded.")

    def make_lyric_check_video(self):
        if not self._require_folder():
            return
        self.log_message(f"\n--- Building lyric check video for: {self.current_folder} ---\n")
        self.run_pipeline_step("make_karaoke_videos.py", args=[self.current_folder])

    def make_karaoke_video(self):
        if not self._require_folder():
            return
        self.log_message(f"\n--- Building Karaoke Video for: {self.current_folder} ---\n")
        self.run_pipeline_step("finalize_karaoke.py", args=[self.current_folder])
