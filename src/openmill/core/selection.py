"""Auswahl und Griffe (M2.6), ohne Qt.

* :func:`pick` findet das Element unter dem Mauszeiger.
* :func:`select_in_box` wählt per Fenster: ``crossing=False`` nur Elemente, die
  ganz innen liegen (Aufziehen links → rechts), ``crossing=True`` auch Elemente,
  die das Fenster berühren (Aufziehen rechts → links).
* :func:`grips` und :func:`move_grip` sind die Griffe zum Ziehen.
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import replace
from itertools import pairwise

from openmill.core.arcfit import circumcenter
from openmill.core.entities import (
    Arc,
    Circle,
    Entity,
    Line,
    Polyline,
    Segment,
    bbox,
    distance_to,
    point_at,
    segments_of,
)
from openmill.core.units import EPS
from openmill.core.vec import Vec2

ARC_SAMPLE_DEG = 5.0
"""Bögen werden für den Fenster-Test in Stücke von höchstens 5° zerlegt."""


# ---------------------------------------------------------------------------
# Anklicken
# ---------------------------------------------------------------------------
def pick(entities: Iterable[Entity], p: Vec2, tol: float) -> Entity | None:
    """Element, das am nächsten an ``p`` liegt, sofern näher als ``tol``."""
    best: tuple[float, Entity] | None = None
    for e in entities:
        d = distance_to(e, p)
        if d <= tol and (best is None or d < best[0]):
            best = (d, e)
    return best[1] if best else None


# ---------------------------------------------------------------------------
# Fensterauswahl
# ---------------------------------------------------------------------------
def _sample(seg: Segment) -> list[Vec2]:
    """Teilstück als Punktfolge (Bögen fein zerlegt)."""
    if not seg.is_arc:
        return [seg.start, seg.end]
    steps = max(2, math.ceil(abs(math.degrees(seg.sweep_rad)) / ARC_SAMPLE_DEG))
    total = seg.length()
    return [seg.point_at_length(total * i / steps) for i in range(steps + 1)]


def _segment_hits_box(a: Vec2, b: Vec2, lo: Vec2, hi: Vec2) -> bool:
    """Schneidet oder berührt die Strecke a–b das Rechteck lo–hi? (Liang-Barsky)"""
    t0, t1 = 0.0, 1.0
    d = b - a
    for p, q in (
        (-d.x, a.x - lo.x),
        (d.x, hi.x - a.x),
        (-d.y, a.y - lo.y),
        (d.y, hi.y - a.y),
    ):
        if abs(p) < EPS:
            if q < 0.0:
                return False
            continue
        t = q / p
        if p < 0.0:
            t0 = max(t0, t)
        else:
            t1 = min(t1, t)
        if t0 > t1:
            return False
    return True


def inside_box(e: Entity, lo: Vec2, hi: Vec2) -> bool:
    """Liegt das Element ganz im Rechteck?"""
    a, b = bbox(e)
    return a.x >= lo.x - EPS and a.y >= lo.y - EPS and b.x <= hi.x + EPS and b.y <= hi.y + EPS


def touches_box(e: Entity, lo: Vec2, hi: Vec2) -> bool:
    """Liegt das Element ganz oder teilweise im Rechteck?"""
    a, b = bbox(e)
    if b.x < lo.x or b.y < lo.y or a.x > hi.x or a.y > hi.y:
        return False  # schneller Ausschluss
    for seg in segments_of(e):
        pts = _sample(seg)
        for p, q in pairwise(pts):
            if _segment_hits_box(p, q, lo, hi):
                return True
    return False


def normalize_box(c1: Vec2, c2: Vec2) -> tuple[Vec2, Vec2]:
    """Zwei beliebige Ecken → (linke untere, rechte obere) Ecke."""
    return Vec2(min(c1.x, c2.x), min(c1.y, c2.y)), Vec2(max(c1.x, c2.x), max(c1.y, c2.y))


def select_in_box(entities: Iterable[Entity], c1: Vec2, c2: Vec2, crossing: bool) -> list[str]:
    """IDs der Elemente im Fenster zwischen den Ecken ``c1`` und ``c2``."""
    lo, hi = normalize_box(c1, c2)
    test = touches_box if crossing else inside_box
    return [e.id for e in entities if test(e, lo, hi)]


# ---------------------------------------------------------------------------
# Griffe
# ---------------------------------------------------------------------------
def grips(e: Entity) -> list[Vec2]:
    """Griffpunkte eines Elements.

    * Linie: Anfang, Ende, Mitte (Mitte verschiebt die ganze Linie)
    * Kreis: Mittelpunkt (verschiebt), dann 0°, 90°, 180°, 270° (ändern den Radius)
    * Bogen: Anfang, Ende, Mitte des Bogens, Mittelpunkt (verschiebt)
    * Polylinie: alle Stützpunkte
    """
    match e:
        case Line():
            return [e.p1, e.p2, (e.p1 + e.p2) * 0.5]
        case Circle():
            return [e.center] + [Vec2.from_polar(e.radius, a, e.center) for a in (0, 90, 180, 270)]
        case Arc():
            return [e.start_point, e.end_point, point_at(e, 0.5), e.center]
        case Polyline():
            return [p for p, _ in e.vertices]
    raise TypeError(f"Unbekannter Elementtyp: {type(e).__name__}")


def _arc_through(old: Arc, a: Vec2, m: Vec2, b: Vec2) -> Arc:
    center = circumcenter(a, m, b)
    if center is None:
        raise ValueError("Der Bogen würde zu einer Geraden.")
    ccw = (b - a).cross(m - a) < 0.0
    return replace(
        old,
        center=center,
        radius=center.distance_to(a),
        start_angle=(a - center).angle_deg(),
        end_angle=(b - center).angle_deg(),
        ccw=ccw,
    )


def move_grip(e: Entity, index: int, to: Vec2) -> Entity:
    """Element nach dem Ziehen von Griff ``index`` an die Stelle ``to``.

    Das Ergebnis behält ID und Ebene. Unmögliche Formen lösen ValueError aus.
    """
    match e:
        case Line():
            if index == 0:
                return replace(e, p1=to)
            if index == 1:
                return replace(e, p2=to)
            shift = to - (e.p1 + e.p2) * 0.5
            return replace(e, p1=e.p1 + shift, p2=e.p2 + shift)
        case Circle():
            if index == 0:
                return replace(e, center=to)
            radius = e.center.distance_to(to)
            if radius <= EPS:
                raise ValueError("Der Radius muss größer als 0 sein.")
            return replace(e, radius=radius)
        case Arc():
            a, b, m = e.start_point, e.end_point, point_at(e, 0.5)
            if index == 0:
                return _arc_through(e, to, m, b)
            if index == 1:
                return _arc_through(e, a, m, to)
            if index == 2:
                return _arc_through(e, a, to, b)
            return replace(e, center=to)
        case Polyline():
            verts = list(e.vertices)
            verts[index] = (to, verts[index][1])
            return replace(e, vertices=tuple(verts))
    raise TypeError(f"Unbekannter Elementtyp: {type(e).__name__}")
