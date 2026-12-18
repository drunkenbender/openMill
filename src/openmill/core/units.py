"""Einheiten und Toleranzen.

Alle Maße intern in Millimetern, Winkel in Grad, Koordinatensystem rechtshändig
mit Y nach oben. Vergleiche immer mit Toleranz, nie mit ``==``.
"""

from __future__ import annotations

import math
import uuid

EPS: float = 1e-6
"""Interne Rechentoleranz (dimensionslos bzw. mm)."""

TOL_COORD: float = 0.001
"""Toleranz für Koordinaten-Vergleiche in mm."""

TOL_LINEAR: float = 0.01
"""Erlaubter Sehnenfehler beim Linearisieren von Bögen und Kurven in mm."""


def almost_equal(a: float, b: float, tol: float = EPS) -> bool:
    """Prüft, ob zwei Zahlen bis auf ``tol`` gleich sind."""
    return abs(a - b) <= tol


def normalize_angle(deg: float) -> float:
    """Bringt einen Winkel in Grad in den Bereich [0, 360)."""
    result = math.fmod(deg, 360.0)
    if result < 0.0:
        result += 360.0
    # -1e-15 würde sonst zu 360.0 werden
    if result >= 360.0:
        result = 0.0
    return result


def new_id() -> str:
    """Erzeugt eine neue, eindeutige ID für Elemente und Bearbeitungen."""
    return uuid.uuid4().hex


def fmt_num(value: float, decimals: int = 3) -> str:
    """Zahl für deutsche Meldungen: Komma als Dezimalzeichen, z. B. ``0,500``."""
    return f"{value:.{decimals}f}".replace(".", ",")
