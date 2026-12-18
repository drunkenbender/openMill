"""Bild vektorisieren (M5.2): Foto oder Scan → geschlossene Konturen in mm.

Ablauf (alles mit OpenCV, schnell genug für Fotos mit 3000×2000 Pixeln):

1. Graustufen; transparente Bereiche gelten als weiß.
2. Glätten (Gaußfilter, ``smooth`` = Stärke in Pixeln) gegen Rauschen.
3. Schwellwert: dunkler als ``threshold`` = Material (``invert`` dreht das um).
4. Umrisse suchen, Inseln/Löcher eingeschlossen (``cv2.RETR_CCOMP``).
5. Kleine Flecken unter ``min_area_mm2`` fallen weg (auch kleine Löcher).
6. Treppenstufen der Pixel glätten (gleitender Mittelwert entlang des Umrisses).
7. Umriss um einen halben Pixel nach außen setzen: OpenCV läuft durch die
   *Mitten* der Randpixel, die echte Kante liegt einen halben Pixel weiter.
8. In mm umrechnen (Y nach oben) und zu Linien und Bögen zusammenfassen
   (Abweichung ``simplify_tol``, mindestens ein drittel Pixel).

Die Vektorisierung von Potrace (``potracer``) war in der Spezifikation
vorgesehen. Sie ist in reinem Python für große Fotos zu langsam (Vorgabe:
unter 5 s) und steht unter GPL; dieser Weg kommt ohne sie aus.

Koordinaten des Ergebnisses: linke untere Bildecke = (0, 0), 1 Pixel =
``mm_per_px`` mm. Die Oberfläche verschiebt und dreht das Ergebnis danach so,
wie das Hintergrundbild liegt.
"""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np
import pyclipr

from openmill.core.entities import Polyline
from openmill.core.offset import SCALE
from openmill.core.polygon import ring_to_polyline
from openmill.core.vec import Vec2


@dataclass(frozen=True, slots=True)
class VectorizeParams:
    """Einstellungen der Vektorisierung."""

    threshold: int = 128
    """Grauwert 0–255: dunkler gilt als Material."""
    invert: bool = False
    """True: helle Bereiche sind Material (z. B. helles Werkzeug auf dunklem Tuch)."""
    min_area_mm2: float = 20
    """Kleinere Flecken und Löcher werden weggelassen."""
    smooth: float = 1.0
    """Glättung in Pixeln (0 = aus)."""
    mm_per_px: float = 0.2
    """Maßstab: so viele mm ist ein Pixel."""
    simplify_tol: float = 0.05
    """Erlaubte Abweichung beim Zusammenfassen zu Linien und Bögen (mm)."""


def to_gray(img: np.ndarray) -> np.ndarray:
    """Bild (Grau, BGR oder BGRA) → Graustufen uint8. Transparenz zählt als weiß."""
    if img.ndim == 2:
        gray = img
    elif img.shape[2] == 4:
        alpha = img[:, :, 3:4].astype(np.float32) / 255.0
        bgr = img[:, :, :3].astype(np.float32) * alpha + 255.0 * (1.0 - alpha)
        gray = cv2.cvtColor(bgr.astype(np.uint8), cv2.COLOR_BGR2GRAY)
    else:
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    if gray.dtype != np.uint8:
        gray = cv2.normalize(gray, None, 0, 255, cv2.NORM_MINMAX).astype(np.uint8)
    return gray


def material_mask(img: np.ndarray, p: VectorizeParams) -> np.ndarray:
    """Schwarz-Weiß-Maske: 255 = Material. Gut für die Live-Vorschau."""
    gray = to_gray(img)
    if p.smooth > 0:
        gray = cv2.GaussianBlur(gray, (0, 0), sigmaX=p.smooth)
    mode = cv2.THRESH_BINARY if p.invert else cv2.THRESH_BINARY_INV
    _, mask = cv2.threshold(gray, p.threshold, 255, mode)
    return mask


def _smooth_ring(pts: np.ndarray, window: int) -> np.ndarray:
    """Gleitender Mittelwert entlang eines geschlossenen Umrisses."""
    n = len(pts)
    if window < 2 or n < 2 * window:
        return pts.astype(np.float64)
    kernel = np.ones(window) / window
    out = np.empty((n, 2), dtype=np.float64)
    for k in range(2):
        padded = np.concatenate([pts[-window:, k], pts[:, k], pts[:window, k]]).astype(np.float64)
        out[:, k] = np.convolve(padded, kernel, mode="same")[window:-window]
    return out


def vectorize(img: np.ndarray, p: VectorizeParams) -> list[Polyline]:
    """Bild → geschlossene Konturen in mm (Außenkonturen GUZ, Löcher UZ)."""
    if p.mm_per_px <= 0:
        raise ValueError("Der Maßstab (mm pro Pixel) muss größer als 0 sein.")
    mask = material_mask(img, p)
    height = mask.shape[0]
    contours, hierarchy = cv2.findContours(mask, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)
    if hierarchy is None:
        return []
    min_px2 = p.min_area_mm2 / (p.mm_per_px * p.mm_per_px)
    # Fensterbreite des Mittelwerts: Glättung 1 → 7 Punkte (runde Kreise, Ecken
    # werden um etwa 2 Pixel verrundet); 0 → 3 Punkte (spitze Ecken, mehr Stufen)
    window = 2 * round(3 * p.smooth) + 1 if p.smooth > 0 else 3
    window = max(3, window)

    rings: list[np.ndarray] = []
    for contour, (_nxt, _prv, _child, parent) in zip(contours, hierarchy[0], strict=True):
        if abs(cv2.contourArea(contour)) < min_px2:
            continue
        pts = _smooth_ring(contour[:, 0, :], window)
        # Pixel → mm, Y nach oben (Bildzeile 0 ist oben)
        mm = np.column_stack(
            [(pts[:, 0] + 0.5) * p.mm_per_px, (height - 0.5 - pts[:, 1]) * p.mm_per_px]
        )
        # Umlaufsinn: Außenkontur GUZ (Fläche > 0), Loch UZ
        signed = 0.5 * float(np.sum(mm[:, 0] * np.roll(mm[:, 1], -1) - np.roll(mm[:, 0], -1)
                                    * mm[:, 1]))
        is_hole = parent != -1
        if (signed < 0) != is_hole:
            mm = mm[::-1]
        rings.append(mm)
    if not rings:
        return []

    # Halben Pixel nach außen: Außenkonturen wachsen, Löcher schrumpfen
    off = pyclipr.ClipperOffset()
    off.scaleFactor = SCALE
    off.arcTolerance = 0.25 * p.mm_per_px * SCALE
    off.addPaths(rings, pyclipr.JoinType.Round, pyclipr.EndType.Polygon)
    grown = off.execute(0.5 * p.mm_per_px)

    tol = max(p.simplify_tol, p.mm_per_px / 3.0)
    result: list[Polyline] = []
    for ring in grown:
        poly = ring_to_polyline([Vec2(float(x), float(y)) for x, y in ring], "L1", tol)
        if poly is not None:
            result.append(poly)
    return result


def load_image(path: str) -> np.ndarray:
    """Bilddatei lesen (auch mit Umlauten im Pfad unter Windows)."""
    data = np.fromfile(path, dtype=np.uint8)
    img = cv2.imdecode(data, cv2.IMREAD_UNCHANGED)
    if img is None:
        raise ValueError(f"Die Bilddatei lässt sich nicht lesen: {path}")
    if img.dtype != np.uint8:  # z. B. 16-Bit-TIFF vom Scanner
        img = cv2.convertScaleAbs(img, alpha=255.0 / max(1.0, float(img.max())))
    return img
