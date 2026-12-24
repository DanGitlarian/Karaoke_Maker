import os
import sys
import tkinter as tk
import customtkinter as ctk
import vlc

applet_dir = os.path.dirname(os.path.abspath(__file__))
project_root = os.path.dirname(applet_dir)
scripts_dir = os.path.join(project_root, "scripts")

if scripts_dir not in sys.path:
    sys.path.append(scripts_dir)

from ui_components import ToolTip
from editor_panel_logic import EditorPanelLogic
from lyrics_settings_panel import LyricsSettingsPanel
import lyric_style


class EditorPanel(ctk.CTkFrame, EditorPanelLogic):
    def __init__(self, parent):
        super().__init__(parent)
        self.last_word_end_time = 0.0
        self.current_folder = ""
        self.active_media_type = ""
        self.parsed_lines = []
        self.current_line_idx = 0
        self.bookmarked_playhead_time = None

        # --- Playback Bound Tracking ---
        self.playback_mode = "full"  # "full", "word", or "line"
        self.range_start_sec = 0.0
        self.range_end_sec = None
        
        # --- Header: Preview Source Selectors ---
        self.header_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.header_frame.pack(fill="x", padx=6, pady=(4, 0))

        self.lbl_preview = ctk.CTkLabel(self.header_frame, text="Preview Source:", font=("Arial", 12, "bold"))
        self.lbl_preview.pack(side="left", padx=(0, 4))

        self.btn_media_song = ctk.CTkButton(self.header_frame, text="Song Video", width=80, command=lambda: self.play_specific_media("song_video.mp4"))
        self.btn_media_song.pack(side="left", padx=2)
        
        self.btn_media_song_cut = ctk.CTkButton(self.header_frame, text="Song Video (Cut)", width=110, command=lambda: self.play_specific_media("song_video_cut.mp4"))
        self.btn_media_song_cut.pack(side="left", padx=2)
        
        self.btn_media_lyric = ctk.CTkButton(self.header_frame, text="Lyric Video", width=80, command=lambda: self.play_specific_media("lyric"))
        self.btn_media_lyric.pack(side="left", padx=2)

        self.btn_media_karaoke = ctk.CTkButton(self.header_frame, text="Karaoke Video", width=90, command=lambda: self.play_specific_media("karaoke"))
        self.btn_media_karaoke.pack(side="left", padx=2)

        self.btn_media_vocals = ctk.CTkButton(self.header_frame, text="Vocals (WAV)", width=85, command=lambda: self.play_specific_media("vocals.wav"))
        self.btn_media_vocals.pack(side="left", padx=2)

        self.lbl_speed = ctk.CTkLabel(self.header_frame, text="Speed:")
        self.lbl_speed.pack(side="left", padx=(8, 2))

        self.cbo_speed = ctk.CTkComboBox(
            self.header_frame, 
            values=["0.25x", "0.5x", "0.75x", "1.0x", "1.25x", "1.5x", "2.0x"],
            width=65, command=self.on_speed_change
        )
        self.cbo_speed.set("1.0x")
        self.cbo_speed.pack(side="left", padx=2)

        # Small video: shrink the picture to the top, lyrics go in the black band below
        self.var_small_video = tk.BooleanVar(value=False)
        self.chk_small_video = ctk.CTkCheckBox(
            self.header_frame, text="Small video", variable=self.var_small_video,
            width=90, checkbox_width=18, checkbox_height=18, command=self.change_video_layout
        )
        self.chk_small_video.pack(side="left", padx=(10, 2))
        ToolTip(self.chk_small_video, "Shrinks the video and moves it to the top, so lyrics don't cover text in the video.\n"
                                      "Saved per song. Also used when you render.")

        self.var_cut_bars = tk.BooleanVar(value=True)
        self.chk_cut_bars = ctk.CTkCheckBox(
            self.header_frame, text="Cut bars", variable=self.var_cut_bars,
            width=80, checkbox_width=18, checkbox_height=18, command=self.change_video_layout
        )
        self.chk_cut_bars.pack(side="left", padx=(6, 2))
        ToolTip(self.chk_cut_bars, "Removes black bars that are part of the video file, so the picture is larger.\n"
                                   "Saved per song. Also used when you render.")

        # PanedWindow layout container
        self.paned_window = tk.PanedWindow(self, orient=tk.VERTICAL, bg="#1e1e1e", sashwidth=4)
        self.paned_window.pack(fill="both", expand=True, padx=6, pady=4)

        # --- Top Pane: Lyrics Notepad Editor ---
        self.notepad_frame = ctk.CTkFrame(self.paned_window, fg_color="#1e1e1e", corner_radius=0)
        self.paned_window.add(self.notepad_frame, height=220)

        self.notepad_bar = ctk.CTkFrame(self.notepad_frame, fg_color="transparent")
        self.notepad_bar.pack(fill="x", padx=6, pady=(4, 2))

        self.lbl_notepad_title = ctk.CTkLabel(self.notepad_bar, text="Lyrics Notepad Editor", font=("Arial", 12, "bold"))
        self.lbl_notepad_title.pack(side="left", padx=4)

        # ✨ Add Empty Lyrics Button (Placed in notepad_bar)
        self.btn_add_empty_lyrics = ctk.CTkButton(
            self.notepad_bar,
            text="✨ Add empty lyrics",
            fg_color="#8e44ad",
            hover_color="#9b59b6",
            text_color="white",
            font=("Arial", 12, "bold"),
            height=26,
            command=self.add_empty_timestamps_to_notepad
        )
        self.btn_add_empty_lyrics.pack(side="left", padx=4)

        # ⚡ Fill Lines Button
        self.btn_fill_lines = ctk.CTkButton(
            self.notepad_bar,
            text="⚡ Fill Lines",
            fg_color="#27ae60",
            hover_color="#2ecc71",
            text_color="white",
            font=("Arial", 12, "bold"),
            height=26,
            command=self.fill_lines_notepad
        )
        self.btn_fill_lines.pack(side="left", padx=4)

        # 🔄 Refresh Button
        self.btn_refresh_notepad = ctk.CTkButton(
            self.notepad_bar,
            text="🔄 Refresh",
            width=80,
            height=26,
            fg_color="#3498db",
            hover_color="#2980b9",
            text_color="white",
            font=("Arial", 12, "bold"),
            command=self.refresh_notepad
        )
        self.btn_refresh_notepad.pack(side="left", padx=4)

        # Who sings: tags the lines selected in the notepad, or the current line
        self.singer_buttons = {}
        ctk.CTkLabel(self.notepad_bar, text="Singer:", font=("Arial", 11)).pack(side="left", padx=(8, 2))
        for tag, label, width, tip in (
                ("1", "1", 26, "First singer (left)"), ("2", "2", 26, "Second singer (right)"),
                ("both", "Both", 42, "Harmony: both together (middle)"),
                ("side", "Side", 42, "Insert or backing line, in its own row on the side"),
                ("3", "3", 26, "Third singer"), ("4", "4", 26, "Fourth singer"),
                (None, "None", 42, "Remove the tag: lead singer, middle")):
            btn = ctk.CTkButton(self.notepad_bar, text=label, width=width, height=26, text_color="black",
                                fg_color="#a4b0be", hover_color="#dfe4ea", font=("Arial", 12, "bold"),
                                command=lambda t=tag: self.tag_singer(t))
            btn.pack(side="left", padx=1)
            ToolTip(btn, tip + ".\nSelect several lines in the notepad to set them all at once,\n"
                               "otherwise it sets the current line (with LET it moves to the next).")
            self.singer_buttons[tag] = btn
        self.btn_move_singer = ctk.CTkButton(self.notepad_bar, text="⇄ Move", width=58, height=26, fg_color="#57606f",
                                             command=self.open_move_singer)
        self.btn_move_singer.pack(side="left", padx=(4, 0))
        ToolTip(self.btn_move_singer, "Gives all lines of one singer, or some of them, to another singer")
        self.btn_split_line = ctk.CTkButton(self.notepad_bar, text="✂", width=28, height=26, fg_color="#57606f",
                                            command=self.split_line)
        self.btn_split_line.pack(side="left", padx=(4, 1))
        ToolTip(self.btn_split_line, "Splits the current line before the selected word,\n"
                                     "for when another singer takes over halfway")

        self.btn_save_notepad = ctk.CTkButton(
            self.notepad_bar, text="💾 Apply Changes", width=120, height=26,
            fg_color="#2ed573", hover_color="#26af5f", text_color="black", command=self.save_notepad_lyrics
        )
        self.btn_save_notepad.pack(side="right", padx=4, before=self.notepad_bar.pack_slaves()[0])
            
        # --- Textbox with wrapping and font size 17 ---
        self.txt_lyrics_editor = ctk.CTkTextbox(
            self.notepad_frame, 
            font=("Consolas", 17, "bold"),
            wrap="word"
        )
        self.txt_lyrics_editor.pack(fill="both", expand=True, padx=6, pady=(0, 6))

        self.lyrics_settings = LyricsSettingsPanel(self.notepad_frame, on_change=self.on_lyrics_style_changed,
                                                   on_close=self.close_lyrics_settings)
        self.color_singer_buttons()

        # --- Bottom Pane: Video Canvas ---
        self.video_box = ctk.CTkFrame(self.paned_window, fg_color="black", corner_radius=0)
        self.paned_window.add(self.video_box)

        self.video_canvas = tk.Canvas(self.video_box, bg="black", highlightthickness=0)
        self.video_canvas.pack(fill="both", expand=True)

        # --- VLC Player Instance ---
        self.video_canvas.update_idletasks()
        self.player_padding = None
        self._create_player()

        # --- Transport Deck ---
        self.transport_bar = ctk.CTkFrame(self)
        self.transport_bar.pack(fill="x", padx=6, pady=2)

        self.btn_play = ctk.CTkButton(self.transport_bar, text="▶ Play", width=60, command=self.toggle_play)
        self.btn_play.pack(side="left", padx=4, pady=4)

        self.slider_time = ctk.CTkSlider(self.transport_bar, from_=0, to=1000, command=self.on_seek)
        self.slider_time.pack(side="left", fill="x", expand=True, padx=4, pady=4)
        self.slider_time.set(0)

        self.lbl_time_str = ctk.CTkLabel(self.transport_bar, text="00:00 / 00:00", width=85, font=("Arial", 11))
        self.lbl_time_str.pack(side="left", padx=4)

        # Repeat Checkbox
        self.var_repeat = tk.BooleanVar(value=False)
        self.chk_repeat = ctk.CTkCheckBox(self.transport_bar, text="🔁", variable=self.var_repeat, width=42, height=20)
        self.chk_repeat.pack(side="left", padx=(4, 6))
        ToolTip(self.chk_repeat, "Repeat: Enable seamless repetition for full song, active line, or active word")

        self.lbl_vol = ctk.CTkLabel(self.transport_bar, text="🔊", width=18)
        self.lbl_vol.pack(side="left", padx=(2, 2))

        self.slider_vol = ctk.CTkSlider(self.transport_bar, from_=0, to=100, width=65, command=self.on_volume_change)
        self.slider_vol.pack(side="left", padx=(0, 4), pady=4)
        self.slider_vol.set(50)
        self.player.audio_set_volume(50)

        # --- Edit Controls: every group has the same three rows, so everything lines up ---
        self.edit_bar = ctk.CTkFrame(self)
        self.edit_bar.pack(fill="x", padx=6, pady=4)
        self.controls_grid = ctk.CTkFrame(self.edit_bar, fg_color="transparent")
        self.controls_grid.pack(fill="x", padx=4, pady=4)

        line, word, playhead, start, end, options = (
            self._control_group(i, weight) for i, weight in enumerate((20, 20, 12, 10, 10, 12)))

        def button(group, row, col, span, text, command, color=None, hover=None, tip=None, **more):
            colors = {"fg_color": color, "hover_color": hover} if color else {}
            btn = ctk.CTkButton(group, text=text, width=20, height=28, command=command, **colors, **more)
            return self._place(btn, group, row, col, span, tip)

        # Line
        self.btn_start_line = button(line, 0, 0, 3, "Start Line⏮", self.jump_to_start_of_line, "#3a7bd5", "#2d62ab")
        self.btn_end_line = button(line, 0, 3, 3, "End Line⏭", self.jump_to_end_of_line, "#3a7bd5", "#2d62ab")
        self.cbo_lines = self._place(ctk.CTkComboBox(line, values=["Select Line..."], width=60, height=28,
                                                     command=self.on_line_selected), line, 1, 0, 6)
        self.btn_prev_line = button(line, 2, 0, 2, "⏮ Prev", self.advance_prev_line)
        self.btn_play_line = button(line, 2, 2, 2, "Play Line ▶", self.play_active_line, "#e1b12c", "#fbc531",
                                    "Play active line from start to finish", text_color="black")
        self.btn_next_line = button(line, 2, 4, 2, "Next ⏭", self.advance_next_line)

        # Word
        self.btn_start_word = button(word, 0, 0, 3, "Start Word⏮", self.jump_to_start_of_word, "#4b6584", "#384b61")
        self.btn_end_word = button(word, 0, 3, 3, "End Word⏭", self.jump_to_end_of_word, "#4b6584", "#384b61")
        self.cbo_words = self._place(ctk.CTkComboBox(word, values=["Select Word..."], width=60, height=28,
                                                     command=self.on_word_selected), word, 1, 0, 6)
        self.btn_play_word = button(word, 2, 0, 3, "Play Word ▶", self.play_active_word, "#e1b12c", "#fbc531",
                                    "Play selected word from start to finish", text_color="black")
        self.btn_next_word = button(word, 2, 3, 3, "Next Word ▶", self.advance_next_word)

        # Playhead and bookmark
        self.btn_back_1s = button(playhead, 0, 0, 3, "-1s", lambda: self.seek_relative(-1.0), "#718093", "#535c68")
        self.btn_fwd_1s = button(playhead, 0, 3, 3, "+1s", lambda: self.seek_relative(1.0), "#718093", "#535c68")
        self.btn_ph_back = button(playhead, 1, 0, 2, "<<", lambda: self.seek_relative(-0.1), "#44bd32", "#2ed573")
        self.btn_ph_goto = button(playhead, 1, 2, 2, "🔖", self.jump_to_bookmark, "#e1b12c", "#fbc531",
                                  "Jump to the bookmark")
        self.btn_ph_fwd = button(playhead, 1, 4, 2, ">>", lambda: self.seek_relative(0.1), "#44bd32", "#2ed573")
        self.btn_ph_bookmark = button(playhead, 2, 0, 6, "Bookmark", self.set_bookmark_playhead, "#8c7ae6", "#9c88ff")

        # Start and end time
        self.entry_start = self._place(ctk.CTkEntry(start, placeholder_text="Start (s)", width=60, height=28,
                                                    justify="center"), start, 0, 0, 6, "Start time in seconds")
        self.btn_curr_start = button(start, 1, 0, 6, "Start ⏱", self.set_start_current_time,
                                     tip="Start = where the video is now")
        self.btn_nudge_start_sub = button(start, 2, 0, 3, "<<", lambda: self.nudge_start_time(-0.02), "#57606f", "#747d8c")
        self.btn_nudge_start_add = button(start, 2, 3, 3, ">>", lambda: self.nudge_start_time(0.02), "#57606f", "#747d8c")

        self.entry_finish = self._place(ctk.CTkEntry(end, placeholder_text="End (s)", width=60, height=28,
                                                     justify="center"), end, 0, 0, 6, "End time in seconds")
        self.btn_curr_finish = button(end, 1, 0, 6, "End ⏱", self.set_finish_current_time,
                                      tip="End = where the video is now")
        self.btn_nudge_end_sub = button(end, 2, 0, 3, "<<", lambda: self.nudge_finish_time(-0.02), "#57606f", "#747d8c")
        self.btn_nudge_end_add = button(end, 2, 3, 3, ">>", lambda: self.nudge_finish_time(0.02), "#57606f", "#747d8c")

        # Save and options
        def check(row, col, text, variable, command=None, tip=None):
            box = ctk.CTkCheckBox(options, text=text, variable=variable, width=50, height=28,
                                  checkbox_width=20, checkbox_height=20, command=command)
            return self._place(box, options, row, col, 3, tip)

        self.var_line_mode, self.var_fill_mode, self.var_stt, self.var_let = (tk.BooleanVar(value=False) for _ in range(4))
        self.chk_line_mode = check(0, 0, "Line", self.var_line_mode, self.toggle_line_mode_ui,
                                   "Line Mode: Focuses timing edits on whole lines and enables proportional filling")
        self.chk_fill_mode = check(0, 3, "Fill", self.var_fill_mode, tip="Fill Mode: Automatically calculates word "
                                   "timings across a line based on character length")
        self.btn_save_word = button(options, 1, 0, 6, "SaveW", self.handle_save_action, "#2ed573", "#26af5f",
                                    "Saves active word or line timestamps directly to applet_lyrics.txt",
                                    text_color="black", font=("Arial", 12, "bold"))
        self.chk_stt = check(2, 0, "STT", self.var_stt)
        self.chk_let = check(2, 3, "LET", self.var_let)

        self._poll_player_position()

    def _control_group(self, index, weight):
        """A group of edit controls: 3 rows of the same height, 6 equal columns"""
        group = ctk.CTkFrame(self.controls_grid, fg_color="transparent")
        group.grid(row=0, column=index, sticky="nsew", padx=5)
        self.controls_grid.grid_columnconfigure(index, weight=weight, minsize=222 if weight == 20 else 0)
        group.grid_columnconfigure(tuple(range(6)), weight=1, uniform="cells")
        group.grid_rowconfigure((0, 1, 2), minsize=32)
        return group

    @staticmethod
    def _place(widget, group, row, col, span, tip=None):
        widget.grid(row=row, column=col, columnspan=span, sticky="ew", padx=1, pady=2)
        if tip:
            ToolTip(widget, tip)
        return widget
