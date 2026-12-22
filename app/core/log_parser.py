"""Analyse et coloration des niveaux de log."""

from __future__ import annotations

import re
from typing import Iterable

#: Motifs reconnus, insensibles à la casse.
LEVEL_REGEX = re.compile(
    r"\b(CRITICAL|FATAL|ERROR|WARNING|WARN|INFO|DEBUG|TRACE)\b",
    re.IGNORECASE,
)

#: Regroupement des alias vers un niveau canonique.
LEVEL_ALIASES = {
    "WARN": "WARNING",
    "FATAL": "CRITICAL",
}

#: Ordre de priorité lorsqu'une ligne contient plusieurs niveaux.
LEVEL_PRIORITY = (
    "CRITICAL",
    "ERROR",
    "WARNING",
    "INFO",
    "DEBUG",
    "TRACE",
)

ERROR_LEVELS = frozenset({"CRITICAL", "ERROR"})
WARNING_LEVELS = frozenset({"WARNING"})
KNOWN_LEVELS = frozenset(LEVEL_PRIORITY)


def normalize_level(level: str) -> str:
    """Normalise un alias de niveau (WARN → WARNING, FATAL → CRITICAL)."""
    upper = level.upper()
    return LEVEL_ALIASES.get(upper, upper)


def detect_level(line: str) -> str | None:
    """Détecte le niveau de log le plus élevé présent dans une ligne.

    Retourne un niveau canonique (``CRITICAL``, ``ERROR``, ``WARNING``,
    ``INFO``, ``DEBUG`` ou ``TRACE``) ou ``None``.
    """
    matches = {normalize_level(match) for match in LEVEL_REGEX.findall(line)}
    if not matches:
        return None
    for level in LEVEL_PRIORITY:
        if level in matches:
            return level
    return None


def level_tag(level: str | None) -> str | None:
    """Retourne le tag de coloration associé à un niveau."""
    if not level:
        return None
    canonical = normalize_level(level)
    if canonical not in KNOWN_LEVELS:
        return None
    return canonical.lower()


def is_error_line(line: str) -> bool:
    """Indique si une ligne correspond à une erreur (ERROR/CRITICAL/FATAL)."""
    return detect_level(line) in ERROR_LEVELS


def is_warning_line(line: str) -> bool:
    """Indique si une ligne correspond à un avertissement (WARN/WARNING)."""
    return detect_level(line) in WARNING_LEVELS


def count_errors(lines: Iterable[str]) -> int:
    """Compte le nombre de lignes d'erreur dans un ensemble de lignes."""
    return sum(1 for line in lines if is_error_line(line))
