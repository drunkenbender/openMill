"""Eriks fünftes Arbeitsvideo vom 25.12.2026: Symbolleiste der Bearbeitungen,
Konturfenster ohne Seite/Richtung, Anfahren in der Luft, Kreismenü."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from PySide6.QtCore import QPoint, QPointF, QSettings, Qt
from pytestqt.qtbot import QtBot

from openmill.cam.operations import Lead, Operation
from openmill.cam.profile import compute_profile
from openmill.cam.stock import Stock
from openmill.cam.toolpath import ArcXY, Linear
from openmill.cam.tools import Tool
from openmill.core.construct import rectangle
from openmill.core.vec import Vec2
from openmill.ui.dialogs.operation_dialog import OperationDialog
from openmill.ui.main_window import MainWindow


@pytest.fixture
def window(qtbot: QtBot, tmp_path: Path) -> Iterator[MainWindow]:
    settings = QSettings(str(tmp_path / "e.ini"), QSettings.Format.IniFormat)
    w = MainWindow(settings, data_dir=tmp_path / "daten")
    qtbot.addWidget(w)
    w.show()
    qtbot.waitExposed(w)
    w.ask_before_close = False
    yield w


def test_operations_toolbar_has_icons(window: MainWindow) -> None:
    acts = window.operations_panel.bar_actions
    assert set(acts) == {"up", "down", "auto", "edit", "update", "delete", "update_all"}
    assert all(not a.icon().isNull() for a in acts.values())
    r = rectangle(Vec2(10, 10), Vec2(60, 40), "L1")
    window.project.document.add(r)
    window.canvas.set_selection({r.id})
    op = window.new_operation("pocket")
    assert op is not None
    window.operation_dialog.close()
    window.operations_panel.select(op.id)
    acts["delete"].trigger()
    assert window.project.operations == []


def test_profile_dialog_has_no_side_or_direction(window: MainWindow) -> None:
    r = rectangle(Vec2(10, 10), Vec2(60, 40), "L1")
    doc = window.project.document
    doc.add(r)
    doc.set_tool_side([r.id], "outside", "climb")
    window.canvas.set_selection({r.id})
    op = window.new_operation("profile")
    assert op is not None
    dialog = window.operation_dialog
    assert dialog.side.isHidden() and dialog.direction.isHidden()
    dialog.apply()
    made = window.ops_model.find(op.id)
    assert made is not None and (made.side, made.direction) == ("outside", "climb")
    dialog.close()
    pocket = OperationDialog(Operation(id="p", name="T", type="pocket", tool="T01"),
                             window.ops_model)
    assert pocket.direction.isHidden()  # Erik, Video 6


def test_lead_in_happens_above_material() -> None:
    tool = Tool(id="T1", number=1, name="F", diameter=6.0)
    op = Operation(id="k", name="K", type="profile", tool="T1", side="outside",
                   depth=-6.0, stepdown=3.0, lead_in=Lead("arc", 3.0))
    stock = Stock()
    path = compute_profile(op, [rectangle(Vec2(0, 0), Vec2(50, 30), "L1")], tool, stock)
    top = stock.top_z
    arcs_in_air = [m for m in path.moves if isinstance(m, ArcXY) and m.z > top]
    assert len(arcs_in_air) >= 2  # An- und Abfahren je Ebene in der Luft
    # erst nach dem Anfahrbogen wird senkrecht eingetaucht
    moves = path.moves
    first_cut = next(i for i, m in enumerate(moves) if isinstance(m, Linear) and m.z < top)
    before = moves[first_cut - 1]
    assert isinstance(moves[first_cut], Linear)
    assert (moves[first_cut].x, moves[first_cut].y) == (before.x, before.y)
    assert any(isinstance(m, ArcXY) for m in moves[:first_cut])


def test_ctrl_right_click_opens_pie_menu(window: MainWindow, qtbot: QtBot) -> None:
    window.tabs.setCurrentIndex(window.tabs.indexOf(window.draw_page)
                                if window.tabs.indexOf(window.draw_page) >= 0 else 0)
    seen: list[QPoint] = []
    window.canvas.pie_requested.connect(seen.append)
    qtbot.mouseClick(window.canvas, Qt.MouseButton.RightButton,
                     Qt.KeyboardModifier.ControlModifier, QPoint(100, 100))
    assert seen
    menu = window.pie_menu
    titles = menu.titles
    assert "Geometrie" in titles and "NC-Pfade" in titles
    geo = titles.index("Geometrie")
    c = menu.sector_center(geo)
    assert menu.sector_at(QPointF(c)) == geo
    menu.hovered.emit(geo)
    line = window.draw_page.tool_actions["line_2p"]
    assert line in menu.actions_shown()
    # Befehle liegen außen rundherum; dort wechselt der Reiter nicht (Erik, Video 6)
    k = menu.actions_shown().index(line)
    centre = menu.item_center(k)
    assert menu.sector_at(centre) == -1 and menu.item_at(centre) == k
    seen_actions: list[bool] = []
    line.triggered.connect(lambda *_: seen_actions.append(True))
    menu.trigger(k)
    assert seen_actions and not menu.isVisible()
    window.draw_page.escape()
    menu = window.open_pie_menu(QPoint(300, 300))
    menu.hovered.emit(menu.titles.index("Datei"))
    assert window.save_action in menu.actions_shown()
    menu.close()


def test_project_window_and_stock_color(window: MainWindow, tmp_path: Path) -> None:
    from openmill.io.project_file import load_project, save_project

    window.show_machine()
    assert window.project_window.isVisible() and not window.project_window.isModal()
    window.project_page.set_color("#3080c0")
    assert window.project.stock.color == "#3080c0"
    assert window.canvas.stock_color.name() == "#3080c0"
    path = tmp_path / "farbe.omp"
    save_project(path, window.project)
    assert load_project(path).stock.color == "#3080c0"
    window.project_window.close()
