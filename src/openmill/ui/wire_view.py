"""3D-Drahtmodell der Zeichnung (Reiter Ansicht → „3D“, Erik 25.12.2026).

Zeigt genau die Konstruktion aus dem Zeichenbereich räumlich: jede Kontur
oben auf Z 0 und – wenn ihr eine Tiefe gegeben wurde – noch einmal unten auf
Z −Tiefe, verbunden mit senkrechten Kanten. Das Rohteil erscheint als
Drahtquader. Gezeichnet wird ohne OpenGL mit QPainter, damit es auf jedem
Schulrechner läuft.

Linke Maustaste ziehen dreht, mittlere verschiebt, Mausrad zoomt,
Doppelklick stellt die Ansicht zurück.
"""

from __future__ import annotations

import math
from collections.abc import Callable

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QMouseEvent, QPainter, QPaintEvent, QPen, QPolygonF, QWheelEvent
from PySide6.QtWidgets import QWidget

from openmill.core.document import Document
from openmill.core.entities import Circle, Entity, Segment, segments_of
from openmill.core.vec import Vec2

Point3 = tuple[float, float, float]

COLOR_BG = QColor("#2b2f3a")
COLOR_TOP = QColor("#e8e8e8")
COLOR_BOTTOM = QColor("#4fc3f7")
COLOR_EDGE = QColor("#7f8c99")
COLOR_STOCK = QColor("#e0a050")
COLOR_AXES = (QColor("#e74c3c"), QColor("#2ecc71"), QColor("#3498db"))
ARC_STEP_DEG = 10.0
"""Bögen werden in Stücke von höchstens so vielen Grad zerlegt."""
EDGES_PER_CIRCLE = 8
DEFAULT_AZIMUTH = -35.0
DEFAULT_ELEVATION = 35.0


def sample_segment(s: Segment) -> list[Vec2]:
    """Punkte entlang eines Teilstücks (ohne den Endpunkt)."""
    if not s.is_arc:
        return [s.start]
    n = max(2, math.ceil(abs(math.degrees(s.sweep_rad)) / ARC_STEP_DEG))
    total = s.length()
    return [s.point_at_length(total * k / n) for k in range(n)]


def outline(e: Entity) -> tuple[list[Vec2], list[Vec2]]:
    """(Linienzug, Punkte für senkrechte Kanten) eines Elements."""
    segs = segments_of(e)
    pts: list[Vec2] = []
    for s in segs:
        pts.extend(sample_segment(s))
    pts.append(segs[-1].end)
    if isinstance(e, Circle):
        corners = [Vec2(e.center.x + e.radius * math.cos(a), e.center.y + e.radius * math.sin(a))
                   for a in (2 * math.pi * k / EDGES_PER_CIRCLE for k in range(EDGES_PER_CIRCLE))]
    else:
        corners = [s.start for s in segs]
        if segs[-1].end.distance_to(segs[0].start) > 1e-6:
            corners.append(segs[-1].end)
    return pts, corners


class WireView3D(QWidget):
    """Räumliche Drahtansicht des Dokuments."""

    def __init__(self, doc_source: Callable[[], Document],
                 parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("wire_view")
        self.setMinimumSize(300, 240)
        self.setMouseTracking(True)
        self._doc_source = doc_source
        self.stock: tuple[Vec2, Vec2, float] | None = None
        """Rohteil: (min, max, Dicke)."""
        self.depth_fallback: Callable[[str], float | None] = lambda _id: None
        """Tiefe aus den Bearbeitungen, falls am Element keine festgelegt ist."""
        self.azimuth = DEFAULT_AZIMUTH
        self.elevation = DEFAULT_ELEVATION
        self.zoom = 1.0
        self.pan = QPointF(0, 0)
        self._drag: QPointF | None = None
        self._pan_from: QPointF | None = None

    # --- Daten -------------------------------------------------------------
    @property
    def doc(self) -> Document:
        """Das Dokument des Zeichenbereichs (wechselt mit dem geöffneten Projekt)."""
        return self._doc_source()

    def set_stock(self, rect: tuple[Vec2, Vec2] | None, thickness: float) -> None:
        self.stock = (rect[0], rect[1], thickness) if rect is not None else None
        self.update()

    def entity_depth(self, entity_id: str) -> float:
        d = self.doc.depth_of(entity_id)
        if d is None:
            d = self.depth_fallback(entity_id)
        return d or 0.0

    def reset_view(self) -> None:
        self.azimuth, self.elevation, self.zoom = DEFAULT_AZIMUTH, DEFAULT_ELEVATION, 1.0
        self.pan = QPointF(0, 0)
        self.update()

    def lines(self) -> list[tuple[list[Point3], QColor]]:
        """Alle Linienzüge im Raum mit Farbe (auch für Tests)."""
        out: list[tuple[list[Point3], QColor]] = []
        construction = {layer.id for layer in self.doc.layers if layer.construction}
        for e in self.doc.visible_entities():
            if e.layer in construction:
                continue
            pts, corners = outline(e)
            out.append(([(p.x, p.y, 0.0) for p in pts], COLOR_TOP))
            d = self.entity_depth(e.id)
            if d > 0:
                out.append(([(p.x, p.y, -d) for p in pts], COLOR_BOTTOM))
                for c in corners:
                    out.append(([(c.x, c.y, 0.0), (c.x, c.y, -d)], COLOR_EDGE))
        if self.stock is not None:
            lo, hi, t = self.stock
            for z in (0.0, -t):
                out.append(([(lo.x, lo.y, z), (hi.x, lo.y, z), (hi.x, hi.y, z), (lo.x, hi.y, z),
                             (lo.x, lo.y, z)], COLOR_STOCK))
            for x, y in ((lo.x, lo.y), (hi.x, lo.y), (hi.x, hi.y), (lo.x, hi.y)):
                out.append(([(x, y, 0.0), (x, y, -t)], COLOR_STOCK))
        return out

    # --- Projektion ----------------------------------------------------------
    def _bounds(self, lines: list[tuple[list[Point3], QColor]]) -> tuple[Point3, float]:
        xs = [p[0] for pts, _ in lines for p in pts]
        ys = [p[1] for pts, _ in lines for p in pts]
        zs = [p[2] for pts, _ in lines for p in pts]
        if not xs:
            return (0.0, 0.0, 0.0), 100.0
        center = ((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, (min(zs) + max(zs)) / 2)
        size = max(max(xs) - min(xs), max(ys) - min(ys), max(zs) - min(zs), 1.0)
        return center, size

    def projector(self, lines: list[tuple[list[Point3], QColor]]) -> Callable[[Point3], QPointF]:
        center, size = self._bounds(lines)
        az, el = math.radians(self.azimuth), math.radians(self.elevation)
        ca, sa, ce, se = math.cos(az), math.sin(az), math.cos(el), math.sin(el)
        scale = 0.8 * min(self.width(), self.height()) / size * self.zoom
        cx = self.width() / 2 + self.pan.x()
        cy = self.height() / 2 + self.pan.y()

        def project(p: Point3) -> QPointF:
            x, y, z = p[0] - center[0], p[1] - center[1], p[2] - center[2]
            rx = x * ca - y * sa
            ry = x * sa + y * ca
            sx = rx
            sy = ry * se + z * ce  # nach oben positiv
            return QPointF(cx + sx * scale, cy - sy * scale)

        return project

    # --- Zeichnen ------------------------------------------------------------
    def paintEvent(self, event: QPaintEvent) -> None:  # Qt-Methodenname
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), COLOR_BG)
        lines = self.lines()
        project = self.projector(lines)
        for pts, color in lines:
            p.setPen(QPen(color, 1.4))
            p.drawPolyline(QPolygonF([project(q) for q in pts]))
        self._paint_axes(p)
        p.end()

    def _paint_axes(self, p: QPainter) -> None:
        """Kleines Achsenkreuz unten links (X rot, Y grün, Z blau)."""
        az, el = math.radians(self.azimuth), math.radians(self.elevation)
        ca, sa, ce, se = math.cos(az), math.sin(az), math.cos(el), math.sin(el)
        origin = QPointF(40, self.height() - 40)
        for (x, y, z), color, name in zip(((1, 0, 0), (0, 1, 0), (0, 0, 1)), COLOR_AXES, "XYZ",
                                          strict=True):
            rx = x * ca - y * sa
            ry = x * sa + y * ca
            end = QPointF(origin.x() + rx * 25, origin.y() - (ry * se + z * ce) * 25)
            p.setPen(QPen(color, 2))
            p.drawLine(origin, end)
            p.drawText(end + QPointF(3, 3), name)

    # --- Maus ----------------------------------------------------------------
    def mousePressEvent(self, event: QMouseEvent) -> None:  # Qt-Methodenname
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag = event.position()
        elif event.button() == Qt.MouseButton.MiddleButton:
            self._pan_from = event.position()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # Qt-Methodenname
        pos = event.position()
        if self._drag is not None:
            delta = pos - self._drag
            self.azimuth = (self.azimuth - delta.x() * 0.5) % 360
            self.elevation = max(-89.0, min(89.0, self.elevation + delta.y() * 0.5))
            self._drag = pos
            self.update()
        elif self._pan_from is not None:
            self.pan += pos - self._pan_from
            self._pan_from = pos
            self.update()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # Qt-Methodenname
        self._drag = None
        self._pan_from = None

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:  # Qt-Methodenname
        self.reset_view()

    def wheelEvent(self, event: QWheelEvent) -> None:  # Qt-Methodenname
        steps = event.angleDelta().y() / 120
        self.zoom = max(0.05, min(50.0, self.zoom * (1.15 ** steps)))
        self.update()
