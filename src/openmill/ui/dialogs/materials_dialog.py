"""Dialog Materialtabelle (M6.1): Name, Schnittgeschwindigkeit vc, Eintauchfaktor."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from openmill.cam.tools import Material
from openmill.ui import texts


def _fmt(v: float) -> str:
    return f"{v:g}".replace(".", ",")


class MaterialsDialog(QDialog):
    """Tabelle der Materialien. ``materials()`` liefert die neue Tabelle."""

    def __init__(self, materials: list[Material], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(texts.MATERIALS_TITLE)
        self.resize(520, 420)
        hint = QLabel(texts.MATERIALS_HINT)
        hint.setWordWrap(True)
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(list(texts.MATERIALS_COLUMNS))
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for m in materials:
            self._add_row(m)
        add = QPushButton(texts.MATERIALS_ADD)
        add.clicked.connect(lambda: self._add_row(Material(texts.MATERIALS_NEW_NAME, 300.0)))
        remove = QPushButton(texts.MATERIALS_REMOVE)
        remove.clicked.connect(self._remove_row)
        row = QHBoxLayout()
        row.addWidget(add)
        row.addWidget(remove)
        row.addStretch(1)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addWidget(hint)
        layout.addWidget(self.table, 1)
        layout.addLayout(row)
        layout.addWidget(buttons)

    def _add_row(self, m: Material) -> None:
        row = self.table.rowCount()
        self.table.insertRow(row)
        for col, value in enumerate((m.name, _fmt(m.cutting_speed), _fmt(m.plunge_factor))):
            self.table.setItem(row, col, QTableWidgetItem(value))

    def _remove_row(self) -> None:
        row = self.table.currentRow()
        if row >= 0:
            self.table.removeRow(row)

    def _parse(self) -> list[Material]:
        result: list[Material] = []
        for row in range(self.table.rowCount()):
            cells = [self.table.item(row, c) for c in range(3)]
            name, vc, factor = (c.text().strip() if c else "" for c in cells)
            try:
                material = Material(
                    name, float(vc.replace(",", ".")), float(factor.replace(",", "."))
                )
            except ValueError:
                raise ValueError(texts.MATERIALS_INVALID.format(row=row + 1)) from None
            if not name or material.cutting_speed <= 0 or material.plunge_factor <= 0:
                raise ValueError(texts.MATERIALS_INVALID.format(row=row + 1))
            result.append(material)
        return result

    def materials(self) -> list[Material]:
        """Neue Materialtabelle (nach OK)."""
        return self._parse()

    def accept(self) -> None:  # Qt-Methodenname
        try:
            self._parse()
        except ValueError as exc:
            QMessageBox.warning(self, texts.MATERIALS_TITLE, str(exc))
            return
        super().accept()
