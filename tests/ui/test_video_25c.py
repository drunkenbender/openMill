"""Eriks viertes Arbeitsvideo vom 25.12.2026: Skalieren-Häkchen in der
Eingabeleiste, Drehwinkel im Uhrzeigersinn, Frässeite per Klick, Vorlagen."""

import json
from collections.abc import Iterator
from pathlib import Path

import pytest
from PySide6.QtCore import QSettings
from pytestqt.qtbot import QtBot

from openmill.cam.templates import load_templates
from openmill.core.construct import rectangle
from openmill.core.entities import Line
from openmill.core.vec import Vec2
from openmill.ui.dialogs.tool_side_dialog import direction_for, sense_for
from openmill.ui.main_window import MainWindow
from openmill.ui.tools.base import PickTool


@pytest.fixture
def window(qtbot: QtBot, tmp_path: Path) -> Iterator[MainWindow]:
    settings = QSettings(str(tmp_path / "e.ini"), QSettings.Format.IniFormat)
    w = MainWindow(settings, data_dir=tmp_path / "daten")
    qtbot.addWidget(w)
    w.show()
    qtbot.waitExposed(w)
    w.ask_before_close = False
    yield w


def test_scale_lock_is_checkbox_in_input_bar(window: MainWindow) -> None:
    dp = window.draw_page
    edit = window.ribbon.pages["edit"]
    shown = [a for g in edit.groups for a in g.actions_shown()]
    assert all(getattr(a, "objectName", lambda: "")() != "scale_locked" for a in shown)
    assert dp.scale_locked.isHidden()
    r = rectangle(Vec2(0, 0), Vec2(10, 10), "L1")
    window.project.document.add(r)
    window.canvas.set_selection({r.id})
    dp.start_tool("scale")
    assert dp.scale_locked.isVisible() and dp.scale_locked.text() == "X/Y verriegeln"
    dp.scale_locked.setChecked(False)  # Befehl startet mit X/Y-Abfrage neu
    tool = window.canvas.tool
    tool.enter_text("0,0")
    assert "X" in tool.prompt()
    dp.escape()
    assert dp.scale_locked.isHidden()


def test_rotate_angle_counts_clockwise(window: MainWindow) -> None:
    doc = window.project.document
    line = Line("l", "L1", Vec2(0, 0), Vec2(10, 0))
    doc.add(line)
    window.canvas.set_selection({"l"})
    window.draw_page.start_tool("rotate")
    tool = window.canvas.tool
    tool.click(Vec2(0, 0))
    assert tool.preview_label(Vec2(0, -10))[1] == "90°"  # nach unten = 90° im UZS
    assert tool.preview_label(Vec2(-10, 0))[1] == "180°"
    assert tool.preview_label(Vec2(0, 10))[1] == "270°"
    tool.enter_text("90")
    moved = doc.find("l")
    assert isinstance(moved, Line) and moved.p2.almost_equal(Vec2(0, -10))


def test_direction_mapping() -> None:
    assert direction_for("outside", "cw") == "climb"
    assert direction_for("inside", "cw") == "conventional"
    for side in ("outside", "inside", "left", "right", "on"):
        for sense in ("cw", "ccw"):
            assert sense_for(side, direction_for(side, sense)) == sense


def test_tool_side_by_click_without_selection(window: MainWindow) -> None:
    doc = window.project.document
    r = rectangle(Vec2(0, 0), Vec2(40, 20), "L1")
    doc.add(r)
    doc.add(Line("o", "L1", Vec2(0, 50), Vec2(40, 50)))
    dialog = window.edit_tool_side()  # nichts gewählt: Fenster öffnet trotzdem
    assert dialog.isVisible() and not dialog.isModal()
    assert isinstance(window.canvas.tool, PickTool)
    dialog.closed_section.side_buttons["inside"].setChecked(True)
    dialog.closed_section.sense_buttons["cw"].setChecked(True)
    dialog.open_section.side_buttons["right"].setChecked(True)
    tool = window.canvas.tool
    tool.click(Vec2(20, 0))
    tool.click(Vec2(20, 50))
    assert doc.tool_side_of(r.id) == ("inside", "conventional")
    assert doc.tool_side_of("o") == ("right", direction_for("right", "cw"))
    # Wechsel: nur die Richtung dreht sich um, die Seite bleibt
    dialog.toggle.setChecked(True)
    dialog.closed_section.side_buttons["outside"].setChecked(True)
    tool.click(Vec2(20, 0))
    assert doc.tool_side_of(r.id) == ("inside", "climb")
    # Schließen beendet das Anklicken
    dialog.close()
    assert window.canvas.tool is None


def test_tool_side_esc_closes_dialog(window: MainWindow) -> None:
    dialog = window.edit_tool_side()
    window.draw_page.escape()
    assert not dialog.isVisible()


def test_template_dialog_simple_values_and_save_as_new(window: MainWindow) -> None:
    name = "Tasche D10 T05 AM0.5"
    dialog = window.template_dialog(name)
    assert dialog.steps_box.isHidden()  # ein Schritt: keine Liste
    assert dialog.kind.currentText() == "Tasche"
    assert dialog.depth_spin.value() == 5 and dialog.leave.value() == 0.5
    dialog.leave.setValue(0.1)
    assert dialog.name.text() == "Tasche D10 T05 AM0.1"  # Name wächst mit
    dialog.accept()
    saved = window.store_dialog_result(name, dialog)
    assert saved is not None and saved.name == "Tasche D10 T05 AM0.1"
    panel = window.templates_panel
    assert panel.template(name) is not None  # alte bleibt
    assert saved.steps[0].op.stock_to_leave == pytest.approx(0.1)
    # eigener Name wächst nicht mit; gleicher Name → „(2)“
    dialog = window.template_dialog(name)
    dialog.name.setText(name)
    dialog.name.textEdited.emit(name)
    dialog.depth_spin.setValue(7)
    assert dialog.name.text() == name
    dialog.accept()
    copy = window.store_dialog_result(name, dialog)
    assert copy is not None and copy.name == name + " (2)"
    # Überschreiben ersetzt
    dialog = window.template_dialog(name)
    dialog.depth_spin.setValue(9)
    dialog.overwrite()
    window.store_dialog_result(name, dialog)
    replaced = panel.template(name) or panel.template("Tasche D10 T09 AM0.5")
    assert replaced is not None and replaced.steps[0].op.depth == -9


def test_old_default_templates_are_migrated(tmp_path: Path, qtbot: QtBot) -> None:
    from openmill.cam.datafiles import default_data_dir
    from openmill.ui.data_store import DataStore

    user = tmp_path / "daten"
    user.mkdir()
    old = json.loads((default_data_dir() / "templates.json").read_text(encoding="utf-8"))
    old["templates"].insert(0, {"name": "Tasche D10 + D06 T03", "group": "Taschen komplett",
                                "steps": old["templates"][0]["steps"]})
    for t in old["templates"]:
        if t["group"] == "Tasche":
            t["group"] = "Schruppen"
            t["name"] = t["name"].replace("Tasche", "Schruppen", 1)
    (user / "templates.json").write_text(json.dumps(old), encoding="utf-8")
    store = DataStore(user)
    groups = {t.group for t in store.templates}
    assert groups == {"Tasche", "Schlichten"}
    assert "Tasche D10 T05 AM0.5" in {t.name for t in load_templates(user / "templates.json")}
