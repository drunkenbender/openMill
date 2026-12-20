"""Maschinenkonfiguration unten in der linken Leiste (unter den Ebenen).

Zeigt wie Eriks Vorlage die Äste Statisch, Werkzeugseite, Werkstückseite
und Spannmittel mit dem, was OpenMill schon kennt: Maschine, Werkzeuge und
Rohteil. Doppelklick öffnet „Maschine & Rohteil“.
"""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QTreeWidget, QTreeWidgetItem, QWidget

from openmill.cam.machine import Machine
from openmill.cam.stock import Stock
from openmill.ui import texts
from openmill.ui.icons import icon


def _n(v: float) -> str:
    return f"{v:g}".replace(".", ",")


class MachineTree(QTreeWidget):
    """Baum Maschine / Werkzeuge / Rohteil / Spannmittel."""

    open_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("machine_tree")
        self.setHeaderLabel(texts.DOCK_MACHINE_TREE)
        self.setToolTip(texts.MT_HINT)
        self.itemDoubleClicked.connect(lambda _i, _c: self.open_requested.emit())

    def show_setup(self, machine: Machine, stock: Stock, tool_count: int) -> None:
        self.clear()
        static = QTreeWidgetItem(self, [texts.MT_STATIC])
        static.setIcon(0, icon("machine"))
        QTreeWidgetItem(static, [texts.MT_MACHINE.format(name=machine.name)])
        tool_side = QTreeWidgetItem(self, [texts.MT_TOOL_SIDE])
        tool_side.setIcon(0, icon("tools"))
        QTreeWidgetItem(tool_side, [texts.MT_TOOLS.format(count=tool_count)])
        work = QTreeWidgetItem(self, [texts.MT_WORK_SIDE])
        work.setIcon(0, icon("view3d"))
        x, y, z = stock.size
        QTreeWidgetItem(work, [texts.MT_STOCK.format(x=_n(x), y=_n(y), z=_n(z))
                               + f", {stock.material}"])
        clamps = QTreeWidgetItem(self, [texts.MT_CLAMPS])
        QTreeWidgetItem(clamps, [texts.MT_NONE])
        self.expandAll()
