"""0.9.2: Menüband mit Reitern wie in alphaCAM (aus Eriks Video), alle Befehle mit Symbol."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from PySide6.QtCore import QSettings, Qt
from PySide6.QtWidgets import QToolBar
from pytestqt.qtbot import QtBot

from openmill.core.construct import rectangle
from openmill.core.vec import Vec2
from openmill.ui import texts
from openmill.ui.icons import ICONS, icon
from openmill.ui.main_window import DRAW_TAB, GCODE_TAB, PROJECT_TAB, TOOLS_TAB, MainWindow
from openmill.ui.snap_bar import ORDER
from openmill.ui.tools.catalog import TOOLS


@pytest.fixture
def window(qtbot: QtBot, tmp_path: Path) -> Iterator[MainWindow]:
    settings = QSettings(str(tmp_path / "e.ini"), QSettings.Format.IniFormat)
    w = MainWindow(settings, data_dir=tmp_path / "daten")
    qtbot.addWidget(w)
    w.show()
    qtbot.waitExposed(w)
    w.ask_before_close = False
    yield w


def test_every_command_has_a_visible_button_with_icon(window: MainWindow) -> None:
    for spec in TOOLS:
        action = window.draw_page.tool_actions[spec.key]
        assert not action.icon().isNull(), spec.key
        assert any(action in bar.actions() for bar in window.toolbars), spec.key
    for name in ORDER:
        assert not window.draw_page.snap_bar.actions_by_name[name].icon().isNull(), name


def test_icon_files_exist() -> None:
    for key in ICONS:
        assert not icon(key).isNull(), key


def test_ribbon_tabs_and_named_groups(window: MainWindow) -> None:
    r = window.ribbon
    assert [r.tabText(i) for i in range(r.count())] == [
        texts.RIBBON_PROJECT, texts.RIBBON_IMAGE, texts.RIBBON_DRAW, texts.RIBBON_MODIFY,
        texts.RIBBON_MILL, texts.RIBBON_VIEW, texts.RIBBON_SIM, texts.RIBBON_GCODE]
    names = [bar.objectName() for bar in window.toolbars]
    assert len(names) == len(set(names)) and all(names)
    assert window.toolBarArea(window.draw_page.snap_bar) == Qt.ToolBarArea.BottomToolBarArea
    assert len(window.findChildren(QToolBar)) >= 10
    assert window.tabs.tabBar().isHidden()


def test_ribbon_switches_page(window: MainWindow) -> None:
    r = window.ribbon
    r.setCurrentIndex(r.index_of("project"))
    assert window.tabs.currentIndex() == PROJECT_TAB
    r.setCurrentIndex(r.index_of("mill"))
    assert window.tabs.currentIndex() == DRAW_TAB
    assert window.side_tabs.currentWidget() is window.templates_panel
    window.nc_actions["tools"].trigger()
    assert window.tabs.currentIndex() == TOOLS_TAB
    window.nc_actions["tools"].trigger()
    assert window.tabs.currentIndex() == DRAW_TAB
    window.tabs.setCurrentIndex(GCODE_TAB)  # z. B. aus einem Programmteil
    assert r.currentIndex() == r.index_of("gcode")


def test_toolbar_button_starts_tool_and_switches_to_drawing(window: MainWindow) -> None:
    window.tabs.setCurrentIndex(PROJECT_TAB)
    window.draw_page.tool_actions["circle_cr"].trigger()
    assert window.tabs.currentIndex() == DRAW_TAB
    assert window.draw_page.current_spec is not None
    assert window.draw_page.current_spec.key == "circle_cr"
    assert window.draw_page.tool_actions["circle_cr"].isChecked()
    window.draw_page.escape()
    assert window.draw_page.select_action.isChecked()


def test_union_button_with_selection_works_at_once(window: MainWindow) -> None:
    doc = window.project.document
    a = rectangle(Vec2(0, 0), Vec2(10, 10), window.draw_page.layer_id)
    b = rectangle(Vec2(5, 0), Vec2(15, 10), window.draw_page.layer_id)
    doc.add(a)
    doc.add(b)
    window.canvas.set_selection({a.id, b.id})
    window.draw_page.tool_actions["union"].trigger()
    assert len(doc.entities) == 1
    assert window.draw_page.select_action.isChecked()


def test_text_under_icons_can_be_switched_off(window: MainWindow) -> None:
    window.text_under_action.setChecked(False)
    assert all(b.toolButtonStyle() == Qt.ToolButtonStyle.ToolButtonIconOnly
               for b in window.toolbars)
    window.text_under_action.setChecked(True)
    assert window.draw_page.toolbars[0].toolButtonStyle() == \
        Qt.ToolButtonStyle.ToolButtonTextUnderIcon


def test_reset_toolbars_shows_hidden_bar(window: MainWindow) -> None:
    window.draw_page.snap_bar.setVisible(False)
    window.reset_toolbars()
    assert window.draw_page.snap_bar.isVisible()


def test_pocket_button_uses_drawing_selection(window: MainWindow) -> None:
    sq = rectangle(Vec2(20, -80), Vec2(70, -30), window.draw_page.layer_id)
    window.project.document.add(sq)
    window.canvas.set_selection({sq.id})
    window.nc_actions["pocket"].trigger()
    assert window.operation_dialog.isVisible()
    window.operation_dialog.close()
    assert len(window.project.operations) == 1
    assert window.project.operations[0].type == "pocket"


def test_background_color_is_saved(window: MainWindow) -> None:
    window.set_background_color("#1f3d1f")
    assert window.canvas.bg_color.name() == "#1f3d1f"
    assert window._settings.value("view/background") == "#1f3d1f"
    window.set_background_color("#ffffff")  # hell: Linien werden dunkel
    assert window.canvas._entity.lightness() < 100
