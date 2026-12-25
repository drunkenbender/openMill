"""Eriks Arbeitsvideo vom 25.12.2026: Lineale, Vereinigen mit Auswahl,
Vorschau auf der Datei-Seite, Ansicht 3D als Drahtmodell, Tiefe für Geometrien."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from PySide6.QtCore import QPoint, QSettings, Qt
from pytestqt.qtbot import QtBot

from openmill.core.construct import rectangle
from openmill.core.document import Document
from openmill.core.entities import Circle, Polyline
from openmill.core.vec import Vec2
from openmill.io.project_file import load_project, save_project
from openmill.ui.main_window import DRAW_TAB, MainWindow
from openmill.ui.wire_view import COLOR_BOTTOM, COLOR_EDGE, COLOR_TOP


@pytest.fixture
def window(qtbot: QtBot, tmp_path: Path) -> Iterator[MainWindow]:
    settings = QSettings(str(tmp_path / "e.ini"), QSettings.Format.IniFormat)
    w = MainWindow(settings, data_dir=tmp_path / "daten")
    qtbot.addWidget(w)
    w.show()
    qtbot.waitExposed(w)
    w.ask_before_close = False
    yield w


def test_document_depth_undo_and_carry_over() -> None:
    doc = Document()
    r = rectangle(Vec2(0, 0), Vec2(40, 20), "L1")
    doc.add(r)
    assert doc.depth_of(r.id) is None
    doc.set_depth([r.id], 12.5)
    assert doc.depth_of(r.id) == 12.5
    doc.undo()
    assert doc.depth_of(r.id) is None
    doc.redo()
    moved = Polyline("neu", "L1", r.vertices, True)
    doc.replace([r.id], [moved])  # z. B. nach Vereinigen: Tiefe bleibt
    assert doc.depth_of("neu") == 12.5
    doc.set_depth(["neu"], 0)
    assert doc.depth_of("neu") is None


def test_depth_saved_in_project_file(window: MainWindow, tmp_path: Path) -> None:
    doc = window.project.document
    r = rectangle(Vec2(0, 0), Vec2(40, 20), "L1")
    doc.add(r)
    doc.set_depth([r.id], 7.0)
    path = tmp_path / "t.omp"
    save_project(path, window.project)
    assert load_project(path).document.depth_of(r.id) == 7.0


def test_rulers_follow_cursor(window: MainWindow, qtbot: QtBot) -> None:
    dp = window.draw_page
    canvas = window.canvas
    window.project.document.add(rectangle(Vec2(0, 0), Vec2(100, 50), "L1"))
    canvas.zoom_all()
    assert dp.ruler_x.isVisible() and dp.ruler_y.isVisible()
    assert any(lab for _p, _v, lab in dp.ruler_x.ticks())
    assert any(lab for _p, _v, lab in dp.ruler_y.ticks())
    x, y = canvas.view.to_screen(Vec2(33, 17))
    qtbot.mouseMove(canvas, pos=QPoint(round(x), round(y)))
    mx, my = dp.ruler_x.marker(), dp.ruler_y.marker()
    assert mx is not None and my is not None
    sx, sy = canvas.view.to_screen(canvas.cursor_world)
    assert abs(mx - sx) < 1 and abs(my - sy) < 1


def test_union_collects_many_then_right_click(window: MainWindow) -> None:
    doc = window.project.document
    for x in (0, 30, 60):
        doc.add(Circle(f"k{x}", "L1", Vec2(x, 0), 20))
    dp = window.draw_page
    dp.start_tool("union")
    canvas = window.canvas
    for x in (0, 30, 60):  # Kreise anklicken, nichts passiert sofort
        canvas.tool.click(Vec2(x, 20))
    assert len(doc.entities) == 3 and len(canvas.selected) == 3
    canvas.tool.back()  # rechte Maustaste: jetzt vereinigen
    assert len(doc.entities) == 1
    dp.escape()


def test_union_with_one_contour_explains(window: MainWindow) -> None:
    doc = window.project.document
    doc.add(Circle("k", "L1", Vec2(0, 0), 20))
    messages: list[str] = []
    window.draw_page.message.connect(messages.append)
    window.draw_page.start_tool("union")
    window.canvas.tool.click(Vec2(0, 20))
    window.canvas.tool.back()
    assert len(doc.entities) == 1
    assert any("zwei" in m for m in messages)
    window.draw_page.escape()


def test_view_3d_shows_drawing_as_wireframe_with_depth(window: MainWindow) -> None:
    doc = window.project.document
    r = rectangle(Vec2(0, 0), Vec2(40, 20), "L1")
    doc.add(r)
    assert window.view3d_action.text() == "3D"
    window.view3d_action.trigger()
    dp = window.draw_page
    assert window.tabs.currentIndex() == DRAW_TAB and dp.is_3d()
    colors = [c for _pts, c in dp.wire_view.lines()]
    assert COLOR_TOP in colors and COLOR_BOTTOM not in colors
    window.canvas.set_selection({r.id})
    window.apply_depth(15)
    lines = dp.wire_view.lines()
    bottoms = [pts for pts, c in lines if c == COLOR_BOTTOM]
    assert bottoms and all(abs(z + 15) < 1e-9 for _x, _y, z in bottoms[0])
    assert sum(1 for _p, c in lines if c == COLOR_EDGE) == 4  # vier senkrechte Kanten
    dp.wire_view.grab()  # zeichnen ohne Fehler
    window.view3d_action.trigger()
    assert not dp.is_3d()
    window.view3d_action.trigger()
    dp.start_tool("line_2p")  # Erik (Video 2): Befehle laufen auch in 3D
    assert dp.is_3d() and window.view3d_action.isChecked()
    dp.escape()


def test_depth_in_properties_panel(window: MainWindow) -> None:
    doc = window.project.document
    a = rectangle(Vec2(0, 0), Vec2(40, 20), "L1")
    b = rectangle(Vec2(50, 0), Vec2(90, 20), "L1")
    doc.add(a)
    doc.add(b)
    panel = window.properties_panel
    panel.show_selection(doc, {a.id, b.id})
    panel.depth_spin.setValue(8)
    panel.depth_spin.editingFinished.emit()
    assert doc.depth_of(a.id) == 8 and doc.depth_of(b.id) == 8


def test_depth_button_without_selection_explains(window: MainWindow) -> None:
    window.depth_action.trigger()
    assert "Geometrien" in window.statusBar().currentMessage()


def test_backstage_shows_preview_at_once(window: MainWindow, tmp_path: Path) -> None:
    doc = window.project.document
    doc.add(rectangle(Vec2(0, 0), Vec2(40, 20), doc.layers[0].id))
    assert window.save_to(tmp_path / "teil.omp")
    window.show_backstage()
    bs = window.backstage
    pm = bs.preview.pixmap()
    assert pm is not None and not pm.isNull()  # ohne Überfahren schon da
    assert "teil.omp" in bs.file_info.text()


def test_line_chain_closes_to_one_contour(window: MainWindow) -> None:
    """Erik (25.12., Video 2): ein geschlossener Linienzug gehört zusammen."""
    dp = window.draw_page
    doc = window.project.document
    dp.start_tool("line_2p")
    for pt in ("0,0", "100,0", "100,50", "0,50", "0,0"):
        dp.input.setText(pt)
        dp.submit()
    assert len(doc.entities) == 1
    e = doc.entities[0]
    assert isinstance(e, Polyline) and e.closed
    doc.undo()  # ein Schritt zurück: letzte Linie weg, Rest wieder einzeln
    assert len(doc.entities) == 3
    dp.escape()


def test_new_stock_has_zero_bottom_left(window: MainWindow) -> None:
    """Erik (25.12.): Werkstücknullpunkt links unten wie an der Maschine."""
    assert window.project.stock.origin == "bottom_left"
    assert window.canvas.stock_rect == (Vec2(0, 0), Vec2(420, 300))


def test_edit_in_3d_view(window: MainWindow, qtbot: QtBot) -> None:
    """Erik (25.12., Video 2): beim Verschieben in 3D bleiben."""
    doc = window.project.document
    r = rectangle(Vec2(10, 10), Vec2(60, 40), "L1")
    doc.add(r)
    window.set_3d(True)
    dp = window.draw_page
    wv = dp.wire_view
    wv.resize(800, 600)
    wv.grab()
    # Ebene Z 0: Hin- und Rückrechnung stimmt
    project = wv.projector(wv.lines())
    for x, y in ((10, 10), (200, 150)):
        back = wv.to_plane(project((x, y, 0.0)))
        assert back is not None and back.distance_to(Vec2(x, y)) < 1e-6
    # anklicken wählt aus
    p = project((35, 10, 0.0))
    qtbot.mouseClick(wv, Qt.MouseButton.LeftButton, pos=QPoint(round(p.x()), round(p.y())))
    assert window.canvas.selected == {r.id}
    window.ribbon.setCurrentIndex(window.ribbon.index_of("edit"))
    dp.start_tool("move")
    assert dp.is_3d()  # bleibt 3D
    for x, y in ((10, 10), (110, 10)):
        q = project((x, y, 0.0))
        qtbot.mouseClick(wv, Qt.MouseButton.LeftButton, pos=QPoint(round(q.x()), round(q.y())))
    moved = doc.entities[0]
    assert isinstance(moved, Polyline)
    xs = [v[0].x for v in moved.vertices]
    assert abs(min(xs) - 110) < 1.0
    dp.escape()
