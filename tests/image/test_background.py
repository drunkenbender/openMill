"""M5.1: Lage des Hintergrundbildes und Maßstab über zwei Punkte."""

import pytest

from openmill.core.entities import Line
from openmill.core.vec import Vec2
from openmill.image.background import (
    default_background,
    pixel_to_world,
    place,
    scale_from_points,
)
from openmill.io.project_file import BackgroundImage


def test_scale_from_two_points() -> None:
    # Bild mit Maßstab 1: zwei Punkte 500 px auseinander, echt 100 mm → 0,2 mm/px
    bg = BackgroundImage("foto.png", scale=1.0)
    new = scale_from_points(bg, Vec2(10, 10), Vec2(310, 410), 100.0)
    assert new.scale == pytest.approx(0.2)
    assert new.offset == bg.offset


def test_scale_from_points_rejects_bad_input() -> None:
    bg = BackgroundImage("foto.png")
    with pytest.raises(ValueError):
        scale_from_points(bg, Vec2(1, 1), Vec2(1, 1), 10)
    with pytest.raises(ValueError):
        scale_from_points(bg, Vec2(0, 0), Vec2(1, 1), 0)


def test_default_background_top_left_at_origin() -> None:
    bg = default_background("foto.png", height_px=1000, scale=0.2)
    assert pixel_to_world(bg, 1000, 0, 0) == Vec2(0, 0)
    assert pixel_to_world(bg, 1000, 0, 1000) == Vec2(0, -200)


def test_rotation_about_bottom_left_corner() -> None:
    bg = BackgroundImage("foto.png", scale=1.0, offset=(10.0, 20.0), rotation=90.0)
    p = pixel_to_world(bg, 100, 50, 100)  # unten, 50 px nach rechts
    assert p.x == pytest.approx(10.0)
    assert p.y == pytest.approx(70.0)
    moved = place([Line("a", "L1", Vec2(0, 0), Vec2(50, 0))], bg)
    line = moved[0]
    assert isinstance(line, Line)
    assert line.p1.x == pytest.approx(10.0) and line.p1.y == pytest.approx(20.0)
    assert line.p2.x == pytest.approx(10.0) and line.p2.y == pytest.approx(70.0)
