"""M4.4 Offset und M4.5 boolesche Operationen."""

import math

import pytest

from openmill.core import construct as c
from openmill.core.boolean import difference, intersection, union, xor
from openmill.core.entities import Circle, circle_to_polyline, length, segments_of
from openmill.core.offset import offset
from openmill.core.polygon import area, linearize, ring_to_polyline, signed_area
from openmill.core.vec import Vec2


def square(x: float, y: float, size: float = 10):
    return c.rectangle(Vec2(x, y), Vec2(x + size, y + size), "L1")


def test_area_with_arcs() -> None:
    circle = circle_to_polyline(Circle("k", "L1", Vec2(0, 0), 10))
    assert area(circle) == pytest.approx(math.pi * 100)
    assert signed_area(circle) > 0  # GUZ
    rect = c.rectangle(Vec2(0, 0), Vec2(40, 20), "L1", radius=5)
    assert area(rect) == pytest.approx(40 * 20 - (4 - math.pi) * 25)


def test_linearize_and_back_recovers_arcs() -> None:
    rect = c.rectangle(Vec2(0, 0), Vec2(40, 20), "L1", radius=5)
    poly = ring_to_polyline(linearize(rect, 0.002), "L1", 0.01)
    assert poly is not None and len(poly.vertices) == 8
    assert length(poly) == pytest.approx(length(rect), abs=0.01)


def test_offset_square_plus_1() -> None:
    (out,) = offset([c.rectangle(Vec2(0, 0), Vec2(100, 100), "L1")], 1)
    assert length(out) == pytest.approx(400 + 2 * math.pi, abs=0.01)
    # aus Linien und Bögen, nicht aus vielen kleinen Strecken
    assert len(out.vertices) == 8


def test_offset_circle_minus_2() -> None:
    circle = circle_to_polyline(Circle("k", "L1", Vec2(0, 0), 10))
    (out,) = offset([circle], -2)
    arcs = [s for s in segments_of(out) if s.is_arc]
    assert arcs and all(s.radius == pytest.approx(8, abs=0.01) for s in arcs)
    assert length(out) == pytest.approx(2 * math.pi * 8, abs=0.02)


def test_offset_independent_of_direction() -> None:
    from openmill.core.edit import reverse

    rect = c.rectangle(Vec2(0, 0), Vec2(50, 30), "L1")
    (a,) = offset([rect], 2)
    (b,) = offset([reverse(rect)], 2)  # type: ignore[list-item]
    assert area(a) == pytest.approx(area(b), abs=0.01)
    assert area(a) > area(rect)


def test_offset_vanishes() -> None:
    assert offset([square(0, 0, 4)], -3) == []


def test_boolean_two_squares_overlap_5() -> None:
    a, b = [square(0, 0)], [square(5, 0)]
    assert sum(area(p) for p in union(a, b)) == pytest.approx(150)
    assert sum(area(p) for p in intersection(a, b)) == pytest.approx(50)
    assert sum(area(p) for p in difference(a, b)) == pytest.approx(50)
    assert sum(area(p) for p in xor(a, b)) == pytest.approx(100)
    assert all(p.closed for p in union(a, b))


def test_boolean_keeps_arcs() -> None:
    rect = [c.rectangle(Vec2(0, 0), Vec2(40, 30), "L1")]
    circle = [circle_to_polyline(Circle("k", "L1", Vec2(40, 15), 10))]
    (u,) = union(rect, circle)
    arcs = [s for s in segments_of(u) if s.is_arc]
    assert arcs and all(s.radius == pytest.approx(10, abs=0.01) for s in arcs)
    assert area(u) == pytest.approx(40 * 30 + math.pi * 100 / 2, abs=0.05)


def test_boolean_rejects_open() -> None:
    open_poly = c.polyline([Vec2(0, 0), Vec2(1, 0), Vec2(1, 1)], "L1")
    with pytest.raises(ValueError):
        union([open_poly], [square(0, 0)])
