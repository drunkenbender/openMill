"""M5.2: Vektorisieren (Foto → geschlossene Konturen in mm)."""

import time

import cv2
import numpy as np

from openmill.core.entities import Polyline
from openmill.core.polygon import area, linearize, signed_area
from openmill.image.vectorize import VectorizeParams, load_image, vectorize


def white(w: int, h: int) -> np.ndarray:
    return np.full((h, w), 255, np.uint8)


def bbox(poly: Polyline) -> tuple[float, float, float, float]:
    pts = linearize(poly)
    xs = [p.x for p in pts]
    ys = [p.y for p in pts]
    return min(xs), min(ys), max(xs), max(ys)


def test_circle_200px_at_half_mm_gives_radius_50() -> None:
    img = white(400, 400)
    cv2.circle(img, (200, 200), 100, 0, -1)
    result = vectorize(img, VectorizeParams(mm_per_px=0.5))
    assert len(result) == 1
    poly = result[0]
    assert poly.closed
    x0, y0, x1, y1 = bbox(poly)
    assert abs((x1 - x0) / 2 - 50) < 0.5
    assert abs((y1 - y0) / 2 - 50) < 0.5
    # Mitte: Pixel 200 → (200 + 0,5) · 0,5 mm, Y von unten gezählt
    assert abs((x0 + x1) / 2 - 100.25) < 0.5
    assert abs((y0 + y1) / 2 - 99.75) < 0.5
    radius = (area(poly) / np.pi) ** 0.5
    assert abs(radius - 50) < 0.5


def test_small_specks_are_removed() -> None:
    img = white(400, 400)
    cv2.rectangle(img, (50, 50), (250, 250), 0, -1)
    rng = np.random.default_rng(1)
    for x, y in rng.integers(270, 390, size=(40, 2)):
        img[y : y + 2, x : x + 2] = 0  # Staub: 2×2 Pixel = 0,16 mm²
    result = vectorize(img, VectorizeParams(mm_per_px=0.2, min_area_mm2=20))
    assert len(result) == 1


def test_invert_finds_light_part_on_dark_background() -> None:
    img = np.zeros((300, 300), np.uint8)
    cv2.rectangle(img, (100, 100), (199, 199), 255, -1)
    result = vectorize(img, VectorizeParams(mm_per_px=1.0, invert=True))
    assert len(result) == 1
    assert abs(area(result[0]) - 100 * 100) < 100 * 4  # ± halber Pixel Rand


def test_holes_are_clockwise_outer_ccw() -> None:
    img = white(400, 400)
    cv2.rectangle(img, (50, 50), (350, 350), 0, -1)
    cv2.circle(img, (200, 200), 60, 255, -1)  # Loch
    result = vectorize(img, VectorizeParams(mm_per_px=0.5))
    assert len(result) == 2
    areas = sorted((signed_area(p) for p in result), key=abs)
    assert areas[0] < 0  # Loch im Uhrzeigersinn
    assert areas[1] > 0  # Außenkontur gegen den Uhrzeigersinn


def test_color_and_alpha_images() -> None:
    img = np.full((200, 200, 4), 255, np.uint8)
    img[:, :, 3] = 0  # ganz durchsichtig = weiß
    cv2.rectangle(img, (50, 50), (149, 149), (0, 0, 0, 255), -1)
    assert len(vectorize(img, VectorizeParams(mm_per_px=1.0))) == 1
    bgr = np.full((200, 200, 3), 255, np.uint8)
    cv2.circle(bgr, (100, 100), 50, (40, 40, 200), -1)  # dunkelrot
    assert len(vectorize(bgr, VectorizeParams(mm_per_px=1.0))) == 1


def test_large_photo_under_5_seconds() -> None:
    rng = np.random.default_rng(7)
    img = (200 + rng.normal(0, 12, (2000, 3000))).clip(0, 255).astype(np.uint8)
    for i in range(12):
        x, y = 200 + (i % 4) * 650, 300 + (i // 4) * 550
        cv2.rectangle(img, (x, y), (x + 400, y + 120), 30, -1)
        cv2.circle(img, (x + 500, y + 300), 90, 30, -1)
    start = time.perf_counter()
    result = vectorize(img, VectorizeParams(mm_per_px=0.2))
    assert time.perf_counter() - start < 5.0
    assert len(result) == 24


def test_load_image_with_umlaut_path(tmp_path) -> None:  # type: ignore[no-untyped-def]
    img = white(50, 40)
    path = tmp_path / "Schublade_ä.png"
    ok, data = cv2.imencode(".png", img)
    assert ok
    data.tofile(str(path))
    assert load_image(str(path)).shape == (40, 50)
