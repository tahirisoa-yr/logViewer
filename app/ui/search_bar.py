"""Barre de recherche et de filtrage des lignes de log."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Callable

from app.core.log_filter import LogFilter

# (libellé affiché, clé interne)
LEVEL_CHOICES: tuple[tuple[str, str], ...] = (
    ("Tous les niveaux", "all"),
    ("Erreurs uniquement", "errors"),
    ("Avertissements uniquement", "warnings"),
    ("CRITICAL", "CRITICAL"),
    ("ERROR", "ERROR"),
    ("WARNING", "WARNING"),
    ("INFO", "INFO"),
    ("DEBUG", "DEBUG"),
    ("TRACE", "TRACE"),
)
_LABEL_BY_KEY = {key: label for label, key in LEVEL_CHOICES}
_KEY_BY_LABEL = {label: key for label, key in LEVEL_CHOICES}


class SearchBar(ttk.Frame):
    """Widget de recherche : texte, casse, regex, niveau et réinitialisation."""

    def __init__(
        self,
        master: tk.Misc,
        on_change: Callable[[LogFilter], None],
    ) -> None:
        super().__init__(master, style="Toolbar.TFrame", padding=(8, 4))
        self._on_change = on_change
        self._loading = False

        self.text_var = tk.StringVar()
        self.case_var = tk.BooleanVar(value=False)
        self.regex_var = tk.BooleanVar(value=False)
        self.level_var = tk.StringVar(value=_LABEL_BY_KEY["all"])

        ttk.Label(self, text="Recherche :", style="Toolbar.TLabel").pack(
            side="left", padx=(0, 4)
        )
        self.entry = ttk.Entry(self, textvariable=self.text_var, width=32)
        self.entry.pack(side="left", padx=(0, 8), fill="x", expand=True)

        self.case_check = ttk.Checkbutton(
            self,
            text="Casse",
            variable=self.case_var,
            command=self._notify,
            style="Toolbar.TCheckbutton",
        )
        self.case_check.pack(side="left", padx=(0, 4))

        self.regex_check = ttk.Checkbutton(
            self,
            text="Regex",
            variable=self.regex_var,
            command=self._notify,
            style="Toolbar.TCheckbutton",
        )
        self.regex_check.pack(side="left", padx=(0, 8))

        ttk.Label(self, text="Niveau :", style="Toolbar.TLabel").pack(
            side="left", padx=(0, 4)
        )
        self.level_combo = ttk.Combobox(
            self,
            textvariable=self.level_var,
            values=[label for label, _ in LEVEL_CHOICES],
            state="readonly",
            width=24,
        )
        self.level_combo.pack(side="left", padx=(0, 8))
        self.level_combo.bind("<<ComboboxSelected>>", lambda _e: self._notify())

        self.clear_button = ttk.Button(
            self, text="Effacer", command=self.reset, takefocus=False
        )
        self.clear_button.pack(side="left")

        self.text_var.trace_add("write", lambda *_args: self._notify())
        self.entry.bind("<Escape>", lambda _e: self.reset())

    def get_filter(self) -> LogFilter:
        """Construit un :class:`LogFilter` à partir des contrôles."""
        key = _KEY_BY_LABEL.get(self.level_var.get(), "all")
        errors_only = key == "errors"
        warnings_only = key == "warnings"
        levels = {key} if key not in ("all", "errors", "warnings") else None
        return LogFilter(
            search_text=self.text_var.get(),
            case_sensitive=bool(self.case_var.get()),
            levels=levels,
            errors_only=errors_only,
            warnings_only=warnings_only,
            use_regex=bool(self.regex_var.get()),
        )

    def set_filter(self, log_filter: LogFilter) -> None:
        """Synchronise les contrôles avec un filtre existant sans notifier."""
        self._loading = True
        try:
            self.text_var.set(log_filter.search_text)
            self.case_var.set(log_filter.case_sensitive)
            self.regex_var.set(log_filter.use_regex)
            if log_filter.errors_only:
                key = "errors"
            elif log_filter.warnings_only:
                key = "warnings"
            elif log_filter.levels:
                key = next(iter(log_filter.levels))
                if key not in _LABEL_BY_KEY:
                    key = "all"
            else:
                key = "all"
            self.level_var.set(_LABEL_BY_KEY.get(key, _LABEL_BY_KEY["all"]))
        finally:
            self._loading = False

    def reset(self) -> None:
        """Réinitialise tous les critères de recherche."""
        self._loading = True
        try:
            self.text_var.set("")
            self.case_var.set(False)
            self.regex_var.set(False)
            self.level_var.set(_LABEL_BY_KEY["all"])
        finally:
            self._loading = False
        self._notify()

    def focus_entry(self) -> None:
        """Donne le focus au champ de recherche."""
        self.entry.focus_set()
        self.entry.select_range(0, "end")

    def _notify(self) -> None:
        if self._loading:
            return
        self._on_change(self.get_filter())
