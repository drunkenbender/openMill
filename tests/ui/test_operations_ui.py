"""M7.4: Bearbeitungen in Seitenleiste und Reiter „5 Bearbeitungen“."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from PySide6.QtCore import QSettings, Qt
from pytestqt.qtbot import QtBot

from openmill.cam.toolpath import Rapid
from openmill.core.construct import rectangle
from openmill.core.entities import Polyline
from openmill.core.vec import Vec2
from openmill.ui import texts
from openmill.ui.main_window import OPS_TAB, MainWindow
from openmill.ui.operations_model import STATE_OK, STATE_STALE


@pytest.fixture
def window(qtbot: QtBot, tmp_path: Path) -> Iterator[MainWindow]:
    settings = QSettings(str(tmp_path / "einstellungen.ini"), QSettings.Format.IniFormat)
    w = MainWindow(settings, data_dir=tmp_path / "daten")
    qtbot.addWidget(w)
    w.show()
    qtbot.waitExposed(w)
    w.ask_before_close = False
    yield w


def add_square(w: MainWindow, x: float, y: float, size: float) -> Polyline:
    sq = rectangle(Vec2(x, y), Vec2(x + size, y + size), w.draw_page.layer_id)
    w.project.document.add(sq)
    return sq


def make_op(w: MainWindow, kind: str, sq: Polyline) -> str:
    page = w.operations_page
    page.canvas.set_selection({sq.id})
    op = page.create_op(kind)
    assert op is not None
    return op.id


def test_tab_and_dock(window: MainWindow) -> None:
    assert window.tabs.widget(OPS_TAB) is window.operations_page
    assert window.dock_operations.widget() is window.operations_panel


def test_create_pocket_shows_path(window: MainWindow) -> None:
    sq = add_square(window, 20, -80, 60)
    op_id = make_op(window, "pocket", sq)
    model = window.ops_model
    assert model.state(model.find(op_id)) == STATE_OK  # type: ignore[arg-type]
    assert window.canvas.toolpaths and window.canvas.toolpaths[0].op_id == op_id
    assert window.operations_panel.tree.topLevelItemCount() == 1
    assert window.is_modified()
    assert window.operations_page.name.text() == texts.OP_DEFAULT_NAME.format(kind="Tasche", n=1)


def test_need_selection(window: MainWindow) -> None:
    messages: list[str] = []
    window.operations_page.message.connect(messages.append)
    assert window.operations_page.create_op("profile") is None
    assert "Konturen" in messages[-1]


def test_changed_contour_marks_stale_and_update_recomputes(window: MainWindow) -> None:
    sq = add_square(window, 0, -50, 50)
    op_id = make_op(window, "profile", sq)
    model = window.ops_model
    op = model.find(op_id)
    assert op is not None
    moved = rectangle(Vec2(0, -60), Vec2(60, 0), sq.layer)
    window.project.document.replace([sq.id], [Polyline(sq.id, sq.layer, moved.vertices, True)])
    assert model.state(op) == STATE_STALE
    group = window.operations_panel.tree.topLevelItem(0)
    assert group is not None and group.child(0).text(1) == texts.OP_STATE_STALE  # type: ignore[union-attr]
    model.compute(op_id)
    assert model.state(op) == STATE_OK


def test_unchecked_operation_is_left_out(window: MainWindow, qtbot: QtBot) -> None:
    a = add_square(window, 0, -50, 50)
    b = add_square(window, 100, -50, 50)
    first = make_op(window, "pocket", a)
    second = make_op(window, "profile", b)
    assert [p.op_id for p in window.ops_model.program_paths()] == [first, second]
    group = window.operations_panel.tree.topLevelItem(0)
    assert group is not None
    item = group.child(0)
    assert item is not None
    item.setCheckState(0, Qt.CheckState.Unchecked)  # Haken aus
    qtbot.waitUntil(lambda: not window.ops_model.ops[0].enabled)
    assert [p.op_id for p in window.ops_model.program_paths()] == [second]
    assert [p.op_id for p in window.canvas.toolpaths] == [second]


def test_form_apply_changes_depth(window: MainWindow) -> None:
    sq = add_square(window, 0, -50, 50)
    op_id = make_op(window, "pocket", sq)
    page = window.operations_page
    page.depth_spin.setValue(-4.0)
    page.stepdown.setValue(2.0)
    page.apply()
    path = window.ops_model.paths[op_id]
    cut = [m.z for m in path.motions() if not isinstance(m, Rapid)]
    assert min(cut) == pytest.approx(-4.0)
    assert -2.0 in [round(z, 6) for z in cut]


def test_order_copy_delete(window: MainWindow) -> None:
    sq = add_square(window, 0, -50, 50)
    outer = make_op(window, "profile", sq)
    inner = make_op(window, "pocket", sq)
    model = window.ops_model
    model.auto_order()
    assert [o.id for o in model.ops] == [inner, outer]  # Tasche vor Außenkontur
    model.move(outer, -1)
    assert [o.id for o in model.ops] == [outer, inner]
    dup = model.copy(inner)
    assert dup is not None and len(model.ops) == 3
    model.remove(dup.id)
    assert len(model.ops) == 2


def test_operations_saved_in_project(window: MainWindow, tmp_path: Path) -> None:
    sq = add_square(window, 0, -50, 50)
    op_id = make_op(window, "pocket", sq)
    target = tmp_path / "p.omp"
    assert window.save_to(target)
    window.new_project()
    assert window.ops_model.ops == []
    assert window.load(target)
    op = window.ops_model.find(op_id)
    assert op is not None and op.geometry == (sq.id,)
    assert window.ops_model.program_paths()[0].op_id == op_id
