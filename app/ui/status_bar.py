"""Barre d'état affichant les informations du fichier actif."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Any


class StatusBar(ttk.Frame):
    """Affiche le chemin, l'état de surveillance et les statistiques."""

    def __init__(self, master: tk.Misc) -> None:
        super().__init__(master, style="Status.TFrame", padding=(8, 4))
        self.path_var = tk.StringVar(value="Aucun fichier ouvert")
        self.info_var = tk.StringVar(value="")

        self.path_label = ttk.Label(
            self,
            textvariable=self.path_var,
            style="Status.TLabel",
            anchor="w",
        )
        self.info_label = ttk.Label(
            self,
            textvariable=self.info_var,
            style="Status.TLabel",
            anchor="e",
        )
        self.path_label.pack(side="left", fill="x", expand=True)
        self.info_label.pack(side="right")
        self.columnconfigure(0, weight=1)

    def set_info(self, info: dict[str, Any] | None) -> None:
        """Met à jour la barre d'état à partir des infos d'un onglet."""
        if not info:
            self.path_var.set("Aucun fichier ouvert")
            self.info_var.set("")
            return
        self.path_var.set(f"Fichier : {info['path']}")
        self.info_var.set(
            "Statut : {status} | Erreurs : {errors} | Lignes affichées : {lines} "
            "| Taille : {size} | Modifié : {mtime} | Encodage : {encoding}".format(
                status=info["status_label"],
                errors=info["errors"],
                lines=info["displayed"],
                size=info["size"],
                mtime=info["mtime"],
                encoding=info["encoding"],
            )
        )
