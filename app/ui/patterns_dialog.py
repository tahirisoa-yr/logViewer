"""Boîte de dialogue de gestion des motifs Regex personnalisés."""

from __future__ import annotations

import re
import tkinter as tk
from tkinter import colorchooser, messagebox, ttk
from typing import Any, Callable

from app.config import DEFAULT_PATTERN_COLOR


class PatternsDialog(tk.Toplevel):
    """Permet d'ajouter et supprimer des motifs Regex de coloration."""

    def __init__(
        self,
        master: tk.Misc,
        patterns: list[dict[str, Any]],
        on_change: Callable[[list[dict[str, Any]]], None],
        bg: str = "#1e1e1e",
    ) -> None:
        super().__init__(master)
        self.title("Motifs Regex personnalisés")
        self.transient(master)
        self.resizable(False, False)
        self.configure(bg=bg)
        self.patterns: list[dict[str, Any]] = [dict(item) for item in patterns]
        self._on_change = on_change

        self.pattern_var = tk.StringVar()
        self.color_var = tk.StringVar(value=DEFAULT_PATTERN_COLOR)
        self.case_var = tk.BooleanVar(value=False)

        self._build_ui()
        self._refresh_tree()
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.bind("<Escape>", lambda _e: self.close())
        self.grab_set()

    def _build_ui(self) -> None:
        container = ttk.Frame(self, padding=12)
        container.pack(fill="both", expand=True)

        columns = ("pattern", "color", "case")
        self.tree = ttk.Treeview(
            container,
            columns=columns,
            show="headings",
            height=8,
            selectmode="browse",
        )
        self.tree.heading("pattern", text="Motif Regex")
        self.tree.heading("color", text="Couleur")
        self.tree.heading("case", text="Casse")
        self.tree.column("pattern", width=260, anchor="w")
        self.tree.column("color", width=90, anchor="center")
        self.tree.column("case", width=70, anchor="center")
        self.tree.grid(row=0, column=0, columnspan=4, sticky="ew", pady=(0, 10))

        ttk.Label(container, text="Motif :").grid(
            row=1, column=0, sticky="w", padx=(0, 6), pady=4
        )
        self.pattern_entry = ttk.Entry(
            container, textvariable=self.pattern_var, width=34
        )
        self.pattern_entry.grid(row=1, column=1, columnspan=3, sticky="ew", pady=4)

        ttk.Label(container, text="Couleur :").grid(
            row=2, column=0, sticky="w", padx=(0, 6), pady=4
        )
        self.color_entry = ttk.Entry(
            container, textvariable=self.color_var, width=12
        )
        self.color_entry.grid(row=2, column=1, sticky="w", pady=4)
        ttk.Button(
            container,
            text="Choisir…",
            command=self._choose_color,
            takefocus=False,
        ).grid(row=2, column=2, sticky="w", padx=(6, 0), pady=4)
        ttk.Checkbutton(
            container,
            text="Sensible à la casse",
            variable=self.case_var,
        ).grid(row=2, column=3, sticky="w", padx=(12, 0), pady=4)

        buttons = ttk.Frame(container)
        buttons.grid(row=3, column=0, columnspan=4, sticky="ew", pady=(10, 0))
        ttk.Button(
            buttons, text="Ajouter", command=self._add_pattern, takefocus=False
        ).pack(side="left")
        ttk.Button(
            buttons, text="Supprimer la sélection", command=self._delete_pattern, takefocus=False
        ).pack(side="left", padx=(6, 0))
        ttk.Button(
            buttons, text="Fermer", command=self.close, takefocus=False
        ).pack(side="right")

    def _refresh_tree(self) -> None:
        for item in self.tree.get_children():
            self.tree.delete(item)
        for index, item in enumerate(self.patterns):
            self.tree.insert(
                "",
                "end",
                iid=str(index),
                values=(
                    item.get("pattern", ""),
                    item.get("color", DEFAULT_PATTERN_COLOR),
                    "Oui" if item.get("case_sensitive") else "Non",
                ),
            )

    def _choose_color(self) -> None:
        current = self.color_var.get().strip() or DEFAULT_PATTERN_COLOR
        try:
            _rgb, chosen = colorchooser.askcolor(
                initialcolor=current, parent=self, title="Couleur du motif"
            )
        except tk.TclError:
            chosen = None
        if chosen:
            self.color_var.set(chosen)

    def _notify_change(self) -> None:
        self._on_change([dict(item) for item in self.patterns])

    def _add_pattern(self) -> None:
        pattern = self.pattern_var.get()
        if not pattern.strip():
            messagebox.showerror(
                "Motif invalide", "Le motif ne peut pas être vide.", parent=self
            )
            return
        flags = 0 if self.case_var.get() else re.IGNORECASE
        try:
            re.compile(pattern, flags)
        except re.error as exc:
            messagebox.showerror(
                "Motif invalide",
                f"Expression régulière invalide :\n{exc}",
                parent=self,
            )
            return
        color = self.color_var.get().strip() or DEFAULT_PATTERN_COLOR
        try:
            self.winfo_rgb(color)
        except tk.TclError:
            messagebox.showerror(
                "Couleur invalide",
                f"Couleur non reconnue : {color}",
                parent=self,
            )
            return
        self.patterns.append(
            {
                "pattern": pattern,
                "color": color,
                "case_sensitive": bool(self.case_var.get()),
            }
        )
        self.pattern_var.set("")
        self._refresh_tree()
        self._notify_change()

    def _delete_pattern(self) -> None:
        selection = self.tree.selection()
        if not selection:
            return
        indices = sorted((int(item) for item in selection), reverse=True)
        for index in indices:
            if 0 <= index < len(self.patterns):
                del self.patterns[index]
        self._refresh_tree()
        self._notify_change()

    def close(self) -> None:
        try:
            self.grab_release()
        except tk.TclError:
            pass
        try:
            self.destroy()
        except tk.TclError:
            pass
