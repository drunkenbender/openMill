"""Konturfräsen (M7.1, M7.2): innen, außen oder auf der Linie.

Ablauf je Kontur:

1. Bahn der Werkzeugmitte: Kontur um Werkzeugradius + Aufmaß versetzt
   (außen größer, innen kleiner, „auf“ = die Kontur selbst).
2. Umlaufsinn: Gleichlauf heißt bei Rechtslauf der Spindel außen im
   Uhrzeigersinn, innen gegen den Uhrzeigersinn; Gegenlauf umgekehrt.
3. Start in der Mitte der längsten Geraden; dort Anfahren (Bogen, tangential
   oder senkrecht) von der freien Seite.
4. Je Z-Ebene: senkrecht auf Tiefe (außerhalb der Kontur, weil die
   Anfahrbewegung dort beginnt), Anfahren, Umlauf, Abfahren.
5. Haftstellen auf den Ebenen unterhalb der Steg-Oberkante: an den Stegen
   fährt das Werkzeug auf Steghöhe hoch (Steg + Werkzeugdurchmesser lang).
"""

from __future__ import annotations

import math

from openmill.cam.common import (
    check_depth,
    cutting_or_default,
    end_tangent,
    start_path,
    start_tangent,
)
from openmill.cam.operations import Operation
from openmill.cam.stock import Stock
from openmill.cam.toolpath import (
    PathBuilder,
    Toolpath,
    cut_at,
    depth_levels,
    rotate_to,
    total_length,
)
from openmill.cam.tools import CuttingData, Tool
from openmill.core.entities import Polyline, Segment, polyline_from_segments
from openmill.core.offset import offset, offset_open
from openmill.core.polygon import contains, signed_area
from openmill.core.units import EPS
from openmill.core.vec import Vec2

_QUARTER = math.tan(math.radians(90.0) / 4.0)


def profile_paths(op: Operation, contours: list[Polyline], tool: Tool) -> tuple[
    list[tuple[list[Segment], bool]], list[str]
]:
    """Bahnen der Werkzeugmitte als (Stücke, geschlossen) und Hinweise."""
    dist = tool.radius + op.stock_to_leave
    paths: list[tuple[list[Segment], bool]] = []
    warnings: list[str] = []
    for contour in contours:
        side = op.side
        if contour.closed and side in ("left", "right"):
            # links/rechts an geschlossener Kontur: bezogen auf die Zeichenrichtung
            ccw = signed_area(contour) > 0
            side = "inside" if (side == "left") == ccw else "outside"
        if not contour.closed and side in ("left", "right"):
            # Erik (25.12.): offene Linie links oder rechts davon fräsen.
            # Rechtslaufende Spindel: Werkzeug links der Fahrtrichtung = Gleichlauf.
            segs = offset_open(contour.segments(), dist if side == "left" else -dist)
            if not segs:
                warnings.append("Die Linie ist zu kurz für das Werkzeug.")
                continue
            forward = (side == "left") == (op.direction == "climb")
            paths.append((segs if forward else _reverse(segs), False))
            continue
        if side == "on" or not contour.closed:
            if side != "on":
                warnings.append(
                    "Offene Kontur: Sie wird auf der Linie gefräst "
                    "(für eine Seite „links“ oder „rechts“ wählen).")
            rings = [contour]
        else:
            rings = offset([contour], dist if side == "outside" else -dist)
            if not rings:
                warnings.append(
                    f"Eine Kontur ist zu klein für das Werkzeug Ø{tool.diameter:g} und fällt weg."
                )
        for ring in rings:
            segs = ring.segments()
            if not ring.closed:
                paths.append((segs if op.direction == "climb" else _reverse(segs), False))
                continue
            ccw = signed_area(ring) > 0
            if side == "on":
                want_ccw = ccw if op.direction == "climb" else not ccw
            else:
                want_ccw = (side == "inside") == (op.direction == "climb")
            if want_ccw != ccw:
                segs = _reverse(segs)
            paths.append((_start_on_longest_line(segs), True))
    return paths, warnings


def _reverse(segs: list[Segment]) -> list[Segment]:
    return [s.reversed() for s in reversed(segs)]


def _start_on_longest_line(segs: list[Segment]) -> list[Segment]:
    lines = [(s.length(), k) for k, s in enumerate(segs) if not s.is_arc]
    if not lines:
        return segs
    length, k = max(lines)
    at = sum(s.length() for s in segs[:k]) + length / 2
    return rotate_to(segs, at)


def _lead_segments(
    op: Operation, segs: list[Segment], free: Vec2
) -> tuple[Segment | None, Segment | None]:
    """Anfahr- und Abfahrstück an Anfang/Ende der geschlossenen Bahn."""
    lead = op.lead_in
    size = lead.radius
    if lead.type == "none" or size <= EPS:
        return None, None
    p, e = segs[0].start, segs[-1].end
    t_in, t_out = start_tangent(segs[0]), end_tangent(segs[-1])
    if lead.type == "perpendicular":
        return Segment(p + free * size, p), Segment(e, e + free * size)
    if lead.type == "tangent":
        return Segment(p - t_in * size, p), Segment(e, e + t_out * size)
    # Viertelkreis, tangential an die Bahn, Mittelpunkt auf der freien Seite
    c_in = p + free * size
    s = c_in - t_in * size
    bulge_in = _QUARTER if (s - c_in).cross(p - c_in) > 0 else -_QUARTER
    c_out = e + free * size
    o = c_out + t_out * size
    bulge_out = _QUARTER if (e - c_out).cross(o - c_out) > 0 else -_QUARTER
    return Segment(s, p, bulge_in), Segment(e, o, bulge_out)


def compute_profile(
    op: Operation,
    contours: list[Polyline],
    tool: Tool,
    stock: Stock,
    cutting: CuttingData | None = None,
) -> Toolpath:
    """Fräsbahn für eine Konturbearbeitung."""
    c = cutting_or_default(tool, cutting)
    stepdown, warnings = check_depth(op, tool, stock)
    paths, more = profile_paths(op, contours, tool)
    warnings += more
    top = stock.top_z
    levels = depth_levels(top, op.depth, stepdown)
    clear_z = top + op.clearance
    tab_top = op.depth + op.tabs.height

    b = PathBuilder()
    start_path(b, op, tool, c)
    for segs, closed in paths:
        if total_length(segs) < EPS:
            continue
        lead_in = lead_out = None
        if closed:
            ring = polyline_from_segments("bahn", "", segs, closed=True)
            p, t = segs[0].start, start_tangent(segs[0])
            normal = t.perp_left()
            inside = contains(ring, p + normal * 0.05)
            want_inside = op.side == "inside"
            free = normal if inside == want_inside else -normal
            lead_in, lead_out = _lead_segments(op, segs, free)
            if lead_in is not None and want_inside and not (
                contains(ring, lead_in.start) and lead_out is not None
                and contains(ring, lead_out.end)
            ):
                warnings.append(
                    "Anfahrbewegung passt nicht in die Kontur; es wird direkt angefahren."
                )
                lead_in = lead_out = None
        # Erik (Video 5, 25.12.): Das Anfahren läuft in der Luft (Sicherheitsebene);
        # eingetaucht wird erst am ersten Punkt der Kontur, wo Material abgetragen
        # wird. Ebenso wird am Konturende erst hochgefahren, dann abgefahren.
        start = lead_in.start if lead_in else segs[0].start
        b.rapid(start.x, start.y, op.safe_z)
        b.rapid_z(clear_z)
        prev = top
        for z in levels:
            if lead_in:
                b.segment(lead_in, clear_z, c.feed_xy)
            if b.z > prev + 1.0:  # über bereits gefrästem Bereich: im Eilgang bis knapp darüber
                b.rapid_z(min(b.z, prev + 1.0))
            b.feed_z(z, c.feed_z)
            use_tabs = closed and op.tabs.count > 0 and z < tab_top - EPS
            if use_tabs:
                _cut_with_tabs(b, segs, z, tab_top, op, tool, c)
            else:
                for s in segs:
                    b.segment(s, z, c.feed_xy)
            if lead_out:
                b.rapid_z(clear_z)
                b.segment(lead_out, clear_z, c.feed_xy)
            prev = z
            if z != levels[-1]:
                # Geschlossene Kontur ohne An-/Abfahren: Ende = Anfang, also durch die
                # eigene Nut. Offene Kontur oder Bögen zum An-/Abfahren: über dem
                # Rohteil zurück, sonst ginge der Eilgang durch Material.
                back_z = prev + 1.0 if closed and not (lead_in or lead_out) else clear_z
                b.rapid_z(back_z)
                b.rapid(start.x, start.y, back_z)
        b.rapid_z(op.safe_z)
    return Toolpath(op.id, tool.id, b.moves, warnings)


def tab_ranges(total: float, op: Operation, tool: Tool) -> list[tuple[float, float]]:
    """Längenbereiche der Haftstellen entlang der Bahn (gleichmäßig verteilt)."""
    n = op.tabs.count
    if n <= 0 or total <= EPS:
        return []
    half = (op.tabs.width + tool.diameter) / 2.0
    if 2 * half * n >= total:
        return []
    return [((k + 0.5) * total / n - half, (k + 0.5) * total / n + half) for k in range(n)]


def _cut_with_tabs(
    b: PathBuilder, segs: list[Segment], z: float, tab_top: float, op: Operation,
    tool: Tool, c: CuttingData,
) -> None:
    ranges = tab_ranges(total_length(segs), op, tool)
    bounds = [x for r in ranges for x in r]
    pos = 0.0
    for s in cut_at(segs, bounds):
        mid = pos + s.length() / 2
        on_tab = any(a <= mid <= e for a, e in ranges)
        target = tab_top if on_tab else z
        if b.z < target - EPS:
            b.feed_z(target, c.feed_xy)  # hoch auf den Steg
        elif b.z > target + EPS:
            b.feed_z(target, c.feed_z)  # nach dem Steg wieder runter
        b.segment(s, target, c.feed_xy)
        pos += s.length()
    if b.z > z + EPS:
        b.feed_z(z, c.feed_z)
