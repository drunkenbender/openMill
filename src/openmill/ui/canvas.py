"""Zeichenfläche (M2.1, M2.6): Raster, Achsen, Elemente, Zoom, Pan, Auswahl, Griffe.

Die Zeichenfläche ist ein einfaches ``QWidget``, das alles selbst malt. Die
Spezifikation nennt ``QGraphicsView``; ein eigenes Widget ist hier einfacher,
weil die Elemente ohnehin im Kern liegen und nur angezeigt werden: Es gibt
keine zweite Kopie der Geometrie in einer Qt-Szene, die man abgleichen müsste.
Die Umrechnung Welt ↔ Bildschirm steckt in :mod:`openmill.ui.view_transform`.

Maus:

* Mausrad: Zoom um den Mauszeiger
* mittlere Taste ziehen: Ansicht verschieben (Pan)
* linke Taste: Punkt für den aktiven Befehl bzw. Auswahl
* rechte Taste: letzten Punkt zurücknehmen
"""

from __future__ import annotations

import math
from typing import Any

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QImage,
    QKeyEvent,
    QLinearGradient,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPaintEvent,
    QPen,
    QPolygonF,
    QResizeEvent,
    QTransform,
    QWheelEvent,
)
from PySide6.QtWidgets import QWidget

from openmill.cam.toolpath import ArcXY, Rapid, Toolpath
from openmill.core.document import Document
from openmill.core.entities import Circle, Entity, Line, Polyline, bbox, segments_of
from openmill.core.selection import grips, move_grip, pick, select_in_box
from openmill.core.snap import SnapMode, SnapResult, connected_ids, snap
from openmill.core.vec import Vec2
from openmill.image.background import pixel_to_world
from openmill.io.project_file import BackgroundImage
from openmill.ui import texts
from openmill.ui.snap_bar import MODE_OF
from openmill.ui.tools.base import Tool
from openmill.ui.view_transform import ViewTransform, grid_step

PICK_PX = 10.0
"""Fangradius beim Anklicken in Bildschirmpixeln (Spezifikation: Standard 10 px)."""
GRIP_PX = 4.0
"""Halbe Kantenlänge eines Griffs in Pixeln."""
DRAG_PX = 8.0
"""Ab so vielen Pixeln Mausweg wird aus einem Klick ein Auswahlfenster.

Erik (Video 22.12.): Ein Klick auf eine Kontur brauchte manchmal zwei Klicks –
eine kleine Handbewegung machte aus dem Klick ein (leeres) Auswahlfenster.
Deshalb großzügig; ein Fenster, das nichts trifft, wirkt außerdem wie ein Klick."""
ZOOM_STEP = 1.25
"""Zoomfaktor je Mausrad-Raste."""

# Farben (dunkler Hintergrund wie in vielen CAD-Programmen)
COLOR_BG = QColor("#1f2430")
COLOR_GRID = QColor("#2b3140")
COLOR_GRID_MAJOR = QColor("#384054")
COLOR_AXIS_X = QColor("#c0504d")
COLOR_AXIS_Y = QColor("#5a9e4b")
COLOR_ENTITY = QColor("#e6e6e6")
COLOR_CONSTRUCTION = QColor("#7f8ca8")
COLOR_SELECTED = QColor("#ffb000")
COLOR_PREVIEW = QColor("#4fc3f7")
COLOR_GRIP = QColor("#2f7df6")
COLOR_WINDOW = QColor(47, 125, 246, 40)  # Fenster links→rechts (blau)
COLOR_CROSSING = QColor(90, 180, 90, 40)  # Fenster rechts→links (grün)
COLOR_SNAP = QColor("#ff5cf0")
COLOR_HOVER = QColor("#00e5ff")
COLOR_TOOL_SIDE = QColor("#ff7043")
"""Element unter dem Mauszeiger (Vorschau, was ein Klick trifft)."""
COLOR_REL_ZERO = QColor("#ffd54f")
COLOR_OVERLAY = QColor("#00e676")
COLOR_STOCK = QColor("#d9a066")
COLOR_FEED = QColor("#3fa7ff")
COLOR_FEED_ACTIVE = QColor("#ffb000")
COLOR_RAPID = QColor("#ff5252")
MAX_POLY_GRIPS = 12
"""Polylinien mit mehr Stützpunkten (z. B. vektorisierte Konturen) zeigen keine
Griffe: Hunderte Kästchen sähen aus wie lauter einzelne Stücke."""
SNAP_PX = 10.0
"""Fangradius in Bildschirmpixeln (Spezifikation: Standard 10 px)."""
MARK_PX = 7.0
"""Halbe Größe des Fangsymbols."""


class Canvas(QWidget):
    """Zeichenfläche für ein :class:`Document`."""

    cursor_moved = Signal(object)
    """Neue Mausposition in Weltkoordinaten (Vec2)."""
    selection_changed = Signal()
    """Die Auswahl hat sich geändert."""
    tool_state_changed = Signal()
    """Der Befehl hat einen Wert bekommen oder verloren (Aufforderung neu lesen)."""
    tool_finished = Signal()
    """Der Befehl wurde mit Esc bzw. rechter Taste ganz beendet."""
    tool_done = Signal()
    painted = Signal()
    """Neu gezeichnet (Lineale ziehen nach: Zoom, Verschieben, Mausposition)."""
    """Der Befehl wurde einmal ausgeführt (z. B. Verschieben) – er bleibt aktiv."""
    rel_zero_picked = Signal(object)
    """Neuer relativer Nullpunkt wurde angeklickt (Vec2)."""
    text_typed = Signal(str)
    """Taste auf der Zeichenfläche getippt: soll in die Eingabezeile."""
    message = Signal(str)
    pie_requested = Signal(object)
    """Strg + rechte Maustaste: Kreismenü an dieser Bildschirmstelle (QPoint)."""
    """Meldung für die Statuszeile."""

    def __init__(self, doc: Document, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("canvas")
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setMinimumSize(200, 150)
        self.view = ViewTransform(scale=2.0)
        self.home_rect: tuple[Vec2, Vec2] = (Vec2(0.0, -300.0), Vec2(420.0, 0.0))
        """Bereich für „Zoom Alles“, wenn die Zeichnung leer ist (Rohteil 420×300)."""
        self.doc = doc
        self.tool: Tool | None = None
        self.selected: set[str] = set()
        self.cursor_world: Vec2 | None = None
        self._pan_from: QPointF | None = None
        self._press_at: QPointF | None = None
        self._band_to: QPointF | None = None
        self._grip: tuple[str, int] | None = None  # (Element-ID, Griff-Nummer)
        self._grip_preview: Entity | None = None
        self.snap_source: Any = None
        """Fang-Leiste (SnapBar); None = ohne Fangen."""
        self.snap_result: SnapResult | None = None
        self.rel_zero = Vec2(0.0, 0.0)
        """Relativer Nullpunkt (wird als Kreuz angezeigt)."""
        self.picking_rel_zero = False
        """True: der nächste Klick setzt den relativen Nullpunkt."""
        self.rel_zero_locked = False
        self.background: tuple[QImage, BackgroundImage] | None = None
        """Hintergrundbild (M5.1) und seine Lage."""
        self.bg_color = QColor(COLOR_BG)
        self._grid = QColor(COLOR_GRID)
        self._grid_major = QColor(COLOR_GRID_MAJOR)
        self._entity = QColor(COLOR_ENTITY)
        self.overlay: list[Entity] = []
        """Zusätzliche Vorschau-Elemente (z. B. Ergebnis der Vektorisierung)."""
        self.stock_rect: tuple[Vec2, Vec2] | None = None
        self.stock_color = QColor(COLOR_STOCK)
        """Farbe des Rohteil-Rahmens (Werkstückfarbe aus dem Projekt)."""
        self.toolpaths: list[Toolpath] = []
        """Fräsbahnen zum Anzeigen (M7): Vorschub durchgezogen, Eilgang gestrichelt."""
        self.hover_id: str | None = None
        self.hover_ids: set[str] = set()
        self.scale_override: float | None = None
        """Pixel pro mm der 3D-Ansicht, solange dort gearbeitet wird (Fang-/Pickradius)."""
        """Element unter dem Zeiger samt allen damit verbundenen (Erik, 24.12.)."""
        """Element unter dem Mauszeiger, wird sofort andersfarbig gezeigt."""
        self.gradient = True
        """Hintergrund mit Farbverlauf (oben heller, unten dunkler)."""
        self.active_op: str | None = None
        """Bahn dieser Bearbeitung hervorheben."""
        """Rohteil (linke untere, rechte obere Ecke) als Rahmen (M6.2)."""
        doc.changed.connect(self._on_doc_changed)

    # --- Dokument und Befehl ----------------------------------------------------
    def set_bg_color(self, name: str) -> None:
        """Hintergrundfarbe (wie in alphaCAM frei wählbar); Raster und Linien passen sich an."""
        color = QColor(name)
        if not color.isValid():
            return
        self.bg_color = color
        light = color.lightness() > 150
        self._grid = color.darker(112) if light else color.lighter(130)
        self._grid_major = color.darker(125) if light else color.lighter(165)
        self._entity = QColor("#1b1b1b") if light else QColor(COLOR_ENTITY)
        self.update()

    def set_document(self, doc: Document) -> None:
        """Anderes Dokument anzeigen (nach Öffnen oder Neu)."""
        self.doc.changed.disconnect(self._on_doc_changed)
        self.doc = doc
        doc.changed.connect(self._on_doc_changed)
        self.selected.clear()
        self.selection_changed.emit()
        self.update()

    def _on_doc_changed(self) -> None:
        # Gelöschte oder nicht mehr wählbare Elemente aus der Auswahl entfernen
        allowed = {e.id for e in self.doc.selectable_entities()}
        if not self.selected <= allowed:
            self.selected &= allowed
            self.selection_changed.emit()
        self.update()

    def set_tool(self, tool: Tool | None) -> None:
        """Zeichenbefehl starten (``None`` = Auswählen)."""
        if tool is not None and self.selected:
            self.selected.clear()
            self.selection_changed.emit()
        self.tool = tool
        self.tool_state_changed.emit()
        self.update()

    def pick_tolerance(self) -> float:
        """Fangradius in mm beim aktuellen Zoom."""
        if self.scale_override:
            return PICK_PX / self.scale_override
        return self.view.px_to_mm(PICK_PX)

    # --- Auswahl -----------------------------------------------------------------
    def set_selection(self, ids: set[str]) -> None:
        """Auswahl setzen (nur wählbare Elemente werden übernommen)."""
        allowed = {e.id for e in self.doc.selectable_entities()}
        self.selected = set(ids) & allowed
        self.selection_changed.emit()
        self.update()

    def select_all(self) -> None:
        """Alle wählbaren Elemente auswählen."""
        self.set_selection({e.id for e in self.doc.selectable_entities()})

    def delete_selected(self) -> int:
        """Ausgewählte Elemente löschen (ein Undo-Schritt). Gibt die Anzahl zurück."""
        ids = [e.id for e in self.doc.entities if e.id in self.selected]
        if ids:
            self.doc.remove(ids)
        self.selected.clear()
        self.selection_changed.emit()
        return len(ids)

    # --- Ansicht -----------------------------------------------------------------
    def zoom_all(self) -> None:
        """Zoom Alles: alle sichtbaren Elemente passen ins Fenster."""
        entities = self.doc.visible_entities() + self.overlay
        if self.background is not None and self.background[1].visible:
            image, bg = self.background
            corners = [pixel_to_world(bg, image.height(), u, v)
                       for u in (0, image.width()) for v in (0, image.height())]
            entities = [*entities, Line("bild", "", corners[0], corners[3])]
            entities.append(Line("bild2", "", corners[1], corners[2]))
        if entities and self.stock_rect is not None:
            entities.append(Line("rohteil", "", *self.stock_rect))
        if entities:
            boxes = [bbox(e) for e in entities]
            lo = Vec2(min(b[0].x for b in boxes), min(b[0].y for b in boxes))
            hi = Vec2(max(b[1].x for b in boxes), max(b[1].y for b in boxes))
        else:
            lo, hi = self.home_rect
        self.view.fit(lo, hi)
        self.update()

    def resizeEvent(self, event: QResizeEvent) -> None:  # Qt-Methodenname
        self.view.width = float(max(1, self.width()))
        self.view.height = float(max(1, self.height()))
        super().resizeEvent(event)

    # --- Maus ----------------------------------------------------------------------
    def _world(self, pos: QPointF) -> Vec2:
        return self.view.to_world(pos.x(), pos.y())

    def _snapping(self) -> bool:
        """Gefangen wird beim Zeichnen, beim Ziehen eines Griffs und beim Nullpunkt-Setzen."""
        if self.tool is not None and self.tool.expects() == "pick":
            return False  # Element anklicken: kein Fangen, sonst trifft man das falsche
        return self.snap_source is not None and (
            self.tool is not None or self._grip is not None or self.picking_rel_zero
        )

    def snap_point(self, raw: Vec2) -> Vec2:
        """Mausposition fangen; Ergebnis steht danach in ``snap_result``."""
        if not self._snapping():
            self.snap_result = None
            return raw
        src = self.snap_source
        skip = self._grip[0] if self._grip is not None else None
        entities = [e for e in self.doc.visible_entities() if e.id != skip]
        base = self.tool.last_point if self.tool is not None else None
        self.snap_result = snap(
            raw,
            entities,
            src.modes(),
            SNAP_PX,
            self.scale_override or self.view.scale,
            src.restrict(),
            base,
            middle_divisions=src.divisions.value(),
            distance=src.distance.value(),
            grid=grid_step(self.scale_override or self.view.scale),
        )
        return self.snap_result.point

    def wheelEvent(self, event: QWheelEvent) -> None:  # Qt-Methodenname
        steps = event.angleDelta().y() / 120.0
        if steps:
            pos = event.position()
            self.view.zoom_at(ZOOM_STEP**steps, pos.x(), pos.y())
            self.update()
        event.accept()

    def mousePressEvent(self, event: QMouseEvent) -> None:  # Qt-Methodenname
        pos = event.position()
        button = event.button()
        if button == Qt.MouseButton.MiddleButton:
            self._pan_from = pos
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            return
        if button == Qt.MouseButton.RightButton:
            if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
                self.pie_requested.emit(event.globalPosition().toPoint())
                return
            self._right_click()
            return
        if button != Qt.MouseButton.LeftButton:
            return
        world = self.snap_point(self._world(pos))
        if self.picking_rel_zero:
            self.picking_rel_zero = False
            self.rel_zero = world
            self.rel_zero_picked.emit(world)
            self.update()
            return
        if self.tool is not None:
            self.tool.ctx.pick_tol = self.pick_tolerance()  # Zoom kann sich geändert haben
            self.tool.click(world)
            self.tool_state_changed.emit()
            if getattr(self.tool, "done", False):
                self.tool_done.emit()  # z. B. Verschieben: einmal ausgeführt
            self.update()
            return
        self._grip = self._grip_at(pos)
        self._press_at = pos

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # Qt-Methodenname
        pos = event.position()
        if self._pan_from is not None:
            delta = pos - self._pan_from
            self.view.pan_pixels(delta.x(), delta.y())
            self._pan_from = pos
        raw = self._world(pos)
        self.cursor_world = self.snap_point(raw)
        self.cursor_moved.emit(self.cursor_world)
        self._update_hover(raw)
        if self._grip is not None:
            self._grip_preview = self._moved_by_grip(self.cursor_world)
        elif self._press_at is not None and _dist(pos, self._press_at) > DRAG_PX:
            self._band_to = pos
        self.update()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # Qt-Methodenname
        pos = event.position()
        if event.button() == Qt.MouseButton.MiddleButton:
            self._pan_from = None
            self.setCursor(Qt.CursorShape.CrossCursor)
            return
        if event.button() != Qt.MouseButton.LeftButton or self.tool is not None:
            return
        shift = bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
        if self._grip is not None:
            self._finish_grip(self.snap_point(self._world(pos)))
        elif self._band_to is not None and self._press_at is not None:
            if not self._finish_band(self._press_at, pos, shift):
                self._click_select(self._world(self._press_at), shift)
        elif self._press_at is not None:
            self._click_select(self._world(pos), shift)
        self._press_at = None
        self._band_to = None
        self._grip = None
        self._grip_preview = None
        self.update()

    def leaveEvent(self, event: object) -> None:  # Qt-Methodenname
        self.cursor_world = None
        self.hover_id = None
        self.hover_ids = set()
        self.update()

    def _update_hover(self, raw: Vec2) -> None:
        """Element unter dem Mauszeiger merken (nicht beim Verschieben/Ziehen)."""
        if self._pan_from is not None or self._band_to is not None or self._grip is not None:
            self.hover_id = None
            self.hover_ids = set()
            return
        entities = self.doc.selectable_entities()
        hit = pick(entities, raw, self.pick_tolerance())
        new_id = hit.id if hit is not None else None
        if new_id != self.hover_id or (new_id is not None and new_id not in self.hover_ids):
            self.hover_ids = connected_ids(new_id, entities) if new_id is not None else set()
        self.hover_id = new_id

    def _right_click(self) -> None:
        if self.tool is None:
            return
        if not self.tool.back():
            self.tool_finished.emit()
        self.tool_state_changed.emit()
        self.update()

    # --- Tastatur ------------------------------------------------------------------
    def keyPressEvent(self, event: QKeyEvent) -> None:  # Qt-Methodenname
        text = event.text()
        if text and text.isprintable() and not event.modifiers() & (
            Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier
        ):
            self.text_typed.emit(text)  # Zahlen direkt in die Eingabezeile
            return
        super().keyPressEvent(event)

    # --- Auswahl mit der Maus ------------------------------------------------------
    def _click_select(self, world: Vec2, shift: bool) -> None:
        hit = pick(self.doc.selectable_entities(), world, self.pick_tolerance())
        if hit is None:
            if not shift and self.selected:
                self.selected.clear()
                self.selection_changed.emit()
            return
        if shift:
            self.selected ^= {hit.id}  # Umschalt-Klick: hinzufügen bzw. abwählen
        else:
            self.selected = {hit.id}
        self.selection_changed.emit()

    def _finish_band(self, start: QPointF, end: QPointF, shift: bool) -> bool:
        """Auswahlfenster auswerten; False = es hat nichts getroffen."""
        # Links → rechts: nur ganz innen. Rechts → links: alles, was berührt wird.
        crossing = end.x() < start.x()
        ids = set(
            select_in_box(self.doc.selectable_entities(), self._world(start), self._world(end),
                          crossing)
        )
        if not ids:
            return False
        self.selected = (self.selected | ids) if shift else ids
        self.selection_changed.emit()
        return True

    # --- Griffe ----------------------------------------------------------------------
    def _grip_at(self, pos: QPointF) -> tuple[str, int] | None:
        for e in self.doc.selectable_entities():
            if e.id not in self.selected:
                continue
            for i, g in enumerate(visible_grips(e)):
                sx, sy = self.view.to_screen(g)
                if abs(sx - pos.x()) <= GRIP_PX + 2 and abs(sy - pos.y()) <= GRIP_PX + 2:
                    return e.id, i
        return None

    def _moved_by_grip(self, to: Vec2) -> Entity | None:
        if self._grip is None:
            return None
        try:
            return move_grip(self.doc.find(self._grip[0]), self._grip[1], to)
        except (ValueError, KeyError):
            return None

    def _finish_grip(self, to: Vec2) -> None:
        if self._grip is None:
            return
        moved = self._moved_by_grip(to)
        if moved is None:
            self.message.emit(texts.MSG_GRIP_IMPOSSIBLE)
            return
        if moved != self.doc.find(self._grip[0]):
            self.doc.replace([moved.id], [moved])  # ein Undo-Schritt

    # --- Malen -------------------------------------------------------------------------
    def paintEvent(self, event: QPaintEvent) -> None:  # Qt-Methodenname
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        self._paint_bg(p)
        self._paint_grid(p)
        self._paint_background(p)
        self._paint_stock(p)
        self._paint_axes(p)
        self._paint_toolpaths(p)
        self._paint_entities(p)
        self._paint_tool_sides(p)
        self._paint_rel_zero(p)
        self._paint_overlay(p)
        self._paint_preview(p)
        self._paint_band(p)
        self._paint_snap(p)
        self.painted.emit()
        p.end()

    def _paint_bg(self, p: QPainter) -> None:
        if not self.gradient:
            p.fillRect(self.rect(), self.bg_color)
            return
        grad = QLinearGradient(0.0, 0.0, 0.0, float(self.height()))
        grad.setColorAt(0.0, self.bg_color.lighter(150) if self.bg_color.lightness() < 150
                        else self.bg_color)
        grad.setColorAt(1.0, self.bg_color if self.bg_color.lightness() < 150
                        else self.bg_color.darker(118))
        p.fillRect(self.rect(), grad)

    def _paint_grid(self, p: QPainter) -> None:
        step = grid_step(self.view.scale)
        lo, hi = self.view.visible_rect()
        major = step * 10.0
        for vertical in (True, False):
            a0, a1 = (lo.x, hi.x) if vertical else (lo.y, hi.y)
            i = math.floor(a0 / step)
            while i * step <= a1:
                v = i * step
                is_major = abs(v / major - round(v / major)) < 1e-6
                p.setPen(QPen(self._grid_major if is_major else self._grid, 1))
                if vertical:
                    sx, _ = self.view.to_screen(Vec2(v, 0.0))
                    p.drawLine(QPointF(sx, 0.0), QPointF(sx, self.view.height))
                else:
                    _, sy = self.view.to_screen(Vec2(0.0, v))
                    p.drawLine(QPointF(0.0, sy), QPointF(self.view.width, sy))
                i += 1

    def _paint_axes(self, p: QPainter) -> None:
        ox, oy = self.view.to_screen(Vec2(0.0, 0.0))
        p.setPen(QPen(COLOR_AXIS_X, 1.5))
        p.drawLine(QPointF(0.0, oy), QPointF(self.view.width, oy))
        p.setPen(QPen(COLOR_AXIS_Y, 1.5))
        p.drawLine(QPointF(ox, 0.0), QPointF(ox, self.view.height))

    def _path(self, e: Entity) -> QPainterPath:
        """Element als Qt-Pfad in Bildschirmkoordinaten."""
        path = QPainterPath()
        if isinstance(e, Circle):
            cx, cy = self.view.to_screen(e.center)
            r = e.radius * self.view.scale
            path.addEllipse(QPointF(cx, cy), r, r)
            return path
        first = True
        for seg in segments_of(e):
            sx, sy = self.view.to_screen(seg.start)
            if first:
                path.moveTo(sx, sy)
                first = False
            if seg.is_arc:
                c = seg.center
                r = seg.radius * self.view.scale
                cx, cy = self.view.to_screen(c)
                start_deg = math.degrees(math.atan2(seg.start.y - c.y, seg.start.x - c.x))
                # Y-Achse ist gespiegelt, Qt zählt Winkel aber auf dem Bildschirm
                # gegen den Uhrzeigersinn: Welt-Winkel passen also direkt.
                path.arcTo(QRectF(cx - r, cy - r, 2 * r, 2 * r), start_deg,
                           math.degrees(seg.sweep_rad))
            else:
                ex, ey = self.view.to_screen(seg.end)
                path.lineTo(ex, ey)
        return path

    def _paint_entities(self, p: QPainter) -> None:
        construction = {layer.id for layer in self.doc.layers if layer.construction}
        normal_pen = QPen(self._entity, 1.4)
        cons_pen = QPen(COLOR_CONSTRUCTION, 1.2, Qt.PenStyle.DashLine)
        sel_pen = QPen(COLOR_SELECTED, 2.2)
        hover_pen = QPen(COLOR_HOVER, 2.6)
        hidden = self._grip[0] if self._grip and self._grip_preview else None
        grip_list: list[Vec2] = []
        for e in self.doc.visible_entities():
            if e.id == hidden:
                continue
            if e.id in self.selected:
                p.setPen(hover_pen if e.id in self.hover_ids else sel_pen)
                grip_list.extend(visible_grips(e))
            elif e.id in self.hover_ids:
                p.setPen(hover_pen)
            else:
                p.setPen(cons_pen if e.layer in construction else normal_pen)
            p.drawPath(self._path(e))
        if self._grip_preview is not None:
            p.setPen(QPen(COLOR_PREVIEW, 1.6, Qt.PenStyle.DashLine))
            p.drawPath(self._path(self._grip_preview))
        p.setPen(QPen(QColor("white"), 1))
        p.setBrush(COLOR_GRIP)
        for g in grip_list:
            sx, sy = self.view.to_screen(g)
            p.drawRect(QRectF(sx - GRIP_PX, sy - GRIP_PX, 2 * GRIP_PX, 2 * GRIP_PX))
        p.setBrush(Qt.BrushStyle.NoBrush)

    def _paint_tool_sides(self, p: QPainter) -> None:
        """Pfeil für festgelegte Frässeite: liegt auf der Fräserseite, zeigt die Richtung."""
        state = self.doc.state.tool_sides
        if not state:
            return
        sides = {k: (a, b) for k, a, b in state}
        p.setPen(QPen(COLOR_TOOL_SIDE, 2.0))
        p.setBrush(COLOR_TOOL_SIDE)
        for e in self.doc.visible_entities():
            if e.id not in sides:
                continue
            marker = tool_side_marker(e, *sides[e.id])
            if marker is None:
                continue
            mid, travel, normal = marker
            sx, sy = self.view.to_screen(mid)
            # Bildschirm: Y nach unten
            t = QPointF(travel.x, -travel.y)
            n = QPointF(normal.x, -normal.y)
            base = QPointF(sx, sy) + n * 12
            tip = base + t * 11
            tail = base - t * 11
            p.drawLine(tail, tip)
            left = tip - t * 7 + QPointF(-t.y(), t.x()) * 4
            right = tip - t * 7 - QPointF(-t.y(), t.x()) * 4
            p.drawPolygon(QPolygonF([tip, left, right]))
        p.setBrush(Qt.BrushStyle.NoBrush)

    def _paint_preview(self, p: QPainter) -> None:
        if self.tool is None or self.cursor_world is None:
            return
        p.setPen(QPen(COLOR_PREVIEW, 1.4, Qt.PenStyle.DashLine))
        for e in self.tool.preview(self.cursor_world):
            p.drawPath(self._path(e))
        label = self.tool.preview_label(self.cursor_world)
        if label is not None:
            sx, sy = self.view.to_screen(label[0])
            p.setPen(QPen(COLOR_PREVIEW))
            font = p.font()
            font.setBold(True)
            p.setFont(font)
            p.drawText(QPointF(sx + 14, sy + 24), label[1])

    def _paint_band(self, p: QPainter) -> None:
        if self._press_at is None or self._band_to is None:
            return
        crossing = self._band_to.x() < self._press_at.x()
        rect = QRectF(self._press_at, self._band_to).normalized()
        p.setBrush(COLOR_CROSSING if crossing else COLOR_WINDOW)
        style = Qt.PenStyle.DashLine if crossing else Qt.PenStyle.SolidLine
        p.setPen(QPen(COLOR_PREVIEW, 1, style))
        p.drawRect(rect)
        p.setBrush(Qt.BrushStyle.NoBrush)


    def _paint_background(self, p: QPainter) -> None:
        """Hintergrundbild halbdurchsichtig an seiner Lage zeichnen."""
        if self.background is None:
            return
        image, bg = self.background
        if not bg.visible or image.isNull():
            return
        h = image.height()
        o = self.view.to_screen(pixel_to_world(bg, h, 0.0, 0.0))
        ex = self.view.to_screen(pixel_to_world(bg, h, 1.0, 0.0))
        ey = self.view.to_screen(pixel_to_world(bg, h, 0.0, 1.0))
        # Bildpixel (u, v) → Bildschirm: x' = m11·u + m21·v + dx, y' = m12·u + m22·v + dy
        t = QTransform(ex[0] - o[0], ex[1] - o[1], ey[0] - o[0], ey[1] - o[1], o[0], o[1])
        p.save()
        p.setOpacity(0.55)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.setTransform(t)
        p.drawImage(0, 0, image)
        p.restore()

    def set_stock_rect(self, rect: tuple[Vec2, Vec2] | None) -> None:
        """Rohteil-Rahmen setzen; „Zoom Alles“ zeigt bei leerer Zeichnung das Rohteil."""
        self.stock_rect = rect
        if rect is not None:
            self.home_rect = rect
        self.update()

    def _paint_stock(self, p: QPainter) -> None:
        """Rohteil als gestrichelter Rahmen mit leichter Füllung."""
        if self.stock_rect is None:
            return
        lo, hi = self.stock_rect
        x0, y0 = self.view.to_screen(Vec2(lo.x, hi.y))
        x1, y1 = self.view.to_screen(Vec2(hi.x, lo.y))
        rect = QRectF(QPointF(x0, y0), QPointF(x1, y1))
        fill = QColor(self.stock_color)
        fill.setAlpha(22)
        p.fillRect(rect, fill)
        pen = QPen(self.stock_color, 1.5, Qt.PenStyle.DashLine)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRect(rect)

    def _toolpath_paths(self, tp: Toolpath) -> tuple[QPainterPath, QPainterPath]:
        """Vorschub- und Eilgangwege einer Fräsbahn in Bildschirmkoordinaten (Draufsicht)."""
        feed, rapid = QPainterPath(), QPainterPath()
        pos: Vec2 | None = None
        for m in tp.motions():
            end = Vec2(m.x, m.y)
            if pos is None:
                pos = end
                continue
            target = rapid if isinstance(m, Rapid) else feed
            if pos.distance_to(end) < 1e-9 and not isinstance(m, ArcXY):
                continue
            sx, sy = self.view.to_screen(pos)
            target.moveTo(sx, sy)
            if isinstance(m, ArcXY):
                c = Vec2(pos.x + m.i, pos.y + m.j)
                r = c.distance_to(pos)
                a0 = math.atan2(pos.y - c.y, pos.x - c.x)
                a1 = math.atan2(end.y - c.y, end.x - c.x)
                sweep = a1 - a0
                if m.cw and sweep >= -1e-12:
                    sweep -= 2 * math.pi
                elif not m.cw and sweep <= 1e-12:
                    sweep += 2 * math.pi
                cx, cy = self.view.to_screen(c)
                rs = r * self.view.scale
                target.arcTo(QRectF(cx - rs, cy - rs, 2 * rs, 2 * rs), math.degrees(a0),
                             math.degrees(sweep))
            else:
                ex, ey = self.view.to_screen(end)
                target.lineTo(ex, ey)
            pos = end
        return feed, rapid

    def _paint_toolpaths(self, p: QPainter) -> None:
        for tp in self.toolpaths:
            active = tp.op_id == self.active_op
            feed, rapid = self._toolpath_paths(tp)
            p.setPen(QPen(COLOR_RAPID, 1.0, Qt.PenStyle.DashLine))
            p.drawPath(rapid)
            p.setPen(QPen(COLOR_FEED_ACTIVE if active else COLOR_FEED, 1.6 if active else 1.1))
            p.drawPath(feed)

    def _paint_overlay(self, p: QPainter) -> None:
        if not self.overlay:
            return
        p.setPen(QPen(COLOR_OVERLAY, 1.6))
        for e in self.overlay:
            p.drawPath(self._path(e))

    def _paint_rel_zero(self, p: QPainter) -> None:
        # Offen folgt der Bezug dem letzten Punkt des Befehls, gesperrt bleibt er stehen.
        ref = self.rel_zero
        if not self.rel_zero_locked and self.tool is not None and self.tool.last_point:
            ref = self.tool.last_point
        sx, sy = self.view.to_screen(ref)
        p.setPen(QPen(COLOR_REL_ZERO, 1.2))
        p.drawEllipse(QPointF(sx, sy), 5.0, 5.0)
        p.drawLine(QPointF(sx - 9, sy), QPointF(sx + 9, sy))
        p.drawLine(QPointF(sx, sy - 9), QPointF(sx, sy + 9))

    def _paint_snap(self, p: QPainter) -> None:
        """Fangsymbol und Name am Cursor."""
        r = self.snap_result
        if r is None or r.kind is None or self.cursor_world is None or not self._snapping():
            return
        sx, sy = self.view.to_screen(r.point)
        c = QPointF(sx, sy)
        m = MARK_PX
        p.setPen(QPen(COLOR_SNAP, 1.8))
        p.setBrush(Qt.BrushStyle.NoBrush)
        kind = r.kind
        if kind == SnapMode.END:
            p.drawRect(QRectF(sx - m, sy - m, 2 * m, 2 * m))
        elif kind == SnapMode.MIDDLE:
            path = QPainterPath(QPointF(sx, sy - m))
            path.lineTo(sx + m, sy + m)
            path.lineTo(sx - m, sy + m)
            path.closeSubpath()
            p.drawPath(path)
        elif kind == SnapMode.CENTER:
            p.drawEllipse(c, m, m)
            p.drawPoint(c)
        elif kind == SnapMode.INTERSECTION:
            p.drawLine(QPointF(sx - m, sy - m), QPointF(sx + m, sy + m))
            p.drawLine(QPointF(sx - m, sy + m), QPointF(sx + m, sy - m))
        elif kind == SnapMode.TANGENT:
            p.drawEllipse(c, m * 0.8, m * 0.8)
            p.drawLine(QPointF(sx - m, sy - m), QPointF(sx + m, sy - m))
        elif kind == SnapMode.PERPENDICULAR:
            p.drawLine(QPointF(sx - m, sy + m), QPointF(sx + m, sy + m))
            p.drawLine(QPointF(sx, sy + m), QPointF(sx, sy - m))
        elif kind == SnapMode.PARALLEL:
            p.drawLine(QPointF(sx - m, sy + m), QPointF(sx - m / 3, sy - m))
            p.drawLine(QPointF(sx + m / 3, sy + m), QPointF(sx + m, sy - m))
        elif kind == SnapMode.GRID:
            p.drawLine(QPointF(sx - m, sy), QPointF(sx + m, sy))
            p.drawLine(QPointF(sx, sy - m), QPointF(sx, sy + m))
        else:  # Auf Element, Abstand: Raute
            path = QPainterPath(QPointF(sx, sy - m))
            path.lineTo(sx + m, sy)
            path.lineTo(sx, sy + m)
            path.lineTo(sx - m, sy)
            path.closeSubpath()
            p.drawPath(path)
        name = snap_name(kind)
        if name:
            p.drawText(QPointF(sx + m + 6, sy - m - 4), name)


def snap_name(kind: SnapMode) -> str:
    """Anzeigename einer Fangart für das Schild am Cursor."""
    for key, mode in MODE_OF.items():
        if mode == kind:
            return texts.SNAP_NAMES[key]
    return ""


def tool_side_marker(e: Entity, side: str, direction: str) -> tuple[Vec2, Vec2, Vec2] | None:
    """(Mitte des längsten Stücks, Fahrtrichtung, Richtung zur Fräserseite) für den Pfeil."""
    segs = segments_of(e)
    if not segs:
        return None
    s = max(segs, key=lambda x: x.length())
    total = s.length()
    if total <= 1e-9:
        return None
    mid = s.point_at_length(total / 2)
    if s.is_arc:
        radial = (mid - s.center).normalized()
        tangent = radial.perp_left() if s.sweep_rad > 0 else -radial.perp_left()
    else:
        tangent = (s.end - s.start).normalized()
    left = tangent.perp_left()
    closed = segs[0].start.distance_to(segs[-1].end) < 1e-6
    if closed:
        pts = [x.start for x in segs]
        area = sum(a.cross(b) for a, b in zip(pts, pts[1:] + pts[:1], strict=True)) / 2
        ccw = area > 0
        if side in ("left", "right"):
            side = "inside" if (side == "left") == ccw else "outside"
        if side == "on":
            want_ccw = ccw if direction == "climb" else not ccw
        else:
            want_ccw = (side == "inside") == (direction == "climb")
        forward = want_ccw == ccw
        inside_dir = left if ccw else -left
        normal = {"inside": inside_dir, "outside": -inside_dir}.get(side, Vec2(0, 0))
    else:
        if side in ("left", "right"):
            forward = (side == "left") == (direction == "climb")
            normal = left if side == "left" else -left
        else:
            forward = direction == "climb"
            normal = Vec2(0, 0)
    return mid, tangent if forward else -tangent, normal


def _dist(a: QPointF, b: QPointF) -> float:
    return math.hypot(a.x() - b.x(), a.y() - b.y())


def visible_grips(e: Entity) -> list[Vec2]:
    """Griffe, die an einem ausgewählten Element gezeigt werden."""
    if isinstance(e, Polyline) and len(e.vertices) > MAX_POLY_GRIPS:
        return []
    return grips(e)
