#!/usr/bin/env python3
"""Point d'entrée de LogViewer.

Usage :
    python main.py [fichier_de_log ...]
"""

from __future__ import annotations

import sys

from app.application import Application


def main(argv: list[str] | None = None) -> int:
    """Lance l'application et retourne un code de sortie."""
    arguments = list(sys.argv[1:] if argv is None else argv)
    try:
        app = Application(initial_files=arguments)
        app.run()
    except Exception as exc:  # pragma: no cover - garde-fou global
        print(f"Erreur fatale : {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
