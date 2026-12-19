"""0.9.2: Vektorisieren wie in Aspire – Farbe anklicken, Licht ausgleichen, Rauschen, Rand."""

import cv2
import numpy as np

from openmill.core.entities import bbox
from openmill.image.background import default_background, pixel_to_world, world_to_pixel
from openmill.image.vectorize import (
    VectorizeParams,
    color_mask,
    material_mask,
    pixel_color,
    tint,
    vectorize,
)


def light_table(h: int = 300, w: int = 400) -> np.ndarray:
    """Heller Leuchttisch, zum Rand hin dunkel, mit dunklem Werkzeug (Rechteck) in der Mitte."""
    yy, xx = np.mgrid[0:h, 0:w]
    r = np.hypot((xx - w / 2) / (w / 2), (yy - h / 2) / (h / 2))
    bg = np.clip(250 - 100 * r**2, 0, 255)
    img = np.dstack([bg, bg, bg]).astype(np.uint8)
    cv2.rectangle(img, (150, 120), (250, 180), (60, 60, 60), -1)
    return img


def test_even_light_finds_only_the_tool() -> None:
    img = light_table()
    plain = vectorize(img, VectorizeParams(threshold=128, mm_per_px=1.0))
    even = vectorize(img, VectorizeParams(threshold=128, mm_per_px=1.0, even_light=True))
    assert len(even) == 1
    # ohne Ausgleich wird der dunkle Rand mit erkannt (größere oder mehr Flächen)
    assert len(plain) != 1 or bbox(plain[0]) != bbox(even[0])


def test_drop_border_removes_dark_corners() -> None:
    img = light_table()
    p = VectorizeParams(threshold=128, mm_per_px=1.0, drop_border=True)
    result = vectorize(img, p)
    assert len(result) == 1
    lo, hi = bbox(result[0])
    assert 95 < hi.x - lo.x < 105


def test_color_mode_picks_blue_tool_on_beige() -> None:
    img = np.full((200, 300, 3), (150, 196, 222), dtype=np.uint8)  # beige (BGR)
    cv2.circle(img, (150, 100), 40, (150, 92, 64), -1)  # blau
    color = pixel_color(img, 150, 100)
    assert color == (150, 92, 64)
    p = VectorizeParams(mode="color", colors=(color,), color_tol=20, mm_per_px=0.5)
    result = vectorize(img, p)
    assert len(result) == 1
    lo, hi = bbox(result[0])
    assert abs((hi.x - lo.x) - 40) < 1.5  # Durchmesser 80 px = 40 mm
    assert color_mask(img, (color,), 20).sum() > 0


def test_noise_filter_removes_specks() -> None:
    img = np.full((200, 200), 255, dtype=np.uint8)
    cv2.rectangle(img, (50, 50), (150, 150), 0, -1)
    rng = np.random.default_rng(1)
    for _ in range(60):
        x, y = rng.integers(0, 200, 2)
        img[y, x] = 0
    noisy = material_mask(img, VectorizeParams(smooth=0, noise_px=0))
    clean = material_mask(img, VectorizeParams(smooth=0, noise_px=2))
    assert cv2.connectedComponents(clean)[0] == 2  # Hintergrund + Quadrat
    assert cv2.connectedComponents(noisy)[0] > 2


def test_tint_colors_material_red() -> None:
    img = np.full((10, 10, 3), 200, dtype=np.uint8)
    mask = np.zeros((10, 10), dtype=np.uint8)
    mask[2:5, 2:5] = 255
    out = tint(img, mask)
    assert out[3, 3, 2] > out[3, 3, 0]  # rot > blau
    assert tuple(out[8, 8]) == (200, 200, 200)


def test_world_to_pixel_roundtrip() -> None:
    bg = default_background("x.png", 300, 0.25)
    w = pixel_to_world(bg, 300, 120.0, 40.0)
    u, v = world_to_pixel(bg, 300, w)
    assert abs(u - 120) < 1e-9 and abs(v - 40) < 1e-9
