"""M8: Reiter „6 Simulation“ und „7 G-Code ausgeben“."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from PySide6.QtCore import QSettings, Qt
from pytestqt.qtbot import QtBot

from openmill.core.construct import rectangle
from openmill.core.vec import Vec2
from openmill.sim.checks import CheckWarning
from openmill.ui import texts
from openmill.ui.main_window import GCODE_TAB, SIM_TAB, MainWindow, page_widget


@pytest.fixture
def window(qtbot: QtBot, tmp_path: Path) -> Iterator[MainWindow]:
    settings = QSettings(str(tmp_path / "einstellungen.ini"), QSettings.Format.IniFormat)
    w = MainWindow(settings, data_dir=tmp_path / "daten")
    qtbot.addWidget(w)
    w.show()
    qtbot.waitExposed(w)
    w.ask_before_close = False
    yield w


def add_pocket(w: MainWindow, x: float = 20, y: float = -80, size: float = 50) -> str:
    sq = rectangle(Vec2(x, y), Vec2(x + size, y + size), w.draw_page.layer_id)
    w.project.document.add(sq)
    w.canvas.set_selection({sq.id})
    op = w.new_operation("pocket")
    assert op is not None
    w.operation_dialog.close()
    return op.id


def test_tabs_exist(window: MainWindow) -> None:
    assert page_widget(window.tabs, SIM_TAB) is window.simulation_page
    assert window.tabs.widget(GCODE_TAB) is window.gcode_page


def test_gcode_tab_generates_in_workshop_format(window: MainWindow, tmp_path: Path) -> None:
    add_pocket(window)
    window.tabs.setCurrentIndex(GCODE_TAB)
    page = window.gcode_page
    lines = page.editor.toPlainText().splitlines()
    assert lines[:3] == ["N10 G53 G71", "N20 G40 G90", "N30 T1 D10"]
    assert lines[-1].endswith("M30")
    assert page.save_button.isEnabled()
    assert "Laufzeit" in page.info.text()
    assert page.save_to(tmp_path / "teil")
    data = (tmp_path / "teil.anc").read_bytes()
    assert data.startswith(b"N10 G53 G71\r\nN20 G40 G90\r\n")


def test_gcode_tab_without_operations(window: MainWindow) -> None:
    window.tabs.setCurrentIndex(GCODE_TAB)
    assert window.gcode_page.info.text() == texts.GC_NO_OPS
    assert not window.gcode_page.save_button.isEnabled()
    # Maschine hat noch keine Werte → Hinweis
    assert "Maschine" in window.gcode_page.hints.item(0).text()


def test_new_operation_marks_gcode_stale(window: MainWindow) -> None:
    window.tabs.setCurrentIndex(GCODE_TAB)
    assert window.gcode_page.text == ""
    window.tabs.setCurrentIndex(0)
    add_pocket(window)
    assert window.gcode_page.stale
    window.tabs.setCurrentIndex(GCODE_TAB)
    assert window.gcode_page.text.startswith("N10")


def test_simulation_tab_removes_material(window: MainWindow) -> None:
    add_pocket(window)
    window.project.stock = window.project.stock  # Rohteil wie im Projekt (Standard 420×300×35)
    window.tabs.setCurrentIndex(SIM_TAB)
    page = window.simulation_page
    assert page.sim is not None and page.sim.done
    assert page.sim.hm.z.min() == pytest.approx(window.project.operations[0].depth)
    assert texts.SIM_RUNTIME.split("{")[0] in page.runtime_label.text()
    page.rewind()
    assert page.sim.hm.z.min() == pytest.approx(0.0)
    page.single_step()
    assert page.sim.index > 0
    page.to_end()
    assert page.sim.done
    assert page.line_label.text().startswith("Zeile")


def test_play_and_pause(window: MainWindow, qtbot: QtBot) -> None:
    add_pocket(window)
    window.tabs.setCurrentIndex(SIM_TAB)
    page = window.simulation_page
    page.rewind()
    page.speed.setValue(1)
    page.toggle_play()
    assert page.play_button.text() == texts.SIM_PAUSE
    qtbot.waitUntil(lambda: page.sim is not None and page.sim.index > 0, timeout=3000)
    page.toggle_play()
    assert page.play_button.text() == texts.SIM_START
    assert not page.timer.isActive()


def test_simulate_button_on_gcode_tab(window: MainWindow) -> None:
    add_pocket(window)
    window.tabs.setCurrentIndex(GCODE_TAB)
    window.gcode_page.sim_button.click()
    assert window.tabs.currentIndex() == SIM_TAB
    assert window.simulation_page.program.moves


def test_open_file_with_problem_and_click_warning(window: MainWindow, tmp_path: Path) -> None:
    path = tmp_path / "fehler.anc"
    path.write_bytes(
        b"N10 G53 G71\r\nN20 T1 D10\r\nN30 M03 S11000\r\nN40 G00 Z10\r\n"
        b"N50 G00 X50 Y-50\r\nN60 G00 Z-3\r\nN70 G00 X120\r\nN80 G00 Z10\r\nN90 M30\r\n"
    )
    page = window.simulation_page
    page.load_file(path)
    window.tabs.setCurrentIndex(SIM_TAB)
    assert "fehler.anc" in page.source_label.text()
    assert not page.stale  # Datei bleibt, auch wenn sich Bearbeitungen ändern
    items = [page.checks.item(i) for i in range(page.checks.count())]
    rapid = [it for it in items if isinstance(it.data(Qt.ItemDataRole.UserRole), CheckWarning)
             and it.data(Qt.ItemDataRole.UserRole).kind == "rapid"]
    assert rapid and rapid[0].text().startswith("Zeile 6")
    page._check_clicked(rapid[0])
    assert page.view.mark is not None
    w = rapid[0].data(Qt.ItemDataRole.UserRole)
    assert page.sim is not None and page.sim.index == w.index + 1


def test_tool_change_numbers_from_tool_library(window: MainWindow) -> None:
    page = window.simulation_page
    tools = page.tools_by_number()
    assert tools[1].diameter == 10.0 and tools[2].diameter == 6.0
    assert tools[1].offset_number == 10 and tools[2].offset_number == 6


def test_3d_view_shows_pocket(window: MainWindow) -> None:
    add_pocket(window)
    window.nc_actions["view3d"].trigger()
    page = window.simulation_page
    if page.solid is not None:  # mit OpenGL: Volumensimulation
        assert page.views.currentWidget() is page.solid
        assert page.solid.hm is not None
        return
    assert page.views.currentWidget() is page.view3d
    hm = page.view3d.hm
    assert hm is not None and float(hm.z.min()) < hm.top - 1  # Tasche ist tiefer
    page.view3d.repaint()
    assert page.view3d.quads_drawn > 100
