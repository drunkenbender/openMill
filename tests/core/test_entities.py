"""M1.1: Elemente, Länge, Rechteck, Punkt auf Element."""

import math

import pytest

from openmill.core.entities import (
    Arc,
    Circle,
    Line,
    Polyline,
    Segment,
    bbox,
    distance_to,
    end_point,
    length,
    point_at,
    start_point,
)
from openmill.core.vec import Vec2


def v(x: float, y: float) -> Vec2:
    return Vec2(x, y)


def test_line_length_3_4_5() -> None:
    assert length(Line("a", "L1", v(0, 0), v(3, 4))) == pytest.approx(5.0)


def test_half_circle_arc_length() -> None:
    arc = Arc("a", "L1", v(0, 0), 10.0, 0.0, 180.0, ccw=True)
    assert length(arc) == pytest.approx(31.4159, abs=1e-4)


def test_bulge_one_is_half_circle() -> None:
    poly = Polyline("p", "L1", ((v(10, 0), 1.0), (v(-10, 0), 0.0)), closed=False)
    seg = poly.segments()[0]
    assert seg.radius == pytest.approx(10.0)
    assert seg.center.almost_equal(v(0, 0))
    assert length(poly) == pytest.approx(31.4159, abs=1e-4)
    # positiver bulge = gegen den Uhrzeigersinn: von (10,0) nach (-10,0) über (0,10)
    assert point_at(poly, 0.5).almost_equal(v(0, 10))


def test_negative_bulge_runs_clockwise() -> None:
    seg = Segment(v(10, 0), v(-10, 0), -1.0)
    assert seg.point_at_length(seg.length() / 2).almost_equal(v(0, -10))


def test_arc_clockwise_sweep() -> None:
    arc = Arc("a", "L1", v(0, 0), 5.0, 90.0, 0.0, ccw=False)
    assert arc.sweep == pytest.approx(90.0)
    assert length(arc) == pytest.approx(5.0 * math.pi / 2)
    assert point_at(arc, 0.5).almost_equal(Vec2.from_polar(5.0, 45.0))


def test_arc_bbox_includes_quadrant_points() -> None:
    arc = Arc("a", "L1", v(0, 0), 10.0, 45.0, 135.0)
    lo, hi = bbox(arc)
    assert hi.y == pytest.approx(10.0)
    assert lo.y == pytest.approx(10.0 * math.sin(math.radians(45)))
    assert lo.x == pytest.approx(-hi.x)


def test_circle_properties() -> None:
    c = Circle("c", "L1", v(5, 5), 2.0)
    assert length(c) == pytest.approx(4 * math.pi)
    assert bbox(c) == (v(3, 3), v(7, 7))
    assert point_at(c, 0.25).almost_equal(v(5, 7))
    assert start_point(c) == end_point(c)


def test_polyline_with_arc_bbox_and_length() -> None:
    # Spezifikations-Beispiel: Quadrat 40 mit einem 90°-Bogen (bulge tan(22,5°))
    b = math.tan(math.radians(22.5))
    poly = Polyline("p", "L1", ((v(0, 0), 0.0), (v(40, 0), b), (v(40, 40), 0.0)), closed=True)
    seg = poly.segments()[1]
    assert seg.radius == pytest.approx(20 * math.sqrt(2))
    expected = 40 + seg.radius * math.pi / 2 + 40 * math.sqrt(2)
    assert length(poly) == pytest.approx(expected)
    lo, hi = bbox(poly)
    assert lo.almost_equal(v(0, 0))
    assert hi.x > 40


def test_point_at_line_and_range() -> None:
    line = Line("l", "L1", v(0, 0), v(10, 0))
    assert point_at(line, 0.3).almost_equal(v(3, 0))
    with pytest.raises(ValueError):
        point_at(line, 1.5)


def test_distance_to_arc_and_line() -> None:
    arc = Arc("a", "L1", v(0, 0), 10.0, 0.0, 90.0)
    assert distance_to(arc, v(0, 12)) == pytest.approx(2.0)
    assert distance_to(arc, v(0, -10)) == pytest.approx(v(0, -10).distance_to(v(10, 0)))
    line = Line("l", "L1", v(0, 0), v(10, 0))
    assert distance_to(line, v(5, 3)) == pytest.approx(3.0)


def test_entities_are_immutable() -> None:
    line = Line("l", "L1", v(0, 0), v(1, 0))
    with pytest.raises(AttributeError):
        line.p1 = v(2, 2)  # type: ignore[misc]


def test_zero_radius_rejected() -> None:
    with pytest.raises(ValueError):
        Circle("c", "L1", v(0, 0), 0.0)
