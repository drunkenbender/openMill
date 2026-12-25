"""Seitenleiste „Vorlagen“: Fräs-Vorlagen wie die alphaCAM-Styles („Wkz-Matten“).

Konturen in der Zeichnung anklicken, dann „Auf gewählte Konturen anwenden“:
die Bearbeitungen der Vorlage werden angelegt und berechnet. Doppelklick
öffnet die Vorlage zum Bearbeiten (Erik, 24.12.2026), „Neu …“ legt eine an.
„Als Vorlage speichern“ macht aus den gewählten Bearbeitungen eine neue Vorlage.
"""

from __future__ import annotations

from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLineEdit,
    QMenu,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from openmill.cam.templates import Template
from openmill.ui import texts
from openmill.ui.data_store import DataStore

ROLE_NAME = Qt.ItemDataRole.UserRole


class TemplatesPanel(QWidget):
    """Baum: Gruppe → Vorlagen, mit Suchfeld."""

    apply_requested = Signal(object)
    """Vorlage (:class:`Template`) auf die gewählten Konturen anwenden."""
    save_requested = Signal()
    """Gewählte Bearbeitung als Vorlage speichern."""
    delete_requested = Signal(str)
    edit_requested = Signal(str)
    """Vorlage öffnen und bearbeiten (Name)."""
    new_requested = Signal()
    copy_requested = Signal(str)

    def __init__(self, store: DataStore, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.store = store
        self.search = QLineEdit()
        self.search.setObjectName("templates_search")
        self.search.setPlaceholderText(texts.TPL_SEARCH)
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.refresh)
        self.tree = QTreeWidget()
        self.tree.setObjectName("templates_tree")
        self.tree.setHeaderHidden(True)
        self.tree.itemDoubleClicked.connect(lambda item, _c: self._edit_item(item))
        self.tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._context_menu)
        self.apply_button = QPushButton(texts.TPL_APPLY)
        self.apply_button.setObjectName("templates_apply")
        self.apply_button.setToolTip(texts.TPL_APPLY_TIP)
        self.apply_button.clicked.connect(lambda: self._apply_item(self.tree.currentItem()))
        save = QPushButton(texts.TPL_SAVE)
        save.setToolTip(texts.TPL_SAVE_TIP)
        save.clicked.connect(self.save_requested)
        delete = QPushButton(texts.TPL_DELETE)
        delete.clicked.connect(self._delete)
        new = QPushButton(texts.TPL_NEW)
        new.setObjectName("templates_new")
        new.setToolTip(texts.TPL_NEW_TIP)
        new.clicked.connect(self.new_requested)
        edit = QPushButton(texts.TPL_EDIT)
        edit.setObjectName("templates_edit")
        edit.setToolTip(texts.TPL_EDIT_TIP)
        edit.clicked.connect(lambda: self._edit_item(self.tree.currentItem()))
        top = QHBoxLayout()
        top.addWidget(new)
        top.addWidget(edit)
        row = QHBoxLayout()
        row.addWidget(save, 1)
        row.addWidget(delete)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(2, 2, 2, 2)
        layout.addLayout(top)
        layout.addWidget(self.search)
        layout.addWidget(self.tree, 1)
        layout.addWidget(self.apply_button)
        layout.addLayout(row)
        store.templates_changed.connect(self.refresh)
        self.refresh()

    def refresh(self) -> None:
        """Baum neu aufbauen (Gruppen bleiben aufgeklappt)."""
        needle = self.search.text().strip().lower().replace(" ", "")
        expanded = {g.text(0) for g in self._groups() if g.isExpanded()}
        self.tree.clear()
        groups: dict[str, QTreeWidgetItem] = {}
        for t in self.store.templates:
            if needle and needle not in t.name.lower().replace(" ", ""):
                continue
            group = t.group or texts.TPL_GROUP_OTHER
            parent = groups.get(group)
            if parent is None:
                parent = QTreeWidgetItem([group])
                parent.setFlags(parent.flags() & ~Qt.ItemFlag.ItemIsSelectable)
                self.tree.addTopLevelItem(parent)
                groups[group] = parent
            item = QTreeWidgetItem([t.name])
            item.setData(0, ROLE_NAME, t.name)
            item.setToolTip(0, t.describe())
            parent.addChild(item)
        for name, item in groups.items():
            item.setExpanded(bool(needle) or name in expanded or not expanded)

    def template(self, name: str) -> Template | None:
        return next((t for t in self.store.templates if t.name == name), None)

    def current_template(self) -> Template | None:
        item = self.tree.currentItem()
        name = item.data(0, ROLE_NAME) if item is not None else None
        return self.template(str(name)) if name else None

    def select(self, name: str) -> None:
        """Vorlage nach Name markieren (für Tests und nach dem Speichern)."""
        for group in self._groups():
            for k in range(group.childCount()):
                child = group.child(k)
                if child is not None and child.data(0, ROLE_NAME) == name:
                    self.tree.setCurrentItem(child)
                    return

    def _groups(self) -> list[QTreeWidgetItem]:
        items = (self.tree.topLevelItem(i) for i in range(self.tree.topLevelItemCount()))
        return [g for g in items if g is not None]

    def _apply_item(self, item: QTreeWidgetItem | None) -> None:
        name = item.data(0, ROLE_NAME) if item is not None else None
        template = self.template(str(name)) if name else None
        if template is not None:
            self.apply_requested.emit(template)

    def _edit_item(self, item: QTreeWidgetItem | None) -> None:
        name = item.data(0, ROLE_NAME) if item is not None else None
        if name:
            self.edit_requested.emit(str(name))

    def _context_menu(self, pos: QPoint) -> None:
        item = self.tree.itemAt(pos)
        name = item.data(0, ROLE_NAME) if item is not None else None
        menu = QMenu(self)
        if name:
            menu.addAction(texts.TPL_APPLY, lambda: self._apply_item(item))
            menu.addAction(texts.TPL_EDIT, lambda: self.edit_requested.emit(str(name)))
            menu.addAction(texts.TPL_COPY, lambda: self.copy_requested.emit(str(name)))
            menu.addAction(texts.TPL_DELETE, lambda: self.delete_requested.emit(str(name)))
            menu.addSeparator()
        menu.addAction(texts.TPL_NEW, self.new_requested.emit)
        menu.exec(self.tree.viewport().mapToGlobal(pos))

    def groups(self) -> list[str]:
        """Vorhandene Ordner (für das Vorlagenfenster)."""
        seen: list[str] = []
        for t in self.store.templates:
            if t.group and t.group not in seen:
                seen.append(t.group)
        return seen

    def _delete(self) -> None:
        template = self.current_template()
        if template is not None:
            self.delete_requested.emit(template.name)
