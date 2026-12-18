"""M2.2–M2.5: Konstruktionen der Zeichenbefehle."""

import math

import pytest

from openmill.core import construct as c
from openmill.core.entities import Arc, Line, bbox, is_closed, length, point_at
from openmill.core.vec import Vec2


def close(a: Vec2, b: Vec2, tol: float = 1e-6) -> bool:
    return a.distance_to(b) <= tol


def test_line_length_angle() -> None:
    line = c.line_length_angle(Vec2(10, 10), 50, 90, "L1")
    assert close(line.p2, Vec2(10, 60))
    assert length(line) == pytest.approx(50)


def test_parallel_line_side() -> None:
    src = Line("a", "L1", Vec2(0, 0), Vec2(100, 0))
    above = c.parallel_line(src, 5, Vec2(50, 20), "L1")
    below = c.parallel_line(src, 5, Vec2(50, -1), "L1")
    assert close(above.p1, Vec2(0, 5)) and close(above.p2, Vec2(100, 5))
    assert close(below.p1, Vec2(0, -5))


def test_circle_3_points() -> None:
    circle = c.circle_3p(Vec2(0, 10), Vec2(10, 0), Vec2(0, -10), "L1")
    assert close(circle.center, Vec2(0, 0))
    assert circle.radius == pytest.approx(10)


def test_circle_3_points_on_line_rejected() -> None:
    with pytest.raises(ValueError, match="Geraden"):
        c.circle_3p(Vec2(0, 0), Vec2(1, 1), Vec2(2, 2), "L1")


def test_circle_variants() -> None:
    assert c.circle_center_point(Vec2(1, 1), Vec2(4, 5), "L1").radius == pytest.approx(5)
    d = c.circle_2p(Vec2(0, 0), Vec2(20, 0), "L1")
    assert close(d.center, Vec2(10, 0)) and d.radius == pytest.approx(10)
    up = c.circle_2p_radius(Vec2(-5, 0), Vec2(5, 0), 13, Vec2(0, 50), "L1")
    down = c.circle_2p_radius(Vec2(-5, 0), Vec2(5, 0), 13, Vec2(0, -50), "L1")
    assert close(up.center, Vec2(0, 12)) and close(down.center, Vec2(0, -12))
    with pytest.raises(ValueError, match="zu klein"):
        c.circle_2p_radius(Vec2(-5, 0), Vec2(5, 0), 4, Vec2(0, 1), "L1")
    conc = c.concentric(d, 3, "L1")
    assert close(conc.center, d.center) and conc.radius == 3


def test_arc_3_points_ccw() -> None:
    arc = c.arc_3p(Vec2(10, 0), Vec2(0, 10), Vec2(-10, 0), "L1")
    assert arc.radius == pytest.approx(10)
    assert arc.ccw
    assert close(arc.center, Vec2(0, 0))
    assert arc.sweep == pytest.approx(180)


def test_arc_3_points_cw() -> None:
    arc = c.arc_3p(Vec2(-10, 0), Vec2(0, 10), Vec2(10, 0), "L1")
    assert not arc.ccw
    assert close(point_at(arc, 0.5), Vec2(0, 10))


def test_arc_center_start_sweep() -> None:
    arc = c.arc_center_start_sweep(Vec2(0, 0), Vec2(10, 0), 90, "L1")
    assert arc.ccw and close(arc.end_point, Vec2(0, 10))
    cw = c.arc_center_start_sweep(Vec2(0, 0), Vec2(10, 0), -90, "L1")
    assert not cw.ccw and close(cw.end_point, Vec2(0, -10))
    assert c.sweep_to(Vec2(0, 0), Vec2(10, 0), Vec2(0, 5)) == pytest.approx(90)


def test_arc_tangent_continues_line() -> None:
    line = Line("a", "L1", Vec2(0, 0), Vec2(10, 0))
    start, tangent = c.end_and_tangent(line, Vec2(9, 0))
    arc = c.arc_tangent(start, tangent, Vec2(20, 10), "L1")
    assert close(arc.center, Vec2(10, 10))
    assert arc.ccw and arc.radius == pytest.approx(10)
    # Richtung am Anfang des Bogens = Richtung der Linie
    _, t2 = c.end_and_tangent(arc, arc.start_point)
    assert close(-t2, Vec2(1, 0))


def test_arc_tangent_from_line_start_goes_backwards() -> None:
    line = Line("a", "L1", Vec2(0, 0), Vec2(10, 0))
    start, tangent = c.end_and_tangent(line, Vec2(1, 0))
    assert close(start, Vec2(0, 0)) and close(tangent, Vec2(-1, 0))


def test_rectangle_420x300_r20_perimeter() -> None:
    rect = c.rectangle(Vec2(0, 0), Vec2(420, 300), "L1", radius=20)
    assert is_closed(rect)
    assert length(rect) == pytest.approx(2 * (380 + 260) + 2 * math.pi * 20)
    lo, hi = bbox(rect)
    assert close(lo, Vec2(0, 0)) and close(hi, Vec2(420, 300))


def test_rectangle_center_and_plain() -> None:
    rect = c.rectangle_center(Vec2(0, 0), 100, 50, "L1")
    assert rect.closed and len(rect.vertices) == 4
    assert length(rect) == pytest.approx(300)
    with pytest.raises(ValueError, match="Eckenradius"):
        c.rectangle(Vec2(0, 0), Vec2(10, 10), "L1", radius=6)


def test_rectangle_radius_half_side_has_no_zero_segments() -> None:
    rect = c.rectangle(Vec2(0, 0), Vec2(20, 10), "L1", radius=5)
    assert all(s.length() > 0 for s in rect.segments())
    assert length(rect) == pytest.approx(2 * 10 + 2 * math.pi * 5)


def test_slot() -> None:
    s = c.slot(Vec2(0, 0), Vec2(50, 0), 10, "L1")
    assert s.closed
    assert length(s) == pytest.approx(2 * 50 + math.pi * 10)
    assert c.slot_width_from_point(Vec2(0, 0), Vec2(50, 0), Vec2(20, 5)) == pytest.approx(10)


def test_polygon() -> None:
    hexagon = c.polygon(Vec2(0, 0), Vec2(10, 0), 6, "L1")
    assert hexagon.closed and len(hexagon.vertices) == 6
    assert length(hexagon) == pytest.approx(60)
    with pytest.raises(ValueError):
        c.polygon(Vec2(0, 0), Vec2(10, 0), 2, "L1")


def test_polyline_closes_and_dedups() -> None:
    p = c.polyline([Vec2(0, 0), Vec2(10, 0), Vec2(10, 0), Vec2(10, 10), Vec2(0, 0)], "L1", True)
    assert p.closed and len(p.vertices) == 3


def test_arc_is_arc_type() -> None:
    assert isinstance(c.arc_3p(Vec2(1, 0), Vec2(0, 1), Vec2(-1, 0), "L1"), Arc)
