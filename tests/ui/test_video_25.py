"""Eriks Arbeitsvideo vom 25.12.2026: Lineale, Vereinigen mit Auswahl,
Vorschau auf der Datei-Seite, Ansicht 3D als Drahtmodell, Tiefe für Geometrien."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from PySide6.QtCore import QPoint, QSettings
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
    dp.start_tool("line_2p")  # Zeichenbefehl: zurück in 2D
    assert not dp.is_3d() and not window.view3d_action.isChecked()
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
