"""M7.4: Bearbeitungen in der Seitenleiste und im Einstellfenster (ab 0.9.2 mit Reitern)."""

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
from openmill.ui.dialogs.operation_dialog import OperationDialog
from openmill.ui.main_window import MainWindow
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
    w.canvas.set_selection({sq.id})
    op = w.new_operation(kind)
    assert op is not None
    w.operation_dialog.close()
    return op.id


def test_side_panel_tabs(window: MainWindow) -> None:
    assert window.dock_side.widget() is window.side_tabs
    tabs = [window.side_tabs.tabToolTip(i) for i in range(window.side_tabs.count())]
    assert tabs == [texts.DOCK_LAYERS, texts.DOCK_TEMPLATES, texts.DOCK_OPERATIONS,
                    texts.DOCK_SIM]
    assert all(not window.side_tabs.tabIcon(i).isNull()
               for i in range(window.side_tabs.count()))


def test_create_pocket_shows_path(window: MainWindow) -> None:
    sq = add_square(window, 20, -80, 60)
    op_id = make_op(window, "pocket", sq)
    model = window.ops_model
    assert model.state(model.find(op_id)) == STATE_OK  # type: ignore[arg-type]
    assert window.canvas.toolpaths and window.canvas.toolpaths[0].op_id == op_id
    assert window.operations_panel.tree.topLevelItemCount() == 1
    assert window.is_modified()
    assert window.ops_model.ops[0].name == texts.OP_DEFAULT_NAME.format(kind="Tasche", n=1)


def test_new_operation_opens_dialog_with_tabs(window: MainWindow) -> None:
    sq = add_square(window, 20, -80, 60)
    window.canvas.set_selection({sq.id})
    window.new_operation("pocket")
    dialog = window.operation_dialog
    assert isinstance(dialog, OperationDialog) and dialog.isVisible()
    assert [dialog.tabs.tabText(i) for i in range(dialog.tabs.count())] == [
        texts.OPD_TAB_GENERAL, texts.OPD_TAB_HEIGHTS, texts.OPD_TAB_DATA, texts.OPD_TAB_TOOL]
    assert dialog.name.text() == texts.OP_DEFAULT_NAME.format(kind="Tasche", n=1)
    dialog.close()


def test_need_selection(window: MainWindow) -> None:
    assert window.new_operation("profile") is None
    assert "Konturen" in window.statusBar().currentMessage()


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
    dialog = window.open_operation_dialog(op_id)
    assert dialog is not None
    dialog.depth_spin.setValue(-4.0)
    dialog.stepdown.setValue(2.0)
    assert dialog.passes.text() == "2"
    dialog.accept()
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


def test_deleted_contour_hides_path_and_auto_update(window: MainWindow, qtbot: QtBot) -> None:
    """Erik (Video 22.12.): Kontur gelöscht → Bahn weg; geändert → Bahn zieht von selbst nach."""
    from openmill.ui.operations_model import STATE_MISSING

    sq = add_square(window, 0, 0, 50)
    op_id = make_op(window, "pocket", sq)
    assert window.canvas.toolpaths
    doc = window.project.document
    doc.remove([sq.id])
    qtbot.waitUntil(lambda: not window.canvas.toolpaths, timeout=2000)
    op = window.ops_model.find(op_id)
    assert op is not None and window.ops_model.state(op) == STATE_MISSING
    assert window.ops_model.program_paths() == []
    doc.undo()
    qtbot.waitUntil(lambda: bool(window.canvas.toolpaths), timeout=2000)
    assert window.ops_model.state(op) == STATE_OK
