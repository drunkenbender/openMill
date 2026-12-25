"""Lineale am Zeichenbereich (Erik, Video 25.12.2026).

Oben eine Skala für X, links eine für Y, jeweils mit einem Marker, wo der
Mauszeiger gerade steht. So lässt sich die Lage besser abschätzen.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QPainter, QPaintEvent, QPalette, QPen, QPolygonF
from PySide6.QtWidgets import QWidget

from openmill.core.vec import Vec2
from openmill.ui.view_transform import grid_step

if TYPE_CHECKING:
    from openmill.ui.canvas import Canvas

RULER_PX = 22
"""Breite (bzw. Höhe) eines Lineals in Pixeln."""
LABEL_MIN_PX = 60
"""Mindestabstand der beschrifteten Striche."""
COLOR_MARKER = QColor("#e74c3c")


def _label(value: float, step: float) -> str:
    if step >= 1:
        return f"{value:.0f}"
    decimals = 1 if step >= 0.1 else 2
    return f"{value:.{decimals}f}".replace(".", ",")


class Ruler(QWidget):
    """Lineal für eine Achse; liest Zoom und Mausposition aus dem Zeichenbereich."""

    def __init__(self, canvas: Canvas, horizontal: bool, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.canvas = canvas
        self.horizontal = horizontal
        self.setObjectName("ruler_x" if horizontal else "ruler_y")
        if horizontal:
            self.setFixedHeight(RULER_PX)
        else:
            self.setFixedWidth(RULER_PX)

    def ticks(self) -> list[tuple[float, float, bool]]:
        """(Bildschirmposition, Weltwert, beschriftet?) aller sichtbaren Striche."""
        view = self.canvas.view
        major = grid_step(view.scale, LABEL_MIN_PX)
        minor = major / 5
        length = self.canvas.width() if self.horizontal else self.canvas.height()
        if self.horizontal:
            a, b = view.to_world(0, 0).x, view.to_world(length, 0).x
        else:
            a, b = view.to_world(0, length).y, view.to_world(0, 0).y
        lo, hi = min(a, b), max(a, b)
        out: list[tuple[float, float, bool]] = []
        k = int(lo // minor)
        while k * minor <= hi and len(out) < 2000:
            value = k * minor
            pos = self._screen(value)
            labelled = abs(value / major - round(value / major)) < 1e-6
            out.append((pos, value, labelled))
            k += 1
        return out

    def _screen(self, value: float) -> float:
        sx, sy = self.canvas.view.to_screen(Vec2(value, value))
        return sx if self.horizontal else sy

    def marker(self) -> float | None:
        """Bildschirmposition des Markers (Mausposition) oder None."""
        cur = self.canvas.cursor_world
        if cur is None:
            return None
        return self._screen(cur.x if self.horizontal else cur.y)

    def paintEvent(self, event: QPaintEvent) -> None:  # Qt-Methodenname
        p = QPainter(self)
        pal = self.palette()
        p.fillRect(self.rect(), pal.color(QPalette.ColorRole.Window))
        text = pal.color(QPalette.ColorRole.WindowText)
        p.setPen(QPen(text, 1))
        font = p.font()
        font.setPointSizeF(max(6.5, font.pointSizeF() * 0.8))
        p.setFont(font)
        size = RULER_PX
        major = grid_step(self.canvas.view.scale, LABEL_MIN_PX)
        for pos, value, labelled in self.ticks():
            tick = size * (0.55 if labelled else 0.25)
            if self.horizontal:
                p.drawLine(QPointF(pos, size), QPointF(pos, size - tick))
                if labelled:
                    p.drawText(QPointF(pos + 2, 10), _label(value, major))
            else:
                p.drawLine(QPointF(size, pos), QPointF(size - tick, pos))
                if labelled:
                    p.save()
                    p.translate(10, pos - 2)
                    p.rotate(-90)
                    p.drawText(QPointF(0, 0), _label(value, major))
                    p.restore()
        # Kante zum Zeichenbereich
        if self.horizontal:
            p.drawLine(0, size - 1, self.width(), size - 1)
        else:
            p.drawLine(size - 1, 0, size - 1, self.height())
        m = self.marker()
        if m is not None:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(COLOR_MARKER)
            if self.horizontal:
                tri = [QPointF(m - 5, size - 9), QPointF(m + 5, size - 9), QPointF(m, size - 1)]
                p.setPen(QPen(COLOR_MARKER, 1))
                p.drawLine(QPointF(m, 0), QPointF(m, size))
            else:
                tri = [QPointF(size - 9, m - 5), QPointF(size - 9, m + 5), QPointF(size - 1, m)]
                p.setPen(QPen(COLOR_MARKER, 1))
                p.drawLine(QPointF(0, m), QPointF(size, m))
            p.drawPolygon(QPolygonF(tri))
        p.end()


class RulerCorner(QWidget):
    """Leeres Eckstück oben links zwischen den Linealen."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(RULER_PX, RULER_PX)

    def paintEvent(self, event: QPaintEvent) -> None:  # Qt-Methodenname
        p = QPainter(self)
        p.fillRect(self.rect(), self.palette().color(QPalette.ColorRole.Window))
        p.end()
