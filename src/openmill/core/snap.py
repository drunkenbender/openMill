"""Fangen (M3.1): Mauszeiger auf markante Punkte der Zeichnung ziehen.

Belegung wie in alphaCAM (Tasten in der Oberfläche, M3.2):

====  ==================  =================================================
F2    Auto                End-, Mittel-, Zentrums- und Schnittpunkte
F3    Ortho               nur waagerecht oder senkrecht zum letzten Punkt
F5    Raster              auf das Raster
F6    Endpunkt            Anfang oder Ende des berührten Teilstücks
F7    Mitte               Mitte (bzw. n-tel-Punkte) des berührten Teilstücks
F8    Zentrum             Mittelpunkt von Kreisen und Bögen
F9    Schnittpunkt        Schnittpunkte zweier Elemente
F10   Tangente            Berührpunkt vom letzten Punkt an Kreis/Bogen
F11   Lot                 Lotfußpunkt vom letzten Punkt auf ein Element
F12   Parallel            Richtung parallel zu einer Linie
====  ==================  =================================================

Der Fangradius wird in Bildschirmpixeln angegeben (Standard 10 px) und mit
dem Zoom (``scale`` = Pixel pro mm) in Millimeter umgerechnet. Liegen mehrere
Treffer im Fangradius, gewinnt der nächste. Endpunkt, Mitte und Zentrum
greifen schon, wenn der Zeiger den Vektor irgendwo berührt (Erik, 24.12.).
Markante Punkte haben Vorrang vor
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
    """Wie weit der Zeiger vom Element bzw. Punkt weg ist (muss im Fangradius liegen)."""
    point: Vec2
    kind: SnapMode
    entity_id: str | None
    rank: float
    """Rangfolge unter markanten Punkten: Abstand Zeiger → Punkt."""


# ---------------------------------------------------------------------------
# Kandidaten je Fangart
# ---------------------------------------------------------------------------
def _circle_points(c: Circle, n: int) -> list[Vec2]:
    """n gleich verteilte Punkte, beginnend oben (Start-/Endpunkt wie in alphaCAM)."""
    return [c.center + Vec2(math.cos(a), math.sin(a)) * c.radius
            for a in (math.pi / 2 + 2 * math.pi * k / n for k in range(n))]


def _length_along(s: Segment, p: Vec2) -> float:
    """Wo liegt der Punkt des Stücks, der ``p`` am nächsten ist, entlang des Stücks?"""
    total = s.length()
    if total < EPS:
        return 0.0
    if not s.is_arc:
        d = s.end - s.start
        t = (p - s.start).dot(d) / d.dot(d)
        return max(0.0, min(1.0, t)) * total
    c = s.center
    if p.distance_to(c) < EPS:
        return total / 2
    a0 = math.atan2(s.start.y - c.y, s.start.x - c.x)
    a = math.atan2(p.y - c.y, p.x - c.x)
    delta = (a - a0) % (2 * math.pi) if s.sweep_rad > 0 else (a0 - a) % (2 * math.pi)
    along = delta * s.radius
    if along <= total:
        return along
    # außerhalb des Bogens: zum näheren Ende
    return total if p.distance_to(s.end) < p.distance_to(s.start) else 0.0


def _touch_points(e: Entity, cursor: Vec2, reach: float, n_div: int,
                  modes: SnapMode) -> list[tuple[Vec2, SnapMode, float]]:
    """Endpunkt und Mitte des Elements, das der Zeiger berührt (Erik, 24.12.).

    Der Zeiger muss nur irgendwo auf dem Vektor liegen. Gefangen wird der
    Endpunkt (bzw. Teilungspunkt), der entlang des Vektors am nächsten liegt.
    Ein Vollkreis hat nur einen Start-/Endpunkt: ganz oben.
    Rückgabe: (Punkt, Fangart, Abstand Zeiger → Vektor).
    """
    out: list[tuple[Vec2, SnapMode, float]] = []
    if isinstance(e, Circle):
        touch = abs(cursor.distance_to(e.center) - e.radius)
        if touch > reach:
            return out
        pts = _circle_points(e, n_div)
        if SnapMode.END in modes:
            out.append((pts[0], SnapMode.END, touch))
        if SnapMode.MIDDLE in modes:
            mid = min(pts[1:], key=cursor.distance_to)
            out.append((mid, SnapMode.MIDDLE, touch))
        return out
    for s in segments_of(e):
        touch = s.distance_to(cursor)
        total = s.length()
        if touch > reach or total < EPS:
            continue
        along = _length_along(s, cursor)
        if SnapMode.END in modes:
            out.append((s.start if along <= total / 2 else s.end, SnapMode.END, touch))
        if SnapMode.MIDDLE in modes:
            k = min(n_div - 1, max(1, round(along / total * n_div)))
            out.append((s.point_at_length(total * k / n_div), SnapMode.MIDDLE, touch))
    return out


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


def connected_ids(start_id: str, entities: Iterable[Entity], tol: float = 1e-3) -> set[str]:
    """Alle Elemente, die über gemeinsame Endpunkte mit ``start_id`` verbunden sind.

    Erik (24.12.): Zeigt die Maus auf einen Vektor, werden verbundene Vektoren
    zusammen hervorgehoben.
    """
    ends: dict[str, list[Vec2]] = {}
    for e in entities:
        if isinstance(e, Circle):
            ends[e.id] = []
            continue
        segs = segments_of(e)
        if not segs or segs[0].start.distance_to(segs[-1].end) < tol:
            ends[e.id] = []  # geschlossen: hängt an nichts an
        else:
            ends[e.id] = [segs[0].start, segs[-1].end]
    if start_id not in ends:
        return set()
    found = {start_id}
    todo = [start_id]
    while todo:
        current = ends[todo.pop()]
        for eid, pts in ends.items():
            if eid in found:
                continue
            if any(a.distance_to(b) < tol for a in current for b in pts):
                found.add(eid)
                todo.append(eid)
    return found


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
            cands.append(_Cand(d, p, kind, eid, cursor.distance_to(p)))

    for e in near:
        segs = segments_of(e)
        for p, kind, touch in _touch_points(e, cursor, reach, n_div, modes):
            add(p, kind, e.id, touch)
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
    if points:
        return min(points, key=lambda c: (c.rank, c.dist))
    return min(cands, key=lambda c: c.dist) if cands else None
