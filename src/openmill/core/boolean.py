"""Boolesche Operationen auf geschlossenen Konturen (M4.5) mit Clipper2.

``a`` und ``b`` sind Listen geschlossener Polylinien. Innerhalb einer Liste
gilt die Regel „gerade/ungerade“: Eine Kontur in einer anderen ist ein Loch.
Bögen werden zerlegt und im Ergebnis wieder zu Bögen zusammengefasst
(Abweichung ≤ ``tol``).

Ergebnis: geschlossene Konturen, Außenkonturen gegen den Uhrzeigersinn,
Löcher im Uhrzeigersinn (wie in der Fräsbahn-Berechnung üblich).
"""

from __future__ import annotations

import numpy as np
import pyclipr

from openmill.core.entities import Polyline
from openmill.core.offset import SCALE
from openmill.core.polygon import linearize, ring_to_polyline
from openmill.core.vec import Vec2


def _paths(contours: list[Polyline], tol: float) -> list[np.ndarray]:
    paths = []
    for c in contours:
        if not c.closed:
            raise ValueError("Boolesche Operationen gehen nur mit geschlossenen Konturen.")
        pts = linearize(c, tol / 2)
        paths.append(np.array([[p.x, p.y] for p in pts], dtype=float))
    return paths


def _run(a: list[Polyline], b: list[Polyline], op: pyclipr.ClipType, tol: float) -> list[Polyline]:
    layer = (a or b)[0].layer if (a or b) else "L1"
    clip = pyclipr.Clipper()
    clip.scaleFactor = SCALE
    for path in _paths(a, tol):
        clip.addPath(path, pyclipr.PathType.Subject)
    for path in _paths(b, tol):
        clip.addPath(path, pyclipr.PathType.Clip)
    rings = clip.execute(op, pyclipr.FillRule.EvenOdd)
    result: list[Polyline] = []
    for ring in rings:
        pts = [Vec2(float(x), float(y)) for x, y in ring]
        poly = ring_to_polyline(pts, layer, tol)
        if poly is not None:
            result.append(poly)
    return result


def union(a: list[Polyline], b: list[Polyline], tol: float = 0.01) -> list[Polyline]:
    """Vereinigung: alles, was in a oder b liegt."""
    return _run(a, b, pyclipr.ClipType.Union, tol)


def difference(a: list[Polyline], b: list[Polyline], tol: float = 0.01) -> list[Polyline]:
    """Differenz: a ohne b."""
    return _run(a, b, pyclipr.ClipType.Difference, tol)


def intersection(a: list[Polyline], b: list[Polyline], tol: float = 0.01) -> list[Polyline]:
    """Schnittmenge: was in a und in b liegt."""
    return _run(a, b, pyclipr.ClipType.Intersection, tol)


def xor(a: list[Polyline], b: list[Polyline], tol: float = 0.01) -> list[Polyline]:
    """Exklusiv-Oder: was in genau einem von beiden liegt."""
    return _run(a, b, pyclipr.ClipType.Xor, tol)
