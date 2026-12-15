import os
import tkinter as tk
import customtkinter as ctk

class ToolTip:
    def __init__(self, widget, text, offset_y=5):
        self.widget = widget
        self.text = text
        self.offset_y = offset_y
        self.tip_window = None

        self.widget.bind("<Enter>", self.show_tooltip)
        self.widget.bind("<Leave>", self.hide_tooltip)

    def show_tooltip(self, event=None):
        if self.tip_window or not self.text:
            return

        x = self.widget.winfo_rootx()
        y = self.widget.winfo_rooty() + self.widget.winfo_height() + self.offset_y

        self.tip_window = tw = tk.Toplevel(self.widget)
        tw.wm_overrideredirect(True)
        tw.wm_geometry(f"+{x}+{y}")

        label = tk.Label(
            tw,
            text=self.text,
            justify=tk.LEFT,
            background="#2d3436",
            foreground="#ffffff",
            relief=tk.SOLID,
            borderwidth=1,
            font=("Arial", 9, "normal"),
            padx=6,
            pady=3
        )
        label.pack(ipadx=1)

    def hide_tooltip(self, event=None):
        if self.tip_window:
            self.tip_window.destroy()
            self.tip_window = None


class LyricsNotepad(ctk.CTkFrame):
    def __init__(self, parent, on_fill_empty_callback=None, on_fill_lines_callback=None):
        super().__init__(parent)
        self.on_fill_empty_callback = on_fill_empty_callback
        self.on_fill_lines_callback = on_fill_lines_callback
        self.current_file_path = None

        # Header Frame
        self.header_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.header_frame.pack(fill="x", padx=5, pady=(5, 0))

        self.lbl_title = ctk.CTkLabel(self.header_frame, text="Lyrics Notepad", font=("Arial", 14, "bold"))
        self.lbl_title.pack(side="left", padx=5)

        # Refresh Button
        self.btn_refresh = ctk.CTkButton(
            self.header_frame,
            text="🔄 Refresh",
            width=70,
            fg_color="#3498db",
            hover_color="#2980b9",
            text_color="white",
            command=self.refresh_content
        )
        self.btn_refresh.pack(side="right", padx=2)
        ToolTip(self.btn_refresh, "Reload lyrics from applet_lyrics.txt while keeping scroll position")

        # Fill Lines Button
        self.btn_fill_lines = ctk.CTkButton(
            self.header_frame,
            text="⚡ Fill Lines",
            width=85,
            fg_color="#27ae60",
            hover_color="#2ecc71",
            text_color="white",
            command=self.handle_fill_lines
        )
        self.btn_fill_lines.pack(side="right", padx=2)
        ToolTip(self.btn_fill_lines, "Interpolate word timestamps proportionally based on word character length")

        # Add Empty Lyrics Button
        self.btn_empty_lyrics = ctk.CTkButton(
            self.header_frame,
            text="➕ Add Empty Lyrics",
            width=120,
            fg_color="#e67e22",
            hover_color="#d35400",
            text_color="white",
            command=self.handle_empty_lyrics
        )
        self.btn_empty_lyrics.pack(side="right", padx=2)
        ToolTip(self.btn_empty_lyrics, "Attach empty ()() timestamps to each word and add 'nl' markers")

        # Text Editor
        self.textbox = ctk.CTkTextbox(self, font=("Consolas", 12))
        self.textbox.pack(fill="both", expand=True, padx=5, pady=5)

    def handle_empty_lyrics(self):
        if self.on_fill_empty_callback:
            self.on_fill_empty_callback()

    def handle_fill_lines(self):
        if self.on_fill_lines_callback:
            self.on_fill_lines_callback()

    def set_file_path(self, path):
        self.current_file_path = path

    def refresh_content(self):
        """Reloads file content while holding exact scroll position."""
        if not self.current_file_path or not os.path.exists(self.current_file_path):
            return

        scroll_pos = self.textbox.yview()[0]

        try:
            with open(self.current_file_path, "r", encoding="utf-8") as f:
                content = f.read()

            self.textbox.delete("1.0", "end")
            self.textbox.insert("1.0", content)
            self.textbox.yview_moveto(scroll_pos)
        except Exception as e:
            print(f"Failed to refresh notepad: {e}")