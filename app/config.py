"""Chargement, validation et sauvegarde de la configuration de LogViewer."""

from __future__ import annotations

import json
import logging
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from app.utils.helpers import is_valid_encoding

logger = logging.getLogger(__name__)

DEFAULT_CONFIG_DIR = Path.home() / ".config" / "logviewer"
DEFAULT_CONFIG_FILE = DEFAULT_CONFIG_DIR / "config.json"

VALID_THEMES = ("dark", "light")
MAX_RECENT_FILES = 10
MAX_CUSTOM_PATTERNS = 50
DEFAULT_PATTERN_COLOR = "#ff00ff"


@dataclass
class AppConfig:
    """Paramètres utilisateur de l'application."""

    theme: str = "dark"
    font_family: str = "Consolas"
    font_size: int = 10
    poll_interval: float = 0.5
    max_display_lines: int = 10000
    tail_lines: int = 500
    auto_scroll: bool = True
    highlight_errors: bool = True
    highlight_warnings: bool = True
    default_encoding: str = "utf-8"
    show_line_numbers: bool = False
    prevent_duplicate_tabs: bool = True
    recent_files: list[str] = field(default_factory=list)
    custom_patterns: list[dict[str, Any]] = field(default_factory=list)
    notifications_enabled: bool = True
    notification_cooldown: float = 5.0

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "AppConfig":
        """Construit une configuration à partir d'un dictionnaire JSON."""
        config = cls()
        if isinstance(data, dict):
            for key, value in data.items():
                if hasattr(config, key) and not key.startswith("_"):
                    setattr(config, key, value)
        config.validate()
        return config

    def validate(self) -> None:
        """Corrige les valeurs invalides afin de garder un état cohérent."""
        if self.theme not in VALID_THEMES:
            self.theme = "dark"
        if not isinstance(self.font_family, str) or not self.font_family.strip():
            self.font_family = "Consolas"
        try:
            self.font_size = min(48, max(6, int(self.font_size)))
        except (TypeError, ValueError):
            self.font_size = 10
        try:
            self.poll_interval = min(10.0, max(0.05, float(self.poll_interval)))
        except (TypeError, ValueError):
            self.poll_interval = 0.5
        try:
            self.max_display_lines = max(100, int(self.max_display_lines))
        except (TypeError, ValueError):
            self.max_display_lines = 10000
        try:
            self.tail_lines = max(1, int(self.tail_lines))
        except (TypeError, ValueError):
            self.tail_lines = 500
        for attr in (
            "auto_scroll",
            "highlight_errors",
            "highlight_warnings",
            "show_line_numbers",
            "prevent_duplicate_tabs",
            "notifications_enabled",
        ):
            setattr(self, attr, bool(getattr(self, attr)))
        try:
            self.notification_cooldown = min(
                300.0, max(0.0, float(self.notification_cooldown))
            )
        except (TypeError, ValueError):
            self.notification_cooldown = 5.0
        if not isinstance(self.default_encoding, str) or not (
            self.default_encoding.strip().lower() == "auto"
            or is_valid_encoding(self.default_encoding)
        ):
            self.default_encoding = "utf-8"

        if not isinstance(self.recent_files, list):
            self.recent_files = []
        else:
            cleaned: list[str] = []
            for item in self.recent_files:
                if isinstance(item, str) and item.strip() and item not in cleaned:
                    cleaned.append(item)
            self.recent_files = cleaned[:MAX_RECENT_FILES]

        validated_patterns: list[dict[str, Any]] = []
        if isinstance(self.custom_patterns, list):
            for item in self.custom_patterns[:MAX_CUSTOM_PATTERNS]:
                if not isinstance(item, dict):
                    continue
                pattern = item.get("pattern")
                if not isinstance(pattern, str) or not pattern.strip():
                    continue
                try:
                    re.compile(pattern)
                except re.error:
                    continue
                color = item.get("color")
                if not isinstance(color, str) or not color.strip():
                    color = DEFAULT_PATTERN_COLOR
                validated_patterns.append(
                    {
                        "pattern": pattern,
                        "color": color.strip(),
                        "case_sensitive": bool(item.get("case_sensitive", False)),
                    }
                )
        self.custom_patterns = validated_patterns

    def to_dict(self) -> dict[str, Any]:
        """Retourne la configuration sous forme de dictionnaire sérialisable."""
        return asdict(self)


def add_recent_file(config: AppConfig, path: str | Path) -> None:
    """Ajoute un fichier en tête de l'historique des fichiers récents."""
    value = str(path)
    if not value:
        return
    if value in config.recent_files:
        config.recent_files.remove(value)
    config.recent_files.insert(0, value)
    del config.recent_files[MAX_RECENT_FILES:]


def load_config(path: str | Path | None = None) -> AppConfig:
    """Charge la configuration depuis ``path`` (ou le chemin par défaut)."""
    config_path = Path(path) if path else DEFAULT_CONFIG_FILE
    if not config_path.exists():
        return AppConfig()
    try:
        with config_path.open("r", encoding="utf-8") as stream:
            data = json.load(stream)
    except (OSError, json.JSONDecodeError, UnicodeDecodeError) as exc:
        logger.warning("Configuration illisible (%s), valeurs par défaut", exc)
        return AppConfig()
    return AppConfig.from_dict(data)


def save_config(config: AppConfig, path: str | Path | None = None) -> None:
    """Sauvegarde la configuration au format JSON."""
    config.validate()
    config_path = Path(path) if path else DEFAULT_CONFIG_FILE
    config_path.parent.mkdir(parents=True, exist_ok=True)
    with config_path.open("w", encoding="utf-8") as stream:
        json.dump(config.to_dict(), stream, indent=4, ensure_ascii=False)
        stream.write("\n")


# Palettes des thèmes clair et sombre.
THEMES: dict[str, dict[str, Any]] = {
    "dark": {
        "bg": "#1e1e1e",
        "fg": "#d4d4d4",
        "text_bg": "#1e1e1e",
        "text_fg": "#d4d4d4",
        "select_bg": "#264f78",
        "select_fg": "#ffffff",
        "input_bg": "#3c3c3c",
        "input_fg": "#e0e0e0",
        "button_bg": "#333333",
        "button_fg": "#e0e0e0",
        "button_active_bg": "#454545",
        "toolbar_bg": "#252526",
        "tab_bg": "#2d2d2d",
        "tab_selected_bg": "#1e1e1e",
        "status_bg": "#252526",
        "status_fg": "#cccccc",
        "menu_bg": "#252526",
        "menu_fg": "#e0e0e0",
        "menu_active_bg": "#094771",
        "menu_active_fg": "#ffffff",
        "level_colors": {
            "critical": "#ff4d4d",
            "error": "#f44747",
            "warning": "#e5a50a",
            "info": "#4ec9b0",
            "debug": "#9a9a9a",
            "trace": "#777777",
        },
    },
    "light": {
        "bg": "#f3f3f3",
        "fg": "#1f1f1f",
        "text_bg": "#ffffff",
        "text_fg": "#1f1f1f",
        "select_bg": "#0078d7",
        "select_fg": "#ffffff",
        "input_bg": "#ffffff",
        "input_fg": "#1f1f1f",
        "button_bg": "#e1e1e1",
        "button_fg": "#1f1f1f",
        "button_active_bg": "#cfcfcf",
        "toolbar_bg": "#e8e8e8",
        "tab_bg": "#dedede",
        "tab_selected_bg": "#ffffff",
        "status_bg": "#e8e8e8",
        "status_fg": "#2b2b2b",
        "menu_bg": "#ffffff",
        "menu_fg": "#1f1f1f",
        "menu_active_bg": "#cce4f7",
        "menu_active_fg": "#000000",
        "level_colors": {
            "critical": "#a30000",
            "error": "#d32f2f",
            "warning": "#b26a00",
            "info": "#00796b",
            "debug": "#6e6e6e",
            "trace": "#9e9e9e",
        },
    },
}


def get_theme(name: str) -> dict[str, Any]:
    """Retourne la palette correspondant au thème demandé."""
    return THEMES.get(name, THEMES["dark"])
