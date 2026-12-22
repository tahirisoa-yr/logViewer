"""Classe principale gérant le cycle de vie de l'application."""

from __future__ import annotations

import logging
import tkinter as tk
from pathlib import Path
from typing import Iterable

from app.config import AppConfig, load_config, save_config
from app.ui.main_window import MainWindow
from app.utils.logger import setup_logging

logger = logging.getLogger(__name__)


class Application:
    """Initialise la fenêtre Tkinter, charge et sauvegarde la configuration."""

    def __init__(
        self,
        config_path: str | Path | None = None,
        initial_files: Iterable[str] | None = None,
    ) -> None:
        setup_logging()
        self.config_path = Path(config_path) if config_path else None
        self.config: AppConfig = load_config(self.config_path)
        self.root = tk.Tk()
        self.window = MainWindow(
            self.root,
            self.config,
            on_close=self._on_close,
        )
        self._initial_files = list(initial_files or [])
        if self._initial_files:
            self.root.after(100, self._open_initial_files)

    def _open_initial_files(self) -> None:
        for path in self._initial_files:
            self.window.open_file(path)

    def _on_close(self) -> None:
        try:
            save_config(self.config, self.config_path)
        except OSError as exc:
            logger.warning("Impossible de sauvegarder la configuration : %s", exc)
        try:
            self.root.destroy()
        except tk.TclError:
            pass

    def run(self) -> None:
        """Lance la boucle événementielle Tkinter."""
        self.root.mainloop()
