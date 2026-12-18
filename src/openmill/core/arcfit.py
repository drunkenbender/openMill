"""Punktfolgen durch Bögen und Strecken annähern (für SPLINE, ELLIPSE, Bilder).

Fräsmaschinen können nur Geraden (G01) und Kreisbögen (G02/G03). Kurven wie
Splines werden deshalb in eine Folge aus Bögen und Strecken umgewandelt, die
höchstens ``tol`` von den Punkten abweicht.

Verfahren (gierig): Ab dem aktuellen Punkt wird das längste Stück gesucht,
das noch passt – zuerst als Gerade, sonst als Bogen durch Anfangs-, Mittel-
und Endpunkt. Die Länge wird erst verdoppelt, dann per Intervallhalbierung
eingegrenzt. So bleiben es wenige, lange Bögen statt vieler kleiner Linien.
"""

from __future__ import annotations

import math

import numpy as np

from openmill.core.entities import Segment
from openmill.core.units import EPS
from openmill.core.vec import Vec2


def circumcenter(a: Vec2, b: Vec2, c: Vec2) -> Vec2 | None:
    """Mittelpunkt des Kreises durch drei Punkte; None, wenn sie auf einer Geraden liegen."""
    d = 2.0 * (a.x * (b.y - c.y) + b.x * (c.y - a.y) + c.x * (a.y - b.y))
    if abs(d) < EPS:
        return None
    a2, b2, c2 = a.dot(a), b.dot(b), c.dot(c)
    ux = (a2 * (b.y - c.y) + b2 * (c.y - a.y) + c2 * (a.y - b.y)) / d
    uy = (a2 * (c.x - b.x) + b2 * (a.x - c.x) + c2 * (b.x - a.x)) / d
    return Vec2(ux, uy)


def arc_through(a: Vec2, m: Vec2, b: Vec2) -> Segment | None:
    """Bogen von ``a`` über ``m`` nach ``b`` als Teilstück mit bulge.

    None, wenn die Punkte (fast) auf einer Geraden liegen oder der Bogen
    nahezu ein Vollkreis wäre.
    """
    c = circumcenter(a, m, b)
    if c is None:
        return None
    a0 = math.atan2(a.y - c.y, a.x - c.x)
    a1 = math.atan2(b.y - c.y, b.x - c.x)
    # Liegt m rechts der Sehne a->b, läuft der Bogen gegen den Uhrzeigersinn.
    ccw = (b - a).cross(m - a) < 0.0
    if ccw:
        sweep = (a1 - a0) % (2.0 * math.pi)
    else:
        sweep = -((a0 - a1) % (2.0 * math.pi))
    if abs(sweep) < EPS or abs(sweep) > 2.0 * math.pi - 1e-3:
        return None
    return Segment(a, b, math.tan(sweep / 4.0))


def _seg_dist(arr: np.ndarray, a: Vec2, b: Vec2) -> np.ndarray:
    """Abstände der Punkte (N×2) zur Strecke a–b."""
    ax, ay = a.x, a.y
    dx, dy = b.x - ax, b.y - ay
    den = dx * dx + dy * dy
    px, py = arr[:, 0] - ax, arr[:, 1] - ay
    t = np.clip((px * dx + py * dy) / den, 0.0, 1.0) if den > 0 else np.zeros(len(arr))
    result: np.ndarray = np.hypot(px - t * dx, py - t * dy)
    return result


def _arc_dist(arr: np.ndarray, arc: Segment) -> np.ndarray:
    """Abstände der Punkte zum Bogen: radial, wenn sie im Bogenbereich liegen, sonst zum Ende.

    Ein Punkt liegt im Bogenbereich, wenn er auf derselben Seite der Sehne liegt
    wie die Bogenmitte.
    """
    c, r = arc.center, arc.radius
    radial = np.abs(np.hypot(arr[:, 0] - c.x, arr[:, 1] - c.y) - r)
    a, b = arc.start, arc.end
    mid = arc.point_at_length(arc.length() / 2)
    chord = b - a
    side_mid = chord.cross(mid - a)
    side = chord.x * (arr[:, 1] - a.y) - chord.y * (arr[:, 0] - a.x)
    on_arc = side * side_mid >= 0
    ends = np.minimum(np.hypot(arr[:, 0] - a.x, arr[:, 1] - a.y),
                      np.hypot(arr[:, 0] - b.x, arr[:, 1] - b.y))
    result: np.ndarray = np.where(on_arc, radial, ends)
    return result


def _fit(points: list[Vec2], i: int, j: int, tol: float, arr: np.ndarray | None = None
         ) -> Segment | None:
    """Passt ein Stück von points[i] bis points[j]? Gerade bevorzugt, sonst Bogen."""
    if arr is None:
        arr = np.array([[p.x, p.y] for p in points], dtype=float)
    a, b = points[i], points[j]
    inner = arr[i + 1 : j]
    line = Segment(a, b, 0.0)
    if len(inner) == 0 or float(_seg_dist(inner, a, b).max()) <= tol:
        return line
    arc = arc_through(a, points[(i + j) // 2], b)
    if arc is not None and float(_arc_dist(inner, arc).max()) <= tol:
        # Auch die Mitten der Sehnen prüfen: Sonst könnte ein flacher Bogen eine
        # lange gerade Kante (ohne Zwischenpunkte) „überbrücken“. Eine echte
        # Bogen-Zerlegung hat dort höchstens den Sehnenfehler (≤ tol).
        mids = (arr[i:j] + arr[i + 1 : j + 1]) * 0.5
        if float(_arc_dist(mids, arc).max()) <= 2.0 * tol:
            return arc
    return None


def fit_arcs(points: list[Vec2], tol: float = 0.01) -> list[Segment]:
    """Nähert eine Punktfolge durch Strecken und Bögen an (Abweichung ≤ ``tol``)."""
    pts = [p for k, p in enumerate(points) if k == 0 or p.distance_to(points[k - 1]) > EPS]
    arr = np.array([[p.x, p.y] for p in pts], dtype=float)
    segs: list[Segment] = []
    i, n = 0, len(pts)
    while i < n - 1:
        good_j, good = i + 1, Segment(pts[i], pts[i + 1], 0.0)
        # 1. Schrittweite verdoppeln, bis es nicht mehr passt
        step, bad_j = 2, n
        while i + step < n:
            seg = _fit(pts, i, i + step, tol, arr)
            if seg is None:
                bad_j = i + step
                break
            good_j, good = i + step, seg
            step *= 2
        else:
            seg = _fit(pts, i, n - 1, tol, arr)
            if seg is not None:
                good_j, good = n - 1, seg
                bad_j = n
        # 2. zwischen good_j und bad_j die Grenze halbieren
        lo, hi = good_j, min(bad_j, n)
        while hi - lo > 1:
            mid = (lo + hi) // 2
            seg = _fit(pts, i, mid, tol, arr)
            if seg is None:
                hi = mid
            else:
                lo, good = mid, seg
        segs.append(good)
        i = lo
    return segs
