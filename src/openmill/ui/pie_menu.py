"""Kreismenü (Erik, Video 5, 25.12.2026): Strg + rechte Maustaste.

Innen ein Kreis mit allen Reitern des Menübands. Fährt die Maus auf einen
Reiter, erscheinen daneben seine Befehle, nach Gruppen geordnet. Ein Klick
führt den Befehl aus und schließt das Menü; Esc oder ein Klick daneben
schließt es ohne Befehl.
"""

from __future__ import annotations

import math

from PySide6.QtCore import QPoint, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QAction, QColor, QMouseEvent, QPainter, QPainterPath, QPaintEvent, QPen
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from openmill.ui.ribbon import Ribbon

PIE_RADIUS = 120
PIE_HOLE = 34
PANEL_COLUMNS = 3


class PieWheel(QWidget):
    """Der Kreis mit den Reitern; meldet den Reiter unter der Maus."""

    hovered = Signal(int)

    def __init__(self, titles: list[str], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.titles = titles
        self.current = -1
        self.setMouseTracking(True)
        self.setFixedSize(QSize(2 * PIE_RADIUS + 4, 2 * PIE_RADIUS + 4))

    def _center(self) -> QPointF:
        return QPointF(self.width() / 2, self.height() / 2)

    def sector_at(self, pos: QPointF) -> int:
        """Nummer des Reiters an der Stelle, -1 = Mitte oder außerhalb."""
        d = pos - self._center()
        r = math.hypot(d.x(), d.y())
        if r < PIE_HOLE or r > PIE_RADIUS or not self.titles:
            return -1
        ang = math.degrees(math.atan2(-d.y(), d.x()))  # 0° rechts, gegen UZS
        step = 360.0 / len(self.titles)
        # Reiter 0 oben, dann im Uhrzeigersinn
        k = ((90.0 - ang) + step / 2) % 360.0
        return int(k // step)

    def sector_center(self, index: int) -> QPointF:
        step = 360.0 / len(self.titles)
        ang = math.radians(90.0 - index * step)
        r = (PIE_RADIUS + PIE_HOLE) / 2
        c = self._center()
        return QPointF(c.x() + r * math.cos(ang), c.y() - r * math.sin(ang))

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # Qt-Methodenname
        index = self.sector_at(event.position())
        if index >= 0 and index != self.current:
            self.current = index
            self.update()
            self.hovered.emit(index)

    def paintEvent(self, _event: QPaintEvent) -> None:  # Qt-Methodenname
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        pal = self.palette()
        c = self._center()
        n = max(1, len(self.titles))
        step = 360.0 / n
        outer = QRectF(c.x() - PIE_RADIUS, c.y() - PIE_RADIUS, 2 * PIE_RADIUS, 2 * PIE_RADIUS)
        inner = QRectF(c.x() - PIE_HOLE, c.y() - PIE_HOLE, 2 * PIE_HOLE, 2 * PIE_HOLE)
        for i, title in enumerate(self.titles):
            start = 90.0 - i * step + step / 2  # Qt: Grad gegen UZS ab 3 Uhr
            path = QPainterPath()
            path.arcMoveTo(outer, start)
            path.arcTo(outer, start, -step)
            path.arcTo(inner, start - step, step)
            path.closeSubpath()
            fill = pal.highlight().color() if i == self.current else pal.button().color()
            p.setBrush(fill)
            p.setPen(QPen(pal.mid().color(), 1.2))
            p.drawPath(path)
            p.setPen(pal.highlightedText().color() if i == self.current
                     else pal.buttonText().color())
            mid = self.sector_center(i)
            p.drawText(QRectF(mid.x() - 50, mid.y() - 12, 100, 24),
                       Qt.AlignmentFlag.AlignCenter, title)
        p.setBrush(QColor(0, 0, 0, 0))
        p.setPen(QPen(pal.mid().color(), 1.2))
        p.drawEllipse(inner)


class PieMenu(QFrame):
    """Kreismenü mit allen Reitern; daneben die Befehle des Reiters unter der Maus."""

    def __init__(self, ribbon: Ribbon,
                 extra: dict[str, list[tuple[str, list[QAction]]]] | None = None,
                 parent: QWidget | None = None) -> None:
        super().__init__(parent, Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint)
        self.extra = extra or {}
        """Befehle für Reiter ohne eigene Gruppen (z. B. „Datei“)."""
        self.setObjectName("pie_menu")
        self.setFrameShape(QFrame.Shape.StyledPanel)
        self.ribbon = ribbon
        self.keys = [ribbon.key_at(i) for i in range(ribbon.count())
                     if ribbon.key_at(i) and ribbon.isTabVisible(i)]
        titles = [ribbon.tabText(ribbon.index_of(k)).replace("&", "") for k in self.keys]
        self.wheel = PieWheel(titles)
        self.wheel.hovered.connect(self.show_page)
        self.panel = QWidget()
        self.panel.setObjectName("pie_panel")
        self.panel_layout = QVBoxLayout(self.panel)
        self.panel_layout.setContentsMargins(6, 6, 6, 6)
        self.buttons: list[QToolButton] = []
        row = QHBoxLayout(self)
        row.setContentsMargins(4, 4, 4, 4)
        row.addWidget(self.wheel, 0, Qt.AlignmentFlag.AlignTop)
        row.addWidget(self.panel, 1)
        self.current_key = ""

    def show_page(self, index: int) -> None:
        """Befehle des Reiters ``index`` (in der Reihenfolge der Gruppen) zeigen."""
        if not 0 <= index < len(self.keys):
            return
        key = self.keys[index]
        if key == self.current_key:
            return
        self.current_key = key
        self.wheel.current = index
        self.wheel.update()
        while self.panel_layout.count():
            item = self.panel_layout.takeAt(0)
            w = item.widget() if item is not None else None
            if w is not None:
                w.deleteLater()
        self.buttons = []
        sections = [(g.caption, g.actions_shown()) for g in self.ribbon.pages[key].groups]
        for caption_text, all_actions in sections or self.extra.get(key, []):
            actions = [a for a in all_actions if a.isVisible()]
            if not actions:
                continue
            caption = QLabel(f"<b>{caption_text}</b>")
            self.panel_layout.addWidget(caption)
            box = QWidget()
            grid = QGridLayout(box)
            grid.setContentsMargins(0, 0, 0, 0)
            grid.setSpacing(1)
            for i, action in enumerate(actions):
                b = QToolButton()
                b.setDefaultAction(action)
                b.setAutoRaise(True)
                b.setIconSize(QSize(20, 20))
                b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
                b.clicked.connect(self.close)
                grid.addWidget(b, i // PANEL_COLUMNS, i % PANEL_COLUMNS)
                self.buttons.append(b)
            self.panel_layout.addWidget(box)
        self.panel_layout.addStretch(1)
        self.adjustSize()

    def open_at(self, global_pos: QPoint) -> None:
        """Mit der Kreismitte am Mauszeiger öffnen."""
        if self.keys:
            self.show_page(0)
        self.adjustSize()
        top_left = global_pos - QPoint(self.wheel.width() // 2 + 4, self.wheel.height() // 2 + 4)
        screen = self.screen().availableGeometry() if self.screen() else None
        if screen is not None:
            top_left.setX(max(screen.left(), min(top_left.x(), screen.right() - self.width())))
            top_left.setY(max(screen.top(), min(top_left.y(), screen.bottom() - self.height())))
        self.move(top_left)
        self.show()
