"""Tests unitaires du filtrage et de l'analyse des niveaux de log."""

from __future__ import annotations

import unittest

from app.core.log_filter import LogFilter
from app.core.log_parser import (
    compile_custom_patterns,
    count_errors,
    count_levels,
    detect_level,
    is_error_line,
    is_warning_line,
    level_tag,
)


class TestLogParser(unittest.TestCase):
    def test_detect_level_case_insensitive(self) -> None:
        self.assertEqual(detect_level("2024-01-01 error something"), "ERROR")
        self.assertEqual(detect_level("Warning: low memory"), "WARNING")
        self.assertEqual(detect_level("info: ok"), "INFO")
        self.assertIsNone(detect_level("plain line"))

    def test_detect_level_aliases(self) -> None:
        self.assertEqual(detect_level("WARN something"), "WARNING")
        self.assertEqual(detect_level("FATAL crash"), "CRITICAL")

    def test_detect_level_priority(self) -> None:
        self.assertEqual(
            detect_level("INFO then ERROR then CRITICAL"), "CRITICAL"
        )
        self.assertEqual(detect_level("DEBUG INFO WARNING"), "WARNING")

    def test_detect_level_word_boundaries(self) -> None:
        self.assertIsNone(detect_level("INFORMATION about errors"))
        self.assertEqual(detect_level("ERROR: boom"), "ERROR")

    def test_is_error_and_warning(self) -> None:
        self.assertTrue(is_error_line("ERROR boom"))
        self.assertTrue(is_error_line("FATAL boom"))
        self.assertFalse(is_error_line("WARNING boom"))
        self.assertTrue(is_warning_line("WARN careful"))
        self.assertTrue(is_warning_line("WARNING careful"))

    def test_count_errors(self) -> None:
        lines = ["INFO ok", "ERROR bad", "WARNING hmm", "CRITICAL worse"]
        self.assertEqual(count_errors(lines), 2)

    def test_level_tag(self) -> None:
        self.assertEqual(level_tag("ERROR"), "error")
        self.assertEqual(level_tag("FATAL"), "critical")
        self.assertEqual(level_tag("WARN"), "warning")
        self.assertIsNone(level_tag(None))

    def test_count_levels(self) -> None:
        lines = [
            "INFO a",
            "ERROR b",
            "warning c",
            "CRITICAL d",
            "no level",
            "TRACE e",
        ]
        counts = count_levels(lines)
        self.assertEqual(counts["INFO"], 1)
        self.assertEqual(counts["ERROR"], 1)
        self.assertEqual(counts["WARNING"], 1)
        self.assertEqual(counts["CRITICAL"], 1)
        self.assertEqual(counts["TRACE"], 1)
        self.assertEqual(counts["DEBUG"], 0)

    def test_compile_custom_patterns(self) -> None:
        compiled = compile_custom_patterns(
            [
                {"pattern": "HTTP 500", "color": "#ff0000"},
                {"pattern": "CaseSensitive", "color": "#00ff00", "case_sensitive": True},
                {"pattern": "[invalide", "color": "#0000ff"},
                "pas un dict",
                {"pattern": "sans-couleur"},
            ]
        )
        self.assertEqual(len(compiled), 3)
        self.assertEqual(compiled[0][1], "#ff0000")
        self.assertTrue(compiled[0][0].search("http 500 error"))
        self.assertIsNone(compiled[1][0].search("casesensitive"))
        self.assertIsNotNone(compiled[1][0].search("CaseSensitive"))
        self.assertEqual(compiled[2][1], "#ff00ff")


class TestLogFilter(unittest.TestCase):
    LINES = [
        "10:00:01 INFO Application started",
        "10:00:02 ERROR Connection refused",
        "10:00:03 WARNING Memory usage is high",
        "10:00:04 DEBUG Database connection established",
        "10:00:05 CRITICAL Disk full",
        "10:00:06 TRACE detail",
    ]

    def test_inactive_filter_matches_everything(self) -> None:
        log_filter = LogFilter()
        self.assertFalse(log_filter.is_active)
        self.assertEqual(log_filter.filter_lines(self.LINES), self.LINES)

    def test_text_search_case_insensitive(self) -> None:
        log_filter = LogFilter(search_text="connection")
        matches = log_filter.filter_lines(self.LINES)
        self.assertEqual(len(matches), 2)
        self.assertTrue(all("connection" in line.lower() for line in matches))

    def test_text_search_case_sensitive(self) -> None:
        log_filter = LogFilter(search_text="Connection", case_sensitive=True)
        matches = log_filter.filter_lines(self.LINES)
        self.assertEqual(matches, ["10:00:02 ERROR Connection refused"])

    def test_regex_search(self) -> None:
        log_filter = LogFilter(search_text=r"ERROR .* refused", use_regex=True)
        matches = log_filter.filter_lines(self.LINES)
        self.assertEqual(matches, ["10:00:02 ERROR Connection refused"])

    def test_invalid_regex_falls_back_to_literal(self) -> None:
        log_filter = LogFilter(search_text="[", use_regex=True)
        self.assertIsNotNone(log_filter.regex_error)
        self.assertNotIn("10:00:01 INFO Application started", log_filter.filter_lines(self.LINES))

    def test_errors_only(self) -> None:
        log_filter = LogFilter(errors_only=True)
        matches = log_filter.filter_lines(self.LINES)
        self.assertEqual(len(matches), 2)
        self.assertIn("ERROR", matches[0])
        self.assertIn("CRITICAL", matches[1])

    def test_warnings_only(self) -> None:
        log_filter = LogFilter(warnings_only=True)
        matches = log_filter.filter_lines(self.LINES)
        self.assertEqual(matches, ["10:00:03 WARNING Memory usage is high"])

    def test_level_filter(self) -> None:
        log_filter = LogFilter(levels=["INFO"])
        self.assertEqual(
            log_filter.filter_lines(self.LINES),
            ["10:00:01 INFO Application started"],
        )

    def test_level_alias_in_filter(self) -> None:
        log_filter = LogFilter(levels=["WARN"])
        self.assertTrue(log_filter.matches("WARNING something"))

    def test_combined_criteria(self) -> None:
        log_filter = LogFilter(
            search_text="connection",
            levels=["ERROR"],
            case_sensitive=False,
        )
        self.assertEqual(
            log_filter.filter_lines(self.LINES),
            ["10:00:02 ERROR Connection refused"],
        )
        self.assertTrue(log_filter.is_active)

    def test_regex_and_errors_only(self) -> None:
        log_filter = LogFilter(search_text=r"Connection", use_regex=True, errors_only=True)
        self.assertEqual(
            log_filter.filter_lines(self.LINES),
            ["10:00:02 ERROR Connection refused"],
        )


if __name__ == "__main__":
    unittest.main()
