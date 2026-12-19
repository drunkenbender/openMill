"""Seitenleiste „Vorlagen“: Fräs-Vorlagen wie die alphaCAM-Styles („Wkz-Matten“).

Konturen in der Zeichnung anklicken, dann eine Vorlage doppelklicken (oder
„Anwenden“): die Bearbeitungen der Vorlage werden angelegt und berechnet.
„Als Vorlage speichern“ macht aus den gewählten Bearbeitungen eine neue Vorlage.
"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLineEdit,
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
        self.tree.itemDoubleClicked.connect(lambda item, _c: self._apply_item(item))
        self.apply_button = QPushButton(texts.TPL_APPLY)
        self.apply_button.setObjectName("templates_apply")
        self.apply_button.setToolTip(texts.TPL_APPLY_TIP)
        self.apply_button.clicked.connect(lambda: self._apply_item(self.tree.currentItem()))
        save = QPushButton(texts.TPL_SAVE)
        save.setToolTip(texts.TPL_SAVE_TIP)
        save.clicked.connect(self.save_requested)
        delete = QPushButton(texts.TPL_DELETE)
        delete.clicked.connect(self._delete)
        row = QHBoxLayout()
        row.addWidget(save, 1)
        row.addWidget(delete)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(2, 2, 2, 2)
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

    def _delete(self) -> None:
        template = self.current_template()
        if template is not None:
            self.delete_requested.emit(template.name)
