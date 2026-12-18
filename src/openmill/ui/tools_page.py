"""Reiter „4 Werkzeuge“ (M6.1): Werkzeugbibliothek mit allen Feldern wie in alphaCAM.

Links die Liste der Werkzeuge, rechts das gewählte Werkzeug zum Bearbeiten,
ein Bild des Werkzeugs und die berechneten Schnittdaten für ein Material.
Änderungen gelten erst nach „Übernehmen“ und werden dann sofort in der
Werkzeugbibliothek des Benutzers gespeichert (nicht in der Projektdatei).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from openmill.cam.machine import Machine
from openmill.cam.tools import (
    COOLANT_MODES,
    FEED_MODES,
    SPINDLE_DIRECTIONS,
    TOOL_TYPES,
    Material,
    Tool,
    compute_cutting,
    renumber,
    tool_id,
)
from openmill.ui import texts
from openmill.ui.data_store import DataStore
from openmill.ui.dialogs.materials_dialog import MaterialsDialog
from openmill.ui.tool_preview import ToolPreview


def _num(v: float) -> str:
    return f"{v:g}".replace(".", ",")


def _dspin(lo: float, hi: float, decimals: int, suffix: str, special: str = "") -> QDoubleSpinBox:
    box = QDoubleSpinBox()
    box.setRange(lo, hi)
    box.setDecimals(decimals)
    box.setSuffix(suffix)
    if special:
        box.setSpecialValueText(special)  # beim kleinsten Wert (0) angezeigt: „leer“
    return box


def _combo(keys: tuple[str, ...], names: dict[str, str]) -> QComboBox:
    box = QComboBox()
    for k in keys:
        box.addItem(names[k], k)
    return box


class ToolsPage(QWidget):
    """Werkzeugbibliothek."""

    message = Signal(str)

    def __init__(
        self,
        store: DataStore,
        machine: Callable[[], Machine],
        material_name: Callable[[], str],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.store = store
        self._machine = machine
        self._material_name = material_name
        self.current_id: str | None = None
        self._loading = False
        self.dirty = False

        layout = QHBoxLayout(self)
        layout.addWidget(self._build_list(), 3)
        layout.addWidget(self._build_editor(), 3)
        right = QVBoxLayout()
        right.addWidget(self.preview, 1)
        right.addWidget(self._build_result())
        layout.addLayout(right, 2)

        store.tools_changed.connect(self._fill_list)
        store.materials_changed.connect(self._fill_materials)
        store.machines_changed.connect(self.update_result)
        self._fill_materials()
        self._fill_list()
        if store.tools:
            self.select(next(iter(store.tools)))
        else:
            self._show(None)

    # --- Aufbau ------------------------------------------------------------------
    def _build_list(self) -> QWidget:
        box = QGroupBox(texts.TOOLS_LIST)
        col = QVBoxLayout(box)
        self.table = QTableWidget(0, len(texts.TOOLS_COLUMNS))
        self.table.setObjectName("tools_table")
        self.table.setHorizontalHeaderLabels(list(texts.TOOLS_COLUMNS))
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.table.itemSelectionChanged.connect(self._table_selected)
        col.addWidget(self.table, 1)
        row = QHBoxLayout()
        for text, slot in (
            (texts.TOOL_NEW, self.new_tool),
            (texts.TOOL_COPY, self.copy_tool),
            (texts.TOOL_DELETE, self.delete_tool),
        ):
            button = QPushButton(text)
            button.clicked.connect(slot)
            row.addWidget(button)
        col.addLayout(row)
        materials = QPushButton(texts.TOOL_MATERIALS)
        materials.clicked.connect(self.edit_materials)
        col.addWidget(materials)
        path = QLabel(texts.TOOL_DATA_DIR.format(path=self.store.tools_dir))
        path.setWordWrap(True)
        path.setStyleSheet("color: #6b7280;")
        path.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        col.addWidget(path)
        return box

    def _build_editor(self) -> QWidget:
        panel = QWidget()
        col = QVBoxLayout(panel)
        col.setContentsMargins(0, 0, 0, 0)

        general = QGroupBox(texts.TOOL_GROUP_GENERAL)
        form = QFormLayout(general)
        self.number = QSpinBox()
        self.number.setRange(1, 999)
        self.number.setPrefix("T")
        self.offset = QSpinBox()
        self.offset.setRange(0, 999)
        self.offset.setPrefix("D")
        self.name = QLineEdit()
        self.name.setObjectName("tool_name")
        self.type = _combo(TOOL_TYPES, texts.TOOL_TYPE_NAMES)
        self.spindle = _combo(SPINDLE_DIRECTIONS, texts.SPINDLE_NAMES)
        self.coolant = _combo(COOLANT_MODES, texts.COOLANT_NAMES)
        form.addRow(texts.TOOL_NUMBER, self.number)
        form.addRow(texts.TOOLLIB_OFFSET, self.offset)
        form.addRow(texts.TOOL_NAME, self.name)
        form.addRow(texts.TOOL_TYPE, self.type)
        form.addRow(texts.TOOL_SPINDLE, self.spindle)
        form.addRow(texts.TOOL_COOLANT, self.coolant)
        col.addWidget(general)

        geometry = QGroupBox(texts.TOOL_GROUP_GEOMETRY)
        form = QFormLayout(geometry)
        self.diameter = _dspin(0.0, 200.0, 3, " mm")
        self.diameter.setObjectName("tool_diameter")
        self.length = _dspin(0.0, 500.0, 2, " mm")
        self.flute_length = _dspin(0.0, 500.0, 2, " mm")
        self.flutes = QSpinBox()
        self.flutes.setRange(1, 12)
        self.corner_radius = _dspin(0.0, 100.0, 3, " mm")
        self.tip_angle = _dspin(1.0, 179.0, 1, " °")
        self.max_stepdown = _dspin(0.0, 500.0, 2, " mm")
        self.max_depth = _dspin(0.0, 500.0, 2, " mm")
        form.addRow(texts.TOOL_DIAMETER, self.diameter)
        form.addRow(texts.TOOL_LENGTH, self.length)
        form.addRow(texts.TOOL_FLUTE_LENGTH, self.flute_length)
        form.addRow(texts.TOOL_FLUTES, self.flutes)
        form.addRow(texts.TOOL_CORNER_RADIUS, self.corner_radius)
        form.addRow(texts.TOOL_TIP_ANGLE, self.tip_angle)
        form.addRow(texts.TOOL_MAX_STEPDOWN, self.max_stepdown)
        form.addRow(texts.TOOL_MAX_DEPTH, self.max_depth)
        self._geometry_form = form
        col.addWidget(geometry)

        cutting = QGroupBox(texts.TOOL_GROUP_CUTTING)
        form = QFormLayout(cutting)
        self.feed_mode = _combo(FEED_MODES, texts.FEED_MODE_NAMES)
        self.fz = _dspin(0.0, 5.0, 4, " mm")
        self.vc = _dspin(0.0, 3000.0, 1, " m/min", texts.TOOL_VC_EMPTY)
        self.rpm = _dspin(0.0, 100000.0, 0, " 1/min")
        self.feed_xy = _dspin(0.0, 100000.0, 0, " mm/min")
        self.feed_z = _dspin(0.0, 100000.0, 0, " mm/min", texts.TOOL_FEED_Z_EMPTY)
        form.addRow(texts.TOOL_FEED_MODE, self.feed_mode)
        form.addRow(texts.TOOL_FZ, self.fz)
        form.addRow(texts.TOOL_VC, self.vc)
        form.addRow(texts.TOOL_RPM, self.rpm)
        form.addRow(texts.TOOL_FEED_XY, self.feed_xy)
        form.addRow(texts.TOOL_FEED_Z, self.feed_z)
        self._cutting_form = form
        col.addWidget(cutting)

        buttons = QHBoxLayout()
        self.save_button = QPushButton(texts.TOOL_SAVE)
        self.save_button.setObjectName("tool_save")
        self.save_button.setToolTip(texts.TOOL_SAVE_TIP)
        self.save_button.clicked.connect(self.save)
        self.revert_button = QPushButton(texts.TOOL_REVERT)
        self.revert_button.clicked.connect(lambda: self._show(self.current_tool()))
        buttons.addStretch(1)
        buttons.addWidget(self.revert_button)
        buttons.addWidget(self.save_button)
        col.addLayout(buttons)
        col.addStretch(1)

        self.preview = ToolPreview()
        for w in self._value_widgets():
            if isinstance(w, QLineEdit):
                w.textEdited.connect(self._edited)
            elif isinstance(w, QComboBox):
                w.currentIndexChanged.connect(self._edited)
            elif isinstance(w, (QSpinBox, QDoubleSpinBox)):
                w.valueChanged.connect(self._edited)
        return panel

    def _build_result(self) -> QWidget:
        box = QGroupBox(texts.TOOL_GROUP_RESULT)
        grid = QGridLayout(box)
        self.material = QComboBox()
        self.material.setObjectName("tool_material")
        self.material.currentIndexChanged.connect(self.update_result)
        grid.addWidget(QLabel(texts.TOOL_MATERIAL), 0, 0)
        grid.addWidget(self.material, 0, 1)
        self.result_label = QLabel()
        self.result_label.setObjectName("tool_result")
        self.result_label.setWordWrap(True)
        grid.addWidget(self.result_label, 1, 0, 1, 2)
        self.warning_label = QLabel()
        self.warning_label.setWordWrap(True)
        self.warning_label.setStyleSheet("color: #9a5b00;")
        self.warning_label.setMinimumHeight(64)  # Platz für bis zu vier Zeilen Hinweise
        self.result_label.setMinimumHeight(36)
        grid.addWidget(self.warning_label, 2, 0, 1, 2)
        return box

    def _value_widgets(self) -> list[QWidget]:
        return [
            self.number, self.offset, self.name, self.type, self.spindle, self.coolant,
            self.diameter, self.length, self.flute_length, self.flutes, self.corner_radius,
            self.tip_angle, self.max_stepdown, self.max_depth, self.feed_mode, self.fz,
            self.vc, self.rpm, self.feed_xy, self.feed_z,
        ]

    # --- Liste ---------------------------------------------------------------------
    def _fill_list(self) -> None:
        self.table.blockSignals(True)
        self.table.setRowCount(0)
        for t in self.store.tools.values():
            row = self.table.rowCount()
            self.table.insertRow(row)
            values = (f"T{t.number}", t.name, texts.TOOL_TYPE_NAMES.get(t.type, t.type),
                      _num(t.diameter))
            for col, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setData(Qt.ItemDataRole.UserRole, t.id)
                self.table.setItem(row, col, item)
            if t.id == self.current_id:
                self.table.selectRow(row)
        self.table.blockSignals(False)

    def _fill_materials(self) -> None:
        current = self.material.currentText() or self._material_name()
        self.material.blockSignals(True)
        self.material.clear()
        for m in self.store.materials:
            self.material.addItem(m.name)
        index = self.material.findText(current)
        self.material.setCurrentIndex(max(index, 0))
        self.material.blockSignals(False)
        self.update_result()

    def set_material(self, name: str) -> None:
        """Material des Rohteils vorwählen."""
        index = self.material.findText(name)
        if index >= 0:
            self.material.setCurrentIndex(index)

    def _table_selected(self) -> None:
        items = self.table.selectedItems()
        if not items:
            return
        new_id = str(items[0].data(Qt.ItemDataRole.UserRole))
        if new_id == self.current_id:
            return
        if not self._confirm_leave():
            self._fill_list()  # Auswahl zurücksetzen
            return
        self.select(new_id)

    def select(self, tid: str) -> None:
        """Werkzeug zum Bearbeiten wählen."""
        self.current_id = tid
        self._fill_list()
        self._show(self.store.tools.get(tid))

    def current_tool(self) -> Tool | None:
        """Gespeicherte Fassung des gewählten Werkzeugs."""
        return self.store.tools.get(self.current_id) if self.current_id else None

    def _confirm_leave(self) -> bool:
        """Ungespeicherte Änderungen: übernehmen, verwerfen oder abbrechen."""
        if not self.dirty:
            return True
        answer = QMessageBox.question(
            self, texts.TOOL_GROUP_GENERAL, texts.TOOL_UNSAVED,
            QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard
            | QMessageBox.StandardButton.Cancel,
        )
        if answer == QMessageBox.StandardButton.Save:
            return self.save()
        return answer == QMessageBox.StandardButton.Discard

    # --- Formular ------------------------------------------------------------------
    def _show(self, tool: Tool | None) -> None:
        self._loading = True
        enabled = tool is not None
        for w in self._value_widgets():
            w.setEnabled(enabled)
        if tool is not None:
            self.number.setValue(tool.number)
            self.offset.setValue(tool.offset_number)
            self.name.setText(tool.name)
            self.type.setCurrentIndex(max(self.type.findData(tool.type), 0))
            self.spindle.setCurrentIndex(max(self.spindle.findData(tool.spindle), 0))
            self.coolant.setCurrentIndex(max(self.coolant.findData(tool.coolant), 0))
            self.diameter.setValue(tool.diameter)
            self.length.setValue(tool.length)
            self.flute_length.setValue(tool.flute_length)
            self.flutes.setValue(tool.flutes)
            self.corner_radius.setValue(tool.corner_radius)
            self.tip_angle.setValue(tool.tip_angle)
            self.max_stepdown.setValue(tool.max_stepdown)
            self.max_depth.setValue(tool.max_depth)
            self.feed_mode.setCurrentIndex(max(self.feed_mode.findData(tool.feed_mode), 0))
            self.fz.setValue(tool.feed_per_tooth)
            self.vc.setValue(tool.cutting_speed or 0.0)
            self.rpm.setValue(tool.rpm or 0.0)
            self.feed_xy.setValue(tool.feed_xy or 0.0)
            self.feed_z.setValue(tool.feed_z or 0.0)
        self._loading = False
        self.dirty = False
        self._update_visibility()
        self.save_button.setEnabled(False)
        self.revert_button.setEnabled(False)
        self.preview.set_tool(tool)
        self.update_result()

    def tool_from_form(self) -> Tool:
        """Werkzeug aus den Feldern."""
        number = self.number.value()
        return Tool(
            id=tool_id(number),
            number=number,
            offset_number=self.offset.value(),
            name=self.name.text().strip() or texts.TOOL_NEW,
            type=str(self.type.currentData()),
            diameter=self.diameter.value(),
            length=self.length.value(),
            flute_length=self.flute_length.value(),
            flutes=self.flutes.value(),
            spindle=str(self.spindle.currentData()),
            coolant=str(self.coolant.currentData()),
            max_stepdown=self.max_stepdown.value(),
            max_depth=self.max_depth.value(),
            feed_mode=str(self.feed_mode.currentData()),
            feed_per_tooth=self.fz.value(),
            cutting_speed=self.vc.value() or None,
            rpm=self.rpm.value() or None,
            feed_xy=self.feed_xy.value() or None,
            feed_z=self.feed_z.value() or None,
            corner_radius=self.corner_radius.value(),
            tip_angle=self.tip_angle.value(),
        )

    def _edited(self) -> None:
        if self._loading or self.current_id is None:
            return
        self.dirty = True
        self.save_button.setEnabled(True)
        self.revert_button.setEnabled(True)
        self._update_visibility()
        self.preview.set_tool(self.tool_from_form())
        self.update_result()

    def _update_visibility(self) -> None:
        kind = str(self.type.currentData())
        calculated = self.feed_mode.currentData() == "calculated"
        rows = (
            (self._geometry_form, self.corner_radius, kind == "bull"),
            (self._geometry_form, self.tip_angle, kind in ("vbit", "drill")),
            (self._cutting_form, self.fz, calculated),
            (self._cutting_form, self.vc, calculated),
            (self._cutting_form, self.rpm, not calculated),
            (self._cutting_form, self.feed_xy, not calculated),
        )
        for form, widget, visible in rows:
            form.setRowVisible(widget, visible)

    def update_result(self) -> None:
        """Schnittdaten für das gewählte Material anzeigen."""
        self.warning_label.setText("")
        if self.current_id is None:
            self.result_label.setText(texts.TOOL_NO_SELECTION)
            return
        tool = self.tool_from_form()
        material = self.store.material(self.material.currentText()) or Material("?", 0.0)
        machine = self._machine()
        warnings = tool.problems()
        try:
            c = compute_cutting(tool, material, machine.max_rpm)
        except ValueError as exc:
            self.result_label.setText(texts.TOOL_RESULT_ERROR.format(error=exc))
            return
        self.result_label.setText(
            texts.TOOL_RESULT.format(rpm=_num(c.rpm), feed=_num(c.feed_xy),
                                     plunge=_num(c.feed_z))
        )
        if c.limited:
            warnings.insert(0, texts.TOOL_RESULT_LIMITED.format(max=_num(machine.max_rpm)))
        self.warning_label.setText("\n".join(warnings))

    # --- Befehle -------------------------------------------------------------------
    def save(self) -> bool:
        """Formular als Werkzeug speichern. False bei Fehlern."""
        if self.current_id is None:
            return False
        tool = self.tool_from_form()
        other = self.store.tools.get(tool.id)
        if other is not None and tool.id != self.current_id:
            self.message.emit(texts.TOOL_NUMBER_TAKEN.format(n=tool.number, name=other.name))
            return False
        problems = tool.problems()
        if problems:
            self.message.emit(problems[0])
            return False
        old = self.current_id
        self.current_id = tool.id
        self.store.put_tool(tool, old)
        self._show(tool)
        self.message.emit(texts.TOOL_SAVED.format(n=tool.number, name=tool.name))
        return True

    def new_tool(self) -> None:
        """Neues Werkzeug mit der kleinsten freien Nummer anlegen."""
        if not self._confirm_leave():
            return
        n = self.store.free_number()
        tool = Tool(id=tool_id(n), number=n, offset_number=n, name=texts.TOOL_NEW)
        self.store.put_tool(tool)
        self.select(tool.id)
        self.name.setFocus()
        self.name.selectAll()

    def copy_tool(self) -> None:
        """Gewähltes Werkzeug unter neuer Nummer kopieren."""
        tool = self.current_tool()
        if tool is None or not self._confirm_leave():
            return
        n = self.store.free_number()
        copy = replace(renumber(tool, n), offset_number=n, name=f"{tool.name} (Kopie)")
        self.store.put_tool(copy)
        self.select(copy.id)

    def delete_tool(self, confirm: bool = True) -> None:
        """Gewähltes Werkzeug löschen (mit Rückfrage)."""
        tool = self.current_tool()
        if tool is None:
            return
        if confirm:
            answer = QMessageBox.question(
                self, texts.TOOL_DELETE, texts.TOOL_ASK_DELETE.format(n=tool.number, name=tool.name)
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
        self.store.remove_tool(tool.id)
        self.message.emit(texts.TOOL_DELETED.format(n=tool.number, name=tool.name))
        self.current_id = None
        first = next(iter(self.store.tools), None)
        if first:
            self.select(first)
        else:
            self._show(None)

    def edit_materials(self) -> None:
        """Materialtabelle bearbeiten."""
        dialog = MaterialsDialog(self.store.materials, self)
        if dialog.exec():
            self.store.set_materials(dialog.materials())
