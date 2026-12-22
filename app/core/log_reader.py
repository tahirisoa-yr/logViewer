"""Lecture incrémentale d'un fichier de log (tail -f)."""

from __future__ import annotations

import codecs
import os
from pathlib import Path

from app.core.file_handler import read_tail_from_stream
from app.utils.helpers import is_valid_encoding


class LogReaderError(Exception):
    """Erreur liée à l'état du lecteur de log."""


class LogReader:
    """Lit un fichier de log de façon incrémentale.

    Le lecteur conserve sa position (offset), son décodeur incrémental et un
    tampon pour les lignes incomplètes. Il ne charge jamais le fichier entier.
    """

    def __init__(self, path: str | Path, encoding: str = "utf-8") -> None:
        if not is_valid_encoding(encoding):
            raise ValueError(f"Encodage invalide : {encoding!r}")
        self.path = Path(path)
        self.encoding = encoding
        self._file = None
        self._offset = 0
        self._decoder = None
        self._partial = ""
        self._inode = None
        self._device = None

    # ------------------------------------------------------------------ #
    # Cycle de vie
    # ------------------------------------------------------------------ #
    def open(self, at_end: bool = False) -> None:
        """Ouvre le fichier.

        Si ``at_end`` est vrai, la lecture reprendra à la fin actuelle du
        fichier. Sinon elle reprendra au début.
        """
        self.close()
        handle = open(self.path, "rb")
        try:
            stat = os.fstat(handle.fileno())
            if at_end:
                handle.seek(0, os.SEEK_END)
            self._file = handle
            self._offset = handle.tell()
            self._inode = getattr(stat, "st_ino", 0)
            self._device = getattr(stat, "st_dev", 0)
            self._reset_decoder()
            self._partial = ""
        except Exception:
            handle.close()
            raise

    def close(self) -> None:
        """Ferme le fichier s'il est ouvert."""
        if self._file is not None:
            try:
                self._file.close()
            finally:
                self._file = None
        self._offset = 0
        self._decoder = None
        self._partial = ""
        self._inode = None
        self._device = None

    def reset(self) -> None:
        """Repositionne la lecture au début (après troncature)."""
        if self._file is None:
            raise LogReaderError("Le fichier n'est pas ouvert.")
        self._file.seek(0)
        self._offset = 0
        self._reset_decoder()
        self._partial = ""

    def _reset_decoder(self) -> None:
        self._decoder = codecs.getincrementaldecoder(self.encoding)(errors="replace")

    # ------------------------------------------------------------------ #
    # Lecture
    # ------------------------------------------------------------------ #
    def read_tail(self, max_lines: int) -> list[str]:
        """Retourne les dernières lignes et positionne la lecture à la fin."""
        if self._file is None:
            raise LogReaderError("Le fichier n'est pas ouvert.")
        lines, end = read_tail_from_stream(self._file, max_lines, self.encoding)
        self._file.seek(end)
        self._offset = end
        self._reset_decoder()
        self._partial = ""
        return lines

    def read_lines(self) -> list[str]:
        """Lit les nouvelles lignes complètes depuis la dernière position.

        Les lignes incomplètes (sans fin de ligne) sont conservées dans un
        tampon jusqu'à ce que le reste soit écrit dans le fichier.
        """
        if self._file is None:
            raise LogReaderError("Le fichier n'est pas ouvert.")
        data = self._file.read()
        if not data:
            return []
        self._offset = self._file.tell()
        text = self._decoder.decode(data)
        if self._partial:
            text = self._partial + text
        parts = text.split("\n")
        self._partial = parts.pop()
        return [line[:-1] if line.endswith("\r") else line for line in parts]

    def flush_partial(self) -> str | None:
        """Retourne la ligne incomplète en mémoire et vide le tampon."""
        if self._partial:
            partial = self._partial
            self._partial = ""
            return partial
        return None

    # ------------------------------------------------------------------ #
    # Propriétés
    # ------------------------------------------------------------------ #
    @property
    def offset(self) -> int:
        """Position courante en octets dans le fichier."""
        return self._offset

    @property
    def inode(self) -> int | None:
        return self._inode

    @property
    def device(self) -> int | None:
        return self._device

    @property
    def is_open(self) -> bool:
        return self._file is not None

    @property
    def partial(self) -> str:
        """Contenu actuel de la ligne incomplète en attente."""
        return self._partial
