"""Zeichenelemente: Linie, Bogen, Kreis, Polylinie – und Grundrechnungen darauf.

Alle Elemente sind unveränderlich (``frozen``). Eine Änderung erzeugt ein neues
Element mit derselben ``id``; so kann das Dokument Undo/Redo sehr einfach halten.

Bögen in Polylinien werden wie in DXF als *bulge* gespeichert:
``bulge = tan(Öffnungswinkel / 4)``, positiv = gegen den Uhrzeigersinn.
Ein Halbkreis hat also bulge 1, eine gerade Strecke bulge 0.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from openmill.core.units import EPS, normalize_angle
from openmill.core.vec import Vec2

if TYPE_CHECKING:
    from openmill.core.contours import ContourResult


# ---------------------------------------------------------------------------
# Elemente
# ---------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class Line:
    """Gerade Strecke von ``p1`` nach ``p2``."""

    id: str
    layer: str
    p1: Vec2
    p2: Vec2


@dataclass(frozen=True, slots=True)
class Arc:
    """Kreisbogen.

    Winkel in Grad, gemessen von der +X-Achse. Der Bogen läuft vom Start- zum
    Endwinkel, bei ``ccw=True`` gegen den Uhrzeigersinn (GUZ), sonst im
    Uhrzeigersinn (UZ). Sind Start- und Endwinkel gleich, ist es ein Vollkreis.
    """

    id: str
    layer: str
    center: Vec2
    radius: float
    start_angle: float
    end_angle: float
    ccw: bool = True

    def __post_init__(self) -> None:
        if self.radius <= EPS:
            raise ValueError("Der Radius eines Bogens muss größer als 0 sein.")

    @property
    def sweep(self) -> float:
        """Öffnungswinkel in Grad, immer positiv, Bereich (0, 360]."""
        raw = self.end_angle - self.start_angle if self.ccw else self.start_angle - self.end_angle
        result = normalize_angle(raw)
        return 360.0 if result < EPS else result

    @property
    def signed_sweep(self) -> float:
        """Öffnungswinkel mit Vorzeichen: positiv GUZ, negativ UZ."""
        return self.sweep if self.ccw else -self.sweep

    def point_at_angle(self, deg: float) -> Vec2:
        """Punkt auf dem Kreis des Bogens beim Winkel ``deg``."""
        return Vec2.from_polar(self.radius, deg, self.center)

    @property
    def start_point(self) -> Vec2:
        """Anfangspunkt des Bogens."""
        return self.point_at_angle(self.start_angle)

    @property
    def end_point(self) -> Vec2:
        """Endpunkt des Bogens."""
        return self.point_at_angle(self.end_angle)


@dataclass(frozen=True, slots=True)
class Circle:
    """Vollkreis."""

    id: str
    layer: str
    center: Vec2
    radius: float

    def __post_init__(self) -> None:
        if self.radius <= EPS:
            raise ValueError("Der Radius eines Kreises muss größer als 0 sein.")


Vertex = tuple[Vec2, float]
"""Polylinien-Stützpunkt: (Punkt, bulge zum nächsten Punkt)."""


@dataclass(frozen=True, slots=True)
class Polyline:
    """Linienzug aus geraden Stücken und Bögen.

    ``vertices`` enthält (Punkt, bulge). Der bulge eines Punktes gilt für das
    Stück zum *nächsten* Punkt; beim letzten Punkt nur, wenn ``closed`` ist.
    Als Tupel gespeichert, damit das Element unveränderlich bleibt.
    """

    id: str
    layer: str
    vertices: tuple[Vertex, ...]
    closed: bool = False

    def segments(self) -> list[Segment]:
        """Alle Teilstücke der Reihe nach."""
        verts = self.vertices
        result = [Segment(verts[i][0], verts[i + 1][0], verts[i][1]) for i in range(len(verts) - 1)]
        if self.closed and len(verts) >= 2:
            result.append(Segment(verts[-1][0], verts[0][0], verts[-1][1]))
        return result


Entity = Line | Arc | Circle | Polyline
"""Jedes Zeichenelement."""


# ---------------------------------------------------------------------------
# Teilstück (Strecke oder Bogen mit bulge) – gemeinsame Rechengrundlage
# ---------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class Segment:
    """Ein Teilstück von ``start`` nach ``end``; ``bulge`` 0 = gerade."""

    start: Vec2
    end: Vec2
    bulge: float = 0.0

    @property
    def is_arc(self) -> bool:
        """True, wenn das Stück ein Bogen ist."""
        return abs(self.bulge) > EPS and self.start.distance_to(self.end) > EPS

    @property
    def sweep_rad(self) -> float:
        """Öffnungswinkel in Bogenmaß mit Vorzeichen (positiv = GUZ)."""
        return 4.0 * math.atan(self.bulge)

    @property
    def center(self) -> Vec2:
        """Mittelpunkt des Bogens (nur sinnvoll, wenn ``is_arc``)."""
        chord = self.end - self.start
        half = chord.length() / 2.0
        mid = (self.start + self.end) * 0.5
        b = self.bulge
        dist = half * (1.0 - b * b) / (2.0 * b)
        return mid + chord.perp_left().normalized() * dist

    @property
    def radius(self) -> float:
        """Radius des Bogens (nur sinnvoll, wenn ``is_arc``)."""
        half = self.start.distance_to(self.end) / 2.0
        b = abs(self.bulge)
        return half * (1.0 + b * b) / (2.0 * b)

    def length(self) -> float:
        """Länge des Stücks."""
        if not self.is_arc:
            return self.start.distance_to(self.end)
        return self.radius * abs(self.sweep_rad)

    def point_at_length(self, dist: float) -> Vec2:
        """Punkt im Abstand ``dist`` (entlang des Stücks) vom Anfang."""
        total = self.length()
        if total < EPS:
            return self.start
        if not self.is_arc:
            return self.start + (self.end - self.start) * (dist / total)
        c = self.center
        a0 = math.atan2(self.start.y - c.y, self.start.x - c.x)
        a = a0 + math.copysign(dist / self.radius, self.sweep_rad)
        return Vec2(c.x + self.radius * math.cos(a), c.y + self.radius * math.sin(a))

    def contains_angle(self, deg: float) -> bool:
        """Liegt der Kreiswinkel ``deg`` auf dem Bogen? (nur für Bögen)"""
        c = self.center
        a0 = math.degrees(math.atan2(self.start.y - c.y, self.start.x - c.x))
        sweep = math.degrees(self.sweep_rad)
        return _angle_in_sweep(deg, a0, sweep)

    def bbox(self) -> tuple[Vec2, Vec2]:
        """Umschließendes Rechteck (min, max)."""
        pts = [self.start, self.end]
        if self.is_arc:
            c, r = self.center, self.radius
            for deg in (0.0, 90.0, 180.0, 270.0):
                if self.contains_angle(deg):
                    pts.append(Vec2.from_polar(r, deg, c))
        return _bbox_of(pts)

    def distance_to(self, p: Vec2) -> float:
        """Kürzester Abstand eines Punktes zum Stück."""
        if not self.is_arc:
            return _point_segment_distance(p, self.start, self.end)
        c = self.center
        d = p - c
        if d.length() < EPS:
            return self.radius
        if self.contains_angle(d.angle_deg()):
            return abs(d.length() - self.radius)
        return min(p.distance_to(self.start), p.distance_to(self.end))

    def reversed(self) -> Segment:
        """Gleiches Stück in Gegenrichtung."""
        return Segment(self.end, self.start, -self.bulge)


# ---------------------------------------------------------------------------
# Hilfsfunktionen
# ---------------------------------------------------------------------------
def _angle_in_sweep(deg: float, start_deg: float, sweep_deg: float, tol: float = 1e-9) -> bool:
    """Liegt ``deg`` auf dem Bogen, der bei ``start_deg`` beginnt und ``sweep_deg`` überstreicht?"""
    if abs(sweep_deg) >= 360.0 - tol:
        return True
    if sweep_deg >= 0.0:
        return normalize_angle(deg - start_deg) <= sweep_deg + tol
    return normalize_angle(start_deg - deg) <= -sweep_deg + tol


def _bbox_of(points: list[Vec2]) -> tuple[Vec2, Vec2]:
    xs = [p.x for p in points]
    ys = [p.y for p in points]
    return Vec2(min(xs), min(ys)), Vec2(max(xs), max(ys))


def _point_segment_distance(p: Vec2, a: Vec2, b: Vec2) -> float:
    ab = b - a
    denom = ab.dot(ab)
    if denom < EPS * EPS:
        return p.distance_to(a)
    t = max(0.0, min(1.0, (p - a).dot(ab) / denom))
    return p.distance_to(a + ab * t)


def bulge_from_sweep(sweep_deg: float) -> float:
    """bulge aus Öffnungswinkel in Grad (mit Vorzeichen, positiv = GUZ)."""
    return math.tan(math.radians(sweep_deg) / 4.0)


def arc_to_segments(arc: Arc) -> list[Segment]:
    """Bogen als Teilstück(e). Vollkreise werden in zwei Halbkreise geteilt."""
    if arc.sweep >= 360.0 - EPS:
        mid = arc.start_angle + (180.0 if arc.ccw else -180.0)
        b = 1.0 if arc.ccw else -1.0
        p0, p1 = arc.start_point, arc.point_at_angle(mid)
        return [Segment(p0, p1, b), Segment(p1, p0, b)]
    return [Segment(arc.start_point, arc.end_point, bulge_from_sweep(arc.signed_sweep))]


def circle_to_polyline(circle: Circle) -> Polyline:
    """Kreis als geschlossene Polylinie aus zwei Halbkreisen (GUZ)."""
    c, r = circle.center, circle.radius
    return Polyline(
        circle.id,
        circle.layer,
        ((Vec2(c.x + r, c.y), 1.0), (Vec2(c.x - r, c.y), 1.0)),
        closed=True,
    )


def segments_of(e: Entity) -> list[Segment]:
    """Element als Liste von Teilstücken (Kreis: zwei Halbkreise)."""
    match e:
        case Line():
            return [Segment(e.p1, e.p2, 0.0)]
        case Arc():
            return arc_to_segments(e)
        case Circle():
            return circle_to_polyline(e).segments()
        case Polyline():
            return e.segments()
    raise TypeError(f"Unbekannter Elementtyp: {type(e).__name__}")


def polyline_from_segments(id: str, layer: str, segs: list[Segment], closed: bool) -> Polyline:
    """Baut eine Polylinie aus aneinanderhängenden Teilstücken."""
    if not segs:
        raise ValueError("Eine Polylinie braucht mindestens ein Teilstück.")
    verts: list[Vertex] = [(s.start, s.bulge) for s in segs]
    if not closed:
        verts.append((segs[-1].end, 0.0))
    return Polyline(id, layer, tuple(verts), closed)


# ---------------------------------------------------------------------------
# Öffentliche Grundfunktionen (Spezifikation, Abschnitt Module)
# ---------------------------------------------------------------------------
def length(e: Entity) -> float:
    """Länge bzw. Umfang eines Elements in mm."""
    match e:
        case Circle():
            return 2.0 * math.pi * e.radius
        case Arc():
            return e.radius * math.radians(e.sweep)
        case _:
            return sum(s.length() for s in segments_of(e))


def bbox(e: Entity) -> tuple[Vec2, Vec2]:
    """Umschließendes Rechteck als (linke untere Ecke, rechte obere Ecke)."""
    match e:
        case Circle():
            r = Vec2(e.radius, e.radius)
            return e.center - r, e.center + r
        case _:
            boxes = [s.bbox() for s in segments_of(e)]
            if not boxes:
                raise ValueError("Leeres Element hat kein umschließendes Rechteck.")
            return _bbox_of([p for box in boxes for p in box])


def point_at(e: Entity, t: float) -> Vec2:
    """Punkt auf dem Element bei Anteil ``t`` der Länge (0 = Anfang, 1 = Ende).

    Beim Kreis beginnt die Zählung bei 0° und läuft gegen den Uhrzeigersinn.
    """
    if not 0.0 <= t <= 1.0:
        raise ValueError(f"t muss zwischen 0 und 1 liegen, nicht {t}.")
    if isinstance(e, Circle):
        return Vec2.from_polar(e.radius, 360.0 * t, e.center)
    if isinstance(e, Arc):
        return e.point_at_angle(e.start_angle + e.signed_sweep * t)
    segs = segments_of(e)
    target = length(e) * t
    run = 0.0
    for s in segs:
        seg_len = s.length()
        if run + seg_len >= target - EPS:
            return s.point_at_length(target - run)
        run += seg_len
    return segs[-1].end


def start_point(e: Entity) -> Vec2:
    """Anfangspunkt (beim Kreis der Punkt bei 0°)."""
    return point_at(e, 0.0)


def end_point(e: Entity) -> Vec2:
    """Endpunkt (bei geschlossenen Elementen gleich dem Anfangspunkt)."""
    if isinstance(e, Circle) or (isinstance(e, Polyline) and e.closed):
        return point_at(e, 0.0)
    return point_at(e, 1.0)


def is_closed(e: Entity) -> bool:
    """True für Kreis, geschlossene Polylinie und Vollkreis-Bogen."""
    match e:
        case Circle():
            return True
        case Arc():
            return e.sweep >= 360.0 - EPS
        case Polyline():
            return e.closed
        case Line():
            return False
    raise TypeError(f"Unbekannter Elementtyp: {type(e).__name__}")


def distance_to(e: Entity, p: Vec2) -> float:
    """Kürzester Abstand eines Punktes zum Element."""
    return min(s.distance_to(p) for s in segments_of(e))


def with_id(e: Entity, new_id: str) -> Entity:
    """Kopie des Elements mit neuer ID."""
    return replace(e, id=new_id)


def with_layer(e: Entity, layer: str) -> Entity:
    """Kopie des Elements auf einer anderen Ebene."""
    return replace(e, layer=layer)


def to_contours(entities: list[Entity], tol: float = 0.01) -> list[Polyline]:
    """Verkettet lose Elemente zu geschlossenen Konturen.

    Lücken bis ``tol`` werden geschlossen. Offene Ketten mit größeren Lücken
    werden nicht zurückgegeben; die Meldungen dazu liefert
    :func:`openmill.core.contours.build_contours`.
    """
    return contour_result(entities, tol).contours


def contour_result(entities: list[Entity], tol: float = 0.01) -> ContourResult:
    """Wie :func:`to_contours`, aber mit offenen Ketten und deutschen Meldungen."""
    from openmill.core.contours import build_contours

    return build_contours(entities, tol)
