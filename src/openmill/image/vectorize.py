"""Bild vektorisieren (M5.2): Foto oder Scan → geschlossene Konturen in mm.

Ablauf (alles mit OpenCV, schnell genug für Fotos mit 3000×2000 Pixeln):

1. Graustufen; transparente Bereiche gelten als weiß. Auf Wunsch wird
   ungleichmäßiges Licht ausgeglichen (``even_light``, z. B. Leuchttisch, der
   zum Rand hin dunkler wird).
2. Glätten (Gaußfilter, ``smooth`` = Stärke in Pixeln) gegen Rauschen.
3. Schwellwert: dunkler als ``threshold`` = Material (``invert`` dreht das um).
   Oder nach Farbe (``colors``): Material ist, was einer der angeklickten
   Farben ähnlich ist (Abstand im Lab-Farbraum bis ``color_tol``), wie die
   Farbwahl in Aspire.
   Danach Rauschfilter (``noise_px``: kleine Krümel und Löcher schließen) und
   auf Wunsch alles weg, was den Bildrand berührt (``drop_border``: Tischkante,
   Schatten am Rand).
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
    mode: str = "brightness"
    """``brightness`` (Schwellwert) oder ``color`` (angeklickte Farben)."""
    colors: tuple[tuple[int, int, int], ...] = ()
    """Farben des Materials (B, G, R wie in OpenCV) für ``mode="color"``."""
    color_tol: float = 25.0
    """Wie stark eine Farbe abweichen darf (Abstand im Lab-Farbraum, 5–100)."""
    even_light: bool = False
    """Ungleichmäßige Beleuchtung ausgleichen (nur Schwellwert)."""
    noise_px: int = 0
    """Rauschfilter: Krümel und Löcher bis zu dieser Größe (Pixel) entfernen."""
    drop_border: bool = False
    """Flächen weglassen, die den Bildrand berühren."""


MODES = ("brightness", "color")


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


def to_bgr(img: np.ndarray) -> np.ndarray:
    """Bild (Grau, BGR oder BGRA) → BGR uint8. Transparenz zählt als weiß."""
    if img.ndim == 2:
        return cv2.cvtColor(to_gray(img), cv2.COLOR_GRAY2BGR)
    if img.shape[2] == 4:
        alpha = img[:, :, 3:4].astype(np.float32) / 255.0
        bgr = img[:, :, :3].astype(np.float32) * alpha + 255.0 * (1.0 - alpha)
        return bgr.astype(np.uint8)
    return img[:, :, :3]


def even_out(gray: np.ndarray) -> np.ndarray:
    """Ungleichmäßiges Licht ausgleichen.

    Die Helligkeit des (hellen) Untergrunds wird als glatte Fläche geschätzt:
    eine Fläche 2. Grades durch die helleren Bildpunkte (das Werkzeug ist
    dunkler und fällt so heraus). Dann wird das Bild durch diese Fläche
    geteilt. Unabhängig davon, wie groß das Werkzeug im Bild ist.
    """
    h, w = gray.shape
    f = min(1.0, 120.0 / max(h, w))
    small = cv2.resize(gray, None, fx=f, fy=f, interpolation=cv2.INTER_AREA).astype(np.float64)
    sh, sw = small.shape
    yy, xx = np.mgrid[0:sh, 0:sw]
    x = (xx.ravel() + 0.5) / sw - 0.5
    y = (yy.ravel() + 0.5) / sh - 0.5
    v = small.ravel()
    basis = np.column_stack([np.ones_like(x), x, y, x * x, x * y, y * y])
    use = v >= np.percentile(v, 40)
    coef = np.zeros(6)
    for _ in range(3):  # Ausreißer (Werkzeug, Schatten) schrittweise weglassen
        coef, *_ = np.linalg.lstsq(basis[use], v[use], rcond=None)
        fit = basis @ coef
        use = v >= fit - 0.1 * max(float(np.median(fit)), 1.0)
    X = ((np.arange(w) + 0.5) / w - 0.5)[None, :].astype(np.float32)
    Y = ((np.arange(h) + 0.5) / h - 0.5)[:, None].astype(np.float32)
    c = coef.astype(np.float32)
    bright = (c[0] + c[1] * X + c[3] * X * X) + (c[2] * Y + c[5] * Y * Y) + c[4] * X * Y
    out: np.ndarray = gray.astype(np.float32) / np.maximum(bright, 1.0) * 255.0
    result: np.ndarray = np.clip(out, 0, 255).astype(np.uint8)
    return result


def color_mask(img: np.ndarray, colors: tuple[tuple[int, int, int], ...],
               tol: float, smooth: float = 0.0) -> np.ndarray:
    """255, wo das Bild einer der Farben (BGR) ähnlich ist (Abstand im Lab-Farbraum)."""
    bgr = to_bgr(img)
    if smooth > 0:
        bgr = cv2.GaussianBlur(bgr, (0, 0), sigmaX=smooth)
    lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB).astype(np.float32)
    mask = np.zeros(lab.shape[:2], dtype=bool)
    for c in colors:
        px = np.array([[list(c)]], dtype=np.uint8)
        ref = cv2.cvtColor(px, cv2.COLOR_BGR2LAB).astype(np.float32)[0, 0]
        dist = np.sqrt(np.sum((lab - ref) ** 2, axis=2))
        mask |= dist <= tol
    return mask.astype(np.uint8) * 255


def clean_mask(mask: np.ndarray, noise_px: int, drop_border: bool) -> np.ndarray:
    """Rauschfilter (Öffnen und Schließen) und Flächen am Bildrand entfernen."""
    if noise_px > 0:
        k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * noise_px + 1, 2 * noise_px + 1))
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, k)
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, k)
    if drop_border:
        count, labels = cv2.connectedComponents(mask, connectivity=8)
        if count > 1:
            edge = np.unique(np.concatenate(
                [labels[0, :], labels[-1, :], labels[:, 0], labels[:, -1]]))
            touching = np.isin(labels, edge[edge != 0])
            mask = mask.copy()
            mask[touching] = 0
    return mask


def material_mask(img: np.ndarray, p: VectorizeParams) -> np.ndarray:
    """Schwarz-Weiß-Maske: 255 = Material. Gut für die Live-Vorschau."""
    if p.mode == "color":
        mask = color_mask(img, p.colors, p.color_tol, p.smooth)
    else:
        gray = to_gray(img)
        if p.even_light:
            gray = even_out(gray)
        if p.smooth > 0:
            gray = cv2.GaussianBlur(gray, (0, 0), sigmaX=p.smooth)
        mode = cv2.THRESH_BINARY if p.invert else cv2.THRESH_BINARY_INV
        _, mask = cv2.threshold(gray, p.threshold, 255, mode)
    return clean_mask(mask, p.noise_px, p.drop_border)


def pixel_color(img: np.ndarray, u: float, v: float,
                radius: int = 2) -> tuple[int, int, int] | None:
    """Mittlere Farbe (B, G, R) um einen Bildpunkt; None außerhalb des Bildes."""
    h, w = img.shape[:2]
    col, row = int(u), int(v)
    if not (0 <= row < h and 0 <= col < w):
        return None
    patch = to_bgr(img)[max(0, row - radius):row + radius + 1,
                        max(0, col - radius):col + radius + 1]
    mean = patch.reshape(-1, 3).mean(axis=0)
    return (int(mean[0] + 0.5), int(mean[1] + 0.5), int(mean[2] + 0.5))


def tint(img: np.ndarray, mask: np.ndarray, rgb: tuple[int, int, int] = (220, 60, 60),
         alpha: float = 0.6) -> np.ndarray:
    """Bild mit rot eingefärbtem Material (Vorschau wie in Aspire), Ergebnis BGR."""
    bgr = to_bgr(img).astype(np.float32)
    color = np.array([rgb[2], rgb[1], rgb[0]], dtype=np.float32)
    sel = mask > 0
    bgr[sel] = bgr[sel] * (1 - alpha) + color * alpha
    return bgr.astype(np.uint8)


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
