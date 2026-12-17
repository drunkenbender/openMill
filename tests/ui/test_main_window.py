"""M0.2: Hauptfenster."""

from pathlib import Path

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QDockWidget
from pytestqt.qtbot import QtBot

from openmill.ui import texts
from openmill.ui.main_window import MainWindow


def make_settings(tmp_path: Path) -> QSettings:
    return QSettings(str(tmp_path / "einstellungen.ini"), QSettings.Format.IniFormat)


def test_window_opens_with_seven_tabs(qtbot: QtBot, tmp_path: Path) -> None:
    window = MainWindow(make_settings(tmp_path))
    qtbot.addWidget(window)
    window.show()
    assert window.isVisible()
    assert window.tabs.count() == 7
    assert window.tabs.tabText(0) == "1 Projekt && Rohteil"
    assert window.tabs.tabText(6) == "7 G-Code ausgeben"
    assert window.windowTitle() == texts.WINDOW_TITLE
    assert len(window.findChildren(QDockWidget)) == 3
    assert window.statusBar().currentMessage() == texts.STATUS_READY


def test_geometry_is_saved_and_restored(qtbot: QtBot, tmp_path: Path) -> None:
    settings = make_settings(tmp_path)
    first = MainWindow(settings)
    qtbot.addWidget(first)
    first.show()
    first.resize(900, 650)
    first.close()  # speichert in closeEvent

    second = MainWindow(make_settings(tmp_path))
    qtbot.addWidget(second)
    second.show()
    assert second.size().width() == 900
    assert second.size().height() == 650
