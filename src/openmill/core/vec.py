"""Zweidimensionaler Vektor bzw. Punkt (Vec2) und Winkelhilfen."""

from __future__ import annotations

import math
from dataclasses import dataclass

from openmill.core.units import EPS, TOL_COORD


@dataclass(frozen=True, slots=True)
class Vec2:
    """Punkt oder Richtung in der Ebene, Koordinaten in mm.

    Unveränderlich: jede Rechnung liefert einen neuen Vektor.
    """

    x: float
    y: float

    # --- Rechenarten -------------------------------------------------------
    def __add__(self, other: Vec2) -> Vec2:
        return Vec2(self.x + other.x, self.y + other.y)

    def __sub__(self, other: Vec2) -> Vec2:
        return Vec2(self.x - other.x, self.y - other.y)

    def __mul__(self, factor: float) -> Vec2:
        return Vec2(self.x * factor, self.y * factor)

    __rmul__ = __mul__

    def __truediv__(self, divisor: float) -> Vec2:
        return Vec2(self.x / divisor, self.y / divisor)

    def __neg__(self) -> Vec2:
        return Vec2(-self.x, -self.y)

    # --- Eigenschaften -----------------------------------------------------
    def dot(self, other: Vec2) -> float:
        """Skalarprodukt."""
        return self.x * other.x + self.y * other.y

    def cross(self, other: Vec2) -> float:
        """Z-Komponente des Kreuzprodukts; > 0 heißt: ``other`` liegt links."""
        return self.x * other.y - self.y * other.x

    def length(self) -> float:
        """Betrag (Länge) des Vektors."""
        return math.hypot(self.x, self.y)

    def distance_to(self, other: Vec2) -> float:
        """Abstand zu einem anderen Punkt."""
        return math.hypot(self.x - other.x, self.y - other.y)

    def normalized(self) -> Vec2:
        """Einheitsvektor gleicher Richtung. Nullvektor löst ValueError aus."""
        n = self.length()
        if n < EPS:
            raise ValueError("Nullvektor hat keine Richtung.")
        return Vec2(self.x / n, self.y / n)

    def perp_left(self) -> Vec2:
        """Um 90° gegen den Uhrzeigersinn gedrehter Vektor."""
        return Vec2(-self.y, self.x)

    def angle_deg(self) -> float:
        """Richtungswinkel in Grad, gemessen von der +X-Achse, Bereich (-180, 180]."""
        return math.degrees(math.atan2(self.y, self.x))

    def rotated(self, deg: float, center: Vec2 | None = None) -> Vec2:
        """Um ``deg`` Grad (gegen Uhrzeigersinn) um ``center`` gedrehter Punkt."""
        c = center if center is not None else Vec2(0.0, 0.0)
        rad = math.radians(deg)
        cos_a, sin_a = math.cos(rad), math.sin(rad)
        dx, dy = self.x - c.x, self.y - c.y
        return Vec2(c.x + dx * cos_a - dy * sin_a, c.y + dx * sin_a + dy * cos_a)

    def almost_equal(self, other: Vec2, tol: float = TOL_COORD) -> bool:
        """Gleichheit mit Toleranz (Standard 0,001 mm)."""
        return self.distance_to(other) <= tol

    def as_list(self) -> list[float]:
        """Als Liste ``[x, y]`` (für JSON)."""
        return [self.x, self.y]

    @staticmethod
    def from_polar(length: float, angle_deg: float, origin: Vec2 | None = None) -> Vec2:
        """Punkt aus Länge und Winkel (Grad), optional ab ``origin``."""
        rad = math.radians(angle_deg)
        base = origin if origin is not None else Vec2(0.0, 0.0)
        return Vec2(base.x + length * math.cos(rad), base.y + length * math.sin(rad))


ORIGIN = Vec2(0.0, 0.0)
"""Nullpunkt (0, 0)."""
