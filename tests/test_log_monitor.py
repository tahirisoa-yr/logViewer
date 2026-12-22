"""Tests unitaires de la surveillance de fichiers (LogMonitor)."""

from __future__ import annotations

import os
import queue
import tempfile
import time
import unittest
from pathlib import Path
from typing import Callable

from app.core.log_monitor import (
    EVENT_ERROR,
    EVENT_LINES,
    EVENT_RELOAD,
    EVENT_ROTATION,
    EVENT_STATUS,
    EVENT_TRUNCATION,
    STATUS_ERROR,
    STATUS_MISSING,
    STATUS_PAUSED,
    STATUS_RUNNING,
    STATUS_STOPPED,
    LogEvent,
    LogMonitor,
)


class TestLogMonitor(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)
        self.path = self.dir / "app.log"
        self.queue: queue.Queue = queue.Queue()
        self.monitors: list[LogMonitor] = []

    def tearDown(self) -> None:
        for monitor in self.monitors:
            monitor.stop()

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #
    def _make_monitor(self, **kwargs) -> LogMonitor:
        params = {
            "poll_interval": 0.05,
            "tail_lines": 100,
            "encoding": "utf-8",
        }
        params.update(kwargs)
        monitor = LogMonitor(self.path, self.queue, **params)
        self.monitors.append(monitor)
        return monitor

    def _write(self, content: str) -> None:
        self.path.write_text(content, encoding="utf-8", newline="")

    def _append(self, content: str) -> None:
        with self.path.open("a", encoding="utf-8", newline="") as stream:
            stream.write(content)

    def _collect_events_until(
        self, predicate: Callable[[LogEvent], bool], timeout: float = 3.0
    ) -> list[LogEvent]:
        events: list[LogEvent] = []
        deadline = time.monotonic() + timeout
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                self.fail(
                    f"Événement attendu non reçu en {timeout}s. Événements reçus : {events!r}"
                )
            try:
                event = self.queue.get(timeout=min(0.05, remaining))
            except queue.Empty:
                continue
            events.append(event)
            if predicate(event):
                return events

    def _collect_lines(
        self, expected: list[str], timeout: float = 3.0
    ) -> list[str]:
        collected: list[str] = []
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                event = self.queue.get(timeout=0.05)
            except queue.Empty:
                if all(line in collected for line in expected):
                    return collected
                continue
            if event.kind == EVENT_LINES:
                collected.extend(event.data or [])
            if all(line in collected for line in expected):
                return collected
        self.fail(f"Lignes attendues {expected!r} non reçues. Reçu : {collected!r}")

    def _collect_during(self, duration: float) -> list[LogEvent]:
        events: list[LogEvent] = []
        deadline = time.monotonic() + duration
        while time.monotonic() < deadline:
            try:
                events.append(self.queue.get(timeout=0.02))
            except queue.Empty:
                continue
        return events

    @staticmethod
    def _lines_from(events: list[LogEvent]) -> list[str]:
        lines: list[str] = []
        for event in events:
            if event.kind == EVENT_LINES:
                lines.extend(event.data or [])
        return lines

    # ------------------------------------------------------------------ #
    # Tests
    # ------------------------------------------------------------------ #
    def test_initial_tail_and_new_lines(self) -> None:
        self._write("line 1\nline 2\nline 3\nline 4\n")
        monitor = self._make_monitor(tail_lines=2)
        monitor.start()

        events = self._collect_events_until(
            lambda e: e.kind == EVENT_STATUS and e.data == STATUS_RUNNING
        )
        self.assertEqual(self._lines_from(events), ["line 3", "line 4"])

        self._append("line 5\n")
        lines = self._collect_lines(["line 5"])
        self.assertIn("line 5", lines)
        self.assertNotIn("line 1", lines)

    def test_empty_file_then_new_lines(self) -> None:
        self._write("")
        monitor = self._make_monitor()
        monitor.start()
        events = self._collect_events_until(
            lambda e: e.kind == EVENT_STATUS and e.data == STATUS_RUNNING
        )
        self.assertEqual(self._lines_from(events), [])

        self._append("hello\n")
        self.assertIn("hello", self._collect_lines(["hello"]))

    def test_pause_and_resume(self) -> None:
        self._write("start\n")
        monitor = self._make_monitor()
        monitor.start()
        self._collect_events_until(
            lambda e: e.kind == EVENT_STATUS and e.data == STATUS_RUNNING
        )

        monitor.pause()
        self._collect_events_until(
            lambda e: e.kind == EVENT_STATUS and e.data == STATUS_PAUSED
        )
        self.assertTrue(monitor.is_paused)

        self._append("paused line\n")
        events = self._collect_during(0.3)
        self.assertNotIn("paused line", self._lines_from(events))

        monitor.resume()
        self.assertIn("paused line", self._collect_lines(["paused line"]))
        self.assertFalse(monitor.is_paused)

    def test_truncation_detection(self) -> None:
        self._write("first line\nsecond line\nthird line\n")
        monitor = self._make_monitor()
        monitor.start()
        self._collect_events_until(
            lambda e: e.kind == EVENT_STATUS and e.data == STATUS_RUNNING
        )

        self._write("new\n")
        self._collect_events_until(lambda e: e.kind == EVENT_TRUNCATION)
        self.assertIn("new", self._collect_lines(["new"]))

    def test_rotation_detection(self) -> None:
        self._write("old content\n")
        monitor = self._make_monitor()
        monitor.start()
        self._collect_events_until(
            lambda e: e.kind == EVENT_STATUS and e.data == STATUS_RUNNING
        )

        rotated = self.dir / "rotated.tmp"
        rotated.write_text("rotated line\n", encoding="utf-8")
        os.replace(rotated, self.path)

        self._collect_events_until(lambda e: e.kind == EVENT_ROTATION)
        self.assertIn("rotated line", self._collect_lines(["rotated line"]))

    def test_missing_file_then_recreated(self) -> None:
        self._write("alive\n")
        monitor = self._make_monitor()
        monitor.start()
        self._collect_events_until(
            lambda e: e.kind == EVENT_STATUS and e.data == STATUS_RUNNING
        )

        self.path.unlink()
        self._collect_events_until(
            lambda e: e.kind == EVENT_STATUS and e.data == STATUS_MISSING
        )

        self.path.write_text("back again\n", encoding="utf-8")
        self.assertIn("back again", self._collect_lines(["back again"]))

    def test_reload_reads_tail_again(self) -> None:
        self._write("line 1\nline 2\nline 3\nline 4\nline 5\n")
        monitor = self._make_monitor(tail_lines=2)
        monitor.start()
        events = self._collect_events_until(
            lambda e: e.kind == EVENT_STATUS and e.data == STATUS_RUNNING
        )
        self.assertEqual(self._lines_from(events), ["line 4", "line 5"])

        self._append("line 6\n")
        monitor.reload()
        self._collect_events_until(lambda e: e.kind == EVENT_RELOAD)
        lines = self._collect_lines(["line 5", "line 6"])
        self.assertIn("line 5", lines)
        self.assertIn("line 6", lines)

    def test_stop_terminates_thread(self) -> None:
        self._write("data\n")
        monitor = self._make_monitor()
        monitor.start()
        self._collect_events_until(
            lambda e: e.kind == EVENT_STATUS and e.data == STATUS_RUNNING
        )
        self.assertTrue(monitor.is_running)

        monitor.stop()
        self.assertFalse(monitor.is_running)
        self._collect_events_until(
            lambda e: e.kind == EVENT_STATUS and e.data == STATUS_STOPPED,
            timeout=1.0,
        )

    def test_stop_while_paused(self) -> None:
        self._write("data\n")
        monitor = self._make_monitor()
        monitor.start()
        self._collect_events_until(
            lambda e: e.kind == EVENT_STATUS and e.data == STATUS_RUNNING
        )
        monitor.pause()
        monitor.stop()
        self.assertFalse(monitor.is_running)

    def test_start_missing_file_reports_error(self) -> None:
        monitor = self._make_monitor()
        monitor.start()
        self._collect_events_until(lambda e: e.kind == EVENT_ERROR)
        self._collect_events_until(
            lambda e: e.kind == EVENT_STATUS and e.data == STATUS_ERROR
        )
        self._collect_events_until(
            lambda e: e.kind == EVENT_STATUS and e.data == STATUS_STOPPED
        )
        self.assertFalse(monitor.is_running)

    def test_auto_encoding_detection(self) -> None:
        self.path.write_bytes("café\n".encode("latin-1"))
        monitor = self._make_monitor(encoding="auto", tail_lines=10)
        monitor.start()
        events = self._collect_events_until(
            lambda e: e.kind == EVENT_STATUS and e.data == STATUS_RUNNING
        )
        self.assertEqual(self._lines_from(events), ["café"])
        self.assertIn(monitor.resolved_encoding, ("cp1252", "latin-1"))

    def test_invalid_encoding_falls_back(self) -> None:
        self._write("ok\n")
        monitor = self._make_monitor(encoding="encodage-inconnu")
        monitor.start()
        events = self._collect_events_until(
            lambda e: e.kind == EVENT_STATUS and e.data == STATUS_RUNNING
        )
        self.assertEqual(self._lines_from(events), ["ok"])


if __name__ == "__main__":
    unittest.main()
