"""Filtrage et recherche dans les lignes de log."""

from __future__ import annotations

import re
from typing import Iterable, Optional

from app.core.log_parser import (
    ERROR_LEVELS,
    WARNING_LEVELS,
    detect_level,
    normalize_level,
)


class LogFilter:
    """Filtre combinable : texte, casse, regex, niveau, erreurs/avertissements."""

    def __init__(
        self,
        search_text: str = "",
        case_sensitive: bool = False,
        levels: Optional[Iterable[str]] = None,
        errors_only: bool = False,
        warnings_only: bool = False,
        use_regex: bool = False,
    ) -> None:
        self.search_text = search_text or ""
        self.case_sensitive = bool(case_sensitive)
        self.use_regex = bool(use_regex)
        self.levels: Optional[set[str]] = None
        if levels is not None:
            normalized = {normalize_level(level) for level in levels}
            self.levels = normalized or None
        self.errors_only = bool(errors_only)
        self.warnings_only = bool(warnings_only)

        self._needle = (
            self.search_text if self.case_sensitive else self.search_text.lower()
        )
        self._regex = None
        self.regex_error: str | None = None
        if self.use_regex and self.search_text:
            flags = 0 if self.case_sensitive else re.IGNORECASE
            try:
                self._regex = re.compile(self.search_text, flags)
            except re.error as exc:
                self.regex_error = str(exc)
                self._regex = None

    @property
    def is_active(self) -> bool:
        """Indique si au moins un critère de filtrage est actif."""
        return bool(
            self.search_text
            or self.levels
            or self.errors_only
            or self.warnings_only
        )

    def matches(self, line: str) -> bool:
        """Retourne ``True`` si une ligne satisfait tous les critères actifs."""
        level = detect_level(line)

        if self.errors_only and level not in ERROR_LEVELS:
            return False
        if self.warnings_only and level not in WARNING_LEVELS:
            return False
        if self.levels is not None and level not in self.levels:
            return False

        if self.search_text:
            if self.use_regex:
                if self._regex is not None:
                    if not self._regex.search(line):
                        return False
                else:
                    # Regex invalide : repli sur une recherche littérale.
                    haystack = line if self.case_sensitive else line.lower()
                    if self._needle not in haystack:
                        return False
            else:
                haystack = line if self.case_sensitive else line.lower()
                if self._needle not in haystack:
                    return False
        return True

    def filter_lines(self, lines: Iterable[str]) -> list[str]:
        """Retourne la liste des lignes correspondant au filtre."""
        return [line for line in lines if self.matches(line)]
