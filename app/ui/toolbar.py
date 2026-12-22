"""Barre d'outils principale de l'application."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Callable


class Toolbar(ttk.Frame):
    """Contient les commandes de lecture et d'ouverture des fichiers."""

    def __init__(
        self,
        master: tk.Misc,
        *,
        on_open: Callable[[], None],
        on_pause: Callable[[], None],
        on_resume: Callable[[], None],
        on_clear: Callable[[], None],
        on_reload: Callable[[], None],
        on_close_tab: Callable[[], None],
        on_auto_scroll: Callable[[], None],
        auto_scroll_var: tk.BooleanVar,
    ) -> None:
        super().__init__(master, style="Toolbar.TFrame", padding=(8, 4))
        self._buttons: dict[str, ttk.Button] = {}

        specs = (
            ("open", "Ouvrir", on_open),
            ("pause", "Pause", on_pause),
            ("resume", "Reprendre", on_resume),
            ("clear", "Effacer", on_clear),
            ("reload", "Recharger", on_reload),
            ("close", "Fermer l'onglet", on_close_tab),
        )
        for key, label, command in specs:
            button = ttk.Button(self, text=label, command=command, takefocus=False)
            button.pack(side="left", padx=(0, 4))
            self._buttons[key] = button

        self.auto_scroll_check = ttk.Checkbutton(
            self,
            text="Auto-scroll",
            variable=auto_scroll_var,
            command=on_auto_scroll,
            style="Toolbar.TCheckbutton",
            takefocus=False,
        )
        self.auto_scroll_check.pack(side="left", padx=(8, 0))

    def set_tab_state(self, has_tab: bool, paused: bool = False) -> None:
        """Active ou désactive les boutons selon l'onglet actif."""
        tab_dependent = ("pause", "resume", "clear", "reload", "close")
        for key in tab_dependent:
            self._set_enabled(self._buttons[key], has_tab)
        self._set_enabled(self._buttons["pause"], has_tab and not paused)
        self._set_enabled(self._buttons["resume"], has_tab and paused)
        self.auto_scroll_check.configure(
            state="normal" if has_tab else "disabled"
        )

    @staticmethod
    def _set_enabled(widget: ttk.Widget, enabled: bool) -> None:
        widget.configure(state="normal" if enabled else "disabled")
