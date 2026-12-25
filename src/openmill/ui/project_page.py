"""Reiter „1 Projekt & Rohteil“ (M6.2): Projektname, Rohteil, Maschine.

Das Rohteil (Quader, Nullpunkt, Material) steht in der Projektdatei und
erscheint beim Zeichnen als Rahmen. Die Maschine kommt aus dem Benutzerordner;
fehlende Werte (0) werden gelb gemeldet.
"""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import (
    QColorDialog,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from openmill.cam.machine import Machine
from openmill.cam.stock import DEFAULT_STOCK_COLOR, ORIGINS, Stock, stock_rect
from openmill.io.project_file import Project
from openmill.ui import texts
from openmill.ui.data_store import DataStore
from openmill.ui.dialogs.machine_dialog import MachineDialog


def _fmt(v: float) -> str:
    return f"{v:g}".replace(".", ",")


class StockPreview(QWidget):
    """Draufsicht des Rohteils mit Nullpunkt und Achsen."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.stock = Stock()
        self.setMinimumSize(260, 200)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def set_stock(self, stock: Stock) -> None:
        self.stock = stock
        self.update()

    def paintEvent(self, event: QPaintEvent) -> None:  # Qt-Methodenname
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QColor("#f4f6fa"))
        lo, hi = stock_rect(self.stock)
        w, h = hi.x - lo.x, hi.y - lo.y
        margin = 40.0
        scale = min((self.width() - 2 * margin) / max(w, 1e-6),
                    (self.height() - 2 * margin) / max(h, 1e-6))
        ox = (self.width() - w * scale) / 2 - lo.x * scale
        oy = (self.height() + h * scale) / 2 + lo.y * scale

        def pt(x: float, y: float) -> QPointF:
            return QPointF(ox + x * scale, oy - y * scale)

        rect = QRectF(pt(lo.x, hi.y), pt(hi.x, lo.y))
        fill = QColor(self.stock.color)
        fill.setAlpha(150)
        p.fillRect(rect, fill if fill.isValid() else QColor("#e9d2b4"))
        p.setPen(QPen(QColor("#a0703c"), 1.5))
        p.drawRect(rect)
        p.setPen(QPen(QColor("#444b5a"), 1))
        p.drawText(QRectF(rect.left(), rect.bottom() + 4, rect.width(), 18),
                   Qt.AlignmentFlag.AlignCenter, f"{_fmt(w)} mm")
        p.save()
        p.translate(rect.left() - 8, rect.center().y())
        p.rotate(-90)
        p.drawText(QRectF(-60, -18, 120, 16), Qt.AlignmentFlag.AlignCenter, f"{_fmt(h)} mm")
        p.restore()
        # Nullpunkt mit Achsen X (rot) und Y (grün)
        o = pt(0, 0)
        p.setPen(QPen(QColor("#c0504d"), 2))
        p.drawLine(o, o + QPointF(30, 0))
        p.setPen(QPen(QColor("#5a9e4b"), 2))
        p.drawLine(o, o - QPointF(0, 30))
        p.setPen(QPen(QColor("#1f2430"), 1.5))
        p.setBrush(QColor("#ffd54f"))
        p.drawEllipse(o, 6, 6)
        p.end()


class ProjectPage(QWidget):
    """Projekt- und Rohteildaten."""

    stock_changed = Signal()
    machine_changed = Signal()
    name_changed = Signal()
    message = Signal(str)

    def __init__(self, store: DataStore, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.store = store
        self.project = Project()
        self._loading = False

        project_box = QGroupBox(texts.PROJECT_GROUP)
        form = QFormLayout(project_box)
        self.name = QLineEdit()
        self.name.setObjectName("project_name")
        self.name.textEdited.connect(self._name_edited)
        form.addRow(texts.PROJECT_NAME, self.name)

        stock_box = QGroupBox(texts.STOCK_GROUP)
        form = QFormLayout(stock_box)
        self.length = self._size_spin("stock_length")
        self.width_ = self._size_spin("stock_width")
        self.thickness = self._size_spin("stock_thickness")
        self.origin = QComboBox()
        self.origin.setObjectName("stock_origin")
        self.origin.setToolTip(texts.STOCK_ORIGIN_TIP)
        for key in ORIGINS:
            self.origin.addItem(texts.ORIGIN_NAMES[key], key)
        self.material = QComboBox()
        self.material.setObjectName("stock_material")
        self.material.setEditable(True)
        # Erik (Video 6, 25.12.): Farbe des Werkstücks wählbar
        self.color_button = QPushButton()
        self.color_button.setObjectName("stock_color")
        self.color_button.setToolTip(texts.STOCK_COLOR_TIP)
        self.color_button.clicked.connect(self.choose_color)
        self._color = DEFAULT_STOCK_COLOR
        self.stock_hint = QLabel()
        self.stock_hint.setWordWrap(True)
        self.stock_hint.setStyleSheet("color: #6b7280;")
        form.addRow(texts.STOCK_LENGTH, self.length)
        form.addRow(texts.STOCK_WIDTH, self.width_)
        form.addRow(texts.STOCK_THICKNESS, self.thickness)
        form.addRow(texts.STOCK_ORIGIN, self.origin)
        form.addRow(texts.STOCK_MATERIAL, self.material)
        form.addRow(texts.STOCK_COLOR, self.color_button)
        form.addRow(self.stock_hint)
        self.origin.currentIndexChanged.connect(self._stock_edited)
        self.material.currentTextChanged.connect(self._stock_edited)

        machine_box = QGroupBox(texts.MACHINE_GROUP)
        col = QVBoxLayout(machine_box)
        self.machine_combo = QComboBox()
        self.machine_combo.setObjectName("machine_combo")
        self.machine_combo.currentIndexChanged.connect(self._machine_chosen)
        edit = QPushButton(texts.MACHINE_EDIT)
        edit.clicked.connect(self.edit_machine)
        row = QHBoxLayout()
        row.addWidget(self.machine_combo, 1)
        row.addWidget(edit)
        col.addLayout(row)
        self.machine_label = QLabel()
        self.machine_label.setObjectName("machine_label")
        self.machine_label.setWordWrap(True)
        col.addWidget(self.machine_label)

        left = QVBoxLayout()
        left.addWidget(project_box)
        left.addWidget(stock_box)
        left.addWidget(machine_box)
        left.addStretch(1)
        left_widget = QWidget()
        left_widget.setLayout(left)
        left_widget.setMaximumWidth(460)
        self.preview = StockPreview()
        layout = QHBoxLayout(self)
        layout.addWidget(left_widget, 1)
        layout.addWidget(self.preview, 2)

        store.materials_changed.connect(self._fill_materials)
        store.machines_changed.connect(self._fill_machines)
        self._fill_materials()
        self._fill_machines()
        self.set_project(self.project)

    def _size_spin(self, name: str) -> QDoubleSpinBox:
        box = QDoubleSpinBox()
        box.setObjectName(name)
        box.setRange(0.1, 10000.0)
        box.setDecimals(2)
        box.setSuffix(" mm")
        box.setKeyboardTracking(False)
        box.valueChanged.connect(self._stock_edited)
        return box

    # --- Füllen --------------------------------------------------------------------
    def _fill_materials(self) -> None:
        self._loading = True
        current = self.material.currentText() or self.project.stock.material
        self.material.clear()
        for m in self.store.materials:
            self.material.addItem(m.name)
        self.material.setCurrentText(current)
        self._loading = False

    def _fill_machines(self) -> None:
        self._loading = True
        self.machine_combo.clear()
        for m in self.store.machines.values():
            self.machine_combo.addItem(m.name, m.id)
        index = self.machine_combo.findData(self.project.machine)
        self.machine_combo.setCurrentIndex(max(index, 0))
        self._loading = False
        self._show_machine()

    def set_project(self, project: Project) -> None:
        """Werte des (neu geladenen) Projekts anzeigen."""
        self.project = project
        self._loading = True
        s = project.stock
        self.name.setText(project.name)
        self.length.setValue(s.size[0])
        self.width_.setValue(s.size[1])
        self.thickness.setValue(s.size[2])
        self.origin.setCurrentIndex(max(self.origin.findData(s.origin), 0))
        self.material.setCurrentText(s.material)
        self._set_color(s.color)
        index = self.machine_combo.findData(project.machine)
        if index < 0:
            fallback = self.store.machine(project.machine)
            self.message.emit(
                texts.MACHINE_UNKNOWN.format(id=project.machine, fallback=fallback.name)
            )
        self.machine_combo.setCurrentIndex(max(index, 0))
        self._loading = False
        self._show_stock()
        self._show_machine()

    # --- Änderungen ----------------------------------------------------------------
    def stock_from_fields(self) -> Stock:
        """Rohteil aus den Feldern."""
        return Stock(
            type="box",
            size=(self.length.value(), self.width_.value(), self.thickness.value()),
            origin=str(self.origin.currentData()),
            material=self.material.currentText().strip() or "MDF",
            color=self._color,
        )

    def _set_color(self, color: str) -> None:
        self._color = color
        self.color_button.setText(f"  {color}  ")
        self.color_button.setStyleSheet(
            f"QPushButton#stock_color {{ background: {color}; color: black; }}")

    def set_color(self, color: str) -> None:
        """Werkstückfarbe setzen (wie nach der Farbauswahl)."""
        self._set_color(color)
        self._stock_edited()

    def choose_color(self) -> None:
        chosen = QColorDialog.getColor(QColor(self._color), self, texts.STOCK_COLOR)
        if chosen.isValid():
            self.set_color(chosen.name())

    def _stock_edited(self) -> None:
        if self._loading:
            return
        stock = self.stock_from_fields()
        if stock == self.project.stock:
            return
        self.project.stock = stock
        self._show_stock()
        self.stock_changed.emit()

    def _name_edited(self, text: str) -> None:
        self.project.name = text.strip() or texts.UNTITLED
        self.name_changed.emit()

    def _show_stock(self) -> None:
        self.preview.set_stock(self.project.stock)
        self.stock_hint.setText(texts.STOCK_HINT.format(bottom=_fmt(self.project.stock.bottom_z)))

    def machine(self) -> Machine:
        """Maschine des Projekts."""
        return self.store.machine(self.project.machine)

    def _machine_chosen(self) -> None:
        if self._loading:
            return
        machine_id = str(self.machine_combo.currentData())
        if machine_id != self.project.machine:
            self.project.machine = machine_id
            self.machine_changed.emit()
        self._show_machine()

    def _show_machine(self) -> None:
        missing = self.machine().missing()
        if missing:
            self.machine_label.setText(texts.MACHINE_MISSING.format(fields=", ".join(missing)))
            self.machine_label.setStyleSheet(
                "background: #fff3b0; color: #5c4400; padding: 4px; border-radius: 3px;"
            )
        else:
            self.machine_label.setText(texts.MACHINE_OK)
            self.machine_label.setStyleSheet("color: #2e7d32;")

    def edit_machine(self) -> None:
        """Maschinen-Dialog öffnen und das Ergebnis speichern."""
        dialog = MachineDialog(self.machine(), self)
        if dialog.exec():
            self.save_machine(dialog.machine())

    def save_machine(self, machine: Machine) -> None:
        """Maschine speichern (Benutzerordner) und anzeigen."""
        self.store.put_machine(machine)
        self.message.emit(texts.MACHINE_SAVED.format(name=machine.name))
        self.machine_changed.emit()
