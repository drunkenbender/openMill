"""0.9.3: Menüband nach Eriks Liste (Datei, Projekt, Bearbeiten, Ansicht, Geometrie, NC-Pfade)."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from PySide6.QtCore import QPoint, QSettings, Qt
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication
from pytestqt.qtbot import QtBot

from openmill.core.construct import rectangle
from openmill.core.entities import Line
from openmill.core.vec import Vec2
from openmill.ui import texts
from openmill.ui.icons import ICONS, icon, is_dark
from openmill.ui.main_window import (
    BACKSTAGE_TAB,
    DRAW_TAB,
    GCODE_TAB,
    PROJECT_TAB,
    SIM_TAB,
    TOOLS_TAB,
    VECTORIZE_TAB,
    MainWindow,
)
from openmill.ui.ribbon import BUTTON_MIN_W, ICON, BigButton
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


def test_every_command_is_in_the_ribbon_with_icon(window: MainWindow) -> None:
    shown = window.ribbon.all_actions()
    for spec in TOOLS:
        action = window.draw_page.tool_actions[spec.key]
        assert not action.icon().isNull(), spec.key
        assert action in shown, spec.key
    for name in ORDER:
        assert not window.draw_page.snap_bar.actions_by_name[name].icon().isNull(), name


def test_icon_files_exist() -> None:
    for key in ICONS:
        assert not icon(key).isNull(), key


def test_ribbon_tabs_like_eriks_list(window: MainWindow) -> None:
    r = window.ribbon
    assert [r.tabText(i) for i in range(r.count())] == [
        texts.RIBBON_FILE, texts.RIBBON_PROJECT, texts.RIBBON_GEOMETRY, texts.RIBBON_EDIT,
        texts.RIBBON_VIEW, texts.RIBBON_NC]
    names = [g.objectName() for g in r.all_groups()]
    assert len(names) == len(set(names)) and all(names)
    assert all(g.label.text() for g in r.all_groups())  # jede Gruppe hat eine Überschrift
    assert window.toolBarArea(window.draw_page.snap_bar) == Qt.ToolBarArea.BottomToolBarArea
    assert window.tabs.tabBar().isHidden()
    for b in r.big_buttons():
        assert b.iconSize().width() == ICON
        assert b.sizeHint().width() >= BUTTON_MIN_W
        widest = max(b.fontMetrics().horizontalAdvance(t) for t in b.text().split("\n"))
        assert b.width() >= widest  # nichts abgekürzt


def test_ribbon_switches_page(window: MainWindow) -> None:
    r = window.ribbon
    window.nc_actions["machine"].trigger()  # eigenes Fenster (Erik, Video 6)
    assert window.project_window.isVisible()
    window.nc_actions["machine"].trigger()
    assert not window.project_window.isVisible()
    r.setCurrentIndex(r.index_of("nc"))
    window.nc_actions["tools"].trigger()
    assert window.tabs.currentIndex() == TOOLS_TAB
    window.nc_actions["tools"].trigger()
    assert window.tabs.currentIndex() == DRAW_TAB
    window.nc_actions["vectorize"].trigger()
    assert window.tabs.currentIndex() == VECTORIZE_TAB
    r.tabBarClicked.emit(r.index_of("geometry"))
    assert window.tabs.currentIndex() == DRAW_TAB
    window.tabs.setCurrentIndex(GCODE_TAB)  # z. B. aus einem Programmteil
    assert r.currentIndex() == r.index_of("project")


def test_variants_button_shows_last_used(window: MainWindow) -> None:
    group = next(g for g in window.ribbon.all_groups() if g.objectName() == "grp_circles")
    button = group.buttons[0]
    assert button.menu() is not None and len(button.menu().actions()) == 6
    window.draw_page.tool_actions["circle_3p"].trigger()
    assert button.defaultAction() is window.draw_page.tool_actions["circle_3p"]
    window.draw_page.escape()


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
    # Erik (22.12.): Befehl bleibt aktiv für die nächsten Elemente
    assert window.canvas.tool is not None
    assert window.draw_page.tool_actions["union"].isChecked()
    window.draw_page.escape()
    assert window.draw_page.select_action.isChecked()


def test_text_under_icons_can_be_switched_off(window: MainWindow) -> None:
    window.text_under_action.setChecked(False)
    assert all(b.toolButtonStyle() == Qt.ToolButtonStyle.ToolButtonIconOnly
               for b in window.ribbon.big_buttons())
    window.text_under_action.setChecked(True)
    assert all(b.toolButtonStyle() == Qt.ToolButtonStyle.ToolButtonTextUnderIcon
               for b in window.ribbon.big_buttons())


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


def test_background_color_and_gradient_are_saved(window: MainWindow) -> None:
    window.set_background_color("#1f3d1f")
    assert window.canvas.bg_color.name() == "#1f3d1f"
    assert window._settings.value("view/background") == "#1f3d1f"
    window.set_background_color("#ffffff")  # hell: Linien werden dunkel
    assert window.canvas._entity.lightness() < 100
    assert window.gradient_action.isChecked()
    window.gradient_action.trigger()  # ausschalten
    assert not window.canvas.gradient
    assert str(window._settings.value("view/gradient")).lower() == "false"


def test_status_bar_snap_buttons_follow_snap_bar(window: MainWindow) -> None:
    snaps = window.draw_page.snap_bar.actions_by_name
    window.status_buttons["ortho"].setChecked(True)
    assert snaps["ortho"].isChecked()
    snaps["grid"].setChecked(True)
    assert window.status_buttons["grid"].isChecked()


def test_simulation_lives_in_side_panel(window: MainWindow) -> None:
    window.nc_actions["simulation"].trigger()
    assert window.side_tabs.currentWidget() is window.sim_side
    assert window.tabs.currentIndex() == SIM_TAB
    assert window.simulation_page.panel.isVisibleTo(window)
    window.side_tabs.setCurrentIndex(0)  # Ebenen → zurück zur Zeichnung
    assert window.tabs.currentIndex() == DRAW_TAB


def test_simulation_transparency_slider(window: MainWindow) -> None:
    page = window.simulation_page
    page.alpha["stock"].setValue(100)
    assert page.view.alpha["stock"] == 0.0


def test_icons_turn_light_in_dark_theme(qtbot: QtBot) -> None:
    app = QApplication.instance()
    assert isinstance(app, QApplication)
    old = app.palette()

    def black_pixels(key: str) -> int:
        img = icon(key).pixmap(32, 32).toImage()
        cols = [QColor.fromRgba(img.pixel(x, y)) for x in range(32) for y in range(32)]
        return sum(1 for c in cols if c.alpha() > 200 and c.lightness() < 30)

    try:
        assert not is_dark()
        assert black_pixels("zoom_in") > 20  # schwarze Linien
        pal = QPalette(old)
        pal.setColor(QPalette.ColorRole.Window, QColor("#202124"))
        app.setPalette(pal)
        assert is_dark()
        assert black_pixels("zoom_in") == 0  # Linien sind jetzt hell
    finally:
        app.setPalette(old)


def test_backstage_page_and_back(window: MainWindow) -> None:
    r = window.ribbon
    r.setCurrentIndex(r.index_of("file"))
    assert window.tabs.currentIndex() == BACKSTAGE_TAB
    assert window.dock_side.isHidden()
    window.backstage.back_requested.emit()
    assert window.tabs.currentIndex() == DRAW_TAB
    assert not window.dock_side.isHidden()
    assert r.currentIndex() == r.index_of("project")


def test_hover_highlights_entity_under_cursor(window: MainWindow, qtbot: QtBot) -> None:
    doc = window.project.document
    sq = rectangle(Vec2(0, 0), Vec2(100, 100), window.draw_page.layer_id)
    doc.add(sq)
    canvas = window.canvas
    canvas.zoom_all()
    window.draw_page.tool_actions["line_2p"].trigger()  # Befehl aktiv
    x, y = canvas.view.to_screen(Vec2(50, 0))
    qtbot.mouseMove(canvas, pos=QPoint(round(x), round(y)))
    assert canvas.hover_id == sq.id
    x, y = canvas.view.to_screen(Vec2(50, 50))
    qtbot.mouseMove(canvas, pos=QPoint(round(x), round(y)))
    assert canvas.hover_id is None
    window.draw_page.escape()


def test_hover_highlights_connected_vectors(window: MainWindow, qtbot: QtBot) -> None:
    """Erik (24.12.): verbundene Vektoren werden zusammen hervorgehoben."""
    doc = window.project.document
    lay = window.draw_page.layer_id
    a = Line("ha", lay, Vec2(0, 0), Vec2(100, 0))
    b = Line("hb", lay, Vec2(100, 0), Vec2(100, 80))
    c = Line("hc", lay, Vec2(300, 0), Vec2(400, 0))
    for e in (a, b, c):
        doc.add(e)
    canvas = window.canvas
    canvas.zoom_all()
    x, y = canvas.view.to_screen(Vec2(50, 0))
    qtbot.mouseMove(canvas, pos=QPoint(round(x), round(y)))
    assert canvas.hover_ids == {a.id, b.id}


def test_snap_group_has_all_main_snaps(window: MainWindow) -> None:
    """Erik (24.12.): Endpunkt, Mitte, Zentrum, Tangente, Schnittpunkt als Knöpfe;
    Hilfsnullpunkt und Sperre weg."""
    group = next(g for g in window.ribbon.all_groups() if g.objectName() == "grp_snaps")
    actions = [b.defaultAction() for b in group.findChildren(BigButton)]
    snaps = window.draw_page.snap_bar.actions_by_name
    for name in ("auto", "ortho", "grid", "end", "middle", "center", "tangent",
                 "intersection"):
        assert snaps[name] in actions
    assert window.draw_page.snap_bar.rel_zero_action not in actions
    assert window.draw_page.snap_bar.rel_lock_action not in actions
