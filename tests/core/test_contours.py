"""M1.4: Lose Elemente zu geschlossenen Konturen verketten."""

import math

import pytest

from openmill.core.contours import build_contours
from openmill.core.entities import Arc, Circle, Line, Polyline, length, to_contours
from openmill.core.vec import Vec2


def v(x: float, y: float) -> Vec2:
    return Vec2(x, y)


def test_four_loose_lines_make_one_square() -> None:
    # absichtlich durcheinander und teils verkehrt herum
    lines = [
        Line("a", "L1", v(0, 0), v(10, 0)),
        Line("c", "L1", v(0, 10), v(10, 10)),  # verkehrt herum
        Line("b", "L1", v(10, 0), v(10, 10)),
        Line("d", "L1", v(0, 0), v(0, 10)),  # verkehrt herum
    ]
    contours = to_contours(lines)
    assert len(contours) == 1
    c = contours[0]
    assert c.closed
    assert len(c.vertices) == 4
    assert length(c) == pytest.approx(40.0)


def test_small_gap_is_closed() -> None:
    lines = [
        Line("a", "L1", v(0, 0), v(10, 0)),
        Line("b", "L1", v(10.005, 0), v(10, 10)),
        Line("c", "L1", v(10, 10), v(0, 10)),
        Line("d", "L1", v(0, 10), v(0, 0.004)),
    ]
    result = build_contours(lines, tol=0.01)
    assert len(result.contours) == 1
    assert not result.messages


def test_gap_half_mm_is_reported() -> None:
    lines = [
        Line("a", "L1", v(0, 0), v(10, 0)),
        Line("b", "L1", v(10, 0), v(10, 10)),
        Line("c", "L1", v(10, 10), v(0, 10)),
        Line("d", "L1", v(0, 10), v(0, 0.5)),
    ]
    result = build_contours(lines, tol=0.01)
    assert result.contours == []
    assert len(result.open_chains) == 1
    assert len(result.messages) == 1
    assert "0,500 mm" in result.messages[0]


def test_lines_and_arcs_slot() -> None:
    # Langloch: zwei Geraden, zwei Halbkreise
    parts = [
        Line("a", "L1", v(0, 0), v(20, 0)),
        Arc("b", "L1", v(20, 5), 5, 270, 90, ccw=True),
        Line("c", "L1", v(20, 10), v(0, 10)),
        Arc("d", "L1", v(0, 5), 5, 90, 270, ccw=True),
    ]
    contours = to_contours(parts)
    assert len(contours) == 1
    assert length(contours[0]) == pytest.approx(40 + 2 * math.pi * 5)


def test_closed_entities_pass_through_and_ids_kept() -> None:
    circle = Circle("k", "L1", v(0, 0), 3)
    poly = Polyline("p", "L1", ((v(0, 0), 0.0), (v(1, 0), 0.0), (v(1, 1), 0.0)), closed=True)
    contours = to_contours([circle, poly])
    assert {c.id for c in contours} == {"k", "p"}
    assert length(next(c for c in contours if c.id == "k")) == pytest.approx(6 * math.pi)


def test_two_separate_squares() -> None:
    def square(prefix: str, ox: float) -> list[Line]:
        pts = [v(ox, 0), v(ox + 5, 0), v(ox + 5, 5), v(ox, 5)]
        return [Line(f"{prefix}{i}", "L1", pts[i], pts[(i + 1) % 4]) for i in range(4)]

    assert len(to_contours(square("a", 0) + square("b", 100))) == 2
