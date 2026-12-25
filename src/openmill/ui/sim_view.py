"""Ansicht der Simulation: Höhenbild von oben, Bahnen, Werkzeugkreis.

Mausrad zoomt, mittlere oder linke Maustaste verschiebt, Doppelklick zeigt
alles. Das Höhenbild wird nur neu eingefärbt, wenn sich etwas geändert hat.
"""

from __future__ import annotations

import math

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QImage,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPaintEvent,
    QPen,
    QResizeEvent,
    QWheelEvent,
)
from PySide6.QtWidgets import QWidget

from openmill.cam.toolpath import ArcXY, Linear, Move, Rapid
from openmill.core.vec import Vec2
from openmill.sim.heightmap import Heightmap, arc_points, depth_colors
from openmill.ui.view_transform import ViewTransform

COLOR_BG = QColor("#1f2430")
COLOR_FEED = QColor(63, 167, 255, 150)
COLOR_FEED_DONE = QColor(255, 255, 255, 70)
COLOR_RAPID = QColor("#ff5252")
COLOR_TOOL = QColor("#ffb000")
COLOR_MARK = QColor("#ff5cf0")
MAX_IMAGE_CELLS = 1_000_000
"""Mehr Zellen werden für die Anzeige ausgedünnt (gerechnet wird immer fein)."""


class SimView(QWidget):
    """Draufsicht der Simulation."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("sim_view")
        self.setMinimumSize(300, 200)
        self.setMouseTracking(True)
        self.view = ViewTransform()
        self.hm: Heightmap | None = None
        self._image: QImage | None = None
        self._rgb: np.ndarray | None = None  # QImage verweist auf diese Daten
        self.moves: list[Move] = []
        self._polys: list[tuple[int, bool, list[Vec2]]] = []
        """(Index der Bewegung, Eilgang?, Weltpunkte) je Bewegung."""
        self.current = 0
        """Index der nächsten Bewegung (alles davor ist gefräst)."""
        self.tool_pos: tuple[float, float, float] | None = None
        self.tool_radius = 3.0
        self.mark: Vec2 | None = None
        self._drag: QPointF | None = None
        self._fitted = False
        self.alpha: dict[str, float] = {"stock": 1.0, "paths": 1.0, "tool": 1.0}
        """Deckkraft je Teil (Transparenz-Schieber der Simulation)."""

    # --- Daten -------------------------------------------------------------
    def set_moves(self, moves: list[Move]) -> None:
        """Bahnen als Linien vorbereiten (Bögen zerlegt)."""
        self.moves = moves
        self._polys = []
        pos: tuple[float, float, float] | None = None
        for idx, m in enumerate(moves):
            if not isinstance(m, (Rapid, Linear, ArcXY)):
                continue
            end = (m.x, m.y, m.z)
            if pos is not None:
                pts3 = arc_points(pos, m, 0.5) if isinstance(m, ArcXY) else [pos, end]
                self._polys.append((idx, isinstance(m, Rapid), [Vec2(p[0], p[1]) for p in pts3]))
            pos = end
        self.update()

    def set_heightmap(self, hm: Heightmap | None) -> None:
        """Neues Höhenbild (Zoom bleibt, außer beim ersten Mal)."""
        self.hm = hm
        self.refresh_image()
        if hm is not None and not self._fitted:
            self.zoom_all()

    def refresh_image(self) -> None:
        if self.hm is None:
            self._image = None
            self._rgb = None
        else:
            hm = self.hm
            rows, cols = hm.shape
            step = max(1, math.ceil(math.sqrt(rows * cols / MAX_IMAGE_CELLS)))
            if step > 1:  # große Rohteile gröber zeigen, damit das Abspielen flüssig bleibt
                hm = Heightmap(hm.x0, hm.y0, hm.cell * step, hm.z[::step, ::step],
                               hm.top, hm.bottom)
            rgb = depth_colors(hm)
            h, w = rgb.shape[:2]
            self._rgb = rgb
            self._image = QImage(rgb.data, w, h, 3 * w, QImage.Format.Format_RGB888)
        self.update()

    def set_position(self, current: int, tool_pos: tuple[float, float, float] | None,
                     radius: float) -> None:
        self.current = current
        self.tool_pos = tool_pos
        self.tool_radius = radius
        self.update()

    def zoom_all(self) -> None:
        if self.hm is None:
            return
        rows, cols = self.hm.shape
        lo = Vec2(self.hm.x0, self.hm.y0)
        hi = Vec2(self.hm.x0 + cols * self.hm.cell, self.hm.y0 + rows * self.hm.cell)
        for _, _, pts in self._polys:
            for p in pts:
                lo = Vec2(min(lo.x, p.x), min(lo.y, p.y))
                hi = Vec2(max(hi.x, p.x), max(hi.y, p.y))
        self.view.fit(lo, hi)
        self._fitted = True
        self.update()

    # --- Zeichnen ------------------------------------------------------------
    def paintEvent(self, event: QPaintEvent) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), COLOR_BG)
        if self.hm is not None and self._image is not None:
            rows, cols = self.hm.shape
            x0, y1 = self.view.to_screen(Vec2(self.hm.x0, self.hm.y0 + rows * self.hm.cell))
            x1, y0 = self.view.to_screen(Vec2(self.hm.x0 + cols * self.hm.cell, self.hm.y0))
            p.setOpacity(self.alpha.get("stock", 1.0))
            p.drawImage(QRectF(x0, y1, x1 - x0, y0 - y1), self._image)
        done, todo, rapid_path = QPainterPath(), QPainterPath(), QPainterPath()
        for idx, is_rapid, pts in self._polys:
            target = rapid_path if is_rapid else (done if idx < self.current else todo)
            sx, sy = self.view.to_screen(pts[0])
            target.moveTo(sx, sy)
            for q in pts[1:]:
                sx, sy = self.view.to_screen(q)
                target.lineTo(sx, sy)
        p.setOpacity(self.alpha.get("paths", 1.0))
        p.setPen(QPen(COLOR_FEED, 1.0))
        p.drawPath(todo)
        p.setPen(QPen(COLOR_FEED_DONE, 1.0))
        p.drawPath(done)
        p.setPen(QPen(COLOR_RAPID, 1.0, Qt.PenStyle.DashLine))
        p.drawPath(rapid_path)
        p.setOpacity(self.alpha.get("tool", 1.0))
        if self.tool_pos is not None:
            sx, sy = self.view.to_screen(Vec2(self.tool_pos[0], self.tool_pos[1]))
            r = max(self.tool_radius * self.view.scale, 3.0)
            p.setPen(QPen(COLOR_TOOL, 2.0))
            p.setBrush(QColor(255, 176, 0, 60))
            p.drawEllipse(QPointF(sx, sy), r, r)
        p.setOpacity(1.0)
        if self.mark is not None:
            sx, sy = self.view.to_screen(self.mark)
            p.setPen(QPen(COLOR_MARK, 2.0))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(QPointF(sx, sy), 12.0, 12.0)
            p.drawLine(QPointF(sx - 18, sy), QPointF(sx + 18, sy))
            p.drawLine(QPointF(sx, sy - 18), QPointF(sx, sy + 18))
        p.end()

    # --- Maus ----------------------------------------------------------------
    def resizeEvent(self, event: QResizeEvent) -> None:
        self.view.width = float(self.width())
        self.view.height = float(self.height())
        super().resizeEvent(event)

    def wheelEvent(self, event: QWheelEvent) -> None:
        factor = math.pow(1.0015, event.angleDelta().y())
        pos = event.position()
        self.view.zoom_at(factor, pos.x(), pos.y())
        self.update()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        self._drag = event.position()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._drag is not None and event.buttons():
            d = event.position() - self._drag
            self.view.pan_pixels(d.x(), d.y())
            self._drag = event.position()
            self.update()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        self._drag = None

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        self.zoom_all()
