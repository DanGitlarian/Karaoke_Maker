"""Lyrics settings: takes the place of the notepad and changes how lyrics look for a song."""
import tkinter.font as tkfont
from tkinter import colorchooser, messagebox

import customtkinter as ctk

import lyric_style
from ui_components import ToolTip

FONTS = ["Arial", "Arial Black", "Arial Rounded MT Bold", "Bahnschrift", "Calibri", "Candara", "Century Gothic",
         "Comic Sans MS", "Cooper Black", "Franklin Gothic Medium", "Georgia", "Impact", "Segoe UI", "Tahoma",
         "Times New Roman", "Trebuchet MS", "Verdana"]
SINGER_NAMES = {"1": "Singer 1", "2": "Singer 2", "3": "Singer 3", "4": "Singer 4",
                "both": "Lead / together", "side": "Inserts [side]"}


class LyricsSettingsPanel(ctk.CTkScrollableFrame):
    def __init__(self, parent, on_change, on_close):
        """on_change() is called after each saved change, to refresh the preview"""
        super().__init__(parent, fg_color="transparent")
        self.on_change, self.on_close = on_change, on_close
        self.folder = ""
        self.style = lyric_style.load()
        self._pending = None
        self._refreshers = []

        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.pack(fill="x", pady=(0, 4))
        ctk.CTkLabel(bar, text="Lyrics settings", font=("Arial", 13, "bold")).pack(side="left", padx=4)
        ctk.CTkButton(bar, text="✕ Back to notepad", width=130, height=26, fg_color="#57606f",
                      command=self.close).pack(side="right", padx=3)
        b = ctk.CTkButton(bar, text="Use for all songs", width=120, height=26, command=self._save_default)
        b.pack(side="right", padx=3)
        ToolTip(b, "Makes these settings the default. Songs with their own settings keep those.")
        b = ctk.CTkButton(bar, text="Reset this song", width=110, height=26, fg_color="#b33939",
                          hover_color="#8e2c2c", command=self._reset)
        b.pack(side="right", padx=3)
        ToolTip(b, "Back to your defaults")

        cols = ctk.CTkFrame(self, fg_color="transparent")
        cols.pack(fill="both", expand=True)
        text, color, timing, people = (self._column(cols, t) for t in ("Text", "Colours", "Timing", "Singers"))

        row = self._row(text, "Font")
        installed = set(tkfont.families())
        self.cbo_font = ctk.CTkComboBox(row, values=[f for f in FONTS if f in installed], width=150, height=26,
                                        command=lambda v: self._set("font", v))
        self.cbo_font.pack(side="right")
        self.cbo_font.bind("<Return>", lambda e: self._set("font", self.cbo_font.get().strip() or "Arial"))
        self._refreshers.append(lambda: self.cbo_font.set(self.style["font"]))
        ToolTip(self.cbo_font, "Pick one, or type the name of any installed font and press Enter")
        self._stepper(text, "Size", "size", 5, 25, 120, "{:.0f}")
        self._stepper(text, "Outline", "outline", 1, 0, 10, "{:.0f}")
        self._stepper(text, "Height on screen", "bottom", 20, 0, 900, "{:.0f}",
                      "Distance from the bottom edge. The full picture height is 1080.")

        self._swatch(color, "Not sung yet", lambda: self.style["waiting"], self._set_main_color,
                     "Main text colour. Also used for the lead singer / together lines.")
        self._swatch(color, "Already sung", lambda: self.style["sung"], lambda c: self._set("sung", c))
        self._swatch(color, "Outline", lambda: self.style["outline_color"], lambda c: self._set("outline_color", c))

        self._stepper(timing, "Shift lyrics (s)", "shift", 0.05, -5, 5, "{:+.2f}",
                      "Minus shows the lyrics earlier, plus later. Only what is shown moves:\n"
                      "the word times in applet_lyrics.txt stay as they are.")
        self._stepper(timing, "Show line before (s)", "lead_in", 0.5, 0, 10, "{:.1f}",
                      "How long before it is sung a line takes its place, after a pause")

        self.var_singers = ctk.BooleanVar(value=True)
        chk = ctk.CTkCheckBox(people, text="Separate singers", variable=self.var_singers, height=20,
                              checkbox_width=18, checkbox_height=18,
                              command=lambda: self._set("use_singers", self.var_singers.get()))
        chk.pack(anchor="w", pady=(0, 3))
        ToolTip(chk, "Off: all lines in the middle in one colour, tags are ignored")
        self._refreshers.append(lambda: self.var_singers.set(self.style["use_singers"]))
        for tag, name in SINGER_NAMES.items():
            self._singer(people, tag, name)

    # ------------------------------------------------------------ building blocks
    def _column(self, parent, title):
        col = ctk.CTkFrame(parent, fg_color="#2b2b2b")
        col.pack(side="left", fill="both", expand=True, padx=3)
        ctk.CTkLabel(col, text=title, font=("Arial", 12, "bold"), height=20).pack(anchor="w", padx=8, pady=(4, 2))
        inner = ctk.CTkFrame(col, fg_color="transparent")
        inner.pack(fill="both", expand=True, padx=8, pady=(0, 6))
        return inner

    def _row(self, parent, label):
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", pady=2)
        ctk.CTkLabel(row, text=label, font=("Arial", 11), height=24).pack(side="left", padx=(0, 6))
        return row

    def _stepper(self, parent, label, key, step, low, high, fmt, tip=None):
        row = self._row(parent, label)
        box = ctk.CTkFrame(row, fg_color="transparent")
        box.pack(side="right")

        def change(value):
            self._set(key, type(self.style[key])(round(min(high, max(low, value)), 2)))

        def typed(_event=None):
            try:
                value = float(entry.get().replace(",", "."))
            except ValueError:
                value = self.style[key]
            if fmt.format(value) != fmt.format(self.style[key]):
                change(value)
            else:
                show()

        def show():
            entry.delete(0, "end")
            entry.insert(0, fmt.format(self.style[key]))

        ctk.CTkButton(box, text="−", width=26, height=24, fg_color="#57606f",
                      command=lambda: change(self.style[key] - step)).pack(side="left")
        entry = ctk.CTkEntry(box, width=52, height=24, justify="center")
        entry.pack(side="left", padx=2)
        entry.bind("<Return>", typed)
        entry.bind("<FocusOut>", typed)
        ctk.CTkButton(box, text="+", width=26, height=24, fg_color="#57606f",
                      command=lambda: change(self.style[key] + step)).pack(side="left")
        self._refreshers.append(show)
        if tip:
            ToolTip(entry, tip)

    def _color_button(self, parent, get, set_, title):
        def pick():
            chosen = colorchooser.askcolor(get(), title=title, parent=self.winfo_toplevel())[1]
            if chosen:
                set_(chosen.upper())
        btn = ctk.CTkButton(parent, text="", width=44, height=22, border_width=1, border_color="#888", command=pick)
        self._refreshers.append(lambda: btn.configure(fg_color=get(), hover_color=get()))
        return btn

    def _swatch(self, parent, label, get, set_, tip=None):
        btn = self._color_button(self._row(parent, label), get, set_, label)
        btn.pack(side="right")
        if tip:
            ToolTip(btn, tip)

    def _singer(self, parent, tag, name):
        row = self._row(parent, name)
        side = ctk.CTkSegmentedButton(row, values=["Left", "Middle", "Right"], height=22, font=("Arial", 10),
                                      command=lambda v: self._set_singer(tag, align=v.lower().replace("middle", "center")))
        side.pack(side="right")
        self._refreshers.append(lambda: side.set(
            self.style["singers"][tag]["align"].replace("center", "middle").capitalize()))
        self._color_button(row, lambda: self.style["singers"][tag]["color"],
                           lambda c: self._set_singer(tag, color=c), name).pack(side="right", padx=5)

    # ------------------------------------------------------------ changes
    def _set(self, key, value):
        self.style[key] = value
        self._changed()

    def _set_main_color(self, color):
        # Lead lines follow the main colour unless they were given their own
        if self.style["singers"]["both"]["color"] == self.style["waiting"]:
            self.style["singers"]["both"]["color"] = color
        self._set("waiting", color)

    def _set_singer(self, tag, **look):
        self.style["singers"][tag].update(look)
        self._changed()

    def _changed(self):
        self.show_values()
        if self._pending:
            self.after_cancel(self._pending)
        self._pending = self.after(250, self._apply)    # one refresh for quick repeated clicks

    def _apply(self):
        if self._pending:
            self.after_cancel(self._pending)
            self._pending = None
            if self.folder:
                lyric_style.save_song(self.folder, self.style)
                self.on_change()

    def _save_default(self):
        self._apply()
        if messagebox.askyesno("Lyrics settings", "Use these settings for all songs that don't have their own?"):
            lyric_style.save_default(self.style)
            if self.folder:
                lyric_style.reset_song(self.folder)     # it follows the defaults from now on

    def _reset(self):
        if self._pending:
            self.after_cancel(self._pending)
            self._pending = None
        if self.folder:
            lyric_style.reset_song(self.folder)
        self.set_folder(self.folder)
        self.on_change()

    def set_folder(self, folder):
        self._apply()       # unsaved changes belong to the previous song
        self.folder = folder
        self.style = lyric_style.load(folder or None)
        self.show_values()

    def show_values(self):
        for refresh in self._refreshers:
            refresh()

    def close(self):
        self._apply()
        self.on_close()
