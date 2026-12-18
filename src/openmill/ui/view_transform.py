"""Umrechnung Welt (mm, Y nach oben) ↔ Bildschirm (Pixel, Y nach unten).

Bewusst ohne Qt, damit die Rechnung als einfacher Unit-Test prüfbar ist (M2.1).

Die Ansicht merkt sich, welcher Weltpunkt in der Mitte des Fensters liegt
(``center``) und wie viele Pixel ein Millimeter ist (``scale``, „Zoom“).
"""

from __future__ import annotations

from dataclasses import dataclass

from openmill.core.vec import Vec2

MIN_SCALE = 1e-4
"""Kleinster Zoom (Pixel pro mm)."""
MAX_SCALE = 1e4
"""Größter Zoom (Pixel pro mm)."""


@dataclass
class ViewTransform:
    """Ansicht der Zeichenfläche."""

    width: float = 800.0
    """Breite des Fensters in Pixel."""
    height: float = 600.0
    """Höhe des Fensters in Pixel."""
    scale: float = 1.0
    """Pixel pro Millimeter."""
    center: Vec2 = Vec2(0.0, 0.0)  # noqa: RUF009 – Vec2 ist unveränderlich
    """Weltpunkt in der Fenstermitte."""

    def to_screen(self, p: Vec2) -> tuple[float, float]:
        """Weltpunkt → Pixel (x nach rechts, y nach unten)."""
        sx = (p.x - self.center.x) * self.scale + self.width / 2.0
        sy = self.height / 2.0 - (p.y - self.center.y) * self.scale
        return sx, sy

    def to_world(self, sx: float, sy: float) -> Vec2:
        """Pixel → Weltpunkt."""
        x = (sx - self.width / 2.0) / self.scale + self.center.x
        y = (self.height / 2.0 - sy) / self.scale + self.center.y
        return Vec2(x, y)

    def px_to_mm(self, pixels: float) -> float:
        """Abstand in Pixel → Abstand in mm (z. B. Fangradius 10 px)."""
        return pixels / self.scale

    def zoom_at(self, factor: float, sx: float, sy: float) -> None:
        """Zoomt um ``factor``; der Weltpunkt unter (sx, sy) bleibt unter dem Mauszeiger."""
        anchor = self.to_world(sx, sy)
        self.scale = min(MAX_SCALE, max(MIN_SCALE, self.scale * factor))
        # Mitte so verschieben, dass anchor wieder bei (sx, sy) liegt
        moved = self.to_world(sx, sy)
        self.center = self.center + (anchor - moved)

    def pan_pixels(self, dx: float, dy: float) -> None:
        """Verschiebt die Ansicht um (dx, dy) Pixel (Bild folgt der Maus)."""
        self.center = Vec2(self.center.x - dx / self.scale, self.center.y + dy / self.scale)

    def fit(self, lo: Vec2, hi: Vec2, margin: float = 0.05) -> None:
        """Zoom Alles: Rechteck lo–hi passt mit Rand ``margin`` (Anteil) ins Fenster."""
        w = max(hi.x - lo.x, 1e-3)
        h = max(hi.y - lo.y, 1e-3)
        usable = 1.0 - 2.0 * margin
        sx = self.width * usable / w
        sy = self.height * usable / h
        self.scale = min(MAX_SCALE, max(MIN_SCALE, min(sx, sy)))
        self.center = (lo + hi) * 0.5

    def visible_rect(self) -> tuple[Vec2, Vec2]:
        """Sichtbarer Weltbereich als (links unten, rechts oben)."""
        return self.to_world(0.0, self.height), self.to_world(self.width, 0.0)


def grid_step(scale: float, min_px: float = 12.0) -> float:
    """Rasterweite in mm: kleinste Stufe 1-2-5·10^n mit Linienabstand ≥ ``min_px`` Pixel."""
    step = 0.001
    while step * scale < min_px:
        for f in (2.0, 2.5, 2.0):  # 1 → 2 → 5 → 10
            step *= f
            if step * scale >= min_px:
                break
    return step
