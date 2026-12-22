"""Werkzeugweg (M7.1): Liste von Bewegungen und Ereignissen.

Nur diese Liste geht später an den Postprozessor (M8) und die Simulation.

* :class:`Rapid` – Eilgang (G00) zum Punkt,
* :class:`Linear` – Gerade mit Vorschub (G01),
* :class:`ArcXY` – Kreisbogen in XY (G02/G03), ``i``/``j`` = Mittelpunkt relativ
  zum Startpunkt; ändert sich Z dabei, ist es eine Schraubenlinie (Helix),
* :class:`ToolChange`, :class:`Spindle`, :class:`Coolant`, :class:`Comment`.

:class:`PathBuilder` merkt sich die aktuelle Position und baut die Liste; die
Hilfsfunktionen darunter laufen Konturen ab (auch mit sich änderndem Z).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from openmill.core.entities import Segment
from openmill.core.units import EPS
from openmill.core.vec import Vec2


@dataclass(frozen=True, slots=True)
class Rapid:
    x: float
    y: float
    z: float


@dataclass(frozen=True, slots=True)
class Linear:
    x: float
    y: float
    z: float
    feed: float


@dataclass(frozen=True, slots=True)
class ArcXY:
    x: float
    y: float
    z: float
    i: float
    j: float
    cw: bool
    feed: float


@dataclass(frozen=True, slots=True)
class ToolChange:
    tool: int
    """Werkzeugnummer (T)."""
    offset: int = 0
    """Korrekturnummer (D/H)."""
    name: str = ""
    diameter: float = 0.0


@dataclass(frozen=True, slots=True)
class Spindle:
    rpm: float
    dir: str = "cw"
    """``cw`` (M03), ``ccw`` (M04) oder ``off`` (M05)."""


@dataclass(frozen=True, slots=True)
class Coolant:
    on: bool
    mode: str = "flood"


@dataclass(frozen=True, slots=True)
class Comment:
    text: str


Motion = Rapid | Linear | ArcXY
Move = Rapid | Linear | ArcXY | ToolChange | Spindle | Coolant | Comment


@dataclass
class Toolpath:
    """Fräsbahn einer Bearbeitung."""

    op_id: str
    tool_id: str
    moves: list[Move] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    """Hinweise für den Benutzer (z. B. Restmaterial, Tiefe zu groß)."""
    signature: str = ""
    """Stand der Geometrie bei der Berechnung (für „veraltet“)."""

    def motions(self) -> list[Motion]:
        """Nur die Bewegungen."""
        return [m for m in self.moves if isinstance(m, (Rapid, Linear, ArcXY))]


# ---------------------------------------------------------------------------
# Bauen
# ---------------------------------------------------------------------------
class PathBuilder:
    """Baut eine Bewegungsliste und merkt sich die aktuelle Position."""

    def __init__(self, start: tuple[float, float, float] | None = None) -> None:
        self.moves: list[Move] = []
        self.pos: tuple[float, float, float] | None = start

    @property
    def xy(self) -> Vec2:
        assert self.pos is not None
        return Vec2(self.pos[0], self.pos[1])

    @property
    def z(self) -> float:
        assert self.pos is not None
        return self.pos[2]

    def add(self, move: Move) -> None:
        self.moves.append(move)
        if isinstance(move, (Rapid, Linear, ArcXY)):
            self.pos = (move.x, move.y, move.z)

    def _same(self, x: float, y: float, z: float) -> bool:
        p = self.pos
        return p is not None and abs(p[0] - x) < EPS and abs(p[1] - y) < EPS and abs(p[2] - z) < EPS

    def rapid(self, x: float, y: float, z: float) -> None:
        if not self._same(x, y, z):
            self.add(Rapid(x, y, z))

    def rapid_z(self, z: float) -> None:
        self.rapid(self.xy.x, self.xy.y, z)

    def feed(self, x: float, y: float, z: float, f: float) -> None:
        if not self._same(x, y, z):
            self.add(Linear(x, y, z, f))

    def feed_z(self, z: float, f: float) -> None:
        self.feed(self.xy.x, self.xy.y, z, f)

    def segment(self, seg: Segment, z_end: float, f: float) -> None:
        """Strecke oder Bogen ab der aktuellen Position bis ``seg.end`` (Z linear bis z_end)."""
        if seg.is_arc:
            c = seg.center
            s = self.xy
            self.add(ArcXY(seg.end.x, seg.end.y, z_end, c.x - s.x, c.y - s.y,
                           seg.sweep_rad < 0, f))
        else:
            self.feed(seg.end.x, seg.end.y, z_end, f)

    def helix(self, center: Vec2, radius: float, z_from: float, z_to: float,
              angle_deg: float, f: float, ccw: bool = True) -> None:
        """Schraubenlinie um ``center`` von z_from auf z_to, danach ein ebener Vollkreis.

        Pro Umdrehung sinkt Z um ``2·π·r·tan(Winkel)``. Ausgegeben wird in
        Halbkreisen (Vollkreise lassen sich im G-Code nicht eindeutig schreiben).
        """
        start = Vec2(center.x + radius, center.y)
        self.feed(start.x, start.y, z_from, f)
        drop_half = math.pi * radius * math.tan(math.radians(angle_deg))
        z = z_from
        half = 0
        while z - z_to > EPS:
            z = max(z_to, z - drop_half)
            self._half_turn(center, radius, half, z, f, ccw)
            half += 1
        for _ in range(2):  # Boden glatt fräsen
            self._half_turn(center, radius, half, z_to, f, ccw)
            half += 1

    def _half_turn(self, c: Vec2, r: float, half: int, z: float, f: float, ccw: bool) -> None:
        sign = 1.0 if half % 2 == 0 else -1.0
        end = Vec2(c.x - sign * r, c.y)
        s = self.xy
        self.add(ArcXY(end.x, end.y, z, c.x - s.x, c.y - s.y, not ccw, f))


# ---------------------------------------------------------------------------
# Konturen ablaufen
# ---------------------------------------------------------------------------
def total_length(segs: list[Segment]) -> float:
    return sum(s.length() for s in segs)


def sub_segment(seg: Segment, a: float, b: float) -> Segment:
    """Teilstück von Länge ``a`` bis ``b`` (gemessen ab ``seg.start``)."""
    p, q = seg.point_at_length(a), seg.point_at_length(b)
    if not seg.is_arc:
        return Segment(p, q, 0.0)
    part = seg.sweep_rad * (b - a) / seg.length()
    return Segment(p, q, math.tan(part / 4.0))


def cut_at(segs: list[Segment], positions: list[float]) -> list[Segment]:
    """Konturstücke an den Längen ``positions`` (ab Anfang) zerschneiden."""
    cuts = sorted(p for p in positions if EPS < p < total_length(segs) - EPS)
    out: list[Segment] = []
    pos = 0.0
    for seg in segs:
        length = seg.length()
        start = 0.0
        while cuts and cuts[0] < pos + length - EPS:
            local = cuts.pop(0) - pos
            if local - start > EPS:
                out.append(sub_segment(seg, start, local))
            start = local
        out.append(sub_segment(seg, start, length) if start > EPS else seg)
        pos += length
    return [s for s in out if s.length() > EPS]


def rotate_to(segs: list[Segment], at: float) -> list[Segment]:
    """Geschlossene Kontur so drehen, dass sie bei Länge ``at`` beginnt."""
    total = total_length(segs)
    at = at % total if total > EPS else 0.0
    if at < EPS or total - at < EPS:
        return list(segs)
    pieces = cut_at(segs, [at])
    pos = 0.0
    for k, s in enumerate(pieces):
        if abs(pos - at) < 1e-6:
            return pieces[k:] + pieces[:k]
        pos += s.length()
    return pieces


def nearest_length(segs: list[Segment], p: Vec2, samples: int = 24) -> float:
    """Länge entlang der Kontur, an der sie ``p`` am nächsten kommt.

    Erst grob abtasten, dann in den drei besten Abschnitten verfeinern. Ohne
    Verfeinerung lag der Punkt auf großen Bögen (Kreistaschen) bis zu 15°
    daneben, und die Verbindungen zwischen den Ringen wurden zu einer
    Zickzacklinie (Erik, 22.12.).
    """
    found: list[tuple[float, float, int, float, float]] = []  # d, t, Segment, Schritt, Basis
    pos = 0.0
    for i, s in enumerate(segs):
        length = s.length()
        n = max(2, min(samples, int(length / 0.5) + 2))
        seg_best = (math.inf, 0.0)
        for k in range(n + 1):
            t = length * k / n
            d = s.point_at_length(t).distance_to(p)
            if d < seg_best[0]:
                seg_best = (d, t)
        found.append((seg_best[0], seg_best[1], i, length / n, pos))
        pos += length
    if not found:
        return 0.0
    found.sort()
    best_d, best = found[0][0], found[0][4] + found[0][1]
    for _d, t0, i, step, base in found[:3]:
        s = segs[i]
        lo, hi = max(0.0, t0 - step), min(s.length(), t0 + step)
        for _ in range(40):  # Dreiteilung: der Abstand ist im Abschnitt einbuchtig
            a = lo + (hi - lo) / 3
            b = hi - (hi - lo) / 3
            if s.point_at_length(a).distance_to(p) < s.point_at_length(b).distance_to(p):
                hi = b
            else:
                lo = a
        t = (lo + hi) / 2
        d = s.point_at_length(t).distance_to(p)
        if d < best_d:
            best_d, best = d, base + t
    return best


def walk(
    b: PathBuilder, segs: list[Segment], z_start: float, z_end: float, f: float,
    length: float | None = None,
) -> list[Segment]:
    """Kontur ab Anfang ``length`` mm ablaufen (zyklisch), Z linear von z_start bis z_end.

    Gibt die abgelaufenen Stücke zurück (für Rampen, die danach noch einmal
    auf Tiefe gefahren werden).
    """
    total = total_length(segs)
    if total < EPS:
        return []
    length = total if length is None else length
    done = 0.0
    walked: list[Segment] = []
    while length - done > EPS:
        for s in segs:
            remaining = length - done
            if remaining <= EPS:
                break
            piece = s if s.length() <= remaining + EPS else sub_segment(s, 0.0, remaining)
            done += piece.length()
            z = z_start + (z_end - z_start) * min(1.0, done / length)
            b.segment(piece, z, f)
            walked.append(piece)
    return walked


def depth_levels(top: float, depth: float, stepdown: float) -> list[float]:
    """Z-Ebenen von oben nach unten in gleichen Schritten (≤ stepdown)."""
    total = top - depth
    if total <= EPS:
        return []
    n = max(1, math.ceil(total / stepdown - 1e-9))
    return [top - total * k / n for k in range(1, n + 1)]
