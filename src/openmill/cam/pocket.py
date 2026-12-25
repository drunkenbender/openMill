"""Tasche konturparallel (M7.3), mit Inseln, Helix/Rampe und Restmaterial.

Ablauf:

1. Fläche der Tasche: alle gewählten geschlossenen Konturen mit
   „gerade/ungerade“-Regel, d. h. innere Konturen sind Inseln.
2. Ringe der Werkzeugmitte: Fläche um ``r + Aufmaß + k·Bahnabstand`` nach
   innen versetzt, k = 0, 1, 2 … bis nichts mehr übrig ist. Jeder Ring wird
   aus der Originalfläche berechnet, damit sich keine Fehler aufsummieren.
3. Reihenfolge von innen nach außen (der äußerste Ring k = 0 ist die
   Schlichtbahn an der Wand). Zwischen den Ringen geht es auf Tiefe weiter,
   wenn die Verbindung innerhalb der erlaubten Fläche liegt, sonst hoch,
   rüber und neu eintauchen.
4. Eintauchen: Helix (Radius so groß wie möglich bis zum eingestellten),
   sonst Rampe entlang des Rings, sonst senkrecht mit Hinweis.
5. Restmaterial: Fläche, die das Werkzeug nicht erreicht (Engstellen, enge
   Innenecken), wird gemeldet.

Umlaufsinn: Gleichlauf = Wand rechts von der Fahrtrichtung, d. h. Außenringe
gegen den Uhrzeigersinn, Ringe um Inseln im Uhrzeigersinn.
"""

from __future__ import annotations

import math

import numpy as np
import pyclipr

from openmill.cam.common import check_depth, cutting_or_default, start_path
from openmill.cam.operations import Operation
from openmill.cam.stock import Stock
from openmill.cam.toolpath import (
    PathBuilder,
    Toolpath,
    depth_levels,
    nearest_length,
    rotate_to,
    total_length,
    walk,
)
from openmill.cam.tools import CuttingData, Tool
from openmill.core.entities import Polyline, Segment
from openmill.core.offset import SCALE
from openmill.core.polygon import linearize, ring_to_polyline
from openmill.core.units import EPS
from openmill.core.vec import Vec2

Rings = list[np.ndarray]
"""Polygone als Punktlisten (N×2), Außen gegen, Löcher im Uhrzeigersinn."""

TOL = 0.01
REST_MIN_AREA = 0.5
"""Restmaterial unter dieser Fläche (mm²) wird nicht gemeldet."""


# ---------------------------------------------------------------------------
# Flächen mit Clipper2
# ---------------------------------------------------------------------------
def region_of(contours: list[Polyline]) -> Rings:
    """Taschenfläche: geschlossene Konturen nach gerade/ungerade-Regel."""
    clip = pyclipr.Clipper()
    clip.scaleFactor = SCALE
    added = False
    for c in contours:
        if not c.closed:
            continue
        pts = linearize(c, TOL / 4)
        clip.addPath(np.array([[p.x, p.y] for p in pts], dtype=float), pyclipr.PathType.Subject)
        added = True
    if not added:
        return []
    return list(clip.execute(pyclipr.ClipType.Union, pyclipr.FillRule.EvenOdd))


def _offset_positive(rings: Rings, distance: float) -> Rings:
    """Gleich orientierte (GUZ) Ringe versetzen; Ergebnis ist ihre Vereinigung."""
    if not rings:
        return []
    off = pyclipr.ClipperOffset()
    off.scaleFactor = SCALE
    off.arcTolerance = TOL / 4 * SCALE
    for ring in rings:
        off.addPath(ring, pyclipr.JoinType.Round, pyclipr.EndType.Polygon)
    return [r for r in off.execute(distance) if len(r) >= 3]


def inset(region: Rings, distance: float) -> Rings:
    """Fläche um ``distance`` versetzen (negativ = kleiner), Ecken rund.

    Außenränder und Löcher werden getrennt versetzt und danach voneinander
    abgezogen; so hängt das Ergebnis nicht vom Umlaufsinn ab, den Clipper
    für Löcher erwartet.
    """
    if not region:
        return []
    outers = [r for r in region if ring_area(r) > 0]
    holes = [r[::-1] for r in region if ring_area(r) < 0]
    grown_outers = _offset_positive(outers, distance)
    grown_holes = _offset_positive(holes, -distance)
    if not grown_holes:
        return grown_outers
    return [r for r in difference(grown_outers, grown_holes) if len(r) >= 3]


def ring_area(ring: np.ndarray) -> float:
    x, y = ring[:, 0], ring[:, 1]
    return 0.5 * float(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1)))


def region_area(region: Rings) -> float:
    return sum(ring_area(r) for r in region)


def difference(a: Rings, b: Rings) -> Rings:
    if not a:
        return []
    clip = pyclipr.Clipper()
    clip.scaleFactor = SCALE
    for r in a:
        clip.addPath(r, pyclipr.PathType.Subject)
    for r in b:
        clip.addPath(r, pyclipr.PathType.Clip)
    return list(clip.execute(pyclipr.ClipType.Difference, pyclipr.FillRule.NonZero))


def points_in_region(region: Rings, pts: np.ndarray) -> np.ndarray:
    """Gerade/ungerade-Test für viele Punkte (N×2) über alle Ringe (Löcher zählen mit)."""
    inside = np.zeros(len(pts), dtype=bool)
    px, py = pts[:, 0][:, None], pts[:, 1][:, None]
    for ring in region:
        x, y = ring[:, 0][None, :], ring[:, 1][None, :]
        x2, y2 = np.roll(ring[:, 0], 1)[None, :], np.roll(ring[:, 1], 1)[None, :]
        crosses = (y > py) != (y2 > py)
        with np.errstate(divide="ignore", invalid="ignore"):
            xs = x + (py - y) * (x2 - x) / (y2 - y)
        inside ^= (np.count_nonzero(crosses & (xs > px), axis=1) % 2).astype(bool)
    return inside


def point_in_region(region: Rings, p: Vec2) -> bool:
    return bool(points_in_region(region, np.array([[p.x, p.y]]))[0])


def distance_to_boundary(region: Rings, p: Vec2) -> float:
    best = math.inf
    for ring in region:
        a = ring
        b = np.roll(ring, -1, axis=0)
        ab = b - a
        ap = np.array([p.x, p.y]) - a
        denom = np.maximum((ab * ab).sum(axis=1), 1e-12)
        t = np.clip((ap * ab).sum(axis=1) / denom, 0.0, 1.0)
        d = np.hypot(*(ap - ab * t[:, None]).T)
        best = min(best, float(d.min()))
    return best


LINK_TOL = 0.02
"""Zugabe in mm für die Prüfung „Verbindung bleibt in der erlaubten Fläche“."""


def segment_inside(region: Rings, a: Vec2, b: Vec2, step: float = 0.5) -> bool:
    """Liegt die Strecke a–b ganz in der Fläche (geprüft an Stützstellen)?"""
    n = max(2, int(a.distance_to(b) / step) + 1)
    t = np.linspace(0.0, 1.0, n + 1)[:, None]
    pts = np.array([a.x, a.y]) + t * np.array([b.x - a.x, b.y - a.y])
    return bool(points_in_region(region, pts).all())


def _to_segments(ring: np.ndarray) -> list[Segment]:
    pts = [Vec2(float(x), float(y)) for x, y in ring]
    poly = ring_to_polyline(pts, "", TOL)
    return poly.segments() if poly is not None else []


# ---------------------------------------------------------------------------
# Bahnen
# ---------------------------------------------------------------------------
def pocket_rings(op: Operation, contours: list[Polyline], tool: Tool) -> tuple[
    list[list[list[Segment]]], Rings, list[str]
]:
    """Ringe je Versatzstufe (außen zuerst), erlaubte Fläche der Mitte, Hinweise."""
    warnings: list[str] = []
    region = region_of(contours)
    if not region:
        return [], [], ["Die Tasche braucht mindestens eine geschlossene Kontur."]
    r = tool.radius
    wall = r + op.stock_to_leave
    step = tool.diameter * op.stepover_pct / 100.0
    allowed = inset(region, -wall)
    if not allowed:
        return [], [], [f"Die Tasche ist zu klein für das Werkzeug Ø{tool.diameter:g}."]
    levels: list[list[list[Segment]]] = []
    k = 0
    while True:
        rings = inset(region, -(wall + k * step)) if k else allowed
        if not rings:
            break
        segs = [s for s in (_to_segments(ring) for ring in rings) if s]
        if op.direction != "climb":
            segs = [[x.reversed() for x in reversed(s)] for s in segs]
        levels.append(segs)
        k += 1
        if k > 10000:
            break
    # Restmaterial: was die Mitte innerhalb von „allowed“ mit Radius r nicht erreicht
    reach = inset(allowed, r)
    target = inset(region, -op.stock_to_leave) if op.stock_to_leave else region
    # Innenecken lassen immer einen kleinen Zwickel stehen (bei 90° etwa 0,21·r²);
    # gemeldet werden nur größere Stellen (Engstellen, spitze Ecken).
    corner = 0.25 * r * r + REST_MIN_AREA
    rest = [x for x in difference(target, reach) if abs(ring_area(x)) > corner]
    rest_area = region_area(rest)
    if rest_area > REST_MIN_AREA:
        warnings.append(
            f"Restmaterial: {len([x for x in rest if ring_area(x) > 0])} Stelle(n), zusammen "
            f"{rest_area:.0f} mm², sind für das Werkzeug Ø{tool.diameter:g} zu eng "
            "(kleineres Werkzeug zum Nacharbeiten verwenden)."
        )
    return levels, allowed, warnings


def sample_ring(ring: list[Segment], total: float, n: int) -> list[Vec2]:
    """``n`` gleich weit auseinanderliegende Punkte auf dem Ring."""
    pts: list[Vec2] = []
    k, base = 0, 0.0
    for i in range(n):
        d = total * i / n
        while k < len(ring) - 1 and d > base + ring[k].length():
            base += ring[k].length()
            k += 1
        pts.append(ring[k].point_at_length(min(d - base, ring[k].length())))
    return pts


def _helix_center(ring: list[Segment], allowed: Rings, want: float) -> tuple[Vec2, float] | None:
    """Platz für eine Helix im Inneren des Rings: Mittelpunkt und größter Radius ≤ want."""
    # Punkte gleichmäßig entlang des Rings (nicht nur Segmentanfänge: ein Kreis-Ring
    # besteht oft aus einem großen Bogen, dessen Anfang den Schwerpunkt verschiebt)
    total = total_length(ring)
    pts = [s.start for s in ring]
    if total > EPS:
        pts = sample_ring(ring, total, 64)
    lo = Vec2(min(p.x for p in pts), min(p.y for p in pts))
    hi = Vec2(max(p.x for p in pts), max(p.y for p in pts))
    centroid = Vec2(sum(p.x for p in pts) / len(pts), sum(p.y for p in pts) / len(pts))
    candidates = [centroid] + [
        Vec2(lo.x + (hi.x - lo.x) * (i + 0.5) / 8, lo.y + (hi.y - lo.y) * (j + 0.5) / 8)
        for i in range(8) for j in range(8)
    ]
    best: tuple[Vec2, float] | None = None
    for c in candidates:
        if not point_in_region(allowed, c):
            continue
        room = distance_to_boundary(allowed, c)
        if best is None or room > best[1]:
            best = (c, room)
            if room >= want:
                break
    if best is None:
        return None
    return best[0], min(want, best[1] - 0.01)


def compute_pocket(
    op: Operation,
    contours: list[Polyline],
    tool: Tool,
    stock: Stock,
    cutting: CuttingData | None = None,
) -> Toolpath:
    """Fräsbahn für eine Taschenbearbeitung."""
    c = cutting_or_default(tool, cutting)
    stepdown, warnings = check_depth(op, tool, stock)
    levels, allowed, more = pocket_rings(op, contours, tool)
    warnings += more
    b = PathBuilder()
    start_path(b, op, tool, c)
    if not levels:
        return Toolpath(op.id, tool.id, b.moves, warnings)
    top = stock.top_z
    clear_z = top + op.clearance
    # Verbindungen dürfen bis genau auf den Rand der erlaubten Fläche gehen
    # (der äußerste Ring liegt dort); daher die Prüfung mit kleiner Zugabe.
    link_area = inset(allowed, LINK_TOL) or allowed
    order = [ring for level in reversed(levels) for ring in level]  # innen nach außen
    plunge_warned = False
    prev = top
    for z in depth_levels(top, op.depth, stepdown):
        at_depth = False
        for ring in order:
            if at_depth:
                at = nearest_length(ring, b.xy)
                ring_r = rotate_to(ring, at)
                start = ring_r[0].start
                if segment_inside(link_area, b.xy, start):
                    b.feed(start.x, start.y, z, c.feed_xy)
                else:
                    at_depth = False
                    ring = ring_r
            if not at_depth:
                vertical, ring_r = _enter(
                    b, op, ring, allowed, link_area, prev, z, clear_z, c, top
                )
                plunge_warned |= vertical
                at_depth = True
            for s in ring_r:
                b.segment(s, z, c.feed_xy)
        b.rapid_z(z + 1.0)
        prev = z
    b.rapid_z(op.safe_z)
    if plunge_warned:
        warnings.append("Für Helix oder Rampe ist zu wenig Platz: Es wird senkrecht eingetaucht.")
    return Toolpath(op.id, tool.id, b.moves, warnings)


def _enter(
    b: PathBuilder, op: Operation, ring: list[Segment], allowed: Rings, link_area: Rings,
    z_from: float,
    z_to: float, clear_z: float, c: CuttingData, top: float,
) -> tuple[bool, list[Segment]]:
    """Auf Tiefe eintauchen und an ``ring`` ankommen.

    Gibt zurück, ob senkrecht eingetaucht wurde, und den Ring ab dem Punkt, an dem
    das Werkzeug ankommt (nach einer Helix der nächstgelegene Punkt).
    """
    above = clear_z if z_from >= top - EPS else z_from + 1.0
    start = ring[0].start
    kind = op.entry.type
    if kind == "helix":
        spot = _helix_center(ring, allowed, op.entry.radius)
        if spot is not None and spot[1] >= max(0.25, 0.05 * op.entry.radius):
            center, radius = spot
            hx = Vec2(center.x + radius, center.y)
            _travel(b, hx, clear_z, op.safe_z)
            b.rapid_z(above)
            b.helix(center, radius, z_from, z_to, op.entry.angle, c.feed_z)
            near = rotate_to(ring, nearest_length(ring, b.xy))
            for r in (near, ring):
                if segment_inside(link_area, b.xy, r[0].start):
                    b.feed(r[0].start.x, r[0].start.y, z_to, c.feed_xy)
                    return False, r
            # Verbindung zum Ring nicht frei: dort mit Rampe weiter
            b.rapid_z(clear_z)
        kind = "ramp"
    _travel(b, start, clear_z, op.safe_z)
    if kind == "ramp" and total_length(ring) > EPS:
        slope = math.tan(math.radians(max(op.entry.angle, 0.5)))
        b.rapid_z(above)
        b.feed_z(z_from, c.feed_z)  # nur durch bereits gefrästes Material bzw. Luft
        ramp = (z_from - z_to) / slope
        walk(b, ring, z_from, z_to, c.feed_xy, ramp)
        # weiter auf Tiefe bis zum Ringanfang (die Rampe wird beim Umlauf noch einmal gefräst)
        total = total_length(ring)
        done = ramp % total
        if done > EPS and total - done > EPS:
            walk(b, rotate_to(ring, done), z_to, z_to, c.feed_xy, total - done)
        return False, ring
    b.rapid_z(above)
    b.feed_z(z_to, c.feed_z)
    return op.entry.type != "plunge", ring


def _travel(b: PathBuilder, p: Vec2, clear_z: float, safe_z: float) -> None:
    """Im Eilgang über ``p`` fahren – seitlich nur oberhalb des Rohteils."""
    if b.pos is None:
        b.rapid(p.x, p.y, safe_z)
        return
    if abs(b.xy.x - p.x) > EPS or abs(b.xy.y - p.y) > EPS:
        b.rapid_z(max(b.z, clear_z))
        b.rapid(p.x, p.y, b.z)
