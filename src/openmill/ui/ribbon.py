"""Menüband oben im Fenster, wie in alphaCAM: Reiter mit Knopfgruppen.

Jeder Reiter (Projekt, Bild, Zeichnen, Ändern, Fräsen, Ansicht, Simulation,
G-Code) zeigt nur die Knöpfe zu seinem Thema. Unter jeder Gruppe steht ihr
Name. Links neben den Reitern sitzen immer sichtbar Neu, Öffnen, Speichern,
Rückgängig und Wiederholen.
"""

from __future__ import annotations

from collections.abc import Iterable

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QTabWidget,
    QToolBar,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

ICON = 28
"""Symbolgröße im Menüband in Pixel."""


class RibbonPage(QWidget):
    """Inhalt eines Reiters: Gruppen nebeneinander."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._row = QHBoxLayout(self)
        self._row.setContentsMargins(4, 2, 4, 0)
        self._row.setSpacing(2)
        self._row.addStretch(1)
        self.toolbars: list[QToolBar] = []

    def add_group(self, caption: str, content: QToolBar | Iterable[QAction | None],
                  name: str = "") -> QToolBar:
        """Gruppe mit Beschriftung anhängen; ``content`` = Leiste oder Befehle."""
        if isinstance(content, QToolBar):
            bar = content
        else:
            bar = QToolBar(caption)
            for action in content:
                if action is None:
                    bar.addSeparator()
                else:
                    bar.addAction(action)
        if name:
            bar.setObjectName(name)
        bar.setMovable(False)
        bar.setFloatable(False)
        bar.setIconSize(QSize(ICON, ICON))
        bar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
        bar.setStyleSheet("QToolBar { border: none; background: transparent; }")
        group = QWidget()
        col = QVBoxLayout(group)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(0)
        col.addWidget(bar)
        label = QLabel(caption)
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        label.setStyleSheet("color: #6b7280; font-size: 8pt;")
        col.addWidget(label)
        if self.toolbars:
            line = QFrame()
            line.setFrameShape(QFrame.Shape.VLine)
            line.setStyleSheet("color: #d0d4dc;")
            self._row.insertWidget(self._row.count() - 1, line)
        self._row.insertWidget(self._row.count() - 1, group)
        self.toolbars.append(bar)
        return bar

    def add_widget(self, widget: QWidget) -> None:
        """Beliebiges Bedienelement (z. B. Hinweistext) anhängen."""
        self._row.insertWidget(self._row.count() - 1, widget)


class Ribbon(QTabWidget):
    """Menüband: Reiter → :class:`RibbonPage`."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("ribbon")
        self.setDocumentMode(True)
        self.setUsesScrollButtons(True)
        self.pages: dict[str, RibbonPage] = {}
        self.setStyleSheet(
            "QTabWidget#ribbon::pane { border-top: 1px solid #c9ced8; }"
            "QTabBar::tab { padding: 4px 14px; }"
            "QTabBar::tab:selected { font-weight: bold; }"
        )

    def add_page(self, key: str, title: str) -> RibbonPage:
        page = RibbonPage()
        page.setObjectName(f"ribbon_{key}")
        self.addTab(page, title)
        self.pages[key] = page
        return page

    def index_of(self, key: str) -> int:
        return self.indexOf(self.pages[key])

    def key_at(self, index: int) -> str:
        widget = self.widget(index)
        return next((k for k, p in self.pages.items() if p is widget), "")

    def set_quick_actions(self, actions: Iterable[QAction | None]) -> QWidget:
        """Immer sichtbare kleine Knöpfe links neben den Reitern."""
        box = QWidget()
        row = QHBoxLayout(box)
        row.setContentsMargins(4, 0, 8, 0)
        row.setSpacing(0)
        for action in actions:
            if action is None:
                row.addSpacing(6)
                continue
            button = QToolButton()
            button.setDefaultAction(action)
            button.setAutoRaise(True)
            button.setIconSize(QSize(18, 18))
            row.addWidget(button)
        self.setCornerWidget(box, Qt.Corner.TopLeftCorner)
        return box

    def all_toolbars(self) -> list[QToolBar]:
        return [bar for page in self.pages.values() for bar in page.toolbars]
