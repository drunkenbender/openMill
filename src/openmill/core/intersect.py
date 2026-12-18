"""Schnittpunkte zwischen Teilstücken und Elementen (für Fangen, später Trimmen).

Jedes Teilstück ist eine Strecke oder ein Kreisbogen (``Segment`` mit bulge).
Gerechnet wird zuerst mit der ganzen Geraden bzw. dem ganzen Kreis, danach
werden nur die Punkte behalten, die auf beiden Teilstücken liegen.
"""

from __future__ import annotations

import math

from openmill.core.entities import Entity, Segment, segments_of
from openmill.core.units import EPS
from openmill.core.vec import Vec2

_ON_TOL = 1e-7
"""Toleranz für „liegt auf dem Teilstück“ (relativ zur Länge bzw. in Grad)."""


def _on_line_part(p: Vec2, s: Segment) -> bool:
    d = s.end - s.start
    denom = d.dot(d)
    if denom < EPS * EPS:
        return p.distance_to(s.start) <= EPS
    t = (p - s.start).dot(d) / denom
    return -_ON_TOL <= t <= 1.0 + _ON_TOL


def _on_arc_part(p: Vec2, s: Segment) -> bool:
    c = s.center
    return s.contains_angle(math.degrees(math.atan2(p.y - c.y, p.x - c.x)))


def on_segment(p: Vec2, s: Segment) -> bool:
    """Liegt der Punkt ``p`` (der auf der Geraden bzw. dem Kreis liegt) im Teilstück?"""
    return _on_arc_part(p, s) if s.is_arc else _on_line_part(p, s)


_on = on_segment


def line_line(a1: Vec2, a2: Vec2, b1: Vec2, b2: Vec2) -> Vec2 | None:
    """Schnittpunkt zweier unendlicher Geraden; None bei parallelen Geraden."""
    da, db = a2 - a1, b2 - b1
    denom = da.cross(db)
    if abs(denom) < EPS * max(1.0, da.length() * db.length()):
        return None
    t = (b1 - a1).cross(db) / denom
    return a1 + da * t


def line_circle(a: Vec2, b: Vec2, center: Vec2, radius: float) -> list[Vec2]:
    """Schnittpunkte einer unendlichen Geraden mit einem Kreis (0, 1 oder 2)."""
    d = b - a
    dd = d.dot(d)
    if dd < EPS * EPS:
        return []
    t0 = (center - a).dot(d) / dd
    foot = a + d * t0
    h2 = radius * radius - foot.distance_to(center) ** 2
    if h2 < -EPS:
        return []
    if h2 <= EPS * radius:
        return [foot]
    off = d * (math.sqrt(h2) / math.sqrt(dd))
    return [foot - off, foot + off]


def circle_circle(c1: Vec2, r1: float, c2: Vec2, r2: float) -> list[Vec2]:
    """Schnittpunkte zweier Kreise (0, 1 oder 2). Gleiche Kreise: keine."""
    d = c1.distance_to(c2)
    if d < EPS or d > r1 + r2 + EPS or d < abs(r1 - r2) - EPS:
        return []
    a = (r1 * r1 - r2 * r2 + d * d) / (2.0 * d)
    h2 = r1 * r1 - a * a
    u = (c2 - c1) / d
    mid = c1 + u * a
    if h2 <= EPS * max(r1, r2):
        return [mid]
    h = math.sqrt(h2)
    n = u.perp_left() * h
    return [mid + n, mid - n]


def intersect_segments(a: Segment, b: Segment) -> list[Vec2]:
    """Schnittpunkte zweier Teilstücke."""
    if a.is_arc and b.is_arc:
        raw = circle_circle(a.center, a.radius, b.center, b.radius)
    elif a.is_arc:
        raw = line_circle(b.start, b.end, a.center, a.radius)
    elif b.is_arc:
        raw = line_circle(a.start, a.end, b.center, b.radius)
    else:
        p = line_line(a.start, a.end, b.start, b.end)
        raw = [p] if p is not None else []
    return [p for p in raw if _on(p, a) and _on(p, b)]


def intersections(e1: Entity, e2: Entity) -> list[Vec2]:
    """Alle Schnittpunkte zweier Elemente (doppelte Punkte zusammengefasst)."""
    result: list[Vec2] = []
    for s1 in segments_of(e1):
        for s2 in segments_of(e2):
            for p in intersect_segments(s1, s2):
                if all(p.distance_to(q) > 1e-6 for q in result):
                    result.append(p)
    return result


def self_intersections(e: Entity) -> list[Vec2]:
    """Punkte, an denen sich nicht benachbarte Teilstücke eines Elements schneiden."""
    segs = segments_of(e)
    result: list[Vec2] = []
    n = len(segs)
    for i in range(n):
        for j in range(i + 2, n):
            if i == 0 and j == n - 1:
                continue  # erstes und letztes Stück einer geschlossenen Kontur
            for p in intersect_segments(segs[i], segs[j]):
                if all(p.distance_to(q) > 1e-6 for q in result):
                    result.append(p)
    return result
