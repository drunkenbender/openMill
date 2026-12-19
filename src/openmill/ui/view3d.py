"""Schnelle 3D-Ansicht des Rohteils nach dem Fräsen (aus dem Höhenbild der Simulation).

Zeigt das Rohteil schräg von oben mit allen Taschen, damit man die Tiefen auf
einen Blick sieht (wie die 3D-Ansicht in alphaCAM). Gezeichnet wird ohne
OpenGL mit QPainter: Das Höhenbild wird verkleinert, jedes Feld wird ein
schattiertes Viereck, von hinten nach vorne gemalt.

Linke Maustaste ziehen dreht, Mausrad zoomt, Doppelklick stellt zurück.
"""

from __future__ import annotations

import math

import numpy as np
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import (
    QBrush,
    QColor,
    QMouseEvent,
    QPainter,
    QPaintEvent,
    QPen,
    QPolygonF,
    QWheelEvent,
)
from PySide6.QtWidgets import QWidget

from openmill.sim.heightmap import Heightmap

GRID = 150
"""Höchstens so viele Felder je Seite beim Zeichnen (ruhend)."""
GRID_DRAG = 70
"""… und beim Drehen (damit es flüssig bleibt)."""
COLOR_TOP = np.array([222, 196, 150], dtype=float)
COLOR_CUT = np.array([192, 57, 43], dtype=float)
COLOR_BG = QColor("#2b2f3a")
LIGHT = np.array([-0.4, -0.6, 0.7])


def downsample(z: np.ndarray, size: int) -> np.ndarray:
    """Höhenbild auf höchstens ``size`` Felder je Seite verkleinern (tiefster Wert je Block)."""
    rows, cols = z.shape
    step = max(1, math.ceil(max(rows, cols) / size))
    r, c = rows // step * step, cols // step * step
    if r == 0 or c == 0:
        return z.copy()
    blocks = z[:r, :c].reshape(r // step, step, c // step, step)
    return blocks.min(axis=(1, 3))


class HeightmapView3D(QWidget):
    """3D-Ansicht eines :class:`Heightmap`."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("view3d")
        self.setMinimumSize(300, 240)
        self.hm: Heightmap | None = None
        self.azimuth = -30.0
        self.elevation = 50.0
        self.zoom = 1.0
        self._drag: QPointF | None = None
        self._brushes: dict[tuple[int, int, int], QBrush] = {}
        self.quads_drawn = 0
        """Anzahl gemalter Vierecke beim letzten Zeichnen (für Tests)."""

    def set_heightmap(self, hm: Heightmap | None) -> None:
        self.hm = hm
        self.update()

    def reset_view(self) -> None:
        self.azimuth, self.elevation, self.zoom = -30.0, 50.0, 1.0
        self.update()

    # --- Maus ------------------------------------------------------------------------
    def mousePressEvent(self, event: QMouseEvent) -> None:  # Qt-Methodenname
        self._drag = event.position()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # Qt-Methodenname
        if self._drag is None:
            return
        d = event.position() - self._drag
        self._drag = event.position()
        self.azimuth = (self.azimuth + d.x() * 0.5) % 360
        self.elevation = max(10.0, min(89.0, self.elevation + d.y() * 0.4))
        self.update()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # Qt-Methodenname
        self._drag = None
        self.update()

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:  # Qt-Methodenname
        self.reset_view()

    def wheelEvent(self, event: QWheelEvent) -> None:  # Qt-Methodenname
        factor = 1.15 if event.angleDelta().y() > 0 else 1 / 1.15
        self.zoom = max(0.2, min(20.0, self.zoom * factor))
        self.update()

    # --- Zeichnen --------------------------------------------------------------------
    def _brush(self, rgb: np.ndarray) -> QBrush:
        key = (int(rgb[0]) & ~3, int(rgb[1]) & ~3, int(rgb[2]) & ~3)
        brush = self._brushes.get(key)
        if brush is None:
            brush = QBrush(QColor(*key))
            self._brushes[key] = brush
        return brush

    def paintEvent(self, event: QPaintEvent) -> None:  # Qt-Methodenname
        p = QPainter(self)
        p.fillRect(self.rect(), COLOR_BG)
        self.quads_drawn = 0
        hm = self.hm
        if hm is None or hm.z.size == 0:
            p.end()
            return
        p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        z = downsample(hm.z, GRID_DRAG if self._drag is not None else GRID)
        rows, cols = z.shape
        cell_x = hm.cell * hm.z.shape[1] / cols
        cell_y = hm.cell * hm.z.shape[0] / rows
        xs = hm.x0 + np.arange(cols + 1) * cell_x
        ys = hm.y0 + np.arange(rows + 1) * cell_y
        # Eckhöhen: Mittel der angrenzenden Felder wäre weich; wir nehmen flache
        # Felder (oben = Feldhöhe) und senkrechte Wände zu tieferen Nachbarn.
        a, e = math.radians(self.azimuth), math.radians(self.elevation)
        ca, sa, ce, se = math.cos(a), math.sin(a), math.cos(e), math.sin(e)
        cx = (xs[0] + xs[-1]) / 2
        cy = (ys[0] + ys[-1]) / 2
        span = max(xs[-1] - xs[0], ys[-1] - ys[0], 1e-6)
        scale = 0.8 * min(self.width(), self.height()) / span * self.zoom
        ox, oy = self.width() / 2, self.height() / 2

        def project(x: np.ndarray, y: np.ndarray, zz: np.ndarray) -> tuple[np.ndarray, ...]:
            xr = (x - cx) * ca - (y - cy) * sa
            yr = (x - cx) * sa + (y - cy) * ca
            sx = ox + xr * scale
            sy = oy - (yr * se + zz * ce) * scale
            return sx, sy, yr

        depth_range = max(hm.top - hm.bottom, 1e-6)
        quads: list[tuple[float, list[QPointF], np.ndarray]] = []
        X0, Y0 = np.meshgrid(xs[:-1], ys[:-1])
        X1, Y1 = X0 + cell_x, Y0 + cell_y
        # Deckflächen
        sx00, sy00, _ = project(X0, Y0, z)
        _, _, dcen = project(X0 + cell_x / 2, Y0 + cell_y / 2, z)
        sx10, sy10, _ = project(X1, Y0, z)
        sx11, sy11, _ = project(X1, Y1, z)
        sx01, sy01, _ = project(X0, Y1, z)
        cut = np.clip((hm.top - z) / depth_range, 0.0, 1.0)
        shade_top = 0.55 + 0.45 * LIGHT[2]
        for r in range(rows):
            for c in range(cols):
                rgb = (COLOR_TOP * (1 - cut[r, c]) + COLOR_CUT * cut[r, c]) * shade_top
                pts = [QPointF(sx00[r, c], sy00[r, c]), QPointF(sx10[r, c], sy10[r, c]),
                       QPointF(sx11[r, c], sy11[r, c]), QPointF(sx01[r, c], sy01[r, c])]
                quads.append((float(dcen[r, c]), pts, rgb))
        # Wände: zwischen Nachbarn mit Höhenunterschied und am Rand bis zur Unterseite
        zpad = np.pad(z, 1, constant_values=hm.bottom)
        walls = (
            # (Nachbar-Zeile/Spalte, Kante als zwei Ecken, Normale in XY)
            (0, -1, (X0, Y0), (X0, Y1), (-1.0, 0.0)),
            (0, 1, (X1, Y0), (X1, Y1), (1.0, 0.0)),
            (-1, 0, (X0, Y0), (X1, Y0), (0.0, -1.0)),
            (1, 0, (X0, Y1), (X1, Y1), (0.0, 1.0)),
        )
        for dr, dc, (ax, ay), (bx, by), (nx, ny) in walls:
            # Wand nur zeichnen, wenn sie zur Kamera zeigt
            facing = (nx * sa + ny * ca)
            if facing >= 0:
                continue
            nb = zpad[1 + dr:1 + dr + rows, 1 + dc:1 + dc + cols]
            mask = nb < z - 1e-6
            if not mask.any():
                continue
            light = 0.35 + 0.5 * max(0.0, -(nx * LIGHT[0] + ny * LIGHT[1]))
            asx, asy, _ = project(ax, ay, z)
            bsx, bsy, _ = project(bx, by, z)
            alx, aly, _ = project(ax, ay, nb)
            blx, bly, _ = project(bx, by, nb)
            for r, c in zip(*np.nonzero(mask), strict=True):
                rgb = COLOR_TOP * light if nb[r, c] <= hm.bottom + 1e-6 else COLOR_CUT * light
                pts = [QPointF(asx[r, c], asy[r, c]), QPointF(bsx[r, c], bsy[r, c]),
                       QPointF(blx[r, c], bly[r, c]), QPointF(alx[r, c], aly[r, c])]
                # Wände einer Zelle vor ihrer Deckfläche malen
                quads.append((float(dcen[r, c]) + 1e-6, pts, rgb))
        quads.sort(key=lambda q: -q[0])
        p.setPen(Qt.PenStyle.NoPen)
        for _d, pts, rgb in quads:
            p.setBrush(self._brush(rgb))
            p.drawPolygon(QPolygonF(pts))
        self.quads_drawn = len(quads)
        p.setPen(QPen(QColor("#c8ccd6")))
        p.drawText(8, self.height() - 8, "Ziehen: drehen · Mausrad: zoomen · Doppelklick: zurück")
        p.end()
