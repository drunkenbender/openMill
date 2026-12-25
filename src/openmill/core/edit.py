"""Bearbeiten (M4.1–M4.3): Transformieren, Trimmen, Teilen, Verbinden, Abrunden, Fase.

Alle Funktionen sind rein: Sie ändern nichts am Dokument, sondern liefern
neue Elemente. Die Oberfläche ersetzt damit die alten Elemente in einem
Undo-Schritt (``Document.replace``).

Begriffe:

* **Position t** auf einem Element = Länge vom Anfang bis zum Punkt (mm).
  Kreise beginnen bei 0° und laufen gegen den Uhrzeigersinn.
* **Ecke P** bei Abrunden/Fase = Schnittpunkt der beiden (ggf. verlängerten)
  Elemente; **fernes Ende F** = der Endpunkt, der weiter von P weg liegt.
  Behalten wird jeweils das Stück von F bis zum neuen Berührpunkt.
"""

from __future__ import annotations

import itertools
import math
from dataclasses import dataclass, replace

from openmill.core.arcfit import fit_arcs
from openmill.core.contours import build_contours
from openmill.core.entities import (
    Arc,
    Circle,
    Entity,
    Line,
    Polyline,
    Segment,
    length,
    polyline_from_segments,
    segments_of,
)
from openmill.core.intersect import (
    circle_circle,
    intersections,
    line_circle,
    line_line,
    on_segment,
)
from openmill.core.polygon import linearize, ring_to_polyline
from openmill.core.units import EPS, new_id, normalize_angle
from openmill.core.vec import Vec2


# ---------------------------------------------------------------------------
# Transformieren (M4.1)
# ---------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class Affine2:
    """Affine Abbildung p' = A·p + t mit A = [[a, b], [c, d]], t = (e, f)."""

    a: float = 1.0
    b: float = 0.0
    c: float = 0.0
    d: float = 1.0
    e: float = 0.0
    f: float = 0.0

    def apply(self, p: Vec2) -> Vec2:
        """Punkt abbilden."""
        return Vec2(self.a * p.x + self.b * p.y + self.e, self.c * p.x + self.d * p.y + self.f)

    @property
    def det(self) -> float:
        """Determinante; < 0 heißt gespiegelt."""
        return self.a * self.d - self.b * self.c

    @property
    def keeps_circles(self) -> bool:
        """True, wenn Kreise Kreise bleiben (nicht in X und Y verschieden skaliert)."""
        size = max(abs(self.a), abs(self.b), abs(self.c), abs(self.d))
        across = self.a * self.b + self.c * self.d
        diff = self.a**2 + self.c**2 - self.b**2 - self.d**2
        return max(abs(across), abs(diff)) <= 1e-9 * size * size

    @staticmethod
    def translate(dx: float, dy: float) -> Affine2:
        """Verschieben um (dx, dy)."""
        return Affine2(e=dx, f=dy)

    @staticmethod
    def rotate(deg: float, center: Vec2 = Vec2(0.0, 0.0)) -> Affine2:  # noqa: B008
        """Drehen um ``deg`` Grad (gegen den Uhrzeigersinn) um ``center``."""
        r = math.radians(deg)
        cos_a, sin_a = math.cos(r), math.sin(r)
        return Affine2(
            cos_a,
            -sin_a,
            sin_a,
            cos_a,
            center.x - cos_a * center.x + sin_a * center.y,
            center.y - sin_a * center.x - cos_a * center.y,
        )

    @staticmethod
    def scale(factor: float, center: Vec2 = Vec2(0.0, 0.0)) -> Affine2:  # noqa: B008
        """Gleichmäßig skalieren um ``center``."""
        if abs(factor) < EPS:
            raise ValueError("Der Faktor darf nicht 0 sein.")
        return Affine2(factor, 0.0, 0.0, factor, center.x * (1 - factor), center.y * (1 - factor))

    @staticmethod
    def scale_xy(fx: float, fy: float, center: Vec2 = Vec2(0.0, 0.0)) -> Affine2:  # noqa: B008
        """X und Y getrennt skalieren um ``center``."""
        if abs(fx) < EPS or abs(fy) < EPS:
            raise ValueError("Der Faktor darf nicht 0 sein.")
        return Affine2(fx, 0.0, 0.0, fy, center.x * (1 - fx), center.y * (1 - fy))

    @staticmethod
    def mirror(p1: Vec2, p2: Vec2) -> Affine2:
        """Spiegeln an der Geraden durch ``p1`` und ``p2``."""
        if p1.distance_to(p2) < EPS:
            raise ValueError("Die Spiegelachse braucht zwei verschiedene Punkte.")
        u = (p2 - p1).normalized()
        a = 2 * u.x * u.x - 1
        b = 2 * u.x * u.y
        d = 2 * u.y * u.y - 1
        # p' = R·(p - p1) + p1
        return Affine2(a, b, b, d, p1.x - a * p1.x - b * p1.y, p1.y - b * p1.x - d * p1.y)


def _transform_as_polyline(e: Entity, m: Affine2, tol: float = 0.01) -> Entity:
    """Element mit Bögen ungleich skalieren: Punktfolge abbilden, Bögen neu einpassen."""
    stretch = max(math.hypot(m.a, m.c), math.hypot(m.b, m.d), 1.0)
    pts = [m.apply(p) for p in linearize(e, tol / 4 / stretch)]
    if _closed(e):
        ring = ring_to_polyline(pts, e.layer, tol)
        if ring is None:
            raise ValueError("Beim Skalieren bliebe nichts übrig.")
        return replace(ring, id=e.id)
    return polyline_from_segments(e.id, e.layer, fit_arcs(pts, tol), closed=False)


def transform(e: Entity, m: Affine2) -> Entity:
    """Element abbilden (verschieben, drehen, spiegeln, skalieren).

    ID und Ebene bleiben erhalten. Beim Spiegeln wechselt die Bogenrichtung.
    Werden X und Y verschieden skaliert, wird aus Kreisen und Bögen eine
    Polylinie (Ellipse aus Bögen, Abweichung höchstens etwa 0,01 mm).
    """
    if not m.keeps_circles and any(s.is_arc for s in segments_of(e)):
        return _transform_as_polyline(e, m)
    k = math.sqrt(abs(m.det))
    flip = m.det < 0
    match e:
        case Line():
            return replace(e, p1=m.apply(e.p1), p2=m.apply(e.p2))
        case Circle():
            return replace(e, center=m.apply(e.center), radius=e.radius * k)
        case Arc():
            c = m.apply(e.center)
            s, t = m.apply(e.start_point), m.apply(e.end_point)
            return replace(
                e,
                center=c,
                radius=e.radius * k,
                start_angle=(s - c).angle_deg(),
                end_angle=(t - c).angle_deg(),
                ccw=e.ccw != flip,
            )
        case Polyline():
            verts = tuple((m.apply(p), -b if flip else b) for p, b in e.vertices)
            return replace(e, vertices=verts)
    raise TypeError(f"Unbekannter Elementtyp: {type(e).__name__}")


def array(entities: list[Entity], count: int, dx: float, dy: float) -> list[Entity]:
    """Reihe: ``count - 1`` Kopien im Abstand (dx, dy), (dx·2, dy·2) … (neue IDs)."""
    if count < 2:
        raise ValueError("Eine Reihe braucht mindestens 2 Stück.")
    result: list[Entity] = []
    for k in range(1, count):
        m = Affine2.translate(dx * k, dy * k)
        result.extend(replace(transform(e, m), id=new_id()) for e in entities)
    return result


# ---------------------------------------------------------------------------
# Position auf einem Element und Teilstücke
# ---------------------------------------------------------------------------
def _closed(e: Entity) -> bool:
    return isinstance(e, Circle) or (isinstance(e, Polyline) and e.closed) or (
        isinstance(e, Arc) and e.sweep >= 360.0 - EPS
    )


def _closest_on_segment(s: Segment, p: Vec2) -> tuple[float, float]:
    """(Abstand, Länge vom Anfang des Stücks) des nächsten Punkts."""
    total = s.length()
    if s.is_arc:
        c = s.center
        a0 = math.atan2(s.start.y - c.y, s.start.x - c.x)
        ap = math.atan2(p.y - c.y, p.x - c.x)
        sweep = s.sweep_rad
        rel = (ap - a0) % (2 * math.pi) if sweep > 0 else (a0 - ap) % (2 * math.pi)
        if rel <= abs(sweep):
            along = rel * s.radius
        else:  # außerhalb: näheres Ende
            along = 0.0 if p.distance_to(s.start) <= p.distance_to(s.end) else total
        return p.distance_to(s.point_at_length(along)), along
    d = s.end - s.start
    dd = d.dot(d)
    t = 0.0 if dd < EPS * EPS else max(0.0, min(1.0, (p - s.start).dot(d) / dd))
    return p.distance_to(s.start + d * t), t * total


def position(e: Entity, p: Vec2) -> float:
    """Position t (Länge ab Anfang) des Punkts auf ``e``, der ``p`` am nächsten liegt."""
    best = (math.inf, 0.0)
    run = 0.0
    for s in segments_of(e):
        dist, along = _closest_on_segment(s, p)
        if dist < best[0]:
            best = (dist, run + along)
        run += s.length()
    return best[1]


def _cut_segment(s: Segment, a: float, b: float) -> Segment:
    """Teil eines Stücks zwischen den Längen a < b."""
    start, end = s.point_at_length(a), s.point_at_length(b)
    if not s.is_arc:
        return Segment(start, end, 0.0)
    part = s.sweep_rad * (b - a) / s.length()
    return Segment(start, end, math.tan(part / 4.0))


def _piece_segments(e: Entity, t0: float, t1: float) -> list[Segment]:
    """Stücke zwischen den Positionen t0 < t1 (ohne Umlauf)."""
    result: list[Segment] = []
    run = 0.0
    for s in segments_of(e):
        seg_len = s.length()
        a, b = max(t0, run), min(t1, run + seg_len)
        if b - a > EPS:
            result.append(_cut_segment(s, a - run, b - run))
        run += seg_len
    return result


def piece(e: Entity, t0: float, t1: float, new_id: str | None = None) -> Entity:
    """Teil von ``e`` zwischen den Positionen t0 und t1.

    Bei geschlossenen Elementen darf t1 < t0 sein: Dann läuft das Stück über
    den Anfang hinweg. Linie bleibt Linie, Bogen/Kreis wird Bogen, sonst Polylinie.
    """
    total = length(e)
    if t1 < t0:
        if not _closed(e):
            raise ValueError("Ungültiger Bereich auf einem offenen Element.")
        segs = _piece_segments(e, t0, total) + _piece_segments(e, 0.0, t1)
    else:
        segs = _piece_segments(e, t0, t1)
    if not segs:
        raise ValueError("Das Stück hat keine Länge.")
    eid = new_id if new_id is not None else e.id
    if isinstance(e, Line):
        return Line(eid, e.layer, segs[0].start, segs[-1].end)
    if isinstance(e, Arc | Circle):
        c, r = e.center, e.radius
        sweep = sum(math.degrees(s.sweep_rad) for s in segs)
        if abs(sweep) < 360.0 - 1e-6:
            a0 = (segs[0].start - c).angle_deg()
            return Arc(eid, e.layer, c, r, a0, a0 + sweep, sweep > 0)
    return polyline_from_segments(eid, e.layer, segs, closed=False)


# ---------------------------------------------------------------------------
# Trimmen, Teilen, Verlängern (M4.2)
# ---------------------------------------------------------------------------
def _cut_positions(target: Entity, cutter: Entity) -> list[float]:
    pts = intersections(target, cutter)
    if not pts:
        raise ValueError("Die beiden Elemente schneiden sich nicht.")
    return sorted({round(position(target, p), 9) for p in pts})


def trim(target: Entity, cutter: Entity, pick: Vec2) -> list[Entity]:
    """Entfernt das angeklickte Stück von ``target`` zwischen zwei Schnittpunkten mit ``cutter``.

    Das erste übrige Stück behält die ID, weitere bekommen neue IDs.
    """
    total = length(target)
    tp = position(target, pick)
    cuts = _cut_positions(target, cutter)
    if _closed(target):
        if len(cuts) < 2:
            raise ValueError("Ein geschlossenes Element braucht zwei Schnittpunkte zum Trimmen.")
        # Abschnitte zwischen benachbarten Schnitten, der letzte läuft über den Anfang
        for i, a in enumerate(cuts):
            b = cuts[(i + 1) % len(cuts)]
            inside = a <= tp <= b if b > a else (tp >= a or tp <= b)
            if inside:
                return [piece(target, b, a)]
        raise ValueError("Die Klickstelle liegt nicht auf dem Element.")
    bounds = [0.0, *[c for c in cuts if EPS < c < total - EPS], total]
    for a, b in itertools.pairwise(bounds):
        if a - EPS <= tp <= b + EPS:
            keep = [(0.0, a), (b, total)]
            pieces = [(x, y) for x, y in keep if y - x > EPS]
            if not pieces:
                raise ValueError("Nach dem Trimmen bliebe nichts übrig.")
            return [
                piece(target, x, y, target.id if k == 0 else new_id())
                for k, (x, y) in enumerate(pieces)
            ]
    raise ValueError("Die Klickstelle liegt nicht auf dem Element.")


def trim_to_point(target: Entity, at: Vec2, keep: Vec2) -> Entity:
    """Kürzt ``target`` am Punkt ``at``; behalten wird die Seite, auf der ``keep`` liegt."""
    if _closed(target):
        raise ValueError("Geschlossene Elemente lassen sich so nicht kürzen.")
    ta, tk = position(target, at), position(target, keep)
    total = length(target)
    return piece(target, 0.0, ta) if tk <= ta else piece(target, ta, total)


def trim_both(a: Entity, b: Entity, pick_a: Vec2, pick_b: Vec2) -> tuple[Entity, Entity]:
    """Beide trimmen: beide Elemente enden am Schnittpunkt, behalten wird die angeklickte Seite."""
    pts = intersections(a, b)
    if not pts:
        raise ValueError("Die beiden Elemente schneiden sich nicht.")
    x = min(pts, key=lambda p: p.distance_to(pick_a) + p.distance_to(pick_b))
    return trim_to_point(a, x, pick_a), trim_to_point(b, x, pick_b)


def split(e: Entity, at: Vec2) -> list[Entity]:
    """Brechen/Teilen am Punkt ``at``. Geschlossene Elemente werden dort geöffnet."""
    t = position(e, at)
    total = length(e)
    if _closed(e):
        if t < EPS or t > total - EPS:
            segs = segments_of(e)
        else:
            segs = _piece_segments(e, t, total) + _piece_segments(e, 0.0, t)
        return [polyline_from_segments(e.id, e.layer, segs, closed=False)]
    if t < EPS or t > total - EPS:
        raise ValueError("Am Ende eines Elements kann nicht geteilt werden.")
    return [piece(e, 0.0, t), piece(e, t, total, new_id())]


def _hits_on(boundary: Entity, carrier_line: tuple[Vec2, Vec2] | None,
             carrier_circle: tuple[Vec2, float] | None) -> list[Vec2]:
    """Schnittpunkte einer unendlichen Geraden bzw. eines Vollkreises mit ``boundary``."""
    pts: list[Vec2] = []
    for s in segments_of(boundary):
        if carrier_line is not None:
            p1, p2 = carrier_line
            if s.is_arc:
                raw = line_circle(p1, p2, s.center, s.radius)
            else:
                hit = line_line(p1, p2, s.start, s.end)
                raw = [hit] if hit is not None else []
        else:
            assert carrier_circle is not None
            c, r = carrier_circle
            raw = (circle_circle(c, r, s.center, s.radius) if s.is_arc
                   else line_circle(s.start, s.end, c, r))
        pts.extend(p for p in raw if on_segment(p, s))
    return pts


def extend(target: Entity, boundary: Entity, pick: Vec2) -> Entity:
    """Kürzen/Verlängern: das Ende nahe ``pick`` bis an ``boundary`` (Linie oder Bogen)."""
    if isinstance(target, Line):
        move_p2 = pick.distance_to(target.p2) <= pick.distance_to(target.p1)
        fixed, moving = (target.p1, target.p2) if move_p2 else (target.p2, target.p1)
        direction = (moving - fixed).normalized()
        hits = [
            p for p in _hits_on(boundary, (fixed, moving), None)
            if (p - fixed).dot(direction) > EPS
        ]
        if not hits:
            raise ValueError("Die Verlängerung trifft die Grenze nicht.")
        end = min(hits, key=moving.distance_to)
        return replace(target, p2=end) if move_p2 else replace(target, p1=end)
    if isinstance(target, Arc):
        move_end = pick.distance_to(target.end_point) <= pick.distance_to(target.start_point)
        hits = _hits_on(boundary, None, (target.center, target.radius))
        if not hits:
            raise ValueError("Die Verlängerung trifft die Grenze nicht.")
        moving_angle = target.end_angle if move_end else target.start_angle
        outward = 1.0 if (target.ccw == move_end) else -1.0

        def travel(p: Vec2) -> float:
            # Drehwinkel vom bewegten Ende aus: nach außen positiv, nach innen negativ
            delta = normalize_angle(((p - target.center).angle_deg() - moving_angle) * outward)
            return delta if delta <= 180.0 else delta - 360.0

        best = min(hits, key=lambda p: abs(travel(p)))
        angle = (best - target.center).angle_deg()
        result = (replace(target, end_angle=angle) if move_end
                  else replace(target, start_angle=angle))
        if result.sweep < EPS or result.sweep >= 360.0 - EPS:
            raise ValueError("Der Bogen würde verschwinden oder zum Vollkreis.")
        return result
    raise ValueError("Verlängern geht nur mit Linien und Bögen.")


def reverse(e: Entity) -> Entity:
    """Richtung umkehren (wichtig für Gleich-/Gegenlauf beim Fräsen)."""
    match e:
        case Line():
            return replace(e, p1=e.p2, p2=e.p1)
        case Arc():
            return replace(e, start_angle=e.end_angle, end_angle=e.start_angle, ccw=not e.ccw)
        case Circle():
            return e
        case Polyline():
            segs = [s.reversed() for s in reversed(segments_of(e))]
            if e.closed:
                # gleicher Anfangspunkt wie vorher
                segs = segs[-1:] + segs[:-1]
            return polyline_from_segments(e.id, e.layer, segs, e.closed)
    raise TypeError(f"Unbekannter Elementtyp: {type(e).__name__}")


def join(entities: list[Entity], tol: float = 0.01) -> Polyline:
    """Verbinden: aneinanderhängende Elemente zu einer Polylinie (offen oder geschlossen)."""
    if len(entities) < 2:
        raise ValueError("Zum Verbinden mindestens zwei Elemente wählen.")
    result = build_contours(entities, tol)
    chains = result.contours + result.open_chains
    if len(chains) != 1:
        raise ValueError(
            f"Die Elemente hängen nicht zusammen (es entstünden {len(chains)} Teile)."
        )
    chain = chains[0]
    return replace(chain, id=entities[0].id, layer=entities[0].layer)


# ---------------------------------------------------------------------------
# Abrunden und Fase (M4.3)
# ---------------------------------------------------------------------------
def _ends(e: Line | Arc) -> tuple[Vec2, Vec2]:
    return (e.p1, e.p2) if isinstance(e, Line) else (e.start_point, e.end_point)


def _corner(a: Line | Arc, b: Line | Arc) -> Vec2:
    """Ecke P: Schnitt der verlängerten Elemente, der den Enden am nächsten liegt."""
    if isinstance(a, Line) and isinstance(b, Line):
        p = line_line(a.p1, a.p2, b.p1, b.p2)
        cands = [p] if p is not None else []
    elif isinstance(a, Line) and isinstance(b, Arc):
        cands = line_circle(a.p1, a.p2, b.center, b.radius)
    elif isinstance(a, Arc) and isinstance(b, Line):
        cands = line_circle(b.p1, b.p2, a.center, a.radius)
    else:
        assert isinstance(a, Arc) and isinstance(b, Arc)
        cands = circle_circle(a.center, a.radius, b.center, b.radius)
    if not cands:
        raise ValueError("Die beiden Elemente treffen sich nicht (auch nicht verlängert).")
    ends = [*_ends(a), *_ends(b)]
    return min(cands, key=lambda p: min(p.distance_to(q) for q in ends))


def _far_end(e: Line | Arc, corner: Vec2) -> Vec2:
    s, t = _ends(e)
    return s if s.distance_to(corner) >= t.distance_to(corner) else t


def _toward(e: Line | Arc, far: Vec2, corner: Vec2, p: Vec2) -> float:
    """Wie weit liegt p vom fernen Ende aus Richtung Ecke? (Anteil 0..1 bzw. Grad)"""
    if isinstance(e, Line):
        d = corner - far
        return (p - far).dot(d) / d.dot(d)
    s, _ = _ends(e)
    sign = (1.0 if e.ccw else -1.0) * (1.0 if far.almost_equal(s) else -1.0)
    a_far = (far - e.center).angle_deg()

    def ang(q: Vec2) -> float:
        return normalize_angle(((q - e.center).angle_deg() - a_far) * sign)

    full = ang(corner) or 360.0
    return ang(p) / full


def _trimmed(e: Line | Arc, far: Vec2, t: Vec2) -> Line | Arc:
    """Element vom fernen Ende bis zum Punkt t (Richtung bleibt)."""
    s, _ = _ends(e)
    keep_start = far.almost_equal(s)
    if isinstance(e, Line):
        return replace(e, p2=t) if keep_start else replace(e, p1=t)
    angle = (t - e.center).angle_deg()
    return replace(e, end_angle=angle) if keep_start else replace(e, start_angle=angle)


def _check(e: Entity) -> Line | Arc:
    if not isinstance(e, Line | Arc):
        raise ValueError("Abrunden und Fase gehen nur mit Linien und Bögen.")
    return e


def fillet(a: Entity, b: Entity, radius: float) -> tuple[Entity, Arc, Entity]:
    """Abrunden: Bogen mit ``radius`` tangential an a und b; a und b werden angepasst."""
    la, lb = _check(a), _check(b)
    if radius <= EPS:
        raise ValueError("Der Radius muss größer als 0 sein.")
    corner = _corner(la, lb)
    fa, fb = _far_end(la, corner), _far_end(lb, corner)

    def carriers(e: Line | Arc) -> list[tuple[str, tuple[Vec2, Vec2] | tuple[Vec2, float]]]:
        if isinstance(e, Line):
            n = (e.p2 - e.p1).normalized().perp_left() * radius
            return [("l", (e.p1 + n, e.p2 + n)), ("l", (e.p1 - n, e.p2 - n))]
        out: list[tuple[str, tuple[Vec2, Vec2] | tuple[Vec2, float]]] = [
            ("c", (e.center, e.radius + radius))
        ]
        if e.radius - radius > EPS:
            out.append(("c", (e.center, e.radius - radius)))
        return out

    def meet(x: tuple[str, tuple], y: tuple[str, tuple]) -> list[Vec2]:  # type: ignore[type-arg]
        (kx, vx), (ky, vy) = x, y
        if kx == "l" and ky == "l":
            p = line_line(vx[0], vx[1], vy[0], vy[1])
            return [p] if p is not None else []
        if kx == "l":
            return line_circle(vx[0], vx[1], vy[0], vy[1])
        if ky == "l":
            return line_circle(vy[0], vy[1], vx[0], vx[1])
        return circle_circle(vx[0], vx[1], vy[0], vy[1])

    def touch(e: Line | Arc, c: Vec2) -> Vec2:
        if isinstance(e, Line):
            d = e.p2 - e.p1
            return e.p1 + d * ((c - e.p1).dot(d) / d.dot(d))
        return e.center + (c - e.center).normalized() * e.radius

    best: tuple[float, Vec2, Vec2, Vec2] | None = None
    for ca in carriers(la):
        for cb in carriers(lb):
            for c in meet(ca, cb):
                ta, tb = touch(la, c), touch(lb, c)
                ok_a = EPS < _toward(la, fa, corner, ta) <= 1.0 + 1e-6
                ok_b = EPS < _toward(lb, fb, corner, tb) <= 1.0 + 1e-6
                if ok_a and ok_b and (best is None or c.distance_to(corner) < best[0]):
                    best = (c.distance_to(corner), c, ta, tb)
    if best is None:
        raise ValueError("Der Radius ist zu groß für diese Ecke.")
    _, c, ta, tb = best
    ccw = (ta - c).cross(tb - c) > 0
    arc = Arc(new_id(), la.layer, c, radius, (ta - c).angle_deg(), (tb - c).angle_deg(), ccw)
    return _trimmed(la, fa, ta), arc, _trimmed(lb, fb, tb)


def chamfer(a: Entity, b: Entity, d1: float, d2: float) -> tuple[Entity, Line, Entity]:
    """Fase: Linie, die a im Abstand d1 und b im Abstand d2 von der Ecke schneidet."""
    la, lb = _check(a), _check(b)
    if d1 <= EPS or d2 <= EPS:
        raise ValueError("Die Fasenlängen müssen größer als 0 sein.")
    corner = _corner(la, lb)

    def point_from_corner(e: Line | Arc, far: Vec2, dist: float) -> Vec2:
        if isinstance(e, Line):
            if dist >= corner.distance_to(far) - EPS:
                raise ValueError("Die Fase ist länger als das Element.")
            return corner + (far - corner).normalized() * dist
        s, _ = _ends(e)
        sign = (1.0 if e.ccw else -1.0) * (1.0 if far.almost_equal(s) else -1.0)
        p = Vec2.from_polar(
            e.radius,
            (corner - e.center).angle_deg() - sign * math.degrees(dist / e.radius),
            e.center,
        )
        if not EPS < _toward(e, far, corner, p) < 1.0:
            raise ValueError("Die Fase ist länger als das Element.")
        return p

    fa, fb = _far_end(la, corner), _far_end(lb, corner)
    ta, tb = point_from_corner(la, fa, d1), point_from_corner(lb, fb, d2)
    return _trimmed(la, fa, ta), Line(new_id(), la.layer, ta, tb), _trimmed(lb, fb, tb)
