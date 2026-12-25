"""Kreismenü (Erik, Videos 5 und 6, 25.12.2026): Strg + rechte Maustaste.

Innen ein Ring mit allen Reitern des Menübands. Fährt die Maus auf einen
Reiter, legen sich seine Befehle als weitere Ringe aus Segmenten darum –
mit Symbol und Kurzname, beginnend an der Stelle des Reiters. Weil die Befehle
rundherum liegen, wechselt der Reiter nicht, wenn man nach außen fährt
(Erik, Video 6: „damit ich die Kommandos jederzeit frei finden kann“).
Ein Klick führt den Befehl aus und schließt das Menü; Esc oder ein Klick
daneben schließt es ohne Befehl.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from PySide6.QtCore import QPoint, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (
    QAction,
    QColor,
    QFont,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPaintEvent,
    QPen,
)
from PySide6.QtWidgets import QToolTip, QWidget

from openmill.ui.ribbon import Ribbon

HOLE = 28
"""Radius des leeren Kreises in der Mitte."""
TAB_RING = 96
"""Außenradius des Reiter-Rings."""
GAP = 4
RING_DEPTH = 62
"""Tiefe eines Befehlsrings."""
SEGMENT_ARC = 66.0
"""Mindestbreite eines Befehlssegments (Bogenlänge in der Ringmitte, Pixel)."""
ICON = 22
MARGIN = 6

Section = tuple[str, list[QAction]]


@dataclass(slots=True)
class PieItem:
    """Ein Befehl im äußeren Bereich: Ring (0 = innerster Befehlsring), Winkel in Grad."""

    action: QAction
    ring: int
    start: float
    """Anfangswinkel (Grad, gegen den Uhrzeigersinn ab 3 Uhr)."""
    span: float
    group: int


def ring_radii(ring: int) -> tuple[float, float]:
    inner = TAB_RING + GAP + ring * (RING_DEPTH + GAP)
    return inner, inner + RING_DEPTH


def ring_capacity(ring: int) -> int:
    r_in, r_out = ring_radii(ring)
    return max(4, int(2 * math.pi * (r_in + r_out) / 2 // SEGMENT_ARC))


def rings_needed(count: int) -> int:
    rings, left = 0, count
    while left > 0:
        left -= ring_capacity(rings)
        rings += 1
    return rings


def short_text(action: QAction) -> str:
    text = (action.iconText() or action.text()).replace("&", "").replace("\n", " ")
    return text.split(" (")[0]


class PieMenu(QWidget):
    """Kreismenü mit allen Reitern und den Befehlen des gewählten Reiters drumherum."""

    hovered = Signal(int)
    """Reiter unter der Maus gewechselt (Nummer)."""

    def __init__(self, ribbon: Ribbon, extra: dict[str, list[Section]] | None = None,
                 parent: QWidget | None = None) -> None:
        super().__init__(parent, Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint)
        self.setObjectName("pie_menu")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setMouseTracking(True)
        self.ribbon = ribbon
        self.extra = extra or {}
        """Befehle für Reiter ohne eigene Gruppen (z. B. „Datei“)."""
        self.keys = [ribbon.key_at(i) for i in range(ribbon.count())
                     if ribbon.key_at(i) and ribbon.isTabVisible(i)]
        self.titles = [ribbon.tabText(ribbon.index_of(k)).replace("&", "") for k in self.keys]
        self.sections = {k: self._sections(k) for k in self.keys}
        most = max((sum(len(a) for _c, a in s) for s in self.sections.values()), default=0)
        self.rings = max(1, rings_needed(most))
        radius = ring_radii(self.rings - 1)[1] + MARGIN
        self.setFixedSize(QSize(int(2 * radius), int(2 * radius)))
        self.current = -1
        self.items: list[PieItem] = []
        self.hot = -1
        """Befehl unter der Maus (Index in :attr:`items`), -1 = keiner."""
        self.hovered.connect(self.show_page)

    # --- Inhalt ----------------------------------------------------------------------
    def _sections(self, key: str) -> list[Section]:
        groups = [(g.caption, g.actions_shown()) for g in self.ribbon.pages[key].groups]
        out = [(c, [a for a in acts if a.isVisible()]) for c, acts in
               (groups or self.extra.get(key, []))]
        return [(c, a) for c, a in out if a]

    def _center(self) -> QPointF:
        return QPointF(self.width() / 2, self.height() / 2)

    def tab_angle(self, index: int) -> float:
        """Mitte des Reiters (Grad gegen UZS ab 3 Uhr); Reiter 0 oben, dann im UZS."""
        return 90.0 - index * 360.0 / max(1, len(self.titles))

    def show_page(self, index: int) -> None:
        """Befehle des Reiters ``index`` rund um den Reiter-Ring anordnen."""
        if not 0 <= index < len(self.keys):
            return
        self.current = index
        self.hot = -1
        actions = [(a, g) for g, (_c, acts) in enumerate(self.sections[self.keys[index]])
                   for a in acts]
        self.items = []
        centre = self.tab_angle(index)
        pos = 0
        ring = 0
        while pos < len(actions) and ring < self.rings:
            cap = ring_capacity(ring)
            chunk = actions[pos:pos + cap]
            step = 360.0 / cap
            first = centre + step * (len(chunk) - 1) / 2  # zentriert am Reiter, im UZS weiter
            for k, (action, group) in enumerate(chunk):
                mid = first - k * step
                self.items.append(PieItem(action, ring, mid - step / 2, step, group))
            pos += len(chunk)
            ring += 1
        self.update()

    # --- Treffer ---------------------------------------------------------------------
    def _polar(self, pos: QPointF) -> tuple[float, float]:
        d = pos - self._center()
        return math.hypot(d.x(), d.y()), math.degrees(math.atan2(-d.y(), d.x()))

    def sector_at(self, pos: QPointF) -> int:
        """Reiter an der Stelle, -1 = Mitte oder außerhalb des Reiter-Rings."""
        r, ang = self._polar(pos)
        if r < HOLE or r > TAB_RING or not self.titles:
            return -1
        step = 360.0 / len(self.titles)
        k = ((90.0 - ang) + step / 2) % 360.0
        return int(k // step)

    def sector_center(self, index: int) -> QPointF:
        return self._point((HOLE + TAB_RING) / 2, self.tab_angle(index))

    def item_at(self, pos: QPointF) -> int:
        """Befehl an der Stelle (Index in :attr:`items`), -1 = keiner."""
        r, ang = self._polar(pos)
        for i, it in enumerate(self.items):
            r_in, r_out = ring_radii(it.ring)
            if r_in <= r <= r_out and (ang - it.start) % 360.0 <= it.span:
                return i
        return -1

    def item_center(self, index: int) -> QPointF:
        it = self.items[index]
        r_in, r_out = ring_radii(it.ring)
        return self._point((r_in + r_out) / 2, it.start + it.span / 2)

    def actions_shown(self) -> list[QAction]:
        return [it.action for it in self.items]

    def _point(self, r: float, deg: float) -> QPointF:
        c = self._center()
        a = math.radians(deg)
        return QPointF(c.x() + r * math.cos(a), c.y() - r * math.sin(a))

    # --- Maus ------------------------------------------------------------------------
    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # Qt-Methodenname
        pos = event.position()
        tab = self.sector_at(pos)
        if tab >= 0 and tab != self.current:
            self.hovered.emit(tab)
        hot = self.item_at(pos)
        if hot != self.hot:
            self.hot = hot
            self.update()
            if hot >= 0:
                action = self.items[hot].action
                QToolTip.showText(event.globalPosition().toPoint(),
                                  action.toolTip() or action.text(), self)
            else:
                QToolTip.hideText()

    def mousePressEvent(self, event: QMouseEvent) -> None:  # Qt-Methodenname
        pos = event.position()
        if not self.rect().contains(pos.toPoint()):
            self.close()
            return
        hit = self.item_at(pos)
        if hit >= 0:
            self.trigger(hit)
            return
        if self.sector_at(pos) < 0:
            self.close()

    def trigger(self, index: int) -> None:
        """Befehl ausführen und Menü schließen."""
        action = self.items[index].action
        self.close()
        if action.isEnabled():
            action.trigger()

    # --- Zeichnen --------------------------------------------------------------------
    def _ring_path(self, r_in: float, r_out: float, start: float, span: float) -> QPainterPath:
        c = self._center()
        outer = QRectF(c.x() - r_out, c.y() - r_out, 2 * r_out, 2 * r_out)
        inner = QRectF(c.x() - r_in, c.y() - r_in, 2 * r_in, 2 * r_in)
        path = QPainterPath()
        path.arcMoveTo(outer, start)
        path.arcTo(outer, start, span)
        path.arcTo(inner, start + span, -span)
        path.closeSubpath()
        return path

    def paintEvent(self, _event: QPaintEvent) -> None:  # Qt-Methodenname
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        pal = self.palette()
        edge = QPen(pal.mid().color(), 1.2)
        n = max(1, len(self.titles))
        step = 360.0 / n
        for i, title in enumerate(self.titles):
            path = self._ring_path(HOLE, TAB_RING, self.tab_angle(i) - step / 2, step)
            active = i == self.current
            p.setBrush(pal.highlight().color() if active else pal.button().color())
            p.setPen(edge)
            p.drawPath(path)
            p.setPen(pal.highlightedText().color() if active else pal.buttonText().color())
            mid = self.sector_center(i)
            p.drawText(QRectF(mid.x() - 45, mid.y() - 10, 90, 20),
                       Qt.AlignmentFlag.AlignCenter, title)
        small = QFont(self.font())
        small.setPointSizeF(max(6.5, small.pointSizeF() * 0.82))
        p.setFont(small)
        metrics = p.fontMetrics()
        tint = pal.alternateBase().color()
        for i, it in enumerate(self.items):
            r_in, r_out = ring_radii(it.ring)
            path = self._ring_path(r_in, r_out, it.start, it.span)
            if i == self.hot:
                fill = pal.highlight().color()
            else:
                fill = pal.base().color() if it.group % 2 == 0 else tint
            if not it.action.isEnabled():
                fill = QColor(fill)
                fill.setAlpha(150)
            p.setBrush(fill)
            p.setPen(edge)
            p.drawPath(path)
            mid = self.item_center(i)
            mode = (it.action.icon().Mode.Normal if it.action.isEnabled()
                    else it.action.icon().Mode.Disabled)
            pix = it.action.icon().pixmap(QSize(ICON, ICON), mode)
            p.drawPixmap(QPoint(int(mid.x() - ICON / 2), int(mid.y() - ICON + 2)), pix)
            width = 2 * math.pi * (r_in + r_out) / 2 * it.span / 360.0 - 4
            text = metrics.elidedText(short_text(it.action), Qt.TextElideMode.ElideRight,
                                      int(width))
            p.setPen(pal.highlightedText().color() if i == self.hot else pal.text().color())
            p.drawText(QRectF(mid.x() - width / 2, mid.y() + 3, width, metrics.height()),
                       Qt.AlignmentFlag.AlignCenter, text)
        p.end()

    def open_at(self, global_pos: QPoint) -> None:
        """Mit der Kreismitte am Mauszeiger öffnen (am Bildschirmrand eingerückt)."""
        if self.keys:
            self.show_page(0)
        top_left = global_pos - QPoint(self.width() // 2, self.height() // 2)
        screen = self.screen().availableGeometry() if self.screen() else None
        if screen is not None:
            top_left.setX(max(screen.left(), min(top_left.x(), screen.right() - self.width())))
            top_left.setY(max(screen.top(), min(top_left.y(), screen.bottom() - self.height())))
        self.move(top_left)
        self.show()
