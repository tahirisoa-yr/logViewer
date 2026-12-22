"""Tests unitaires de LogReader et des utilitaires fichiers."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from app.core.file_handler import (
    FileAccessError,
    detect_encoding,
    read_tail,
    validate_file,
)
from app.core.log_reader import LogReader, LogReaderError


class TestLogReader(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)
        self.path = self.dir / "test.log"

    def _write(self, content: str, encoding: str = "utf-8") -> None:
        self.path.write_text(content, encoding=encoding, newline="")

    def _append(self, content: str, encoding: str = "utf-8") -> None:
        with self.path.open("a", encoding=encoding, newline="") as stream:
            stream.write(content)

    def test_read_lines_from_start_and_incremental(self) -> None:
        self._write("line1\nline2\n")
        reader = LogReader(self.path)
        self.addCleanup(reader.close)
        reader.open()
        self.assertEqual(reader.read_lines(), ["line1", "line2"])
        self.assertEqual(reader.read_lines(), [])

        self._append("line3\n")
        self.assertEqual(reader.read_lines(), ["line3"])

    def test_incomplete_line_is_buffered(self) -> None:
        self._write("partial")
        reader = LogReader(self.path)
        self.addCleanup(reader.close)
        reader.open()
        self.assertEqual(reader.read_lines(), [])
        self.assertEqual(reader.partial, "partial")

        self._append("-end\n")
        self.assertEqual(reader.read_lines(), ["partial-end"])
        self.assertEqual(reader.partial, "")

    def test_flush_partial(self) -> None:
        self._write("abc")
        reader = LogReader(self.path)
        self.addCleanup(reader.close)
        reader.open()
        self.assertEqual(reader.read_lines(), [])
        self.assertEqual(reader.flush_partial(), "abc")
        self.assertIsNone(reader.flush_partial())

    def test_open_at_end_skips_existing_content(self) -> None:
        self._write("old1\nold2\n")
        reader = LogReader(self.path)
        self.addCleanup(reader.close)
        reader.open(at_end=True)
        self.assertEqual(reader.read_lines(), [])

        self._append("new\n")
        self.assertEqual(reader.read_lines(), ["new"])

    def test_read_tail_positions_at_end(self) -> None:
        self._write("".join(f"line {i}\n" for i in range(1, 11)))
        reader = LogReader(self.path)
        self.addCleanup(reader.close)
        reader.open()
        tail = reader.read_tail(3)
        self.assertEqual(tail, ["line 8", "line 9", "line 10"])
        self.assertEqual(reader.offset, self.path.stat().st_size)
        self.assertEqual(reader.read_lines(), [])

        self._append("line 11\n")
        self.assertEqual(reader.read_lines(), ["line 11"])

    def test_read_tail_limits_lines_on_large_file(self) -> None:
        self._write("".join(f"ligne {i}\n" for i in range(5000)))
        reader = LogReader(self.path)
        self.addCleanup(reader.close)
        reader.open()
        tail = reader.read_tail(5)
        self.assertEqual(tail, [f"ligne {i}" for i in range(4995, 5000)])

    def test_reset_after_truncation(self) -> None:
        self._write("aaaa\nbbbb\n")
        reader = LogReader(self.path)
        self.addCleanup(reader.close)
        reader.open()
        self.assertEqual(reader.read_lines(), ["aaaa", "bbbb"])

        self._write("new\n")
        reader.reset()
        self.assertEqual(reader.offset, 0)
        self.assertEqual(reader.read_lines(), ["new"])

    def test_windows_line_endings(self) -> None:
        self.path.write_bytes(b"alpha\r\nbeta\r\n")
        reader = LogReader(self.path)
        self.addCleanup(reader.close)
        reader.open()
        self.assertEqual(reader.read_lines(), ["alpha", "beta"])

    def test_latin1_encoding(self) -> None:
        self.path.write_bytes("café\n".encode("latin-1"))
        reader = LogReader(self.path, encoding="latin-1")
        self.addCleanup(reader.close)
        reader.open()
        self.assertEqual(reader.read_lines(), ["café"])

    def test_invalid_utf8_does_not_crash(self) -> None:
        self.path.write_bytes(b"ok\n\xff\xfe\n")
        reader = LogReader(self.path, encoding="utf-8")
        self.addCleanup(reader.close)
        reader.open()
        lines = reader.read_lines()
        self.assertEqual(len(lines), 2)
        self.assertEqual(lines[0], "ok")
        self.assertIn("\ufffd", lines[1])

    def test_utf8_bom_is_stripped_in_tail(self) -> None:
        self.path.write_bytes(b"\xef\xbb\xbfhello\nworld\n")
        reader = LogReader(self.path, encoding="utf-8-sig")
        self.addCleanup(reader.close)
        reader.open()
        self.assertEqual(reader.read_tail(10), ["hello", "world"])

    def test_invalid_encoding_raises(self) -> None:
        with self.assertRaises(ValueError):
            LogReader(self.path, encoding="encodage-inexistant")

    def test_read_without_open_raises(self) -> None:
        reader = LogReader(self.path)
        with self.assertRaises(LogReaderError):
            reader.read_lines()
        with self.assertRaises(LogReaderError):
            reader.reset()

    def test_open_missing_file_raises(self) -> None:
        reader = LogReader(self.dir / "absent.log")
        with self.assertRaises(FileNotFoundError):
            reader.open()


class TestFileHandler(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)
        self.path = self.dir / "sample.log"

    def test_validate_file_accepts_existing_file(self) -> None:
        self.path.write_text("data\n", encoding="utf-8")
        resolved = validate_file(self.path)
        self.assertEqual(resolved, self.path.resolve())

    def test_validate_file_rejects_missing_and_directory(self) -> None:
        with self.assertRaises(FileAccessError):
            validate_file(self.dir / "missing.log")
        with self.assertRaises(FileAccessError):
            validate_file(self.dir)
        with self.assertRaises(FileAccessError):
            validate_file("")

    def test_detect_encoding_utf8(self) -> None:
        self.path.write_text("héllo\n", encoding="utf-8")
        self.assertEqual(detect_encoding(self.path), "utf-8")

    def test_detect_encoding_utf8_bom(self) -> None:
        self.path.write_bytes(b"\xef\xbb\xbfhello\n")
        self.assertEqual(detect_encoding(self.path), "utf-8-sig")

    def test_detect_encoding_latin1(self) -> None:
        # 0x81 n'est pas valide en cp1252 → repli latin-1
        self.path.write_bytes(b"texte \x81\n")
        self.assertEqual(detect_encoding(self.path), "latin-1")

    def test_detect_encoding_empty_file(self) -> None:
        self.path.write_bytes(b"")
        self.assertEqual(detect_encoding(self.path), "utf-8")

    def test_read_tail_and_line_count(self) -> None:
        self.path.write_text("a\nb\nc\nd\n", encoding="utf-8")
        self.assertEqual(read_tail(self.path, 2), ["c", "d"])
        self.assertEqual(read_tail(self.path, 0), [])
        self.assertEqual(read_tail(self.path, 100), ["a", "b", "c", "d"])


if __name__ == "__main__":
    unittest.main()
