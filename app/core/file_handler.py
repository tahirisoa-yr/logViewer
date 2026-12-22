"""Validation et interrogation des fichiers de logs."""

from __future__ import annotations

import codecs
import os
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

from app.utils.helpers import normalize_path, safe_encoding


class FileAccessError(Exception):
    """Erreur de validation ou d'accès à un fichier de log."""


@dataclass(frozen=True)
class FileStats:
    """Métadonnées d'un fichier de log."""

    exists: bool
    size: int = 0
    mtime: float = 0.0
    inode: int = 0
    device: int = 0


def validate_file(path: str | Path) -> Path:
    """Vérifie qu'un fichier existe, est un fichier régulier et est lisible.

    Retourne le chemin normalisé ou lève :class:`FileAccessError`.
    """
    if path is None or not str(path).strip():
        raise FileAccessError("Aucun chemin de fichier fourni.")
    resolved = normalize_path(path)
    if not resolved.exists():
        raise FileAccessError(f"Le fichier n'existe pas :\n{resolved}")
    if not resolved.is_file():
        raise FileAccessError(f"Le chemin n'est pas un fichier :\n{resolved}")
    if not os.access(resolved, os.R_OK):
        raise FileAccessError(f"Le fichier n'est pas lisible :\n{resolved}")
    try:
        with resolved.open("rb"):
            pass
    except OSError as exc:
        raise FileAccessError(
            f"Impossible d'ouvrir le fichier :\n{resolved}\n\n{exc}"
        ) from exc
    return resolved


def get_file_stats(path: str | Path) -> FileStats:
    """Retourne les statistiques du fichier sans lever d'exception."""
    try:
        stat = os.stat(path)
    except OSError:
        return FileStats(exists=False)
    return FileStats(
        exists=True,
        size=stat.st_size,
        mtime=stat.st_mtime,
        inode=getattr(stat, "st_ino", 0),
        device=getattr(stat, "st_dev", 0),
    )


def detect_encoding(path: str | Path, fallback: str = "utf-8") -> str:
    """Devine l'encodage d'un fichier texte.

    Ordre de détection : BOM UTF-8 / UTF-16, UTF-8 strict, Windows-1252,
    puis Latin-1 en dernier recours.
    """
    try:
        with open(path, "rb") as stream:
            sample = stream.read(65536)
    except OSError:
        return safe_encoding(fallback)

    if not sample:
        return safe_encoding(fallback)
    if sample.startswith(codecs.BOM_UTF8):
        return "utf-8-sig"
    if sample.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return "utf-16"

    decoder = codecs.getincrementaldecoder("utf-8")()
    try:
        decoder.decode(sample, final=False)
        return "utf-8"
    except UnicodeDecodeError:
        pass

    try:
        sample.decode("cp1252")
        return "cp1252"
    except UnicodeDecodeError:
        return "latin-1"


def read_tail_from_stream(
    stream: BinaryIO, max_lines: int, encoding: str = "utf-8"
) -> tuple[list[str], int]:
    """Lit les ``max_lines`` dernières lignes d'un flux binaire ouvert.

    Retourne ``(lignes, position_fin)``. La lecture se fait par blocs depuis
    la fin du fichier afin de ne jamais charger tout le fichier en mémoire.
    """
    stream.seek(0, os.SEEK_END)
    end = stream.tell()
    if max_lines <= 0 or end == 0:
        return [], end

    block_size = 64 * 1024
    data = b""
    position = end
    while position > 0 and data.count(b"\n") <= max_lines:
        read_size = min(block_size, position)
        position -= read_size
        stream.seek(position)
        data = stream.read(read_size) + data

    text = data.decode(encoding, errors="replace")
    lines = text.splitlines()
    if len(lines) > max_lines:
        lines = lines[-max_lines:]
    return lines, end


def read_tail(
    path: str | Path, max_lines: int, encoding: str = "utf-8"
) -> list[str]:
    """Lit les ``max_lines`` dernières lignes d'un fichier."""
    with open(path, "rb") as stream:
        lines, _ = read_tail_from_stream(stream, max_lines, encoding)
    return lines
