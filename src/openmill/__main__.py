"""Programmstart: ``python -m openmill`` oder der Befehl ``openmill``.

Aufruf::

    openmill                      Programm starten
    openmill teil.omp             Programm starten und Projekt öffnen
                                  (so öffnet auch ein Doppelklick auf .omp)
    openmill --smoke-test x.anc   Selbsttest ohne Fenster: Beispielprojekt
                                  öffnen, G-Code nach x.anc schreiben, Ende
    openmill --version            Versionsnummer ausgeben
"""

from __future__ import annotations

import sys


def main(argv: list[str] | None = None) -> int:
    """Startet die Oberfläche und gibt den Rückgabewert der Qt-Ereignisschleife zurück."""
    args = list(sys.argv if argv is None else argv)
    if "--version" in args[1:]:
        from openmill import __version__

        if sys.stdout is not None:
            print(__version__)
        return 0
    if "--smoke-test" in args[1:]:
        i = args.index("--smoke-test")
        out = args[i + 1] if i + 1 < len(args) else "openmill-selbsttest.anc"
        # Qt erst hier importieren: so bleibt ``import openmill`` ohne Oberfläche nutzbar.
        from openmill.ui.app import smoke_test

        return smoke_test(out)
    from openmill.ui.app import run

    return run(args)


if __name__ == "__main__":
    sys.exit(main())
