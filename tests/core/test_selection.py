"""M2.6: Auswahl per Klick und Fenster, Griffe. M2.7: Ebenen und CAM."""

import pytest

from openmill.core.contours import cam_contours
from openmill.core.document import Document, Layer
from openmill.core.entities import Arc, Circle, Line, Polyline
from openmill.core.selection import grips, move_grip, pick, select_in_box
from openmill.core.vec import Vec2


def three_elements() -> list:
    return [
        Line("linie", "L1", Vec2(0, 0), Vec2(10, 0)),
        Circle("kreis", "L1", Vec2(30, 0), 5),
        Arc("bogen", "L1", Vec2(60, 0), 5, 0, 180),
    ]


def test_window_selects_only_inside() -> None:
    # Fenster von x=-1 bis 40: Linie und Kreis ganz innen, Bogen nicht
    ids = select_in_box(three_elements(), Vec2(-1, -10), Vec2(40, 10), crossing=False)
    assert ids == ["linie", "kreis"]


def test_window_skips_partly_covered() -> None:
    # Linie und Bogen ragen hinaus, nur der Kreis liegt ganz innen
    ids = select_in_box(three_elements(), Vec2(5, -10), Vec2(58, 10), crossing=False)
    assert ids == ["kreis"]


def test_crossing_selects_touched() -> None:
    ids = select_in_box(three_elements(), Vec2(5, -10), Vec2(58, 10), crossing=True)
    assert ids == ["linie", "kreis", "bogen"]


def test_crossing_inside_circle_hole_selects_nothing() -> None:
    # Kleines Fenster im Kreis, berührt die Kreislinie nicht
    ids = select_in_box(three_elements(), Vec2(29, -1), Vec2(31, 1), crossing=True)
    assert ids == []


def test_crossing_arc_bulge_only() -> None:
    # Fenster oberhalb der Sehne trifft nur die Rundung des Bogens (Scheitel bei y=5)
    ids = select_in_box(three_elements(), Vec2(59, 4), Vec2(61, 6), crossing=True)
    assert ids == ["bogen"]


def test_pick_nearest() -> None:
    hit = pick(three_elements(), Vec2(30, 5.5), tol=1.0)
    assert hit is not None and hit.id == "kreis"
    assert pick(three_elements(), Vec2(20, 20), tol=1.0) is None


def test_grips_line_and_move() -> None:
    line = Line("a", "L1", Vec2(0, 0), Vec2(10, 0))
    assert grips(line)[2] == Vec2(5, 0)
    moved = move_grip(line, 1, Vec2(10, 10))
    assert isinstance(moved, Line) and moved.p2 == Vec2(10, 10) and moved.id == "a"
    shifted = move_grip(line, 2, Vec2(5, 5))
    assert isinstance(shifted, Line) and shifted.p1 == Vec2(0, 5)


def test_grips_circle_radius() -> None:
    circle = Circle("k", "L1", Vec2(0, 0), 5)
    bigger = move_grip(circle, 1, Vec2(8, 0))
    assert isinstance(bigger, Circle) and bigger.radius == pytest.approx(8)


def test_grips_arc_end_keeps_mid() -> None:
    arc = Arc("b", "L1", Vec2(0, 0), 10, 0, 180)
    moved = move_grip(arc, 2, Vec2(0, 20))
    assert isinstance(moved, Arc) and moved.ccw
    assert moved.start_point.almost_equal(Vec2(10, 0))
    assert moved.end_point.almost_equal(Vec2(-10, 0))


def test_grips_polyline_vertex() -> None:
    poly = Polyline("p", "L1", ((Vec2(0, 0), 0.0), (Vec2(10, 0), 0.5)), False)
    moved = move_grip(poly, 1, Vec2(10, 5))
    assert isinstance(moved, Polyline) and moved.vertices[1] == (Vec2(10, 5), 0.5)


def test_locked_layer_not_selectable() -> None:
    doc = Document()
    doc.add_layer(Layer("L3", "Gesperrt", locked=True))
    doc.add(Line("frei", "L1", Vec2(0, 0), Vec2(1, 0)))
    doc.add(Line("fest", "L3", Vec2(0, 1), Vec2(1, 1)))
    assert [e.id for e in doc.selectable_entities()] == ["frei"]


def test_hidden_layer_not_selectable_nor_visible() -> None:
    doc = Document()
    doc.add_layer(Layer("L3", "Aus", visible=False))
    doc.add(Line("weg", "L3", Vec2(0, 1), Vec2(1, 1)))
    assert doc.selectable_entities() == [] and doc.visible_entities() == []


def test_construction_line_not_in_cam_contours() -> None:
    doc = Document()  # L1 Konturen, L2 Hilfslinien
    for i, (a, b) in enumerate(
        [((0, 0), (10, 0)), ((10, 0), (10, 10)), ((10, 10), (0, 10)), ((0, 10), (0, 0))]
    ):
        doc.add(Line(f"q{i}", "L1", Vec2(*a), Vec2(*b)))
    doc.add(Circle("hilfskreis", "L2", Vec2(5, 5), 3))
    result = cam_contours(doc)
    assert len(result.contours) == 1
    assert all(c.id != "hilfskreis" for c in result.contours)
