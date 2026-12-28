import os
import shutil
import subprocess
import tempfile
import time
from tkinter import messagebox
import customtkinter as ctk
from script_runner import ScriptRunner, SCRIPTS_DIR
from filled_lyrics_handler import FilledLyricsHandler
from ui_components import ToolTip

import km_config
import lyric_style
import run_pipeline
import video_quality

INPUT_ROOT = km_config.SONGS_INPUT

# Label -> --method of time_lyrics.py. The percentages are measured, see that file.
TIMING_METHODS = {
    "Best: all combined": "best",
    "SRT + interpolation": "srt",
    "SRT + WhisperX": "srt+whisperx",
    "WhisperX + interpolation": "whisperx+interp",
    "WhisperX only": "whisperx",
}
TIMING_METHODS = {k: v for k, v in TIMING_METHODS.items() if v in run_pipeline.time_lyrics.AVAILABLE}

# Imported by other scripts, or need arguments the "Other scripts" list can't give
HELPER_SCRIPTS = ("km_config.py", "video_layout.py", "singers.py", "lyric_style.py", "lyric_sources.py", "lyric_aligner.py",
                  "whisperx_timing.py", "time_lyrics.py", "get_song.py", "find_singers.py", "cut_start.py", "run_pipeline.py",
                  "video_quality.py")

# Which pipeline steps are ticked. Only on this computer (git-ignored).
SETTINGS_PATH = km_config.SETTINGS_FILE
STEP_TIPS = {
    "separate": "song_video.mp4 -> vocals.wav + accompaniment.wav",
    "lyrics": "Looks online for lyrics, only if this folder has none.",
    "time": "Gives every word a start and end, with the timing method chosen above.\n"
            "Keeps your words and singers. The old version is kept as a backup.",
    "singers": "Looks for a lyrics video that names the singers, and tags the lines.\n"
               "Skipped if you already tagged singers.",
    "check": "Video with lyrics and the original sound, for checking the timing.",
    "karaoke": "karaoke_video.mp4: video with lyrics and only the music.",
}
STEP_MARKS = {"done": ("✔", "#2ecc71"), "running": ("⏳", "#f1c40f"), "nothing": ("–", "#aaaaaa"),
              "failed": ("✖", "#e74c3c"), "": ("", "#aaaaaa")}
CONSOLE_SMALL, CONSOLE_BIG = 26, 170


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
        quick = ctk.CTkFrame(body, fg_color="transparent", border_width=1, border_color="#666", corner_radius=8)
        quick.pack(fill="x", padx=2, pady=(2, 8))
        ctk.CTkLabel(quick, text="⚡ Quick Karaoke:", font=("Arial", 12, "bold")).pack(
            padx=8, pady=(6, 3), anchor="w")

        self.ent_yt_url = ctk.CTkEntry(quick, placeholder_text="Artist - Song, or YouTube link")
        self.ent_yt_url.pack(padx=8, pady=3, fill="x")

        self.yt_opts_frame = ctk.CTkFrame(quick, fg_color="transparent")
        self.yt_opts_frame.pack(fill="x", padx=8, pady=2)

        self.cbo_method = ctk.CTkComboBox(quick, values=list(TIMING_METHODS), state="readonly", font=("Arial", 11))
        self.cbo_method.set(next(iter(TIMING_METHODS)))
        self.cbo_method.pack(padx=8, pady=3, fill="x")
        ToolTip(self.cbo_method, "How words are timed. Words within 0.3 s of a human, on 10 test songs:\n"
                                 "Best 93%, SRT + WhisperX 69%, WhisperX + interpolation 63%,\n"
                                 "SRT + interpolation 49% (instant).\n"
                                 "WhisperX only writes its own words: for songs without lyrics."
                                 if km_config.HAS_ALIGNER else
                                 "Spreads the words evenly over each line. This is the light install:\n"
                                 "for more exact timing, run install.bat again and choose Full.\n"
                                 "Songs timed on another PC keep their timing.")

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

        yt_btns = ctk.CTkFrame(quick, fg_color="transparent")
        yt_btns.pack(fill="x", padx=8, pady=(3, 8))
        self.btn_yt_go = ctk.CTkButton(yt_btns, text="🚀 Download & Auto-Build", fg_color="#8e44ad",
                                       hover_color="#9b59b6", text_color="white", font=("Arial", 12, "bold"),
                                       command=lambda: self.start_youtube_pipeline(download_only=False))
        self.btn_yt_go.pack(side="left", fill="x", expand=True, padx=(0, 3))
        self.btn_yt_dl = ctk.CTkButton(yt_btns, text="⬇ Only", width=60, fg_color="#6c3483",
                                       command=lambda: self.start_youtube_pipeline(download_only=True))
        self.btn_yt_dl.pack(side="left")
        ToolTip(self.btn_yt_dl, "Only download the video and lyrics, with quick interpolated timing")

        # ==========================================
        # --- Pipeline steps ---
        # ==========================================
        hdr = ctk.CTkFrame(body, fg_color="transparent")
        hdr.pack(fill="x", padx=6, pady=(5, 3))
        ctk.CTkLabel(hdr, text="Pipeline:", font=("Arial", 12, "bold")).pack(side="left")
        self.seg_target = ctk.CTkSegmentedButton(hdr, values=["This song", "All songs"], width=150)
        self.seg_target.set("This song")
        self.seg_target.pack(side="right")

        saved = lyric_style.read_json(SETTINGS_PATH)
        ticked = saved.get("steps", run_pipeline.DEFAULT_STEPS)
        self.step_vars, self.step_btns, self.step_marks = {}, {}, {}
        self.last_state = {}    # (folder, step) -> how it went
        for n, (step, name) in enumerate(run_pipeline.STEPS.items(), 1):
            row = ctk.CTkFrame(body, fg_color="transparent")
            row.pack(fill="x", padx=6, pady=2)
            var = ctk.BooleanVar(value=step in ticked)
            box = ctk.CTkCheckBox(row, text="", variable=var, width=26, command=self._save_steps)
            box.pack(side="left")
            ToolTip(box, "Ticked steps are run by the button below")
            mark = ctk.CTkLabel(row, text="", width=20, font=("Arial", 13, "bold"))
            mark.pack(side="right", padx=(4, 0))
            btn = ctk.CTkButton(row, text=f"{n}. {name}", anchor="w", height=26,
                                command=lambda s=step: self.run_steps([s], redo=True))
            btn.pack(side="left", fill="x", expand=True)
            ToolTip(btn, STEP_TIPS[step] + "\nClick to run only this step now, even if it is done.")
            self.step_vars[step], self.step_btns[step], self.step_marks[step] = var, btn, mark

        self.var_skip_done = ctk.BooleanVar(value=saved.get("skip_done", True))
        self.chk_skip_done = ctk.CTkCheckBox(body, text="Skip finished steps (✔)", variable=self.var_skip_done,
                                             font=("Arial", 11), command=self._save_steps)
        self.chk_skip_done.pack(padx=6, pady=(4, 3), anchor="w")
        ToolTip(self.chk_skip_done, "Untick to do every ticked step again")

        run_row = ctk.CTkFrame(body, fg_color="transparent")
        run_row.pack(fill="x", padx=6, pady=3)
        self.btn_run_steps = ctk.CTkButton(run_row, text="▶ Run ticked steps", fg_color="#27ae60",
                                           hover_color="#2ecc71", font=("Arial", 12, "bold"), command=self.run_ticked)
        self.btn_run_steps.pack(side="left", fill="x", expand=True, padx=(0, 3))
        self.btn_stop_steps = ctk.CTkButton(run_row, text="⏹ Stop", width=60, fg_color="#555", state="disabled",
                                            command=self.stop_steps)
        self.btn_stop_steps.pack(side="left")
        ToolTip(self.btn_stop_steps, "Stops after the step that is running now")
        self.cbo_method.configure(command=lambda _: self.refresh_marks())

        quality_row = ctk.CTkFrame(body, fg_color="transparent")
        quality_row.pack(fill="x", padx=6, pady=3)
        ctk.CTkLabel(quality_row, text="Video:", font=("Arial", 11)).pack(side="left", padx=(0, 5))
        self.quality_names = {q[0]: key for key, q in video_quality.QUALITIES.items()}
        self.cbo_quality = ctk.CTkComboBox(quality_row, values=list(self.quality_names), state="readonly",
                                           font=("Arial", 11), command=lambda _: self._save_steps())
        self.cbo_quality.set(video_quality.QUALITIES[video_quality.current()][0])
        self.cbo_quality.pack(side="left", fill="x", expand=True)
        ToolTip(self.cbo_quality, "How new videos are made. Fast looks nearly the same as Best.\n"
                                  "Weak PC makes a smaller picture. The preview above the lyrics needs no video.")

        # The separate WhisperX steps from before "Time every word" did it all
        self.btn_manual = ctk.CTkButton(body, text="▸ Older steps, by hand", anchor="w", height=22, fg_color="transparent",
                                        hover_color="#444", font=("Arial", 11), command=self._toggle_manual)
        self.btn_manual.pack(padx=6, pady=(4, 0), fill="x")
        self.manual_frame = ctk.CTkFrame(body, fg_color="transparent")
        self._step_btn(self.manual_frame, "Fetch Lyrics (Genius)", "lyric_fetcher.py",
                       "Folder must be named 'Artist - Title'. Writes lyrics.txt. Needs GENIUS_API_TOKEN in secrets.env")
        if km_config.HAS_WHISPERX:
            self._step_btn(self.manual_frame, "Transcribe (WhisperX)", "transcribe_lyrics.py",
                           "vocals.wav (+ lyrics.txt if present) -> vocals.json with word timings")
            self._step_btn(self.manual_frame, "Align lyrics.txt to WhisperX", "generate_timestamped_lyrics.py",
                           "vocals.json + lyrics.txt -> timestamped_lyrics.txt", folder_flag="--folder",
                           extra_args=["--mode", "align_json"])
            self._step_btn(self.manual_frame, "Align Line Lyrics (SRT lines)", "align_line_lyrics.py",
                           "line_lyrics.txt + vocals.wav -> aligned_lyrics.txt (word timing inside each SRT line)")

        # ==========================================
        # --- One-time fixes ---
        # ==========================================
        ctk.CTkLabel(body, text="One-time fixes:", font=("Arial", 12, "bold")).pack(
            padx=6, pady=(12, 3), anchor="w")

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
        ToolTip(self.btn_cut_start, "Removes this many seconds from the start of the video, music and lyrics.\n"
                                    "Can be repeated. The original video and music are kept.")

        batch = ctk.CTkFrame(body, fg_color="transparent")
        batch.pack(fill="x", padx=6, pady=3)
        b1 = ctk.CTkButton(batch, text="Clean file names", fg_color="#555", font=("Arial", 11),
                           command=lambda: self.run_pipeline_step("preprocess_filenames.py"))
        b1.pack(side="left", fill="x", expand=True, padx=(0, 3))
        ToolTip(b1, "Strips '(Official Video)' etc. from loose files in Songs\\input")
        b2 = ctk.CTkButton(batch, text="Make folders", fg_color="#555", font=("Arial", 11),
                           command=lambda: self.run_pipeline_step("organize_songs.py"))
        b2.pack(side="left", fill="x", expand=True)
        ToolTip(b2, "Loose videos in Songs\\input -> Songs\\input\\<name>\\song_video.mp4")

        self.btn_yt_update = ctk.CTkButton(body, text="⟳ Update yt-dlp", fg_color="#444",
                                           font=("Arial", 11), command=self.update_ytdlp)
        self.btn_yt_update.pack(padx=6, pady=3, fill="x")
        ToolTip(self.btn_yt_update, "YouTube breaks yt-dlp often. Click this when downloads start failing.")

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
        self.console_grip = ctk.CTkFrame(self, height=7, fg_color="#555", corner_radius=3, cursor="sb_v_double_arrow")
        self.console_grip.pack(padx=6, pady=(4, 0), fill="x")
        ToolTip(self.console_grip, "Drag up or down to resize the console")
        self.btn_console = ctk.CTkButton(self, text="▸ Console Output", anchor="w", height=20, fg_color="transparent",
                                         hover_color="#444", font=("Arial", 11), command=self._toggle_console)
        self.btn_console.pack(padx=6, pady=(1, 0), fill="x")
        ToolTip(self.btn_console, "Click to make it small or big. Drag the bar above for any other size.")
        self.txt_log = ctk.CTkTextbox(self, height=CONSOLE_SMALL, font=("Consolas", 10))
        self.txt_log.pack(padx=6, pady=(0, 6), fill="x")
        self.console_height = CONSOLE_SMALL
        self.console_big = saved.get("console_height", CONSOLE_BIG)     # the size it opens to
        self.console_touched = False    # once you choose a size, it stays that way
        self.console_grip.bind("<Button-1>", self._grip_start)
        self.console_grip.bind("<B1-Motion>", self._grip_move)
        self.console_grip.bind("<ButtonRelease-1>", lambda e: self._save_steps())

    # ------------------------------------------------------------------ helpers
    def _step_btn(self, parent, text, script, tip, folder_flag=None, extra_args=None):
        btn = ctk.CTkButton(parent, text=text, anchor="w",
                            command=lambda: self.run_target_step(script, folder_flag, extra_args))
        btn.pack(padx=6, pady=3, fill="x")
        ToolTip(btn, f"{script}\n{tip}")
        return btn

    def set_folder(self, folder_path):
        self.current_folder = folder_path
        self.refresh_marks()

    def log_message(self, text):
        self.after(0, lambda: self._append_log(text))

    def _append_log(self, text):
        self.txt_log.insert("end", text)
        if not self.console_touched and self.console_height < self.console_big:
            self._set_console(self.console_big)
        self.txt_log.see("end")

    def _set_console(self, height):
        # leaves room for the buttons above it
        room = self.winfo_height() / self.txt_log._get_widget_scaling() - 260
        self.console_height = int(max(CONSOLE_SMALL, min(height, max(room, CONSOLE_BIG))))
        self.txt_log.configure(height=self.console_height)
        self.btn_console.configure(text=("▾" if self.console_height > CONSOLE_SMALL else "▸") + " Console Output")
        self.after(50, lambda: self.txt_log.see("end-1l linestart"))

    def _toggle_console(self):
        self.console_touched = True
        self._set_console(CONSOLE_SMALL if self.console_height > CONSOLE_SMALL else self.console_big)

    def _grip_start(self, event):
        self._grip = event.y_root, self.console_height

    def _grip_move(self, event):
        self.console_touched = True
        y, height = self._grip
        self._set_console(height + (y - event.y_root) / self.txt_log._get_widget_scaling())
        if self.console_height > CONSOLE_SMALL:
            self.console_big = self.console_height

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

    # ==========================================================
    # --- PIPELINE (run_pipeline.py) ---
    # ==========================================================
    def _toggle_manual(self):
        if self.manual_frame.winfo_manager():
            self.manual_frame.pack_forget()
            self.btn_manual.configure(text="▸ Older steps, by hand")
        else:
            self.manual_frame.pack(fill="x", after=self.btn_manual)
            self.btn_manual.configure(text="▾ Older steps, by hand")

    def _save_steps(self):
        lyric_style.write_json(SETTINGS_PATH, {"steps": [s for s, v in self.step_vars.items() if v.get()],
                                               "skip_done": self.var_skip_done.get(),
                                               "console_height": self.console_big,
                                               "quality": self.quality_names[self.cbo_quality.get()]})

    def _mark(self, step, state):
        self.last_state[self.current_folder, step] = state
        text, color = STEP_MARKS[state]
        self.step_marks[step].configure(text=text, text_color=color)

    def refresh_marks(self):
        """Shows which steps the open song already has"""
        method = TIMING_METHODS[self.cbo_method.get()]
        for step in self.step_vars:
            done = bool(self.current_folder) and run_pipeline.is_done(self.current_folder, step, method)
            last = self.last_state.get((self.current_folder, step))
            self._mark(step, "done" if done else last if last in ("failed", "nothing") else "")

    def run_ticked(self):
        steps = [s for s, v in self.step_vars.items() if v.get()]
        if not steps:
            messagebox.showwarning("Pipeline", "Tick at least one step first.")
            return
        self.run_steps(steps, redo=not self.var_skip_done.get())

    def run_steps(self, steps, redo):
        """Runs these steps on the open song, or on all of Songs\\input"""
        everything = self.seg_target.get() == "All songs"
        if not everything and not self._require_folder():
            return
        if everything:
            count = len(run_pipeline.all_songs())
            names = "\n".join("• " + run_pipeline.STEPS[s] for s in steps)
            if not messagebox.askyesno("All songs", f"Run this on every song ({count})?\n\n{names}\n\n" + (
                    "Finished steps are done again." if redo else "Finished steps are skipped.") + (
                    "\nTimes you changed by hand may be replaced; a backup is kept." if "time" in steps else "")):
                return
        folder = self.current_folder
        editor = self.winfo_toplevel().right_panel
        if folder and editor.has_unsaved_notepad():
            editor.save_notepad_lyrics()    # use the words that are on screen
        if {"karaoke": "karaoke", "lyric": "check"}.get(editor.active_media_type) in steps:
            editor.release_media()          # Windows can't replace a video that is open

        self._stop_file = os.path.join(tempfile.gettempdir(), f"karaoke_stop_{os.getpid()}_{time.time_ns()}")
        args = (["--all"] if everything else [folder]) + [
            "--steps", ",".join(steps), "--method", TIMING_METHODS[self.cbo_method.get()], "--stop-file", self._stop_file]
        if redo:
            args.append("--redo")

        def on_line(line):
            if line.startswith("@STEP "):
                _, step, state = line.split()
                if everything:      # other songs: only show it
                    text, color = STEP_MARKS[state]
                    self.after(0, lambda: self.step_marks[step].configure(text=text, text_color=color))
                else:
                    self.after(0, lambda: self.current_folder == folder and self._mark(step, state))
            elif line.startswith("@SONG "):
                _, i, n = line.split()
                self.after(0, lambda: self._next_song(i, n))
            else:
                self.log_message(line)

        def on_done(ok):
            self.after(0, lambda: self._steps_finished(folder, everything))

        for b in (self.btn_run_steps, *self.step_btns.values()):
            b.configure(state="disabled")
        self.btn_run_steps.configure(text="⏳ Working...")
        self.btn_stop_steps.configure(state="normal", text="⏹ Stop")
        self.runner.run_script_async("run_pipeline.py", args=args, log_callback=on_line, completion_callback=on_done)

    def _next_song(self, i, n):
        if n != "1":
            self.btn_run_steps.configure(text=f"⏳ Song {i} of {n}")
            for mark in self.step_marks.values():
                mark.configure(text="")

    def stop_steps(self):
        open(self._stop_file, "w").close()
        self.btn_stop_steps.configure(state="disabled", text="Stopping")

    def _steps_finished(self, folder, everything):
        if os.path.exists(self._stop_file):
            os.remove(self._stop_file)
        for b in (self.btn_run_steps, *self.step_btns.values()):
            b.configure(state="normal")
        self.btn_run_steps.configure(text="▶ Run ticked steps")
        self.btn_stop_steps.configure(state="disabled", text="⏹ Stop")
        if everything:
            self.refresh_marks()
        if folder:
            self._show_new_timing(folder)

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

        folder = self.current_folder
        editor = self.winfo_toplevel().right_panel
        if editor.has_unsaved_notepad():
            editor.save_notepad_lyrics()
        editor.release_media()      # Windows can't replace a video that is open
        self.btn_cut_start.configure(state="disabled", text="⏳ Cutting...")

        def on_done(ok):
            def do():
                self.btn_cut_start.configure(state="normal", text="✂ Cut From Start")
                if ok:      # so that a second click doesn't cut again by accident
                    self.ent_cut_seconds.delete(0, "end")
                    self.ent_cut_seconds.insert(0, "0.0")
                if self.current_folder == folder:
                    self._refresh_ui(folder)
            self.after(0, do)

        self.run_pipeline_step("cut_start.py", args=[folder, cut_sec], completion_callback=on_done)
