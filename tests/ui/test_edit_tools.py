"""M4: Bearbeitungsbefehle über die Befehls-Zustandsmaschine (ohne Bildschirm)."""

import math

import pytest

from openmill.core import construct as c
from openmill.core.document import Document
from openmill.core.entities import Arc, Circle, Line, Polyline, length
from openmill.core.polygon import area
from openmill.core.vec import Vec2
from openmill.ui.tools.base import ToolContext
from openmill.ui.tools.catalog import tool_by_key
from openmill.ui.tools.edit_catalog import InstantTool


def make(key: str, doc: Document, **kw):
    messages: list[str] = []
    ctx = ToolContext(doc=doc, layer="L1", pick_tol=1.0, message=messages.append, **kw)
    return tool_by_key(key).make(ctx), messages


def two_lines() -> Document:
    doc = Document()
    doc.add(Line("h", "L1", Vec2(-10, 0), Vec2(10, 0)))
    doc.add(Line("v", "L1", Vec2(0, -10), Vec2(0, 10)))
    return doc


def test_move_selection_one_undo_step() -> None:
    doc = two_lines()
    tool, _ = make("move", doc, selection=["h"])
    tool.enter_text("0,0")
    tool.enter_text("5,5")
    moved = doc.find("h")
    assert isinstance(moved, Line) and moved.p1 == Vec2(-5, 5)
    assert tool.done  # type: ignore[attr-defined]
    doc.undo()
    assert doc.find("h").p1 == Vec2(-10, 0)  # type: ignore[union-attr]


def test_copy_and_rotate() -> None:
    doc = two_lines()
    tool, _ = make("copy", doc, selection=["h"])
    tool.enter_text("0,0")
    tool.enter_text("0,20")
    tool.enter_text("0,40")  # Kopieren wiederholt vom gleichen Basispunkt
    assert len(doc.entities) == 4
    rot, _ = make("rotate", doc, selection=["v"])
    rot.enter_text("0,0")
    rot.enter_text("-90")  # + im Uhrzeigersinn (Erik, Video 4)
    v = doc.find("v")
    assert isinstance(v, Line) and v.p1.almost_equal(Vec2(10, 0))


def test_mirror_copy_and_array() -> None:
    doc = Document()
    doc.add(Circle("k", "L1", Vec2(10, 0), 2))
    tool, _ = make("mirror_copy", doc, selection=["k"])
    tool.enter_text("0,0")
    tool.enter_text("0,10")
    assert any(isinstance(e, Circle) and e.center.almost_equal(Vec2(-10, 0)) for e in doc.entities)
    arr, _ = make("array", doc, selection=["k"])
    for t in ("5", "0,0", "@20,0"):
        arr.enter_text(t)
    assert len(doc.entities) == 2 + 4


def test_trim_tool() -> None:
    doc = two_lines()
    tool, _ = make("trim", doc)
    tool.click(Vec2(0, 5))  # Schneidkante: senkrechte Linie
    tool.click(Vec2(5, 0.2))  # rechte Hälfte der waagerechten weg
    h = doc.find("h")
    assert isinstance(h, Line) and h.p2.almost_equal(Vec2(0, 0))


def test_fillet_tool_corner() -> None:
    doc = Document()
    doc.add(Line("a", "L1", Vec2(0, 0), Vec2(20, 0)))
    doc.add(Line("b", "L1", Vec2(20, 0), Vec2(20, 20)))
    tool, messages = make("fillet", doc)
    tool.enter_text("5")
    tool.click(Vec2(10, 0))
    tool.click(Vec2(20, 10))
    arcs = [e for e in doc.entities if isinstance(e, Arc)]
    assert len(arcs) == 1 and arcs[0].center.almost_equal(Vec2(15, 5))
    # zu großer Radius: Meldung, nichts geändert
    tool2, messages = make("fillet", doc)
    tool2.enter_text("50")
    tool2.click(Vec2(5, 0))
    tool2.click(Vec2(20, 15))
    assert "zu groß" in messages[-1]


def test_offset_tool_side_by_click() -> None:
    doc = Document()
    doc.add(c.rectangle(Vec2(0, 0), Vec2(100, 100), "L1"))
    tool, _ = make("offset", doc)
    tool.enter_text("1")
    tool.click(Vec2(50, 0))
    tool.click(Vec2(50, -20))  # außen
    out = doc.entities[-1]
    assert isinstance(out, Polyline) and length(out) == pytest.approx(400 + 2 * math.pi, abs=0.01)
    tool.click(Vec2(50, 0))  # gleicher Abstand bleibt stehen
    tool.click(Vec2(50, 50))  # innen
    inner = doc.entities[-1]
    assert isinstance(inner, Polyline) and length(inner) == pytest.approx(4 * 98, abs=0.01)


def test_boolean_union_replaces_originals() -> None:
    doc = Document()
    doc.add(c.rectangle(Vec2(0, 0), Vec2(10, 10), "L1"))
    doc.add(c.rectangle(Vec2(5, 0), Vec2(15, 10), "L1"))
    tool, _ = make("union", doc)
    tool.click(Vec2(0, 5))
    tool.click(Vec2(15, 5))
    (result,) = doc.entities
    assert area(result) == pytest.approx(150)
    doc.undo()
    assert len(doc.entities) == 2


def test_boolean_difference_keep_originals_and_round() -> None:
    doc = Document()
    doc.add(c.rectangle(Vec2(0, 0), Vec2(20, 20), "L1"))
    doc.add(Circle("k", "L1", Vec2(20, 20), 5))
    tool, _ = make("difference", doc, keep_originals=True, corner_radius=1.0)
    tool.click(Vec2(0, 10))
    tool.click(Vec2(25, 20))
    assert len(doc.entities) == 3
    result = doc.entities[-1]
    sharp = 400 - math.pi * 25 / 4  # Quadrat ohne Viertelkreis
    # Abrunden nimmt an den Ecken etwas weg, aber nur wenig (r = 1)
    assert sharp - 3 < area(result) < sharp
    assert any(s.is_arc and s.radius == pytest.approx(1, abs=0.02) for s in result.segments())


def test_join_and_reverse_instant() -> None:
    doc = Document()
    doc.add(Line("1", "L1", Vec2(0, 0), Vec2(10, 0)))
    doc.add(Line("2", "L1", Vec2(10, 0), Vec2(10, 10)))
    tool, _ = make("join", doc, selection=["1", "2"])
    assert isinstance(tool, InstantTool) and tool.execute()
    (joined,) = doc.entities
    assert isinstance(joined, Polyline) and length(joined) == pytest.approx(20)
    rev, _ = make("reverse", doc, selection=[joined.id])
    assert isinstance(rev, InstantTool) and rev.execute()
    assert doc.entities[0].vertices[0][0] == Vec2(10, 10)  # type: ignore[union-attr]


def test_boolean_with_two_selected_contours_runs_at_once() -> None:
    """Zwei Konturen auswählen, dann „Vereinigen“: sofort fertig (wie alphaCAM)."""
    doc = Document()
    a = c.rectangle(Vec2(0, 0), Vec2(10, 10), "L1")
    b = c.rectangle(Vec2(5, 0), Vec2(15, 10), "L1")
    doc.add(a)
    doc.add(b)
    tool, _ = make("union", doc, selection=[a.id, b.id])
    assert isinstance(tool, InstantTool)
    assert tool.execute()
    (result,) = doc.entities
    assert area(result) == pytest.approx(150)


def test_boolean_difference_preselected_largest_minus_rest() -> None:
    doc = Document()
    big = c.rectangle(Vec2(0, 0), Vec2(40, 20), "L1")
    doc.add(Circle("k1", "L1", Vec2(10, 10), 3))
    doc.add(big)
    doc.add(Circle("k2", "L1", Vec2(30, 10), 3))
    tool, _ = make("difference", doc, selection=["k1", big.id, "k2"])
    assert isinstance(tool, InstantTool) and tool.execute()
    # Ergebnis: Außenkontur plus zwei Löcher (als eigene geschlossene Konturen)
    areas = sorted(area(e) for e in doc.entities)
    assert len(areas) == 3
    assert areas[-1] == pytest.approx(800)
    assert areas[0] == pytest.approx(math.pi * 9, rel=1e-2)


def test_boolean_accepts_closed_chain_of_lines() -> None:
    """Ein Quadrat aus vier einzelnen Linien zählt als Kontur."""
    doc = Document()
    pts = [Vec2(0, 0), Vec2(10, 0), Vec2(10, 10), Vec2(0, 10)]
    for i in range(4):
        doc.add(Line(f"l{i}", "L1", pts[i], pts[(i + 1) % 4]))
    doc.add(c.rectangle(Vec2(5, 5), Vec2(15, 15), "L1"))
    tool, _ = make("union", doc)
    tool.click(Vec2(5, 0))  # auf Linie l0
    tool.click(Vec2(15, 10))
    (result,) = doc.entities
    assert area(result) == pytest.approx(175)
    doc.undo()
    assert len(doc.entities) == 5


def test_gather_then_move_like_alphacam() -> None:
    """Erst Befehl, dann Elemente anklicken, rechte Maustaste schließt die Auswahl ab."""
    from openmill.ui.tools.base import GatherTool

    doc = two_lines()
    chosen: set[str] = set()
    started: list[bool] = []
    ctx = ToolContext(doc=doc, layer="L1", pick_tol=1.0)
    gather = GatherTool(ctx, "Verschieben", lambda: chosen,
                        lambda i: chosen.symmetric_difference_update({i}),
                        lambda: started.append(True))
    assert not gather.back()  # nichts gewählt: Abbruch
    gather.click(Vec2(5, 0.2))
    assert chosen == {"h"}
    gather.click(Vec2(5, 0.2))  # nochmal: wieder abgewählt
    assert chosen == set()
    gather.click(Vec2(0.2, 5))
    assert "1 gewählt" in gather.prompt()
    assert gather.back() and started == [True]


def test_right_click_ends_line_after_kept_point() -> None:
    doc = Document()
    tool, _ = make("line_2p", doc)
    tool.enter_text("0,0")
    tool.enter_text("10,0")  # Linie fertig, Endpunkt bleibt stehen
    assert len(doc.entities) == 1
    assert not tool.back()  # rechte Maustaste: Befehl beenden, nicht nur Punkt zurück
