"""Fonctions utilitaires partagées par l'application."""

from __future__ import annotations

import codecs
from datetime import datetime
from pathlib import Path

_UNITS = ("o", "Ko", "Mo", "Go", "To", "Po")


def human_readable_size(num_bytes: float) -> str:
    """Convertit une taille en octets en chaîne lisible (ex. ``1.2 Mo``)."""
    size = float(max(num_bytes, 0))
    for unit in _UNITS:
        if size < 1024 or unit == _UNITS[-1]:
            if unit == "o":
                return f"{int(size)} {unit}"
            return f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} {_UNITS[-1]}"


def format_mtime(timestamp: float) -> str:
    """Formate un horodatage POSIX pour l'affichage."""
    try:
        return datetime.fromtimestamp(timestamp).strftime("%Y-%m-%d %H:%M:%S")
    except (OverflowError, OSError, ValueError):
        return "—"


def normalize_path(path: str | Path) -> Path:
    """Normalise un chemin (expansion ``~``, caractères spéciaux, absolu)."""
    candidate = Path(str(path).strip()).expanduser()
    try:
        return candidate.resolve()
    except OSError:
        return candidate.absolute()


def is_valid_encoding(encoding: str | None) -> bool:
    """Indique si un nom d'encodage est reconnu par Python."""
    if not encoding:
        return False
    try:
        codecs.lookup(encoding)
    except (LookupError, TypeError):
        return False
    return True


def safe_encoding(encoding: str | None, fallback: str = "utf-8") -> str:
    """Retourne ``encoding`` s'il est valide, sinon ``fallback``."""
    if is_valid_encoding(encoding):
        return str(encoding)
    if is_valid_encoding(fallback):
        return fallback
    return "utf-8"
