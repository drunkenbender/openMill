"""Fenster „Vorlage“: eine Fräs-Vorlage (Style) öffnen, ändern oder neu anlegen.

Erik (24.12.2026): „Die Vorlagen lassen sich nicht öffnen – das sind eigentlich
die Styles, welche sich bearbeiten und auf Geometrien anwenden lassen sollen.“

Erik (Video 4, 25.12.2026): oben stehen direkt die drei Werte, die man immer
ändert – Fräserdurchmesser, Frästiefe und Aufmaß – und die Art (Tasche oder
Schlichten). Den Namen legt man selbst fest; solange man ihn nicht anfasst,
wächst er mit den Werten mit. „Speichern“ legt eine **neue** Vorlage an,
die alte bleibt; „Überschreiben“ ersetzt sie.

Alles Weitere (Zustellung, Anfahren, …) steht unter „Weitere Einstellungen …“
im gewohnten Bearbeitungsfenster. Vorlagen mit mehreren Schritten zeigen
zusätzlich die Schrittliste.
"""

from __future__ import annotations

from dataclasses import replace

from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from openmill.cam.operations import Operation
from openmill.cam.templates import Template, TemplateStep, find_tool
from openmill.ui import texts
from openmill.ui.dialogs.operation_dialog import OperationDialog
from openmill.ui.operations_model import OperationsModel

KINDS = ("pocket", "profile")


def describe_step(n: int, step: TemplateStep) -> str:
    kind = texts.TPLD_KIND_NAMES.get(step.op.type, step.op.type)
    return texts.TPLD_STEP.format(
        n=n, kind=kind, dia=f"{step.tool_diameter:g}", depth=f"{abs(step.op.depth):g}",
        leave=f"{step.op.stock_to_leave:g}".replace(".", ","),
    )


def auto_name(steps: list[TemplateStep]) -> str:
    """Vorschlag wie in der Werkstatt: „Tasche D10 T05 AM0.5“, „Schlichten D06 T07“."""
    if not steps:
        return ""
    s = steps[0]
    kind = texts.TPLD_KIND_NAMES.get(s.op.type, s.op.type)
    name = f"{kind} D{s.tool_diameter:02g} T{abs(s.op.depth):02g}"
    if s.op.stock_to_leave > 1e-9:
        name += f" AM{s.op.stock_to_leave:g}"
    return name


def unique_name(name: str, taken: set[str]) -> str:
    """Name, der noch nicht vergeben ist („… (2)“, „… (3)“ …)."""
    if name not in taken:
        return name
    n = 2
    while f"{name} ({n})" in taken:
        n += 1
    return f"{name} ({n})"


class TemplateDialog(QDialog):
    """Vorlage bearbeiten; nach „Speichern“ steht in :attr:`template` das Ergebnis.

    :attr:`as_new` sagt, ob sie neu angelegt (Speichern) oder die geöffnete
    ersetzt werden soll (Überschreiben).
    """

    def __init__(self, template: Template | None, model: OperationsModel,
                 groups: list[str], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("template_dialog")
        self.model = model
        self.original = template
        self.template = template
        self.as_new = True
        self.steps: list[TemplateStep] = list(template.steps) if template else [
            self.new_step("pocket")]
        self._auto = template is None or template.name == auto_name(self.steps)
        self._filling = False
        self.setWindowTitle(texts.TPLD_TITLE.format(name=template.name) if template
                            else texts.TPLD_TITLE_NEW)
        self.name = QLineEdit(template.name if template else auto_name(self.steps))
        self.name.setObjectName("tpl_name")
        self.name.textEdited.connect(self._name_edited)
        self.group = QComboBox()
        self.group.setObjectName("tpl_group")
        self.group.setEditable(True)
        for g in groups:
            self.group.addItem(g)
        self.group.setCurrentText(template.group if template else texts.TPL_GROUP_OWN)

        # --- die drei Werte, die man immer ändert --------------------------------
        self.kind = QComboBox()
        self.kind.setObjectName("tpl_kind")
        for k in KINDS:
            self.kind.addItem(texts.TPLD_KIND_NAMES[k], k)
        self.diameter = QComboBox()
        self.diameter.setObjectName("tpl_diameter")
        self.diameter.setEditable(True)
        for d in sorted({t.diameter for t in model.store.tools.values()}):
            self.diameter.addItem(f"{d:g}", d)
        self.depth_spin = QDoubleSpinBox()
        self.depth_spin.setObjectName("tpl_depth")
        self.depth_spin.setRange(0.1, 500.0)
        self.depth_spin.setDecimals(2)
        self.depth_spin.setSuffix(" mm")
        self.leave = QDoubleSpinBox()
        self.leave.setObjectName("tpl_leave")
        self.leave.setRange(0.0, 20.0)
        self.leave.setDecimals(2)
        self.leave.setSingleStep(0.1)
        self.leave.setSuffix(" mm")
        form = QFormLayout()
        form.addRow(texts.TPLD_NAME, self.name)
        form.addRow(texts.TPLD_GROUP, self.group)
        form.addRow(texts.TPLD_KIND, self.kind)
        form.addRow(texts.TPLD_DIAMETER, self.diameter)
        form.addRow(texts.TPLD_DEPTH, self.depth_spin)
        form.addRow(texts.TPLD_LEAVE, self.leave)
        self.kind.currentIndexChanged.connect(lambda _i: self._values_changed())
        self.diameter.currentTextChanged.connect(lambda _t: self._values_changed())
        self.depth_spin.valueChanged.connect(lambda _v: self._values_changed())
        self.leave.valueChanged.connect(lambda _v: self._values_changed())

        more = QPushButton(texts.TPLD_MORE)
        more.setObjectName("tpl_more")
        more.setToolTip(texts.TPLD_MORE_TIP)
        more.clicked.connect(self.edit_step)
        add = QPushButton(texts.TPLD_ADD_STEP)
        add.setObjectName("tpl_add_step")
        add.setToolTip(texts.TPLD_ADD_STEP_TIP)
        add.clicked.connect(lambda: self.add_step("profile"))
        more_row = QHBoxLayout()
        more_row.addWidget(more)
        more_row.addWidget(add)
        more_row.addStretch(1)

        # --- Schrittliste (nur bei mehreren Schritten) ----------------------------
        self.steps_box = QWidget()
        self.list = QListWidget()
        self.list.setObjectName("tpl_steps")
        self.list.currentRowChanged.connect(lambda _r: self._show_step())
        self.list.itemDoubleClicked.connect(lambda _i: self.edit_step())
        side = QVBoxLayout()
        for text, slot, name in (
            (texts.TPLD_REMOVE, self.remove_step, "tpl_remove"),
            (texts.OP_UP, lambda: self.move_step(-1), "tpl_up"),
            (texts.OP_DOWN, lambda: self.move_step(1), "tpl_down"),
        ):
            b = QPushButton(text)
            b.setObjectName(name)
            b.clicked.connect(slot)
            side.addWidget(b)
        side.addStretch(1)
        box = QVBoxLayout(self.steps_box)
        box.setContentsMargins(0, 0, 0, 0)
        box.addWidget(QLabel(texts.TPLD_STEPS))
        row = QHBoxLayout()
        row.addWidget(self.list, 1)
        row.addLayout(side)
        box.addLayout(row)

        hint = QLabel(texts.TPLD_HINT)
        hint.setWordWrap(True)
        hint.setStyleSheet("color: #6b7280")
        self.problem = QLabel()
        self.problem.setObjectName("tpl_problem")
        self.problem.setStyleSheet("color: #b00020;")
        self.problem.hide()
        self.save_button = QPushButton(texts.TPLD_OK)
        self.save_button.setObjectName("tpl_save")
        self.save_button.setDefault(True)
        self.save_button.setToolTip(texts.TPLD_OK_TIP)
        self.save_button.clicked.connect(self.accept)
        self.overwrite_button = QPushButton(texts.TPLD_OVERWRITE)
        self.overwrite_button.setObjectName("tpl_overwrite")
        self.overwrite_button.setToolTip(texts.TPLD_OVERWRITE_TIP)
        self.overwrite_button.clicked.connect(self.overwrite)
        self.overwrite_button.setVisible(template is not None)
        cancel = QPushButton(texts.OPD_CANCEL)
        cancel.clicked.connect(self.reject)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        buttons.addWidget(self.save_button)
        buttons.addWidget(self.overwrite_button)
        buttons.addWidget(cancel)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addLayout(more_row)
        layout.addWidget(self.steps_box, 1)
        layout.addWidget(hint)
        layout.addWidget(self.problem)
        layout.addLayout(buttons)
        self.resize(560, 340)
        self._fill()

    # --- Anzeige ---------------------------------------------------------------------
    def _row(self) -> int:
        row = self.list.currentRow()
        return row if 0 <= row < len(self.steps) else 0

    def _fill(self, current: int = 0) -> None:
        self._filling = True
        self.list.clear()
        for n, step in enumerate(self.steps, 1):
            self.list.addItem(describe_step(n, step))
        if self.steps:
            self.list.setCurrentRow(max(0, min(current, len(self.steps) - 1)))
        self.steps_box.setVisible(len(self.steps) > 1)
        self._filling = False
        self._show_step()

    def _show_step(self) -> None:
        if not self.steps or self._filling:
            return
        step = self.steps[self._row()]
        self._filling = True
        self.kind.setCurrentIndex(max(0, KINDS.index(step.op.type)
                                      if step.op.type in KINDS else 0))
        self.diameter.setCurrentText(f"{step.tool_diameter:g}")
        self.depth_spin.setValue(abs(step.op.depth))
        self.leave.setValue(step.op.stock_to_leave)
        self._filling = False

    def _diameter_value(self) -> float | None:
        try:
            value = float(self.diameter.currentText().replace(",", "."))
        except ValueError:
            return None
        return value if value > 0 else None

    def _values_changed(self) -> None:
        if self._filling or not self.steps:
            return
        row = self._row()
        step = self.steps[row]
        kind = str(self.kind.currentData())
        depth = self.depth_spin.value()
        op = replace(step.op, type=kind, depth=-depth,
                     stepdown=min(step.op.stepdown, depth) or depth,
                     stock_to_leave=self.leave.value())
        if kind != step.op.type:
            op = replace(op, name=texts.TPLD_KIND_NAMES[kind],
                         side="inside" if kind == "profile" else op.side)
        dia = self._diameter_value() or step.tool_diameter
        self.steps[row] = TemplateStep(dia, op)
        item = self.list.item(row)
        if item is not None:
            item.setText(describe_step(row + 1, self.steps[row]))
        if self._auto:
            self.name.setText(auto_name(self.steps))

    def _name_edited(self, text: str) -> None:
        self._auto = not text.strip()

    # --- Schritte ------------------------------------------------------------------
    def _op_for(self, step: TemplateStep) -> Operation:
        tools = list(self.model.store.tools.values())
        tool = find_tool(tools, step.tool_diameter) or (tools[0] if tools else None)
        return replace(step.op, id="vorlage", tool=tool.id if tool else "", geometry=())

    def _open(self, step: TemplateStep) -> TemplateStep | None:
        dialog = OperationDialog(self._op_for(step), self.model, parent=self,
                                 template_mode=True)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return None
        op = dialog.op
        tool = self.model.store.tools.get(op.tool)
        diameter = tool.diameter if tool else step.tool_diameter
        return TemplateStep(diameter, replace(op, id="", geometry=(), tool=""))

    def new_step(self, kind: str) -> TemplateStep:
        """Neuer Schritt mit sinnvollen Vorgaben (Gegenlauf, Werkzeug wie im Programm)."""
        tools = list(self.model.store.tools.values())
        tool = tools[0] if tools else None
        if kind == "profile" and len(tools) > 1:
            tool = min(tools, key=lambda t: t.diameter)
        depth = -min(self.model.project.stock.size[2], 5.0)
        op = Operation(id="", name=texts.TPLD_KIND_NAMES[kind], type=kind, tool="",
                       depth=depth, stepdown=min(abs(depth), tool.max_stepdown if tool else 5),
                       stock_to_leave=0.5 if kind == "pocket" else 0.0,
                       direction="conventional")
        return TemplateStep(tool.diameter if tool else 10.0, op)

    def add_step(self, kind: str) -> None:
        self.steps.append(self.new_step(kind))
        self._fill(len(self.steps) - 1)

    def edit_step(self) -> None:
        if not self.steps:
            return
        row = self._row()
        step = self._open(self.steps[row])
        if step is not None:
            self.steps[row] = step
            self._fill(row)
            if self._auto:
                self.name.setText(auto_name(self.steps))

    def remove_step(self) -> None:
        row = self.list.currentRow()
        if 0 <= row < len(self.steps) and len(self.steps) > 1:
            del self.steps[row]
            self._fill(row)

    def move_step(self, delta: int) -> None:
        row = self.list.currentRow()
        to = row + delta
        if 0 <= row < len(self.steps) and 0 <= to < len(self.steps):
            self.steps[row], self.steps[to] = self.steps[to], self.steps[row]
            self._fill(to)

    # --- Ergebnis --------------------------------------------------------------------
    def result_template(self) -> Template | None:
        name = self.name.text().strip()
        if not name or not self.steps:
            return None
        return Template(name, self.group.currentText().strip() or texts.TPL_GROUP_OWN,
                        tuple(self.steps))

    def overwrite(self) -> None:
        """Geöffnete Vorlage ersetzen statt eine neue anzulegen."""
        self._finish(as_new=False)

    def accept(self) -> None:  # Qt-Methodenname
        self._finish(as_new=True)

    def _finish(self, as_new: bool) -> None:
        result = self.result_template()
        if result is None:
            self.problem.setText(texts.TPLD_INCOMPLETE)
            self.problem.show()
            return
        self.template = result
        self.as_new = as_new or self.original is None
        super().accept()
