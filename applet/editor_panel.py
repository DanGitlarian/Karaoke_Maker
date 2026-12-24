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
        self.btn_save_notepad.pack(side="right", padx=4)
            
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

        # --- Compact Edit Controls Grid ---
        self.edit_bar = ctk.CTkFrame(self)
        self.edit_bar.pack(fill="x", padx=6, pady=4)

        self.controls_grid = ctk.CTkFrame(self.edit_bar, fg_color="transparent")
        self.controls_grid.pack(fill="x", padx=2, pady=4)

        # ------------------ Block 1: Line Controls ------------------
        self.col_line = ctk.CTkFrame(self.controls_grid, fg_color="transparent", width=200)
        self.col_line.pack(side="left", padx=3, fill="y")

        self.line_jump_frame = ctk.CTkFrame(self.col_line, fg_color="transparent")
        self.line_jump_frame.pack(fill="x", pady=(0, 2))

        self.btn_start_line = ctk.CTkButton(
            self.line_jump_frame, text="Start Line⏮", height=24, width=98,
            fg_color="#3a7bd5", hover_color="#2d62ab", command=self.jump_to_start_of_line
        )
        self.btn_start_line.pack(side="left", padx=(0, 2))

        self.btn_end_line = ctk.CTkButton(
            self.line_jump_frame, text="End Line⏭", height=24, width=98,
            fg_color="#3a7bd5", hover_color="#2d62ab", command=self.jump_to_end_of_line
        )
        self.btn_end_line.pack(side="left", padx=(2, 0))

        self.cbo_lines = ctk.CTkComboBox(self.col_line, values=["Select Line..."], width=200, height=28, command=self.on_line_selected)
        self.cbo_lines.pack(pady=2)

        self.line_nav_frame = ctk.CTkFrame(self.col_line, fg_color="transparent")
        self.line_nav_frame.pack(fill="x", pady=2)

        self.btn_prev_line = ctk.CTkButton(self.line_nav_frame, text="⏮ Prev", command=self.advance_prev_line, height=24, width=58)
        self.btn_prev_line.pack(side="left", padx=(0, 2))

        self.btn_play_line = ctk.CTkButton(self.line_nav_frame, text="Play Line ▶", command=self.play_active_line, height=24, width=80, fg_color="#e1b12c", hover_color="#fbc531", text_color="black")
        self.btn_play_line.pack(side="left", padx=2)
        ToolTip(self.btn_play_line, "Play active line from start to finish")

        self.btn_next_line = ctk.CTkButton(self.line_nav_frame, text="Next ⏭", command=self.advance_next_line, height=24, width=58)
        self.btn_next_line.pack(side="left", padx=(2, 0))

        # ------------------ Block 2: Word Controls ------------------
        self.col_word = ctk.CTkFrame(self.controls_grid, fg_color="transparent", width=200)
        self.col_word.pack(side="left", padx=3, fill="y")

        self.word_jump_frame = ctk.CTkFrame(self.col_word, fg_color="transparent")
        self.word_jump_frame.pack(fill="x", pady=(0, 2))

        self.btn_start_word = ctk.CTkButton(
            self.word_jump_frame, text="Start Word⏮", height=24, width=98,
            fg_color="#4b6584", hover_color="#384b61", command=self.jump_to_start_of_word
        )
        self.btn_start_word.pack(side="left", padx=(0, 2))

        self.btn_end_word = ctk.CTkButton(
            self.word_jump_frame, text="End Word⏭", height=24, width=98,
            fg_color="#4b6584", hover_color="#384b61", command=self.jump_to_end_of_word
        )
        self.btn_end_word.pack(side="left", padx=(2, 0))

        self.cbo_words = ctk.CTkComboBox(self.col_word, values=["Select Word..."], width=200, height=28, command=self.on_word_selected)
        self.cbo_words.pack(pady=2)

        self.word_play_nav_frame = ctk.CTkFrame(self.col_word, fg_color="transparent")
        self.word_play_nav_frame.pack(fill="x", pady=2)

        self.btn_play_word = ctk.CTkButton(
            self.word_play_nav_frame, text="Play Word ▶", command=self.play_active_word, height=24, width=98,
            fg_color="#e1b12c", hover_color="#fbc531", text_color="black"
        )
        self.btn_play_word.pack(side="left", padx=(0, 2))
        ToolTip(self.btn_play_word, "Play selected word from start to finish")

        self.btn_next_word = ctk.CTkButton(self.word_play_nav_frame, text="Next Word ▶", command=self.advance_next_word, height=24, width=98)
        self.btn_next_word.pack(side="left", padx=(2, 0))

        # ------------------ Block 3: Seek & Bookmark Controls ------------------
        self.col_playhead = ctk.CTkFrame(self.controls_grid, fg_color="transparent")
        self.col_playhead.pack(side="left", padx=3, fill="y")

        self.sec_seek_frame = ctk.CTkFrame(self.col_playhead, fg_color="transparent")
        self.sec_seek_frame.pack(fill="x", pady=(0, 2))

        self.btn_back_1s = ctk.CTkButton(
            self.sec_seek_frame, text="-1s", width=46, height=24,
            fg_color="#718093", hover_color="#535c68", command=lambda: self.seek_relative(-1.0)
        )
        self.btn_back_1s.pack(side="left", padx=(0, 2))

        self.btn_fwd_1s = ctk.CTkButton(
            self.sec_seek_frame, text="+1s", width=46, height=24,
            fg_color="#718093", hover_color="#535c68", command=lambda: self.seek_relative(1.0)
        )
        self.btn_fwd_1s.pack(side="left", padx=(2, 0))

        self.playhead_fine_frame = ctk.CTkFrame(self.col_playhead, fg_color="transparent")
        self.playhead_fine_frame.pack(pady=2)

        self.btn_ph_back = ctk.CTkButton(
            self.playhead_fine_frame, text="<<", width=28, height=28,
            fg_color="#44bd32", hover_color="#2ed573", command=lambda: self.seek_relative(-0.1)
        )
        self.btn_ph_back.pack(side="left", padx=1)

        self.btn_ph_goto = ctk.CTkButton(
            self.playhead_fine_frame, text="🔖", width=34, height=28,
            fg_color="#e1b12c", hover_color="#fbc531", command=self.jump_to_bookmark
        )
        self.btn_ph_goto.pack(side="left", padx=1)

        self.btn_ph_fwd = ctk.CTkButton(
            self.playhead_fine_frame, text=">>", width=28, height=28,
            fg_color="#44bd32", hover_color="#2ed573", command=lambda: self.seek_relative(0.1)
        )
        self.btn_ph_fwd.pack(side="left", padx=1)

        self.btn_ph_bookmark = ctk.CTkButton(
            self.col_playhead, text="Bookmark", height=24, width=96,
            fg_color="#8c7ae6", hover_color="#9c88ff", command=self.set_bookmark_playhead
        )
        self.btn_ph_bookmark.pack(pady=2)

        # ------------------ Block 4: Start Time Field & Nudge ------------------
        self.col_start = ctk.CTkFrame(self.controls_grid, fg_color="transparent")
        self.col_start.pack(side="left", padx=3, fill="y")

        self.entry_start = ctk.CTkEntry(self.col_start, placeholder_text="Start (s)", width=90, height=28)
        self.entry_start.pack(pady=(0, 2))

        self.btn_curr_start = ctk.CTkButton(self.col_start, text="Current ⏱", command=self.set_start_current_time, height=24, width=90)
        self.btn_curr_start.pack(pady=(0, 2))

        self.start_nudge_frame = ctk.CTkFrame(self.col_start, fg_color="transparent")
        self.start_nudge_frame.pack(pady=0)

        self.btn_nudge_start_sub = ctk.CTkButton(
            self.start_nudge_frame, text="<<", width=43, height=22,
            fg_color="#57606f", hover_color="#747d8c", command=lambda: self.nudge_start_time(-0.02)
        )
        self.btn_nudge_start_sub.pack(side="left", padx=(0, 2))

        self.btn_nudge_start_add = ctk.CTkButton(
            self.start_nudge_frame, text=">>", width=43, height=22,
            fg_color="#57606f", hover_color="#747d8c", command=lambda: self.nudge_start_time(0.02)
        )
        self.btn_nudge_start_add.pack(side="left", padx=(2, 0))

        # ------------------ Block 5: End Time Field & Nudge ------------------
        self.col_end = ctk.CTkFrame(self.controls_grid, fg_color="transparent")
        self.col_end.pack(side="left", padx=3, fill="y")

        self.entry_finish = ctk.CTkEntry(self.col_end, placeholder_text="End (s)", width=90, height=28)
        self.entry_finish.pack(pady=(0, 2))

        self.btn_curr_finish = ctk.CTkButton(self.col_end, text="Curr ⏱", command=self.set_finish_current_time, height=24, width=90)
        self.btn_curr_finish.pack(pady=(0, 2))

        self.end_nudge_frame = ctk.CTkFrame(self.col_end, fg_color="transparent")
        self.end_nudge_frame.pack(pady=0)

        self.btn_nudge_end_sub = ctk.CTkButton(
            self.end_nudge_frame, text="<<", width=43, height=22,
            fg_color="#57606f", hover_color="#747d8c", command=lambda: self.nudge_finish_time(-0.02)
        )
        self.btn_nudge_end_sub.pack(side="left", padx=(0, 2))

        self.btn_nudge_end_add = ctk.CTkButton(
            self.end_nudge_frame, text=">>", width=43, height=22,
            fg_color="#57606f", hover_color="#747d8c", command=lambda: self.nudge_finish_time(0.02)
        )
        self.btn_nudge_end_add.pack(side="left", padx=(2, 0))

        # ------------------ Block 6: Save & Options (Line / Fill / STT / LET) ------------------
        self.col_options = ctk.CTkFrame(self.controls_grid, fg_color="transparent")
        self.col_options.pack(side="left", padx=(4, 0), fill="y")

        self.line_fill_frame = ctk.CTkFrame(self.col_options, fg_color="transparent")
        self.line_fill_frame.pack(fill="x", pady=(0, 2))

        self.var_line_mode = tk.BooleanVar(value=False)
        self.chk_line_mode = ctk.CTkCheckBox(
            self.line_fill_frame, text="Line", variable=self.var_line_mode, width=54, height=18,
            command=self.toggle_line_mode_ui
        )
        self.chk_line_mode.pack(side="left", padx=(0, 2))
        ToolTip(self.chk_line_mode, "Line Mode: Focuses timing edits on whole lines and enables proportional filling")

        self.var_fill_mode = tk.BooleanVar(value=False)
        self.chk_fill_mode = ctk.CTkCheckBox(self.line_fill_frame, text="Fill", variable=self.var_fill_mode, width=54, height=18)
        self.chk_fill_mode.pack(side="left", padx=(2, 0))
        ToolTip(self.chk_fill_mode, "Fill Mode: Automatically calculates word timings across a line based on character length")

        self.btn_save_word = ctk.CTkButton(
            self.col_options, text="SaveW", width=115, height=32, fg_color="#2ed573", 
            hover_color="#26af5f", text_color="black", font=("Arial", 12, "bold"), command=self.handle_save_action
        )
        self.btn_save_word.pack(fill="x", pady=(0, 2))
        ToolTip(self.btn_save_word, "Saves active word or line timestamps directly to applet_lyrics.txt")

        self.flags_under_save = ctk.CTkFrame(self.col_options, fg_color="transparent")
        self.flags_under_save.pack(fill="x", pady=0)

        self.var_stt = tk.BooleanVar(value=False)
        self.chk_stt = ctk.CTkCheckBox(self.flags_under_save, text="STT", variable=self.var_stt, width=54, height=18)
        self.chk_stt.pack(side="left", padx=(0, 2))

        self.var_let = tk.BooleanVar(value=False)
        self.chk_let = ctk.CTkCheckBox(self.flags_under_save, text="LET", variable=self.var_let, width=54, height=18)
        self.chk_let.pack(side="left", padx=(2, 0))

        self._poll_player_position()
