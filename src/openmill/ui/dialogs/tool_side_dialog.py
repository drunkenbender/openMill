"""Frässeite festlegen (wie alphaCAM „Werkzeug Orientierung“, Erik Video 3, 25.12.2026).

Geschlossene Konturen: außen, innen oder auf der Linie, im oder gegen den
Uhrzeigersinn. Offene Linien: links, rechts oder auf der Linie, in oder
gegen die Zeichenrichtung. Neue Konturbearbeitungen und Vorlagen übernehmen
diese Einstellung.
"""

from __future__ import annotations

from PySide6.QtWidgets import (
    QButtonGroup,
    QDialog,
    QDialogButtonBox,
    QGroupBox,
    QLabel,
    QRadioButton,
    QVBoxLayout,
    QWidget,
)

from openmill.cam.operations import DIRECTIONS
from openmill.ui import texts


class ToolSideDialog(QDialog):
    """Seite und Fräsrichtung wählen."""

    def __init__(self, closed: int, open_: int, current: tuple[str, str] | None,
                 parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(texts.TSD_TITLE)
        sides: list[str] = []
        if closed:
            sides += ["outside", "inside"]
        if open_:
            sides += ["left", "right"]
        sides.append("on")
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(texts.TSD_INFO.format(closed=closed, open=open_)))
        side_box = QGroupBox(texts.TSD_SIDE)
        side_col = QVBoxLayout(side_box)
        self.side_group = QButtonGroup(self)
        self.side_buttons: dict[str, QRadioButton] = {}
        for key in sides:
            b = QRadioButton(texts.SIDE_NAMES[key])
            b.setObjectName(f"tsd_side_{key}")
            self.side_group.addButton(b)
            side_col.addWidget(b)
            self.side_buttons[key] = b
            b.toggled.connect(self._update)
        layout.addWidget(side_box)
        dir_box = QGroupBox(texts.TSD_DIRECTION)
        dir_col = QVBoxLayout(dir_box)
        self.dir_group = QButtonGroup(self)
        self.dir_buttons: dict[str, QRadioButton] = {}
        for key in DIRECTIONS:
            b = QRadioButton()
            b.setObjectName(f"tsd_dir_{key}")
            self.dir_group.addButton(b)
            dir_col.addWidget(b)
            self.dir_buttons[key] = b
        layout.addWidget(dir_box)
        self.hint = QLabel()
        self.hint.setWordWrap(True)
        self.hint.setStyleSheet("color: #6b7280")
        layout.addWidget(self.hint)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        side, direction = current if current is not None else (sides[0], "climb")
        self.side_buttons.get(side, self.side_buttons[sides[0]]).setChecked(True)
        self.dir_buttons[direction if direction in self.dir_buttons else "climb"].setChecked(True)
        self._update()

    def side(self) -> str:
        return next(k for k, b in self.side_buttons.items() if b.isChecked())

    def direction(self) -> str:
        return next(k for k, b in self.dir_buttons.items() if b.isChecked())

    def set_choice(self, side: str, direction: str) -> None:
        self.side_buttons[side].setChecked(True)
        self.dir_buttons[direction].setChecked(True)

    def _update(self) -> None:
        if not any(b.isChecked() for b in self.side_buttons.values()):
            return
        side = self.side()
        for key, b in self.dir_buttons.items():
            sense = texts.DIRECTION_SENSE.get((side, key), "")
            b.setText(f"{sense[:1].upper()}{sense[1:]}  ({texts.DIRECTION_NAMES[key]})")
        self.hint.setText(texts.SIDE_HINTS.get(side, ""))
