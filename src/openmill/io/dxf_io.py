"""DXF-Import und -Export mit ezdxf.

Import: LINE, ARC, CIRCLE, LWPOLYLINE, POLYLINE (2D), SPLINE und ELLIPSE.
Splines und Ellipsen werden in Bögen und Strecken umgewandelt (Abweichung
≤ 0,01 mm), weil die Maschine nur G01/G02/G03 kennt. Blöcke (INSERT) werden
aufgelöst. Andere Elemente (Text, Bemaßung, Schraffur …) werden übersprungen
und gemeldet.

Export: LINE, ARC, CIRCLE, LWPOLYLINE (mit bulge), Einheit Millimeter.

Hinweis zu gespiegelten Elementen: Manche Programme speichern gespiegelte
Bögen mit Extrusionsrichtung (0, 0, -1). Diese werden hier in normale
Draufsicht-Koordinaten umgerechnet (X gespiegelt).
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ezdxf import recover
from ezdxf.document import Drawing
from ezdxf.lldxf.const import DXFError, DXFStructureError

from openmill.core.arcfit import fit_arcs
from openmill.core.entities import (
    Arc,
    Circle,
    Entity,
    Line,
    Polyline,
    Vertex,
    polyline_from_segments,
)
from openmill.core.units import TOL_LINEAR, new_id
from openmill.core.vec import Vec2

INCH = 25.4
_INSUNITS_INCH = 1
_INSUNITS_MM = 4


class DxfError(ValueError):
    """DXF-Datei lässt sich nicht lesen; Meldung auf Deutsch."""


@dataclass
class DxfImport:
    """Ergebnis des Imports: Elemente und Hinweise für den Bediener."""

    entities: list[Entity] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


class _Reader:
    """Liest die Elemente des Modellbereichs. Ebene = DXF-Layername."""

    def __init__(self, scale: float, tol: float) -> None:
        self.scale = scale
        self.tol = tol
        self.result = DxfImport()
        self.skipped: Counter[str] = Counter()

    # --- Hilfen ------------------------------------------------------------
    def _p(self, point: Any, mirror: bool) -> Vec2:
        x, y = float(point[0]) * self.scale, float(point[1]) * self.scale
        return Vec2(-x if mirror else x, y)

    @staticmethod
    def _mirror(e: Any) -> bool:
        """True bei Extrusion (0,0,-1); andere schräge Richtungen gibt es in 2D nicht."""
        if not e.dxf.hasattr("extrusion"):
            return False
        return float(e.dxf.extrusion[2]) < 0.0

    def _add(self, e: Entity) -> None:
        self.result.entities.append(e)

    # --- Elemente ----------------------------------------------------------
    def read(self, entities: Iterable[Any]) -> None:
        for e in entities:
            kind = e.dxftype()
            handler = getattr(self, f"_read_{kind.lower()}", None)
            if handler is None:
                self.skipped[kind] += 1
                continue
            try:
                handler(e)
            except (ValueError, ZeroDivisionError, DXFError) as exc:
                self.result.warnings.append(f"{kind} auf Ebene {e.dxf.layer} übersprungen: {exc}")

    def _read_insert(self, e: Any) -> None:
        # Block auflösen; virtual_entities() wendet Verschiebung, Drehung und Maßstab an.
        self.read(e.virtual_entities())

    def _read_line(self, e: Any) -> None:
        self._add(
            Line(new_id(), e.dxf.layer, self._p(e.dxf.start, False), self._p(e.dxf.end, False))
        )

    def _read_circle(self, e: Any) -> None:
        center = self._p(e.dxf.center, self._mirror(e))
        self._add(Circle(new_id(), e.dxf.layer, center, float(e.dxf.radius) * self.scale))

    def _read_arc(self, e: Any) -> None:
        mirror = self._mirror(e)
        start, end = float(e.dxf.start_angle), float(e.dxf.end_angle)
        if mirror:  # gespiegelt: Winkel θ wird zu 180°-θ, Richtung bleibt GUZ
            start, end = 180.0 - end, 180.0 - start
        center = self._p(e.dxf.center, mirror)
        self._add(Arc(new_id(), e.dxf.layer, center, float(e.dxf.radius) * self.scale, start, end))

    def _read_lwpolyline(self, e: Any) -> None:
        mirror = self._mirror(e)
        verts: list[Vertex] = [
            (self._p((x, y), mirror), -float(b) if mirror else float(b))
            for x, y, b in e.get_points("xyb")
        ]
        self._add_polyline(e.dxf.layer, verts, bool(e.closed))

    def _read_polyline(self, e: Any) -> None:
        if not (e.is_2d_polyline or e.is_3d_polyline):
            self.skipped["POLYLINE (Netz)"] += 1
            return
        mirror = e.is_2d_polyline and self._mirror(e)
        verts: list[Vertex] = []
        for v in e.vertices:
            bulge = float(v.dxf.bulge) if v.dxf.hasattr("bulge") else 0.0
            verts.append((self._p(v.dxf.location, mirror), -bulge if mirror else bulge))
        self._add_polyline(e.dxf.layer, verts, bool(e.is_closed))

    def _add_polyline(self, layer: str, verts: list[Vertex], closed: bool) -> None:
        if len(verts) < 2:
            raise ValueError("weniger als zwei Punkte")
        self._add(Polyline(new_id(), layer, tuple(verts), closed))

    def _read_spline(self, e: Any) -> None:
        tool = e.construction_tool()
        points = [Vec2(p.x, p.y) for p in tool.flattening(self.tol * 0.25, segments=8)]
        self._add_curve(e.dxf.layer, points, bool(e.closed))

    def _read_ellipse(self, e: Any) -> None:
        points = [Vec2(p.x, p.y) for p in e.flattening(self.tol * 0.25, segments=16)]
        closed = abs(abs(float(e.dxf.end_param) - float(e.dxf.start_param)) - 6.283185307) < 1e-6
        self._add_curve(e.dxf.layer, points, closed)

    def _add_curve(self, layer: str, points: list[Vec2], closed: bool) -> None:
        pts = [Vec2(p.x * self.scale, p.y * self.scale) for p in points]
        closed = closed or (len(pts) > 2 and pts[0].distance_to(pts[-1]) <= self.tol)
        segs = fit_arcs(pts, self.tol * 0.75)
        if not segs:
            raise ValueError("Kurve ohne Länge")
        self._add(polyline_from_segments(new_id(), layer, segs, closed))


def read_dxf(path: Path, tol: float = TOL_LINEAR) -> DxfImport:
    """DXF-Datei lesen. Liefert Elemente und deutsche Hinweise."""
    try:
        doc, auditor = recover.readfile(str(path))
    except OSError as exc:
        raise DxfError(f"DXF-Datei kann nicht geöffnet werden: {exc}") from None
    except DXFStructureError as exc:
        raise DxfError(f"Das ist keine lesbare DXF-Datei: {exc}") from None

    units = int(doc.header.get("$INSUNITS", 0))
    scale = INCH if units == _INSUNITS_INCH else 1.0
    reader = _Reader(scale, tol)
    if units == _INSUNITS_INCH:
        reader.result.warnings.append("Zeichnung ist in Zoll und wurde in mm umgerechnet.")
    elif units not in (0, _INSUNITS_MM):
        reader.result.warnings.append(
            f"Unbekannte Einheit (INSUNITS={units}); Werte werden als mm gelesen."
        )
    if auditor.has_errors:
        reader.result.warnings.append(
            f"Die DXF-Datei hatte {len(auditor.errors)} Fehler, die automatisch repariert wurden."
        )

    reader.read(doc.modelspace())
    for kind, count in sorted(reader.skipped.items()):
        reader.result.warnings.append(f"{count} Element(e) vom Typ {kind} übersprungen.")
    return reader.result


def import_dxf(path: Path) -> list[Entity]:
    """DXF-Datei lesen und nur die Elemente zurückgeben (Hinweise: ``read_dxf``)."""
    return read_dxf(path).entities


def export_dxf(path: Path, entities: list[Entity]) -> None:
    """Elemente als DXF (AutoCAD 2010, Millimeter) speichern."""
    doc = Drawing.new("R2010")
    doc.header["$INSUNITS"] = _INSUNITS_MM
    doc.header["$MEASUREMENT"] = 1  # metrisch
    msp = doc.modelspace()
    for name in sorted({e.layer for e in entities}):
        if name not in doc.layers:
            doc.layers.add(name)

    for e in entities:
        attribs = {"layer": e.layer}
        match e:
            case Line():
                msp.add_line(e.p1.as_list(), e.p2.as_list(), dxfattribs=attribs)
            case Circle():
                msp.add_circle(e.center.as_list(), e.radius, dxfattribs=attribs)
            case Arc():
                if e.sweep >= 360.0 - 1e-9:
                    msp.add_circle(e.center.as_list(), e.radius, dxfattribs=attribs)
                elif e.ccw:
                    msp.add_arc(
                        e.center.as_list(), e.radius, e.start_angle, e.end_angle, dxfattribs=attribs
                    )
                else:  # DXF-Bögen laufen immer GUZ: Start und Ende tauschen
                    msp.add_arc(
                        e.center.as_list(), e.radius, e.end_angle, e.start_angle, dxfattribs=attribs
                    )
            case Polyline():
                points = [(p.x, p.y, b) for p, b in e.vertices]
                msp.add_lwpolyline(points, format="xyb", close=e.closed, dxfattribs=attribs)
    doc.saveas(str(path))
