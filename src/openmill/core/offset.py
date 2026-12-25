"""Offset (Abstand) für Konturen (M4.4) mit Clipper2 über pyclipr.

Positiver Abstand macht jede geschlossene Kontur größer (außen), negativer
kleiner (innen) – unabhängig vom Umlaufsinn. Jede Kontur wird einzeln
versetzt; Inseln in Taschen behandelt später die Fräsbahn (M7).

Das Ergebnis besteht wieder aus Linien und Bögen (siehe
:mod:`openmill.core.polygon`).
"""

from __future__ import annotations

import math

import numpy as np
import pyclipr

from openmill.core.entities import Polyline, Segment
from openmill.core.intersect import intersect_segments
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


# ---------------------------------------------------------------------------
# Offene Linienzüge seitlich versetzen (Erik, Video 25.12.: links/rechts fräsen)
# ---------------------------------------------------------------------------
def _offset_segment(s: Segment, d: float) -> Segment | None:
    """Teilstück um ``d`` nach links (in Fahrtrichtung) versetzen; None = verschwindet."""
    if not s.is_arc:
        n = (s.end - s.start).normalized().perp_left()
        return Segment(s.start + n * d, s.end + n * d)
    c = s.center
    ccw = s.sweep_rad > 0
    r = s.radius - d if ccw else s.radius + d  # links von GUZ-Bogen = zur Mitte hin
    if r <= EPS:
        return None
    return Segment(c + (s.start - c).normalized() * r, c + (s.end - c).normalized() * r, s.bulge)


def _retarget(s: Segment, start: Vec2, end: Vec2) -> Segment:
    """Teilstück mit neuen Endpunkten (Bogen behält Mittelpunkt und Drehsinn)."""
    if not s.is_arc:
        return Segment(start, end)
    c = s.center
    a0 = math.atan2(start.y - c.y, start.x - c.x)
    a1 = math.atan2(end.y - c.y, end.x - c.x)
    sweep = (a1 - a0) % (2 * math.pi) if s.sweep_rad > 0 else -((a0 - a1) % (2 * math.pi))
    return Segment(start, end, math.tan(sweep / 4))


def offset_open(segs: list[Segment], d: float) -> list[Segment]:
    """Offenen Linienzug um ``d`` mm versetzen (+ links, − rechts der Fahrtrichtung).

    Außenecken bekommen einen Bogen um die Ecke (so fährt die Werkzeugmitte),
    Innenecken werden am Schnittpunkt gekürzt.
    """
    pieces: list[tuple[Segment, Vec2]] = []  # versetztes Stück, Originalecke am Ende
    for s in segs:
        if s.length() < EPS:
            continue
        o = _offset_segment(s, d)
        if o is not None:
            pieces.append((o, s.end))
    if abs(d) < EPS or not pieces:
        return [p for p, _ in pieces]
    out: list[Segment] = [pieces[0][0]]
    for (b, _vb), (_a_prev, corner) in zip(pieces[1:], pieces[:-1], strict=True):
        a = out[-1]
        if a.end.distance_to(b.start) < 1e-6:
            out.append(b)
            continue
        hits = intersect_segments(a, b)
        if hits:
            p = min(hits, key=lambda q: q.distance_to(corner))
            out[-1] = _retarget(a, a.start, p)
            out.append(_retarget(b, p, b.end))
            continue
        u1, u2 = a.end - corner, b.start - corner
        sweep = math.atan2(u1.cross(u2), u1.dot(u2))
        out.append(Segment(a.end, b.start, math.tan(sweep / 4)))
        out.append(b)
    return [s for s in out if s.length() > EPS]
