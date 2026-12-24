import os
import shutil
import subprocess
from tkinter import messagebox
import customtkinter as ctk
from script_runner import ScriptRunner, SCRIPTS_DIR
from filled_lyrics_handler import FilledLyricsHandler
from ui_components import ToolTip

import km_config

INPUT_ROOT = km_config.SONGS_INPUT

# Label -> --method of time_lyrics.py. The percentages are measured, see that file.
TIMING_METHODS = {
    "Best: all combined": "best",
    "SRT + interpolation": "srt",
    "SRT + WhisperX": "srt+whisperx",
    "WhisperX + interpolation": "whisperx+interp",
    "WhisperX only": "whisperx",
}

# Imported by other scripts, or need arguments the "Other scripts" list can't give
HELPER_SCRIPTS = ("km_config.py", "video_layout.py", "singers.py", "lyric_style.py", "lyric_sources.py", "lyric_aligner.py",
                  "whisperx_timing.py", "time_lyrics.py", "get_song.py", "find_singers.py")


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
        ctk.CTkLabel(body, text="⚡ Quick Karaoke:", font=("Arial", 12, "bold")).pack(
            padx=6, pady=(6, 3), anchor="w")

        self.ent_yt_url = ctk.CTkEntry(body, placeholder_text="Artist - Song, or YouTube link")
        self.ent_yt_url.pack(padx=6, pady=3, fill="x")

        self.yt_opts_frame = ctk.CTkFrame(body, fg_color="transparent")
        self.yt_opts_frame.pack(fill="x", padx=6, pady=2)

        self.cbo_method = ctk.CTkComboBox(body, values=list(TIMING_METHODS), state="readonly", font=("Arial", 11))
        self.cbo_method.set(next(iter(TIMING_METHODS)))
        self.cbo_method.pack(padx=6, pady=3, fill="x")
        ToolTip(self.cbo_method, "How words are timed. Words within 0.3 s of a human, on 10 test songs:\n"
                                 "Best 93%, SRT + WhisperX 69%, WhisperX + interpolation 63%,\n"
                                 "SRT + interpolation 49% (instant).\n"
                                 "WhisperX only writes its own words: for songs without lyrics.")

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
        ToolTip(self.btn_yt_dl, "Only download the video and lyrics, with quick interpolated timing")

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

        self.btn_auto_time = ctk.CTkButton(body, text="⏱ Auto-time lyrics (this song)", fg_color="#27ae60",
                                           hover_color="#2ecc71", font=("Arial", 12, "bold"),
                                           command=self.auto_time_lyrics)
        self.btn_auto_time.pack(padx=6, pady=3, fill="x")
        ToolTip(self.btn_auto_time, "Re-times every word with the method chosen above.\n"
                                    "Uses the words now in the notepad file. The old version is kept as a backup.")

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
                         if f.endswith(".py") and f not in HELPER_SCRIPTS)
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

    def _show_new_timing(self, folder):
        """Loads freshly timed lyrics, without throwing away what the user is doing."""
        def do():
            if self.current_folder != folder:
                return      # another song was opened meanwhile
            app = self.winfo_toplevel()
            editor = app.right_panel
            lyrics = os.path.join(folder, "applet_lyrics.txt")
            if editor.has_unsaved_notepad():
                if os.path.exists(lyrics):
                    shutil.copy2(lyrics, os.path.join(folder, "aligned_lyrics.txt"))
                self._append_log("✋ You have unsaved notepad edits, so the new timing was not loaded.\n"
                                 "   It is in aligned_lyrics.txt (Lyrics Sources tab).\n")
            elif editor.player.is_playing():
                editor.on_applet_lyrics_reloaded(lyrics)
                editor._export_and_attach_subtitles()
                app.lyrics_panel.refresh_sources()
            else:
                app.set_song_folder(folder)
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
    def update_ytdlp(self):
        self.btn_yt_update.configure(state="disabled", text="⏳ Updating yt-dlp...")
        cmd = [self.runner.python_exe, "-m", "pip", "install", "-U", "--pre", "yt-dlp[default,curl-cffi]"]

        def done(ok):
            self.after(0, lambda: self.btn_yt_update.configure(state="normal", text="⟳ Update yt-dlp"))
        self.runner.run_command_async(cmd, label="yt-dlp update", log_callback=self.log_message,
                                      completion_callback=done)

    # ==========================================================
    # --- SONG NAME / LINK -> TIMED LYRICS (get_song.py) ---
    # ==========================================================
    def start_youtube_pipeline(self, download_only=False):
        query = self.ent_yt_url.get().strip()
        if not query:
            messagebox.showwarning("Nothing to find", "Enter 'Artist - Song' or a YouTube link first.")
            return

        args = [query, "--method", TIMING_METHODS[self.cbo_method.get()]]
        browser = self.cbo_browser.get().strip().lower()
        if browser and browser != "none":
            args += ["--cookies-from", browser]
        if download_only:
            args.append("--download-only")
        elif self.var_auto_finalize.get():
            args.append("--render")

        song = {"folder": None}

        def on_line(line):
            # get_song.py prints this as soon as the first draft can be edited
            if line.startswith("SONG_FOLDER="):
                song["folder"] = line.split("=", 1)[1].strip()
                self._refresh_ui(song["folder"])
            else:
                self.log_message(line)

        def on_done(ok):
            self._reset_yt_button()
            if song["folder"] and not download_only:
                self._show_new_timing(song["folder"])

        self.btn_yt_go.configure(state="disabled", text="⏳ Working...")
        self.btn_yt_dl.configure(state="disabled")
        self.runner.run_script_async("get_song.py", args=args, log_callback=on_line, completion_callback=on_done)

    def find_singers(self, from_clipboard=False):
        if not self._require_folder():
            return
        folder = self.current_folder
        editor = self.winfo_toplevel().right_panel
        if editor.has_unsaved_notepad():
            editor.save_notepad_lyrics()

        def on_done(ok):
            if ok:
                self._show_new_timing(folder)

        self.run_pipeline_step("find_singers.py", args=[folder] + (["--clipboard"] if from_clipboard else []),
                               completion_callback=on_done)

    def auto_time_lyrics(self):
        if not self._require_folder():
            return
        folder = self.current_folder
        editor = self.winfo_toplevel().right_panel
        if editor.has_unsaved_notepad():
            editor.save_notepad_lyrics()    # time the words that are on screen
        self.btn_auto_time.configure(state="disabled", text="⏳ Timing...")

        def on_done(ok):
            self.after(0, lambda: self.btn_auto_time.configure(state="normal", text="⏱ Auto-time lyrics (this song)"))
            if ok:
                self._show_new_timing(folder)

        self.run_pipeline_step("time_lyrics.py", args=[folder, "--method", TIMING_METHODS[self.cbo_method.get()]],
                               completion_callback=on_done)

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
