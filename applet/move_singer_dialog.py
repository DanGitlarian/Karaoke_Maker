"""Moves all lines of one singer, or a range of them, to another singer."""
import customtkinter as ctk

NAMES = {"1": "Singer 1", "2": "Singer 2", "3": "Singer 3", "4": "Singer 4",
         "both": "Both", "side": "Side", None: "None (lead)"}


class MoveSingerDialog(ctk.CTkToplevel):
    def __init__(self, parent, counts, first, last, on_move):
        """counts: {tag: lines}. first/last: line numbers to start with, or None for all lines.
        on_move(source, target, first, last, keep_side) -> message"""
        super().__init__(parent)
        self.title("Move lines to another singer")
        self.resizable(False, False)
        self.transient(parent.winfo_toplevel())
        self.on_move = on_move
        self.sources = {f"{NAMES[t]}: {n} lines": t for t, n in counts.items() if n}
        self.targets = {name: t for t, name in NAMES.items()}

        grid = ctk.CTkFrame(self, fg_color="transparent")
        grid.pack(padx=16, pady=(14, 4))
        label = lambda row, text: ctk.CTkLabel(grid, text=text).grid(row=row, column=0, sticky="w", padx=(0, 10), pady=4)
        label(0, "Lines of")
        self.cbo_from = ctk.CTkOptionMenu(grid, values=list(self.sources), width=190)
        self.cbo_from.grid(row=0, column=1, sticky="w")
        label(1, "become")
        self.cbo_to = ctk.CTkOptionMenu(grid, values=list(self.targets), width=190)
        self.cbo_to.set(NAMES["4"])
        self.cbo_to.grid(row=1, column=1, sticky="w")

        label(2, "Which lines")
        box = ctk.CTkFrame(grid, fg_color="transparent")
        box.grid(row=2, column=1, sticky="w")
        self.ent_first, self.ent_last = (ctk.CTkEntry(box, width=52, justify="center") for _ in range(2))
        self.ent_first.pack(side="left")
        ctk.CTkLabel(box, text=" to ").pack(side="left")
        self.ent_last.pack(side="left")
        ctk.CTkLabel(grid, text="Line numbers as in the L1, L2... list. Empty = all lines.",
                     font=("Arial", 11), text_color="gray").grid(row=3, column=0, columnspan=2, sticky="w")
        if first:
            self.ent_first.insert(0, str(first))
            self.ent_last.insert(0, str(last))

        self.var_side = ctk.BooleanVar(value=True)
        ctk.CTkCheckBox(self, text="Keep them on the same side of the screen", variable=self.var_side,
                        checkbox_width=18, checkbox_height=18).pack(anchor="w", padx=16, pady=6)
        self.lbl_result = ctk.CTkLabel(self, text="", wraplength=300, justify="left")
        self.lbl_result.pack(anchor="w", padx=16)
        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.pack(fill="x", padx=16, pady=(4, 14))
        self.btn_move = ctk.CTkButton(bar, text="Move lines", width=130, fg_color="#27ae60", hover_color="#2ecc71",
                                      command=self.move)
        self.btn_move.pack(side="left")
        ctk.CTkButton(bar, text="Close", width=90, fg_color="#57606f", command=self.destroy).pack(side="right")
        self.after(100, self.lift)

    def move(self):
        try:
            first = int(self.ent_first.get().strip() or 1)
            last = int(self.ent_last.get().strip() or 10 ** 6)
        except ValueError:
            self.lbl_result.configure(text="Use whole numbers for the lines, or leave them empty.")
            return
        message, counts = self.on_move(self.sources.get(self.cbo_from.get()), self.targets[self.cbo_to.get()],
                                       first, last, self.var_side.get())
        self.sources = {f"{NAMES[t]}: {n} lines": t for t, n in counts.items() if n}
        self.cbo_from.configure(values=list(self.sources))
        self.cbo_from.set(next(iter(self.sources), ""))
        self.lbl_result.configure(text=message)
