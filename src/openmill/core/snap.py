"""Fangen (M3.1): Mauszeiger auf markante Punkte der Zeichnung ziehen.

Belegung wie in alphaCAM (Tasten in der Oberfläche, M3.2):

====  ==================  =================================================
F2    Auto                End-, Mittel-, Zentrums- und Schnittpunkte
F3    Ortho               nur waagerecht oder senkrecht zum letzten Punkt
F5    Raster              auf das Raster
F6    Endpunkt            Anfang und Ende jedes Teilstücks
F7    Mitte               Mitte (bzw. n-tel-Punkte) jedes Teilstücks
F8    Zentrum             Mittelpunkt von Kreisen und Bögen
F9    Schnittpunkt        Schnittpunkte zweier Elemente
F10   Tangente            Berührpunkt vom letzten Punkt an Kreis/Bogen
F11   Lot                 Lotfußpunkt vom letzten Punkt auf ein Element
F12   Parallel            Richtung parallel zu einer Linie
====  ==================  =================================================

Der Fangradius wird in Bildschirmpixeln angegeben (Standard 10 px) und mit
dem Zoom (``scale`` = Pixel pro mm) in Millimeter umgerechnet. Liegen mehrere
Treffer im Fangradius, gewinnt der nächste. Markante Punkte haben Vorrang vor
„Auf Element“ und „Parallel“; das Raster greift nur, wenn sonst nichts passt.
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import dataclass
from enum import Enum, Flag, auto

from openmill.core.entities import Circle, Entity, Segment, bbox, segments_of
from openmill.core.intersect import intersections, self_intersections
from openmill.core.units import EPS
from openmill.core.vec import Vec2


class SnapMode(Flag):
    """Fangarten; lassen sich mit ``|`` kombinieren."""

    FREE = 0
    GRID = auto()
    END = auto()
    MIDDLE = auto()
    CENTER = auto()
    INTERSECTION = auto()
    TANGENT = auto()
    PERPENDICULAR = auto()
    PARALLEL = auto()
    ON_ENTITY = auto()
    DISTANCE = auto()


AUTO_MODES = SnapMode.END | SnapMode.MIDDLE | SnapMode.CENTER | SnapMode.INTERSECTION
"""Was „Auto“ (F2) einschaltet."""

POINT_MODES = (
    SnapMode.END
    | SnapMode.MIDDLE
    | SnapMode.CENTER
    | SnapMode.INTERSECTION
    | SnapMode.TANGENT
    | SnapMode.PERPENDICULAR
    | SnapMode.DISTANCE
)
"""Markante Punkte: haben Vorrang vor Auf Element, Parallel und Raster."""


class Restrict(Enum):
    """Einschränkung der Richtung vom letzten Punkt aus."""

    NONE = 0
    HORIZONTAL = 1
    VERTICAL = 2
    ORTHO = 3
    """Waagerecht oder senkrecht, je nachdem, was näher liegt (F3)."""


@dataclass(frozen=True, slots=True)
class SnapResult:
    """Gefangener Punkt."""

    point: Vec2
    kind: SnapMode | None
    """Welche Fangart gegriffen hat; None = frei (kein Fang)."""
    entity_id: str | None
    """Element, auf dem der Punkt liegt (falls eines)."""


PARALLEL_DEG = 3.0
"""Bis zu dieser Winkelabweichung gilt eine Richtung als parallel."""


@dataclass(frozen=True, slots=True)
class _Cand:
    dist: float
    point: Vec2
    kind: SnapMode
    entity_id: str | None


# ---------------------------------------------------------------------------
# Kandidaten je Fangart
# ---------------------------------------------------------------------------
def _circle_points(c: Circle, n: int) -> list[Vec2]:
    """n gleich verteilte Punkte, beginnend oben (Start-/Endpunkt wie in alphaCAM)."""
    return [c.center + Vec2(math.cos(a), math.sin(a)) * c.radius
            for a in (math.pi / 2 + 2 * math.pi * k / n for k in range(n))]


def _ends(e: Entity) -> list[Vec2]:
    if isinstance(e, Circle):
        # Kreis: Start-/Endpunkt oben und die Viertelpunkte (Erik, Video 22.12.)
        return _circle_points(e, 4)
    segs = segments_of(e)
    pts = [s.start for s in segs]
    pts.append(segs[-1].end)
    return pts


def _division_points(s: Segment, n: int) -> list[Vec2]:
    total = s.length()
    return [s.point_at_length(total * k / n) for k in range(1, n)]


def _centers(e: Entity) -> list[tuple[Vec2, Segment]]:
    """Mittelpunkte und das zugehörige Bogenstück (für den Abstand zur Kurve)."""
    seen: list[tuple[Vec2, Segment]] = []
    for s in segments_of(e):
        if s.is_arc and all(s.center.distance_to(c) > 1e-6 for c, _ in seen):
            seen.append((s.center, s))
    return seen


def _tangent_points(base: Vec2, center: Vec2, radius: float) -> list[Vec2]:
    d = base.distance_to(center)
    if d <= radius + EPS:
        return []
    angle = math.degrees(math.acos(radius / d))
    to_base = (base - center).angle_deg()
    return [Vec2.from_polar(radius, to_base + s * angle, center) for s in (1.0, -1.0)]


def _perpendicular_foot(base: Vec2, s: Segment) -> Vec2 | None:
    if s.is_arc:
        c = s.center
        if base.distance_to(c) < EPS:
            return None
        for p in (
            c + (base - c).normalized() * s.radius,
            c - (base - c).normalized() * s.radius,
        ):
            if s.contains_angle((p - c).angle_deg()):
                return p
        return None
    d = s.end - s.start
    dd = d.dot(d)
    if dd < EPS * EPS:
        return None
    t = (base - s.start).dot(d) / dd
    if t < -1e-9 or t > 1.0 + 1e-9:
        return None
    return s.start + d * t


def _closest_on(s: Segment, p: Vec2) -> Vec2:
    if s.is_arc:
        c = s.center
        if p.distance_to(c) > EPS:
            q = c + (p - c).normalized() * s.radius
            if s.contains_angle((q - c).angle_deg()):
                return q
        return min((s.start, s.end), key=p.distance_to)
    d = s.end - s.start
    dd = d.dot(d)
    if dd < EPS * EPS:
        return s.start
    t = max(0.0, min(1.0, (p - s.start).dot(d) / dd))
    return s.start + d * t


def _restrict(p: Vec2, base: Vec2 | None, restrict: Restrict) -> Vec2:
    if base is None or restrict is Restrict.NONE:
        return p
    if restrict is Restrict.ORTHO:
        horizontal = abs(p.x - base.x) >= abs(p.y - base.y)
        restrict = Restrict.HORIZONTAL if horizontal else Restrict.VERTICAL
    if restrict is Restrict.HORIZONTAL:
        return Vec2(p.x, base.y)
    return Vec2(base.x, p.y)


def _near(e: Entity, p: Vec2, reach: float) -> bool:
    lo, hi = bbox(e)
    return lo.x - reach <= p.x <= hi.x + reach and lo.y - reach <= p.y <= hi.y + reach


# ---------------------------------------------------------------------------
# Öffentliche Funktion
# ---------------------------------------------------------------------------
def snap(
    cursor: Vec2,
    entities: Iterable[Entity],
    modes: SnapMode,
    radius_px: float,
    scale: float,
    restrict: Restrict,
    base: Vec2 | None,
    middle_divisions: int = 1,
    distance: float = 0,
    grid: float = 0,
) -> SnapResult:
    """Fängt den Mauszeiger ``cursor`` (Weltkoordinaten).

    ``radius_px`` ist der Fangradius in Pixeln, ``scale`` der Zoom in Pixel pro mm.
    ``base`` ist der letzte Punkt (für Tangente, Lot, Parallel und Ortho).
    ``middle_divisions`` teilt jedes Teilstück in so viele gleiche Teile
    (1 oder 2 = Mitte, 3 = Drittelpunkte). ``distance`` ist der Abstand für
    „Abstand entlang Element“ ab jedem Endpunkt. ``grid`` ist die Rasterweite
    in mm (Ergänzung zur Spezifikation; 0 = Raster aus).
    """
    reach = radius_px / scale
    n_div = max(2, middle_divisions)
    near = [e for e in entities if _near(e, cursor, reach)]
    cands: list[_Cand] = []

    def add(p: Vec2, kind: SnapMode, eid: str | None, dist: float | None = None) -> None:
        d = cursor.distance_to(p) if dist is None else dist
        if d <= reach:
            cands.append(_Cand(d, p, kind, eid))

    for e in near:
        segs = segments_of(e)
        if SnapMode.END in modes:
            for p in _ends(e):
                add(p, SnapMode.END, e.id)
        if SnapMode.MIDDLE in modes:
            if isinstance(e, Circle):  # Teilung rundherum, ab dem Startpunkt oben
                for p in _circle_points(e, max(n_div, 2))[1:]:
                    add(p, SnapMode.MIDDLE, e.id)
            else:
                for s in segs:
                    for p in _division_points(s, n_div):
                        add(p, SnapMode.MIDDLE, e.id)
        if SnapMode.DISTANCE in modes and distance > EPS:
            for s in segs:
                if s.length() > distance + EPS:
                    add(s.point_at_length(distance), SnapMode.DISTANCE, e.id)
                    add(s.point_at_length(s.length() - distance), SnapMode.DISTANCE, e.id)
        if SnapMode.ON_ENTITY in modes:
            for s in segs:
                add(_closest_on(s, cursor), SnapMode.ON_ENTITY, e.id)
        if base is not None and SnapMode.PERPENDICULAR in modes:
            for s in segs:
                foot = _perpendicular_foot(base, s)
                if foot is not None:
                    add(foot, SnapMode.PERPENDICULAR, e.id)

    # Zentrum: greift am Mittelpunkt selbst oder wenn der Zeiger auf der Rundung liegt.
    # Tangente: Berührpunkte vom letzten Punkt aus. Beides auch für entfernte Kreise.
    for e in entities:
        if not (SnapMode.CENTER in modes or SnapMode.TANGENT in modes):
            break
        for c, s in _centers(e):
            if SnapMode.CENTER in modes:
                on_curve = s.distance_to(cursor)
                add(c, SnapMode.CENTER, e.id, min(cursor.distance_to(c), on_curve))
            if SnapMode.TANGENT in modes and base is not None:
                for p in _tangent_points(base, c, s.radius):
                    if s.contains_angle((p - c).angle_deg()):
                        add(p, SnapMode.TANGENT, e.id)

    # Parallel: Richtung jeder geraden Linie der Zeichnung, auch entfernter
    if base is not None and SnapMode.PARALLEL in modes and cursor.distance_to(base) > EPS:
        to_cursor = (cursor - base).normalized()
        for e in entities:
            for s in segments_of(e):
                if s.is_arc or s.length() < EPS:
                    continue
                direction = (s.end - s.start).normalized()
                sine = max(-1.0, min(1.0, direction.cross(to_cursor)))
                if abs(math.degrees(math.asin(sine))) <= PARALLEL_DEG:
                    add(base + direction * (cursor - base).dot(direction), SnapMode.PARALLEL, e.id)

    if SnapMode.INTERSECTION in modes:
        for i, a in enumerate(near):
            for p in self_intersections(a):
                add(p, SnapMode.INTERSECTION, a.id)
            for b in near[i + 1 :]:
                for p in intersections(a, b):
                    add(p, SnapMode.INTERSECTION, a.id)

    best = _choose(cands)
    if best is not None:
        if best.kind in POINT_MODES:
            return SnapResult(best.point, best.kind, best.entity_id)
        return SnapResult(_restrict(best.point, base, restrict), best.kind, best.entity_id)

    point = _restrict(cursor, base, restrict)
    if SnapMode.GRID in modes and grid > EPS:
        g = Vec2(round(point.x / grid) * grid, round(point.y / grid) * grid)
        return SnapResult(_restrict(g, base, restrict), SnapMode.GRID, None)
    return SnapResult(point, None, None)


def _choose(cands: list[_Cand]) -> _Cand | None:
    """Nächster markanter Punkt; sonst nächster Punkt auf Element/Parallel."""
    points = [c for c in cands if c.kind in POINT_MODES]
    pool = points or cands
    return min(pool, key=lambda c: c.dist) if pool else None
