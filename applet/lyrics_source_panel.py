import os
import sys
import glob
import threading
from tkinter import messagebox
import customtkinter as ctk
from ui_components import ToolTip
from filled_lyrics_handler import FilledLyricsHandler

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
SCRIPTS_DIR = os.path.abspath(os.path.join(CURRENT_DIR, "..", "scripts"))
if SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, SCRIPTS_DIR)

import run_pipeline  # noqa: E402


class LyricsSourcePanel(ctk.CTkFrame):
    BASE_SOURCES = [
        {"file": "lyrics.txt", "label": "lyrics.txt", "desc": "lyrics file downloaded from internet"},
        {"file": "line_lyrics.txt", "label": "line_lyrics.txt", "desc": "line-level timestamped lyrics"},
        {"file": "aligned_lyrics.txt", "label": "aligned_lyrics.txt", "desc": "word-level aligned lyrics generated via WhisperX"},
        {"file": "vocal_chunks.json", "label": "vocal_chunks.json", "desc": "enforced vocals based on lyrics"},
        {"file": "vocals.json", "label": "vocals.json", "desc": "WhisperX output from Transcribe (forced to lyrics.txt if it existed)"},
        {"file": "vocals2.json", "label": "vocals2.json", "desc": "unenforced understanding based purely on whisperX"},
        {"file": "subtitles.txt", "label": "subtitles.txt", "desc": "lyrics downloaded from youtube video"},
        {"file": "timestamped_lyrics.txt", "label": "timestamped_lyrics.txt", "desc": "combined/complex timestamper"}
    ]

    def __init__(self, parent, on_lyrics_updated_callback=None, on_settings_callback=None, on_singers_callback=None):
        super().__init__(parent)
        self.on_lyrics_updated = on_lyrics_updated_callback
        self.current_folder = ""
        self.selected_source_file = None
        self.source_buttons = {}

        self.lbl_title = ctk.CTkLabel(self, text="Lyrics Sources", font=("Arial", 16, "bold"))
        self.lbl_title.pack(padx=10, pady=(10, 5), anchor="w")

        self.sources_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.sources_frame.pack(fill="x", padx=10, pady=5)

        self._render_base_buttons()

        # --- Convert SRT -> line_lyrics.txt ---
        self.btn_srt_to_line = ctk.CTkButton(
            self,
            text="SRT to Line Lyrics",
            fg_color="#9b59b6",
            hover_color="#8e44ad",
            text_color="white",
            font=("Arial", 12, "bold"),
            command=self.handle_convert_srt_to_line
        )
        self.btn_srt_to_line.pack(padx=10, pady=(10, 2), fill="x")
        ToolTip(self.btn_srt_to_line, "Converts .srt subtitle file in folder to line_lyrics.txt")

        # --- Align Line Lyrics ---
        self.btn_align = ctk.CTkButton(
            self,
            text="Align Line Lyrics",
            fg_color="#3498db",
            hover_color="#2980b9",
            text_color="white",
            font=("Arial", 12, "bold"),
            command=self.handle_align_line_lyrics
        )
        self.btn_align.pack(padx=10, pady=(3, 5), fill="x")

        # --- Main Preview Generator: Create applet_lyrics.txt ---
        self.btn_action = ctk.CTkButton(
            self,
            text="Create main lyrics file",
            fg_color="#27ae60",
            hover_color="#2ecc71",
            text_color="black",
            font=("Arial", 12, "bold"),
            command=self.handle_create_or_overwrite
        )
        self.btn_action.pack(padx=10, pady=(5, 10), fill="x")

        # --- Who sings what ---
        self.singer_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.singer_frame.pack(padx=10, pady=(0, 5), fill="x")
        self.singer_frame.grid_columnconfigure((0, 1), weight=1, uniform="singers")
        self.btn_find_singers = ctk.CTkButton(
            self.singer_frame, text="👥 Find singers", width=10, font=("Arial", 12, "bold"),
            command=lambda: on_singers_callback(False)
        )
        self.btn_find_singers.grid(row=0, column=0, sticky="ew", padx=(0, 3))
        ToolTip(self.btn_find_singers, "Searches YouTube for lyrics that name the singers and tags the lines.\n"
                                       "Often only names them per verse; lines to check are listed in the log.")
        self.btn_paste_singers = ctk.CTkButton(
            self.singer_frame, text="📋 From Genius page", width=10, font=("Arial", 12, "bold"),
            command=lambda: on_singers_callback(True)
        )
        self.btn_paste_singers.grid(row=0, column=1, sticky="ew", padx=(3, 0))
        ToolTip(self.btn_paste_singers, "Most exact. Open the song on genius.com, press Ctrl+A and Ctrl+C,\n"
                                        "then click here. Genius shows who sings each line.")

        # --- How the lyrics look ---
        self.btn_settings = ctk.CTkButton(
            self, text="🎨 Lyrics settings", fg_color="#8e44ad", hover_color="#9b59b6", text_color="white",
            font=("Arial", 12, "bold"), command=on_settings_callback
        )
        self.btn_settings.pack(padx=10, pady=(0, 10), fill="x")
        ToolTip(self.btn_settings, "Font, size, colours, timing shift and how singers are shown.\n"
                                   "Opens in place of the notepad.")

    def _render_base_buttons(self):
        for src in self.BASE_SOURCES:
            filename = src["file"]
            btn = ctk.CTkButton(
                self.sources_frame,
                text=src["label"],
                anchor="w",
                fg_color="#a29bfe",
                text_color="black",
                command=lambda f=filename: self.select_source(f)
            )
            btn.pack(fill="x", pady=3)
            ToolTip(btn, src["desc"])
            self.source_buttons[filename] = btn

    def set_folder(self, folder_path):
        self.current_folder = folder_path
        self.refresh_sources()

    def refresh_sources(self):
        if not self.current_folder:
            return

        srt_files = glob.glob(os.path.join(self.current_folder, "*.srt"))
        srt_filename = os.path.basename(srt_files[0]) if srt_files else None

        for filename in list(self.source_buttons.keys()):
            if filename.endswith(".srt") and filename != srt_filename:
                self.source_buttons[filename].destroy()
                del self.source_buttons[filename]

        if srt_filename and srt_filename not in self.source_buttons:
            btn = ctk.CTkButton(
                self.sources_frame,
                text=f"SRT Lyrics ({srt_filename})",
                anchor="w",
                fg_color="#2ecc71",
                text_color="black",
                command=lambda f=srt_filename: self.select_source(f)
            )
            btn.pack(fill="x", pady=3)
            ToolTip(btn, f"SRT subtitle file: {srt_filename}")
            self.source_buttons[srt_filename] = btn

        for filename, btn in self.source_buttons.items():
            full_path = os.path.join(self.current_folder, filename)
            if os.path.exists(full_path):
                btn.configure(fg_color="#2ecc71", hover_color="#27ae60", text_color="black", state="normal")
            else:
                btn.configure(fg_color="#e74c3c", hover_color="#c0392b", text_color="black", state="disabled")

        applet_lyrics = os.path.join(self.current_folder, "applet_lyrics.txt")
        if os.path.exists(applet_lyrics):
            self.btn_action.configure(
                text="Overwrite main lyrics file",
                fg_color="#e67e22",
                hover_color="#d35400",
                text_color="black"
            )
        else:
            self.btn_action.configure(
                text="Create main lyrics file",
                fg_color="#27ae60",
                hover_color="#2ecc71",
                text_color="black"
            )

    def select_source(self, filename):
        self.selected_source_file = filename
        for name, btn in self.source_buttons.items():
            if name == filename:
                btn.configure(border_width=2, border_color="white")
            else:
                btn.configure(border_width=0)

    def handle_convert_srt_to_line(self):
        """Converts SRT subtitle file directly into line_lyrics.txt."""
        if not self.current_folder:
            messagebox.showwarning("Warning", "Please select a song folder first!")
            return

        srt_files = glob.glob(os.path.join(self.current_folder, "*.srt"))
        if not srt_files:
            messagebox.showerror("Error", "No .srt file found in the current song folder!")
            return

        srt_path = srt_files[0]
        target_path = os.path.join(self.current_folder, "line_lyrics.txt")

        if os.path.exists(target_path):
            confirm = messagebox.askyesno(
                "Overwrite Confirmation",
                "line_lyrics.txt already exists.\n\nDo you want to overwrite it with the SRT data?",
                icon="warning"
            )
            if not confirm:
                return

        success = FilledLyricsHandler._convert_srt_to_line_lyrics(srt_path, target_path)
        if success:
            messagebox.showinfo("Success", f"Created line_lyrics.txt from {os.path.basename(srt_path)}!")
            self.refresh_sources()
        else:
            messagebox.showerror("Error", "Failed to convert SRT file to line_lyrics.txt.")

    def handle_align_line_lyrics(self):
        """Executes process_single_folder from align_line_lyrics.py in a background thread."""
        if not self.current_folder:
            messagebox.showwarning("Warning", "Please select a song folder first!")
            return

        line_lyrics = os.path.join(self.current_folder, "line_lyrics.txt")
        vocals = os.path.join(self.current_folder, "vocals.wav")

        if not os.path.exists(line_lyrics):
            messagebox.showerror("Error", "Missing 'line_lyrics.txt'! Create it first from an SRT or text source.")
            return

        if not os.path.exists(vocals):
            messagebox.showerror("Error", "Missing 'vocals.wav' in the current song folder!")
            return

        self.btn_align.configure(state="disabled", text="Aligning...")

        def _run_alignment():
            try:
                import align_line_lyrics
                if hasattr(align_line_lyrics, "process_single_folder"):
                    success = align_line_lyrics.process_single_folder(self.current_folder)
                elif hasattr(align_line_lyrics, "main"):
                    success = align_line_lyrics.main(self.current_folder)
                else:
                    success = False

                def _on_complete():
                    self.btn_align.configure(state="normal", text="Align Line Lyrics")
                    if success:
                        messagebox.showinfo("Success", "aligned_lyrics.txt created successfully!")
                        self.refresh_sources()
                    else:
                        messagebox.showerror("Error", "Failed to align lyrics. Check console logs.")

                self.after(0, _on_complete)

            except Exception as e:
                def _on_error():
                    self.btn_align.configure(state="normal", text="Align Line Lyrics")
                    messagebox.showerror("Error", f"Alignment failed: {e}")

                self.after(0, _on_error)

        threading.Thread(target=_run_alignment, daemon=True).start()

    def handle_create_or_overwrite(self):
        """Converts the chosen source file specifically into applet_lyrics.txt (preview file)."""
        if not self.current_folder:
            messagebox.showwarning("Warning", "Please select a song folder first!")
            return

        if not self.selected_source_file:
            messagebox.showwarning("Warning", "Please select an available lyrics source file first!")
            return

        source_path = os.path.join(self.current_folder, self.selected_source_file)
        
        # WhisperX JSON exports to aligned_lyrics.txt instead of applet_lyrics.txt directly
        if self.selected_source_file.endswith(".json"):
            target_path = os.path.join(self.current_folder, "aligned_lyrics.txt")
        else:
            target_path = os.path.join(self.current_folder, "applet_lyrics.txt")

        if os.path.exists(target_path):
            confirm = messagebox.askyesno(
                "Overwrite Confirmation",
                f"'{os.path.basename(target_path)}' already exists in this folder.\n\n"
                f"Are you sure you want to overwrite it with data from '{self.selected_source_file}'?",
                icon="warning"
            )
            if not confirm:
                return

        success = FilledLyricsHandler.convert_to_applet_lyrics(source_path, target_path)
        if success:
            if target_path.endswith("applet_lyrics.txt"):
                run_pipeline.mark_timed(self.current_folder, None)
            messagebox.showinfo("Success", f"{os.path.basename(target_path)} built successfully from {self.selected_source_file}!")
            self.refresh_sources()
            
            if self.on_lyrics_updated and target_path.endswith("applet_lyrics.txt"):
                self.on_lyrics_updated(target_path)
        else:
            messagebox.showerror("Error", f"Failed to convert {self.selected_source_file}.")