"""Eriks drittes Arbeitsvideo vom 25.12.2026: Eingabeleiste, Drehen mit Winkel,
Spiegeln/Kopieren als Aufklappmenü, Skalieren X/Y, Frässeite."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from PySide6.QtCore import QSettings
from pytestqt.qtbot import QtBot

from openmill.cam.operations import Operation
from openmill.cam.profile import profile_paths
from openmill.core.construct import rectangle
from openmill.core.entities import Line, Polyline
from openmill.core.vec import Vec2
from openmill.io.project_file import load_project, save_project
from openmill.ui.canvas import tool_side_marker
from openmill.ui.draw_page import PROMPT_WIDTH
from openmill.ui.main_window import MainWindow
from openmill.ui.tools.edit_catalog import soft_snap_angle


@pytest.fixture
def window(qtbot: QtBot, tmp_path: Path) -> Iterator[MainWindow]:
    settings = QSettings(str(tmp_path / "e.ini"), QSettings.Format.IniFormat)
    w = MainWindow(settings, data_dir=tmp_path / "daten")
    qtbot.addWidget(w)
    w.show()
    qtbot.waitExposed(w)
    w.ask_before_close = False
    yield w


def test_input_bar_fixed_and_prompt_in_field(window: MainWindow) -> None:
    dp = window.draw_page
    assert dp.prompt_label.width() == PROMPT_WIDTH
    assert "Auswählen" in dp.prompt_label.text()
    window.project.document.add(rectangle(Vec2(0, 0), Vec2(10, 10), "L1"))
    window.canvas.set_selection({window.project.document.entities[0].id})
    dp.start_tool("scale")
    assert "Skalieren" in dp.prompt_label.text()
    assert "Basispunkt" in dp.input.placeholderText()
    dp.escape()


def test_window_can_shrink(window: MainWindow) -> None:
    assert window.minimumSizeHint().width() <= 1200


def test_soft_angle_snap() -> None:
    assert soft_snap_angle(43) == 45
    assert soft_snap_angle(-2) == 0
    assert soft_snap_angle(30) == 30
    assert soft_snap_angle(272) == 270


def test_rotate_shows_guides_and_angle(window: MainWindow) -> None:
    doc = window.project.document
    r = rectangle(Vec2(0, 0), Vec2(40, 20), "L1")
    doc.add(r)
    window.canvas.set_selection({r.id})
    dp = window.draw_page
    dp.start_tool("rotate")
    tool = window.canvas.tool
    tool.click(Vec2(0, 0))
    preview = tool.preview(Vec2(10, -9.2))  # ~42,6° im Uhrzeigersinn → rastet auf 45°
    guides = [e for e in preview if e.id.startswith("hilfe")]
    assert len(guides) == 3
    assert tool.preview_label(Vec2(10, -9.2))[1] == "45°"
    tool.click(Vec2(10, -9.2))
    moved = doc.entities[0]
    assert isinstance(moved, Polyline)
    p = moved.vertices[1][0]  # (40, 0) um 45° im Uhrzeigersinn gedreht
    assert p.distance_to(Vec2.from_polar(40, -45)) < 1e-6
    dp.escape()


def test_ribbon_menus_and_select_on_edit_page(window: MainWindow) -> None:
    edit = window.ribbon.pages["edit"]
    shown = [a for g in edit.groups for a in g.actions_shown()]
    ta = window.draw_page.tool_actions
    for key in ("copy", "array", "mirror", "mirror_copy"):
        assert ta[key] in shown
    assert window.draw_page.select_action in shown
    geo = window.ribbon.pages["geometry"]
    assert window.draw_page.select_action not in [a for g in geo.groups
                                                  for a in g.actions_shown()]


def test_scale_unlocked_asks_x_then_y(window: MainWindow) -> None:
    doc = window.project.document
    r = rectangle(Vec2(0, 0), Vec2(10, 10), "L1")
    doc.add(r)
    dp = window.draw_page
    dp.scale_locked.setChecked(False)
    window.canvas.set_selection({r.id})
    dp.start_tool("scale")
    tool = window.canvas.tool
    tool.enter_text("0,0")
    assert tool.preview(Vec2(50, 50)) == []  # keine Gummilinie
    assert "X" in tool.prompt()
    tool.enter_text("2")
    assert "Y" in tool.prompt()
    tool.enter_text("3")
    e = doc.entities[0]
    assert isinstance(e, Polyline)
    xs = [v[0].x for v in e.vertices]
    ys = [v[0].y for v in e.vertices]
    assert max(xs) == pytest.approx(20) and max(ys) == pytest.approx(30)
    dp.escape()


def test_tool_side_set_saved_and_used(window: MainWindow, tmp_path: Path) -> None:
    doc = window.project.document
    r = rectangle(Vec2(20, 20), Vec2(80, 60), "L1")
    doc.add(r)
    window.canvas.set_selection({r.id})
    window.apply_tool_side("outside", "climb")
    assert doc.tool_side_of(r.id) == ("outside", "climb")
    op = window.new_operation("profile")
    assert op is not None
    window.operation_dialog.close()
    made = window.ops_model.find(op.id)
    assert made is not None and made.side == "outside" and made.direction == "climb"
    window.canvas.grab()  # Pfeil zeichnen ohne Fehler
    path = tmp_path / "s.omp"
    save_project(path, window.project)
    assert load_project(path).document.tool_side_of(r.id) == ("outside", "climb")
    window.apply_tool_side("inside", "conventional")  # Bearbeitung zieht mit
    made = window.ops_model.find(op.id)
    assert made is not None and made.side == "inside"


def test_tool_side_marker_points_outside_cw() -> None:
    r = rectangle(Vec2(0, 0), Vec2(100, 10), "L1")  # längste Seite unten/oben
    mid, travel, normal = tool_side_marker(r, "outside", "climb")
    # außen + Gleichlauf = im Uhrzeigersinn; Normale zeigt aus dem Rechteck heraus
    outside_point = mid + normal * 5
    assert not (0 < outside_point.y < 10)
    line = Line("l", "L1", Vec2(0, 0), Vec2(10, 0))
    mid, travel, normal = tool_side_marker(line, "left", "climb")
    assert normal.y > 0 and travel.x > 0


def test_open_line_left_right_offset() -> None:
    from openmill.cam.tools import Tool

    line = Polyline("p", "L1", ((Vec2(0, 0), 0.0), (Vec2(50, 0), 0.0)), False)
    tool = Tool(id="T1", number=1, name="t", diameter=6.0)
    for side, y in (("left", 3.0), ("right", -3.0)):
        op = Operation(id="o", name="o", side=side, geometry=("p",))
        paths, warnings = profile_paths(op, [line], tool)
        segs, closed = paths[0]
        assert not closed and not warnings
        assert all(abs(s.start.y - y) < 1e-9 for s in segs)
