"""Configuration du journal applicatif (module ``logging``)."""

from __future__ import annotations

import logging
import sys

_CONFIGURED = False


def setup_logging(level: int = logging.WARNING) -> logging.Logger:
    """Configure un logger console minimal, une seule fois."""
    global _CONFIGURED
    logger = logging.getLogger("logviewer")
    if not _CONFIGURED:
        handler = logging.StreamHandler(sys.stderr)
        handler.setFormatter(
            logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
        )
        logger.addHandler(handler)
        logger.setLevel(level)
        logger.propagate = False
        _CONFIGURED = True
    return logger


def get_logger(name: str) -> logging.Logger:
    """Retourne un logger enfant du logger applicatif."""
    setup_logging()
    if name.startswith("logviewer"):
        return logging.getLogger(name)
    return logging.getLogger(f"logviewer.{name}")
