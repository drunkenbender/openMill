"""M2.1: Umrechnung Bild ↔ Welt bei Zoom 1, 2 und 0,5."""

import pytest

from openmill.core.vec import Vec2
from openmill.ui.view_transform import ViewTransform, grid_step


@pytest.mark.parametrize("scale", [1.0, 2.0, 0.5])
def test_screen_world_roundtrip(scale: float) -> None:
    view = ViewTransform(width=800, height=600, scale=scale, center=Vec2(0, 0))
    # Fenstermitte = Weltmitte
    assert view.to_screen(Vec2(0, 0)) == (400, 300)
    # 100 mm nach rechts und oben = 100·scale Pixel nach rechts und *oben* (y kleiner)
    sx, sy = view.to_screen(Vec2(100, 100))
    assert sx == pytest.approx(400 + 100 * scale)
    assert sy == pytest.approx(300 - 100 * scale)
    back = view.to_world(sx, sy)
    assert back.almost_equal(Vec2(100, 100), 1e-9)


def test_zoom_keeps_point_under_cursor() -> None:
    view = ViewTransform(width=800, height=600, scale=1.0)
    before = view.to_world(600, 100)
    view.zoom_at(2.0, 600, 100)
    assert view.scale == 2.0
    assert view.to_world(600, 100).almost_equal(before, 1e-9)


def test_pan_moves_view_with_mouse() -> None:
    view = ViewTransform(width=800, height=600, scale=2.0)
    p = view.to_screen(Vec2(10, 10))
    view.pan_pixels(50, -20)
    q = view.to_screen(Vec2(10, 10))
    assert q[0] == pytest.approx(p[0] + 50) and q[1] == pytest.approx(p[1] - 20)


def test_fit_shows_rectangle() -> None:
    view = ViewTransform(width=800, height=600)
    view.fit(Vec2(0, -300), Vec2(420, 0))
    lo, hi = view.visible_rect()
    assert lo.x <= 0 and lo.y <= -300 and hi.x >= 420 and hi.y >= 0


def test_grid_step_1_2_5() -> None:
    assert grid_step(1.0) == pytest.approx(20)  # 12 px → 20 mm
    assert grid_step(10.0) == pytest.approx(2)
    assert grid_step(100.0) == pytest.approx(0.2)
