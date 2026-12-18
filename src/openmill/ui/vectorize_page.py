"""Reiter „2 Bild vektorisieren“ (M5): Bild laden, Maßstab setzen, Konturen erzeugen.

Links stehen die Einstellungen, rechts eine Zeichenfläche mit dem Bild im
Hintergrund. Jede Änderung startet nach kurzer Pause (300 ms) die
Vektorisierung neu; das Ergebnis erscheint grün über dem Bild. „Konturen
übernehmen“ legt die grünen Konturen auf eine neue Ebene der Zeichnung
(ein Undo-Schritt).

Maßstab über 2 Punkte: zwei Punkte im Bild anklicken (z. B. die Enden eines
Lineals) und den echten Abstand eintippen.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import numpy as np
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QImage, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QCheckBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSlider,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from openmill.core.document import Document, Layer
from openmill.core.entities import Entity, with_layer
from openmill.core.units import new_id
from openmill.image.background import default_background, place, scale_from_points
from openmill.image.vectorize import VectorizeParams, load_image, material_mask, vectorize
from openmill.io.project_file import BackgroundImage
from openmill.ui import texts
from openmill.ui.canvas import Canvas
from openmill.ui.tools.base import Step, StepTool, ToolContext, Values

PREVIEW_DELAY_MS = 300
"""Pause nach der letzten Änderung, bevor neu vektorisiert wird."""


def gray_to_qimage(gray: np.ndarray) -> QImage:
    """Graustufen- oder Schwarz-Weiß-Bild (numpy, uint8) → QImage (Kopie)."""
    gray = np.ascontiguousarray(gray, dtype=np.uint8)
    h, w = gray.shape[:2]
    return QImage(gray.data, w, h, w, QImage.Format.Format_Grayscale8).copy()


def _spin(lo: float, hi: float, value: float, decimals: int, suffix: str) -> QDoubleSpinBox:
    box = QDoubleSpinBox()
    box.setRange(lo, hi)
    box.setDecimals(decimals)
    box.setValue(value)
    box.setSuffix(suffix)
    box.setKeyboardTracking(False)  # erst nach Enter bzw. Pfeil auswerten
    return box


class VectorizePage(QWidget):
    """Bild-vektorisieren-Arbeitsplatz."""

    background_changed = Signal()
    """Bild oder seine Lage hat sich geändert (Hauptfenster speichert es im Projekt)."""
    message = Signal(str)
    """Meldung für die Statuszeile."""

    def __init__(self, doc: Document, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.canvas = Canvas(doc)
        self.canvas.setObjectName("vectorize_canvas")
        self.image: np.ndarray | None = None
        """Geladenes Bild (BGR/BGRA/Grau, wie von OpenCV gelesen)."""
        self.qimage = QImage()
        self.bg: BackgroundImage | None = None
        self.result: list[Entity] = []
        """Letztes Ergebnis der Vektorisierung, schon an der Bildlage."""
        self._updating = False  # verhindert Rückkopplung beim Setzen der Felder

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(PREVIEW_DELAY_MS)
        self._timer.timeout.connect(self.update_preview)

        panel = self._build_panel()
        scroll = QScrollArea()
        scroll.setWidget(panel)
        scroll.setWidgetResizable(True)
        scroll.setMinimumWidth(330)
        scroll.setMaximumWidth(420)

        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(0)
        right_layout.addWidget(self.canvas, 1)
        right_layout.addWidget(self._build_input_bar())

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(scroll)
        layout.addWidget(right, 1)

        self.canvas.tool_state_changed.connect(self._update_prompt)
        self.canvas.tool_finished.connect(self._tool_done)
        self.canvas.text_typed.connect(self._typed_on_canvas)
        self.canvas.message.connect(self.message)
        # Esc bricht „Maßstab über 2 Punkte“ ab
        esc = QShortcut(QKeySequence(Qt.Key.Key_Escape), self)
        esc.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        esc.activated.connect(self._tool_done)
        self._enable_controls()
        self._update_prompt()

    # --- Aufbau -------------------------------------------------------------------
    def _build_panel(self) -> QWidget:
        panel = QWidget()
        column = QVBoxLayout(panel)

        # Bild und seine Lage
        image_box = QGroupBox(texts.VEC_IMAGE_GROUP)
        form = QFormLayout(image_box)
        self.load_button = QPushButton(texts.VEC_LOAD)
        self.load_button.setObjectName("vec_load")
        self.load_button.clicked.connect(self.choose_image)
        form.addRow(self.load_button)
        self.info_label = QLabel(texts.VEC_NO_IMAGE)
        self.info_label.setWordWrap(True)
        form.addRow(self.info_label)
        self.scale_spin = _spin(0.0001, 100.0, 0.2, 4, texts.VEC_SCALE_SUFFIX)
        self.scale_spin.setObjectName("vec_scale")
        form.addRow(texts.VEC_SCALE, self.scale_spin)
        self.scale_2p_button = QPushButton(texts.VEC_SCALE_2P)
        self.scale_2p_button.setToolTip(texts.VEC_SCALE_2P_TIP)
        self.scale_2p_button.clicked.connect(self.start_scale_tool)
        form.addRow(self.scale_2p_button)
        self.rotation_spin = _spin(-360.0, 360.0, 0.0, 2, " °")
        form.addRow(texts.VEC_ROTATION, self.rotation_spin)
        self.pos_x = _spin(-100000.0, 100000.0, 0.0, 3, " mm")
        self.pos_y = _spin(-100000.0, 100000.0, 0.0, 3, " mm")
        form.addRow(texts.VEC_POS_X, self.pos_x)
        form.addRow(texts.VEC_POS_Y, self.pos_y)
        self.visible_check = QCheckBox(texts.VEC_VISIBLE)
        self.visible_check.setChecked(True)
        form.addRow(self.visible_check)
        for box in (self.scale_spin, self.rotation_spin, self.pos_x, self.pos_y):
            box.valueChanged.connect(self._placement_edited)
        self.visible_check.toggled.connect(self._placement_edited)
        column.addWidget(image_box)

        # Einstellungen der Vektorisierung
        params_box = QGroupBox(texts.VEC_PARAMS_GROUP)
        form = QFormLayout(params_box)
        defaults = VectorizeParams()
        self.threshold_slider = QSlider(Qt.Orientation.Horizontal)
        self.threshold_slider.setRange(1, 254)
        self.threshold_slider.setValue(defaults.threshold)
        self.threshold_spin = QSpinBox()
        self.threshold_spin.setRange(1, 254)
        self.threshold_spin.setValue(defaults.threshold)
        self.threshold_slider.valueChanged.connect(self.threshold_spin.setValue)
        self.threshold_spin.valueChanged.connect(self.threshold_slider.setValue)
        row = QHBoxLayout()
        row.addWidget(self.threshold_slider, 1)
        row.addWidget(self.threshold_spin)
        form.addRow(texts.VEC_THRESHOLD, row)
        self.invert_check = QCheckBox(texts.VEC_INVERT)
        form.addRow(self.invert_check)
        self.min_area_spin = _spin(0.0, 1e6, defaults.min_area_mm2, 1, " mm²")
        form.addRow(texts.VEC_MIN_AREA, self.min_area_spin)
        self.smooth_spin = _spin(0.0, 20.0, defaults.smooth, 1, " px")
        form.addRow(texts.VEC_SMOOTH, self.smooth_spin)
        self.simplify_spin = _spin(0.001, 5.0, defaults.simplify_tol, 3, " mm")
        form.addRow(texts.VEC_SIMPLIFY, self.simplify_spin)
        self.mask_check = QCheckBox(texts.VEC_MASK)
        form.addRow(self.mask_check)
        self.threshold_spin.valueChanged.connect(self.schedule_preview)
        self.invert_check.toggled.connect(self.schedule_preview)
        for box in (self.min_area_spin, self.smooth_spin, self.simplify_spin):
            box.valueChanged.connect(self.schedule_preview)
        self.mask_check.toggled.connect(self.schedule_preview)
        column.addWidget(params_box)

        self.result_label = QLabel()
        self.result_label.setObjectName("vec_result")
        self.result_label.setWordWrap(True)
        column.addWidget(self.result_label)
        self.apply_button = QPushButton(texts.VEC_APPLY)
        self.apply_button.setObjectName("vec_apply")
        self.apply_button.setToolTip(texts.VEC_APPLY_TIP)
        self.apply_button.clicked.connect(self.apply)
        column.addWidget(self.apply_button)
        column.addStretch(1)
        return panel

    def _build_input_bar(self) -> QWidget:
        bar = QWidget()
        row = QHBoxLayout(bar)
        row.setContentsMargins(6, 4, 6, 4)
        self.prompt_label = QLabel()
        self.prompt_label.setWordWrap(True)
        self.input = QLineEdit()
        self.input.setObjectName("vec_input")
        self.input.setMaximumWidth(220)
        self.input.returnPressed.connect(self.submit)
        ok = QPushButton(texts.INPUT_OK)
        ok.clicked.connect(self.submit)
        row.addWidget(self.prompt_label, 1)
        row.addWidget(self.input)
        row.addWidget(ok)
        return bar

    def _enable_controls(self) -> None:
        has = self.image is not None
        for w in (
            self.scale_spin, self.scale_2p_button, self.rotation_spin, self.pos_x,
            self.pos_y, self.visible_check, self.apply_button,
        ):
            w.setEnabled(has)

    # --- Bild ---------------------------------------------------------------------
    def set_document(self, doc: Document) -> None:
        """Anderes Dokument (nach Öffnen oder Neu)."""
        self.canvas.set_tool(None)
        self.canvas.set_document(doc)

    def choose_image(self) -> None:
        """Bild-Datei wählen und laden."""
        name, _ = QFileDialog.getOpenFileName(self, texts.VEC_LOAD_TITLE, "", texts.VEC_FILTER)
        if name:
            self.load_file(Path(name))

    def load_file(self, path: Path) -> bool:
        """Neues Bild laden; linke obere Ecke im Nullpunkt, Maßstab wie eingestellt."""
        try:
            image = load_image(str(path))
        except (OSError, ValueError) as exc:
            self.message.emit(str(exc))
            return False
        bg = default_background(str(path), image.shape[0], self.scale_spin.value())
        self._show(image, bg)
        self.background_changed.emit()
        self.canvas.zoom_all()
        return True

    def set_background(self, bg: BackgroundImage | None) -> bool:
        """Hintergrundbild aus dem Projekt übernehmen (beim Öffnen).

        False, wenn die Bilddatei fehlt (die Lage bleibt dann im Projekt gespeichert).
        """
        if bg is None:
            self._clear()
            return True
        try:
            image = load_image(bg.path)
        except (OSError, ValueError):
            self._clear()
            self.bg = bg
            self.message.emit(texts.VEC_IMAGE_MISSING.format(path=bg.path))
            return False
        self._show(image, bg)
        return True

    def _clear(self) -> None:
        self.image = None
        self.qimage = QImage()
        self.bg = None
        self.result = []
        self.canvas.background = None
        self.canvas.overlay = []
        self.info_label.setText(texts.VEC_NO_IMAGE)
        self.result_label.setText("")
        self._enable_controls()
        self.canvas.update()

    def _show(self, image: np.ndarray, bg: BackgroundImage) -> None:
        self.image = image
        self.qimage = self._to_qimage(image)
        self.bg = bg
        self._fill_fields()
        self._enable_controls()
        self._sync_canvas()
        self.update_preview()

    @staticmethod
    def _to_qimage(image: np.ndarray) -> QImage:
        if image.ndim == 2:
            return gray_to_qimage(image)
        h, w, channels = image.shape
        data = np.ascontiguousarray(image)
        fmt = QImage.Format.Format_BGR888 if channels == 3 else QImage.Format.Format_ARGB32
        return QImage(data.data, w, h, w * channels, fmt).copy()

    def _fill_fields(self) -> None:
        assert self.bg is not None and self.image is not None
        self._updating = True
        self.scale_spin.setValue(self.bg.scale)
        self.rotation_spin.setValue(self.bg.rotation)
        self.pos_x.setValue(self.bg.offset[0])
        self.pos_y.setValue(self.bg.offset[1])
        self.visible_check.setChecked(self.bg.visible)
        self._updating = False
        h, w = self.image.shape[:2]
        self.info_label.setText(
            texts.VEC_IMAGE_INFO.format(
                name=Path(self.bg.path).name, w=w, h=h,
                wmm=_fmt(w * self.bg.scale), hmm=_fmt(h * self.bg.scale),
            )
        )

    def _placement_edited(self) -> None:
        if self._updating or self.bg is None:
            return
        self.set_placement(
            replace(
                self.bg,
                scale=self.scale_spin.value(),
                rotation=self.rotation_spin.value(),
                offset=(self.pos_x.value(), self.pos_y.value()),
                visible=self.visible_check.isChecked(),
            )
        )

    def set_placement(self, bg: BackgroundImage) -> None:
        """Neue Lage bzw. neuer Maßstab des Bildes."""
        self.bg = bg
        self._fill_fields()
        self._sync_canvas()
        self.background_changed.emit()
        self.schedule_preview()

    def drawable_background(self) -> tuple[QImage, BackgroundImage] | None:
        """Bild und Lage für eine Zeichenfläche (None ohne geladenes Bild)."""
        if self.bg is None or self.image is None:
            return None
        return (self.qimage, self.bg)

    def _sync_canvas(self) -> None:
        if self.bg is None:
            return
        self.canvas.background = (self.qimage, self.bg)
        self.canvas.update()

    # --- Vektorisieren -----------------------------------------------------------
    def params(self) -> VectorizeParams:
        """Einstellungen aus den Feldern."""
        return VectorizeParams(
            threshold=self.threshold_spin.value(),
            invert=self.invert_check.isChecked(),
            min_area_mm2=self.min_area_spin.value(),
            smooth=self.smooth_spin.value(),
            mm_per_px=self.bg.scale if self.bg else 1.0,
            simplify_tol=self.simplify_spin.value(),
        )

    def schedule_preview(self) -> None:
        """Vorschau nach kurzer Pause neu berechnen (nicht bei jedem Tastendruck)."""
        self._timer.start()

    def update_preview(self) -> None:
        """Vektorisieren und das Ergebnis grün anzeigen."""
        self._timer.stop()
        if self.image is None or self.bg is None:
            return
        p = self.params()
        if self.mask_check.isChecked():
            mask = material_mask(self.image, p)
            self.canvas.background = (gray_to_qimage(255 - mask), self.bg)
        else:
            self.canvas.background = (self.qimage, self.bg)
        self.result = place(list(vectorize(self.image, p)), self.bg)
        self.canvas.overlay = self.result
        self.result_label.setText(texts.VEC_RESULT.format(count=len(self.result)))
        self.apply_button.setEnabled(bool(self.result))
        self.canvas.update()

    def apply(self) -> int:
        """Ergebnis auf eine neue Ebene in die Zeichnung übernehmen (ein Undo-Schritt)."""
        if self._timer.isActive():
            self.update_preview()
        if not self.result:
            return 0
        doc = self.canvas.doc
        names = {layer.name for layer in doc.layers}
        n = 1
        while texts.VEC_LAYER_NAME.format(n=n) in names:
            n += 1
        layer = Layer(new_id(), texts.VEC_LAYER_NAME.format(n=n))
        with doc.transaction(texts.VEC_APPLY):
            doc.add_layer(layer)
            for e in self.result:
                doc.add(replace(with_layer(e, layer.id), id=new_id()))
        count = len(self.result)
        self.message.emit(texts.VEC_APPLIED.format(count=count, layer=layer.name))
        return count

    # --- Maßstab über 2 Punkte ----------------------------------------------------
    def start_scale_tool(self) -> None:
        """Zwei Punkte anklicken, dann den echten Abstand eingeben."""
        if self.bg is None:
            return
        ctx = ToolContext(
            doc=self.canvas.doc,
            layer=self.canvas.doc.layers[0].id,
            pick_tol=self.canvas.pick_tolerance(),
            message=self.message.emit,
        )

        def build(values: Values, _layer: str) -> list[Entity]:
            assert self.bg is not None
            bg = scale_from_points(self.bg, values[0], values[1], values[2])
            self.set_placement(bg)
            self.message.emit(texts.VEC_SCALE_SET.format(scale=_fmt(bg.scale, 5)))
            return []

        tool = StepTool(
            ctx,
            texts.VEC_TOOL_SCALE,
            [
                Step("point", texts.P_SCALE_1),
                Step("point", texts.P_SCALE_2),
                Step("number", texts.P_SCALE_DIST),
            ],
            build,
            finish_after=True,
        )
        self.canvas.set_tool(tool)
        self.input.setFocus()

    def submit(self) -> None:
        """Text der Eingabezeile an den aktiven Befehl."""
        text = self.input.text()
        self.input.clear()
        tool = self.canvas.tool
        if tool is None:
            return
        tool.enter_text(text)
        if getattr(tool, "done", False):
            self._tool_done()
        self._update_prompt()
        self.canvas.update()

    def _tool_done(self) -> None:
        self.canvas.set_tool(None)
        self._update_prompt()

    def _typed_on_canvas(self, text: str) -> None:
        self.input.setFocus()
        self.input.insert(text)

    def _update_prompt(self) -> None:
        tool = self.canvas.tool
        if tool is None:
            self.prompt_label.setText("")
        else:
            self.prompt_label.setText(f"<b>{tool.title}</b>: {tool.prompt()}")

def _fmt(value: float, decimals: int = 1) -> str:
    return f"{value:.{decimals}f}".replace(".", ",")

