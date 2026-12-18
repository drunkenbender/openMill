"""Gemeinsame Teile von Kontur und Tasche: Kopf der Bahn, Prüfungen, Tangenten."""

from __future__ import annotations

from openmill.cam.operations import Operation
from openmill.cam.stock import Stock
from openmill.cam.toolpath import Comment, Coolant, PathBuilder, Spindle, ToolChange
from openmill.cam.tools import CuttingData, Material, Tool, compute_cutting
from openmill.core.entities import Segment
from openmill.core.units import EPS
from openmill.core.vec import Vec2

DEFAULT_MATERIAL = Material("MDF", 350.0, 0.3)
"""Wenn keine Schnittdaten übergeben werden (z. B. in Tests)."""


def cutting_or_default(tool: Tool, cutting: CuttingData | None) -> CuttingData:
    return cutting if cutting is not None else compute_cutting(tool, DEFAULT_MATERIAL)


def start_path(b: PathBuilder, op: Operation, tool: Tool, c: CuttingData) -> None:
    """Kommentar, Werkzeugwechsel, Spindel und Kühlung an den Anfang."""
    b.add(Comment(op.name))
    b.add(ToolChange(tool.number, tool.offset_number, tool.name, tool.diameter))
    b.add(Spindle(c.rpm, tool.spindle))
    if tool.coolant != "none":
        b.add(Coolant(True, tool.coolant))


def check_depth(op: Operation, tool: Tool, stock: Stock) -> tuple[float, list[str]]:
    """Wirksame Zustellung und Hinweise zu Tiefe und Zustellung."""
    warnings: list[str] = []
    stepdown = op.stepdown
    if tool.max_stepdown > 0 and stepdown > tool.max_stepdown + EPS:
        stepdown = tool.max_stepdown
        warnings.append(
            f"Zustellung auf {_fmt(stepdown)} mm begrenzt "
            f"(Höchstwert des Werkzeugs T{tool.number})."
        )
    depth = stock.top_z - op.depth
    if depth > tool.flute_length + EPS:
        warnings.append(
            f"Die Tiefe {_fmt(depth)} mm ist größer als die Schneidenlänge "
            f"{_fmt(tool.flute_length)} mm von T{tool.number}."
        )
    if op.depth < stock.bottom_z - 1.0:
        warnings.append(
            f"Die Tiefe {_fmt(op.depth)} liegt mehr als 1 mm unter dem Rohteil "
            f"(Unterseite {_fmt(stock.bottom_z)})."
        )
    return stepdown, warnings


def start_tangent(seg: Segment) -> Vec2:
    """Richtung am Anfang eines Stücks."""
    if seg.is_arc:
        radial = seg.start - seg.center
        t = radial.perp_left() if seg.sweep_rad > 0 else -radial.perp_left()
        return t.normalized()
    return (seg.end - seg.start).normalized()


def end_tangent(seg: Segment) -> Vec2:
    """Richtung am Ende eines Stücks."""
    if seg.is_arc:
        radial = seg.end - seg.center
        t = radial.perp_left() if seg.sweep_rad > 0 else -radial.perp_left()
        return t.normalized()
    return (seg.end - seg.start).normalized()


def _fmt(v: float) -> str:
    return f"{v:.3f}".rstrip("0").rstrip(".").replace(".", ",")
