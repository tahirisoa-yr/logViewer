"""Tests unitaires de la configuration."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from app.config import (
    MAX_RECENT_FILES,
    AppConfig,
    add_recent_file,
    get_theme,
    load_config,
    save_config,
)


class TestConfig(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)
        self.path = self.dir / "config.json"

    def test_defaults(self) -> None:
        config = load_config(self.path)
        self.assertEqual(config.theme, "dark")
        self.assertEqual(config.poll_interval, 0.5)
        self.assertEqual(config.max_display_lines, 10000)
        self.assertTrue(config.auto_scroll)

    def test_save_and_load_roundtrip(self) -> None:
        config = AppConfig(
            theme="light",
            font_family="DejaVu Sans Mono",
            font_size=13,
            poll_interval=0.2,
            max_display_lines=500,
            tail_lines=50,
            auto_scroll=False,
            highlight_errors=False,
            highlight_warnings=False,
            default_encoding="latin-1",
            show_line_numbers=True,
            prevent_duplicate_tabs=False,
        )
        save_config(config, self.path)
        loaded = load_config(self.path)
        self.assertEqual(loaded, config)

    def test_auto_encoding_is_preserved(self) -> None:
        config = AppConfig(default_encoding="auto")
        config.validate()
        self.assertEqual(config.default_encoding, "auto")

    def test_validation_clamps_values(self) -> None:
        config = AppConfig.from_dict(
            {
                "theme": "inconnu",
                "font_size": "abc",
                "poll_interval": -5,
                "max_display_lines": 10,
                "tail_lines": 0,
                "default_encoding": "invalide",
                "auto_scroll": 0,
                "inconnu": "ignoré",
            }
        )
        self.assertEqual(config.theme, "dark")
        self.assertEqual(config.font_size, 10)
        self.assertEqual(config.poll_interval, 0.05)
        self.assertEqual(config.max_display_lines, 100)
        self.assertEqual(config.tail_lines, 1)
        self.assertEqual(config.default_encoding, "utf-8")
        self.assertFalse(config.auto_scroll)

    def test_corrupted_config_falls_back_to_defaults(self) -> None:
        self.path.write_text("{not json", encoding="utf-8")
        config = load_config(self.path)
        self.assertEqual(config.theme, "dark")

    def test_get_theme_fallback(self) -> None:
        self.assertEqual(get_theme("inconnu")["bg"], get_theme("dark")["bg"])

    def test_add_recent_file_deduplicates_and_limits(self) -> None:
        config = AppConfig()
        add_recent_file(config, "/tmp/a.log")
        add_recent_file(config, "/tmp/b.log")
        add_recent_file(config, "/tmp/a.log")
        self.assertEqual(config.recent_files, ["/tmp/a.log", "/tmp/b.log"])
        for index in range(MAX_RECENT_FILES + 5):
            add_recent_file(config, f"/tmp/file{index}.log")
        self.assertEqual(len(config.recent_files), MAX_RECENT_FILES)
        self.assertEqual(config.recent_files[0], f"/tmp/file{MAX_RECENT_FILES + 4}.log")

    def test_custom_patterns_validation_drops_invalid(self) -> None:
        config = AppConfig.from_dict(
            {
                "custom_patterns": [
                    {"pattern": "HTTP 500", "color": "#ff0000"},
                    {"pattern": "[invalide", "color": "#00ff00"},
                    {"pattern": "", "color": "#0000ff"},
                    "pas un dict",
                    {"pattern": "ok", "color": "", "case_sensitive": 1},
                ]
            }
        )
        self.assertEqual(len(config.custom_patterns), 2)
        self.assertEqual(config.custom_patterns[0]["pattern"], "HTTP 500")
        self.assertFalse(config.custom_patterns[0]["case_sensitive"])
        self.assertTrue(config.custom_patterns[1]["case_sensitive"])
        self.assertEqual(config.custom_patterns[1]["color"], "#ff00ff")

    def test_notifications_defaults_and_clamping(self) -> None:
        config = AppConfig()
        self.assertTrue(config.notifications_enabled)
        self.assertEqual(config.notification_cooldown, 5.0)
        config = AppConfig.from_dict(
            {"notifications_enabled": False, "notification_cooldown": -10}
        )
        self.assertFalse(config.notifications_enabled)
        self.assertEqual(config.notification_cooldown, 0.0)


if __name__ == "__main__":
    unittest.main()
