"""M1.2: Dokument mit Ebenen, Undo/Redo und Signal."""

import pytest

from openmill.core.document import Document, Layer
from openmill.core.entities import Circle, Line
from openmill.core.vec import Vec2


def line(id: str) -> Line:
    return Line(id, "L1", Vec2(0, 0), Vec2(10, 0))


def test_add_add_remove_undo_redo() -> None:
    doc = Document()
    start = doc.state
    doc.add(line("a"))
    doc.add(line("b"))
    doc.remove(["a"])
    assert [e.id for e in doc.entities] == ["b"]
    for _ in range(3):
        doc.undo()
    assert doc.entities == ()
    assert doc.state == start  # exakt der Ausgangszustand
    doc.redo()
    assert [e.id for e in doc.entities] == ["a"]
    doc.redo()
    doc.redo()
    assert [e.id for e in doc.entities] == ["b"]


def test_changed_signal_fires() -> None:
    doc = Document()
    calls: list[int] = []
    doc.changed.connect(lambda: calls.append(1))
    doc.add(line("a"))
    doc.undo()
    doc.redo()
    assert len(calls) == 3


def test_new_change_clears_redo() -> None:
    doc = Document()
    doc.add(line("a"))
    doc.undo()
    doc.add(line("b"))
    assert not doc.can_redo()


def test_replace_keeps_position_and_id() -> None:
    doc = Document()
    for i in "abc":
        doc.add(line(i))
    new = Line("b", "L1", Vec2(1, 1), Vec2(2, 2))
    doc.replace(["b"], [new])
    assert [e.id for e in doc.entities] == ["a", "b", "c"]
    assert doc.find("b") == new
    doc.undo()
    assert doc.find("b") == line("b")


def test_errors() -> None:
    doc = Document()
    doc.add(line("a"))
    with pytest.raises(ValueError):
        doc.add(line("a"))
    with pytest.raises(KeyError):
        doc.remove(["x"])
    with pytest.raises(KeyError):
        doc.find("x")
    with pytest.raises(ValueError):
        doc.add(Line("z", "unbekannt", Vec2(0, 0), Vec2(1, 0)))


def test_transaction_is_one_undo_step() -> None:
    doc = Document()
    with doc.transaction("Mehrere"):
        doc.add(line("a"))
        doc.add(Circle("c", "L1", Vec2(0, 0), 5))
    assert doc.undo_name() == "Mehrere"
    doc.undo()
    assert doc.entities == ()


def test_transaction_rolls_back_on_error() -> None:
    doc = Document()
    with pytest.raises(ValueError), doc.transaction("Fehler"):
        doc.add(line("a"))
        doc.add(line("a"))
    assert doc.entities == ()
    assert not doc.can_undo()


def test_layers_undoable() -> None:
    doc = Document()
    doc.add_layer(Layer("L3", "Bohrungen"))
    doc.rename_layer("L3", "Löcher")
    assert doc.layer("L3").name == "Löcher"
    doc.undo()
    assert doc.layer("L3").name == "Bohrungen"
    doc.undo()
    with pytest.raises(KeyError):
        doc.layer("L3")


def test_cannot_remove_layer_with_entities() -> None:
    doc = Document()
    doc.add(line("a"))
    with pytest.raises(ValueError):
        doc.remove_layer("L1")
