"""M3.1: Fang-Logik."""

import pytest

from openmill.core.entities import Arc, Circle, Line, Polyline
from openmill.core.intersect import intersections
from openmill.core.snap import AUTO_MODES, Restrict, SnapMode, snap
from openmill.core.vec import Vec2

M = SnapMode
SCALE = 1.0  # 1 px = 1 mm: Fangradius 10 px = 10 mm


def do(cursor: Vec2, entities: list, modes: SnapMode, base: Vec2 | None = None, **kw):
    restrict = kw.pop("restrict", Restrict.NONE)
    return snap(cursor, entities, modes, 10, SCALE, restrict, base, **kw)


LINE = Line("l", "L1", Vec2(0, 0), Vec2(90, 0))


def test_end_point() -> None:
    r = do(Vec2(87, 3), [LINE], M.END)
    assert r.point == Vec2(90, 0) and r.kind == M.END and r.entity_id == "l"


def test_middle_point() -> None:
    r = do(Vec2(44, 2), [LINE], M.MIDDLE)
    assert r.point.almost_equal(Vec2(45, 0)) and r.kind == M.MIDDLE


def test_thirds_of_line_0_90() -> None:
    a = do(Vec2(28, 1), [LINE], M.MIDDLE, middle_divisions=3)
    b = do(Vec2(62, -1), [LINE], M.MIDDLE, middle_divisions=3)
    assert a.point.almost_equal(Vec2(30, 0)) and b.point.almost_equal(Vec2(60, 0))


def test_center_from_curve_or_center() -> None:
    circle = Circle("k", "L1", Vec2(100, 100), 30)
    on_curve = do(Vec2(130, 102), [circle], M.CENTER)
    assert on_curve.point == Vec2(100, 100) and on_curve.kind == M.CENTER
    near_center = do(Vec2(103, 99), [circle], M.CENTER)
    assert near_center.point == Vec2(100, 100)


def test_intersection() -> None:
    other = Line("m", "L1", Vec2(40, -20), Vec2(40, 20))
    r = do(Vec2(42, 3), [LINE, other], M.INTERSECTION)
    assert r.point.almost_equal(Vec2(40, 0)) and r.kind == M.INTERSECTION


def test_intersection_line_circle() -> None:
    circle = Circle("k", "L1", Vec2(0, 0), 10)
    pts = intersections(LINE, circle)
    assert len(pts) == 1 and pts[0].almost_equal(Vec2(10, 0))
    arc = Arc("b", "L1", Vec2(0, 0), 10, 90, 180)
    assert intersections(LINE, arc) == []  # Bogen erreicht die Linie nur bei (-10, 0)


def test_nearest_wins() -> None:
    other = Line("m", "L1", Vec2(5, 5), Vec2(5, 50))
    r = do(Vec2(4, 4), [LINE, other], M.END)
    assert r.point == Vec2(5, 5)


def test_points_beat_on_entity() -> None:
    r = do(Vec2(88, 1), [LINE], M.END | M.ON_ENTITY)
    assert r.kind == M.END
    r2 = do(Vec2(30, 1), [LINE], M.END | M.ON_ENTITY)  # Erik 24.12.: Berühren genügt
    assert r2.kind == M.END and r2.point.almost_equal(Vec2(0, 0))
    r3 = do(Vec2(50, 1), [LINE], M.ON_ENTITY)
    assert r3.kind == M.ON_ENTITY and r3.point.almost_equal(Vec2(50, 0))


def test_outside_radius_is_free() -> None:
    r = do(Vec2(50, 30), [LINE], AUTO_MODES)
    assert r.kind is None and r.point == Vec2(50, 30)


def test_radius_in_pixels_depends_on_zoom() -> None:
    # 15 mm daneben: bei 1 px/mm außerhalb (10 px), bei 0,5 px/mm innerhalb (20 mm)
    far = Vec2(90, 15)
    assert snap(far, [LINE], M.END, 10, 1.0, Restrict.NONE, None).kind is None
    assert snap(far, [LINE], M.END, 10, 0.5, Restrict.NONE, None).kind == M.END


def test_grid_and_ortho() -> None:
    r = do(Vec2(23, 18), [], M.GRID, grid=10)
    assert r.point == Vec2(20, 20) and r.kind == M.GRID
    o = do(Vec2(50, 7), [], M.FREE, base=Vec2(0, 0), restrict=Restrict.ORTHO)
    assert o.point == Vec2(50, 0)
    v = do(Vec2(3, 40), [], M.FREE, base=Vec2(0, 0), restrict=Restrict.ORTHO)
    assert v.point == Vec2(0, 40)


def test_perpendicular() -> None:
    r = do(Vec2(31, 4), [LINE], M.PERPENDICULAR, base=Vec2(30, 50))
    assert r.point.almost_equal(Vec2(30, 0)) and r.kind == M.PERPENDICULAR


def test_tangent() -> None:
    circle = Circle("k", "L1", Vec2(0, 0), 10)
    # Von (20, 0) aus berührt die Tangente den Kreis bei 60°
    expected = Vec2.from_polar(10, 60)
    r = do(expected + Vec2(1, 1), [circle], M.TANGENT, base=Vec2(20, 0))
    assert r.point.almost_equal(expected) and r.kind == M.TANGENT


def test_parallel() -> None:
    slanted = Line("s", "L1", Vec2(0, 0), Vec2(100, 100))
    base = Vec2(0, -50)
    r = do(Vec2(30.5, -20), [slanted], M.PARALLEL, base=base)
    assert r.kind == M.PARALLEL
    d = r.point - base
    assert d.x == pytest.approx(d.y, abs=1e-9)


def test_distance_along() -> None:
    r = do(Vec2(14, 1), [LINE], M.DISTANCE, distance=15)
    assert r.point.almost_equal(Vec2(15, 0)) and r.kind == M.DISTANCE
    r2 = do(Vec2(74, 1), [LINE], M.DISTANCE, distance=15)
    assert r2.point.almost_equal(Vec2(75, 0))


def test_circle_end_is_only_top() -> None:
    """Erik (24.12.): ein Vollkreis hat nur einen Start-/Endpunkt, ganz oben;
    er greift, sobald der Zeiger den Kreis irgendwo berührt."""
    circle = Circle("k", "L1", Vec2(0, 0), 20)
    top = do(Vec2(2, 18), [circle], M.END)
    assert top.point.almost_equal(Vec2(0, 20)) and top.kind == M.END
    right = do(Vec2(19, 2), [circle], M.END)
    assert right.point.almost_equal(Vec2(0, 20))
    off = do(Vec2(5, 5), [circle], M.END)  # Kreis nicht berührt
    assert off.kind is None
    bottom = do(Vec2(1, -19), [circle], M.MIDDLE)  # Hälfte des Umfangs ab oben
    assert bottom.point.almost_equal(Vec2(0, -20)) and bottom.kind == M.MIDDLE


def test_touch_anywhere_snaps_nearest_end_along_vector() -> None:
    """Erik (24.12.): Zeiger berührt den Vektor irgendwo → Endpunkt, der entlang
    des Vektors am nächsten liegt; Mitte und Zentrum ebenso."""
    assert do(Vec2(40, 1), [LINE], M.END).point.almost_equal(Vec2(0, 0))
    assert do(Vec2(50, -1), [LINE], M.END).point.almost_equal(Vec2(90, 0))
    assert do(Vec2(10, 1), [LINE], M.MIDDLE).point.almost_equal(Vec2(45, 0))
    auto = M.END | M.MIDDLE
    assert do(Vec2(15, 1), [LINE], auto).point.almost_equal(Vec2(0, 0))
    assert do(Vec2(30, 1), [LINE], auto).point.almost_equal(Vec2(45, 0))
    poly = Polyline("p", "L1", ((Vec2(0, 0), 0.0), (Vec2(100, 0), 0.0),
                                (Vec2(100, 60), 0.0)), False)
    assert do(Vec2(99, 40), [poly], M.END).point.almost_equal(Vec2(100, 60))
    arc = Arc("a", "L1", Vec2(0, 0), 50, 0, 90)
    near_start = Vec2.from_polar(50.5, 20)
    assert do(near_start, [arc], M.END).point.almost_equal(Vec2(50, 0))
    assert do(near_start, [arc], M.CENTER).point.almost_equal(Vec2(0, 0))
    assert do(Vec2(20, 20), [arc], M.END).kind is None
