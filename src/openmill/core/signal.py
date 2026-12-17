"""Einfache Signal-Klasse ohne Qt (Beobachter-Muster).

Der Kern soll ohne Oberfläche testbar bleiben, darf also kein Qt-Signal
benutzen. Die Oberfläche verbindet sich mit ``connect`` und wird bei
``emit`` aufgerufen.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

Callback = Callable[..., Any]


class Signal:
    """Liste von Rückruf-Funktionen, die bei ``emit`` der Reihe nach laufen."""

    def __init__(self) -> None:
        self._callbacks: list[Callback] = []

    def connect(self, callback: Callback) -> None:
        """Rückruf anmelden (doppelte Anmeldung wird ignoriert)."""
        if callback not in self._callbacks:
            self._callbacks.append(callback)

    def disconnect(self, callback: Callback) -> None:
        """Rückruf abmelden. Unbekannte Rückrufe lösen ValueError aus."""
        self._callbacks.remove(callback)

    def emit(self, *args: Any) -> None:
        """Alle angemeldeten Rückrufe aufrufen."""
        for callback in list(self._callbacks):
            callback(*args)
