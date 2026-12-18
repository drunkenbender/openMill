"""Ebenen-Panel (M2.7): anlegen, umbenennen, sichtbar, gesperrt, Hilfslinien.

Jede Änderung läuft über das Dokument und ist damit rückgängig machbar.
Die markierte Zeile ist die *aktuelle Ebene*: Dort landen neue Elemente.
"""

from __future__ import annotations

from dataclasses import replace

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QHeaderView,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from openmill.core.document import Document, Layer
from openmill.core.units import new_id
from openmill.ui import texts

COL_NAME, COL_VISIBLE, COL_LOCKED, COL_CONSTRUCTION = range(4)
_FLAG_FIELDS = {COL_VISIBLE: "visible", COL_LOCKED: "locked", COL_CONSTRUCTION: "construction"}


class LayersPanel(QWidget):
    """Tabelle der Ebenen mit Knöpfen Neu und Löschen."""

    current_changed = Signal(str)
    """ID der neuen aktuellen Ebene."""

    def __init__(self, doc: Document, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.doc = doc
        self._current = doc.layers[0].id
        self._updating = False

        self.table = QTableWidget(0, 4)
        self.table.setObjectName("layer_table")
        self.table.setHorizontalHeaderLabels(
            [
                texts.LAYER_COL_NAME,
                texts.LAYER_COL_VISIBLE,
                texts.LAYER_COL_LOCKED,
                texts.LAYER_COL_CONSTRUCTION,
            ]
        )
        for col, tip in enumerate(texts.LAYER_COL_TIPS):
            header = self.table.horizontalHeaderItem(col)
            if header is not None:
                header.setToolTip(tip)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.verticalHeader().setVisible(False)
        header_view = self.table.horizontalHeader()
        header_view.setSectionResizeMode(COL_NAME, QHeaderView.ResizeMode.Stretch)
        for col in _FLAG_FIELDS:
            header_view.setSectionResizeMode(col, QHeaderView.ResizeMode.ResizeToContents)
        self.setMinimumWidth(300)
        self.table.setToolTip(texts.LAYER_CURRENT_TIP)
        self.table.itemChanged.connect(self._item_changed)
        self.table.itemSelectionChanged.connect(self._selection_changed)

        self.new_button = QPushButton(texts.LAYER_NEW)
        self.new_button.clicked.connect(self.add_layer)
        self.delete_button = QPushButton(texts.LAYER_DELETE)
        self.delete_button.clicked.connect(self.delete_current)

        buttons = QHBoxLayout()
        buttons.addWidget(self.new_button)
        buttons.addWidget(self.delete_button)
        buttons.addStretch(1)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.addWidget(self.table)
        layout.addLayout(buttons)

        doc.changed.connect(self.refresh)
        self.refresh()

    # --- öffentlich ---------------------------------------------------------------
    @property
    def current(self) -> str:
        """ID der aktuellen Ebene."""
        return self._current

    def set_document(self, doc: Document) -> None:
        """Anderes Dokument anzeigen."""
        self.doc.changed.disconnect(self.refresh)
        self.doc = doc
        doc.changed.connect(self.refresh)
        self._current = doc.layers[0].id
        self.refresh()
        self.current_changed.emit(self._current)

    def set_current(self, layer_id: str) -> None:
        """Aktuelle Ebene setzen."""
        self._current = layer_id
        self.refresh()
        self.current_changed.emit(layer_id)

    def add_layer(self) -> None:
        """Neue Ebene anlegen und zur aktuellen machen."""
        names = {layer.name for layer in self.doc.layers}
        n = len(self.doc.layers) + 1
        while texts.LAYER_NEW_NAME.format(n=n) in names:
            n += 1
        layer = Layer(new_id(), texts.LAYER_NEW_NAME.format(n=n))
        self.doc.add_layer(layer)
        self.set_current(layer.id)

    def delete_current(self) -> None:
        """Aktuelle Ebene löschen (nur wenn leer)."""
        try:
            self.doc.remove_layer(self._current)
        except ValueError as exc:
            QMessageBox.warning(self, texts.TITLE_ERROR, str(exc))
            return
        self.set_current(self.doc.layers[0].id)

    # --- Anzeige --------------------------------------------------------------------
    def refresh(self) -> None:
        """Tabelle aus dem Dokument neu aufbauen."""
        ids = [layer.id for layer in self.doc.layers]
        if self._current not in ids:
            self._current = ids[0]
            self.current_changed.emit(self._current)
        self._updating = True
        self.table.setRowCount(len(self.doc.layers))
        for row, layer in enumerate(self.doc.layers):
            name = QTableWidgetItem(layer.name)
            name.setData(Qt.ItemDataRole.UserRole, layer.id)
            name.setFlags(
                Qt.ItemFlag.ItemIsEnabled
                | Qt.ItemFlag.ItemIsSelectable
                | Qt.ItemFlag.ItemIsEditable
            )
            self.table.setItem(row, COL_NAME, name)
            for col, field in _FLAG_FIELDS.items():
                item = QTableWidgetItem()
                item.setFlags(
                    Qt.ItemFlag.ItemIsEnabled
                    | Qt.ItemFlag.ItemIsSelectable
                    | Qt.ItemFlag.ItemIsUserCheckable
                )
                checked = getattr(layer, field)
                item.setCheckState(Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked)
                self.table.setItem(row, col, item)
            if layer.id == self._current:
                self.table.selectRow(row)
        self._updating = False

    def _layer_at(self, row: int) -> Layer:
        item = self.table.item(row, COL_NAME)
        assert item is not None
        return self.doc.layer(str(item.data(Qt.ItemDataRole.UserRole)))

    def _item_changed(self, item: QTableWidgetItem) -> None:
        if self._updating:
            return
        layer = self._layer_at(item.row())
        col = item.column()
        if col == COL_NAME:
            name = item.text().strip()
            if name and name != layer.name:
                self.doc.rename_layer(layer.id, name)
            else:
                self.refresh()
            return
        field = _FLAG_FIELDS[col]
        value = item.checkState() == Qt.CheckState.Checked
        if getattr(layer, field) != value:
            changes: dict[str, bool] = {field: value}
            self.doc.update_layer(replace(layer, **changes))  # type: ignore[arg-type]

    def _selection_changed(self) -> None:
        if self._updating:
            return
        rows = {index.row() for index in self.table.selectedIndexes()}
        if rows:
            layer = self._layer_at(min(rows))
            if layer.id != self._current:
                self._current = layer.id
                self.current_changed.emit(layer.id)
