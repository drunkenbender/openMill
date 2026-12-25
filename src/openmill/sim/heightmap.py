"""Materialabtrag als Höhenbild (M8.4).

Das Rohteil wird in quadratische Zellen (Standard 0,25 mm) geteilt; jede Zelle
speichert die Höhe der Oberfläche. Fährt das Werkzeug über eine Zelle, sinkt
ihre Höhe auf die Unterkante des Werkzeugs (Schaftfräser flach, Kugelfräser
rund). Eilgänge, die dabei Material berühren, werden als Kollision gemerkt.

:class:`Simulator` arbeitet Bewegung für Bewegung (für das Abspielen),
:func:`simulate` rechnet alles auf einmal.
"""

from __future__ import annotations

import itertools
import math
from dataclasses import dataclass, field

import numpy as np

from openmill.cam.stock import Stock, stock_rect
from openmill.cam.toolpath import ArcXY, Linear, Move, Rapid, ToolChange
from openmill.cam.tools import Tool

FALLBACK_TOOL = Tool(id="?", number=0, name="unbekannt", diameter=6.0)
"""Für Werkzeugnummern, die nicht in der Werkzeugliste stehen."""
COLLISION_TOL = 0.05
"""So tief (mm) darf ein Eilgang Material „streifen“, bevor es eine Kollision ist."""


@dataclass
class Heightmap:
    """Höhenbild des Rohteils. ``z[row, col]``, Zeile 0 = kleinstes Y."""

    x0: float
    y0: float
    cell: float
    z: np.ndarray
    top: float
    bottom: float
    owner: np.ndarray | None = None
    """Werkzeugnummer, die jede Zelle zuletzt bearbeitet hat (0 = unberührt) – für die
    Farben je Werkzeug in der 3D-Simulation."""
    dirty: list[int] | None = None
    """Geänderter Bereich seit dem letzten :meth:`take_dirty` als [r0, r1, c0, c1]."""

    def __post_init__(self) -> None:
        if self.owner is None:
            self.owner = np.zeros(self.z.shape, dtype=np.uint8)

    def mark(self, r0: int, r1: int, c0: int, c1: int) -> None:
        """Bereich als geändert merken."""
        d = self.dirty
        if d is None:
            self.dirty = [r0, r1, c0, c1]
        else:
            self.dirty = [min(d[0], r0), max(d[1], r1), min(d[2], c0), max(d[3], c1)]

    def take_dirty(self) -> list[int] | None:
        """Geänderten Bereich abholen und zurücksetzen."""
        d, self.dirty = self.dirty, None
        return d

    @property
    def shape(self) -> tuple[int, int]:
        rows, cols = self.z.shape
        return int(rows), int(cols)

    def centers(self) -> tuple[np.ndarray, np.ndarray]:
        rows, cols = self.shape
        xs = self.x0 + (np.arange(cols) + 0.5) * self.cell
        ys = self.y0 + (np.arange(rows) + 0.5) * self.cell
        return xs, ys

    def height_at(self, x: float, y: float) -> float:
        col = int((x - self.x0) / self.cell)
        row = int((y - self.y0) / self.cell)
        rows, cols = self.shape
        if 0 <= row < rows and 0 <= col < cols:
            return float(self.z[row, col])
        return self.top


def empty_heightmap(stock: Stock, cell: float = 0.25) -> Heightmap:
    lo, hi = stock_rect(stock)
    cols = max(1, math.ceil((hi.x - lo.x) / cell))
    rows = max(1, math.ceil((hi.y - lo.y) / cell))
    z = np.full((rows, cols), stock.top_z, dtype=np.float32)
    return Heightmap(lo.x, lo.y, cell, z, stock.top_z, stock.bottom_z)


@dataclass(frozen=True)
class Collision:
    index: int
    """Index der Bewegung in der Liste."""
    x: float
    y: float
    z: float
    depth: float
    """Wie tief der Eilgang im Material war (mm)."""


@dataclass
class Simulator:
    """Schrittweise Simulation einer Bewegungsliste."""

    moves: list[Move]
    stock: Stock
    tools: dict[int, Tool]
    cell: float = 0.25
    hm: Heightmap = field(init=False)
    index: int = field(init=False, default=0)
    pos: tuple[float, float, float] | None = field(init=False, default=None)
    tool: Tool = field(init=False, default=FALLBACK_TOOL)
    collisions: list[Collision] = field(init=False, default_factory=list)
    """Eilgänge, die Material berührt haben."""
    plunges: list[Collision] = field(init=False, default_factory=list)
    """Senkrechtes Eintauchen (Vorschub nur in Z) in noch vorhandenes Material."""
    unknown_tools: set[int] = field(init=False, default_factory=set)
    rest: list[tuple[float, float, float]] = field(init=False, default_factory=list)
    """Noch zu fahrende Punkte der angefangenen Bewegung (für langsames Abspielen)."""

    def __post_init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self.hm = empty_heightmap(self.stock, self.cell)
        self.index = 0
        self.pos = None
        self.tool = FALLBACK_TOOL
        self.collisions = []
        self.plunges = []
        self.unknown_tools = set()
        self.rest = []

    @property
    def done(self) -> bool:
        return self.index >= len(self.moves)

    def step(self, count: int = 1) -> int:
        """Bis zu ``count`` Einträge abarbeiten; liefert die Zahl der Bewegungen."""
        motions = 0
        if self.rest and count > 0:  # angefangene Bewegung zu Ende fahren
            self._walk(math.inf)
            motions += 1
            count -= 1
        while count > 0 and not self.done:
            m = self.moves[self.index]
            if isinstance(m, ToolChange):
                tool = self.tools.get(m.tool)
                if tool is None:
                    self.unknown_tools.add(m.tool)
                    tool = FALLBACK_TOOL
                self.tool = tool
            elif isinstance(m, (Rapid, Linear, ArcXY)):
                self._move(m)
                motions += 1
                count -= 1
            self.index += 1
        return motions

    def advance(self, budget: float, rapid_factor: float = 0.2) -> None:
        """Etwa ``budget`` mm Weg fahren, auch mitten in eine Bewegung hinein.

        Eilgänge zählen mit ``rapid_factor`` (sie laufen sichtbar schneller).
        So fährt das Werkzeug beim langsamen Abspielen gleichmäßig statt in
        Sprüngen von Bewegung zu Bewegung (Erik, Video 22.12.).
        """
        while budget > 1e-9 and not self.done:
            if not self.rest:
                m = self.moves[self.index]
                if not isinstance(m, (Rapid, Linear, ArcXY)) or self.pos is None:
                    self.step(1)
                    continue
                if self._is_plunge(m) or (isinstance(m, Rapid) and rapid_factor <= 0):
                    self.step(1)
                    continue
                start = self.pos
                end = (m.x, m.y, m.z)
                pts = arc_points(start, m, self.cell) if isinstance(m, ArcXY) else [start, end]
                self.rest = pts[1:]
            factor = rapid_factor if isinstance(self.moves[self.index], Rapid) else 1.0
            used = self._walk(budget / max(factor, 1e-6))
            budget -= max(used * factor, 1e-3)

    def _walk(self, length: float) -> float:
        """Auf der angefangenen Bewegung bis zu ``length`` mm weiterfahren; liefert den Weg."""
        assert self.pos is not None
        m = self.moves[self.index]
        rapid = isinstance(m, Rapid)
        used = 0.0
        while self.rest and used < length:
            a, b = self.pos, self.rest[0]
            d = math.dist(a, b)
            if used + d <= length:
                q = b
                self.rest.pop(0)
            else:
                t = (length - used) / d
                q = (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t,
                     a[2] + (b[2] - a[2]) * t)
            hit = cut_segment(self.hm, self.tool, a, q, check=rapid)
            if hit is not None and rapid and not any(c.index == self.index
                                                     for c in self.collisions):
                self.collisions.append(Collision(self.index, *hit))
            self.pos = q
            if q is b:
                used += d
            else:
                used = length  # Rest des Takts verbraucht (keine Rundungsschleife)
                break
        if not self.rest:
            self.index += 1
        return used

    def _is_plunge(self, m: Rapid | Linear | ArcXY) -> bool:
        assert self.pos is not None
        return (isinstance(m, Linear)
                and math.hypot(m.x - self.pos[0], m.y - self.pos[1]) < 1e-6
                and m.z < self.pos[2] - 1e-6 and self.tool.type != "drill")

    def run_to(self, index: int) -> None:
        """Bis vor Eintrag ``index`` rechnen (rückwärts: von vorn)."""
        if index < self.index:
            self.reset()
        while self.index < min(index, len(self.moves)):
            self.step(1)

    def _move(self, m: Rapid | Linear | ArcXY) -> None:
        end = (m.x, m.y, m.z)
        if self.pos is None:
            self.pos = end
            return
        start = self.pos
        pts = arc_points(start, m, self.cell) if isinstance(m, ArcXY) else [start, end]
        rapid = isinstance(m, Rapid)
        plunge = (
            isinstance(m, Linear)
            and math.hypot(m.x - start[0], m.y - start[1]) < 1e-6
            and m.z < start[2] - 1e-6
            and self.tool.type != "drill"
        )
        if plunge:
            hit = cut_segment(self.hm, self.tool, start, end, check=True)
            if hit is not None:
                self.plunges.append(Collision(self.index, m.x, m.y, m.z, hit[3]))
            self.pos = end
            return
        for a, b in itertools.pairwise(pts):
            hit = cut_segment(self.hm, self.tool, a, b, check=rapid)
            if hit is not None and rapid:
                x, y, z, depth = hit
                self.collisions.append(Collision(self.index, x, y, z, depth))
                rapid = False  # eine Meldung je Bewegung reicht
        self.pos = end


def arc_points(
    start: tuple[float, float, float], m: ArcXY, cell: float
) -> list[tuple[float, float, float]]:
    """Bogen (auch Schraubenlinie) als Polygonzug, Sehnenfehler ≤ cell/2."""
    cx, cy = start[0] + m.i, start[1] + m.j
    r = math.hypot(m.i, m.j)
    a0 = math.atan2(start[1] - cy, start[0] - cx)
    a1 = math.atan2(m.y - cy, m.x - cx)
    sweep = a1 - a0
    if m.cw:
        if sweep >= -1e-9:
            sweep -= 2 * math.pi
    elif sweep <= 1e-9:
        sweep += 2 * math.pi
    tol = max(cell / 2, 1e-3)
    max_step = 2 * math.acos(max(-1.0, 1 - tol / r)) if r > tol else math.pi / 4
    n = max(2, math.ceil(abs(sweep) / max(max_step, 1e-3)))
    out = []
    for k in range(n + 1):
        t = k / n
        a = a0 + sweep * t
        out.append((cx + r * math.cos(a), cy + r * math.sin(a), start[2] + (m.z - start[2]) * t))
    out[-1] = (m.x, m.y, m.z)
    return out


def cut_segment(
    hm: Heightmap,
    tool: Tool,
    a: tuple[float, float, float],
    b: tuple[float, float, float],
    check: bool = False,
) -> tuple[float, float, float, float] | None:
    """Werkzeug von a nach b ziehen; Höhen absenken.

    Mit ``check`` wird zuerst geprüft, ob das Werkzeug Material berührt
    (für Eilgänge); dann liefert die Funktion Ort und Tiefe der Berührung.
    """
    r = tool.diameter / 2.0
    length = math.hypot(b[0] - a[0], b[1] - a[1])
    piece = max(4 * r, 2.0)
    if length > piece:  # lange Strecken teilen, damit die Fenster klein bleiben
        n = math.ceil(length / piece)
        hit = None
        for k in range(n):
            t0, t1 = k / n, (k + 1) / n
            p = tuple(a[i] + (b[i] - a[i]) * t0 for i in range(3))
            q = tuple(a[i] + (b[i] - a[i]) * t1 for i in range(3))
            h = cut_segment(hm, tool, p, q, check)  # type: ignore[arg-type]
            hit = hit or h
        return hit
    rows, cols = hm.shape
    c0 = max(0, int((min(a[0], b[0]) - r - hm.x0) / hm.cell))
    c1 = min(cols, int((max(a[0], b[0]) + r - hm.x0) / hm.cell) + 1)
    r0 = max(0, int((min(a[1], b[1]) - r - hm.y0) / hm.cell))
    r1 = min(rows, int((max(a[1], b[1]) + r - hm.y0) / hm.cell) + 1)
    if c0 >= c1 or r0 >= r1:
        return None
    window = hm.z[r0:r1, c0:c1]
    if min(a[2], b[2]) >= float(window.max()):
        return None  # ganz über dem Material
    xs = hm.x0 + (np.arange(c0, c1) + 0.5) * hm.cell
    ys = hm.y0 + (np.arange(r0, r1) + 0.5) * hm.cell
    px = xs[None, :] - a[0]
    py = ys[:, None] - a[1]
    dx, dy = b[0] - a[0], b[1] - a[1]
    if length > 1e-9:
        t = (px * dx + py * dy) / (length * length)
        tc = np.clip(t, 0.0, 1.0)
        dist = np.hypot(px - tc * dx, py - tc * dy)
    else:
        t = tc = np.zeros_like(px + py)
        dist = np.hypot(px, py)
    inside = dist <= r
    if not inside.any():
        return None
    dz = b[2] - a[2]
    if abs(dz) < 1e-9:
        zc = np.full(dist.shape, a[2])
    elif length > 1e-9:
        # tiefster Punkt der Mitte, solange die Zelle unter dem Werkzeug liegt
        half = np.sqrt(np.maximum(r * r - dist * dist, 0.0)) / length
        lo = np.clip(t - half, 0.0, 1.0)
        hi = np.clip(t + half, 0.0, 1.0)
        zc = np.minimum(a[2] + dz * lo, a[2] + dz * hi)
    else:
        zc = np.full(dist.shape, min(a[2], b[2]))
    if tool.type == "ball":
        zc = zc + r - np.sqrt(np.maximum(r * r - dist * dist, 0.0))
    zc = np.where(inside, zc, np.inf)
    hit = None
    if check:
        over = window - zc
        worst = float(over.max())
        if worst > COLLISION_TOL:
            row, col = np.unravel_index(int(over.argmax()), over.shape)
            hit = (float(xs[col]), float(ys[row]), float(zc[row, col]), worst)
    lower = zc.astype(np.float32) < window - 1e-4
    if lower.any():
        np.minimum(window, zc.astype(np.float32), out=window)
        assert hm.owner is not None
        hm.owner[r0:r1, c0:c1][lower] = min(max(tool.number, 1), 255)
        hm.mark(r0, r1, c0, c1)
    return hit


def simulate(
    moves: list[Move], stock: Stock, tools: dict[int, Tool], cell: float = 0.25
) -> Heightmap:
    """Ganze Bewegungsliste simulieren (Schnittstelle der Spezifikation)."""
    sim = Simulator(moves, stock, tools, cell)
    sim.step(len(moves) + 1)
    return sim.hm


def depth_colors(hm: Heightmap) -> np.ndarray:
    """Draufsicht als RGB-Bild (Zeile 0 = oben = größtes Y), Tiefe als Farbe.

    Unbearbeitet = helles Holz, tiefer = dunkler und blauer, durchgefräst =
    fast schwarz. Eine leichte Schattierung (Licht von links oben) lässt
    Kanten plastisch wirken.
    """
    z = hm.z
    span = max(hm.top - hm.bottom, 1e-6)
    depth = np.clip((hm.top - z) / span, 0.0, 1.0)  # 0 oben … 1 Unterseite
    wood = np.array([222, 196, 150], dtype=np.float32)
    deep = np.array([40, 70, 140], dtype=np.float32)
    rgb = wood[None, None, :] * (1 - depth[..., None]) + deep[None, None, :] * depth[..., None]
    cut = (hm.top - z) > 1e-3
    rgb = np.where(cut[..., None], rgb * 0.92, rgb)
    through = z <= hm.bottom + 1e-3
    rgb = np.where(through[..., None], np.array([25, 25, 30], dtype=np.float32), rgb)
    gy, gx = np.gradient(z.astype(np.float32), hm.cell)
    shade = np.clip(1.0 + 0.35 * (gx - gy) / np.sqrt(1 + gx * gx + gy * gy), 0.6, 1.3)
    rgb = np.clip(rgb * shade[..., None], 0, 255).astype(np.uint8)
    return np.ascontiguousarray(rgb[::-1])
