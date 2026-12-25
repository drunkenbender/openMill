"""3D-Drahtmodell der Zeichnung (Reiter Ansicht → „3D“, Erik 25.12.2026).

Zeigt genau die Konstruktion aus dem Zeichenbereich räumlich: jede Kontur
oben auf Z 0 und – wenn ihr eine Tiefe gegeben wurde – noch einmal unten auf
Z −Tiefe, verbunden mit senkrechten Kanten. Das Rohteil erscheint als
Drahtquader. Gezeichnet wird ohne OpenGL mit QPainter, damit es auf jedem
Schulrechner läuft.

Erik (25.12., zweites Video): In 3D soll man weiterarbeiten können
(Verschieben, Kopieren, Zeichnen). Deshalb leitet die Ansicht die Maus an den
Zeichenbereich weiter: Die Mausposition wird auf die Ebene Z 0 umgerechnet,
dort wird gefangen, gewählt und gezeichnet wie in 2D.

Linke Maustaste: wählen bzw. Punkte für den Befehl; mit gedrückter Taste
ziehen (ohne Befehl) dreht. Mittlere Taste dreht, mit Umschalt verschiebt.
Rechte Maustaste wie in 2D. Mausrad zoomt, Doppelklick stellt zurück.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from typing import TYPE_CHECKING

from PySide6.QtCore import QPointF, Qt, QTimer
from PySide6.QtGui import (
    QColor,
    QKeyEvent,
    QMouseEvent,
    QPainter,
    QPaintEvent,
    QPen,
    QPolygonF,
    QWheelEvent,
)
from PySide6.QtWidgets import QWidget

from openmill.core.document import Document
from openmill.core.entities import Circle, Entity, Segment, segments_of
from openmill.core.vec import Vec2

if TYPE_CHECKING:
    from openmill.ui.canvas import Canvas

Point3 = tuple[float, float, float]

COLOR_BG = QColor("#2b2f3a")
COLOR_TOP = QColor("#e8e8e8")
COLOR_BOTTOM = QColor("#4fc3f7")
COLOR_EDGE = QColor("#7f8c99")
COLOR_STOCK = QColor("#e0a050")
COLOR_SELECTED = QColor("#ffb000")
COLOR_HOVER = QColor("#00e5ff")
COLOR_PREVIEW = QColor("#4fc3f7")
COLOR_SNAP = QColor("#ff5cf0")
DRAG_PX = 6
MIN_ELEVATION = 5.0
"""Flacher geht es nicht: sonst lässt sich die Mausposition nicht mehr auf Z 0 umrechnen."""
COLOR_AXES = (QColor("#e74c3c"), QColor("#2ecc71"), QColor("#3498db"))
ARC_STEP_DEG = 10.0
"""Bögen werden in Stücke von höchstens so vielen Grad zerlegt."""
EDGES_PER_CIRCLE = 8
DEFAULT_AZIMUTH = -35.0
DEFAULT_ELEVATION = 35.0
PICK_PX_3D = 8.0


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

    def __init__(self, canvas: Canvas, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("wire_view")
        self.setMinimumSize(300, 240)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.canvas = canvas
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
        self._press: QPointF | None = None
        self._rotating = False
        self._params: tuple[float, ...] | None = None
        """Projektion beim letzten Zeichnen: Mitte xyz, Maßstab, Winkel, Bildmitte."""
        self._seen: object = None
        # Änderungen am Dokument (z. B. Eingabe in der Eingabezeile) nachziehen
        self._timer = QTimer(self)
        self._timer.setInterval(150)
        self._timer.timeout.connect(self._poll)
        self._timer.start()

    # --- Daten -------------------------------------------------------------
    @property
    def doc(self) -> Document:
        """Das Dokument des Zeichenbereichs (wechselt mit dem geöffneten Projekt)."""
        return self.canvas.doc

    def _poll(self) -> None:
        if not self.isVisible():
            return
        state = (self.doc.state, frozenset(self.canvas.selected))
        if state != self._seen:
            self._seen = state
            self.update()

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
            if e.id in self.canvas.selected:
                top = COLOR_SELECTED
            elif e.id in self.canvas.hover_ids:
                top = COLOR_HOVER
            else:
                top = COLOR_TOP
            out.append(([(p.x, p.y, 0.0) for p in pts], top))
            d = self.entity_depth(e.id)
            if d > 0:
                out.append(([(p.x, p.y, -d) for p in pts], COLOR_BOTTOM))
                for c in corners:
                    out.append(([(c.x, c.y, 0.0), (c.x, c.y, -d)], COLOR_EDGE))
        if self.stock is not None:
            lo, hi, t = self.stock
            for z in (0.0, -t):
                out.append(([(lo.x, lo.y, z), (hi.x, lo.y, z), (hi.x, hi.y, z), (lo.x, hi.y, z),
                             (lo.x, lo.y, z)], self.canvas.stock_color))
            for x, y in ((lo.x, lo.y), (hi.x, lo.y), (hi.x, hi.y), (lo.x, hi.y)):
                out.append(([(x, y, 0.0), (x, y, -t)], self.canvas.stock_color))
        return out

    # --- Projektion ----------------------------------------------------------
    def _bounds(self, lines: list[tuple[list[Point3], QColor]]) -> tuple[Point3, float]:
        if self.stock is not None:  # ruhige Ansicht: am Rohteil ausrichten
            lo, hi, t = self.stock
            xs_ = [p[0] for pts, _ in lines for p in pts] or [lo.x, hi.x]
            ys_ = [p[1] for pts, _ in lines for p in pts] or [lo.y, hi.y]
            size = max(hi.x - lo.x, hi.y - lo.y, t, 1.0)
            # Geometrie weit außerhalb des Rohteils trotzdem sichtbar halten
            size = max(size, max(xs_) - min(xs_), max(ys_) - min(ys_))
            return ((lo.x + hi.x) / 2, (lo.y + hi.y) / 2, -t / 2), size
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
        self._params = (*center, scale, ca, sa, ce, se, cx, cy)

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
            width = 2.4 if color in (COLOR_SELECTED, COLOR_HOVER) else 1.4
            p.setPen(QPen(color, width))
            p.drawPolyline(QPolygonF([project(q) for q in pts]))
        self._paint_tool(p, project)
        self._paint_axes(p)
        p.end()

    def _paint_tool(self, p: QPainter, project: Callable[[Point3], QPointF]) -> None:
        """Vorschau des laufenden Befehls und Fangsymbol auf Z 0."""
        canvas = self.canvas
        cur = canvas.cursor_world
        if cur is None:
            return
        if canvas.tool is not None:
            p.setPen(QPen(COLOR_PREVIEW, 1.4, Qt.PenStyle.DashLine))
            for e in canvas.tool.preview(cur):
                try:
                    pts, _c = outline(e)
                except (ValueError, IndexError):
                    continue
                p.drawPolyline(QPolygonF([project((q.x, q.y, 0.0)) for q in pts]))
        r = canvas.snap_result
        if r is not None and r.kind is not None:
            c = project((r.point.x, r.point.y, 0.0))
            p.setPen(QPen(COLOR_SNAP, 1.8))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRect(int(c.x()) - 5, int(c.y()) - 5, 10, 10)
        c = project((cur.x, cur.y, 0.0))
        p.setPen(QPen(COLOR_TOP, 1))
        p.drawLine(QPointF(c.x() - 8, c.y()), QPointF(c.x() + 8, c.y()))
        p.drawLine(QPointF(c.x(), c.y() - 8), QPointF(c.x(), c.y() + 8))

    def to_plane(self, pos: QPointF) -> Vec2 | None:
        """Bildschirmpunkt → Punkt auf der Ebene Z 0 (Weltkoordinaten)."""
        if self._params is None:
            self.projector(self.lines())
        assert self._params is not None
        mx, my, mz, scale, ca, sa, ce, se, cx, cy = self._params
        if abs(se) < 1e-3:
            return None
        sx = (pos.x() - cx) / scale
        sy = (cy - pos.y()) / scale
        rx = sx
        ry = (sy + mz * ce) / se  # z − Mitte = −mz auf der Ebene Z 0
        x = rx * ca + ry * sa
        y = -rx * sa + ry * ca
        return Vec2(x + mx, y + my)

    def pixels_per_mm(self) -> float:
        """Maßstab der Ebene Z 0 auf dem Bildschirm (für Fang- und Pickradius)."""
        if self._params is None:
            self.projector(self.lines())
        assert self._params is not None
        return self._params[3]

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
    def _with_scale(self, fn: Callable[[], object]) -> object:
        canvas = self.canvas
        canvas.scale_override = self.pixels_per_mm()
        try:
            return fn()
        finally:
            canvas.scale_override = None

    def _plane_snapped(self, pos: QPointF) -> tuple[Vec2, Vec2] | None:
        raw = self.to_plane(pos)
        if raw is None:
            return None
        canvas = self.canvas
        snapped = self._with_scale(lambda: canvas.snap_point(raw))
        assert isinstance(snapped, Vec2)
        return raw, snapped

    def mousePressEvent(self, event: QMouseEvent) -> None:  # Qt-Methodenname
        self.setFocus()
        pos = event.position()
        button = event.button()
        canvas = self.canvas
        if button == Qt.MouseButton.MiddleButton:
            if event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                self._pan_from = pos
            else:
                self._drag = pos
            return
        if button == Qt.MouseButton.RightButton:
            if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
                canvas.pie_requested.emit(event.globalPosition().toPoint())
                return
            canvas._right_click()
            self.update()
            return
        if button != Qt.MouseButton.LeftButton:
            return
        if canvas.tool is not None:
            got = self._plane_snapped(pos)
            if got is None:
                return
            tool = canvas.tool
            tool.ctx.pick_tol = PICK_PX_3D / self.pixels_per_mm()
            self._with_scale(lambda: tool.click(got[1]))
            canvas.tool_state_changed.emit()
            if getattr(tool, "done", False):
                canvas.tool_done.emit()
            self.update()
            return
        self._press = pos
        self._rotating = False

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # Qt-Methodenname
        pos = event.position()
        canvas = self.canvas
        if self._drag is not None:
            self._rotate(pos - self._drag)
            self._drag = pos
            return
        if self._pan_from is not None:
            self.pan += pos - self._pan_from
            self._pan_from = pos
            self.update()
            return
        if self._press is not None:
            delta = pos - self._press
            if self._rotating or abs(delta.x()) + abs(delta.y()) > DRAG_PX:
                self._rotating = True
                self._rotate(delta)
                self._press = pos
                return
        got = self._plane_snapped(pos)
        if got is None:
            return
        raw, snapped = got
        canvas.cursor_world = snapped
        canvas.cursor_moved.emit(snapped)
        self._with_scale(lambda: canvas._update_hover(raw))
        self.update()

    def _rotate(self, delta: QPointF) -> None:
        self.azimuth = (self.azimuth - delta.x() * 0.5) % 360
        self.elevation = max(MIN_ELEVATION, min(89.0, self.elevation + delta.y() * 0.5))
        self.update()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # Qt-Methodenname
        pos = event.position()
        if (event.button() == Qt.MouseButton.LeftButton and self._press is not None
                and not self._rotating and self.canvas.tool is None):
            raw = self.to_plane(pos)
            if raw is not None:
                shift = bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
                self._with_scale(lambda: self.canvas._click_select(raw, shift))
        self._drag = None
        self._pan_from = None
        self._press = None
        self._rotating = False
        self.update()

    def leaveEvent(self, event: object) -> None:  # Qt-Methodenname
        self.canvas.cursor_world = None
        self.canvas.hover_ids = set()
        self.update()

    def keyPressEvent(self, event: QKeyEvent) -> None:  # Qt-Methodenname
        self.canvas.keyPressEvent(event)  # Esc, Entf, Zahlen in die Eingabezeile …
        self.update()

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:  # Qt-Methodenname
        if self.canvas.tool is None:
            self.reset_view()

    def wheelEvent(self, event: QWheelEvent) -> None:  # Qt-Methodenname
        steps = event.angleDelta().y() / 120
        self.zoom = max(0.05, min(50.0, self.zoom * (1.15 ** steps)))
        self.update()
