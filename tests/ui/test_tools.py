"""M2.2–M2.5: Zeichenbefehle als Zustandsmaschine (ohne Bildschirm)."""

import math

import pytest

from openmill.core.document import Document, Layer
from openmill.core.entities import Arc, Circle, Line, Polyline, length
from openmill.core.vec import Vec2
from openmill.ui.tools.base import ToolContext
from openmill.ui.tools.catalog import TOOLS, tool_by_key


def make(key: str, doc: Document | None = None, layer: str = "L1"):
    doc = doc or Document()
    messages: list[str] = []
    ctx = ToolContext(doc=doc, layer=layer, pick_tol=1.0, message=messages.append)
    return tool_by_key(key).make(ctx), doc, messages


def test_every_tool_has_prompt() -> None:
    for spec in TOOLS:
        if spec.instant:
            continue
        tool, _, _ = make(spec.key)
        assert tool.prompt(), spec.key


def test_line_by_keyboard_length_100() -> None:
    tool, doc, _ = make("line_2p")
    tool.enter_text("0,0")
    tool.enter_text("@100,0")
    assert len(doc.entities) == 1
    line = doc.entities[0]
    assert isinstance(line, Line) and length(line) == pytest.approx(100)
    # Linie geht am Endpunkt weiter
    assert tool.last_point == Vec2(100, 0)
    tool.enter_text("@0,50")
    assert len(doc.entities) == 2


def test_right_click_takes_back_and_esc_cancels() -> None:
    tool, doc, _ = make("circle_3p")
    tool.click(Vec2(0, 10))
    tool.click(Vec2(10, 0))
    assert tool.back()
    assert tool.last_point == Vec2(0, 10)
    tool.cancel()
    assert tool.last_point is None
    assert not tool.back()
    assert doc.entities == ()


def test_rubber_band_preview() -> None:
    tool, _, _ = make("circle_cp")
    assert tool.preview(Vec2(5, 5)) == []
    tool.click(Vec2(0, 0))
    (preview,) = tool.preview(Vec2(3, 4))
    assert isinstance(preview, Circle) and preview.radius == pytest.approx(5)


def test_circle_3_points_tool() -> None:
    tool, doc, _ = make("circle_3p")
    for p in ("0,10", "10,0", "0,-10"):
        tool.enter_text(p)
    (circle,) = doc.entities
    assert isinstance(circle, Circle)
    assert circle.center.almost_equal(Vec2(0, 0)) and circle.radius == pytest.approx(10)


def test_circle_radius_typed_or_clicked() -> None:
    tool, doc, _ = make("circle_cr")
    tool.enter_text("0,0")
    tool.enter_text("12,5")  # Radius 12,5 mit Komma
    tool.click(Vec2(50, 0))
    tool.click(Vec2(53, 4))  # Radius per Klick = 5
    radii = [e.radius for e in doc.entities if isinstance(e, Circle)]
    assert radii == pytest.approx([12.5, 5])


def test_arc_3_points_tool_ccw() -> None:
    tool, doc, _ = make("arc_3p")
    for p in ("10,0", "0,10", "-10,0"):
        tool.enter_text(p)
    (arc,) = doc.entities
    assert isinstance(arc, Arc) and arc.ccw and arc.radius == pytest.approx(10)


def test_arc_tangent_tool_picks_line_end() -> None:
    doc = Document()
    doc.add(Line("a", "L1", Vec2(0, 0), Vec2(10, 0)))
    tool, doc, _ = make("arc_tan", doc)
    tool.click(Vec2(9.5, 0.2))  # nahe dem Ende anklicken
    tool.enter_text("20,10")
    arc = doc.entities[-1]
    assert isinstance(arc, Arc) and arc.center.almost_equal(Vec2(10, 10))
    # danach direkt der nächste tangentiale Bogen
    tool.enter_text("30,0")
    assert isinstance(doc.entities[-1], Arc)


def test_rectangle_with_radius_tool() -> None:
    tool, doc, _ = make("rect_radius")
    tool.enter_text("20")
    tool.enter_text("0,0")
    tool.enter_text("420,300")
    (rect,) = doc.entities
    assert isinstance(rect, Polyline) and rect.closed
    assert length(rect) == pytest.approx(2 * (380 + 260) + 2 * math.pi * 20)


def test_polygon_needs_whole_number() -> None:
    tool, doc, messages = make("polygon")
    tool.enter_text("5,5")
    assert messages and "ganze Zahl" in messages[-1]
    tool.enter_text("6")
    tool.enter_text("0,0")
    tool.enter_text("10,0")
    assert len(doc.entities) == 1


def test_polyline_tool_enter_finishes_and_click_start_closes() -> None:
    tool, doc, _ = make("polyline")
    for p in ("0,0", "@10,0", "@0,10"):
        tool.enter_text(p)
    tool.enter_text("")  # Enter ohne Eingabe
    first = doc.entities[-1]
    assert isinstance(first, Polyline) and not first.closed and len(first.vertices) == 3
    for p in (Vec2(20, 0), Vec2(30, 0), Vec2(30, 10)):
        tool.click(p)
    tool.click(Vec2(20.1, 0.1))  # Klick auf den Anfang schließt
    second = doc.entities[-1]
    assert isinstance(second, Polyline) and second.closed


def test_parallel_tool() -> None:
    doc = Document()
    doc.add(Line("a", "L1", Vec2(0, 0), Vec2(100, 0)))
    tool, doc, _ = make("line_parallel", doc)
    tool.click(Vec2(50, 0.3))
    tool.enter_text("10")
    tool.click(Vec2(50, -40))
    new = doc.entities[-1]
    assert isinstance(new, Line) and new.p1.almost_equal(Vec2(0, -10))


def test_invalid_input_message_and_state_kept() -> None:
    tool, doc, messages = make("circle_3p")
    tool.enter_text("0,0")
    tool.enter_text("Quatsch")
    assert messages
    assert tool.last_point == Vec2(0, 0)
    tool.enter_text("1,1")
    tool.enter_text("2,2")  # auf einer Geraden → Meldung, letzter Punkt verworfen
    assert "Geraden" in messages[-1]
    assert doc.entities == ()


def test_locked_layer_refuses_drawing() -> None:
    doc = Document()
    doc.add_layer(Layer("L3", "Gesperrt", locked=True))
    tool, doc, messages = make("line_2p", doc, layer="L3")
    tool.enter_text("0,0")
    tool.enter_text("10,0")
    assert doc.entities == ()
    assert "gesperrt" in messages[-1]


def test_one_undo_step_per_element() -> None:
    tool, doc, _ = make("rect_2p")
    tool.enter_text("0,0")
    tool.enter_text("10,10")
    doc.undo()
    assert doc.entities == ()
