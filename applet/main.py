import os
import sys
import customtkinter as ctk
from tkinter import filedialog
from editor_panel import EditorPanel
from creator_panel import CreatorPanel
from lyrics_source_panel import LyricsSourcePanel

ICON = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "launcher", "karaoke.ico")
if sys.platform == "win32":     # its own taskbar button with our icon, instead of Python's
    import ctypes
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("KaraokeMaker.Applet")

ctk.set_appearance_mode("Dark")
ctk.set_default_color_theme("blue")


class KaraokeMakerApplet(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.title("Karaoke Maker")
        if os.path.exists(ICON):
            self.iconbitmap(ICON)
        self.geometry("1440x900")

        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=0, minsize=320)
        self.grid_columnconfigure(1, weight=1)

        self.selected_folder = ""

        # 1. Right Editor Panel
        self.right_panel = EditorPanel(self)
        self.right_panel.grid(
            row=0, column=1, sticky="nsew", padx=(0, 10), pady=10
        )

        # 2. Left Container Frame
        self.left_container = ctk.CTkFrame(self, fg_color="transparent")
        self.left_container.grid(row=0, column=0, sticky="nsew", padx=10, pady=10)

        # --- Top Global Folder Selector ---
        self.folder_frame = ctk.CTkFrame(self.left_container)
        self.folder_frame.pack(fill="x", pady=(0, 10))

        self.btn_browse = ctk.CTkButton(
            self.folder_frame, 
            text="📁 Select Song Folder", 
            command=self.browse_folder
        )
        self.btn_browse.pack(padx=10, pady=(10, 5), fill="x")

        self.lbl_folder = ctk.CTkLabel(
            self.folder_frame, 
            text="No folder selected", 
            wraplength=280, 
            text_color="gray"
        )
        self.lbl_folder.pack(padx=10, pady=(0, 10))

        # --- Sub-Tabs directly under Folder Selector ---
        self.left_tabs = ctk.CTkTabview(self.left_container)
        self.left_tabs.pack(fill="both", expand=True)

        tab_creator = self.left_tabs.add("Creator")
        tab_lyrics = self.left_tabs.add("Lyrics Sources")

        # Creator Panel inside Tab 1
        self.creator_panel = CreatorPanel(tab_creator)
        self.creator_panel.pack(fill="both", expand=True)

        # Lyrics Source Panel inside Tab 2
        self.lyrics_panel = LyricsSourcePanel(
            tab_lyrics,
            on_lyrics_updated_callback=self.right_panel.on_applet_lyrics_reloaded,
            on_settings_callback=self.right_panel.open_lyrics_settings,
            on_singers_callback=self.find_singers
        )
        self.lyrics_panel.pack(fill="both", expand=True)

    def find_singers(self, from_clipboard):
        """Tags who sings which line; the log is in the Creator tab."""
        self.left_tabs.set("Creator")
        self.creator_panel.find_singers(from_clipboard)

    def browse_folder(self):
        """Global folder picker for both Creator and Lyrics Sources."""
        folder = filedialog.askdirectory()
        if folder:
            self.set_song_folder(folder)

    def set_song_folder(self, folder_path):
        """Centralized method to set selected folder across all sub-panels."""
        if not folder_path or not os.path.isdir(folder_path):
            return

        self.selected_folder = folder_path

        # 1. Update UI Label
        folder_name = os.path.basename(folder_path)
        self.lbl_folder.configure(text=folder_name, text_color="white")

        # 2. Update Sub-Panels safely using actual initialized attribute names
        if hasattr(self, "creator_panel"):
            self.creator_panel.set_folder(folder_path)

        if hasattr(self, "right_panel"):
            self.right_panel.set_folder(folder_path)

        if hasattr(self, "lyrics_panel"):
            self.lyrics_panel.set_folder(folder_path)

    def get_player_time(self):
        return self.right_panel.get_player_time()


if __name__ == "__main__":
    app = KaraokeMakerApplet()
    app.mainloop()