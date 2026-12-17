"""Programmstart: ``python -m openmill`` oder der Befehl ``openmill``."""

from __future__ import annotations

import sys


def main() -> int:
    """Startet die Oberfläche und gibt den Rückgabewert der Qt-Ereignisschleife zurück."""
    # Qt erst hier importieren: so bleibt ``import openmill`` ohne Oberfläche nutzbar.
    from openmill.ui.app import run

    return run(sys.argv)


if __name__ == "__main__":
    sys.exit(main())
