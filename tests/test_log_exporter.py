"""Tests unitaires de l'export TXT/CSV et des notifications."""

from __future__ import annotations

import csv
import tempfile
import unittest
from pathlib import Path

from app.core.log_exporter import export_csv, export_lines, export_txt
from app.utils.notifications import format_error_notification


class TestLogExporter(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)

    def test_export_txt(self) -> None:
        target = self.dir / "out.txt"
        lines = ["INFO start", "ERROR fail"]
        count = export_txt(lines, target)
        self.assertEqual(count, 2)
        self.assertEqual(
            target.read_text(encoding="utf-8"),
            "INFO start\nERROR fail\n",
        )

    def test_export_txt_empty(self) -> None:
        target = self.dir / "empty.txt"
        self.assertEqual(export_txt([], target), 0)
        self.assertEqual(target.read_text(encoding="utf-8"), "")

    def test_export_csv(self) -> None:
        target = self.dir / "out.csv"
        lines = ["10:00 INFO start", "10:01 error, with comma", "sans niveau"]
        count = export_csv(lines, target)
        self.assertEqual(count, 3)
        with target.open("r", encoding="utf-8", newline="") as stream:
            rows = list(csv.reader(stream))
        self.assertEqual(rows[0], ["niveau", "ligne"])
        self.assertEqual(rows[1], ["INFO", "10:00 INFO start"])
        self.assertEqual(rows[2], ["ERROR", "10:01 error, with comma"])
        self.assertEqual(rows[3], ["", "sans niveau"])

    def test_export_lines_infers_format_from_extension(self) -> None:
        txt_target = self.dir / "auto.txt"
        csv_target = self.dir / "auto.csv"
        lines = ["ERROR boom"]
        self.assertEqual(export_lines(lines, txt_target), 1)
        self.assertEqual(export_lines(lines, csv_target), 1)
        self.assertEqual(txt_target.read_text(encoding="utf-8"), "ERROR boom\n")
        with csv_target.open("r", encoding="utf-8", newline="") as stream:
            rows = list(csv.reader(stream))
        self.assertEqual(rows[1][0], "ERROR")

    def test_export_lines_explicit_format(self) -> None:
        target = self.dir / "sans_extension"
        export_lines(["WARNING hmm"], target, file_format="csv")
        with target.open("r", encoding="utf-8", newline="") as stream:
            rows = list(csv.reader(stream))
        self.assertEqual(rows[0], ["niveau", "ligne"])
        self.assertEqual(rows[1][0], "WARNING")


class TestNotifications(unittest.TestCase):
    def test_format_single_error(self) -> None:
        title, body = format_error_notification("app.log", ["ERROR boom"])
        self.assertIn("app.log", title)
        self.assertIn("1", title)
        self.assertEqual(body, "ERROR boom")

    def test_format_multiple_errors(self) -> None:
        title, body = format_error_notification(
            "app.log", ["ERROR boom", "CRITICAL crash"]
        )
        self.assertIn("2", title)
        self.assertIn("ERROR boom", body)
        self.assertIn("+1", body)

    def test_format_truncates_long_message(self) -> None:
        _title, body = format_error_notification("app.log", ["ERROR " + "x" * 500])
        self.assertLessEqual(len(body), 200)
        self.assertTrue(body.endswith("…"))


if __name__ == "__main__":
    unittest.main()
