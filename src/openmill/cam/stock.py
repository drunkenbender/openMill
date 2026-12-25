"""Rohteil (Stock, M6.2).

Das Rohteil ist ein Quader. ``origin`` sagt, wo der Werkstücknullpunkt auf
der *Oberseite* liegt; Z = 0 ist immer die Oberseite, die Unterseite liegt bei
``-Dicke``. Die Zeichnung benutzt dieselben Koordinaten: Bei ``top_left``
reicht das Rohteil von X 0 bis Länge und von Y -Breite bis 0.
"""

from __future__ import annotations

from dataclasses import dataclass

from openmill.core.vec import Vec2

DEFAULT_STOCK_COLOR = "#d9a066"
"""Vorgabefarbe des Werkstücks."""

ORIGINS = ("top_left", "bottom_left", "top_right", "bottom_right", "center")
"""Mögliche Lagen des Nullpunkts (Draufsicht)."""


@dataclass(frozen=True, slots=True)
class Stock:
    """Quaderförmiges Rohteil.

    ``size`` = (Länge X, Breite Y, Dicke Z) in mm.
    """

    type: str = "box"
    size: tuple[float, float, float] = (420.0, 300.0, 35.0)
    origin: str = "bottom_left"
    material: str = "MDF"
    color: str = DEFAULT_STOCK_COLOR
    """Farbe des Werkstücks in Zeichnung und Ansichten (Erik, Video 6, 25.12.)."""

    @property
    def top_z(self) -> float:
        return 0.0

    @property
    def bottom_z(self) -> float:
        return -self.size[2]

    def problems(self) -> list[str]:
        """Unsinnige Eingaben als deutsche Meldungen."""
        if min(self.size) <= 0:
            return ["Länge, Breite und Dicke des Rohteils müssen größer als 0 sein."]
        if self.origin not in ORIGINS:
            return [f"Unbekannte Nullpunktlage „{self.origin}“."]
        return []


def stock_rect(stock: Stock) -> tuple[Vec2, Vec2]:
    """Linke untere und rechte obere Ecke des Rohteils in Zeichnungskoordinaten."""
    length, width = stock.size[0], stock.size[1]
    x0 = {"top_left": 0.0, "bottom_left": 0.0, "top_right": -length,
          "bottom_right": -length, "center": -length / 2}.get(stock.origin, 0.0)
    y0 = {"top_left": -width, "bottom_left": 0.0, "top_right": -width,
          "bottom_right": 0.0, "center": -width / 2}.get(stock.origin, -width)
    return Vec2(x0, y0), Vec2(x0 + length, y0 + width)
