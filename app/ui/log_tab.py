"""Onglet de visualisation d'un fichier de log en temps réel."""

from __future__ import annotations

import queue
import time
import tkinter as tk
from collections import deque
from pathlib import Path
from tkinter import ttk
from typing import Any, Callable

from app.config import AppConfig, get_theme
from app.core.file_handler import get_file_stats
from app.core.log_filter import LogFilter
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
    STATUS_STARTING,
    STATUS_STOPPED,
    LogEvent,
    LogMonitor,
)
from app.core.log_parser import (
    ERROR_LEVELS,
    LEVEL_PRIORITY,
    compile_custom_patterns,
    detect_level,
    level_tag,
)
from app.utils.helpers import format_mtime, human_readable_size
from app.utils.notifications import (
    format_error_notification,
    send_desktop_notification,
)

STATUS_LABELS: dict[str, str] = {
    STATUS_STARTING: "Démarrage…",
    STATUS_RUNNING: "Surveillance active",
    STATUS_PAUSED: "En pause",
    STATUS_STOPPED: "Surveillance arrêtée",
    STATUS_MISSING: "Fichier introuvable",
    STATUS_ERROR: "Erreur d'accès",
}

# Période de consommation de la file de messages de l'interface (ms).
POLL_QUEUE_INTERVAL_MS = 100
# Rafraîchissement des métadonnées du fichier (ticks de 100 ms).
STATS_REFRESH_TICKS = 10


class LogTab(ttk.Frame):
    """Affiche un fichier de log et pilote son :class:`LogMonitor`."""

    def __init__(
        self,
        master: tk.Misc,
        path: Path,
        config: AppConfig,
        font_family: str | None = None,
        on_state_change: Callable[["LogTab"], None] | None = None,
    ) -> None:
        super().__init__(master)
        self.path = Path(path)
        self.config = config
        self._on_state_change = on_state_change
        self._theme = get_theme(config.theme)
        self._font_family = font_family or config.font_family

        # État d'affichage
        self._lines: deque[tuple[int, str]] = deque()
        self._line_counter = 0
        self._displayed_count = 0
        self._error_count = 0
        self._level_counts: dict[str, int] = {level: 0 for level in LEVEL_PRIORITY}
        self._filter = LogFilter()
        self._status = STATUS_STARTING
        self._last_error: str | None = None
        self._paused = False
        self._monitor_ready = False
        self.auto_scroll = bool(config.auto_scroll)

        # Motifs Regex personnalisés et notifications
        self._custom_patterns: list[tuple[Any, str]] = []
        self._custom_tags: list[str] = []
        self._patterns_snapshot = [dict(item) for item in config.custom_patterns]
        self._last_notification_time: float | None = None

        # Réglages de rendu mémorisés pour détecter les changements
        self._show_numbers = bool(config.show_line_numbers)
        self._highlight_errors = bool(config.highlight_errors)
        self._highlight_warnings = bool(config.highlight_warnings)

        # Métadonnées affichées
        self._file_exists = False
        self._file_size = 0
        self._file_mtime = 0.0

        # Communication thread → interface
        self._queue: queue.Queue = queue.Queue()
        self._monitor = LogMonitor(
            self.path,
            self._queue,
            poll_interval=config.poll_interval,
            encoding=config.default_encoding,
            tail_lines=config.tail_lines,
        )
        self._poll_job: str | None = None
        self._ticks = 0
        self._closed = False

        self._build_ui()
        self._apply_theme_to_widgets()
        self._refresh_file_info()
        self._monitor.start()
        self._poll_job = self.after(POLL_QUEUE_INTERVAL_MS, self._poll_queue)

    # ------------------------------------------------------------------ #
    # Construction de l'interface
    # ------------------------------------------------------------------ #
    def _build_ui(self) -> None:
        self.rowconfigure(0, weight=1)
        self.columnconfigure(0, weight=1)

        self.text = tk.Text(
            self,
            wrap="none",
            state="disabled",
            undo=False,
            relief="flat",
            borderwidth=0,
            padx=6,
            pady=4,
            highlightthickness=0,
            font=(self._font_family, self.config.font_size),
        )
        self.vbar = ttk.Scrollbar(self, orient="vertical", command=self.text.yview)
        self.hbar = ttk.Scrollbar(self, orient="horizontal", command=self.text.xview)
        self.text.configure(
            yscrollcommand=self.vbar.set,
            xscrollcommand=self.hbar.set,
        )

        self.text.grid(row=0, column=0, sticky="nsew")
        self.vbar.grid(row=0, column=1, sticky="ns")
        self.hbar.grid(row=1, column=0, sticky="ew")

    def _apply_theme_to_widgets(self) -> None:
        theme = self._theme
        self.text.configure(
            bg=theme["text_bg"],
            fg=theme["text_fg"],
            insertbackground=theme["text_fg"],
            selectbackground=theme["select_bg"],
            selectforeground=theme["select_fg"],
            font=(self._font_family, self.config.font_size),
        )
        colors = theme["level_colors"]
        self.text.tag_configure("critical", foreground=colors["critical"])
        self.text.tag_configure("error", foreground=colors["error"])
        self.text.tag_configure("warning", foreground=colors["warning"])
        self.text.tag_configure("info", foreground=colors["info"])
        self.text.tag_configure("debug", foreground=colors["debug"])
        self.text.tag_configure("trace", foreground=colors["trace"])
        self._configure_custom_tags()

    def _configure_custom_tags(self) -> None:
        """Compile et configure les tags des motifs Regex personnalisés."""
        compiled = compile_custom_patterns(self.config.custom_patterns)
        new_tags: list[str] = []
        new_patterns: list[tuple[Any, str]] = []
        for index, (regex, color) in enumerate(compiled):
            tag = f"custom_pattern_{index}"
            try:
                self.text.tag_configure(tag, foreground=color)
            except tk.TclError:
                continue
            new_tags.append(tag)
            new_patterns.append((regex, tag))
        for old_tag in self._custom_tags:
            if old_tag not in new_tags:
                try:
                    self.text.tag_delete(old_tag)
                except tk.TclError:
                    pass
        self._custom_tags = new_tags
        self._custom_patterns = new_patterns

    # ------------------------------------------------------------------ #
    # Application dynamique de la configuration et du thème
    # ------------------------------------------------------------------ #
    def apply_theme(self, theme: dict[str, Any], font_family: str) -> None:
        """Applique un thème et une police à l'onglet."""
        self._theme = theme
        self._font_family = font_family
        self._apply_theme_to_widgets()

    def apply_config_changes(self) -> None:
        """Applique les modifications de configuration aux réglages locaux."""
        self._monitor.poll_interval = max(0.05, float(self.config.poll_interval))
        self._monitor.tail_lines = max(1, int(self.config.tail_lines))
        self.auto_scroll = bool(self.config.auto_scroll)

        patterns_snapshot = [dict(item) for item in self.config.custom_patterns]
        patterns_changed = patterns_snapshot != self._patterns_snapshot
        self._patterns_snapshot = patterns_snapshot
        self._apply_theme_to_widgets()

        needs_rerender = (
            self._show_numbers != self.config.show_line_numbers
            or self._highlight_errors != self.config.highlight_errors
            or self._highlight_warnings != self.config.highlight_warnings
            or patterns_changed
        )
        self._show_numbers = bool(self.config.show_line_numbers)
        self._highlight_errors = bool(self.config.highlight_errors)
        self._highlight_warnings = bool(self.config.highlight_warnings)

        max_lines = max(1, int(self.config.max_display_lines))
        removed_displayed = 0
        while len(self._lines) > max_lines:
            old = self._lines.popleft()
            if self._filter.matches(old[1]):
                removed_displayed += 1
        if removed_displayed:
            self._remove_displayed_prefix(removed_displayed)

        if needs_rerender:
            self._rerender()
        elif self.auto_scroll:
            self.text.see("end")
        self._notify_state()

    # ------------------------------------------------------------------ #
    # Consommation de la file de messages (thread principal)
    # ------------------------------------------------------------------ #
    def _poll_queue(self) -> None:
        if self._closed:
            return
        changed = False
        try:
            while True:
                event = self._queue.get_nowait()
                self._handle_event(event)
                changed = True
        except queue.Empty:
            pass

        self._ticks += 1
        if self._ticks % STATS_REFRESH_TICKS == 0:
            self._refresh_file_info()
            changed = True
        if changed:
            self._notify_state()
        self._poll_job = self.after(POLL_QUEUE_INTERVAL_MS, self._poll_queue)

    def _handle_event(self, event: LogEvent) -> None:
        if event.kind == EVENT_LINES:
            self._append_lines(
                event.data or [], notify_live=self._monitor_ready
            )
        elif event.kind == EVENT_RELOAD:
            self._reset_content()
            self._monitor_ready = False
        elif event.kind == EVENT_STATUS:
            self._status = event.data
            self._monitor_ready = True
        elif event.kind == EVENT_ERROR:
            self._last_error = event.message
        elif event.kind == EVENT_TRUNCATION:
            self._last_error = None
        elif event.kind == EVENT_ROTATION:
            self._last_error = None

    # ------------------------------------------------------------------ #
    # Affichage des lignes
    # ------------------------------------------------------------------ #
    def _format_line(self, line_no: int, line: str) -> str:
        if self._show_numbers:
            return f"{line_no:>7} | {line}"
        return line

    def _tag_for_line(self, line: str) -> tuple[str, ...]:
        for regex, tag in self._custom_patterns:
            if regex.search(line):
                return (tag,)
        level = detect_level(line)
        if level is None:
            return ()
        if level in ("CRITICAL", "ERROR"):
            if not self._highlight_errors:
                return ()
            return ("critical",) if level == "CRITICAL" else ("error",)
        if level == "WARNING":
            if not self._highlight_warnings:
                return ()
            return ("warning",)
        tag = level_tag(level)
        return (tag,) if tag else ()

    def _insert_record(self, record: tuple[int, str]) -> None:
        line_no, line = record
        content = self._format_line(line_no, line) + "\n"
        tags = self._tag_for_line(line)
        if tags:
            self.text.insert("end", content, tags)
        else:
            self.text.insert("end", content)

    def _append_lines(self, lines: list[str], notify_live: bool = False) -> None:
        if not lines:
            return
        error_lines: list[str] = []
        for line in lines:
            level = detect_level(line)
            if level is not None:
                self._level_counts[level] = self._level_counts.get(level, 0) + 1
                if level in ERROR_LEVELS:
                    self._error_count += 1
                    error_lines.append(line)
        self.text.configure(state="normal")
        for line in lines:
            self._line_counter += 1
            record = (self._line_counter, line)
            self._lines.append(record)
            if self._filter.matches(line):
                self._insert_record(record)
                self._displayed_count += 1

        max_lines = max(1, int(self.config.max_display_lines))
        removed_displayed = 0
        while len(self._lines) > max_lines:
            old = self._lines.popleft()
            if self._filter.matches(old[1]):
                removed_displayed += 1
        self.text.configure(state="disabled")
        if removed_displayed:
            self._remove_displayed_prefix(removed_displayed)
        if self.auto_scroll:
            self.text.see("end")
        if notify_live and error_lines:
            self._maybe_notify_errors(error_lines)

    def _maybe_notify_errors(self, error_lines: list[str]) -> None:
        """Avertit l'utilisateur qu'une nouvelle erreur vient d'apparaître."""
        if not self.config.notifications_enabled:
            return
        now = time.monotonic()
        cooldown = float(self.config.notification_cooldown)
        if (
            self._last_notification_time is not None
            and now - self._last_notification_time < cooldown
        ):
            return
        self._last_notification_time = now
        title, body = format_error_notification(self.path.name, error_lines)
        if not send_desktop_notification(title, body):
            try:
                self.bell()
            except tk.TclError:
                pass

    def _remove_displayed_prefix(self, count: int) -> None:
        count = min(count, self._displayed_count)
        if count <= 0:
            return
        self.text.configure(state="normal")
        self.text.delete("1.0", f"{count + 1}.0")
        self.text.configure(state="disabled")
        self._displayed_count -= count

    def _clear_text_widget(self) -> None:
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        self.text.configure(state="disabled")
        self._displayed_count = 0

    def _reset_content(self) -> None:
        self._lines.clear()
        self._line_counter = 0
        self._error_count = 0
        self._level_counts = {level: 0 for level in LEVEL_PRIORITY}
        self._clear_text_widget()

    def _rerender(self) -> None:
        self._clear_text_widget()
        self.text.configure(state="normal")
        for record in self._lines:
            if self._filter.matches(record[1]):
                self._insert_record(record)
                self._displayed_count += 1
        self.text.configure(state="disabled")
        if self.auto_scroll:
            self.text.see("end")

    # ------------------------------------------------------------------ #
    # Commandes utilisateur
    # ------------------------------------------------------------------ #
    def pause(self) -> None:
        """Met la surveillance de cet onglet en pause."""
        if not self._paused:
            self._paused = True
            self._monitor.pause()
            self._notify_state()

    def resume(self) -> None:
        """Reprend la surveillance de cet onglet."""
        if self._paused:
            self._paused = False
            self._monitor.resume()
            self._notify_state()

    def toggle_pause(self) -> None:
        """Bascule entre pause et reprise."""
        if self._paused:
            self.resume()
        else:
            self.pause()

    def clear_display(self) -> None:
        """Efface le contenu affiché sans arrêter la surveillance."""
        self._reset_content()
        self._notify_state()

    def reload(self) -> None:
        """Demande une relecture du fichier depuis la fin."""
        self._monitor.reload()

    def set_auto_scroll(self, value: bool) -> None:
        """Active ou désactive le défilement automatique."""
        self.auto_scroll = bool(value)
        if self.auto_scroll:
            self.text.see("end")

    def set_filter(self, log_filter: LogFilter) -> None:
        """Applique un filtre et réaffiche les lignes correspondantes."""
        self._filter = log_filter
        self._rerender()
        self._notify_state()

    def export_lines(self) -> list[str]:
        """Retourne les lignes correspondant au filtre actif (pour export)."""
        return [record[1] for record in self._lines if self._filter.matches(record[1])]

    def close(self) -> None:
        """Arrête la surveillance et annule les callbacks planifiés."""
        if self._closed:
            return
        self._closed = True
        if self._poll_job is not None:
            try:
                self.after_cancel(self._poll_job)
            except tk.TclError:
                pass
            self._poll_job = None
        self._monitor.stop()

    # ------------------------------------------------------------------ #
    # Informations et notifications
    # ------------------------------------------------------------------ #
    def _refresh_file_info(self) -> None:
        stats = get_file_stats(self.path)
        self._file_exists = stats.exists
        self._file_size = stats.size
        self._file_mtime = stats.mtime

    def _notify_state(self) -> None:
        if self._on_state_change is not None and not self._closed:
            self._on_state_change(self)

    def get_info(self) -> dict[str, Any]:
        """Retourne les informations affichées dans la barre d'état."""
        if self._paused and self._status in (STATUS_STARTING, STATUS_RUNNING):
            status_label = STATUS_LABELS[STATUS_PAUSED]
        elif self._paused and self._status == STATUS_PAUSED:
            status_label = STATUS_LABELS[STATUS_PAUSED]
        else:
            status_label = STATUS_LABELS.get(self._status, self._status)
        if self._file_exists:
            size = human_readable_size(self._file_size)
            mtime = format_mtime(self._file_mtime)
        else:
            size = "—"
            mtime = "—"
        return {
            "path": str(self.path),
            "status_label": status_label,
            "errors": self._error_count,
            "displayed": self._displayed_count,
            "total": len(self._lines),
            "size": size,
            "mtime": mtime,
            "encoding": self._monitor.resolved_encoding,
        }

    def get_statistics(self) -> dict[str, Any]:
        """Retourne les statistiques complètes de l'onglet."""
        info = self.get_info()
        info["level_counts"] = dict(self._level_counts)
        return info

    @property
    def paused(self) -> bool:
        return self._paused

    @property
    def filter(self) -> LogFilter:
        return self._filter

    @property
    def monitor(self) -> LogMonitor:
        return self._monitor
