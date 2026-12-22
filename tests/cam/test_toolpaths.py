"""M7: Kontur, Tasche, Anfahren, Haftstellen, Helix, Reihenfolge."""

import itertools
import math
from dataclasses import replace

import numpy as np
import pytest

from openmill.cam.compute import compute_operation, signature
from openmill.cam.operations import Entry, Lead, Operation, Tabs, op_from_dict, op_to_dict
from openmill.cam.order import order_operations
from openmill.cam.pocket import compute_pocket
from openmill.cam.profile import compute_profile, profile_paths
from openmill.cam.stock import Stock
from openmill.cam.toolpath import ArcXY, Linear, Rapid, Toolpath, depth_levels, total_length
from openmill.cam.tools import Tool
from openmill.core.construct import rectangle
from openmill.core.document import Document
from openmill.core.entities import Line, Polyline, Segment, polyline_from_segments
from openmill.core.polygon import signed_area
from openmill.core.vec import Vec2

T6 = Tool(id="T02", number=2, diameter=6.0, flute_length=30.0, max_stepdown=20.0)
STOCK = Stock(size=(420, 300, 35))


def square(x0: float, y0: float, size: float) -> Polyline:
    return rectangle(Vec2(x0, y0), Vec2(x0 + size, y0 + size), "L1")


def profile(**kw: object) -> Operation:
    base = Operation("op", "Kontur", type="profile", geometry=("e",), depth=-12, stepdown=4)
    return replace(base, **kw)  # type: ignore[arg-type]


def pocket(**kw: object) -> Operation:
    base = Operation("op", "Tasche", type="pocket", geometry=("e",), depth=-6, stepdown=6)
    return replace(base, **kw)  # type: ignore[arg-type]


def cut_points(tp: Toolpath, z: float, step: float = 0.2) -> np.ndarray:
    """Punkte der Werkzeugmitte auf Höhe z (Bögen fein zerlegt)."""
    pts: list[tuple[float, float]] = []
    pos: tuple[float, float, float] | None = None
    for m in tp.motions():
        if pos is not None and not isinstance(m, Rapid) and abs(m.z - z) < 1e-6 \
                and abs(pos[2] - z) < 1e-6:
            a, b = Vec2(pos[0], pos[1]), Vec2(m.x, m.y)
            if isinstance(m, ArcXY):
                c = Vec2(pos[0] + m.i, pos[1] + m.j)
                a0 = math.atan2(a.y - c.y, a.x - c.x)
                a1 = math.atan2(b.y - c.y, b.x - c.x)
                sweep = a1 - a0
                if m.cw and sweep > 0:
                    sweep -= 2 * math.pi
                if not m.cw and sweep < 0:
                    sweep += 2 * math.pi
                r = a.distance_to(c)
                n = max(2, int(abs(sweep) * r / step))
                pts += [(c.x + r * math.cos(a0 + sweep * k / n),
                         c.y + r * math.sin(a0 + sweep * k / n)) for k in range(n + 1)]
            else:
                n = max(2, int(a.distance_to(b) / step))
                pts += [(a.x + (b.x - a.x) * k / n, a.y + (b.y - a.y) * k / n)
                        for k in range(n + 1)]
        pos = (m.x, m.y, m.z)
    return np.array(pts)


# --- Kontur -------------------------------------------------------------------
def test_outside_square_path_is_106_with_r3_corners() -> None:
    paths, warnings = profile_paths(profile(side="outside"), [square(0, -100, 100)], T6)
    assert warnings == [] and len(paths) == 1
    segs, closed = paths[0]
    assert closed
    pts = cut_points_from_segments(segs)
    assert pts[:, 0].min() == pytest.approx(-3, abs=0.01)
    assert pts[:, 0].max() == pytest.approx(103, abs=0.01)
    assert pts[:, 1].min() == pytest.approx(-103, abs=0.01)
    assert pts[:, 1].max() == pytest.approx(3, abs=0.01)
    assert total_length(segs) == pytest.approx(400 + 2 * math.pi * 3, abs=0.02)
    radii = [s.radius for s in segs if s.is_arc]
    assert len(radii) == 4 and all(r == pytest.approx(3, abs=0.01) for r in radii)


def cut_points_from_segments(segs: list[Segment]) -> np.ndarray:
    pts = []
    for s in segs:
        n = 20
        pts += [(p.x, p.y) for p in (s.point_at_length(s.length() * k / n) for k in range(n + 1))]
    return np.array(pts)


def test_three_depth_levels() -> None:
    assert depth_levels(0, -12, 4) == [-4, -8, -12]
    assert depth_levels(0, -10, 4) == pytest.approx([-10 / 3, -20 / 3, -10])
    tp = compute_profile(profile(side="outside"), [square(0, -100, 100)], T6, STOCK)
    cut_z = sorted({m.z for m in tp.motions() if isinstance(m, (Linear, ArcXY)) and m.z < 0})
    assert cut_z == [-12, -8, -4]
    assert tp.warnings == []


@pytest.mark.parametrize(
    ("side", "direction", "ccw"),
    [("outside", "climb", False), ("outside", "conventional", True),
     ("inside", "climb", True), ("inside", "conventional", False)],
)
def test_climb_and_conventional(side: str, direction: str, ccw: bool) -> None:
    paths, _ = profile_paths(profile(side=side, direction=direction), [square(0, 0, 50)], T6)
    segs = paths[0][0]
    ring = polyline_from_segments("r", "L1", segs, closed=True)
    assert (signed_area(ring) > 0) == ccw


def test_inside_path_is_94() -> None:
    paths, _ = profile_paths(profile(side="inside"), [square(0, -100, 100)], T6)
    pts = cut_points_from_segments(paths[0][0])
    assert pts[:, 0].min() == pytest.approx(3, abs=0.01)
    assert pts[:, 0].max() == pytest.approx(97, abs=0.01)


def test_stock_to_leave() -> None:
    paths, _ = profile_paths(profile(side="outside", stock_to_leave=0.5), [square(0, 0, 100)], T6)
    pts = cut_points_from_segments(paths[0][0])
    assert pts[:, 0].min() == pytest.approx(-3.5, abs=0.01)


@pytest.mark.parametrize("kind", ["arc", "tangent", "perpendicular"])
def test_lead_in_starts_on_free_side(kind: str) -> None:
    sq = square(0, 0, 100)
    out = compute_profile(profile(side="outside", lead_in=Lead(kind, 4)), [sq], T6, STOCK)
    first = next(m for m in out.moves if isinstance(m, Rapid))
    p = Vec2(first.x, first.y)
    assert not (0 < p.x < 100 and 0 < p.y < 100)  # außerhalb des Teils
    inner = compute_profile(profile(side="inside", lead_in=Lead(kind, 4)), [sq], T6, STOCK)
    first = next(m for m in inner.moves if isinstance(m, Rapid))
    assert 3 - 1e-6 <= first.x <= 97 + 1e-6 and 3 - 1e-6 <= first.y <= 97 + 1e-6  # in der Bahn
    assert inner.warnings == []


def test_tabs_only_on_lowest_levels() -> None:
    op = profile(side="outside", tabs=Tabs(count=4, width=6, height=3))
    tp = compute_profile(op, [square(0, 0, 100)], T6, STOCK)
    tab_moves = [m for m in tp.motions() if isinstance(m, (Linear, ArcXY)) and m.z == -9]
    assert tab_moves
    ups = [k for k, m in enumerate(tp.motions())
           if isinstance(m, Linear) and m.z == -9 and k > 0
           and tp.motions()[k - 1].z == -12]
    assert len(ups) == 4
    # die Stege sind (Breite + Werkzeug) lang
    pts = cut_points(tp, -9)
    assert len(pts) > 0


# --- Tasche -------------------------------------------------------------------
def test_helix_drops_per_turn() -> None:
    op = pocket(entry=Entry("helix", 3, 3))
    tp = compute_pocket(op, [square(0, 0, 50)], T6, STOCK)
    arcs = [m for m in tp.motions() if isinstance(m, ArcXY)]
    helix = [m for m in arcs if m.z > -6]
    assert helix
    drop_half = math.pi * 3 * math.tan(math.radians(3))
    assert helix[0].z == pytest.approx(-drop_half)
    assert helix[1].z - helix[2].z == pytest.approx(drop_half)  # 2 Halbkreise = 2π·3·tan 3°
    assert all(math.hypot(m.i, m.j) == pytest.approx(3) for m in helix)


@pytest.mark.parametrize("entry", ["helix", "ramp"])
def test_no_vertical_plunge_into_material(entry: str) -> None:
    op = pocket(entry=Entry(entry, 3, 3), depth=-9, stepdown=3)
    tp = compute_pocket(op, [square(0, 0, 50)], T6, STOCK)
    floor = 0.0  # tiefste bisher gefräste Ebene
    prev = None
    for m in tp.motions():
        if prev is not None and isinstance(m, Linear) and m.x == prev.x and m.y == prev.y \
                and m.z < prev.z:
            assert m.z >= floor - 1e-9, f"senkrecht eingetaucht bis {m.z}"
        if not isinstance(m, Rapid):
            floor = min(floor, m.z)
        prev = m
    assert tp.warnings == []


def test_pocket_with_island_is_fully_cleared() -> None:
    outer, island = square(0, 0, 50), square(20, 20, 10)
    tp = compute_pocket(pocket(), [outer, island], T6, STOCK)
    pts = cut_points(tp, -6)
    r = T6.radius
    grid = [(x, y) for x in np.arange(0.5, 50, 1.0) for y in np.arange(0.5, 50, 1.0)]
    for x, y in grid:
        in_island = 20 <= x <= 30 and 20 <= y <= 30
        d = float(np.hypot(pts[:, 0] - x, pts[:, 1] - y).min())
        corner = min(math.hypot(x - cx, y - cy) for cx in (0, 50) for cy in (0, 50))
        if in_island:
            assert d >= r - 0.02, f"Insel angefräst bei {x}, {y}"
        elif corner > r * 1.5:  # Innenecken des Werkzeugs ausgenommen
            assert d <= r + 0.02, f"Material bleibt stehen bei {x}, {y}"
    assert tp.warnings == []


def test_narrow_neck_reports_rest_material() -> None:
    a, b = square(0, 0, 30), square(34, 0, 30)
    neck = rectangle(Vec2(29, 13), Vec2(35, 17), "L1")  # 4 mm breit
    from openmill.core.boolean import union

    shape = union([a, neck], [b])
    tp = compute_pocket(pocket(), shape, T6, STOCK)
    assert any("Restmaterial" in w for w in tp.warnings)


def test_pocket_too_small() -> None:
    tp = compute_pocket(pocket(), [square(0, 0, 5)], T6, STOCK)
    assert any("zu klein" in w for w in tp.warnings)


def test_depth_warnings() -> None:
    tool = replace(T6, flute_length=10, max_stepdown=3)
    tp = compute_profile(profile(depth=-12, stepdown=6), [square(0, 0, 50)], tool, STOCK)
    assert any("Schneidenlänge" in w for w in tp.warnings)
    assert any("begrenzt" in w for w in tp.warnings)


# --- Reihenfolge, Daten, Berechnung -------------------------------------------
def test_order_by_tool() -> None:
    ops = [Operation("a", "a", tool="T01"), Operation("b", "b", tool="T02"),
           Operation("c", "c", tool="T01")]
    assert [o.id for o in order_operations(ops)] == ["a", "c", "b"]
    mixed = [profile(id="out", side="outside"), pocket(id="p"), profile(id="in", side="inside")]
    assert [o.id for o in order_operations(mixed)] == ["p", "in", "out"]


def test_operation_dict_round_trip() -> None:
    for op in (profile(tabs=Tabs(3, 5, 2), lead_in=Lead("tangent", 3)),
               pocket(entry=Entry("ramp", 2, 5), stepover_pct=55)):
        assert op_from_dict(op_to_dict(op)) == op
    spec = op_from_dict({"id": "op2", "type": "profile", "tool": "T02", "geometry": ["e4"],
                         "side": "inside", "depth": -12.0, "tabs": []})
    assert spec.tabs.count == 0 and spec.side == "inside"


def test_compute_operation_and_signature() -> None:
    doc = Document()
    for k, (p, q) in enumerate([((0, 0), (50, 0)), ((50, 0), (50, 50)), ((50, 50), (0, 50)),
                                ((0, 50), (0, 0))]):
        doc.add(Line(f"l{k}", "L1", Vec2(*p), Vec2(*q)))
    op = pocket(geometry=("l0", "l1", "l2", "l3"))
    tp = compute_operation(op, doc, T6, STOCK)
    assert tp.motions() and tp.signature == signature(op, doc, T6, STOCK)
    doc.replace(["l0"], [Line("l0", "L1", Vec2(0, 0), Vec2(50, 1))])
    assert signature(op, doc, T6, STOCK) != tp.signature
    gone = compute_operation(replace(op, geometry=("x",)), doc, T6, STOCK)
    assert gone.motions() == [] and gone.warnings


def test_circle_pocket_links_are_straight() -> None:
    """Erik (Video 22.12.): Kreistasche hatte eine Zickzack-Verbindungslinie."""
    from openmill.core.entities import Circle

    doc = Document()
    doc.add(Circle("e", doc.layers[0].id, Vec2(100, 100), 40))
    t10 = Tool(id="T01", number=1, diameter=10.0, flute_length=30.0, max_stepdown=20.0)
    tp = compute_operation(pocket(), doc, t10, STOCK)
    moves = tp.motions()
    ends = [(b.x, b.y) for a, b in itertools.pairwise(moves)
            if isinstance(b, Linear) and b.z == -6 and math.hypot(b.x - a.x, b.y - a.y) > 2]
    # alle Verbindungen liegen auf einem Strahl vom Mittelpunkt
    angles = {round(math.degrees(math.atan2(y - 100, x - 100))) for x, y in ends}
    assert len(angles) <= 2, angles
    first = next(m for m in tp.motions() if isinstance(m, ArcXY))
    assert math.hypot(first.x - 100, first.y - 100) < 3.5  # Helix in der Mitte
