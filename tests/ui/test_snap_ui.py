"""M3.2: Fang-Oberfläche, Tasten F2–F12, Tastenbelegung, relativer Nullpunkt."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from PySide6.QtCore import QPoint, QSettings, Qt
from pytestqt.qtbot import QtBot

from openmill.core.entities import Circle, Line
from openmill.core.snap import SnapMode
from openmill.core.vec import Vec2
from openmill.ui.main_window import MainWindow
from openmill.ui.shortcuts import DEFAULT_KEYS, load_keys
from openmill.ui.view_transform import ViewTransform


def make_settings(tmp_path: Path) -> QSettings:
    return QSettings(str(tmp_path / "einstellungen.ini"), QSettings.Format.IniFormat)


@pytest.fixture
def window(qtbot: QtBot, tmp_path: Path) -> Iterator[MainWindow]:
    w = MainWindow(make_settings(tmp_path))
    qtbot.addWidget(w)
    w.show()
    qtbot.waitExposed(w)
    w.activateWindow()
    w.canvas.view = ViewTransform(w.canvas.width(), w.canvas.height(), 2.0, Vec2(0, 0))
    w.ask_before_close = False
    yield w


def screen(w: MainWindow, x: float, y: float) -> QPoint:
    sx, sy = w.canvas.view.to_screen(Vec2(x, y))
    return QPoint(round(sx), round(sy))


def test_f6_toggles_end_snap(qtbot: QtBot, window: MainWindow) -> None:
    bar = window.draw_page.snap_bar
    assert not bar.is_on("end")
    window.canvas.setFocus()
    qtbot.keyClick(window.canvas, Qt.Key.Key_F6)
    assert bar.is_on("end")
    assert SnapMode.END in bar.modes()
    qtbot.keyClick(window.canvas, Qt.Key.Key_F6)
    assert not bar.is_on("end")


def test_default_keys_alphacam() -> None:
    expected = {"auto": "F2", "ortho": "F3", "grid": "F5", "end": "F6", "middle": "F7",
                "center": "F8", "intersection": "F9", "tangent": "F10",
                "perpendicular": "F11", "parallel": "F12"}
    for name, key in expected.items():
        assert DEFAULT_KEYS[name] == key


def test_rebind_is_saved_and_applied(qtbot: QtBot, window: MainWindow, tmp_path: Path) -> None:
    keys = dict(DEFAULT_KEYS, end="Ctrl+E", middle="F6")
    window.set_shortcuts(keys)
    bar = window.draw_page.snap_bar
    assert bar.actions_by_name["end"].shortcut().toString() == "Ctrl+E"
    window.canvas.setFocus()
    qtbot.keyClick(window.canvas, Qt.Key.Key_F6)
    assert bar.is_on("middle") and not bar.is_on("end")
    # neue Einstellungen-Instanz = nächster Programmstart
    assert load_keys(make_settings(tmp_path))["end"] == "Ctrl+E"


def test_click_snaps_to_end_point(qtbot: QtBot, window: MainWindow) -> None:
    doc = window.project.document
    doc.add(Line("a", "L1", Vec2(0, 0), Vec2(50, 0)))
    window.draw_page.start_tool("line_2p")
    # 2 mm neben dem Endpunkt klicken (4 px < 10 px Fangradius), Auto ist an
    qtbot.mouseMove(window.canvas, screen(window, 52, 1))
    assert window.canvas.snap_result is not None
    assert window.canvas.snap_result.kind == SnapMode.END
    qtbot.mouseClick(window.canvas, Qt.MouseButton.LeftButton, pos=screen(window, 52, 1))
    qtbot.mouseClick(window.canvas, Qt.MouseButton.LeftButton, pos=screen(window, 0, 40))
    new = doc.entities[-1]
    assert isinstance(new, Line) and new.p1 == Vec2(50, 0)
    window.canvas.grab()  # Malen mit Fangsymbol darf nicht abstürzen


def test_center_snap_on_circle(qtbot: QtBot, window: MainWindow) -> None:
    window.project.document.add(Circle("k", "L1", Vec2(20, 20), 10))
    window.draw_page.start_tool("line_2p")
    qtbot.mouseMove(window.canvas, screen(window, 30.5, 20))
    r = window.canvas.snap_result
    assert r is not None and r.kind in (SnapMode.CENTER, SnapMode.END)


def test_ortho_restricts(qtbot: QtBot, window: MainWindow) -> None:
    bar = window.draw_page.snap_bar
    bar.actions_by_name["ortho"].setChecked(True)
    window.draw_page.start_tool("line_2p")
    qtbot.mouseClick(window.canvas, Qt.MouseButton.LeftButton, pos=screen(window, -40, -40))
    qtbot.mouseClick(window.canvas, Qt.MouseButton.LeftButton, pos=screen(window, 30, -35))
    line = window.project.document.entities[-1]
    assert isinstance(line, Line) and line.p2.y == pytest.approx(line.p1.y)


def test_rel_zero_set_and_locked(qtbot: QtBot, window: MainWindow) -> None:
    page = window.draw_page
    page.snap_bar.actions_by_name["auto"].setChecked(False)
    page.pick_rel_zero()
    qtbot.mouseClick(window.canvas, Qt.MouseButton.LeftButton, pos=screen(window, 10, 10))
    assert window.canvas.rel_zero.almost_equal(Vec2(10, 10), 0.6)
    page.set_rel_zero(Vec2(10, 10))
    page.snap_bar.rel_lock_action.setChecked(True)
    page.start_tool("line_2p")
    for text in ("@0,0", "@5,0"):  # beide relativ zum gesperrten Nullpunkt
        page.input.setText(text)
        page.submit()
    line = window.project.document.entities[-1]
    assert isinstance(line, Line)
    assert line.p1 == Vec2(10, 10) and line.p2 == Vec2(15, 10)
