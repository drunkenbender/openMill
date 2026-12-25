"""0.9.3: Datei-Seite mit zuletzt verwendeten Dateien, Vorschau und Info."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from PySide6.QtCore import QSettings
from pytestqt.qtbot import QtBot

from openmill.core.construct import rectangle
from openmill.core.vec import Vec2
from openmill.ui import texts
from openmill.ui.backstage import add_recent, pinned, recent_files, set_pinned
from openmill.ui.main_window import BACKSTAGE_TAB, DRAW_TAB, EXAMPLE_PROJECT, MainWindow


@pytest.fixture
def window(qtbot: QtBot, tmp_path: Path) -> Iterator[MainWindow]:
    settings = QSettings(str(tmp_path / "e.ini"), QSettings.Format.IniFormat)
    w = MainWindow(settings, data_dir=tmp_path / "daten")
    qtbot.addWidget(w)
    w.show()
    qtbot.waitExposed(w)
    w.ask_before_close = False
    yield w


def test_recent_list_order_limit_and_pins(tmp_path: Path) -> None:
    s = QSettings(str(tmp_path / "r.ini"), QSettings.Format.IniFormat)
    for i in range(5):
        add_recent(s, tmp_path / f"{i}.omp", limit=3)
    assert recent_files(s) == [str(tmp_path / f"{i}.omp") for i in (4, 3, 2)]
    set_pinned(s, str(tmp_path / "2.omp"), True)
    add_recent(s, tmp_path / "5.omp", limit=3)
    add_recent(s, tmp_path / "6.omp", limit=3)
    files = recent_files(s)
    assert files[0] == str(tmp_path / "2.omp")  # angeheftet: oben und bleibt
    assert str(tmp_path / "6.omp") in files
    assert pinned(s) == [str(tmp_path / "2.omp")]


def test_save_and_open_fill_recent_list(window: MainWindow, tmp_path: Path) -> None:
    doc = window.project.document
    doc.add(rectangle(Vec2(0, 0), Vec2(40, 20), doc.layers[0].id))
    path = tmp_path / "teil.omp"
    assert window.save_to(path)
    window.show_backstage()
    assert window.tabs.currentIndex() == BACKSTAGE_TAB
    lst = window.backstage.recent_list
    assert lst.count() == 1
    pm, info = window.backstage.describe(str(path))
    assert not pm.isNull()
    assert "teil.omp" in info and "Elemente: 1" in info
    window.backstage._hover(lst.item(0))
    assert window.backstage.preview.pixmap() is not None
    window.backstage._clicked(lst.item(0))
    assert window.tabs.currentIndex() == DRAW_TAB
    assert window.path == path


def test_info_panel_and_insert_project(window: MainWindow) -> None:
    window.show_backstage()
    window.backstage.show_panel("info")
    assert texts.UNTITLED in window.backstage.info_label.text()
    count = window.insert_project_file(EXAMPLE_PROJECT)
    assert count > 0
    assert len(window.project.document.entities) == count
    window.project.document.undo()
    assert not window.project.document.entities
