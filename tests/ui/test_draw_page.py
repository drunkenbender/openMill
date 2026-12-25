"""M2: Zeichnen-Reiter mit Zeichenfläche, Eingabezeile, Auswahl, Griffen und Ebenen."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from PySide6.QtCore import QPoint, QSettings, Qt
from pytestqt.qtbot import QtBot

from openmill.core.entities import Circle, Line, length
from openmill.core.vec import Vec2
from openmill.ui.main_window import MainWindow
from openmill.ui.view_transform import ViewTransform


@pytest.fixture
def window(qtbot: QtBot, tmp_path: Path) -> Iterator[MainWindow]:
    settings = QSettings(str(tmp_path / "einstellungen.ini"), QSettings.Format.IniFormat)
    w = MainWindow(settings)
    qtbot.addWidget(w)
    w.show()
    qtbot.waitExposed(w)
    # feste Ansicht: 1 mm = 2 px, Welt (0,0) in der Mitte der Zeichenfläche
    w.canvas.view = ViewTransform(w.canvas.width(), w.canvas.height(), 2.0, Vec2(0, 0))
    # Beim Schließen nicht nach „Speichern?“ fragen (Dialog würde den Test blockieren)
    w.ask_before_close = False
    yield w


def screen(w: MainWindow, x: float, y: float) -> QPoint:
    sx, sy = w.canvas.view.to_screen(Vec2(x, y))
    return QPoint(round(sx), round(sy))


def type_line(qtbot: QtBot, w: MainWindow, text: str) -> None:
    edit = w.draw_page.input
    edit.setFocus()
    qtbot.keyClicks(edit, text)
    qtbot.keyClick(edit, Qt.Key.Key_Return)


def test_keyboard_line_length_100(qtbot: QtBot, window: MainWindow) -> None:
    window.draw_page.start_tool("line_2p")
    type_line(qtbot, window, "0,0")
    type_line(qtbot, window, "@100,0")
    (line,) = window.project.document.entities
    assert isinstance(line, Line) and length(line) == pytest.approx(100)
    assert "*" in window.windowTitle()  # geändert, nicht gespeichert


def test_xy_fields(qtbot: QtBot, window: MainWindow) -> None:
    page = window.draw_page
    page.start_tool("circle_cp")
    for x, y in (("10", "10"), ("12,5", "10")):
        page.x_edit.setText(x)
        page.y_edit.setText(y)
        qtbot.keyClick(page.y_edit, Qt.Key.Key_Return)
    (circle,) = window.project.document.entities
    assert isinstance(circle, Circle) and circle.radius == pytest.approx(2.5)


def test_mouse_draw_and_status_bar(qtbot: QtBot, window: MainWindow) -> None:
    window.draw_page.start_tool("line_2p")
    canvas = window.canvas
    qtbot.mouseClick(canvas, Qt.MouseButton.LeftButton, pos=screen(window, 0, 0))
    qtbot.mouseMove(canvas, screen(window, 30, 40))
    # Bildschirmpunkte sind ganzzahlig: bei 2 px/mm bis 0,25 mm Rundung
    _, x, _, y = window.cursor_label.text().replace(",", ".").split()
    assert float(x) == pytest.approx(30, abs=0.3) and float(y) == pytest.approx(40, abs=0.3)
    assert len(x.split(".")[1]) == 3  # 3 Nachkommastellen
    dist = float(window.rel_label.text().split()[1].replace(",", "."))
    assert dist == pytest.approx(50, abs=0.5)
    qtbot.mouseClick(canvas, Qt.MouseButton.LeftButton, pos=screen(window, 30, 40))
    assert len(window.project.document.entities) == 1
    # rechte Maustaste: Startpunkt der nächsten Linie zurücknehmen, dann Befehl beenden
    qtbot.mouseClick(canvas, Qt.MouseButton.RightButton, pos=screen(window, 30, 40))
    qtbot.mouseClick(canvas, Qt.MouseButton.RightButton, pos=screen(window, 30, 40))
    assert canvas.tool is None


def test_escape_cancels(qtbot: QtBot, window: MainWindow) -> None:
    window.draw_page.start_tool("rect_2p")
    type_line(qtbot, window, "0,0")
    qtbot.keyClick(window.draw_page.input, Qt.Key.Key_Escape)
    assert window.canvas.tool is None
    assert window.project.document.entities == ()


def add_three(window: MainWindow) -> None:
    doc = window.project.document
    doc.add(Line("linie", "L1", Vec2(0, 0), Vec2(10, 0)))
    doc.add(Circle("kreis", "L1", Vec2(30, 0), 5))
    doc.add(Circle("weit", "L1", Vec2(60, 0), 5))


def test_click_shift_click_and_delete(qtbot: QtBot, window: MainWindow) -> None:
    add_three(window)
    canvas = window.canvas
    qtbot.mouseClick(canvas, Qt.MouseButton.LeftButton, pos=screen(window, 5, 0))
    assert canvas.selected == {"linie"}
    qtbot.mouseClick(canvas, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.ShiftModifier,
                     screen(window, 35, 0))
    assert canvas.selected == {"linie", "kreis"}
    canvas.setFocus()
    qtbot.keyClick(canvas, Qt.Key.Key_Delete)
    assert [e.id for e in window.project.document.entities] == ["weit"]
    window.undo()
    assert len(window.project.document.entities) == 3


def drag(qtbot: QtBot, w: MainWindow, a: QPoint, b: QPoint) -> None:
    canvas = w.canvas
    qtbot.mousePress(canvas, Qt.MouseButton.LeftButton, pos=a)
    mid = QPoint((a.x() + b.x()) // 2, (a.y() + b.y()) // 2)
    qtbot.mouseMove(canvas, mid)
    qtbot.mouseMove(canvas, b)
    qtbot.mouseRelease(canvas, Qt.MouseButton.LeftButton, pos=b)


def test_window_and_crossing_selection(qtbot: QtBot, window: MainWindow) -> None:
    add_three(window)
    # links → rechts von x=-2 bis 45: nur ganz innen = Linie und Kreis
    drag(qtbot, window, screen(window, -2, 10), screen(window, 45, -10))
    assert window.canvas.selected == {"linie", "kreis"}
    # rechts → links von x=58 bis 5: berührt Linie, Kreis und den weiten Kreis
    drag(qtbot, window, screen(window, 58, 10), screen(window, 5, -10))
    assert window.canvas.selected == {"linie", "kreis", "weit"}


def test_grip_drag_is_undoable(qtbot: QtBot, window: MainWindow) -> None:
    doc = window.project.document
    doc.add(Line("linie", "L1", Vec2(0, 0), Vec2(10, 0)))
    window.canvas.set_selection({"linie"})
    drag(qtbot, window, screen(window, 10, 0), screen(window, 20, 10))
    moved = doc.find("linie")
    assert isinstance(moved, Line) and moved.p2.almost_equal(Vec2(20, 10), 0.6)
    window.undo()
    original = doc.find("linie")
    assert isinstance(original, Line) and original.p2 == Vec2(10, 0)


def test_locked_layer_not_selectable_in_ui(qtbot: QtBot, window: MainWindow) -> None:
    add_three(window)
    panel = window.layers_panel
    # Spalte „Gesperrt“ der Ebene „Konturen“ (Zeile 0) anhaken
    item = panel.table.item(0, 2)
    assert item is not None
    item.setCheckState(Qt.CheckState.Checked)
    assert window.project.document.layer("L1").locked
    qtbot.mouseClick(window.canvas, Qt.MouseButton.LeftButton, pos=screen(window, 5, 0))
    assert window.canvas.selected == set()
    window.undo()  # Sperren ist rückgängig machbar
    assert not window.project.document.layer("L1").locked


def test_new_layer_becomes_current(qtbot: QtBot, window: MainWindow) -> None:
    window.layers_panel.add_layer()
    new_id = window.layers_panel.current
    assert window.draw_page.layer_id == new_id
    window.draw_page.start_tool("circle_cr")
    type_line(qtbot, window, "0,0")
    type_line(qtbot, window, "5")
    assert window.project.document.entities[-1].layer == new_id


def test_zoom_wheel_keeps_cursor_point(qtbot: QtBot, window: MainWindow) -> None:
    canvas = window.canvas
    before = canvas.view.scale
    pos = screen(window, 20, 20)
    canvas.view.zoom_at(1.25, pos.x(), pos.y())
    assert canvas.view.scale == pytest.approx(before * 1.25)
    assert canvas.view.to_world(pos.x(), pos.y()).almost_equal(Vec2(20, 20), 1.0)


def test_save_and_load_project(qtbot: QtBot, window: MainWindow, tmp_path: Path) -> None:
    add_three(window)
    path = tmp_path / "test.omp"
    assert window.save_to(path)
    assert "*" not in window.windowTitle()
    window.project.document.remove(["weit"])
    window._saved_state = window.project.document.state  # Rückfrage beim Laden vermeiden
    assert window.load(path)
    assert len(window.project.document.entities) == 3


def test_dxf_import(qtbot: QtBot, window: MainWindow) -> None:
    fixture = Path(__file__).resolve().parent.parent / "fixtures" / "alle_elemente.dxf"
    count = window.import_dxf_file(fixture)
    assert count > 0
    assert len(window.project.document.entities) == count
    window.undo()  # ganzer Import ist ein Schritt
    assert window.project.document.entities == ()


def test_move_command_first_then_pick_and_right_click(qtbot: QtBot, window: MainWindow) -> None:
    """Erik (Video 22.12.): Verschieben wählen, Kreis anklicken, rechte Maustaste, Basispunkt."""
    doc = window.project.document
    doc.add(Circle("k", doc.layers[0].id, Vec2(0, 0), 20))
    canvas = window.canvas
    window.draw_page.tool_actions["move"].trigger()
    assert "rechte Maustaste" in window.draw_page.input.placeholderText()
    qtbot.mouseClick(canvas, Qt.MouseButton.LeftButton, pos=screen(window, 20, 0))
    assert canvas.selected == {"k"}
    qtbot.mouseClick(canvas, Qt.MouseButton.RightButton, pos=screen(window, 50, 50))
    assert window.draw_page.current_spec is not None
    assert "Basispunkt" in window.draw_page.input.placeholderText() or canvas.tool is not None
    type_line(qtbot, window, "0,0")
    type_line(qtbot, window, "30,0")
    moved = doc.find("k")
    assert isinstance(moved, Circle) and moved.center.almost_equal(Vec2(30, 0))
    # Erik (22.12.): Verschieben bleibt aktiv, bis Esc oder Rechtsklick ohne Auswahl
    assert "rechte Maustaste" in window.draw_page.input.placeholderText()
    assert canvas.selected == set()
    qtbot.mouseClick(canvas, Qt.MouseButton.RightButton, pos=screen(window, 50, 50))
    assert window.draw_page.select_action.isChecked()


def test_small_hand_jitter_still_selects(qtbot: QtBot, window: MainWindow) -> None:
    doc = window.project.document
    doc.add(Line("l", doc.layers[0].id, Vec2(-40, 0), Vec2(40, 0)))
    canvas = window.canvas
    start = screen(window, 0, 0)
    qtbot.mousePress(canvas, Qt.MouseButton.LeftButton, pos=start)
    qtbot.mouseMove(canvas, pos=start + QPoint(6, 3))
    qtbot.mouseRelease(canvas, Qt.MouseButton.LeftButton, pos=start + QPoint(6, 3))
    assert canvas.selected == {"l"}


def test_properties_panel_edits(qtbot: QtBot, window: MainWindow) -> None:
    """Erik (Video 22.12.): Eigenschaften-Feld war tot – jetzt Werte eintippen."""
    from openmill.ui import texts

    doc = window.project.document
    doc.add(Circle("k", doc.layers[0].id, Vec2(0, 0), 20))
    window.canvas.set_selection({"k"})
    panel = window.properties_panel
    panel.set_value(texts.PROP_DIAMETER, 50)
    k = doc.find("k")
    assert isinstance(k, Circle) and abs(k.radius - 25) < 1e-9
    panel.set_value(texts.PROP_CENTER_X, 10)
    k = doc.find("k")
    assert isinstance(k, Circle) and k.center.almost_equal(Vec2(10, 0))
    doc.undo()
    k = doc.find("k")
    assert isinstance(k, Circle) and k.center.almost_equal(Vec2(0, 0))
    doc.add(Line("l", doc.layers[0].id, Vec2(0, 0), Vec2(10, 0)))
    window.canvas.set_selection({"l"})
    panel.set_value(texts.PROP_LENGTH, 30)
    line = doc.find("l")
    assert isinstance(line, Line) and line.p2.almost_equal(Vec2(30, 0))
    if len(doc.layers) > 1:
        panel.layer_combo.activated.emit(1)
        assert doc.find("l").layer == doc.layers[1].id
