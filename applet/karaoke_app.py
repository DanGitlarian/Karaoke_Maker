import os
import json
import tkinter as tk
import customtkinter as ctk
from tkinter import filedialog

ctk.set_appearance_mode("Dark")
ctk.set_default_color_theme("blue")

class KaraokeMakerApplet(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.title("Karaoke Maker Applet")
        self.geometry("1000x720")

        self.selected_folder = ""
        self.words_data = []  # Stores list of dicts: [{'word': ..., 'start': ..., 'end': ...}, ...]

        # Main Layout: Top View + Bottom Control Deck
        self.grid_rowconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=0)
        self.grid_columnconfigure(0, weight=0)
        self.grid_columnconfigure(1, weight=1)

        # ----------------------------------------------------
        # LEFT PANEL: Modes (Editor / Creator) & File Options
        # ----------------------------------------------------
        self.left_panel = ctk.CTkFrame(self, width=320)
        self.left_panel.grid(row=0, column=0, sticky="nsew", padx=10, pady=10)

        # Folder Selection Header
        self.lbl_song = ctk.CTkLabel(self.left_panel, text="Song Input Folder", font=("Arial", 13, "bold"))
        self.lbl_song.pack(anchor="w", padx=10, pady=(10, 2))

        self.entry_folder = ctk.CTkEntry(self.left_panel, placeholder_text="Select input song folder...")
        self.entry_folder.pack(fill="x", padx=10, pady=2)

        self.btn_browse = ctk.CTkButton(self.left_panel, text="Browse Folder", command=self.browse_folder)
        self.btn_browse.pack(fill="x", padx=10, pady=5)

        # Status / Missing File Indicator
        self.lbl_status = ctk.CTkLabel(self.left_panel, text="No folder selected", text_color="gray")
        self.lbl_status.pack(anchor="w", padx=10, pady=2)

        # Mode Selector (Tabs) - Launches directly into Editor Mode
        self.tab_control = ctk.CTkTabview(self.left_panel)
        self.tab_control.pack(fill="both", expand=True, padx=5, pady=10)
        
        self.tab_editor = self.tab_control.add("Editor")
        self.tab_creator = self.tab_control.add("Creator")
        self.tab_control.set("Editor")  # Launch default

        self._build_editor_tab()
        self._build_creator_tab()

        # ----------------------------------------------------
        # RIGHT PANEL: Preview Player & Word Timing Controls
        # ----------------------------------------------------
        self.right_panel = ctk.CTkFrame(self)
        self.right_panel.grid(row=0, column=1, sticky="nsew", padx=(0, 10), pady=10)

        # Preview Header Control
        self.header_frame = ctk.CTkFrame(self.right_panel, fg_color="transparent")
        self.header_frame.pack(fill="x", padx=10, pady=(5, 0))

        self.lbl_preview_title = ctk.CTkLabel(self.header_frame, text="Preview Lyric Video", font=("Arial", 12, "bold"), text_color="red")
        self.lbl_preview_title.pack(side="left")

        self.chk_preview_toggle = ctk.CTkCheckBox(self.header_frame, text="", width=24)
        self.chk_preview_toggle.pack(side="right")

        # Video Player Box Placeholder
        self.video_box = ctk.CTkFrame(self.right_panel, fg_color="black", corner_radius=6)
        self.video_box.pack(fill="both", expand=True, padx=10, pady=5)

        self.lbl_video_player = ctk.CTkLabel(self.video_box, text="[ Video Preview Player ]\n\n(Song/Video syncs here)", font=("Arial", 15))
        self.lbl_video_player.pack(expand=True)

        # ----------------------------------------------------
        # REAL-TIME EDITING BAR (Two-Row Grid Layout)
        # ----------------------------------------------------
        self.edit_bar = ctk.CTkFrame(self.right_panel)
        self.edit_bar.pack(fill="x", padx=10, pady=5)

        # Container Frame for Columns
        self.controls_grid = ctk.CTkFrame(self.edit_bar, fg_color="transparent")
        self.controls_grid.pack(fill="x", padx=5, pady=5)

        # Track previous word's end time for LET protocol
        self.last_word_end_time = 0.0

        # --- Column 1: Line Selector & Next Line ---
        self.col_line = ctk.CTkFrame(self.controls_grid, fg_color="transparent")
        self.col_line.pack(side="left", padx=3)

        self.cbo_lines = ctk.CTkComboBox(self.col_line, values=["Select Line..."], command=self.on_line_selected, width=200)
        self.cbo_lines.pack(pady=2)

        self.btn_next_line = ctk.CTkButton(self.col_line, text="Next Line ⏭", command=self.advance_next_line, height=24)
        self.btn_next_line.pack(fill="x", pady=2)

        # --- Column 2: Word Selector & Next Word ---
        self.col_word = ctk.CTkFrame(self.controls_grid, fg_color="transparent")
        self.col_word.pack(side="left", padx=3)

        self.cbo_words = ctk.CTkComboBox(self.col_word, values=["Select Word..."], command=self.on_word_selected, width=130)
        self.cbo_words.pack(pady=2)

        self.btn_next_word = ctk.CTkButton(self.col_word, text="Next Word ▶", command=self.advance_next_word, height=24)
        self.btn_next_word.pack(fill="x", pady=2)

        # --- Column 3: Start Time & Current ---
        self.col_start = ctk.CTkFrame(self.controls_grid, fg_color="transparent")
        self.col_start.pack(side="left", padx=3)

        self.entry_start = ctk.CTkEntry(self.col_start, placeholder_text="Start (s)", width=75)
        self.entry_start.pack(pady=2)

        self.btn_curr_start = ctk.CTkButton(self.col_start, text="Current ⏱", command=self.set_start_current_time, height=24, width=75)
        self.btn_curr_start.pack(pady=2)

        # --- Column 4: End Time & Current ---
        self.col_end = ctk.CTkFrame(self.controls_grid, fg_color="transparent")
        self.col_end.pack(side="left", padx=3)

        self.entry_finish = ctk.CTkEntry(self.col_end, placeholder_text="End (s)", width=75)
        self.entry_finish.pack(pady=2)

        self.btn_curr_finish = ctk.CTkButton(self.col_end, text="Current ⏱", command=self.set_finish_current_time, height=24, width=75)
        self.btn_curr_finish.pack(pady=2)

        # --- Column 5: LET Tickbox with Tooltip ---
        self.col_let = ctk.CTkFrame(self.controls_grid, fg_color="transparent")
        self.col_let.pack(side="left", padx=(5, 0), anchor="center")

        self.var_let = tk.BooleanVar(value=True)
        self.chk_let = ctk.CTkCheckBox(self.col_let, text="LET:✅", variable=self.var_let, width=65)
        self.chk_let.pack(pady=10)

        # Attach Hover Tooltip to LET Checkbox
        self._create_tooltip(self.chk_let, "Use last ending time (+0.05s) if no start time is populated")

    # --- New Functional Handlers ---
    def advance_next_line(self):
        """Advances line dropdown to the next item."""
        current_values = self.cbo_lines.cget("values")
        curr_text = self.cbo_lines.get()
        if curr_text in current_values:
            curr_idx = current_values.index(curr_text)
            if curr_idx + 1 < len(current_values):
                self.cbo_lines.set(current_values[curr_idx + 1])
                self.on_line_selected(current_values[curr_idx + 1])

    def advance_next_word(self):
        """Advances word dropdown to the next item and handles LET start-time filling."""
        current_values = self.cbo_words.cget("values")
        curr_text = self.cbo_words.get()
        
        # Save finish time before moving forward
        if self.entry_finish.get():
            try:
                self.last_word_end_time = float(self.entry_finish.get())
            except ValueError:
                pass

        if curr_text in current_values:
            curr_idx = current_values.index(curr_text)
            if curr_idx + 1 < len(current_values):
                next_word = current_values[curr_idx + 1]
                self.cbo_words.set(next_word)
                self.on_word_selected(next_word)

                # LET Protocol Logic
                if self.var_let.get() and not self.entry_start.get():
                    if self.last_word_end_time > 0:
                        auto_start = round(self.last_word_end_time + 0.05, 3)
                        self.entry_start.delete(0, "end")
                        self.entry_start.insert(0, str(auto_start))

    def set_start_current_time(self):
        """Fetch current player position and set start field."""
        curr_time = self.get_player_current_time()
        self.entry_start.delete(0, "end")
        self.entry_start.insert(0, f"{curr_time:.3f}")

    def set_finish_current_time(self):
        """Fetch current player position and set finish field."""
        curr_time = self.get_player_current_time()
        self.entry_finish.delete(0, "end")
        self.entry_finish.insert(0, f"{curr_time:.3f}")
        self.last_word_end_time = curr_time

    def get_player_current_time(self):
        """Placeholder function to get current playback timestamp in seconds."""
        return 0.000  # Will connect to video player timestamp

    def _create_tooltip(self, widget, text):
        """Generates a hover tooltip window over any CustomTkinter widget."""
        def enter(event):
            self.tooltip_window = tk.Toplevel(widget)
            self.tooltip_window.wm_overrideredirect(True)
            x, y, _, _ = widget.bbox("insert")
            x += widget.winfo_rootx() + 25
            y += widget.winfo_rooty() + 20
            self.tooltip_window.wm_geometry(f"+{x}+{y}")
            label = tk.Label(self.tooltip_window, text=text, background="#2b2b2b", foreground="#ffffff", relief="solid", borderwidth=1, font=("Arial", 9))
            label.pack()

        def leave(event):
            if hasattr(self, "tooltip_window") and self.tooltip_window:
                self.tooltip_window.destroy()

        widget.bind("<Enter>", enter)
        widget.bind("<Leave>", leave)

        # ----------------------------------------------------
        # BOTTOM OUTPUTS BAR
        # ----------------------------------------------------
        self.outputs_bar = ctk.CTkFrame(self.right_panel)
        self.outputs_bar.pack(fill="x", padx=10, pady=(5, 10))

        self.btn_lyric_video = ctk.CTkButton(self.outputs_bar, text="🎬 Open Lyric Video Output")
        self.btn_lyric_video.pack(fill="x", padx=5, pady=3)

        self.btn_karaoke_video = ctk.CTkButton(self.outputs_bar, text="🎤 Open Karaoke Video Output")
        self.btn_karaoke_video.pack(fill="x", padx=5, pady=3)

    # --- UI Construction Helpers ---
    def _build_editor_tab(self):
        lbl = ctk.CTkLabel(self.tab_editor, text="Live Timestamp Adjustments", font=("Arial", 11, "bold"))
        lbl.pack(anchor="w", pady=5)

        self.btn_save_json = ctk.CTkButton(self.tab_editor, text="💾 Save Timestamp Changes", command=self.save_edits)
        self.btn_save_json.pack(fill="x", pady=5)

        self.btn_rebuild_ass = ctk.CTkButton(self.tab_editor, text="⚡ Quick Re-render Subtitles", fg_color="darkblue")
        self.btn_rebuild_ass.pack(fill="x", pady=5)

    def _build_creator_tab(self):
        lbl = ctk.CTkLabel(self.tab_creator, text="Pipeline Execution Options", font=("Arial", 11, "bold"))
        lbl.pack(anchor="w", pady=5)

        self.chk_prep = ctk.CTkCheckBox(self.tab_creator, text="Preprocess Filenames")
        self.chk_prep.pack(anchor="w", pady=3); self.chk_prep.select()

        self.chk_sep = ctk.CTkCheckBox(self.tab_creator, text="Separate Vocal / Instrumental")
        self.chk_sep.pack(anchor="w", pady=3); self.chk_sep.select()

        self.chk_forced = ctk.CTkCheckBox(self.tab_creator, text="Use Forced Lyrics (lyrics.txt)")
        self.chk_forced.pack(anchor="w", pady=3)

        self.chk_chunks = ctk.CTkCheckBox(self.tab_creator, text="Generate Vocal Chunks")
        self.chk_chunks.pack(anchor="w", pady=3); self.chk_chunks.select()

        self.btn_start_create = ctk.CTkButton(self.tab_creator, text="▶ Run Creation Pipeline", fg_color="green")
        self.btn_start_create.pack(fill="x", pady=(15, 5))

    # --- Folder & File Check Protocols ---
    def browse_folder(self):
        folder = filedialog.askdirectory(initialdir=os.path.join(os.getcwd(), "Songs", "input"))
        if folder:
            self.selected_folder = folder
            self.entry_folder.delete(0, "end")
            self.entry_folder.insert(0, folder)
            self.check_folder_contents()

    def check_folder_contents(self):
        """Checks folder contents and switches protocol if lyrics-lines.txt is missing."""
        lyrics_path = os.path.join(self.selected_folder, "lyrics-lines.txt")
        json_path = os.path.join(self.selected_folder, "vocals.json")

        if not os.path.exists(lyrics_path):
            self.lbl_status.configure(text="⚠ Missing lyrics-lines.txt!", text_color="red")
            # Force user into Creation Mode to generate missing assets
            self.tab_control.set("Creator")
        else:
            self.lbl_status.configure(text="✓ lyrics-lines.txt found", text_color="green")
            self.load_song_data(json_path)

    def load_song_data(self, json_path):
        """Loads word alignment timestamp JSON if available."""
        if os.path.exists(json_path):
            with open(json_path, 'r', encoding='utf-8') as f:
                self.words_data = json.load(f)
            self.populate_line_options()

    def populate_line_options(self):
        # Example populator for line/word combo boxes
        lines = ["1: First lyric line example", "2: Second lyric line example"]
        self.cbo_lines.configure(values=lines)

    def on_line_selected(self, selected_line):
        # Update word options depending on chosen line
        words = ["ExampleWord1", "ExampleWord2"]
        self.cbo_words.configure(values=words)

    def on_word_selected(self, selected_word):
        # Set start and finish time entries dynamically
        self.entry_start.delete(0, "end")
        self.entry_start.insert(0, "12.45")
        self.entry_finish.delete(0, "end")
        self.entry_finish.insert(0, "13.10")

    def save_edits(self):
        pass

if __name__ == "__main__":
    app = KaraokeMakerApplet()
    app.mainloop()