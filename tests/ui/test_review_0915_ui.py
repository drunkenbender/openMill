"""Code-Durchsicht für 0.9.15: G-Code-Seite und „Projekt einfügen“."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

import pytest
from PySide6.QtCore import QSettings

from openmill.core.construct import rectangle
from openmill.core.vec import Vec2
from openmill.io.project_file import Project, save_project
from openmill.ui.main_window import MainWindow


@pytest.fixture
def window(qtbot, tmp_path: Path) -> Iterator[MainWindow]:  # type: ignore[no-untyped-def]
    settings = QSettings(str(tmp_path / "s.ini"), QSettings.Format.IniFormat)
    w = MainWindow(settings, data_dir=tmp_path / "daten")
    w.ask_before_close = False
    qtbot.addWidget(w)
    w.show()
    yield w


def _pocket(window: MainWindow) -> str:
    r = rectangle(Vec2(20, 20), Vec2(120, 90), "L1")
    window.project.document.add(r)
    window.canvas.set_selection({r.id})
    op = window.new_operation("pocket")
    assert op is not None
    window.operation_dialog.close()
    return op.id


def test_save_uses_current_operations(window: MainWindow, tmp_path: Path,
                                      monkeypatch: pytest.MonkeyPatch) -> None:
    op_id = _pocket(window)
    page = window.gcode_page
    page.generate()
    assert not page.stale
    op = window.ops_model.find(op_id)
    assert op is not None
    window.ops_model.update(replace(op, depth=-7.25))
    assert page.stale
    out = tmp_path / "p.anc"
    monkeypatch.setattr("openmill.ui.gcode_page.QFileDialog.getSaveFileName",
                        lambda *_a, **_k: (str(out), ""))
    page.save_as()
    assert "Z-7.25" in out.read_text()


def test_other_project_forgets_old_program(window: MainWindow) -> None:
    _pocket(window)
    window.project.name = "Teil A"
    window.gcode_page.generate()
    assert window.gcode_page.text and window.gcode_page.name_edit.text() == "Teil A"
    window._set_project(Project(name="Teil B"), None)
    assert window.gcode_page.text == "" and not window.gcode_page.save_button.isEnabled()
    window.gcode_page.generate()
    assert window.gcode_page.name_edit.text() == "Teil B"


def test_insert_project_keeps_depth_and_tool_side(window: MainWindow, tmp_path: Path) -> None:
    other = Project()
    r = rectangle(Vec2(0, 0), Vec2(10, 10), "L1")
    other.document.add(r)
    other.document.set_depth([r.id], 6.0)
    other.document.set_tool_side([r.id], "inside", "conventional")
    path = tmp_path / "o.omp"
    save_project(path, other)
    assert window.insert_project_file(path) == 1
    doc = window.project.document
    new = doc.entities[0].id
    assert doc.depth_of(new) == 6.0
    assert doc.tool_side_of(new) == ("inside", "conventional")
    window.undo()  # ein Schritt
    assert not doc.entities
