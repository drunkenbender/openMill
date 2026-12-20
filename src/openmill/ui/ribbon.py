"""Menüband oben im Fenster: Reiter mit Knopfgruppen (ab 0.9.3 nach Eriks Liste).

Reiter: Datei, Projekt, Bearbeiten, Ansicht, Geometrie, NC-Pfade. Jede
Gruppe zeigt große Symbole (32 px) mit dem Namen darunter und ihre
Überschrift unten. Befehle mit mehreren Varianten (Kreise, Bögen …) sind ein
großer Knopf mit Pfeil: Klick startet die zuletzt benutzte Variante, der
Pfeil zeigt alle. Kleine Knöpfe (Symbol mit Text daneben) stehen zu dritt
übereinander.

Farben kommen aus der Palette, damit das Band im hellen und im dunklen
Windows-Design lesbar bleibt (die Symbole schalten in :mod:`icons` um).
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QAction, QPalette
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMenu,
    QScrollArea,
    QSizePolicy,
    QTabWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

ICON = 32
"""Symbolgröße der großen Knöpfe in Pixel."""
SMALL_ICON = 18
"""Symbolgröße der kleinen Knöpfe."""
BUTTON_MIN_W = 58
"""Mindestbreite großer Knöpfe: gut zu treffen, Beschriftung passt."""
BAND_HEIGHT = 96
"""Höhe des Inhalts eines Reiters (Knöpfe + Gruppenname)."""


class Variants:
    """Großer Knopf mit Varianten (Pfeil), z. B. alle Kreis-Befehle."""

    def __init__(self, title: str, actions: Sequence[QAction]) -> None:
        self.title = title
        self.actions = list(actions)


class Small:
    """Kleine Knöpfe, zu dritt übereinander."""

    def __init__(self, actions: Sequence[QAction]) -> None:
        self.actions = list(actions)


Item = QAction | Variants | Small | QWidget | None


class BigButton(QToolButton):
    """Großer Knopf: nie schmaler als :data:`BUTTON_MIN_W` und als seine Beschriftung."""

    def sizeHint(self) -> QSize:
        hint = super().sizeHint()
        return QSize(max(hint.width(), BUTTON_MIN_W), hint.height())

    def minimumSizeHint(self) -> QSize:
        return self.sizeHint()


def _big_button(action: QAction | None = None) -> QToolButton:
    b = BigButton()
    if action is not None:
        b.setDefaultAction(action)
    b.setAutoRaise(True)
    b.setIconSize(QSize(ICON, ICON))
    b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
    # Minimum: nie schmaler als die Beschriftung (sonst „Ver…ben“); zu breit → scrollen
    b.setSizePolicy(QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Expanding)
    b.setProperty("ribbon_big", True)
    return b


class RibbonGroup(QWidget):
    """Gruppe: Knöpfe nebeneinander, Überschrift darunter."""

    def __init__(self, caption: str, items: Iterable[Item], name: str = "") -> None:
        super().__init__()
        if name:
            self.setObjectName(name)
        self.caption = caption
        self.buttons: list[QToolButton] = []
        col = QVBoxLayout(self)
        col.setContentsMargins(2, 0, 2, 0)
        col.setSpacing(0)
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(1)
        for item in items:
            if item is None:
                row.addSpacing(6)
            elif isinstance(item, QAction):
                b = _big_button(item)
                row.addWidget(b)
                self.buttons.append(b)
            elif isinstance(item, Variants):
                row.addWidget(self._variants(item))
            elif isinstance(item, Small):
                row.addLayout(self._small(item))
            else:
                box = QVBoxLayout()
                box.addStretch(1)
                box.addWidget(item)
                box.addStretch(1)
                row.addLayout(box)
        col.addLayout(row, 1)
        self.label = QLabel(caption)
        self.label.setObjectName("ribbon_caption")
        self.label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        font = self.label.font()
        font.setPointSizeF(max(font.pointSizeF() - 1, 7.0))
        self.label.setFont(font)
        self.label.setForegroundRole(QPalette.ColorRole.PlaceholderText)
        col.addWidget(self.label)

    def _variants(self, v: Variants) -> QToolButton:
        b = _big_button()
        menu = QMenu(v.title, b)
        for a in v.actions:
            menu.addAction(a)
        b.setMenu(menu)
        b.setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup)
        b.setDefaultAction(v.actions[0])
        b.setProperty("variants", v.title)
        # Zuletzt benutzte Variante liegt danach oben auf dem Knopf.
        for a in v.actions:
            a.triggered.connect(lambda _=False, act=a, btn=b: btn.setDefaultAction(act))
        self.buttons.append(b)
        return b

    def _small(self, s: Small) -> QGridLayout:
        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(0)
        for i, a in enumerate(s.actions):
            b = QToolButton()
            b.setDefaultAction(a)
            b.setAutoRaise(True)
            b.setIconSize(QSize(SMALL_ICON, SMALL_ICON))
            b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            b.setSizePolicy(QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Preferred)
            grid.addWidget(b, i % 3, i // 3)
            self.buttons.append(b)
        return grid

    def actions_shown(self) -> list[QAction]:
        """Alle Befehle der Gruppe (auch die in Varianten-Menüs)."""
        out: list[QAction] = []
        for b in self.buttons:
            menu = b.menu()
            if menu is not None:
                out.extend(a for a in menu.actions() if not a.isSeparator())
            elif b.defaultAction() is not None:
                out.append(b.defaultAction())
        return out


class RibbonPage(QScrollArea):
    """Inhalt eines Reiters: Gruppen nebeneinander (waagerecht scrollbar)."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.setFixedHeight(BAND_HEIGHT + 14)
        inner = QWidget()
        inner.setMinimumHeight(BAND_HEIGHT)
        self._row = QHBoxLayout(inner)
        self._row.setContentsMargins(4, 2, 4, 0)
        self._row.setSpacing(4)
        self._row.addStretch(1)
        self.setWidget(inner)
        self.groups: list[RibbonGroup] = []

    def add_group(self, caption: str, items: Iterable[Item], name: str = "") -> RibbonGroup:
        """Gruppe mit Beschriftung anhängen."""
        group = RibbonGroup(caption, items, name)
        if self.groups:
            line = QFrame()
            line.setFrameShape(QFrame.Shape.VLine)
            line.setFrameShadow(QFrame.Shadow.Sunken)
            self._row.insertWidget(self._row.count() - 1, line)
        self._row.insertWidget(self._row.count() - 1, group)
        self.groups.append(group)
        return group

    def add_widget(self, widget: QWidget) -> None:
        """Beliebiges Bedienelement anhängen."""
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
            "QTabBar::tab { padding: 5px 16px; }"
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
            button.setIconSize(QSize(20, 20))
            row.addWidget(button)
        self.setCornerWidget(box, Qt.Corner.TopLeftCorner)
        return box

    def all_groups(self) -> list[RibbonGroup]:
        return [g for page in self.pages.values() for g in page.groups]

    def all_actions(self) -> list[QAction]:
        """Jeder Befehl, der irgendwo im Band zu erreichen ist."""
        return [a for g in self.all_groups() for a in g.actions_shown()]

    def big_buttons(self) -> list[QToolButton]:
        return [b for g in self.all_groups() for b in g.buttons if b.property("ribbon_big")]

    def set_text_under(self, on: bool) -> None:
        """Beschriftung unter den großen Symbolen ein/aus."""
        style = (Qt.ToolButtonStyle.ToolButtonTextUnderIcon if on
                 else Qt.ToolButtonStyle.ToolButtonIconOnly)
        for b in self.big_buttons():
            b.setToolButtonStyle(style)
