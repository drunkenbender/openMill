"""Seitenansicht eines Werkzeugs mit Maßen (M6.1).

Zeichnet Schaft, Schneidenbereich (schraffiert) und die Spitze je nach Typ:
flach, Kugel, Eckenradius, Bohrer- oder V-Spitze. Maßstab passt sich an.
"""

from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QPainter, QPainterPath, QPaintEvent, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget

from openmill.cam.tools import Tool

COLOR_SHANK = QColor("#9aa3b5")
COLOR_FLUTE = QColor("#4f8fd6")
COLOR_DIM = QColor("#444b5a")


def tool_outline(tool: Tool) -> list[tuple[float, float]]:
    """Umriss in mm (x quer, y nach oben, Spitze bei y = 0), linke Hälfte gespiegelt.

    Wird auch für Tests benutzt: Der breiteste Punkt ist der Durchmesser, die
    Höhe die Länge.
    """
    r = max(tool.diameter / 2.0, 0.1)
    length = max(tool.length, 1.0)
    right: list[tuple[float, float]] = []
    if tool.type == "ball":
        steps = 12
        for i in range(steps + 1):
            a = math.pi / 2 * i / steps
            right.append((r * math.sin(a), r - r * math.cos(a)))
    elif tool.type == "bull":
        rc = min(max(tool.corner_radius, 0.0), r)
        right.append((0.0, 0.0))
        for i in range(9):
            a = math.pi / 2 * i / 8
            right.append((r - rc + rc * math.sin(a), rc - rc * math.cos(a)))
    elif tool.type in ("drill", "vbit"):
        half = math.radians(min(max(tool.tip_angle, 1.0), 179.0) / 2)
        right += [(0.0, 0.0), (r, r / math.tan(half))]
    else:
        right += [(0.0, 0.0), (r, 0.0)]
    right.append((r, length))
    left = [(-x, y) for x, y in reversed(right)]
    return right + left


class ToolPreview(QWidget):
    """Bild des Werkzeugs."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.tool: Tool | None = None
        self.setMinimumSize(170, 220)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Expanding)

    def set_tool(self, tool: Tool | None) -> None:
        self.tool = tool
        self.update()

    def paintEvent(self, event: QPaintEvent) -> None:  # Qt-Methodenname
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QColor("#f4f6fa"))
        tool = self.tool
        if tool is None:
            p.end()
            return
        outline = tool_outline(tool)
        width_mm = max(abs(x) for x, _ in outline) * 2
        height_mm = max(y for _, y in outline)
        margin = 34.0
        scale = min((self.width() - 2 * margin) / max(width_mm, 1e-6),
                    (self.height() - 2 * margin) / max(height_mm, 1e-6))
        cx = self.width() / 2
        base = self.height() - margin

        def pt(x: float, y: float) -> QPointF:
            return QPointF(cx + x * scale, base - y * scale)

        path = QPainterPath(pt(*outline[0]))
        for x, y in outline[1:]:
            path.lineTo(pt(x, y))
        path.closeSubpath()
        p.setPen(QPen(QColor("#2b3140"), 1.2))
        p.setBrush(QBrush(COLOR_SHANK))
        p.drawPath(path)

        # Schneidenbereich schraffiert
        flute = min(max(tool.flute_length, 0.0), height_mm)
        p.save()
        p.setClipPath(path)
        clip = QRectF(pt(-width_mm, flute), pt(width_mm, 0))
        p.fillRect(clip, COLOR_FLUTE)
        p.setPen(QPen(QColor("#dfe9f7"), 1.0))
        step = max(6.0, tool.diameter * scale / 3)
        x = clip.left() - clip.height()
        while x < clip.right():
            p.drawLine(QPointF(x, clip.bottom()), QPointF(x + clip.height() * 0.6, clip.top()))
            x += step
        p.restore()

        # Maße: Durchmesser oben, Länge und Schneidenlänge rechts
        p.setPen(QPen(COLOR_DIM, 1.0))
        r = tool.diameter / 2
        y_top = pt(0, height_mm).y() - 12
        p.drawLine(QPointF(pt(-r, 0).x(), y_top), QPointF(pt(r, 0).x(), y_top))
        p.drawText(QRectF(0, y_top - 18, self.width(), 16), Qt.AlignmentFlag.AlignCenter,
                   f"Ø {tool.diameter:g}".replace(".", ","))
        x_dim = pt(r, 0).x() + 10
        p.drawLine(QPointF(x_dim, pt(0, 0).y()), QPointF(x_dim, pt(0, height_mm).y()))
        p.drawLine(QPointF(x_dim + 8, pt(0, 0).y()), QPointF(x_dim + 8, pt(0, flute).y()))
        p.save()
        p.translate(x_dim + 22, pt(0, flute / 2).y())
        p.drawText(QPointF(0, 0), f"{tool.flute_length:g}".replace(".", ","))
        p.restore()
        p.drawText(QPointF(x_dim - 4, pt(0, height_mm).y() - 2),
                   f"L {tool.length:g}".replace(".", ","))
        p.end()
