"""Tests unitaires de la configuration."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from app.config import AppConfig, get_theme, load_config, save_config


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


if __name__ == "__main__":
    unittest.main()
