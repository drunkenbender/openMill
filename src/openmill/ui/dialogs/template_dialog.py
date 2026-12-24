"""Fenster „Vorlage“: eine Fräs-Vorlage (Style) öffnen, ändern oder neu anlegen.

Erik (24.12.2026): „Die Vorlagen lassen sich nicht öffnen – das sind eigentlich
die Styles, welche sich bearbeiten und auf Geometrien anwenden lassen sollen.“

Eine Vorlage hat einen Namen, einen Ordner (Gruppe) und einen oder mehrere
Schritte (z. B. erst Tasche schruppen, dann Wände schlichten). Jeder Schritt
wird im gewohnten Bearbeitungsfenster mit den Erklärbildern eingestellt –
nur ohne Konturen, die kommen erst beim Anwenden dazu.
"""

from __future__ import annotations

from dataclasses import replace

from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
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


def describe_step(n: int, step: TemplateStep) -> str:
    kind = texts.OP_TYPE_NAMES.get(step.op.type, step.op.type)
    return texts.TPLD_STEP.format(
        n=n, kind=kind, dia=f"{step.tool_diameter:g}", depth=f"{step.op.depth:g}",
        leave=f"{step.op.stock_to_leave:g}".replace(".", ","),
        direction=texts.DIRECTION_NAMES.get(step.op.direction, step.op.direction),
    )


class TemplateDialog(QDialog):
    """Vorlage bearbeiten; :attr:`template` ist nach OK das Ergebnis."""

    def __init__(self, template: Template | None, model: OperationsModel,
                 groups: list[str], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("template_dialog")
        self.model = model
        self.template = template
        self.steps: list[TemplateStep] = list(template.steps) if template else []
        self.setWindowTitle(texts.TPLD_TITLE.format(name=template.name) if template
                            else texts.TPLD_TITLE_NEW)
        self.name = QLineEdit(template.name if template else "")
        self.name.setObjectName("tpl_name")
        self.group = QComboBox()
        self.group.setObjectName("tpl_group")
        self.group.setEditable(True)
        for g in groups:
            self.group.addItem(g)
        self.group.setCurrentText(template.group if template else texts.TPL_GROUP_OWN)
        form = QFormLayout()
        form.addRow(texts.TPLD_NAME, self.name)
        form.addRow(texts.TPLD_GROUP, self.group)

        self.list = QListWidget()
        self.list.setObjectName("tpl_steps")
        self.list.itemDoubleClicked.connect(lambda _i: self.edit_step())
        buttons = QVBoxLayout()
        for text, slot, name in (
            (texts.TPLD_ADD_POCKET, lambda: self.add_step("pocket"), "tpl_add_pocket"),
            (texts.TPLD_ADD_PROFILE, lambda: self.add_step("profile"), "tpl_add_profile"),
            (texts.TPLD_EDIT, self.edit_step, "tpl_edit"),
            (texts.TPLD_REMOVE, self.remove_step, "tpl_remove"),
            (texts.OP_UP, lambda: self.move_step(-1), "tpl_up"),
            (texts.OP_DOWN, lambda: self.move_step(1), "tpl_down"),
        ):
            b = QPushButton(text)
            b.setObjectName(name)
            b.clicked.connect(slot)
            buttons.addWidget(b)
        buttons.addStretch(1)
        row = QHBoxLayout()
        row.addWidget(self.list, 1)
        row.addLayout(buttons)
        hint = QLabel(texts.TPLD_HINT)
        hint.setWordWrap(True)
        self.problem = QLabel()
        self.problem.setObjectName("tpl_problem")
        self.problem.setStyleSheet("color: #b00020;")
        self.problem.hide()
        box = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok
                               | QDialogButtonBox.StandardButton.Cancel)
        box.button(QDialogButtonBox.StandardButton.Ok).setText(texts.TPLD_OK)
        box.button(QDialogButtonBox.StandardButton.Cancel).setText(texts.OPD_CANCEL)
        box.accepted.connect(self.accept)
        box.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(QLabel(texts.TPLD_STEPS))
        layout.addLayout(row, 1)
        layout.addWidget(hint)
        layout.addWidget(self.problem)
        layout.addWidget(box)
        self.resize(620, 380)
        self._fill()

    # --- Schritte ------------------------------------------------------------------
    def _fill(self, current: int = 0) -> None:
        self.list.clear()
        for n, step in enumerate(self.steps, 1):
            self.list.addItem(describe_step(n, step))
        if self.steps:
            self.list.setCurrentRow(max(0, min(current, len(self.steps) - 1)))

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
        depth = -min(self.model.project.stock.size[2], 10.0)
        op = Operation(id="", name=texts.OP_TYPE_NAMES[kind], type=kind, tool="",
                       depth=depth, stepdown=min(abs(depth), tool.max_stepdown if tool else 5),
                       direction="conventional")
        return TemplateStep(tool.diameter if tool else 10.0, op)

    def add_step(self, kind: str) -> None:
        step = self._open(self.new_step(kind))
        if step is not None:
            self.steps.append(step)
            self._fill(len(self.steps) - 1)

    def edit_step(self) -> None:
        row = self.list.currentRow()
        if not 0 <= row < len(self.steps):
            return
        step = self._open(self.steps[row])
        if step is not None:
            self.steps[row] = step
            self._fill(row)

    def remove_step(self) -> None:
        row = self.list.currentRow()
        if 0 <= row < len(self.steps):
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

    def accept(self) -> None:  # Qt-Methodenname
        result = self.result_template()
        if result is None:
            self.problem.setText(texts.TPLD_INCOMPLETE)
            self.problem.show()
            return
        self.template = result
        super().accept()
