"""Rohteil (Stock).

Bisher nur das Datenmodell, wie es in der Projektdatei steht. Dialog und
Darstellung kommen mit M6.2.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Stock:
    """Quaderförmiges Rohteil.

    ``size`` = (Länge X, Breite Y, Dicke Z) in mm. ``origin`` sagt, wo der
    Werkstücknullpunkt auf der Oberseite liegt, z. B. ``top_left``.
    """

    type: str = "box"
    size: tuple[float, float, float] = (420.0, 300.0, 35.0)
    origin: str = "top_left"
    material: str = "MDF"
