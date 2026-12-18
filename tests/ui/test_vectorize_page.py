"""M5: Reiter „2 Bild vektorisieren“ im Hauptfenster."""

from collections.abc import Iterator
from pathlib import Path

import cv2
import numpy as np
import pytest
from PySide6.QtCore import QSettings
from pytestqt.qtbot import QtBot

from openmill.ui import texts
from openmill.ui.main_window import VECTORIZE_TAB, MainWindow


@pytest.fixture
def window(qtbot: QtBot, tmp_path: Path) -> Iterator[MainWindow]:
    settings = QSettings(str(tmp_path / "einstellungen.ini"), QSettings.Format.IniFormat)
    w = MainWindow(settings)
    qtbot.addWidget(w)
    w.show()
    qtbot.waitExposed(w)
    w.ask_before_close = False
    yield w


@pytest.fixture
def photo(tmp_path: Path) -> Path:
    """400×300 px: ein Rechteck und ein Kreis, dunkel auf hell."""
    img = np.full((300, 400, 3), 235, np.uint8)
    cv2.rectangle(img, (40, 40), (180, 120), (20, 20, 20), -1)
    cv2.circle(img, (290, 180), 70, (30, 30, 30), -1)
    path = tmp_path / "Brett.png"
    cv2.imencode(".png", img)[1].tofile(str(path))
    return path


def test_tab_is_vectorize_page(window: MainWindow) -> None:
    assert window.tabs.widget(VECTORIZE_TAB) is window.vectorize_page
    assert window.tabs.tabText(VECTORIZE_TAB) == texts.TABS[VECTORIZE_TAB]


def test_load_preview_and_apply(window: MainWindow, photo: Path) -> None:
    page = window.vectorize_page
    assert not page.apply_button.isEnabled()
    assert page.load_file(photo)
    assert page.bg is not None and page.bg.scale == pytest.approx(0.2)
    assert len(page.canvas.overlay) == 2
    assert page.result_label.text() == texts.VEC_RESULT.format(count=2)
    # Hintergrund liegt auch auf der Zeichenfläche und im Projekt
    assert window.canvas.background is not None
    assert window.project.background_image == page.bg
    assert window.is_modified()

    doc = window.project.document
    layers_before = len(doc.layers)
    assert page.apply() == 2
    assert len(doc.layers) == layers_before + 1
    new_layer = doc.layers[-1]
    assert new_layer.name == texts.VEC_LAYER_NAME.format(n=1)
    assert len(doc.entities_on(new_layer.id)) == 2
    # Konturen liegen im Bild: linke obere Bildecke im Nullpunkt, Bild 80×60 mm
    for e in doc.entities_on(new_layer.id):
        for v in e.vertices:  # type: ignore[attr-defined]
            assert -0.5 <= v[0].x <= 80.5 and -60.5 <= v[0].y <= 0.5
    page.apply()
    assert doc.layers[-1].name == texts.VEC_LAYER_NAME.format(n=2)
    doc.undo()
    doc.undo()
    assert len(doc.layers) == layers_before and not doc.entities


def test_threshold_change_updates_preview(window: MainWindow, photo: Path) -> None:
    page = window.vectorize_page
    page.load_file(photo)
    page.threshold_spin.setValue(10)  # nichts ist dunkler als 10
    assert page._timer.isActive()
    page.update_preview()
    assert page.canvas.overlay == []
    assert not page.apply_button.isEnabled()
    page.invert_check.setChecked(True)  # jetzt ist der helle Grund das Material
    page.update_preview()
    assert len(page.canvas.overlay) >= 1


def test_scale_by_two_points(window: MainWindow, photo: Path) -> None:
    page = window.vectorize_page
    page.load_file(photo)
    page.start_scale_tool()
    assert page.canvas.tool is not None
    for text in ("0,0", "100,0", "50"):
        page.input.setText(text)
        page.submit()
    assert page.canvas.tool is None
    assert page.bg is not None and page.bg.scale == pytest.approx(0.1)
    assert page.scale_spin.value() == pytest.approx(0.1)
    # Ergebnis folgt dem neuen Maßstab
    page.update_preview()
    xs = [v[0].x for e in page.canvas.overlay for v in e.vertices]  # type: ignore[attr-defined]
    assert max(xs) <= 40.5


def test_placement_fields_move_image(window: MainWindow, photo: Path) -> None:
    page = window.vectorize_page
    page.load_file(photo)
    page.pos_x.setValue(100.0)
    page.rotation_spin.setValue(90.0)
    assert page.bg is not None
    assert page.bg.offset[0] == pytest.approx(100.0)
    assert page.bg.rotation == pytest.approx(90.0)
    assert window.project.background_image == page.bg
    page.visible_check.setChecked(False)
    assert window.project.background_image is not None
    assert not window.project.background_image.visible


def test_save_and_reload_keeps_background(
    window: MainWindow, photo: Path, tmp_path: Path
) -> None:
    page = window.vectorize_page
    page.load_file(photo)
    page.scale_spin.setValue(0.25)
    target = tmp_path / "projekt.omp"
    assert window.save_to(target)
    assert not window.is_modified()
    window.new_project()
    assert page.bg is None and window.canvas.background is None
    assert window.load(target)
    assert page.bg is not None and page.bg.scale == pytest.approx(0.25)
    assert page.image is not None and window.canvas.background is not None
    assert not window.is_modified()


def test_missing_image_keeps_placement(
    window: MainWindow, photo: Path, tmp_path: Path
) -> None:
    page = window.vectorize_page
    page.load_file(photo)
    target = tmp_path / "projekt.omp"
    window.save_to(target)
    photo.unlink()
    window.new_project()
    assert window.load(target)
    assert page.image is None
    assert window.project.background_image is not None
    assert window.project.background_image.path == str(photo)
