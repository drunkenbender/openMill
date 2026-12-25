"""Eigenschaften-Panel: Daten der Auswahl anzeigen und direkt ändern.

Erik (Video 22.12.2026): das Panel war „tot“ (nur lesen). Jetzt lassen sich
Ebene, Koordinaten, Radius/Durchmesser, Länge und Winkel eintippen; jede
Änderung ist ein Schritt für „Rückgängig“.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import replace

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from openmill.core.document import Document
from openmill.core.edit import Affine2, transform
from openmill.core.entities import Arc, Circle, Entity, Line, Polyline, bbox, length
from openmill.core.vec import Vec2
from openmill.ui import texts


def _n(value: float) -> str:
    return f"{value:.3f}".replace(".", ",")


def describe(e: Entity, layer_name: str) -> list[tuple[str, str]]:
    """Zeilen (Bezeichnung, Wert) für ein Element (zum Anzeigen)."""
    rows = [(texts.PROP_LAYER, layer_name)]
    match e:
        case Line():
            rows += [(texts.PROP_START, f"{_n(e.p1.x)} | {_n(e.p1.y)}"),
                     (texts.PROP_END, f"{_n(e.p2.x)} | {_n(e.p2.y)}")]
        case Circle() | Arc():
            rows += [(texts.PROP_CENTER, f"{_n(e.center.x)} | {_n(e.center.y)}"),
                     (texts.PROP_RADIUS, _n(e.radius))]
        case Polyline():
            lo, hi = bbox(e)
            rows.append((texts.PROP_SIZE, f"{_n(hi.x - lo.x)} × {_n(hi.y - lo.y)}"))
    rows.append((texts.PROP_LENGTH, _n(length(e))))
    return rows


Setter = Callable[[Entity, float], Entity]


def fields(e: Entity) -> list[tuple[str, float, Setter]]:
    """Änderbare Werte: (Bezeichnung, Wert, neue Kopie mit geändertem Wert)."""
    match e:
        case Line():
            ang = (e.p2 - e.p1).angle_deg()
            ln = e.p1.distance_to(e.p2)

            def polar(x: Entity, r: float, a: float) -> Entity:
                assert isinstance(x, Line)
                t = math.radians(a)
                return replace(x, p2=Vec2(x.p1.x + r * math.cos(t), x.p1.y + r * math.sin(t)))

            return [
                (texts.PROP_START_X, e.p1.x, lambda x, v: replace(x, p1=Vec2(v, x.p1.y))),
                (texts.PROP_START_Y, e.p1.y, lambda x, v: replace(x, p1=Vec2(x.p1.x, v))),
                (texts.PROP_END_X, e.p2.x, lambda x, v: replace(x, p2=Vec2(v, x.p2.y))),
                (texts.PROP_END_Y, e.p2.y, lambda x, v: replace(x, p2=Vec2(x.p2.x, v))),
                (texts.PROP_LENGTH, ln, lambda x, v: polar(x, v, ang)),
                (texts.PROP_ANGLE, ang, lambda x, v: polar(x, ln, v)),
            ]
        case Circle():
            return [
                (texts.PROP_CENTER_X, e.center.x,
                 lambda x, v: replace(x, center=Vec2(v, x.center.y))),
                (texts.PROP_CENTER_Y, e.center.y,
                 lambda x, v: replace(x, center=Vec2(x.center.x, v))),
                (texts.PROP_DIAMETER, 2 * e.radius, lambda x, v: replace(x, radius=v / 2)),
                (texts.PROP_RADIUS, e.radius, lambda x, v: replace(x, radius=v)),
            ]
        case Arc():
            return [
                (texts.PROP_CENTER_X, e.center.x,
                 lambda x, v: replace(x, center=Vec2(v, x.center.y))),
                (texts.PROP_CENTER_Y, e.center.y,
                 lambda x, v: replace(x, center=Vec2(x.center.x, v))),
                (texts.PROP_RADIUS, e.radius, lambda x, v: replace(x, radius=v)),
                (texts.PROP_START_ANGLE, e.start_angle, lambda x, v: replace(x, start_angle=v)),
                (texts.PROP_END_ANGLE, e.end_angle, lambda x, v: replace(x, end_angle=v)),
            ]
        case Polyline():
            lo, _hi = bbox(e)
            return [
                (texts.PROP_POS_X, lo.x,
                 lambda x, v: transform(x, Affine2.translate(v - bbox(x)[0].x, 0))),
                (texts.PROP_POS_Y, lo.y,
                 lambda x, v: transform(x, Affine2.translate(0, v - bbox(x)[0].y))),
            ]
    return []


class PropertiesPanel(QWidget):
    """Typ, Ebene und Maße der Auswahl; Werte lassen sich eintippen."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.doc: Document | None = None
        self.ids: list[str] = []
        self.label = QLabel(texts.PROP_NONE)
        self.label.setObjectName("properties_label")
        self.label.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.label.setWordWrap(True)
        self.form_box = QWidget()
        self.form = QFormLayout(self.form_box)
        self.form.setContentsMargins(0, 4, 0, 0)
        self.layer_combo = QComboBox()
        self.layer_combo.setObjectName("prop_layer")
        self.layer_combo.activated.connect(self._layer_chosen)
        self.spins: dict[str, QDoubleSpinBox] = {}
        self.depth_spin = QDoubleSpinBox()
        self.info = QLabel()
        self.info.setObjectName("properties_info")
        self.info.setStyleSheet("color: #6b7280")
        hint = QLabel(texts.PROP_HINT)
        hint.setWordWrap(True)
        hint.setStyleSheet("color: #6b7280")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.addWidget(self.label)
        layout.addWidget(self.form_box)
        layout.addWidget(self.info)
        layout.addStretch(1)
        layout.addWidget(hint)
        self.form_box.hide()

    def _clear_form(self) -> None:
        while self.form.rowCount():
            row = self.form.takeRow(0)
            for item in (row.labelItem, row.fieldItem):
                w = item.widget() if item is not None else None
                if w is None:
                    continue
                if w is self.depth_spin:
                    w.setParent(None)
                    w.deleteLater()
                    continue
                if w is self.layer_combo:
                    w.setParent(None)
                else:
                    w.deleteLater()
        self.spins.clear()

    def show_selection(self, doc: Document, ids: set[str]) -> None:
        """Auswahl anzeigen (Felder neu aufbauen)."""
        self.doc = doc
        chosen = [e for e in doc.entities if e.id in ids]
        self.ids = [e.id for e in chosen]
        self._clear_form()
        self.info.clear()
        if not chosen:
            self.label.setText(texts.PROP_NONE)
            self.form_box.hide()
            return
        self.form_box.show()
        self.layer_combo.clear()
        for layer in doc.layers:
            self.layer_combo.addItem(layer.name, layer.id)
        layers = {e.layer for e in chosen}
        if len(layers) == 1:
            self.layer_combo.setCurrentIndex(self.layer_combo.findData(next(iter(layers))))
        else:
            self.layer_combo.setCurrentIndex(-1)
        self.form.addRow(texts.PROP_LAYER, self.layer_combo)
        # Tiefe (Z-Ausdehnung) für die 3D-Ansicht, auch für mehrere Elemente (Erik 25.12.)
        depths = {doc.depth_of(i) or 0.0 for i in self.ids}
        self.depth_spin = QDoubleSpinBox()
        self.depth_spin.setObjectName("prop_depth")
        self.depth_spin.setDecimals(2)
        self.depth_spin.setRange(0.0, 1000.0)
        self.depth_spin.setSuffix(" mm")
        self.depth_spin.setKeyboardTracking(False)
        self.depth_spin.setToolTip(texts.PROP_DEPTH_TIP)
        self.depth_spin.setValue(depths.pop() if len(depths) == 1 else 0.0)
        self.depth_spin.editingFinished.connect(self._depth_entered)
        self.form.addRow(texts.PROP_DEPTH, self.depth_spin)
        if len(chosen) > 1:
            self.label.setText(texts.PROP_MANY.format(count=len(chosen)))
            return
        e = chosen[0]
        name = texts.PROP_TYPE.get(type(e).__name__, type(e).__name__)
        if isinstance(e, Polyline) and e.closed:
            name = texts.PROP_CLOSED_CONTOUR  # ein Objekt, auch mit vielen Punkten
        self.label.setText(f"<b>{name}</b>")
        for i, (title, value, setter) in enumerate(fields(e)):
            spin = QDoubleSpinBox()
            spin.setObjectName(f"prop_{i}")
            spin.setDecimals(3)
            spin.setRange(-100000.0, 100000.0)
            spin.setKeyboardTracking(False)
            spin.setValue(value)
            spin.editingFinished.connect(
                lambda s=spin, f=setter, old=value: self._apply(s.value(), old, f))
            self.form.addRow(title, spin)
            self.spins[title] = spin
        if isinstance(e, Polyline):
            lo, hi = bbox(e)
            self.info.setText(f"{texts.PROP_SIZE}: {_n(hi.x - lo.x)} × {_n(hi.y - lo.y)} mm, "
                              f"{texts.PROP_LENGTH}: {_n(length(e))} mm")
        elif not isinstance(e, Line):
            self.info.setText(f"{texts.PROP_LENGTH}: {_n(length(e))} mm")

    def _depth_entered(self) -> None:
        if self.doc is None or not self.ids:
            return
        value = self.depth_spin.value()
        current = {self.doc.depth_of(i) or 0.0 for i in self.ids}
        if current == {value}:
            return
        self.doc.set_depth(list(self.ids), value)

    def set_value(self, title: str, value: float) -> None:
        """Wert eintragen und übernehmen (wie Tippen + Enter)."""
        spin = self.spins[title]
        spin.setValue(value)
        spin.editingFinished.emit()

    def _apply(self, value: float, old: float, setter: Setter) -> None:
        if self.doc is None or len(self.ids) != 1 or abs(value - old) < 1e-9:
            return
        e = self.doc.find(self.ids[0])
        try:
            new = setter(e, value)
            self.doc.replace([e.id], [new])
        except ValueError as exc:
            self.info.setText(str(exc))

    def _layer_chosen(self, index: int) -> None:
        if self.doc is None or index < 0 or not self.ids:
            return
        layer = str(self.layer_combo.itemData(index))
        changed = [replace(self.doc.find(i), layer=layer) for i in self.ids
                   if self.doc.find(i).layer != layer]
        if changed:
            self.doc.replace([e.id for e in changed], changed)
