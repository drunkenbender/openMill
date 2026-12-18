"""Polylinien ↔ Punktfolgen: Fläche, Umlaufsinn, Linearisieren, Bögen zurückgewinnen.

Grundlage für Offset und boolesche Operationen (M4.4, M4.5): Clipper2 rechnet
nur mit Punktfolgen. Bögen werden dafür mit einem Sehnenfehler ≤ ``tol``
zerlegt und hinterher mit :func:`openmill.core.arcfit.fit_arcs` wieder zu
Bögen zusammengefasst. So bleibt das Ergebnis aus Linien und Bögen und nicht
aus vielen kleinen Strecken (wichtig für sauberen G-Code mit G02/G03).
"""

from __future__ import annotations

import math

from openmill.core.arcfit import fit_arcs
from openmill.core.entities import (
    Entity,
    Polyline,
    Segment,
    polyline_from_segments,
    segments_of,
)
from openmill.core.units import EPS, new_id
from openmill.core.vec import Vec2


def segment_area(s: Segment) -> float:
    """Beitrag eines Teilstücks zur Fläche (Gaußsche Trapezformel + Kreisabschnitt)."""
    area = 0.5 * s.start.cross(s.end)
    if s.is_arc:
        theta = s.sweep_rad
        r = s.radius
        area += 0.5 * r * r * (theta - math.sin(theta))
    return area


def signed_area(e: Entity) -> float:
    """Fläche mit Vorzeichen: positiv bei Umlauf gegen den Uhrzeigersinn (GUZ).

    Für offene Elemente wird so gerechnet, als wären sie geschlossen.
    """
    return sum(segment_area(s) for s in segments_of(e))


def area(e: Entity) -> float:
    """Eingeschlossene Fläche in mm²."""
    return abs(signed_area(e))


def arc_steps(radius: float, sweep_rad: float, tol: float) -> int:
    """Anzahl Stücke, damit der Sehnenfehler eines Bogens ≤ ``tol`` bleibt."""
    if radius <= tol:
        return max(1, math.ceil(abs(sweep_rad) / (math.pi / 2)))
    max_step = 2.0 * math.acos(1.0 - tol / radius)
    return max(1, math.ceil(abs(sweep_rad) / max_step))


def linearize(e: Entity, tol: float = 0.01) -> list[Vec2]:
    """Element als Punktfolge (ohne Wiederholung des Anfangspunkts bei geschlossenen)."""
    pts: list[Vec2] = []
    for s in segments_of(e):
        if not pts:
            pts.append(s.start)
        if s.is_arc:
            n = arc_steps(s.radius, s.sweep_rad, tol)
            total = s.length()
            pts.extend(s.point_at_length(total * k / n) for k in range(1, n + 1))
        else:
            pts.append(s.end)
    if len(pts) > 1 and pts[0].distance_to(pts[-1]) <= EPS:
        pts.pop()
    return pts


def contains(e: Entity, p: Vec2, tol: float = 0.01) -> bool:
    """Liegt ``p`` innerhalb der geschlossenen Kontur ``e``? (Strahl-Verfahren)"""
    pts = linearize(e, tol)
    inside = False
    n = len(pts)
    for i in range(n):
        a, b = pts[i - 1], pts[i]
        if (a.y > p.y) != (b.y > p.y):
            x = a.x + (p.y - a.y) * (b.x - a.x) / (b.y - a.y)
            if x > p.x:
                inside = not inside
    return inside


def closed_polyline(e: Entity) -> Polyline:
    """Geschlossenes Element (Kreis, Vollbogen, geschlossene Polylinie) als Polylinie."""
    from openmill.core.entities import Arc, Circle, circle_to_polyline, is_closed

    if isinstance(e, Circle):
        return circle_to_polyline(e)
    if isinstance(e, Polyline) and e.closed:
        return e
    if isinstance(e, Arc) and is_closed(e):
        return polyline_from_segments(e.id, e.layer, segments_of(e), closed=True)
    raise ValueError("Bitte eine geschlossene Kontur wählen (Kreis, Rechteck, Polylinie …).")


def ring_to_polyline(points: list[Vec2], layer: str, tol: float = 0.01) -> Polyline | None:
    """Geschlossene Punktfolge → geschlossene Polylinie aus Strecken und Bögen.

    Der Anfang wird an das Ende der längsten Sehne gelegt: Das ist eine Ecke
    oder der Übergang von einer Geraden in einen Bogen, also nie mitten in
    einem Bogen. So wird kein Bogen zerschnitten. Zu kleine Ringe (weniger als
    3 Punkte) ergeben None.
    """
    pts = [p for k, p in enumerate(points) if k == 0 or p.distance_to(points[k - 1]) > EPS]
    if len(pts) > 1 and pts[0].distance_to(pts[-1]) <= EPS:
        pts.pop()
    n = len(pts)
    if n < 3:
        return None
    start = max(range(n), key=lambda i: pts[i - 1].distance_to(pts[i]))
    ring = pts[start:] + pts[:start] + [pts[start]]
    segs = fit_arcs(ring, tol)
    if not segs:
        return None
    return polyline_from_segments(new_id(), layer, segs, closed=True)


def as_ccw(points: list[Vec2]) -> list[Vec2]:
    """Punktfolge gegen den Uhrzeigersinn (Fläche positiv)."""
    a = sum(points[i - 1].cross(points[i]) for i in range(len(points)))
    return points if a >= 0 else list(reversed(points))
