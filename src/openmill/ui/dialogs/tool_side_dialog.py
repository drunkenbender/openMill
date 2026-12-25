"""Frässeite festlegen (wie alphaCAM „Werkzeug Orientierung“).

Erik (Video 4, 25.12.2026): Das Fenster öffnet sich ohne vorherige Auswahl
und bleibt offen. Es hat einen Bereich für offene Geometrien (links, Mitte,
rechts) und einen für geschlossene Konturen (außen, innen), jeweils mit der
Richtung im oder gegen den Uhrzeigersinn. Jede Geometrie, die man bei offenem
Fenster anklickt, bekommt die Einstellung ihres Bereichs. Ist „Wechsel“
angehakt, dreht ein Klick nur die Fräsrichtung der Geometrie um; die Seite
bleibt.

Intern wird weiter Gleichlauf/Gegenlauf gespeichert (rechtslaufende Spindel):
außen im Uhrzeigersinn = Gleichlauf, innen im Uhrzeigersinn = Gegenlauf.
Für offene Geometrien gilt links wie außen, rechts wie innen.
"""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QDialog,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QRadioButton,
    QVBoxLayout,
    QWidget,
)

from openmill.ui import texts

CLOSED_SIDES = ("outside", "inside")
OPEN_SIDES = ("left", "on", "right")
SENSES = ("cw", "ccw")

_LIKE_CLOSED = {"outside": "outside", "inside": "inside", "left": "outside",
                "right": "inside", "on": "outside"}


def direction_for(side: str, sense: str) -> str:
    """Gleichlauf/Gegenlauf aus Seite und Umlaufsinn (cw/ccw)."""
    climb_is_cw = _LIKE_CLOSED.get(side, "outside") == "outside"
    return "climb" if (sense == "cw") == climb_is_cw else "conventional"


def sense_for(side: str, direction: str) -> str:
    """Umlaufsinn (cw/ccw) aus Seite und Gleichlauf/Gegenlauf."""
    climb_is_cw = _LIKE_CLOSED.get(side, "outside") == "outside"
    return "cw" if (direction == "climb") == climb_is_cw else "ccw"


def flipped(direction: str) -> str:
    return "conventional" if direction == "climb" else "climb"


class _Section(QGroupBox):
    """Seite + Umlaufsinn für eine Art Geometrie."""

    def __init__(self, title: str, sides: tuple[str, ...], prefix: str) -> None:
        super().__init__(title)
        self.setObjectName(f"tsd_{prefix}")
        col = QVBoxLayout(self)
        col.addWidget(QLabel(texts.TSD_SIDE))
        self.side_group = QButtonGroup(self)
        self.side_buttons: dict[str, QRadioButton] = {}
        row = QHBoxLayout()
        for key in sides:
            b = QRadioButton(texts.TSD_SIDE_NAMES[key])
            b.setObjectName(f"tsd_{prefix}_side_{key}")
            self.side_group.addButton(b)
            row.addWidget(b)
            self.side_buttons[key] = b
        row.addStretch(1)
        col.addLayout(row)
        col.addWidget(QLabel(texts.TSD_DIRECTION))
        self.sense_group = QButtonGroup(self)
        self.sense_buttons: dict[str, QRadioButton] = {}
        row = QHBoxLayout()
        for key in SENSES:
            b = QRadioButton(texts.TSD_SENSE_NAMES[key])
            b.setObjectName(f"tsd_{prefix}_dir_{key}")
            self.sense_group.addButton(b)
            row.addWidget(b)
            self.sense_buttons[key] = b
        row.addStretch(1)
        col.addLayout(row)
        self.side_buttons[sides[0]].setChecked(True)
        self.sense_buttons["cw"].setChecked(True)

    def side(self) -> str:
        return next(k for k, b in self.side_buttons.items() if b.isChecked())

    def sense(self) -> str:
        return next(k for k, b in self.sense_buttons.items() if b.isChecked())

    def choice(self) -> tuple[str, str]:
        side = self.side()
        return side, direction_for(side, self.sense())

    def set_choice(self, side: str, direction: str) -> None:
        if side in self.side_buttons:
            self.side_buttons[side].setChecked(True)
            self.sense_buttons[sense_for(side, direction)].setChecked(True)


class ToolSideDialog(QDialog):
    """Nicht blockierendes Fenster: Einstellungen für offene und geschlossene Geometrien."""

    apply_selection = Signal()
    """„Auf Auswahl anwenden“ gedrückt."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("tool_side_dialog")
        self.setWindowTitle(texts.TSD_TITLE)
        self.setModal(False)
        layout = QVBoxLayout(self)
        info = QLabel(texts.TSD_INFO)
        info.setWordWrap(True)
        layout.addWidget(info)
        self.open_section = _Section(texts.TSD_OPEN, OPEN_SIDES, "open")
        self.closed_section = _Section(texts.TSD_CLOSED, CLOSED_SIDES, "closed")
        layout.addWidget(self.open_section)
        layout.addWidget(self.closed_section)
        self.toggle = QCheckBox(texts.TSD_TOGGLE)
        self.toggle.setObjectName("tsd_toggle")
        self.toggle.setToolTip(texts.TSD_TOGGLE_TIP)
        layout.addWidget(self.toggle)
        buttons = QHBoxLayout()
        apply = QPushButton(texts.TSD_APPLY_SELECTION)
        apply.setObjectName("tsd_apply")
        apply.clicked.connect(self.apply_selection)
        close = QPushButton(texts.TSD_CLOSE)
        close.setObjectName("tsd_close")
        close.clicked.connect(self.close)
        buttons.addWidget(apply)
        buttons.addStretch(1)
        buttons.addWidget(close)
        layout.addLayout(buttons)

    def choice_for(self, closed: bool) -> tuple[str, str]:
        """(Seite, Gleichlauf/Gegenlauf) für eine offene bzw. geschlossene Geometrie."""
        return (self.closed_section if closed else self.open_section).choice()
