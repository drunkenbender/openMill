"""Seitenleiste „Bearbeitungen“ (M7.4): Gruppen je Werkzeug, Haken, Reihenfolge.

Ein Haken schaltet die Bearbeitung ein oder aus (ausgeschaltete fehlen im
G-Code). Pfeile verschieben, das Kontextmenü (rechte Maustaste) bietet Ändern,
Update, Löschen und Kopieren. Veraltete Bahnen sind markiert.
"""

from __future__ import annotations

from PySide6.QtCore import QPoint, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QBrush, QColor
from PySide6.QtWidgets import (
    QHeaderView,
    QMenu,
    QToolBar,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from openmill.ui import texts
from openmill.ui.icons import icon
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
        # Erik (Video 5, 25.12.): alle Knöpfe als Symbolleiste über der Liste –
        # Reihenfolge, Ändern, Löschen, Neu berechnen.
        bar = QToolBar()
        bar.setObjectName("operations_bar")
        bar.setIconSize(QSize(24, 24))
        self.bar_actions: dict[str, QAction] = {}
        for key, icon_key, tip, slot in (
            ("up", "op_up", texts.OP_UP_TIP, lambda: self._move(-1)),
            ("down", "op_down", texts.OP_DOWN_TIP, lambda: self._move(1)),
            ("auto", "op_auto_order", texts.OP_AUTO_ORDER_TIP, model.auto_order),
            (None, "", "", None),
            ("edit", "edit_op", texts.OP_EDIT, self._edit_current),
            ("update", "op_update", texts.OP_UPDATE_TIP, self._update_current),
            ("delete", "delete", texts.OP_DELETE, self._delete_current),
            (None, "", "", None),
            ("update_all", "compute_all", texts.OP_UPDATE_ALL, model.compute_stale),
        ):
            if key is None:
                bar.addSeparator()
                continue
            action = QAction(icon(icon_key), tip.split("\n")[0], self)
            action.setObjectName(f"op_bar_{key}")
            action.setToolTip(tip)
            action.triggered.connect(slot)
            bar.addAction(action)
            self.bar_actions[key] = action
        layout = QVBoxLayout(self)
        layout.setContentsMargins(2, 2, 2, 2)
        layout.addWidget(bar)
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

    def _edit_current(self) -> None:
        op_id = self.current_id()
        if op_id:
            self.edit_requested.emit(op_id)

    def _update_current(self) -> None:
        op_id = self.current_id()
        if op_id:
            self.model.compute(op_id)

    def _delete_current(self) -> None:
        op_id = self.current_id()
        if op_id:
            self.model.remove(op_id)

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
