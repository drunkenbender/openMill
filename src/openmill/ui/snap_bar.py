"""Fang-Leiste (M3.2): Fangarten ein-/ausschalten, Teilung, Abstand, relativer Nullpunkt.

Jede Fangart ist ein Umschalter mit Taste (Standard F2–F12 wie alphaCAM,
änderbar unter Extras > Tastenbelegung). Die Leiste hält nur den Zustand; die
Zeichenfläche fragt ihn bei jeder Mausbewegung ab (:meth:`SnapBar.modes`).
"""

from __future__ import annotations

from PySide6.QtCore import QSettings, Signal
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QDoubleSpinBox, QLabel, QSpinBox, QToolBar, QWidget

from openmill.core.snap import AUTO_MODES, Restrict, SnapMode
from openmill.ui import texts
from openmill.ui.icons import icon
from openmill.ui.shortcuts import apply_keys, label, load_keys

MODE_OF: dict[str, SnapMode] = {
    "grid": SnapMode.GRID,
    "end": SnapMode.END,
    "middle": SnapMode.MIDDLE,
    "center": SnapMode.CENTER,
    "intersection": SnapMode.INTERSECTION,
    "tangent": SnapMode.TANGENT,
    "perpendicular": SnapMode.PERPENDICULAR,
    "parallel": SnapMode.PARALLEL,
    "on_entity": SnapMode.ON_ENTITY,
    "distance": SnapMode.DISTANCE,
}
ORDER = ("auto", "ortho", "grid", "end", "middle", "center", "intersection",
         "tangent", "perpendicular", "parallel", "on_entity", "distance")
DEFAULT_ON = ("auto",)
"""Beim Start eingeschaltet."""


class SnapBar(QToolBar):
    """Werkzeugleiste mit allen Fangarten."""

    changed = Signal()
    """Eine Einstellung hat sich geändert."""
    set_rel_zero_requested = Signal()
    """Knopf „Rel. Nullpunkt setzen“ gedrückt."""
    rel_zero_lock_changed = Signal(bool)

    def __init__(self, settings: QSettings, parent: QWidget | None = None) -> None:
        super().__init__(texts.SNAP_BAR, parent)
        self.setObjectName("snap_bar")
        self.actions_by_name: dict[str, QAction] = {}
        for name in ORDER:
            action = QAction(icon(f"snap_{name}"), label(name), self)
            action.setObjectName(f"snap_{name}")
            action.setCheckable(True)
            action.setChecked(name in DEFAULT_ON)
            action.toggled.connect(lambda _on: self.changed.emit())
            self.addAction(action)
            self.actions_by_name[name] = action
            if name == "middle":
                self.divisions = QSpinBox()
                self.divisions.setObjectName("snap_divisions")
                self.divisions.setRange(2, 20)
                self.divisions.setValue(2)
                self.divisions.setToolTip(texts.SNAP_DIVISIONS_TIP)
                caption = QLabel(" " + texts.SNAP_DIVISIONS + " ")
                caption.setToolTip(texts.SNAP_DIVISIONS_TIP)
                self.addWidget(caption)
                self.divisions.valueChanged.connect(lambda _v: self.changed.emit())
                self.addWidget(self.divisions)
            if name == "distance":
                self.distance = QDoubleSpinBox()
                self.distance.setObjectName("snap_distance")
                self.distance.setRange(0.0, 100000.0)
                self.distance.setDecimals(3)
                self.distance.setValue(10.0)
                self.distance.setSuffix(" mm")
                self.distance.valueChanged.connect(lambda _v: self.changed.emit())
                self.distance.setToolTip(texts.SNAP_DISTANCE_TIP)
                caption = QLabel(" " + texts.SNAP_DISTANCE + " ")
                caption.setToolTip(texts.SNAP_DISTANCE_TIP)
                self.addWidget(caption)
                self.addWidget(self.distance)
        # Die beiden Nullpunkt-Aktionen sitzen als Knöpfe in der Eingabezeile
        # (DrawPage), damit die Fang-Leiste auch auf kleinen Bildschirmen passt.
        self.rel_zero_action = QAction(icon("rel_zero"), texts.REL_ZERO_SET, self)
        self.rel_zero_action.setToolTip(texts.REL_ZERO_SET_TIP)
        self.rel_zero_action.triggered.connect(self.set_rel_zero_requested)
        self.rel_lock_action = QAction(icon("rel_lock"), texts.REL_ZERO_LOCK, self)
        self.rel_lock_action.setToolTip(texts.REL_ZERO_LOCK_TIP)
        self.rel_lock_action.setCheckable(True)
        self.rel_lock_action.toggled.connect(self.rel_zero_lock_changed)
        self.apply_keys(load_keys(settings))

    def apply_keys(self, keys: dict[str, str]) -> None:
        """Tastenbelegung übernehmen."""
        apply_keys(self.actions_by_name, keys)

    def is_on(self, name: str) -> bool:
        """Ist die Fangart ``name`` eingeschaltet?"""
        return self.actions_by_name[name].isChecked()

    def modes(self) -> SnapMode:
        """Alle eingeschalteten Fangarten (Auto = End-, Mittel-, Zentrums-, Schnittpunkt)."""
        result = SnapMode.FREE
        for name, mode in MODE_OF.items():
            if self.is_on(name):
                result |= mode
        if self.is_on("auto"):
            result |= AUTO_MODES
        return result

    def restrict(self) -> Restrict:
        """Ortho an (F3) = waagerecht/senkrecht."""
        return Restrict.ORTHO if self.is_on("ortho") else Restrict.NONE
