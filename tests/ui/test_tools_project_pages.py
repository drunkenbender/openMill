"""M6: Reiter „4 Werkzeuge“ und „1 Projekt & Rohteil“, Maschine, Rohteil-Rahmen."""

import json
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

import pytest
from PySide6.QtCore import QSettings
from pytestqt.qtbot import QtBot

from openmill.cam.tools import Tool
from openmill.core.vec import Vec2
from openmill.ui import texts
from openmill.ui.main_window import PROJECT_TAB, TOOLS_TAB, MainWindow, page_widget
from openmill.ui.tool_preview import tool_outline


@pytest.fixture
def window(qtbot: QtBot, tmp_path: Path) -> Iterator[MainWindow]:
    settings = QSettings(str(tmp_path / "einstellungen.ini"), QSettings.Format.IniFormat)
    w = MainWindow(settings, data_dir=tmp_path / "daten")
    qtbot.addWidget(w)
    w.show()
    qtbot.waitExposed(w)
    w.ask_before_close = False
    yield w


def test_pages_are_in_their_tabs(window: MainWindow) -> None:
    assert window.project_page.window() is window.project_window
    assert window.tabs.widget(PROJECT_TAB) is not window.project_page
    assert page_widget(window.tabs, TOOLS_TAB) is window.tools_page


def test_library_seeded_and_listed(window: MainWindow, tmp_path: Path) -> None:
    assert (tmp_path / "daten" / "tools" / "T01.json").exists()
    page = window.tools_page
    assert page.table.rowCount() == 2
    assert page.current_id == "T01"
    assert page.diameter.value() == 10.0


def test_cutting_result_for_mdf(window: MainWindow) -> None:
    page = window.tools_page
    page.set_material("MDF")
    # vc 350 m/min, d 10 → n = 11141; F = 0,049 · 3 · 11141 = 1638; Eintauchen × 0,3
    assert page.result_label.text() == texts.TOOL_RESULT.format(
        rpm="11141", feed="1638", plunge="491"
    )


def test_edit_and_save_tool(window: MainWindow, tmp_path: Path) -> None:
    page = window.tools_page
    page.diameter.setValue(12.0)
    assert page.dirty and page.save_button.isEnabled()
    assert page.save()
    data = json.loads((tmp_path / "daten" / "tools" / "T01.json").read_text("utf-8"))
    assert data["diameter"] == 12.0
    assert not page.dirty


def test_renumber_conflict_and_move(window: MainWindow, tmp_path: Path) -> None:
    page = window.tools_page
    messages: list[str] = []
    page.message.connect(messages.append)
    page.number.setValue(2)  # T02 gibt es schon
    assert not page.save()
    assert "T2" in messages[-1]
    page.number.setValue(5)
    assert page.save()
    folder = tmp_path / "daten" / "tools"
    assert (folder / "T05.json").exists() and not (folder / "T01.json").exists()
    assert page.current_id == "T05"


def test_new_copy_delete(window: MainWindow, tmp_path: Path) -> None:
    page = window.tools_page
    folder = tmp_path / "daten" / "tools"
    page.new_tool()
    assert page.current_id == "T03" and (folder / "T03.json").exists()
    page.copy_tool()
    assert page.current_id == "T04"
    page.delete_tool(confirm=False)
    assert not (folder / "T04.json").exists()
    assert page.table.rowCount() == 3


def test_rpm_limited_by_machine(window: MainWindow) -> None:
    machine = window.project_page.machine()
    window.project_page.save_machine(replace(machine, max_rpm=10000))
    page = window.tools_page
    page.set_material("MDF")
    assert "S10000" in page.result_label.text()
    assert "Achtung" in page.warning_label.text()


def test_machine_warning_in_status_bar(window: MainWindow, tmp_path: Path) -> None:
    assert window.machine_warning.isVisibleTo(window)
    assert "Höchstdrehzahl" in window.machine_warning.text()
    machine = window.project_page.machine()
    full = replace(machine, travel_x=(0, 1000), travel_y=(0, 600), travel_z=(-200, 0),
                   max_rpm=24000, max_feed=10000, rapid_feed=30000)
    window.project_page.save_machine(full)
    assert not window.machine_warning.isVisibleTo(window)
    data = json.loads((tmp_path / "daten" / "machines" / "haas.json").read_text("utf-8"))
    assert data["max_rpm"] == 24000


def test_stock_frame_follows_fields(window: MainWindow) -> None:
    page = window.project_page
    # Erik (25.12.): Nullpunkt wie an der Maschine links unten
    assert window.canvas.stock_rect == (Vec2(0, 0), Vec2(420, 300))
    page.length.setValue(500.0)
    page.origin.setCurrentIndex(page.origin.findData("top_left"))
    assert window.project.stock.size[0] == 500.0
    assert window.canvas.stock_rect == (Vec2(0, -300), Vec2(500, 0))
    assert window.is_modified()


def test_stock_and_machine_saved_in_project(window: MainWindow, tmp_path: Path) -> None:
    page = window.project_page
    page.thickness.setValue(19.0)
    page.material.setCurrentText("Sperrholz")
    page.name.setText("Shadowboard")
    page._name_edited("Shadowboard")
    target = tmp_path / "projekt.omp"
    assert window.save_to(target)
    assert not window.is_modified()
    window.new_project()
    assert window.project.stock.size[2] == 35.0
    assert window.load(target)
    assert window.project.stock.size[2] == 19.0
    assert window.project.stock.material == "Sperrholz"
    assert page.thickness.value() == 19.0
    assert page.name.text() == "Shadowboard"
    assert window.tools_page.material.currentText() == "Sperrholz"


@pytest.mark.parametrize("kind", ["flat", "ball", "bull", "drill", "vbit"])
def test_tool_outline(kind: str) -> None:
    tool = Tool(type=kind, diameter=8.0, length=60.0, corner_radius=1.0, tip_angle=90.0)
    pts = tool_outline(tool)
    assert max(abs(x) for x, _ in pts) == pytest.approx(4.0)
    assert max(y for _, y in pts) == pytest.approx(60.0)
    assert min(y for _, y in pts) == pytest.approx(0.0)


def test_tools_page_has_done_button(window: MainWindow) -> None:
    """Erik (Video 22.12.): „Wie komme ich hier raus?“ – Fertig-Knopf oben rechts."""
    from PySide6.QtWidgets import QPushButton

    from openmill.ui.main_window import DRAW_TAB, TOOLS_TAB

    window.show_tools()
    assert window.tabs.currentIndex() == TOOLS_TAB
    done = window.tabs.currentWidget().findChild(QPushButton, "page_done")
    assert done is not None and done.isVisible()
    done.click()
    assert window.tabs.currentIndex() == DRAW_TAB
