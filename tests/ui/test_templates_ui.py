"""Vorlagen-Liste links: anwenden, öffnen und bearbeiten (wie die Styles in alphaCAM)."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from PySide6.QtCore import QSettings
from pytestqt.qtbot import QtBot

from openmill.core.construct import rectangle
from openmill.core.vec import Vec2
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


def square(w: MainWindow) -> str:
    sq = rectangle(Vec2(20, -80), Vec2(80, -30), w.draw_page.layer_id)
    w.project.document.add(sq)
    return sq.id


def test_templates_listed_and_searchable(window: MainWindow) -> None:
    panel = window.templates_panel
    assert panel.tree.topLevelItemCount() == 2  # Tasche, Schlichten
    panel.search.setText("d06 t07")
    names = [panel.tree.topLevelItem(i).child(k).text(0)  # type: ignore[union-attr]
             for i in range(panel.tree.topLevelItemCount())
             for k in range(panel.tree.topLevelItem(i).childCount())]  # type: ignore[union-attr]
    assert "Schlichten D06 T07" in names and all("D06" in n for n in names)


def test_apply_template_creates_operations(window: MainWindow) -> None:
    sq = square(window)
    window.canvas.set_selection({sq})
    panel = window.templates_panel
    panel.select("Tasche D10 T20 AM0.5")
    panel.apply_button.click()
    panel.select("Schlichten D06 T20")
    panel.apply_button.click()
    ops = window.project.operations
    assert [o.type for o in ops] == ["pocket", "profile"]
    assert [o.tool for o in ops] == ["T01", "T02"]
    assert all(o.geometry == (sq,) and o.depth == -20 for o in ops)
    assert all(o.id in window.ops_model.paths for o in ops)  # gleich berechnet
    assert window.is_modified()


def test_apply_without_selection_explains(window: MainWindow) -> None:
    template = window.templates_panel.template("Schlichten D06 T07")
    assert template is not None
    assert window.apply_template(template) == []
    assert "Konturen" in window.statusBar().currentMessage()


def test_save_operation_as_template(window: MainWindow) -> None:
    sq = square(window)
    window.canvas.set_selection({sq})
    op = window.new_operation("pocket")
    window.operation_dialog.close()
    assert op is not None
    window.operations_panel.select(op.id)
    template = window.save_template("Meine Tasche")
    assert template is not None and template.group == "Eigene"
    assert window.store.templates[-1].name == "Meine Tasche"
    assert (window.store.dir / "templates.json").read_text(encoding="utf-8").count(
        "Meine Tasche") == 1
    window.store.remove_template("Meine Tasche")
    assert all(t.name != "Meine Tasche" for t in window.store.templates)


def test_open_edit_and_rename_template(window: MainWindow) -> None:
    """Erik (24.12.): Vorlagen (Styles) öffnen, ändern und anwenden."""
    from dataclasses import replace

    from openmill.cam.templates import TemplateStep

    panel = window.templates_panel
    dialog = window.template_dialog("Schlichten D06 T07")
    assert dialog.list.count() == 1 and "Ø6" in dialog.list.item(0).text()  # type: ignore[union-attr]
    # Schritt ändern (wie nach OK im Bearbeitungsfenster) und zweiten Schritt anlegen
    step = dialog.steps[0]
    dialog.steps[0] = TemplateStep(step.tool_diameter, replace(step.op, depth=-9))
    dialog.steps.append(dialog.new_step("pocket"))
    dialog.move_step(0)
    dialog.name.setText("Mein Style D06 T09")
    dialog.accept()
    assert dialog.template is not None
    window.store_template("Schlichten D06 T07", dialog.template)
    assert panel.template("Schlichten D06 T07") is None
    mine = panel.template("Mein Style D06 T09")
    assert mine is not None and len(mine.steps) == 2 and mine.steps[0].op.depth == -9
    assert mine.steps[1].op.direction == "conventional"
    # Anwenden auf eine Kontur
    sq = square(window)
    window.canvas.set_selection({sq})
    ops = window.apply_template(mine)
    assert len(ops) == 2 and ops[0].depth == -9


def test_new_and_copy_template(window: MainWindow) -> None:
    dialog = window.template_dialog(None)
    dialog.name.setText("")
    dialog.accept()  # ohne Namen: bleibt offen (Hinweis), kein Ergebnis
    assert dialog.template is None
    copy = window.copy_template("Schlichten D06 T07")
    assert copy is not None and copy.name == "Schlichten D06 T07 (Kopie)"
    assert window.templates_panel.template(copy.name) is not None


def test_step_dialog_in_template_mode_hides_contours(window: MainWindow) -> None:
    from openmill.ui.dialogs.operation_dialog import OperationDialog

    dialog = window.template_dialog("Schlichten D06 T07")
    op = dialog._op_for(dialog.steps[0])
    step_dialog = OperationDialog(op, window.ops_model, template_mode=True)
    assert step_dialog.geometry_label.isHidden()
    step_dialog.depth_spin.setValue(-11)
    step_dialog.apply()
    assert step_dialog.op.depth == -11 and window.project.operations == []
    assert "Kontur" not in step_dialog.warnings.text()
