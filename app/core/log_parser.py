"""Analyse et coloration des niveaux de log."""

from __future__ import annotations

import re
from typing import Any, Iterable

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


def count_levels(lines: Iterable[str]) -> dict[str, int]:
    """Compte les lignes par niveau canonique (les lignes sans niveau sont ignorées)."""
    counts = {level: 0 for level in LEVEL_PRIORITY}
    for line in lines:
        level = detect_level(line)
        if level is not None:
            counts[level] += 1
    return counts


def compile_custom_patterns(
    patterns: Iterable[dict[str, Any]],
) -> list[tuple[re.Pattern[str], str]]:
    """Compile les motifs Regex personnalisés de la configuration.

    Retourne une liste de couples ``(regex compilée, couleur)``. Les motifs
    vides ou invalides sont ignorés silencieusement.
    """
    compiled: list[tuple[re.Pattern[str], str]] = []
    for item in patterns or ():
        if not isinstance(item, dict):
            continue
        pattern = item.get("pattern")
        if not isinstance(pattern, str) or not pattern:
            continue
        flags = 0 if item.get("case_sensitive") else re.IGNORECASE
        try:
            regex = re.compile(pattern, flags)
        except re.error:
            continue
        color = item.get("color")
        if not isinstance(color, str) or not color.strip():
            color = "#ff00ff"
        compiled.append((regex, color.strip()))
    return compiled
