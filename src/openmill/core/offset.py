"""Offset (Abstand) für Konturen (M4.4) mit Clipper2 über pyclipr.

Positiver Abstand macht jede geschlossene Kontur größer (außen), negativer
kleiner (innen) – unabhängig vom Umlaufsinn. Jede Kontur wird einzeln
versetzt; Inseln in Taschen behandelt später die Fräsbahn (M7).

Das Ergebnis besteht wieder aus Linien und Bögen (siehe
:mod:`openmill.core.polygon`).
"""

from __future__ import annotations

import numpy as np
import pyclipr

from openmill.core.entities import Polyline
from openmill.core.polygon import as_ccw, linearize, ring_to_polyline
from openmill.core.units import EPS
from openmill.core.vec import Vec2

SCALE = 100_000
"""Clipper rechnet mit ganzen Zahlen: 1 mm = 100 000 Einheiten (0,01 µm)."""

_JOINS = {
    "round": pyclipr.JoinType.Round,
    "miter": pyclipr.JoinType.Miter,
    "square": pyclipr.JoinType.Square,
}


def _to_array(points: list[Vec2]) -> np.ndarray:
    return np.array([[p.x, p.y] for p in points], dtype=float)


def _to_points(arr: np.ndarray) -> list[Vec2]:
    return [Vec2(float(x), float(y)) for x, y in arr]


def offset(
    c: list[Polyline], distance: float, join: str = "round", tol: float = 0.01
) -> list[Polyline]:
    """Versetzt geschlossene Konturen um ``distance`` (mm, + außen, − innen).

    ``join``: Ecken außen ``round`` (Bogen), ``miter`` (spitz) oder ``square``.
    Eine Kontur, die beim Verkleinern verschwindet, fällt weg. Offene
    Polylinien lösen ValueError aus.
    """
    if join not in _JOINS:
        raise ValueError(f"Unbekannte Eckenart {join!r}: erlaubt sind round, miter, square.")
    result: list[Polyline] = []
    for contour in c:
        if not contour.closed:
            raise ValueError("Offset geht nur für geschlossene Konturen.")
        if abs(distance) < EPS:
            result.append(contour)
            continue
        # feiner zerlegen, damit nach dem Versetzen die Summe der Fehler ≤ tol bleibt
        pts = as_ccw(linearize(contour, tol / 4))
        off = pyclipr.ClipperOffset()
        off.scaleFactor = SCALE
        off.arcTolerance = tol / 4 * SCALE
        off.miterLimit = 10.0
        off.addPath(_to_array(pts), _JOINS[join], pyclipr.EndType.Polygon)
        for ring in off.execute(distance):
            poly = ring_to_polyline(as_ccw(_to_points(ring)), contour.layer, tol)
            if poly is not None:
                result.append(poly)
    return result
