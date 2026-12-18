"""Reiter „5 Bearbeitungen“ (M7): Taschen und Konturen anlegen und einstellen.

Rechts die Zeichnung mit den Fräsbahnen: Konturen anklicken (Umschalt für
mehrere), dann „Neue Tasche“ oder „Neue Kontur“. Links die Einstellungen der
gewählten Bearbeitung; „Übernehmen und berechnen“ rechnet die Bahn neu.
"""

from __future__ import annotations

from dataclasses import replace

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from openmill.cam.operations import (
    DIRECTIONS,
    ENTRY_TYPES,
    LEAD_TYPES,
    SIDES,
    Entry,
    Lead,
    Operation,
    Tabs,
)
from openmill.core.document import Document
from openmill.ui import texts
from openmill.ui.canvas import Canvas
from openmill.ui.operations_model import OperationsModel


def _spin(lo: float, hi: float, decimals: int, suffix: str, name: str = "") -> QDoubleSpinBox:
    box = QDoubleSpinBox()
    box.setRange(lo, hi)
    box.setDecimals(decimals)
    box.setSuffix(suffix)
    if name:
        box.setObjectName(name)
    return box


def _combo(keys: tuple[str, ...], names: dict[str, str]) -> QComboBox:
    box = QComboBox()
    for k in keys:
        box.addItem(names[k], k)
    return box


def _set(box: QComboBox, key: str) -> None:
    box.setCurrentIndex(max(box.findData(key), 0))


class OperationsPage(QWidget):
    """Bearbeitungen einstellen."""

    message = Signal(str)
    current_changed = Signal(str)

    def __init__(self, doc: Document, model: OperationsModel,
                 parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.model = model
        self.current_id: str | None = None
        self.canvas = Canvas(doc)
        self.canvas.setObjectName("operations_canvas")
        self._geometry: tuple[str, ...] = ()

        scroll = QScrollArea()
        scroll.setWidget(self._build_form())
        scroll.setWidgetResizable(True)
        scroll.setMinimumWidth(360)
        scroll.setMaximumWidth(440)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(scroll)
        layout.addWidget(self.canvas, 1)
        model.changed.connect(self._model_changed)
        model.store.tools_changed.connect(self._fill_tools)
        self._fill_tools()
        self.show_op(None)

    # --- Aufbau ------------------------------------------------------------------
    def _build_form(self) -> QWidget:
        panel = QWidget()
        col = QVBoxLayout(panel)
        row = QHBoxLayout()
        self.new_pocket = QPushButton(texts.OP_NEW_POCKET)
        self.new_pocket.clicked.connect(lambda: self.create_op("pocket"))
        self.new_profile = QPushButton(texts.OP_NEW_PROFILE)
        self.new_profile.clicked.connect(lambda: self.create_op("profile"))
        row.addWidget(self.new_pocket)
        row.addWidget(self.new_profile)
        col.addLayout(row)
        self.hint = QLabel(texts.OP_NO_SELECTION)
        self.hint.setWordWrap(True)
        self.hint.setStyleSheet("color: #6b7280;")
        col.addWidget(self.hint)

        general = QGroupBox(texts.OP_GROUP_GENERAL)
        form = QFormLayout(general)
        self.name = QLineEdit()
        self.name.setObjectName("op_name")
        self.type_label = QLabel()
        self.tool = QComboBox()
        self.tool.setObjectName("op_tool")
        geo = QHBoxLayout()
        self.geometry_label = QLabel()
        take = QPushButton(texts.OP_GEOMETRY_TAKE)
        take.setToolTip(texts.OP_GEOMETRY_TAKE_TIP)
        take.clicked.connect(self.take_selection)
        geo.addWidget(self.geometry_label, 1)
        geo.addWidget(take)
        self.direction = _combo(DIRECTIONS, texts.DIRECTION_NAMES)
        form.addRow(texts.OP_NAME, self.name)
        form.addRow(texts.OP_TYPE, self.type_label)
        form.addRow(texts.OP_TOOL, self.tool)
        form.addRow(texts.OP_GEOMETRY, geo)
        form.addRow(texts.OP_DIRECTION, self.direction)
        col.addWidget(general)

        depth = QGroupBox(texts.OP_GROUP_DEPTH)
        form = QFormLayout(depth)
        self.depth_spin = _spin(-1000, -0.001, 3, " mm", "op_depth")
        self.stepdown = _spin(0.01, 1000, 3, " mm", "op_stepdown")
        self.leave = _spin(-10, 50, 3, " mm")
        self.clearance = _spin(0.1, 500, 2, " mm")
        self.safe_z = _spin(0.1, 1000, 2, " mm")
        form.addRow(texts.OP_DEPTH, self.depth_spin)
        form.addRow(texts.OP_STEPDOWN, self.stepdown)
        form.addRow(texts.OP_LEAVE, self.leave)
        form.addRow(texts.OP_CLEARANCE, self.clearance)
        form.addRow(texts.OP_SAFE_Z, self.safe_z)
        col.addWidget(depth)

        self.profile_box = QGroupBox(texts.OP_GROUP_PROFILE)
        form = QFormLayout(self.profile_box)
        self.side = _combo(SIDES, texts.SIDE_NAMES)
        self.side.setObjectName("op_side")
        self.lead = _combo(LEAD_TYPES, texts.LEAD_NAMES)
        self.lead_size = _spin(0, 100, 2, " mm")
        self.tab_count = QSpinBox()
        self.tab_count.setRange(0, 50)
        self.tab_width = _spin(0.5, 200, 2, " mm")
        self.tab_height = _spin(0.1, 100, 2, " mm")
        form.addRow(texts.OP_SIDE, self.side)
        form.addRow(texts.OP_LEAD, self.lead)
        form.addRow(texts.OP_LEAD_SIZE, self.lead_size)
        form.addRow(texts.OP_TABS, self.tab_count)
        form.addRow(texts.OP_TAB_WIDTH, self.tab_width)
        form.addRow(texts.OP_TAB_HEIGHT, self.tab_height)
        col.addWidget(self.profile_box)

        self.pocket_box = QGroupBox(texts.OP_GROUP_POCKET)
        form = QFormLayout(self.pocket_box)
        self.stepover = _spin(1, 100, 0, " %", "op_stepover")
        self.entry = _combo(ENTRY_TYPES, texts.ENTRY_NAMES)
        self.entry.setObjectName("op_entry")
        self.entry_radius = _spin(0.1, 100, 2, " mm")
        self.entry_angle = _spin(0.5, 45, 1, " °")
        form.addRow(texts.OP_STEPOVER, self.stepover)
        form.addRow(texts.OP_ENTRY, self.entry)
        form.addRow(texts.OP_ENTRY_RADIUS, self.entry_radius)
        form.addRow(texts.OP_ENTRY_ANGLE, self.entry_angle)
        col.addWidget(self.pocket_box)

        self.apply_button = QPushButton(texts.OP_APPLY)
        self.apply_button.setObjectName("op_apply")
        self.apply_button.clicked.connect(self.apply)
        col.addWidget(self.apply_button)
        self.warnings = QLabel()
        self.warnings.setObjectName("op_warnings")
        self.warnings.setWordWrap(True)
        col.addWidget(self.warnings)
        col.addStretch(1)
        self._form_boxes = [general, depth, self.profile_box, self.pocket_box]
        return panel

    def _fill_tools(self) -> None:
        current = self.tool.currentData()
        self.tool.blockSignals(True)
        self.tool.clear()
        for t in self.model.store.tools.values():
            self.tool.addItem(f"T{t.number} – {t.name} (Ø{t.diameter:g})", t.id)
        if current is not None:
            _set(self.tool, str(current))
        self.tool.blockSignals(False)

    # --- Anzeigen --------------------------------------------------------------------
    def set_document(self, doc: Document) -> None:
        self.canvas.set_document(doc)
        self.show_op(None)

    def show_op(self, op_id: str | None) -> None:
        """Bearbeitung ins Formular laden (None = keine)."""
        op = self.model.find(op_id) if op_id else None
        self.current_id = op.id if op else None
        for box in self._form_boxes:
            box.setEnabled(op is not None)
        self.apply_button.setEnabled(op is not None)
        self.hint.setVisible(op is None)
        if op is None:
            self.warnings.setText("")
            self.canvas.active_op = None
            self._refresh_paths()
            return
        self.name.setText(op.name)
        self.type_label.setText(texts.OP_TYPE_NAMES[op.type])
        if self.tool.findData(op.tool) < 0:
            self.tool.addItem(texts.OP_TOOL_MISSING.format(id=op.tool), op.tool)
        _set(self.tool, op.tool)
        self._geometry = op.geometry
        self.geometry_label.setText(texts.OP_GEOMETRY_COUNT.format(count=len(op.geometry)))
        _set(self.direction, op.direction)
        self.depth_spin.setValue(op.depth)
        self.stepdown.setValue(op.stepdown)
        self.leave.setValue(op.stock_to_leave)
        self.clearance.setValue(op.clearance)
        self.safe_z.setValue(op.safe_z)
        _set(self.side, op.side)
        _set(self.lead, op.lead_in.type)
        self.lead_size.setValue(op.lead_in.radius)
        self.tab_count.setValue(op.tabs.count)
        self.tab_width.setValue(op.tabs.width)
        self.tab_height.setValue(op.tabs.height)
        self.stepover.setValue(op.stepover_pct)
        _set(self.entry, op.entry.type)
        self.entry_radius.setValue(op.entry.radius)
        self.entry_angle.setValue(op.entry.angle)
        self.profile_box.setVisible(op.type == "profile")
        self.pocket_box.setVisible(op.type == "pocket")
        self.canvas.active_op = op.id
        self.canvas.set_selection(set(op.geometry) & {e.id for e in self.canvas.doc.entities})
        self._show_warnings()
        self._refresh_paths()

    def _show_warnings(self) -> None:
        op = self.model.find(self.current_id) if self.current_id else None
        if op is None:
            return
        warnings = self.model.warnings(op)
        self.warnings.setText("\n".join(f"• {w}" for w in warnings) or texts.OP_WARNINGS_NONE)
        self.warnings.setStyleSheet("color: #9a5b00;" if warnings else "color: #2e7d32;")

    def _refresh_paths(self) -> None:
        self.canvas.toolpaths = self.model.visible_paths()
        self.canvas.update()

    def _model_changed(self) -> None:
        if self.current_id and self.model.find(self.current_id) is None:
            self.show_op(None)
            return
        self._show_warnings()
        self._refresh_paths()

    # --- Befehle ---------------------------------------------------------------------
    def selected_ids(self) -> list[str]:
        return [e.id for e in self.canvas.doc.entities if e.id in self.canvas.selected]

    def create_op(self, kind: str) -> Operation | None:
        """Neue Bearbeitung aus den gewählten Elementen."""
        ids = self.selected_ids()
        if not ids:
            self.message.emit(texts.OP_NEED_GEOMETRY.format(kind=texts.OP_TYPE_NAMES[kind]))
            return None
        tool = str(self.tool.currentData()) if self.tool.currentData() else None
        op = self.model.new(kind, ids, tool)
        self.show_op(op.id)
        self.current_changed.emit(op.id)
        self._report(op)
        return op

    def take_selection(self) -> None:
        """Gewählte Elemente werden die Konturen der Bearbeitung (wirkt nach „Übernehmen“)."""
        ids = self.selected_ids()
        if ids:
            self._geometry = tuple(ids)
            self.geometry_label.setText(texts.OP_GEOMETRY_COUNT.format(count=len(ids)))

    def op_from_form(self) -> Operation | None:
        op = self.model.find(self.current_id) if self.current_id else None
        if op is None:
            return None
        return replace(
            op,
            name=self.name.text().strip() or op.name,
            tool=str(self.tool.currentData()),
            geometry=self._geometry,
            direction=str(self.direction.currentData()),
            depth=self.depth_spin.value(),
            stepdown=self.stepdown.value(),
            stock_to_leave=self.leave.value(),
            clearance=self.clearance.value(),
            safe_z=self.safe_z.value(),
            side=str(self.side.currentData()),
            lead_in=Lead(str(self.lead.currentData()), self.lead_size.value()),
            tabs=Tabs(self.tab_count.value(), self.tab_width.value(), self.tab_height.value()),
            stepover_pct=self.stepover.value(),
            entry=Entry(str(self.entry.currentData()), self.entry_radius.value(),
                        self.entry_angle.value()),
        )

    def apply(self) -> None:
        """Formular übernehmen und neu berechnen."""
        op = self.op_from_form()
        if op is None:
            return
        self.model.update(op)
        self._report(op)

    def _report(self, op: Operation) -> None:
        path = self.model.paths.get(op.id)
        if path is not None:
            self.message.emit(texts.OP_COMPUTED.format(name=op.name, moves=len(path.motions())))
        self._show_warnings()
