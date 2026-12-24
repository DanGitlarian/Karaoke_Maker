import os
import re
import generate_ass
import lyric_style
import singers
import video_layout
from move_singer_dialog import MoveSingerDialog
import vlc
from tkinter import messagebox

WORD_TOKEN = re.compile(r'([^\s\(\)]+)?\(([0-9\.]*)\)\(([0-9\.]*)\)')


class EditorPanelLogic:
    """Contains backend state, playback controls, fine nudge functions, and loop monitors."""

    def add_empty_timestamps_to_notepad(self):
        """
        Parses current notepad text line-by-line.
        If a line lacks a newline marker (nl, n1, \\n1, etc.), each word receives ()() 
        and the line gets 'nl' attached at the end.
        """
        raw_text = self.txt_lyrics_editor.get("1.0", "end-1c")
        if not raw_text.strip():
            return

        lines = raw_text.splitlines()
        processed_lines = []

        # Matches existing newline markers like nl, n1, \n1, nl1, etc.
        nl_pattern = re.compile(r"(\\n\d+|n\d+|nl\d*)\s*$", re.IGNORECASE)

        for line in lines:
            stripped = line.strip()
            if not stripped:
                processed_lines.append("")
                continue

            # Check if line already ends with a newline marker
            if nl_pattern.search(stripped):
                processed_lines.append(line)
            else:
                # Process words: attach ()() to each word and add 'nl' at the end
                singer, stripped = singers.split_tag(stripped)
                words = stripped.split()
                formatted_words = [f"{word}()()" for word in words]
                new_line = singers.prefix(singer) + " ".join(formatted_words) + "nl"
                processed_lines.append(new_line)

        # Update text box with formatted text
        updated_content = "\n".join(processed_lines)
        self.txt_lyrics_editor.delete("1.0", "end")
        self.txt_lyrics_editor.insert("1.0", updated_content)

        # Highlight newline markers and save state
        self.highlight_newline_tags()
        self.save_notepad_lyrics()

    def fill_lines_notepad(self):
        """Parses lyrics in the notepad line-by-line.
        Interpolates word start and end times based on character lengths (len(word) + 1)."""

        raw_text = self.txt_lyrics_editor.get("1.0", "end-1c")
        if not raw_text.strip():
            return

        lines = raw_text.splitlines()
        processed_lines = []
        token_pattern = re.compile(r'([^\s\(\)]+)?\(([0-9\.]*)\)\(([0-9\.]*)\)')

        for line in lines:
            stripped = line.strip()
            if not stripped:
                processed_lines.append("")
                continue

            # Strip existing trailing 'nl' or newline markers for parsing
            clean_line = re.sub(r'(\\n\d+|n\d+|nl\d*)\s*$', '', stripped, flags=re.IGNORECASE).strip()
            singer, clean_line = singers.split_tag(clean_line)
            tokens = token_pattern.findall(clean_line)

            if not tokens:
                processed_lines.append(stripped)
                continue

            # Find line boundary timestamps
            line_start = None
            line_end = None

            for word_text, start_str, end_str in tokens:
                if start_str and line_start is None:
                    line_start = float(start_str)
                if end_str:
                    line_end = float(end_str)

            # If both start and end timestamps exist on the line, perform proportional fill
            if line_start is not None and line_end is not None and line_end > line_start:
                total_duration = line_end - line_start

                # Calculate weights based on character length + 1
                weights = [len(t[0].strip()) + 1 if t[0] else 1 for t in tokens]
                total_weight = sum(weights)

                current_cursor = line_start
                formatted_words = []

                for idx, (word_text, _, _) in enumerate(tokens):
                    word_dur = (weights[idx] / total_weight) * total_duration
                    w_start = round(current_cursor, 3)
                    w_end = round(current_cursor + word_dur, 3)

                    # Ensure exact anchor alignment for the last word
                    if idx == len(tokens) - 1:
                        w_end = round(line_end, 3)

                    formatted_words.append(f"{word_text}({w_start:.3f})({w_end:.3f})")
                    current_cursor += word_dur

                processed_lines.append(singers.prefix(singer) + " ".join(formatted_words) + "nl")
            else:
                # If boundaries are missing, attach 'nl' marker if not already present
                if not re.search(r'(\\n\d+|n\d+|nl\d*)\s*$', stripped, re.IGNORECASE):
                    processed_lines.append(stripped + "nl")
                else:
                    processed_lines.append(stripped)

        # Preserve scroll position and update editor content
        scroll_pos = self.txt_lyrics_editor.yview()[0]

        updated_content = "\n".join(processed_lines)
        self.txt_lyrics_editor.delete("1.0", "end")
        self.txt_lyrics_editor.insert("1.0", updated_content)

        self.highlight_newline_tags()
        self.save_notepad_lyrics()

        self.txt_lyrics_editor.yview_moveto(scroll_pos)

    def play_active_line(self):
        """Seeks to line start and plays to line end (or loops if Repeat is enabled)."""
        if not self.parsed_lines or self.current_line_idx >= len(self.parsed_lines):
            return
        words = self.parsed_lines[self.current_line_idx]
        if words and isinstance(words[0]['start'], (int, float)) and isinstance(words[-1]['end'], (int, float)):
            self.playback_mode = "line"
            self.range_start_sec = float(words[0]['start'])
            self.range_end_sec = float(words[-1]['end'])
            self.player.set_time(int(self.range_start_sec * 1000))
            if not self.player.is_playing():
                self._play()
                self.btn_play.configure(text="⏸ Pause")

    def play_active_word(self):
        """Seeks to word start and plays to word end (or loops if Repeat is enabled)."""
        try:
            val_start = float(self.entry_start.get())
            val_end = float(self.entry_finish.get())
            self.playback_mode = "word"
            self.range_start_sec = val_start
            self.range_end_sec = val_end
            self.player.set_time(int(self.range_start_sec * 1000))
            if not self.player.is_playing():
                self._play()
                self.btn_play.configure(text="⏸ Pause")
        except (ValueError, TypeError):
            pass

    def jump_to_start_of_line(self):
        if not self.parsed_lines or self.current_line_idx >= len(self.parsed_lines):
            return
        words = self.parsed_lines[self.current_line_idx]
        if words and isinstance(words[0]['start'], (int, float)):
            self.player.set_time(int(words[0]['start'] * 1000))

    def jump_to_end_of_line(self):
        if not self.parsed_lines or self.current_line_idx >= len(self.parsed_lines):
            return
        words = self.parsed_lines[self.current_line_idx]
        if words and isinstance(words[-1]['end'], (int, float)):
            self.player.set_time(int(words[-1]['end'] * 1000))

    def jump_to_start_of_word(self):
        try:
            val = float(self.entry_start.get())
            self.player.set_time(int(val * 1000))
        except (ValueError, TypeError):
            pass

    def jump_to_end_of_word(self):
        try:
            val = float(self.entry_finish.get())
            self.player.set_time(int(val * 1000))
        except (ValueError, TypeError):
            pass

    def seek_relative(self, seconds_offset):
        """Steps playhead by seconds_offset. Auditions 100ms snippet if paused during fine 0.1s step."""
        curr_time = self.get_player_time()
        target_time = max(0.0, curr_time + seconds_offset)
        target_ms = int(target_time * 1000)

        is_fine_step = abs(abs(seconds_offset) - 0.1) < 0.01
        was_paused = not self.player.is_playing()

        self.player.set_time(target_ms)

        if is_fine_step and was_paused:
            self._play()
            self.btn_play.configure(text="⏸ Pause")
            self.after(100, lambda: self._play_snippet_and_pause(target_ms))

    def _play_snippet_and_pause(self, target_ms):
        self.player.pause()
        self.player.set_time(target_ms)
        self.btn_play.configure(text="▶ Play")

    def nudge_start_time(self, offset):
        """Nudges start time entry by offset (+/- 0.02s)."""
        try:
            curr = float(self.entry_start.get())
            new_val = max(0.0, curr + offset)
            self.entry_start.delete(0, "end")
            self.entry_start.insert(0, f"{new_val:.3f}")
            self.range_start_sec = new_val

            if self.playback_mode == "word" and self.player.is_playing():
                self.player.set_time(int(new_val * 1000))
        except ValueError:
            pass

    def nudge_finish_time(self, offset):
        """Nudges end time entry by offset (+/- 0.02s)."""
        try:
            curr = float(self.entry_finish.get())
            new_val = max(0.0, curr + offset)
            self.entry_finish.delete(0, "end")
            self.entry_finish.insert(0, f"{new_val:.3f}")
            self.range_end_sec = new_val
            self.last_word_end_time = new_val
        except ValueError:
            pass

    def set_bookmark_playhead(self):
        self.bookmarked_playhead_time = self.get_player_time()
        self.btn_ph_bookmark.configure(text=f"🔖 {self.bookmarked_playhead_time:.2f}s")

    def jump_to_bookmark(self):
        if self.bookmarked_playhead_time is not None:
            self.player.set_time(int(self.bookmarked_playhead_time * 1000))

    def set_start_current_time(self):
        """Populates Start Entry with active playhead time."""
        t = self.get_player_time()
        self.entry_start.delete(0, "end")
        self.entry_start.insert(0, f"{t:.3f}")
        self.range_start_sec = t

    def set_finish_current_time(self):
        """Populates End Entry with active playhead time."""
        t = self.get_player_time()
        self.entry_finish.delete(0, "end")
        self.entry_finish.insert(0, f"{t:.3f}")
        self.last_word_end_time = t
        self.range_end_sec = t

    def handle_save_action(self):
        """Routes save trigger to either line_change or save_word_timestamp depending on Line check status."""
        if self.var_line_mode.get():
            self.line_change()
        else:
            self.save_word_timestamp()

    def load_notepad_lyrics(self):
        """Populates the notepad text area and preserves scroll position if reloaded."""
        if not self.current_folder:
            return

        lyrics_path = os.path.join(self.current_folder, "applet_lyrics.txt")
        if not os.path.exists(lyrics_path):
            lyrics_path = os.path.join(self.current_folder, "filled_lyrics.txt")

        if os.path.exists(lyrics_path):
            try:
                # Capture current scroll fraction before updating
                scroll_pos = self.txt_lyrics_editor.yview()[0]

                with open(lyrics_path, "r", encoding="utf-8") as f:
                    content = f.read()
                
                self.txt_lyrics_editor.delete("1.0", "end")
                self.txt_lyrics_editor.insert("1.0", content)
                self._loaded_notepad = (self.current_folder, self.txt_lyrics_editor.get("1.0", "end-1c"))
                
                # Apply text highlights
                self.highlight_newline_tags()

                # Restore scroll position
                self.txt_lyrics_editor.yview_moveto(scroll_pos)
            except Exception as e:
                print(f"Failed to load lyrics into notepad: {e}")

    def has_unsaved_notepad(self):
        """True if the notepad was typed in since this song's lyrics were loaded or saved."""
        folder, text = getattr(self, "_loaded_notepad", (None, None))
        return folder == self.current_folder and self.txt_lyrics_editor.get("1.0", "end-1c") != text

    def refresh_notepad(self):
        """Public helper to manually/programmatically refresh the notepad UI while keeping scroll position."""
        self.load_notepad_lyrics()

    def highlight_newline_tags(self):
        """Highlights newline indicators like 'n1' or '\\n1' in vibrant color."""
        tk_text = self.txt_lyrics_editor._textbox
        
        tk_text.tag_config("nl_tag", foreground="#ff4757", background="#2f3542", font=("Consolas", 15, "bold"))
        tk_text.tag_remove("nl_tag", "1.0", "end")

        content = tk_text.get("1.0", "end-1c")
        
        pattern = r"(\\n\d+|n\d+|nl\d*)"
        for match in re.finditer(pattern, content):
            start_idx = f"1.0 + {match.start()} chars"
            end_idx = f"1.0 + {match.end()} chars"
            tk_text.tag_add("nl_tag", start_idx, end_idx)

        # Singer tags in the singer's colour
        style = lyric_style.load(self.current_folder or None)["singers"]
        for tag in singers.TAGS:
            tk_text.tag_config(f"singer_{tag}", foreground=style[tag]["color"], background="#2f3542")
            tk_text.tag_remove(f"singer_{tag}", "1.0", "end")
        for row, line in enumerate(content.splitlines(), 1):
            match = singers.TAG.match(line)
            if match:
                tk_text.tag_add(f"singer_{match[1].lower()}", f"{row}.0", f"{row}.{match.end()}")

    # ------------------------------------------------------------ singers
    def _notepad_rows(self):
        """-> (text lines, numbers of the text lines that hold a lyric line)"""
        rows = self.txt_lyrics_editor.get("1.0", "end-1c").split("\n")
        return rows, [i for i, row in enumerate(rows) if WORD_TOKEN.search(row)]

    def _save_rows(self, rows, line_idx):
        scroll = self.txt_lyrics_editor.yview()[0]
        self.txt_lyrics_editor.delete("1.0", "end")
        self.txt_lyrics_editor.insert("1.0", "\n".join(rows))
        self.save_notepad_lyrics()
        self.txt_lyrics_editor.yview_moveto(scroll)
        self.select_line(line_idx)

    def select_line(self, idx):
        labels = self.cbo_lines.cget("values")
        if 0 <= idx < len(labels):
            self.cbo_lines.set(labels[idx])
            self.on_line_selected(labels[idx])

    def tag_singer(self, tag):
        """Sets who sings the lines selected in the notepad, or else the current line."""
        rows, lyric_rows = self._notepad_rows()
        if not self.current_folder or not lyric_rows:
            return
        current = min(self.current_line_idx, len(lyric_rows) - 1)
        selected = self.txt_lyrics_editor._textbox.tag_ranges("sel")
        if selected:
            first, last = (tuple(map(int, str(i).split("."))) for i in selected[:2])
            end = last[0] - (last[1] == 0)      # selection ends before this line starts
            chosen = [i for i in lyric_rows if first[0] <= i + 1 <= end]
        else:
            chosen = [lyric_rows[current]]
        for i in chosen:
            rows[i] = singers.prefix(tag) + singers.split_tag(rows[i])[1]
        self._save_rows(rows, current)
        if not selected and self.var_let.get():
            self.advance_next_line()

    def _singer_counts(self):
        rows, lyric_rows = self._notepad_rows()
        tags = [singers.split_tag(rows[i])[0] for i in lyric_rows]
        return {t: tags.count(t) for t in (*singers.TAGS, None)}

    def open_move_singer(self):
        rows, lyric_rows = self._notepad_rows()
        if not self.current_folder or not lyric_rows:
            return
        first = last = None
        selected = self.txt_lyrics_editor._textbox.tag_ranges("sel")
        if selected:
            a, b = (tuple(map(int, str(i).split("."))) for i in selected[:2])
            chosen = [n for n, i in enumerate(lyric_rows, 1) if a[0] <= i + 1 <= b[0] - (b[1] == 0)]
            if chosen:
                first, last = chosen[0], chosen[-1]
        old = getattr(self, "move_dialog", None)
        if old and old.winfo_exists():
            old.destroy()
        folder = self.current_folder

        def move(*choice):
            if self.current_folder != folder:
                return "Another song was opened. Close this window and open it again.", {}
            return self.move_singer(*choice)
        self.move_dialog = MoveSingerDialog(self, self._singer_counts(), first, last, move)

    def move_singer(self, source, target, first=1, last=10 ** 6, keep_side=False):
        """Lines first..last of one singer go to another. -> (message, lines per singer)"""
        rows, lyric_rows = self._notepad_rows()
        before = self._singer_counts()
        chosen = [i for n, i in enumerate(lyric_rows, 1)
                  if first <= n <= last and singers.split_tag(rows[i])[0] == source]
        if source == target or not chosen:
            return "Nothing to move: choose another singer or other lines.", before
        for i in chosen:
            rows[i] = singers.prefix(target) + singers.split_tag(rows[i])[1]
        note = ""
        if keep_side and target:
            style = lyric_style.load(self.current_folder)
            side = style["singers"][source or "both"]["align"]
            if style["singers"][target]["align"] != side:
                if before[target]:
                    note = " They are on the side of the lines that singer already had."
                else:
                    style["singers"][target]["align"] = side
                    lyric_style.save_song(self.current_folder, style)
                    self.lyrics_settings.set_folder(self.current_folder)
        self._save_rows(rows, min(self.current_line_idx, len(lyric_rows) - 1))
        return f"{len(chosen)} lines moved and saved.{note}", self._singer_counts()

    def split_line(self):
        """Splits the current line before the selected word."""
        rows, lyric_rows = self._notepad_rows()
        labels = self.cbo_words.cget("values")
        if not self.current_folder or self.current_line_idx >= len(lyric_rows) or self.cbo_words.get() not in labels:
            return
        word = labels.index(self.cbo_words.get())
        if word == 0:
            messagebox.showinfo("Split line", "First choose the word that should start the new line.")
            return
        i = lyric_rows[self.current_line_idx]
        singer, text = singers.split_tag(rows[i])
        words = [m[0] for m in WORD_TOKEN.finditer(text)]
        if word >= len(words):
            return
        rows[i:i + 1] = [singers.prefix(singer) + " ".join(part) + "nl" for part in (words[:word], words[word:])]
        self._save_rows(rows, self.current_line_idx + 1)

    # ------------------------------------------------------------ lyrics settings
    def open_lyrics_settings(self):
        """Swaps the notepad for the lyrics settings (the button toggles)."""
        if not self.txt_lyrics_editor.winfo_manager():     # the notepad is hidden: already open
            self.close_lyrics_settings()
            return
        self.lyrics_settings.set_folder(self.current_folder)
        self.notepad_bar.pack_forget()
        self.txt_lyrics_editor.pack_forget()
        self.lyrics_settings.pack(fill="both", expand=True, padx=4, pady=4)
        self._notepad_height = self.notepad_frame.winfo_height()
        self.paned_window.paneconfigure(self.notepad_frame, height=max(self._notepad_height, 310))

    def close_lyrics_settings(self):
        self.lyrics_settings.pack_forget()
        self.paned_window.paneconfigure(self.notepad_frame, height=self._notepad_height)
        self.notepad_bar.pack(fill="x", padx=6, pady=(4, 2))
        self.txt_lyrics_editor.pack(fill="both", expand=True, padx=6, pady=(0, 6))

    def on_lyrics_style_changed(self):
        self.color_singer_buttons()
        self.highlight_newline_tags()
        self._export_and_attach_subtitles()
        if self.active_media_type.startswith("song_video") and not self.player.is_playing():
            self.after(300, self._show_paused_subtitles)

    def _show_paused_subtitles(self):
        """VLC only draws new subtitles while playing: play a silent moment, then pause again.
        Starts just before a slice, so that every line on screen comes back."""
        if self.player.is_playing():
            return
        cut = generate_ass.SLICE
        start = int((self.get_player_time() + 0.1) / cut) * cut    # +0.1: stay put when repeated
        self.player.audio_set_mute(True)
        self.player.set_time(max(0, int(start * 1000) - 20))
        self.player.play()

        def stop():
            if self.btn_play.cget("text") != "⏸ Pause":     # unless Play was pressed meanwhile
                self.player.set_pause(1)
            self.player.audio_set_mute(False)
        self.after(250, stop)

    def color_singer_buttons(self):
        style = lyric_style.load(self.current_folder or None)["singers"]
        for tag, btn in self.singer_buttons.items():
            if tag:
                btn.configure(fg_color=style[tag]["color"])

    def save_notepad_lyrics(self):
        """Saves top notepad content back to applet_lyrics.txt and reloads parsed timings."""
        if not self.current_folder:
            return

        content = self.txt_lyrics_editor.get("1.0", "end-1c")
        out_path = os.path.join(self.current_folder, "applet_lyrics.txt")

        with open(out_path, "w", encoding="utf-8") as f:
            f.write(content)

        # Sync parsed state with rest of app
        if hasattr(self, "on_applet_lyrics_reloaded"):
            self.on_applet_lyrics_reloaded(out_path)
        if hasattr(self, "_export_and_attach_subtitles"):
            self._export_and_attach_subtitles()

    def play_specific_media(self, media_key):
        """Switches video preview source and restores video view if hidden."""
        if media_key in ("song_video.mp4", "song_video_cut", "lyric", "karaoke", "vocals.wav"):
            if hasattr(self, 'notepad_frame') and self.notepad_frame.winfo_ismapped():
                self.notepad_frame.pack_forget()
                self.video_canvas.pack(fill="both", expand=True)

        if not self.current_folder:
            return

        folder_name = os.path.basename(self.current_folder.rstrip(os.sep))
        target_path = ""

        if media_key == "song_video.mp4":
            target_path = os.path.join(self.current_folder, "song_video.mp4")
        elif media_key in ("song_video_cut", "song_video_cut.mp4"):
            target_path = os.path.join(self.current_folder, "song_video_cut.mp4")
        elif media_key == "vocals.wav":
            target_path = os.path.join(self.current_folder, "vocals.wav")
        elif media_key == "lyric":
            target_path = os.path.join(self.current_folder, f"{folder_name}_lyric_video.mp4")
        elif media_key == "karaoke":
            target_path = self._karaoke_path()

        if os.path.exists(target_path):
            self.active_media_type = media_key
            self.load_media(target_path, is_audio_only=(media_key == "vocals.wav"))
    def _should_auto_balance(self, words, line_end_val):
        """
        Determines if word balancing should engage based on:
        1. Fill checkbox being checked.
        2. Any word missing numerical timestamps.
        3. End time being smaller than or equal to any preceding timestamp in the line.
        """
        if self.var_fill_mode.get():
            return True

        max_seen_time = -1.0
        
        for w in words:
            st = w.get('start')
            et = w.get('end')

            if not isinstance(st, (int, float)) or not isinstance(et, (int, float)):
                return True

            if st < max_seen_time or et < max_seen_time:
                return True
                
            max_seen_time = max(max_seen_time, st, et)

        last_end = words[-1]['end']
        if last_end < max_seen_time:
            return True

        return False

    def line_change(self):
        """Saves line timestamps and applies proportional word balancing if conditions are met."""
        if not self.parsed_lines or not self.current_folder:
            return

        try:
            line_start_val = float(self.entry_start.get().strip())
            line_end_val = float(self.entry_finish.get().strip())
        except ValueError:
            return

        words = self.parsed_lines[self.current_line_idx]
        if not words:
            return

        total_line_duration = line_end_val - line_start_val
        if total_line_duration <= 0:
            return

        if self._should_auto_balance(words, line_end_val):
            weighted_lengths = [len(w['word']) + 1 for w in words]
            total_weighted_len = sum(weighted_lengths)

            current_cursor = line_start_val
            for idx, w in enumerate(words):
                weight = weighted_lengths[idx]
                w_duration = (weight / total_weighted_len) * total_line_duration

                w['start'] = round(current_cursor, 3)
                w['end'] = round(current_cursor + w_duration, 3)
                current_cursor += w_duration
        else:
            words[0]['start'] = round(line_start_val, 3)
            words[-1]['end'] = round(line_end_val, 3)

        self._write_applet_lyrics_file()

        if self.var_let.get():
            self.advance_next_line()

    def save_word_timestamp(self):
        """Saves current word timestamp. If LET is checked, advances to next word."""
        if not self.parsed_lines or not self.current_folder:
            return

        try:
            start_val = float(self.entry_start.get().strip())
            end_val = float(self.entry_finish.get().strip())
        except ValueError:
            return

        words = self.parsed_lines[self.current_line_idx]
        word_text = self.cbo_words.get()
        values = self.cbo_words.cget("values")
        
        if word_text in values:
            w_idx = values.index(word_text)
            words[w_idx]['start'] = round(start_val, 3)
            words[w_idx]['end'] = round(end_val, 3)

            self._write_applet_lyrics_file()

            if self.var_let.get():
                self.advance_next_word()

    def _write_applet_lyrics_file(self):
        """Writes current parsed line/word timestamps back to applet_lyrics.txt and updates UI/notepad."""
        lines_output = []
        for line in self.parsed_lines:
            formatted_words = []
            for w in line:
                st = f"({w['start']:.3f})" if isinstance(w['start'], (int, float)) else "()"
                et = f"({w['end']:.3f})" if isinstance(w['end'], (int, float)) else "()"
                formatted_words.append(f"{w['word']}{st}{et}")
            tag = singers.prefix(getattr(line, "singer", None))
            lines_output.append(tag + " ".join(formatted_words) + "nl\n")

        out_path = os.path.join(self.current_folder, "applet_lyrics.txt")
        with open(out_path, "w", encoding="utf-8") as f:
            f.writelines(lines_output)

        self.load_notepad_lyrics()
        self._export_and_attach_subtitles()

    def advance_next_word(self):
        if self.entry_finish.get():
            try:
                self.last_word_end_time = float(self.entry_finish.get())
            except ValueError:
                pass

        values = self.cbo_words.cget("values")
        curr = self.cbo_words.get()
        
        if curr in values:
            idx = values.index(curr)
            if idx + 1 < len(values):
                self.cbo_words.set(values[idx + 1])
                self.on_word_selected(values[idx + 1])
            else:
                line_values = self.cbo_lines.cget("values")
                if self.current_line_idx + 1 < len(line_values):
                    self.cbo_lines.set(line_values[self.current_line_idx + 1])
                    self.on_line_selected(line_values[self.current_line_idx + 1])

            if self.var_let.get() and self.last_word_end_time > 0:
                self.entry_start.delete(0, "end")
                self.entry_start.insert(0, f"{round(self.last_word_end_time + 0.01, 3):.3f}")
                self.range_start_sec = round(self.last_word_end_time + 0.01, 3)

    def advance_prev_line(self):
        values = self.cbo_lines.cget("values")
        curr = self.cbo_lines.get()
        if curr in values:
            idx = values.index(curr)
            if idx - 1 >= 0:
                self.cbo_lines.set(values[idx - 1])
                self.on_line_selected(values[idx - 1])

    def advance_next_line(self):
        values = self.cbo_lines.cget("values")
        curr = self.cbo_lines.get()
        if curr in values:
            idx = values.index(curr)
            if idx + 1 < len(values):
                self.cbo_lines.set(values[idx + 1])
                self.on_line_selected(values[idx + 1])

    def set_folder(self, folder_path):
        from filled_lyrics_handler import FilledLyricsHandler
        self.current_folder = folder_path
        lyrics_file = os.path.join(self.current_folder, "applet_lyrics.txt")
        if not os.path.exists(lyrics_file):
            lyrics_file = os.path.join(self.current_folder, "filled_lyrics.txt")

        if os.path.exists(lyrics_file):
            self.parsed_lines = FilledLyricsHandler.parse_filled_lyrics(lyrics_file)
            self._populate_lines_combo()

        self.var_small_video.set(video_layout.is_small(folder_path))
        self.var_cut_bars.set(video_layout.cuts_bars(folder_path))
        self.lyrics_settings.set_folder(folder_path)
        self.color_singer_buttons()
        self.load_notepad_lyrics()
        self._check_media_availability_and_load_default()

    def parse_notepad_lyrics(self):
        """Reads content from txt_lyrics_editor text box and parses lines/timestamps."""
        raw_text = self.txt_lyrics_editor.get("1.0", "end-1c").strip()
        if not raw_text or not self.current_folder:
            return

        from filled_lyrics_handler import FilledLyricsHandler
        lyrics_path = os.path.join(self.current_folder, "applet_lyrics.txt")
        if os.path.exists(lyrics_path):
            self.parsed_lines = FilledLyricsHandler.parse_filled_lyrics(lyrics_path)
            self._populate_lines_combo()

    def _check_media_availability_and_load_default(self):
        if not self.current_folder:
            return

        folder_name = os.path.basename(self.current_folder.rstrip(os.sep))
        paths = {
            "song": os.path.join(self.current_folder, "song_video.mp4"),
            "cut": os.path.join(self.current_folder, "song_video_cut.mp4"),
            "lyric": os.path.join(self.current_folder, f"{folder_name}_lyric_video.mp4"),
            "karaoke": self._karaoke_path(),
            "vocals": os.path.join(self.current_folder, "vocals.wav")
        }

        btns = [
            (self.btn_media_song, paths["song"]),
            (self.btn_media_song_cut, paths["cut"]),
            (self.btn_media_lyric, paths["lyric"]),
            (self.btn_media_karaoke, paths["karaoke"]),
            (self.btn_media_vocals, paths["vocals"])
        ]

        for btn, path in btns:
            if os.path.exists(path):
                btn.configure(fg_color="#2ed573", hover_color="#26af5f", text_color="black")
            else:
                btn.configure(fg_color="#57606f", hover_color="#747d8c", text_color="white")

        if os.path.exists(paths["cut"]):      # the lyrics were cut with it
            self.play_specific_media("song_video_cut")
        elif os.path.exists(paths["song"]):
            self.play_specific_media("song_video.mp4")
        elif os.path.exists(paths["lyric"]):
            self.play_specific_media("lyric")
        elif os.path.exists(paths["karaoke"]):
            self.play_specific_media("karaoke")
        elif os.path.exists(paths["vocals"]):
            self.play_specific_media("vocals.wav")

    def on_applet_lyrics_reloaded(self, target_path):
        from filled_lyrics_handler import FilledLyricsHandler
        if os.path.exists(target_path):
            self.parsed_lines = FilledLyricsHandler.parse_filled_lyrics(target_path)
            self._populate_lines_combo()
            self.load_notepad_lyrics()

    def _export_and_attach_subtitles(self):
        if not self.parsed_lines or not self.current_folder:
            return

        ass_path = os.path.join(self.current_folder, "preview_lyrics.ass")
        generate_ass.build_ass_from_editor(self.parsed_lines, ass_path, for_vlc=True)

        # Rendered videos already have the lyrics burned in
        if not os.path.exists(ass_path) or self.active_media_type in ("lyric", "karaoke"):
            return

        formatted_ass_path = ass_path.replace("\\", "/")
        self.player.add_slave(vlc.MediaSlaveType.subtitle, f"file:///{formatted_ass_path}", True)
        self.after(200, self._force_subtitle_track)

    def _force_subtitle_track(self):
        spu_count = self.player.video_get_spu_count()
        if spu_count > 0:
            self.player.video_set_spu(1)

    def _karaoke_path(self):
        """finalize_karaoke.py writes karaoke_video.mp4; older songs used <name>_karaoke.mp4."""
        path = os.path.join(self.current_folder, "karaoke_video.mp4")
        if os.path.exists(path):
            return path
        name = os.path.basename(self.current_folder.rstrip(os.sep))
        return os.path.join(self.current_folder, f"{name}_karaoke.mp4")

    def release_media(self):
        """Closes the open file, so that it can be replaced"""
        self.player.stop()
        self.player.set_media(None)
        self.btn_play.configure(text="▶ Play")

    def _create_player(self, padding=None):
        """(Re)creates the VLC player. padding = video_layout.preview_padding() or None.
        VLC only honours the padding filter when the whole instance is created with it."""
        args = ["--quiet", "--no-video-title-show", "--vout=direct2d"]
        if padding:
            left, top, right, low, side, bottom = padding
            args += ["--avcodec-hw=none", "--video-filter=croppadd",
                     f"--croppadd-cropleft={left}", f"--croppadd-croptop={top}",
                     f"--croppadd-cropright={right}", f"--croppadd-cropbottom={low}",
                     f"--croppadd-paddleft={side}", f"--croppadd-paddright={side}",
                     f"--croppadd-paddbottom={bottom}"]

        old_player, old_instance = getattr(self, "player", None), getattr(self, "vlc_instance", None)
        if old_player:
            old_player.stop()
            old_player.release()
            old_instance.release()

        self.vlc_instance = vlc.Instance(*args)
        self.player = self.vlc_instance.media_player_new()
        self.player_padding = padding
        if old_player:
            self.player.audio_set_volume(int(self.slider_vol.get()))
            self.player.set_rate(float(self.cbo_speed.get().replace("x", "")))

    def change_video_layout(self):
        """Saves the layout for this song and reloads the preview at the same position."""
        if not self.current_folder:
            return
        video_layout.set_small(self.current_folder, self.var_small_video.get())
        video_layout.set_cut_bars(self.current_folder, self.var_cut_bars.get())
        if not self.active_media_type.startswith("song_video"):
            return  # rendered videos and audio look the same either way

        pending = getattr(self, "_layout_restore", None)
        if pending:  # toggled again mid-reload: keep the state from before the first toggle
            self.after_cancel(pending[0])
            position, was_playing = pending[1:]
        else:
            position, was_playing = self.player.get_time(), self.player.is_playing()
        self.play_specific_media(self.active_media_type)

        def restore():
            self._layout_restore = None
            if position > 0:
                self.player.set_time(position)
            if was_playing:
                self._play()
                self.btn_play.configure(text="⏸ Pause")
        self._layout_restore = (self.after(400, restore), position, was_playing)

    def load_media(self, file_path, is_audio_only=False):
        import sys
        self.player.stop()

        padding = None
        if self.active_media_type.startswith("song_video"):
            padding = video_layout.preview_padding(file_path)
        if padding != self.player_padding:
            self._create_player(padding)

        if is_audio_only:
            media = self.vlc_instance.media_new(file_path, ":audio-visual=visual", ":effect-list=spectrum")
        else:
            media = self.vlc_instance.media_new(file_path, ":audio-visual=none")

        self.player.set_media(media)
        if sys.platform.startswith("win"):
            self.player.set_hwnd(self.video_canvas.winfo_id())

        self._play()
        self.after(50, lambda: (self.player.pause(), self.btn_play.configure(text="▶ Play")))
        self.after(300, self._export_and_attach_subtitles)

    def _populate_lines_combo(self):
        if not self.parsed_lines:
            return

        line_labels = []
        for idx, line in enumerate(self.parsed_lines):
            line_str = " ".join([w['word'] for w in line[:4]])
            tag = getattr(line, "singer", None)
            line_labels.append(f"L{idx+1}{f' [{tag}]' if tag else ''}: {line_str}...")

        self.cbo_lines.configure(values=line_labels)
        self.cbo_lines.set(line_labels[0])
        self.on_line_selected(line_labels[0])

    def on_line_selected(self, selected_text):
        try:
            self.current_line_idx = int(re.match(r"L(\d+)", selected_text)[1]) - 1
            words = self.parsed_lines[self.current_line_idx]

            # Repeated words get a number, otherwise only the first could be selected
            word_labels, seen = [], {}
            for w in words:
                n = seen[w['word']] = seen.get(w['word'], 0) + 1
                word_labels.append(w['word'] if n == 1 else f"{w['word']} ({n})")
            self.cbo_words.configure(values=word_labels)
            if word_labels:
                self.cbo_words.set(word_labels[0])
                self.on_word_selected(word_labels[0])
        except (ValueError, IndexError, TypeError):
            pass

    def on_word_selected(self, word_text):
        try:
            words = self.parsed_lines[self.current_line_idx]
            values = self.cbo_words.cget("values")
            w_idx = values.index(word_text) if word_text in values else 0
            
            selected_w = words[w_idx]
            self.entry_start.delete(0, "end")
            self.entry_start.insert(0, str(selected_w['start']))

            self.entry_finish.delete(0, "end")
            self.entry_finish.insert(0, str(selected_w['end']))
        except (ValueError, IndexError):
            pass

    def on_speed_change(self, choice):
        speed = float(choice.replace("x", ""))
        self.player.set_rate(speed)

    def toggle_play(self):
        if self.player.is_playing():
            self.player.pause()
            self.btn_play.configure(text="▶ Play")
        else:
            self.playback_mode = "full"
            self._play()
            self.btn_play.configure(text="⏸ Pause")

    def on_seek(self, value):
        length = self.player.get_length()
        if length > 0:
            target_time = int((value / 1000.0) * length)
            self.player.set_time(target_time)

    def _play(self):
        """Plays with sound. Windows remembers a mute for the app, even after a restart."""
        self.player.audio_set_mute(False)
        self.player.play()

    def on_volume_change(self, value):
        self.player.audio_set_volume(int(value))

    def get_player_time(self):
        return max(0.0, self.player.get_time() / 1000.0)

    def _poll_player_position(self):
        if hasattr(self, "player") and self.player:
            current_ms = self.player.get_time()
            length_ms = self.player.get_length()

            if current_ms >= 0 and length_ms > 0:
                curr_sec = current_ms / 1000.0
                total_sec = length_ms / 1000.0

                self.lbl_time_str.configure(text=f"{curr_sec:.2f}s / {total_sec:.2f}s")

                pos = (current_ms / length_ms) * 1000.0
                self.slider_time.set(pos)

                if self.playback_mode in ("word", "line") and self.range_end_sec is not None:
                    if curr_sec >= self.range_end_sec:
                        if self.var_repeat.get():
                            self.player.set_time(int(self.range_start_sec * 1000))
                        else:
                            self.player.pause()
                            self.btn_play.configure(text="▶ Play")
                            self.playback_mode = "full"

                elif self.playback_mode == "full" and self.var_repeat.get():
                    if (length_ms - current_ms) < 200:
                        self.player.set_time(0)

                if self.var_stt.get() and self.parsed_lines:
                    self._update_stt_position(curr_sec)

        self.after(50, self._poll_player_position)

    def create_media_controls(self, parent):
        self.media_frame = ctk.CTkFrame(parent)
        self.media_frame.pack(fill="x", padx=5, pady=5)

        self.media_var = ctk.StringVar(value="vocals")
        
        self.btn_vocals = ctk.CTkRadioButton(self.media_frame, text="Vocals", variable=self.media_var, value="vocals", command=self.load_selected_media)
        self.btn_vocals.pack(side="left", padx=5)

        self.btn_karaoke = ctk.CTkRadioButton(self.media_frame, text="Karaoke", variable=self.media_var, value="karaoke", command=self.load_selected_media)
        self.btn_karaoke.pack(side="left", padx=5)

        self.btn_video = ctk.CTkRadioButton(self.media_frame, text="Song Video", variable=self.media_var, value="song_video", command=self.load_selected_media)
        self.btn_video.pack(side="left", padx=5)

        self.btn_video_cut = ctk.CTkRadioButton(self.media_frame, text="Song Video (Cut)", variable=self.media_var, value="song_video_cut", command=self.load_selected_media)
        self.btn_video_cut.pack(side="left", padx=5)

    def reload_notepad_lyrics(self):
        """Reloads applet_lyrics.txt into the notepad text area."""
        self.load_notepad_lyrics()

    def toggle_line_mode_ui(self):
        """Updates save button text depending on whether Line mode is toggled on."""
        if self.var_line_mode.get():
            self.btn_save_word.configure(text="SaveL")
        else:
            self.btn_save_word.configure(text="SaveW")

    def _update_stt_position(self, curr_sec):
        for l_idx, line in enumerate(self.parsed_lines):
            if not line:
                continue
            line_start = line[0]['start']
            line_end = line[-1]['end']

            if isinstance(line_start, (int, float)) and isinstance(line_end, (int, float)):
                if line_start <= curr_sec <= line_end:
                    if self.current_line_idx != l_idx:
                        line_vals = self.cbo_lines.cget("values")
                        if l_idx < len(line_vals):
                            self.cbo_lines.set(line_vals[l_idx])
                            self.on_line_selected(line_vals[l_idx])

                    for w_idx, word in enumerate(line):
                        if isinstance(word['start'], (int, float)) and isinstance(word['end'], (int, float)):
                            if word['start'] <= curr_sec <= word['end']:
                                word_vals = self.cbo_words.cget("values")
                                if w_idx < len(word_vals) and self.cbo_words.get() != word_vals[w_idx]:
                                    self.cbo_words.set(word_vals[w_idx])
                                    self.on_word_selected(word_vals[w_idx])
                                break
                    break