"""Export des lignes de log filtrées en TXT ou CSV."""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Iterable, Sequence

from app.core.log_parser import detect_level


def export_txt(lines: Sequence[str], destination: str | Path) -> int:
    """Écrit les lignes dans un fichier texte UTF-8, une ligne par entrée."""
    path = Path(destination)
    with path.open("w", encoding="utf-8", newline="") as stream:
        if lines:
            stream.write("\n".join(lines))
            stream.write("\n")
    return len(lines)


def export_csv(lines: Sequence[str], destination: str | Path) -> int:
    """Écrit les lignes dans un fichier CSV avec colonnes niveau et message."""
    path = Path(destination)
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["niveau", "ligne"])
        for line in lines:
            writer.writerow([detect_level(line) or "", line])
    return len(lines)


def export_lines(
    lines: Iterable[str],
    destination: str | Path,
    file_format: str | None = None,
) -> int:
    """Exporte des lignes au format ``txt`` ou ``csv``.

    Le format est déduit de l'extension du fichier si ``file_format`` est omis.
    Retourne le nombre de lignes exportées.
    """
    rows = list(lines)
    fmt = (file_format or Path(destination).suffix.lstrip(".")).lower()
    if fmt == "csv":
        return export_csv(rows, destination)
    return export_txt(rows, destination)
