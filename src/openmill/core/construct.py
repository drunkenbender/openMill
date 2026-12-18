"""Konstruktionen für die Zeichenbefehle (M2.2–M2.5), ohne Qt.

Jede Funktion rechnet aus eingegebenen Punkten und Zahlen ein fertiges
Element. Die Zeichenbefehle der Oberfläche rufen nur diese Funktionen auf;
so lässt sich jede Konstruktion als einfacher Unit-Test prüfen.

Fehlerhafte Eingaben (z. B. drei Punkte auf einer Geraden) lösen
``ValueError`` mit deutscher Meldung aus.
"""

from __future__ import annotations

import math

from openmill.core.arcfit import circumcenter
from openmill.core.entities import (
    Arc,
    Circle,
    Entity,
    Line,
    Polyline,
    Segment,
    Vertex,
    segments_of,
)
from openmill.core.units import EPS, new_id
from openmill.core.vec import Vec2


# ---------------------------------------------------------------------------
# Linien
# ---------------------------------------------------------------------------
def line(p1: Vec2, p2: Vec2, layer: str) -> Line:
    """Linie von ``p1`` nach ``p2``. Gleiche Punkte sind nicht erlaubt."""
    if p1.distance_to(p2) < EPS:
        raise ValueError("Anfangs- und Endpunkt der Linie sind gleich.")
    return Line(new_id(), layer, p1, p2)


def line_length_angle(start: Vec2, length: float, angle_deg: float, layer: str) -> Line:
    """Linie ab ``start`` mit Länge und Winkel (Grad, von +X gegen den Uhrzeigersinn)."""
    if length <= EPS:
        raise ValueError("Die Länge muss größer als 0 sein.")
    return line(start, Vec2.from_polar(length, angle_deg, start), layer)


def parallel_line(source: Line, distance: float, side: Vec2, layer: str) -> Line:
    """Parallele zu ``source`` im Abstand ``distance`` auf der Seite von Punkt ``side``."""
    if distance <= EPS:
        raise ValueError("Der Abstand muss größer als 0 sein.")
    direction = (source.p2 - source.p1).normalized()
    normal = direction.perp_left()
    if (side - source.p1).dot(normal) < 0.0:
        normal = -normal
    shift = normal * distance
    return Line(new_id(), layer, source.p1 + shift, source.p2 + shift)


# ---------------------------------------------------------------------------
# Kreise
# ---------------------------------------------------------------------------
def circle_center_radius(center: Vec2, radius: float, layer: str) -> Circle:
    """Kreis aus Mittelpunkt und Radius."""
    if radius <= EPS:
        raise ValueError("Der Radius muss größer als 0 sein.")
    return Circle(new_id(), layer, center, radius)


def circle_center_point(center: Vec2, point: Vec2, layer: str) -> Circle:
    """Kreis um ``center`` durch ``point``."""
    return circle_center_radius(center, center.distance_to(point), layer)


def circle_2p(a: Vec2, b: Vec2, layer: str) -> Circle:
    """Kreis mit der Strecke ``a``–``b`` als Durchmesser."""
    return circle_center_radius((a + b) * 0.5, a.distance_to(b) / 2.0, layer)


def circle_3p(a: Vec2, b: Vec2, c: Vec2, layer: str) -> Circle:
    """Kreis durch drei Punkte."""
    center = circumcenter(a, b, c)
    if center is None:
        raise ValueError("Die drei Punkte liegen auf einer Geraden – kein Kreis möglich.")
    return circle_center_radius(center, center.distance_to(a), layer)


def centers_2p_radius(a: Vec2, b: Vec2, radius: float) -> list[Vec2]:
    """Mögliche Mittelpunkte eines Kreises mit ``radius`` durch ``a`` und ``b`` (0 bis 2)."""
    half = a.distance_to(b) / 2.0
    if half < EPS:
        raise ValueError("Die beiden Punkte sind gleich.")
    if radius < half - EPS:
        raise ValueError(
            f"Der Radius ist zu klein: Er muss mindestens {half:.3f} mm sein.".replace(".", ",")
        )
    mid = (a + b) * 0.5
    h = math.sqrt(max(radius * radius - half * half, 0.0))
    if h < EPS:
        return [mid]
    normal = (b - a).normalized().perp_left()
    return [mid + normal * h, mid - normal * h]


def circle_2p_radius(a: Vec2, b: Vec2, radius: float, side: Vec2, layer: str) -> Circle:
    """Kreis mit ``radius`` durch ``a`` und ``b``; von zwei Lösungen die nahe ``side``."""
    centers = centers_2p_radius(a, b, radius)
    center = min(centers, key=side.distance_to)
    return circle_center_radius(center, radius, layer)


def concentric(source: Entity, radius: float, layer: str) -> Circle:
    """Kreis mit gleichem Mittelpunkt wie Kreis oder Bogen ``source``."""
    if not isinstance(source, Circle | Arc):
        raise ValueError("Bitte einen Kreis oder Bogen wählen.")
    return circle_center_radius(source.center, radius, layer)


# ---------------------------------------------------------------------------
# Bögen
# ---------------------------------------------------------------------------
def arc_3p(a: Vec2, m: Vec2, b: Vec2, layer: str) -> Arc:
    """Bogen von ``a`` über ``m`` nach ``b``. Die Richtung ergibt sich aus der Punktfolge."""
    center = circumcenter(a, m, b)
    if center is None:
        raise ValueError("Die drei Punkte liegen auf einer Geraden – kein Bogen möglich.")
    # Liegt m rechts der Sehne a→b, läuft der Bogen gegen den Uhrzeigersinn (GUZ).
    ccw = (b - a).cross(m - a) < 0.0
    return Arc(
        new_id(),
        layer,
        center,
        center.distance_to(a),
        (a - center).angle_deg(),
        (b - center).angle_deg(),
        ccw,
    )


def arc_center_start_sweep(center: Vec2, start: Vec2, sweep_deg: float, layer: str) -> Arc:
    """Bogen um ``center`` ab ``start`` mit Öffnungswinkel (positiv GUZ, negativ UZ)."""
    radius = center.distance_to(start)
    if radius <= EPS:
        raise ValueError("Startpunkt und Zentrum sind gleich.")
    if abs(sweep_deg) <= EPS or abs(sweep_deg) >= 360.0:
        raise ValueError("Der Winkel muss zwischen 0° und 360° liegen (ohne 0 und 360).")
    a0 = (start - center).angle_deg()
    return Arc(new_id(), layer, center, radius, a0, a0 + sweep_deg, sweep_deg > 0.0)


def sweep_to(center: Vec2, start: Vec2, point: Vec2, ccw: bool = True) -> float:
    """Öffnungswinkel von ``start`` bis zur Richtung von ``point`` (für Klick statt Zahl)."""
    a0 = (start - center).angle_deg()
    a1 = (point - center).angle_deg()
    sweep = (a1 - a0) % 360.0
    return sweep if ccw else sweep - 360.0


def arc_tangent(start: Vec2, tangent: Vec2, end: Vec2, layer: str) -> Arc:
    """Bogen, der in ``start`` tangential in Richtung ``tangent`` beginnt und in ``end`` endet."""
    t = tangent.normalized()
    normal = t.perp_left()
    chord = end - start
    denom = 2.0 * chord.dot(normal)
    if abs(denom) < EPS:
        raise ValueError("Der Endpunkt liegt auf der Tangente – bitte eine Linie zeichnen.")
    signed_r = chord.dot(chord) / denom  # > 0: Mittelpunkt links → GUZ
    center = start + normal * signed_r
    return Arc(
        new_id(),
        layer,
        center,
        abs(signed_r),
        (start - center).angle_deg(),
        (end - center).angle_deg(),
        signed_r > 0.0,
    )


# ---------------------------------------------------------------------------
# Richtung am Ende eines Elements (für tangential anschließende Bögen)
# ---------------------------------------------------------------------------
def _segment_tangent(seg: Segment, at_end: bool) -> Vec2:
    chord = (seg.end - seg.start).normalized()
    if not seg.is_arc:
        return chord
    half = math.degrees(seg.sweep_rad) / 2.0
    return chord.rotated(half if at_end else -half)


def end_and_tangent(e: Entity, near: Vec2) -> tuple[Vec2, Vec2]:
    """Endpunkt von ``e`` nahe ``near`` und die Richtung, in der es dort weitergeht.

    Am Anfangspunkt zeigt die Richtung vom Element weg (also umgekehrt).
    """
    if isinstance(e, Circle):
        raise ValueError("An einen Vollkreis kann nicht tangential angeschlossen werden.")
    if isinstance(e, Polyline) and e.closed:
        raise ValueError("An eine geschlossene Kontur kann nicht angeschlossen werden.")
    segs = segments_of(e)
    first, last = segs[0], segs[-1]
    if near.distance_to(last.end) <= near.distance_to(first.start):
        return last.end, _segment_tangent(last, at_end=True)
    return first.start, -_segment_tangent(first, at_end=False)


# ---------------------------------------------------------------------------
# Rechteck, Langloch, Polygon
# ---------------------------------------------------------------------------
def _rect_vertices(x0: float, y0: float, x1: float, y1: float, r: float) -> tuple[Vertex, ...]:
    """Stützpunkte eines achsparallelen Rechtecks GUZ, ab linker unterer Ecke."""
    if r <= EPS:
        return (
            (Vec2(x0, y0), 0.0),
            (Vec2(x1, y0), 0.0),
            (Vec2(x1, y1), 0.0),
            (Vec2(x0, y1), 0.0),
        )
    b = math.tan(math.radians(90.0) / 4.0)  # Viertelkreis GUZ
    return (
        (Vec2(x0 + r, y0), 0.0),
        (Vec2(x1 - r, y0), b),
        (Vec2(x1, y0 + r), 0.0),
        (Vec2(x1, y1 - r), b),
        (Vec2(x1 - r, y1), 0.0),
        (Vec2(x0 + r, y1), b),
        (Vec2(x0, y1 - r), 0.0),
        (Vec2(x0, y0 + r), b),
    )


def rectangle(p1: Vec2, p2: Vec2, layer: str, radius: float = 0.0) -> Polyline:
    """Rechteck aus zwei gegenüberliegenden Ecken, optional mit Eckenradius."""
    x0, x1 = sorted((p1.x, p2.x))
    y0, y1 = sorted((p1.y, p2.y))
    w, h = x1 - x0, y1 - y0
    if w <= EPS or h <= EPS:
        raise ValueError("Breite und Höhe des Rechtecks müssen größer als 0 sein.")
    if radius < 0.0:
        raise ValueError("Der Eckenradius darf nicht negativ sein.")
    if radius > min(w, h) / 2.0 + EPS:
        raise ValueError("Der Eckenradius ist größer als die halbe Seitenlänge.")
    # Radius genau halbe Seite: die geraden Stücke dazwischen hätten Länge 0
    r = min(radius, min(w, h) / 2.0)
    verts = _rect_vertices(x0, y0, x1, y1, r)
    cleaned = _drop_zero_segments(verts)
    return Polyline(new_id(), layer, cleaned, closed=True)


def rectangle_center(
    center: Vec2, width: float, height: float, layer: str, radius: float = 0.0
) -> Polyline:
    """Rechteck aus Mittelpunkt, Breite (X) und Höhe (Y)."""
    half = Vec2(width / 2.0, height / 2.0)
    return rectangle(center - half, center + half, layer, radius)


def _drop_zero_segments(verts: tuple[Vertex, ...]) -> tuple[Vertex, ...]:
    """Entfernt Stützpunkte, die mit dem nächsten zusammenfallen (Länge-0-Stücke)."""
    result: list[Vertex] = []
    n = len(verts)
    for i, (p, b) in enumerate(verts):
        nxt = verts[(i + 1) % n][0]
        if p.distance_to(nxt) > EPS:
            result.append((p, b))
    return tuple(result)


def slot(c1: Vec2, c2: Vec2, width: float, layer: str) -> Polyline:
    """Langloch zwischen den Mittelpunkten ``c1`` und ``c2`` der beiden Rundungen."""
    if width <= EPS:
        raise ValueError("Die Breite muss größer als 0 sein.")
    if c1.distance_to(c2) <= EPS:
        raise ValueError("Die beiden Mittelpunkte sind gleich – bitte einen Kreis zeichnen.")
    r = width / 2.0
    n = (c2 - c1).normalized().perp_left() * r
    # GUZ: unten entlang, Halbkreis um c2, oben zurück, Halbkreis um c1
    verts: tuple[Vertex, ...] = (
        (c1 - n, 0.0),
        (c2 - n, 1.0),
        (c2 + n, 0.0),
        (c1 + n, 1.0),
    )
    return Polyline(new_id(), layer, verts, closed=True)


def slot_width_from_point(c1: Vec2, c2: Vec2, point: Vec2) -> float:
    """Breite eines Langlochs, dessen Rand durch ``point`` geht (für Klick statt Zahl)."""
    return 2.0 * Segment(c1, c2).distance_to(point)


def polygon(center: Vec2, corner: Vec2, sides: int, layer: str) -> Polyline:
    """Regelmäßiges Vieleck um ``center`` mit einer Ecke in ``corner`` (Umkreis)."""
    if sides < 3:
        raise ValueError("Ein Vieleck braucht mindestens 3 Ecken.")
    if sides > 360:
        raise ValueError("Höchstens 360 Ecken.")
    radius = center.distance_to(corner)
    if radius <= EPS:
        raise ValueError("Ecke und Mittelpunkt sind gleich.")
    start = (corner - center).angle_deg()
    verts = tuple(
        (Vec2.from_polar(radius, start + 360.0 * i / sides, center), 0.0) for i in range(sides)
    )
    return Polyline(new_id(), layer, verts, closed=True)


def polyline(points: list[Vec2], layer: str, closed: bool = False) -> Polyline:
    """Konturzug aus geraden Stücken. Doppelte Folgepunkte werden entfernt."""
    pts: list[Vec2] = []
    for p in points:
        if not pts or pts[-1].distance_to(p) > EPS:
            pts.append(p)
    if closed and len(pts) > 2 and pts[-1].distance_to(pts[0]) <= EPS:
        pts.pop()
    if len(pts) < 2 or (closed and len(pts) < 3):
        raise ValueError("Zu wenige verschiedene Punkte für einen Konturzug.")
    return Polyline(new_id(), layer, tuple((p, 0.0) for p in pts), closed)
