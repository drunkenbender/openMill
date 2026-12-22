"""Seitenleiste „Bearbeitungen“ (M7.4): Gruppen je Werkzeug, Haken, Reihenfolge.

Ein Haken schaltet die Bearbeitung ein oder aus (ausgeschaltete fehlen im
G-Code). Pfeile verschieben, das Kontextmenü (rechte Maustaste) bietet Ändern,
Update, Löschen und Kopieren. Veraltete Bahnen sind markiert.
"""

from __future__ import annotations

from PySide6.QtCore import QPoint, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import (
    QHBoxLayout,
    QHeaderView,
    QMenu,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from openmill.ui import texts
from openmill.ui.operations_model import (
    STATE_MISSING,
    STATE_NEW,
    STATE_STALE,
    OperationsModel,
)

ROLE_ID = Qt.ItemDataRole.UserRole


class OperationsPanel(QWidget):
    """Baum: Werkzeug → Bearbeitungen."""

    edit_requested = Signal(str)
    """Bearbeitung im Reiter „5 Bearbeitungen“ öffnen."""
    current_changed = Signal(str)

    def __init__(self, model: OperationsModel, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.model = model
        self._filling = False
        self.tree = QTreeWidget()
        self.tree.setObjectName("operations_tree")
        self.tree.setHeaderHidden(True)
        self.tree.setColumnCount(2)
        header = self.tree.header()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._context_menu)
        self.tree.itemChanged.connect(self._item_changed)
        self.tree.itemDoubleClicked.connect(self._double_clicked)
        self.tree.currentItemChanged.connect(self._current_item)
        up = QPushButton(texts.OP_UP)
        up.setToolTip(texts.OP_UP_TIP)
        up.clicked.connect(lambda: self._move(-1))
        down = QPushButton(texts.OP_DOWN)
        down.setToolTip(texts.OP_DOWN_TIP)
        down.clicked.connect(lambda: self._move(1))
        auto = QPushButton(texts.OP_AUTO_ORDER)
        auto.setToolTip(texts.OP_AUTO_ORDER_TIP)
        auto.clicked.connect(model.auto_order)
        update = QPushButton(texts.OP_UPDATE_ALL)
        update.clicked.connect(model.compute_stale)
        for b in (up, down):
            b.setMaximumWidth(36)
        row = QHBoxLayout()
        row.addWidget(up)
        row.addWidget(down)
        row.addWidget(auto, 1)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(2, 2, 2, 2)
        # Erik (Video 22.12.): Reihenfolge-Knöpfe oben, gleich über der Liste
        layout.addLayout(row)
        layout.addWidget(update)
        layout.addWidget(self.tree, 1)
        model.changed.connect(self.refresh)
        self.refresh()

    def current_id(self) -> str | None:
        item = self.tree.currentItem()
        value = item.data(0, ROLE_ID) if item is not None else None
        return str(value) if value else None

    def select(self, op_id: str | None) -> None:
        for item in self._op_items():
            if item.data(0, ROLE_ID) == op_id:
                self.tree.setCurrentItem(item)
                return

    def _op_items(self) -> list[QTreeWidgetItem]:
        items: list[QTreeWidgetItem] = []
        for i in range(self.tree.topLevelItemCount()):
            group = self.tree.topLevelItem(i)
            if group is not None:
                children = (group.child(k) for k in range(group.childCount()))
                items += [c for c in children if c is not None]
        return items

    def refresh(self) -> None:
        """Baum neu aufbauen (Gruppen in der Reihenfolge des ersten Auftretens)."""
        current = self.current_id()
        self._filling = True
        self.tree.clear()
        groups: dict[str, QTreeWidgetItem] = {}
        for op in self.model.ops:
            group = groups.get(op.tool)
            if group is None:
                tool = self.model.store.tools.get(op.tool)
                title = (texts.OP_TOOL_GROUP.format(n=tool.number, name=tool.name) if tool
                         else texts.OP_TOOL_MISSING.format(id=op.tool))
                group = QTreeWidgetItem([title, ""])
                group.setFlags(Qt.ItemFlag.ItemIsEnabled)
                if tool is None:
                    group.setForeground(0, QBrush(QColor("#b00020")))
                self.tree.addTopLevelItem(group)
                groups[op.tool] = group
            state = self.model.state(op)
            warn = bool(self.model.warnings(op))
            mark = {STATE_STALE: texts.OP_STATE_STALE, STATE_NEW: texts.OP_STATE_NEW,
                    STATE_MISSING: texts.OP_STATE_MISSING}.get(
                state, texts.OP_STATE_WARN if warn else texts.OP_STATE_OK)
            item = QTreeWidgetItem([op.name, mark])
            item.setData(0, ROLE_ID, op.id)
            item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
                          | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(0, Qt.CheckState.Checked if op.enabled
                               else Qt.CheckState.Unchecked)
            item.setToolTip(0, "\n".join(self.model.warnings(op)) or texts.OP_WARNINGS_NONE)
            if state != "ok" or warn:
                item.setForeground(1, QBrush(QColor("#9a5b00")))
            group.addChild(item)
        self.tree.expandAll()
        self._filling = False
        if current:
            self.select(current)

    def _item_changed(self, item: QTreeWidgetItem, column: int) -> None:
        if self._filling or column != 0:
            return
        op_id = item.data(0, ROLE_ID)
        if op_id:
            enabled = item.checkState(0) == Qt.CheckState.Checked
            # Erst nach diesem Signal ändern: Das Modell baut den Baum neu auf und
            # löscht dabei ``item`` – mitten im eigenen Signal stürzt Qt sonst ab.
            QTimer.singleShot(0, lambda: self.model.set_enabled(str(op_id), enabled))

    def _double_clicked(self, item: QTreeWidgetItem, _column: int) -> None:
        op_id = item.data(0, ROLE_ID)
        if op_id:
            self.edit_requested.emit(str(op_id))

    def _current_item(self, item: QTreeWidgetItem | None, _prev: object) -> None:
        if self._filling or item is None:
            return
        op_id = item.data(0, ROLE_ID)
        if op_id:
            self.current_changed.emit(str(op_id))

    def _move(self, delta: int) -> None:
        op_id = self.current_id()
        if op_id:
            self.model.move(op_id, delta)

    def _context_menu(self, pos: QPoint) -> None:
        item = self.tree.itemAt(pos)
        op_id = item.data(0, ROLE_ID) if item is not None else None
        if not op_id:
            return
        op_id = str(op_id)
        menu = QMenu(self)
        menu.addAction(texts.OP_EDIT, lambda: self.edit_requested.emit(op_id))
        menu.addAction(texts.OP_UPDATE, lambda: self.model.compute(op_id))
        menu.addAction(texts.OP_COPY, lambda: self.model.copy(op_id))
        menu.addSeparator()
        menu.addAction(texts.OP_DELETE, lambda: self.model.remove(op_id))
        menu.exec(self.tree.viewport().mapToGlobal(pos))
