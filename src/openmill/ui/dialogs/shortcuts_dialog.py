"""Dialog Extras > Tastenbelegung (M3.2): Fangtasten umbelegen."""

from __future__ import annotations

from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QKeySequenceEdit,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from openmill.ui import texts
from openmill.ui.shortcuts import DEFAULT_KEYS, duplicates, label


class ShortcutsDialog(QDialog):
    """Tabelle Funktion | Taste. ``keys()`` liefert die neue Belegung."""

    def __init__(self, keys: dict[str, str], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(texts.SHORTCUTS_TITLE)
        self.resize(420, 480)
        self._names = list(DEFAULT_KEYS)
        self.table = QTableWidget(len(self._names), 2)
        self.table.setHorizontalHeaderLabels([texts.SHORTCUTS_COL_ACTION, texts.SHORTCUTS_COL_KEY])
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.edits: dict[str, QKeySequenceEdit] = {}
        for row, name in enumerate(self._names):
            self.table.setItem(row, 0, QTableWidgetItem(label(name)))
            edit = QKeySequenceEdit(QKeySequence(keys.get(name, "")))
            edit.setMaximumSequenceLength(1)
            self.table.setCellWidget(row, 1, edit)
            self.edits[name] = edit
        self.table.resizeColumnToContents(0)

        reset = QPushButton(texts.SHORTCUTS_DEFAULTS)
        reset.clicked.connect(self.reset_defaults)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.addButton(reset, QDialogButtonBox.ButtonRole.ResetRole)
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(texts.SHORTCUTS_HINT))
        layout.addWidget(self.table)
        layout.addWidget(buttons)

    def keys(self) -> dict[str, str]:
        """Belegung laut Dialog, z. B. ``{"end": "F6", ...}``."""
        return {
            name: edit.keySequence().toString(QKeySequence.SequenceFormat.PortableText)
            for name, edit in self.edits.items()
        }

    def reset_defaults(self) -> None:
        """Alle Tasten auf die alphaCAM-Standardbelegung."""
        for name, edit in self.edits.items():
            edit.setKeySequence(QKeySequence(DEFAULT_KEYS[name]))

    def _accept(self) -> None:
        dup = duplicates(self.keys())
        if dup:
            key, names = next(iter(dup.items()))
            QMessageBox.warning(
                self,
                texts.SHORTCUTS_TITLE,
                texts.SHORTCUTS_DUPLICATE.format(key=key, names=", ".join(map(label, names))),
            )
            return
        self.accept()
