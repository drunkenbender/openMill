"""Hintergrundbild (M5.1): Lage in der Zeichnung und Maßstab über zwei Punkte.

Lage eines Bildes mit ``h`` Zeilen (:class:`~openmill.io.project_file.BackgroundImage`):

* ``scale``: mm pro Pixel,
* ``offset``: Weltpunkt der *linken unteren* Bildecke,
* ``rotation``: Drehung in Grad um diese Ecke (gegen den Uhrzeigersinn).

Ohne Qt, damit die Rechnung testbar bleibt.
"""

from __future__ import annotations

from dataclasses import replace

from openmill.core.edit import Affine2, transform
from openmill.core.entities import Entity
from openmill.core.units import EPS
from openmill.core.vec import Vec2
from openmill.io.project_file import BackgroundImage


def pixel_to_world(bg: BackgroundImage, height_px: int, u: float, v: float) -> Vec2:
    """Bildpunkt (Spalte u, Zeile v; Zeile 0 oben) → Weltpunkt in mm."""
    origin = Vec2(*bg.offset)
    local = Vec2(origin.x + u * bg.scale, origin.y + (height_px - v) * bg.scale)
    return local.rotated(bg.rotation, origin)


def world_to_pixel(bg: BackgroundImage, height_px: int, world: Vec2) -> tuple[float, float]:
    """Weltpunkt in mm → Bildpunkt (Spalte u, Zeile v; Zeile 0 oben). Umkehrung von oben."""
    origin = Vec2(*bg.offset)
    local = world.rotated(-bg.rotation, origin)
    return ((local.x - origin.x) / bg.scale, height_px - (local.y - origin.y) / bg.scale)


def place(entities: list[Entity], bg: BackgroundImage) -> list[Entity]:
    """Ergebnis der Vektorisierung (Ursprung linke untere Bildecke) an die Bildlage setzen."""
    origin = Vec2(*bg.offset)
    move = Affine2.translate(origin.x, origin.y)
    turn = Affine2.rotate(bg.rotation, origin)
    return [transform(transform(e, move), turn) for e in entities]


def scale_from_points(
    bg: BackgroundImage, p1: Vec2, p2: Vec2, distance: float
) -> BackgroundImage:
    """Neuer Maßstab: Die Punkte p1, p2 liegen in Wirklichkeit ``distance`` mm auseinander.

    Die linke untere Bildecke bleibt liegen.
    """
    measured = p1.distance_to(p2)
    if measured < EPS:
        raise ValueError("Die beiden Punkte sind gleich.")
    if distance <= EPS:
        raise ValueError("Der Abstand muss größer als 0 sein.")
    return replace(bg, scale=bg.scale * distance / measured)


def default_background(path: str, height_px: int, scale: float = 0.2) -> BackgroundImage:
    """Neues Hintergrundbild: linke obere Ecke im Nullpunkt (wie das Rohteil)."""
    return BackgroundImage(path=path, scale=scale, offset=(0.0, -height_px * scale))
