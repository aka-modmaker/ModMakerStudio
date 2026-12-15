"""Session-scoped NF ID action. Construction does not add any visible controls."""
from __future__ import annotations

import re
import tkinter as tk
from tkinter import ttk, messagebox

DEFAULT_PATTERN = "MY_focus_001"


def parse_id_pattern(pattern):
    """'aka_focus_01' -> ('aka_focus_', 2, 1). Without trailing digits the number is two digits from 01."""
    pattern = pattern.strip()
    match = re.fullmatch(r"(.*?)(\d+)", pattern)
    if match:
        return match[1], len(match[2]), int(match[2])
    return pattern, 2, 1


def next_focus_id(pattern, used):
    """Next free ID in the pattern: one after the highest number already used with that prefix."""
    prefix, width, start = parse_id_pattern(pattern)
    numbers = [int(m[1]) for value in used if (m := re.fullmatch(re.escape(prefix) + r"(\d+)", value))]
    number = max([start - 1, *numbers]) + 1
    while f"{prefix}{number:0{width}d}" in used:
        number += 1
    return f"{prefix}{number:0{width}d}"


class NFAutoIdFeature:
    def __init__(self, app):
        self.app = app
        self.unlocked = False
        self.button = None
        self.pattern = tk.StringVar(master=app, value=self._saved_pattern())

    def _saved_pattern(self):
        settings = getattr(self.app, "settings", None)
        value = settings.get("nf_id_pattern") if isinstance(settings, dict) else None
        return value if isinstance(value, str) and value.strip() else DEFAULT_PATTERN

    def unlock(self):
        if self.unlocked:
            return False
        frame = ttk.Frame(self.app.ent_id.master)
        frame.grid(row=5, column=0, columnspan=2, sticky="ew", padx=4, pady=(6, 0))
        ttk.Label(frame, text="IDの形式（例 aka_focus_01）").pack(side=tk.LEFT)
        entry = ttk.Entry(frame, textvariable=self.pattern, width=18)
        entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=4)
        # Own row: next to the pattern field the button got clipped in the narrow NF pane.
        button = ttk.Button(self.app.ent_id.master, text="IDを自動生成", command=self.generate)
        button.grid(row=6, column=0, columnspan=2, sticky="ew", padx=4, pady=(4, 0))
        entry.bind("<FocusOut>", lambda _e: self._store_pattern())
        entry.bind("<Return>", lambda _e: (self.generate(), "break")[1])
        self.button = button
        self.unlocked = True
        return True

    def _store_pattern(self):
        settings = getattr(self.app, "settings", None)
        if not isinstance(settings, dict):
            return
        settings["nf_id_pattern"] = self.pattern.get().strip() or DEFAULT_PATTERN
        try:
            import remake_support
            remake_support.save_settings(settings)
        except (ImportError, OSError):
            pass

    def next_id(self, current=""):
        used = {row["id"].strip() for row in self.app.focuses
                if isinstance(row, dict) and isinstance(row.get("id"), str)}
        if current.strip():
            used.add(current.strip())
        return next_focus_id(self.pattern.get() or DEFAULT_PATTERN, used)

    def fill_if_empty(self):
        """Used for new NF forms: put the next ID in an empty ID field."""
        if not self.unlocked or self.app.ent_id.get().strip():
            return None
        candidate = self.next_id()
        self.app.ent_id.insert(0, candidate)
        return candidate

    def generate(self):
        if not self.unlocked:
            return None
        pattern = self.pattern.get().strip()
        if not pattern or not re.fullmatch(r"[A-Za-z0-9_.\-]+", pattern):
            messagebox.showwarning("NFのID生成", "IDの形式は英数字と _ . - で入力してください（例 aka_focus_01）。",
                                   parent=self.app.ent_id.winfo_toplevel())
            return None
        self._store_pattern()
        current = self.app.ent_id.get()
        candidate = self.next_id(current)
        if current.strip():
            accepted = messagebox.askyesnocancel("NFのID生成",
                f"現在のID「{current}」を「{candidate}」に置き換えますか？",
                parent=self.app.ent_id.winfo_toplevel())
            if accepted is not True:
                return None
        self.app.ent_id.delete(0, "end")
        self.app.ent_id.insert(0, candidate)
        status = getattr(self.app, "set_status", None)
        if callable(status):
            status(f"NFのIDを生成しました: {candidate}")
        return candidate
