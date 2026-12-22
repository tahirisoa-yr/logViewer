"""Notifications système lors de la détection d'erreurs."""

from __future__ import annotations

import logging
import shutil
import subprocess
from typing import Sequence

logger = logging.getLogger(__name__)


def send_desktop_notification(
    title: str, message: str, timeout_ms: int = 5000
) -> bool:
    """Envoie une notification bureau via ``notify-send`` si disponible.

    Retourne ``True`` si une commande de notification a été lancée, ``False``
    sinon (l'appelant peut alors utiliser un repli comme ``bell()``).
    """
    notify_send = shutil.which("notify-send")
    if not notify_send:
        return False
    try:
        subprocess.Popen(
            [notify_send, "-t", str(timeout_ms), title, message],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        return True
    except OSError as exc:
        logger.debug("Échec de notify-send : %s", exc)
        return False


def format_error_notification(
    filename: str, error_lines: Sequence[str]
) -> tuple[str, str]:
    """Construit le titre et le corps d'une notification d'erreur."""
    count = len(error_lines)
    title = f"LogViewer — {count} erreur(s) dans {filename}"
    first = error_lines[0].strip() if error_lines else ""
    if len(first) > 200:
        first = first[:197] + "…"
    if count > 1:
        body = f"{first}\n(+{count - 1} autre(s) erreur(s))"
    else:
        body = first
    return title, body
