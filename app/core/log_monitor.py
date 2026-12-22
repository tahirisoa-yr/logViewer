"""Surveillance non bloquante d'un fichier de log dans un thread dédié."""

from __future__ import annotations

import logging
import queue
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.core.file_handler import detect_encoding
from app.core.log_reader import LogReader
from app.utils.helpers import is_valid_encoding, safe_encoding

logger = logging.getLogger(__name__)

# Types d'événements transmis à l'interface via la Queue.
EVENT_LINES = "lines"
EVENT_STATUS = "status"
EVENT_ERROR = "error"
EVENT_ROTATION = "rotation"
EVENT_TRUNCATION = "truncation"
EVENT_RELOAD = "reload"

# États de surveillance.
STATUS_STARTING = "starting"
STATUS_RUNNING = "running"
STATUS_PAUSED = "paused"
STATUS_STOPPED = "stopped"
STATUS_MISSING = "missing"
STATUS_ERROR = "error"


@dataclass
class LogEvent:
    """Événement émis par :class:`LogMonitor` vers la file de messages."""

    kind: str
    data: Any = None
    message: str = ""


class LogMonitor:
    """Surveille un fichier de log et transmet les nouveautés via une Queue.

    Le thread de surveillance ne touche jamais à Tkinter : il dépose des
    :class:`LogEvent` dans ``output_queue``. L'interface les consomme depuis
    le thread principal avec ``after()``.
    """

    def __init__(
        self,
        path: str | Path,
        output_queue: queue.Queue,
        poll_interval: float = 0.5,
        encoding: str = "utf-8",
        tail_lines: int = 500,
    ) -> None:
        self.path = Path(path)
        self.queue = output_queue
        self.poll_interval = max(0.05, float(poll_interval))
        self.encoding = encoding
        self.tail_lines = max(1, int(tail_lines))

        self._stop_event = threading.Event()
        self._pause_event = threading.Event()
        self._reload_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._reader: LogReader | None = None
        self._resolved_encoding: str | None = None
        self._inode: int | None = None
        self._device: int | None = None
        self._missing_reported = False
        self._error_reported: str | None = None
        self._lock = threading.Lock()

    # ------------------------------------------------------------------ #
    # API publique
    # ------------------------------------------------------------------ #
    def start(self) -> None:
        """Démarre le thread de surveillance."""
        if self.is_running:
            return
        self._stop_event.clear()
        self._pause_event.clear()
        self._reload_event.clear()
        self._missing_reported = False
        self._error_reported = None
        self._thread = threading.Thread(
            target=self._run,
            name=f"LogMonitor-{self.path.name}",
            daemon=True,
        )
        self._thread.start()

    def pause(self) -> None:
        """Met la surveillance en pause (la lecture reprendra au même point)."""
        self._pause_event.set()
        if self.is_running:
            self._emit(LogEvent(EVENT_STATUS, STATUS_PAUSED))

    def resume(self) -> None:
        """Reprend la surveillance après une pause."""
        self._pause_event.clear()
        if self.is_running:
            self._emit(LogEvent(EVENT_STATUS, STATUS_RUNNING))

    def reload(self) -> None:
        """Demande au thread de relire le fichier depuis la fin."""
        if self.is_running:
            self._reload_event.set()

    def stop(self, timeout: float = 2.0) -> None:
        """Arrête proprement le thread de surveillance."""
        self._stop_event.set()
        thread = self._thread
        if (
            thread is not None
            and thread.is_alive()
            and thread is not threading.current_thread()
        ):
            thread.join(timeout)
        self._thread = None

    @property
    def is_running(self) -> bool:
        """Indique si le thread de surveillance est actif."""
        return self._thread is not None and self._thread.is_alive()

    @property
    def is_paused(self) -> bool:
        """Indique si la surveillance est en pause."""
        return self._pause_event.is_set()

    @property
    def resolved_encoding(self) -> str:
        """Encodage réellement utilisé pour la lecture."""
        return self._resolved_encoding or safe_encoding(self.encoding)

    # ------------------------------------------------------------------ #
    # Boucle interne du thread
    # ------------------------------------------------------------------ #
    def _emit(self, event: LogEvent) -> None:
        try:
            self.queue.put_nowait(event)
        except Exception:  # pragma: no cover - file illimitée en pratique
            logger.exception("Impossible de déposer un événement dans la file")

    def _resolve_encoding(self) -> str:
        if not self.encoding or str(self.encoding).lower() in ("auto", "detect"):
            try:
                resolved = detect_encoding(self.path, fallback="utf-8")
            except OSError:
                resolved = "utf-8"
        elif is_valid_encoding(self.encoding):
            resolved = self.encoding
        else:
            logger.warning("Encodage invalide %r, repli sur utf-8", self.encoding)
            resolved = "utf-8"
        self._resolved_encoding = resolved
        return resolved

    def _run(self) -> None:
        try:
            self._initialize()
            if not self._stop_event.is_set():
                status = STATUS_PAUSED if self._pause_event.is_set() else STATUS_RUNNING
                self._emit(LogEvent(EVENT_STATUS, status))
            while not self._stop_event.is_set():
                if self._reload_event.is_set():
                    self._reload_event.clear()
                    self._do_reload()
                if not self._pause_event.is_set():
                    self._poll_once()
                self._stop_event.wait(self.poll_interval)
        except Exception as exc:
            logger.exception("Erreur inattendue dans LogMonitor")
            self._emit(LogEvent(EVENT_ERROR, message=str(exc)))
            self._emit(LogEvent(EVENT_STATUS, STATUS_ERROR))
        finally:
            self._close_reader()
            self._emit(LogEvent(EVENT_STATUS, STATUS_STOPPED))

    def _initialize(self) -> None:
        """Ouvre le fichier et transmet les dernières lignes existantes."""
        encoding = self._resolve_encoding()
        reader = LogReader(self.path, encoding)
        reader.open(at_end=False)
        tail = reader.read_tail(self.tail_lines)
        self._set_reader(reader)
        self._missing_reported = False
        if tail:
            self._emit(LogEvent(EVENT_LINES, tail))

    def _set_reader(self, reader: LogReader) -> None:
        old = self._reader
        self._reader = reader
        self._inode = reader.inode
        self._device = reader.device
        if old is not None and old is not reader:
            old.close()

    def _close_reader(self) -> None:
        with self._lock:
            reader = self._reader
            self._reader = None
        if reader is not None:
            try:
                reader.close()
            except OSError:
                logger.debug("Erreur lors de la fermeture du lecteur", exc_info=True)

    def _poll_once(self) -> None:
        """Vérifie les modifications du fichier et lit les nouvelles lignes."""
        try:
            stat = self.path.stat()
        except FileNotFoundError:
            self._report_missing()
            return
        except PermissionError as exc:
            self._report_error(f"Accès refusé : {self.path} ({exc})")
            return
        except OSError as exc:
            self._report_error(f"Impossible d'accéder au fichier : {exc}")
            return

        if self._missing_reported:
            self._missing_reported = False
            self._emit(LogEvent(EVENT_STATUS, STATUS_RUNNING))

        if self._error_reported is not None:
            self._error_reported = None
            self._emit(LogEvent(EVENT_STATUS, STATUS_RUNNING))

        inode = getattr(stat, "st_ino", 0)
        device = getattr(stat, "st_dev", 0)
        if (
            self._inode is not None
            and inode
            and (inode != self._inode or device != self._device)
        ):
            if not self._rotate():
                return
        elif self._reader is not None and stat.st_size < self._reader.offset:
            self._truncate()

        reader = self._reader
        if reader is None:
            return
        try:
            lines = reader.read_lines()
        except OSError as exc:
            self._report_error(f"Erreur de lecture : {exc}")
            return
        if lines:
            self._emit(LogEvent(EVENT_LINES, lines))

    def _report_missing(self) -> None:
        if not self._missing_reported:
            self._missing_reported = True
            self._emit(LogEvent(EVENT_STATUS, STATUS_MISSING))
            self._emit(
                LogEvent(EVENT_ERROR, message=f"Fichier introuvable : {self.path}")
            )

    def _report_error(self, message: str) -> None:
        if self._error_reported != message:
            self._error_reported = message
            self._emit(LogEvent(EVENT_ERROR, message=message))
            self._emit(LogEvent(EVENT_STATUS, STATUS_ERROR))

    def _rotate(self) -> bool:
        """Rouvre le fichier après rotation (inode modifié)."""
        try:
            new_reader = LogReader(self.path, self._resolve_encoding())
            new_reader.open(at_end=False)
        except OSError as exc:
            self._report_error(f"Impossible de rouvrir le fichier : {exc}")
            return False

        old_reader = self._reader
        if old_reader is not None:
            partial = old_reader.flush_partial()
            if partial:
                self._emit(LogEvent(EVENT_LINES, [partial]))
        self._set_reader(new_reader)
        self._emit(LogEvent(EVENT_ROTATION, str(self.path)))
        return True

    def _truncate(self) -> None:
        """Réinitialise le lecteur après troncature du fichier."""
        reader = self._reader
        if reader is None:
            return
        partial = reader.flush_partial()
        if partial:
            self._emit(LogEvent(EVENT_LINES, [partial]))
        reader.reset()
        self._emit(LogEvent(EVENT_TRUNCATION, str(self.path)))

    def _do_reload(self) -> None:
        """Recharge les dernières lignes du fichier."""
        try:
            new_reader = LogReader(self.path, self._resolve_encoding())
            new_reader.open(at_end=False)
            tail = new_reader.read_tail(self.tail_lines)
        except OSError as exc:
            self._report_error(f"Impossible de recharger le fichier : {exc}")
            return

        self._set_reader(new_reader)
        self._missing_reported = False
        self._error_reported = None
        self._emit(LogEvent(EVENT_RELOAD))
        if tail:
            self._emit(LogEvent(EVENT_LINES, tail))
        status = STATUS_PAUSED if self._pause_event.is_set() else STATUS_RUNNING
        self._emit(LogEvent(EVENT_STATUS, status))
