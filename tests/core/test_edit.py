"""M4.1–M4.3: Transformieren, Trimmen, Teilen, Verlängern, Verbinden, Abrunden, Fase."""

import math

import pytest

from openmill.core import construct as c
from openmill.core.edit import (
    Affine2,
    array,
    chamfer,
    extend,
    fillet,
    join,
    reverse,
    split,
    transform,
    trim,
    trim_both,
)
from openmill.core.entities import Arc, Circle, Line, Polyline, end_point, length, start_point
from openmill.core.polygon import signed_area
from openmill.core.vec import Vec2


def close(a: Vec2, b: Vec2, tol: float = 1e-6) -> bool:
    return a.distance_to(b) <= tol


# --- M4.1 ---------------------------------------------------------------------
def test_rotate_90_about_origin() -> None:
    m = Affine2.rotate(90)
    assert close(m.apply(Vec2(10, 0)), Vec2(0, 10))
    line = transform(Line("a", "L1", Vec2(10, 0), Vec2(20, 0)), m)
    assert isinstance(line, Line) and close(line.p1, Vec2(0, 10)) and line.id == "a"


def test_mirror_at_y_axis_flips_arc_direction() -> None:
    m = Affine2.mirror(Vec2(0, 0), Vec2(0, 1))
    assert close(m.apply(Vec2(10, 5)), Vec2(-10, 5))
    arc = Arc("b", "L1", Vec2(10, 0), 5, 0, 90, True)
    mirrored = transform(arc, m)
    assert isinstance(mirrored, Arc) and not mirrored.ccw
    assert close(mirrored.start_point, Vec2(-15, 0)) and close(mirrored.end_point, Vec2(-10, 5))
    rect = c.rectangle(Vec2(0, 0), Vec2(10, 5), "L1", radius=1)
    assert signed_area(transform(rect, m)) == pytest.approx(-signed_area(rect))


def test_scale_and_translate() -> None:
    circle = transform(Circle("k", "L1", Vec2(10, 0), 5), Affine2.scale(2, Vec2(0, 0)))
    assert isinstance(circle, Circle) and circle.radius == 10 and close(circle.center, Vec2(20, 0))
    moved = transform(Line("a", "L1", Vec2(0, 0), Vec2(1, 0)), Affine2.translate(5, 5))
    assert isinstance(moved, Line) and moved.p1 == Vec2(5, 5)


def test_array() -> None:
    copies = array([Circle("k", "L1", Vec2(0, 0), 2)], 4, 10, 0)
    assert len(copies) == 3
    assert [e.center.x for e in copies if isinstance(e, Circle)] == pytest.approx([10, 20, 30])
    assert len({e.id for e in copies}) == 3


# --- M4.2 ---------------------------------------------------------------------
def test_trim_removes_clicked_half() -> None:
    h = Line("h", "L1", Vec2(-10, 0), Vec2(10, 0))
    v = Line("v", "L1", Vec2(0, -10), Vec2(0, 10))
    (rest,) = trim(h, v, Vec2(5, 0.2))
    assert isinstance(rest, Line) and close(rest.p1, Vec2(-10, 0)) and close(rest.p2, Vec2(0, 0))
    (rest2,) = trim(h, v, Vec2(-5, 0))
    assert isinstance(rest2, Line) and close(rest2.p1, Vec2(0, 0)) and close(rest2.p2, Vec2(10, 0))


def test_trim_middle_gives_two_pieces() -> None:
    h = Line("h", "L1", Vec2(0, 0), Vec2(30, 0))
    circle = Circle("k", "L1", Vec2(15, 0), 5)
    pieces = trim(h, circle, Vec2(15, 0))
    assert len(pieces) == 2 and pieces[0].id == "h" and pieces[1].id != "h"
    assert sum(length(p) for p in pieces) == pytest.approx(20)


def test_trim_circle_between_two_cuts() -> None:
    circle = Circle("k", "L1", Vec2(0, 0), 10)
    cutter = Line("l", "L1", Vec2(5, -20), Vec2(5, 20))
    (arc,) = trim(circle, cutter, Vec2(10, 0))  # rechte Kappe weg
    assert isinstance(arc, Arc)
    assert length(arc) == pytest.approx(10 * (2 * math.pi - 2 * math.acos(0.5)))


def test_trim_both() -> None:
    a = Line("a", "L1", Vec2(-10, 0), Vec2(10, 0))
    b = Line("b", "L1", Vec2(0, -10), Vec2(0, 10))
    ra, rb = trim_both(a, b, Vec2(-5, 0), Vec2(0, 5))
    assert isinstance(ra, Line) and close(ra.p2, Vec2(0, 0)) and close(ra.p1, Vec2(-10, 0))
    assert isinstance(rb, Line) and close(rb.p1, Vec2(0, 0)) and close(rb.p2, Vec2(0, 10))


def test_split_line_and_circle() -> None:
    parts = split(Line("a", "L1", Vec2(0, 0), Vec2(10, 0)), Vec2(4, 0.1))
    assert [length(p) for p in parts] == pytest.approx([4, 6])
    (opened,) = split(Circle("k", "L1", Vec2(0, 0), 10), Vec2(0, 10))
    assert isinstance(opened, Polyline) and not opened.closed
    assert close(start_point(opened), Vec2(0, 10)) and close(end_point(opened), Vec2(0, 10))
    assert length(opened) == pytest.approx(20 * math.pi)


def test_extend_line_to_boundary() -> None:
    line = Line("a", "L1", Vec2(0, 0), Vec2(5, 0))
    wall = Line("w", "L1", Vec2(10, -5), Vec2(10, 5))
    longer = extend(line, wall, Vec2(5, 0))
    assert isinstance(longer, Line) and close(longer.p2, Vec2(10, 0))
    shorter = extend(Line("a", "L1", Vec2(0, 0), Vec2(15, 0)), wall, Vec2(14, 0))
    assert isinstance(shorter, Line) and close(shorter.p2, Vec2(10, 0))


def test_extend_arc() -> None:
    arc = Arc("b", "L1", Vec2(0, 0), 10, 0, 45)
    wall = Line("w", "L1", Vec2(-20, 10), Vec2(20, 10))  # oben bei y=10
    longer = extend(arc, wall, arc.end_point)
    assert isinstance(longer, Arc) and longer.end_angle == pytest.approx(90)


def test_reverse_and_join() -> None:
    poly = Polyline("p", "L1", ((Vec2(0, 0), 0.0), (Vec2(10, 0), 1.0), (Vec2(10, 10), 0.0)))
    rev = reverse(poly)
    assert isinstance(rev, Polyline)
    assert rev.vertices[0] == (Vec2(10, 10), -1.0)  # Bogen jetzt im Uhrzeigersinn
    assert rev.vertices[-1][0] == Vec2(0, 0)
    arc = reverse(Arc("b", "L1", Vec2(0, 0), 5, 0, 90))
    assert isinstance(arc, Arc) and not arc.ccw and close(arc.start_point, Vec2(0, 5))
    sides = [
        Line("1", "L1", Vec2(0, 0), Vec2(10, 0)),
        Line("2", "L1", Vec2(10, 10), Vec2(10, 0)),  # verkehrt herum
        Line("3", "L1", Vec2(10, 10), Vec2(0, 10)),
        Line("4", "L1", Vec2(0, 10), Vec2(0, 0)),
    ]
    joined = join(sides)
    assert joined.closed and length(joined) == pytest.approx(40) and joined.id == "1"
    with pytest.raises(ValueError, match="nicht zusammen"):
        join([sides[0], Line("x", "L1", Vec2(50, 50), Vec2(60, 50))])


# --- M4.3 ---------------------------------------------------------------------
def test_fillet_right_angle_r5() -> None:
    a = Line("a", "L1", Vec2(0, 0), Vec2(20, 0))
    b = Line("b", "L1", Vec2(20, 0), Vec2(20, 20))
    na, arc, nb = fillet(a, b, 5)
    assert close(arc.center, Vec2(15, 5)) and arc.radius == pytest.approx(5)
    assert isinstance(na, Line) and close(na.p1, Vec2(0, 0)) and close(na.p2, Vec2(15, 0))
    assert isinstance(nb, Line) and close(nb.p1, Vec2(20, 5)) and close(nb.p2, Vec2(20, 20))
    # tangential: Radius steht senkrecht auf beiden Linien
    assert {arc.start_point.almost_equal(Vec2(15, 0)), arc.end_point.almost_equal(Vec2(20, 5))} \
        == {True}
    assert arc.sweep == pytest.approx(90)


def test_fillet_crossing_lines_keeps_far_ends() -> None:
    a = Line("a", "L1", Vec2(-20, 0), Vec2(5, 0))
    b = Line("b", "L1", Vec2(0, -5), Vec2(0, 20))
    _na, arc, _nb = fillet(a, b, 3)
    assert close(arc.center, Vec2(-3, 3))


def test_fillet_too_big_rejected() -> None:
    a = Line("a", "L1", Vec2(0, 0), Vec2(20, 0))
    b = Line("b", "L1", Vec2(20, 0), Vec2(20, 20))
    with pytest.raises(ValueError, match="zu groß"):
        fillet(a, b, 30)


def test_fillet_line_arc() -> None:
    y = math.sqrt(100 - 25)
    line = Line("a", "L1", Vec2(5, 20), Vec2(5, y))  # senkrecht, trifft den Bogen bei x=5
    arc = Arc("b", "L1", Vec2(0, 0), 10, 90, 0, ccw=False)
    na, f, nb = fillet(line, arc, 2)
    # Fillet berührt die Linie (Abstand 2) und den Kreis (Abstand 10 ± 2 zum Zentrum)
    assert abs(f.center.x - 5) == pytest.approx(2)
    assert f.center.distance_to(Vec2(0, 0)) in (pytest.approx(12), pytest.approx(8))
    assert isinstance(na, Line) and na.p1 == Vec2(5, 20)
    assert na.p2.almost_equal(f.start_point) or na.p2.almost_equal(f.end_point)
    assert isinstance(nb, Arc) and nb.radius == 10


def test_chamfer_right_angle() -> None:
    a = Line("a", "L1", Vec2(0, 0), Vec2(20, 0))
    b = Line("b", "L1", Vec2(20, 0), Vec2(20, 20))
    na, cut, _nb = chamfer(a, b, 5, 3)
    assert close(cut.p1, Vec2(15, 0)) and close(cut.p2, Vec2(20, 3))
    assert isinstance(na, Line) and close(na.p2, Vec2(15, 0))
    with pytest.raises(ValueError, match="länger"):
        chamfer(a, b, 25, 3)
