"""Fenster „Bearbeitung“: Tasche oder Kontur einstellen, in Reitern mit Erklärbild.

Aufgebaut wie in alphaCAM gewohnt: Reiter „Allgemein“, „Ebenen und Schnitte“,
„Bearbeitungsdaten“ und „Werkzeug“. Neben den Feldern zeigt ein Bild, was der
Wert bedeutet; das Feld mit dem Cursor ist im Bild hervorgehoben. Die Bilder
sind eigene, einfache Zeichnungen (Schnitt durchs Rohteil bzw. Draufsicht).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace

from PySide6.QtCore import QEvent, QObject, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QPainter, QPainterPath, QPaintEvent, QPen
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSizePolicy,
    QSpinBox,
    QTabWidget,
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
from openmill.ui import texts
from openmill.ui.operations_model import OperationsModel
from openmill.ui.tool_preview import ToolPreview

COLOR_STOCK = QColor("#d9b98a")
COLOR_STOCK_EDGE = QColor("#8a6a3f")
COLOR_POCKET = QColor("#c0392b")
COLOR_LINE = QColor("#37474f")
COLOR_HI = QColor("#1e88e5")
COLOR_PATH = QColor("#2e7d32")


def _spin(lo: float, hi: float, decimals: int, suffix: str, name: str = "") -> QDoubleSpinBox:
    box = QDoubleSpinBox()
    box.setRange(lo, hi)
    box.setDecimals(decimals)
    box.setSuffix(suffix)
    if name:
        box.setObjectName(name)
    return box


def _combo(keys: tuple[str, ...], names: dict[str, str], name: str = "") -> QComboBox:
    box = QComboBox()
    for k in keys:
        box.addItem(names[k], k)
    if name:
        box.setObjectName(name)
    return box


def _set(box: QComboBox, key: str) -> None:
    box.setCurrentIndex(max(box.findData(key), 0))


# ---------------------------------------------------------------------------
# Erklärbilder
# ---------------------------------------------------------------------------
class _Diagram(QWidget):
    """Grundklasse: Bild mit hervorhebbarem Begriff."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.highlight = ""
        self.kind = "pocket"
        self.setMinimumSize(260, 200)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def set_highlight(self, key: str) -> None:
        self.highlight = key
        self.update()

    def set_kind(self, kind: str) -> None:
        self.kind = kind
        self.update()

    def _pen(self, key: str, width: float = 1.5) -> QPen:
        hi = key == self.highlight
        pen = QPen(COLOR_HI if hi else COLOR_LINE, width + (1.5 if hi else 0))
        return pen

    def _label(self, p: QPainter, x: float, y: float, text: str, key: str,
               align: Qt.AlignmentFlag = Qt.AlignmentFlag.AlignLeft) -> None:
        font = QFont(p.font())
        font.setBold(key == self.highlight)
        p.setFont(font)
        p.setPen(COLOR_HI if key == self.highlight else COLOR_LINE)
        rect = QRectF(x, y - 9, 120, 18)
        if align == Qt.AlignmentFlag.AlignRight:
            rect = QRectF(x - 120, y - 9, 120, 18)
        p.drawText(rect, int(align | Qt.AlignmentFlag.AlignVCenter), text)


class HeightsDiagram(_Diagram):
    """Schnitt durchs Rohteil: sichere Höhe, Annäherung, Oberseite, Zustellung, Endtiefe."""

    def paintEvent(self, event: QPaintEvent) -> None:  # Qt-Methodenname
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        left, right = 10.0, w - 125.0
        top_y = h * 0.42
        bottom_y = h - 18.0
        safe_y, clear_y = h * 0.10, h * 0.28
        depth_y = top_y + (bottom_y - top_y) * 0.72
        step_y = top_y + (depth_y - top_y) * 0.5
        # Rohteil mit Tasche
        p.setPen(QPen(COLOR_STOCK_EDGE, 1.2))
        p.setBrush(QBrush(COLOR_STOCK))
        pocket_l, pocket_r = left + (right - left) * 0.22, left + (right - left) * 0.78
        path = QPainterPath()
        path.moveTo(left, top_y)
        path.lineTo(pocket_l, top_y)
        path.lineTo(pocket_l, depth_y)
        path.lineTo(pocket_r, depth_y)
        path.lineTo(pocket_r, top_y)
        path.lineTo(right, top_y)
        path.lineTo(right, bottom_y)
        path.lineTo(left, bottom_y)
        path.closeSubpath()
        p.drawPath(path)
        p.setBrush(QBrush(QColor(COLOR_POCKET.red(), COLOR_POCKET.green(),
                                 COLOR_POCKET.blue(), 60)))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawRect(QRectF(pocket_l, top_y, pocket_r - pocket_l, depth_y - top_y))
        # Werkzeug über der Tasche
        tx = (pocket_l + pocket_r) / 2
        p.setBrush(QBrush(QColor("#9aa3b5")))
        p.setPen(QPen(COLOR_LINE, 1))
        p.drawRect(QRectF(tx - 7, clear_y - 34, 14, 34))
        # Höhenlinien
        rows = (
            (safe_y, texts.OPD_PIC_SAFE_Z, "safe_z", Qt.PenStyle.DashLine),
            (clear_y, texts.OPD_PIC_CLEARANCE, "clearance", Qt.PenStyle.DashLine),
            (top_y, texts.OPD_PIC_TOP, "top", Qt.PenStyle.SolidLine),
            (step_y, texts.OPD_PIC_STEPDOWN, "stepdown", Qt.PenStyle.DotLine),
            (depth_y, texts.OPD_PIC_DEPTH, "depth", Qt.PenStyle.SolidLine),
        )
        for y, text, key, style in rows:
            pen = self._pen(key)
            pen.setStyle(style)
            p.setPen(pen)
            p.drawLine(QPointF(left, y), QPointF(right + 8, y))
            self._label(p, right + 12, y, text, key)
        p.end()


class PlanDiagram(_Diagram):
    """Draufsicht: Bahnabstand und Eintauchen (Tasche) bzw. Seite und Anfahren (Kontur)."""

    def paintEvent(self, event: QPaintEvent) -> None:  # Qt-Methodenname
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        box = QRectF(12, 20, w - 140, h - 40)
        p.setPen(QPen(COLOR_STOCK_EDGE, 1.2))
        p.setBrush(QBrush(COLOR_STOCK))
        p.drawRoundedRect(box, 14, 14)
        lx = box.right() + 14
        if self.kind == "pocket":
            # konzentrische Bahnen
            p.setBrush(Qt.BrushStyle.NoBrush)
            gap = min(box.width(), box.height()) / 9
            for i in range(1, 4):
                r = box.adjusted(gap * i, gap * i, -gap * i, -gap * i)
                p.setPen(self._pen("stepover" if i == 1 else "", 1.2))
                if i > 1:
                    p.setPen(QPen(COLOR_PATH, 1.2))
                p.drawRoundedRect(r, max(14 - 3 * i, 2), max(14 - 3 * i, 2))
            # Bahnabstand-Maß
            y = box.center().y()
            p.setPen(self._pen("stepover", 1.5))
            p.drawLine(QPointF(box.left() + gap, y), QPointF(box.left() + 2 * gap, y))
            self._label(p, lx, box.top() + 20, texts.OPD_STEPOVER, "stepover")
            # Leave
            p.setPen(self._pen("leave", 1.2))
            r = box.adjusted(4, 4, -4, -4)
            p.drawRoundedRect(r, 12, 12)
            self._label(p, lx, box.top() + 45, texts.OPD_LEAVE, "leave")
            # Helix
            c = box.center()
            p.setPen(self._pen("entry", 1.5))
            p.drawEllipse(c, gap * 0.6, gap * 0.6)
            self._label(p, lx, box.top() + 70, texts.OPD_ENTRY, "entry")
        else:
            inner = box.adjusted(box.width() * 0.25, box.height() * 0.25,
                                 -box.width() * 0.25, -box.height() * 0.25)
            p.setBrush(QBrush(QColor("#ffffff")))
            p.setPen(QPen(COLOR_LINE, 1.5))
            p.drawRect(inner)
            # Bahn je nach Seite: innen/außen
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(self._pen("side", 1.5))
            off = 8
            p.drawRect(inner.adjusted(off, off, -off, -off))
            self._label(p, lx, box.top() + 20, texts.OPD_SIDE, "side")
            # Anfahrbogen
            p.setPen(self._pen("lead", 1.5))
            start = QPointF(inner.center().x(), inner.top() + off)
            p.drawArc(QRectF(start.x() - 16, start.y(), 32, 32), 90 * 16, 90 * 16)
            self._label(p, lx, box.top() + 45, texts.OPD_LEAD, "lead")
            # Haftstellen
            p.setPen(self._pen("tabs", 3))
            for x in (inner.left() + inner.width() * 0.3, inner.left() + inner.width() * 0.7):
                y = inner.bottom() - off
                p.drawLine(QPointF(x, y - 4), QPointF(x, y + 4))
            self._label(p, lx, box.top() + 70, texts.OPD_TABS, "tabs")
            p.setPen(self._pen("leave", 1.0))
            p.drawRect(inner.adjusted(3, 3, -3, -3))
            self._label(p, lx, box.top() + 95, texts.OPD_LEAVE, "leave")
        p.end()


class _FocusWatcher(QObject):
    """Meldet, welches Feld gerade den Cursor hat (für die Hervorhebung im Bild)."""

    focused = Signal(str)

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:  # Qt-Methodenname
        if event.type() == QEvent.Type.FocusIn:
            self.focused.emit(str(obj.property("diagram_key") or ""))
        return False


# ---------------------------------------------------------------------------
# Fenster
# ---------------------------------------------------------------------------
class OperationDialog(QDialog):
    """Einstellungen einer Bearbeitung; OK übernimmt und berechnet neu."""

    def __init__(self, op: Operation, model: OperationsModel,
                 selection: Callable[[], list[str]] | None = None,
                 parent: QWidget | None = None, template_mode: bool = False) -> None:
        super().__init__(parent)
        self.setObjectName("operation_dialog")
        self.model = model
        self.op = op
        self.template_mode = template_mode
        """Schritt einer Vorlage bearbeiten: keine Konturen, nichts berechnen."""
        self._selection = selection or (lambda: [])
        self._geometry = op.geometry
        kind_name = texts.OP_TYPE_NAMES[op.type]
        self.setWindowTitle(texts.OPD_TITLE.format(kind=kind_name, name=op.name))
        self._watch = _FocusWatcher(self)

        self.tabs = QTabWidget()
        self.tabs.setObjectName("operation_tabs")
        self.heights = HeightsDiagram()
        self.plan = PlanDiagram()
        self.plan.set_kind(op.type)
        self._watch.focused.connect(self.heights.set_highlight)
        self._watch.focused.connect(self.plan.set_highlight)
        self.tabs.addTab(self._general_tab(), texts.OPD_TAB_GENERAL)
        self.tabs.addTab(self._heights_tab(), texts.OPD_TAB_HEIGHTS)
        self.tabs.addTab(self._data_tab(), texts.OPD_TAB_DATA)
        self.tabs.addTab(self._tool_tab(), texts.OPD_TAB_TOOL)

        self.warnings = QLabel()
        self.warnings.setObjectName("op_warnings")
        self.warnings.setWordWrap(True)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
            | QDialogButtonBox.StandardButton.Apply
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText(texts.OPD_OK)
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(texts.OPD_CANCEL)
        buttons.button(QDialogButtonBox.StandardButton.Apply).setText(texts.OPD_APPLY)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        buttons.button(QDialogButtonBox.StandardButton.Apply).clicked.connect(self.apply)
        layout = QVBoxLayout(self)
        layout.addWidget(self.tabs, 1)
        layout.addWidget(self.warnings)
        layout.addWidget(buttons)
        self._load(op)
        self.resize(720, 460)

    # --- Reiter ----------------------------------------------------------------------
    def _watched(self, widget: QWidget, key: str) -> QWidget:
        widget.setProperty("diagram_key", key)
        widget.installEventFilter(self._watch)
        return widget

    @staticmethod
    def _with_picture(form: QFormLayout, picture: QWidget) -> QWidget:
        page = QWidget()
        row = QHBoxLayout(page)
        left = QWidget()
        left.setLayout(form)
        left.setMinimumWidth(320)
        row.addWidget(left)
        row.addWidget(picture, 1)
        return page

    def _general_tab(self) -> QWidget:
        form = QFormLayout()
        self.name = QLineEdit()
        self.name.setObjectName("op_name")
        self.type_label = QLabel()
        self.tool = QComboBox()
        self.tool.setObjectName("op_tool")
        for t in self.model.store.tools.values():
            self.tool.addItem(f"T{t.number} – {t.name} (Ø{t.diameter:g})", t.id)
        self.tool.currentIndexChanged.connect(self._tool_changed)
        geo = QHBoxLayout()
        self.geometry_label = QLabel()
        take = QPushButton(texts.OP_GEOMETRY_TAKE)
        take.setObjectName("op_take")
        take.setToolTip(texts.OPD_TAKE_TIP)
        take.clicked.connect(self.take_selection)
        geo.addWidget(self.geometry_label, 1)
        geo.addWidget(take)
        self.direction = _combo(DIRECTIONS, texts.DIRECTION_NAMES, "op_direction")
        self.side = _combo(SIDES, texts.SIDE_NAMES, "op_side")
        form.addRow(texts.OP_NAME, self.name)
        form.addRow(texts.OP_TYPE, self.type_label)
        form.addRow(texts.OP_TOOL, self.tool)
        if not self.template_mode:
            form.addRow(texts.OP_GEOMETRY, geo)
        else:
            self.geometry_label.hide()
            take.hide()
        if self.op.type == "profile":
            # Erik (Video 5, 25.12.): Seite und Fräsrichtung legt man an der
            # Geometrie fest (NC-Pfade → Frässeite), nicht hier.
            self.direction.hide()
            self.side.hide()
            note = QLabel(texts.OPD_SIDE_FROM_GEOMETRY)
            note.setObjectName("op_side_note")
            note.setWordWrap(True)
            note.setStyleSheet("color: #6b7280")
            form.addRow("", note)
        else:
            # Erik (Video 6, 25.12.): auch bei der Tasche keine Fräsrichtung zeigen
            self.direction.hide()
            self.side.hide()
        self.general_plan = PlanDiagram()
        self.general_plan.set_kind(self.op.type)
        self._watch.focused.connect(self.general_plan.set_highlight)
        return self._with_picture(form, self.general_plan)

    def _update_direction_names(self) -> None:
        """Fräsrichtung mit Umlaufsinn beschriften, passend zur gewählten Seite."""
        side = str(self.side.currentData())
        for i in range(self.direction.count()):
            key = str(self.direction.itemData(i))
            sense = texts.DIRECTION_SENSE.get((side, key)) if self.op.type == "profile" else None
            name = texts.DIRECTION_NAMES[key]
            self.direction.setItemText(i, f"{name} – {sense}" if sense else name)
        hint = texts.SIDE_HINTS.get(side, "")
        if hasattr(self, "direction_hint"):
            self.direction_hint.setText(hint)

    def _heights_tab(self) -> QWidget:
        form = QFormLayout()
        self.safe_z = _spin(0.1, 1000, 2, " mm", "op_safe_z")
        self.clearance = _spin(0.1, 500, 2, " mm", "op_clearance")
        self.top_label = QLabel(texts.OPD_TOP_VALUE)
        self.depth_spin = _spin(-1000, -0.001, 3, " mm", "op_depth")
        self.stepdown = _spin(0.01, 1000, 3, " mm", "op_stepdown")
        self.passes = QLabel()
        self.passes.setObjectName("op_passes")
        self.depth_spin.valueChanged.connect(self._show_passes)
        self.stepdown.valueChanged.connect(self._show_passes)
        form.addRow(texts.OPD_SAFE_Z, self._watched(self.safe_z, "safe_z"))
        form.addRow(texts.OPD_CLEARANCE, self._watched(self.clearance, "clearance"))
        form.addRow(texts.OPD_TOP, self.top_label)
        form.addRow(texts.OPD_DEPTH, self._watched(self.depth_spin, "depth"))
        form.addRow(texts.OPD_STEPDOWN, self._watched(self.stepdown, "stepdown"))
        form.addRow(texts.OPD_PASSES, self.passes)
        return self._with_picture(form, self.heights)

    def _data_tab(self) -> QWidget:
        form = QFormLayout()
        self.leave = _spin(-10, 50, 3, " mm", "op_leave")
        form.addRow(texts.OP_LEAVE, self._watched(self.leave, "leave"))
        self.stepover = _spin(1, 100, 0, " %", "op_stepover")
        self.entry = _combo(ENTRY_TYPES, texts.ENTRY_NAMES, "op_entry")
        self.entry_radius = _spin(0.1, 100, 2, " mm")
        self.entry_angle = _spin(0.5, 45, 1, " °")
        self.lead = _combo(LEAD_TYPES, texts.LEAD_NAMES, "op_lead")
        self.lead_size = _spin(0, 100, 2, " mm")
        self.tab_count = QSpinBox()
        self.tab_count.setObjectName("op_tabs")
        self.tab_count.setRange(0, 50)
        self.tab_width = _spin(0.5, 200, 2, " mm")
        self.tab_height = _spin(0.1, 100, 2, " mm")
        if self.op.type == "pocket":
            form.addRow(texts.OP_STEPOVER, self._watched(self.stepover, "stepover"))
            form.addRow(texts.OP_ENTRY, self._watched(self.entry, "entry"))
            form.addRow(texts.OP_ENTRY_RADIUS, self._watched(self.entry_radius, "entry"))
            form.addRow(texts.OP_ENTRY_ANGLE, self._watched(self.entry_angle, "entry"))
        else:
            form.addRow(texts.OP_LEAD, self._watched(self.lead, "lead"))
            form.addRow(texts.OP_LEAD_SIZE, self._watched(self.lead_size, "lead"))
            form.addRow(texts.OP_TABS, self._watched(self.tab_count, "tabs"))
            form.addRow(texts.OP_TAB_WIDTH, self._watched(self.tab_width, "tabs"))
            form.addRow(texts.OP_TAB_HEIGHT, self._watched(self.tab_height, "tabs"))
        return self._with_picture(form, self.plan)

    def _tool_tab(self) -> QWidget:
        form = QFormLayout()
        self.tool_info = QLabel()
        self.tool_info.setObjectName("op_tool_info")
        self.tool_info.setWordWrap(True)
        form.addRow(self.tool_info)
        self.preview = ToolPreview()
        return self._with_picture(form, self.preview)

    # --- Daten -----------------------------------------------------------------------
    def _load(self, op: Operation) -> None:
        self.name.setText(op.name)
        self.type_label.setText(texts.OP_TYPE_NAMES[op.type])
        if self.tool.findData(op.tool) < 0:
            self.tool.addItem(texts.OP_TOOL_MISSING.format(id=op.tool), op.tool)
        _set(self.tool, op.tool)
        self.geometry_label.setText(texts.OP_GEOMETRY_COUNT.format(count=len(op.geometry)))
        _set(self.direction, op.direction)
        _set(self.side, op.side)
        self._update_direction_names()
        self.safe_z.setValue(op.safe_z)
        self.clearance.setValue(op.clearance)
        self.depth_spin.setValue(op.depth)
        self.stepdown.setValue(op.stepdown)
        self.leave.setValue(op.stock_to_leave)
        self.stepover.setValue(op.stepover_pct)
        _set(self.entry, op.entry.type)
        self.entry_radius.setValue(op.entry.radius)
        self.entry_angle.setValue(op.entry.angle)
        _set(self.lead, op.lead_in.type)
        self.lead_size.setValue(op.lead_in.radius)
        self.tab_count.setValue(op.tabs.count)
        self.tab_width.setValue(op.tabs.width)
        self.tab_height.setValue(op.tabs.height)
        self._tool_changed()
        self._show_passes()
        self._show_warnings()

    def _show_passes(self) -> None:
        step = self.stepdown.value()
        n = -(-abs(self.depth_spin.value()) // step) if step > 0 else 0
        self.passes.setText(str(int(n)))

    def _tool_changed(self) -> None:
        tool = self.model.store.tools.get(str(self.tool.currentData()))
        self.preview.set_tool(tool)
        if tool is None:
            self.tool_info.setText(texts.OP_TOOL_MISSING.format(id=self.tool.currentData()))
            return
        cut = self.model.cutting(tool)
        self.tool_info.setText(texts.OPD_TOOL_INFO.format(
            number=tool.number, name=tool.name, dia=f"{tool.diameter:g}", flutes=tool.flutes,
            rpm=f"{cut.rpm:.0f}", feed=f"{cut.feed_xy:.0f}", feed_z=f"{cut.feed_z:.0f}",
            stepdown=f"{tool.max_stepdown:g}",
        ))

    def _show_warnings(self) -> None:
        current = self.model.find(self.op.id) or self.op
        warnings = [w for w in current.problems()
                    if not (self.template_mode and w == "Keine Kontur gewählt.")]
        if not self.template_mode:
            warnings += self.model.warnings(current)
        self.warnings.setText("\n".join(f"• {w}" for w in warnings) or texts.OP_WARNINGS_NONE)
        self.warnings.setStyleSheet("color: #9a5b00;" if warnings else "color: #2e7d32;")

    def take_selection(self) -> None:
        """Gewählte Elemente der Zeichnung werden die Konturen (wirkt mit OK/Übernehmen)."""
        ids = self._selection()
        if ids:
            self._geometry = tuple(ids)
            self.geometry_label.setText(texts.OP_GEOMETRY_COUNT.format(count=len(ids)))

    def op_from_form(self) -> Operation:
        op = self.op
        result = replace(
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
        return result if self.template_mode else self.model.with_tool_side(result)

    def apply(self) -> None:
        """Übernehmen und neu berechnen, Fenster bleibt offen."""
        self.op = self.op_from_form()
        if not self.template_mode:
            self.model.update(self.op)
        self.setWindowTitle(texts.OPD_TITLE.format(kind=texts.OP_TYPE_NAMES[self.op.type],
                                                   name=self.op.name))
        self._show_warnings()

    def accept(self) -> None:  # Qt-Methodenname
        self.apply()
        super().accept()
