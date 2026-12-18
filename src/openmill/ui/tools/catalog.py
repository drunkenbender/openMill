"""Alle Zeichenbefehle mit ihren Varianten (M2.2–M2.5).

Die Knöpfe der Werkzeugleiste entsprechen den Gruppen (Linie, Kreis, Bogen,
Rechteck, Formen); die Varianten stehen im Aufklappmenü daneben, wie im
UI-Entwurf. Jede Variante beschreibt nur ihre Eingaben (``Step``) und welche
Konstruktion aus ``openmill.core.construct`` sie aufruft.

Kein Qt-Import: Die Befehle sind ohne Bildschirm testbar.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from openmill.core import construct as c
from openmill.core.entities import Arc, Circle, Entity, Line
from openmill.core.vec import Vec2
from openmill.ui import texts
from openmill.ui.tools.base import Picked, PolylineTool, Step, StepTool, Tool, ToolContext, Values


@dataclass(frozen=True, slots=True)
class ToolSpec:
    """Eintrag im Werkzeugmenü."""

    key: str
    """Kurzname, stabil (für Tests und spätere Tastenbelegung)."""
    group: str
    title: str
    make: Callable[[ToolContext], Tool]


# --- kleine Hilfen für die Eingaben --------------------------------------------
def _pt(v: Values, i: int) -> Vec2:
    value = v[i]
    assert isinstance(value, Vec2)
    return value


def _num(v: Values, i: int) -> float:
    value = v[i]
    assert isinstance(value, float)
    return value


def _picked(v: Values, i: int) -> Picked:
    value = v[i]
    assert isinstance(value, Picked)
    return value


def _dist_from(i: int) -> Callable[[Values, Vec2], float]:
    """Zahl = Abstand des Klicks zum i-ten Punkt (z. B. Radius)."""
    return lambda v, p: _pt(v, i).distance_to(p)


def _keep_end(v: Values, created: list[Entity]) -> Values:
    """Nach einer Linie geht es am Endpunkt weiter (Linienzug aus Einzellinien)."""
    e = created[-1]
    assert isinstance(e, Line)
    return [e.p2]


# --- Linie ---------------------------------------------------------------------
def _line_2p(ctx: ToolContext) -> Tool:
    return StepTool(
        ctx,
        texts.TOOL_LINE_2P,
        [Step("point", texts.P_FIRST_POINT), Step("point", texts.P_NEXT_POINT)],
        lambda v, layer: [c.line(_pt(v, 0), _pt(v, 1), layer)],
        keep=_keep_end,
    )


def _line_len_angle(ctx: ToolContext) -> Tool:
    return StepTool(
        ctx,
        texts.TOOL_LINE_LEN_ANGLE,
        [
            Step("point", texts.P_START_POINT),
            Step("number", texts.P_LENGTH, from_point=_dist_from(0)),
            Step(
                "number",
                texts.P_ANGLE,
                from_point=lambda v, p: (p - _pt(v, 0)).angle_deg(),
            ),
        ],
        lambda v, layer: [c.line_length_angle(_pt(v, 0), _num(v, 1), _num(v, 2), layer)],
        keep=_keep_end,
    )


def _line_parallel(ctx: ToolContext) -> Tool:
    def build(v: Values, layer: str) -> list[Entity]:
        src = _picked(v, 0).entity
        assert isinstance(src, Line)
        return [c.parallel_line(src, _num(v, 1), _pt(v, 2), layer)]

    def keep(v: Values, _created: list[Entity]) -> Values:
        return v[:2]  # gleiche Linie, gleicher Abstand: nur noch Seite klicken

    return StepTool(
        ctx,
        texts.TOOL_LINE_PARALLEL,
        [
            Step("pick", texts.P_PICK_LINE, accept=lambda e: isinstance(e, Line)),
            Step("number", texts.P_DISTANCE),
            Step("point", texts.P_SIDE),
        ],
        build,
        keep=keep,
    )


# --- Kreis ---------------------------------------------------------------------
def _circle_cp(ctx: ToolContext) -> Tool:
    return StepTool(
        ctx,
        texts.TOOL_CIRCLE_CP,
        [Step("point", texts.P_CENTER), Step("point", texts.P_POINT_ON_CIRCLE)],
        lambda v, layer: [c.circle_center_point(_pt(v, 0), _pt(v, 1), layer)],
    )


def _circle_cr(ctx: ToolContext) -> Tool:
    return StepTool(
        ctx,
        texts.TOOL_CIRCLE_CR,
        [Step("point", texts.P_CENTER), Step("number", texts.P_RADIUS, from_point=_dist_from(0))],
        lambda v, layer: [c.circle_center_radius(_pt(v, 0), _num(v, 1), layer)],
    )


def _circle_2p(ctx: ToolContext) -> Tool:
    return StepTool(
        ctx,
        texts.TOOL_CIRCLE_2P,
        [Step("point", texts.P_POINT_1), Step("point", texts.P_POINT_2)],
        lambda v, layer: [c.circle_2p(_pt(v, 0), _pt(v, 1), layer)],
    )


def _circle_3p(ctx: ToolContext) -> Tool:
    return StepTool(
        ctx,
        texts.TOOL_CIRCLE_3P,
        [
            Step("point", texts.P_POINT_1),
            Step("point", texts.P_POINT_2),
            Step("point", texts.P_POINT_3),
        ],
        lambda v, layer: [c.circle_3p(_pt(v, 0), _pt(v, 1), _pt(v, 2), layer)],
    )


def _circle_2pr(ctx: ToolContext) -> Tool:
    return StepTool(
        ctx,
        texts.TOOL_CIRCLE_2PR,
        [
            Step("point", texts.P_POINT_1),
            Step("point", texts.P_POINT_2),
            Step("number", texts.P_RADIUS),
            Step("point", texts.P_SIDE),
        ],
        lambda v, layer: [c.circle_2p_radius(_pt(v, 0), _pt(v, 1), _num(v, 2), _pt(v, 3), layer)],
    )


def _circle_concentric(ctx: ToolContext) -> Tool:
    def radius_from(v: Values, p: Vec2) -> float:
        src = _picked(v, 0).entity
        assert isinstance(src, Circle | Arc)
        return src.center.distance_to(p)

    return StepTool(
        ctx,
        texts.TOOL_CIRCLE_CONC,
        [
            Step("pick", texts.P_PICK_CIRCLE, accept=lambda e: isinstance(e, Circle | Arc)),
            Step("number", texts.P_RADIUS, from_point=radius_from),
        ],
        lambda v, layer: [c.concentric(_picked(v, 0).entity, _num(v, 1), layer)],
        keep=lambda v, _created: v[:1],
    )


# --- Bogen ---------------------------------------------------------------------
def _arc_cpa(ctx: ToolContext) -> Tool:
    return StepTool(
        ctx,
        texts.TOOL_ARC_CPA,
        [
            Step("point", texts.P_CENTER),
            Step("point", texts.P_ARC_START),
            Step(
                "number",
                texts.P_ARC_SWEEP,
                from_point=lambda v, p: c.sweep_to(_pt(v, 0), _pt(v, 1), p),
            ),
        ],
        lambda v, layer: [c.arc_center_start_sweep(_pt(v, 0), _pt(v, 1), _num(v, 2), layer)],
    )


def _arc_3p(ctx: ToolContext) -> Tool:
    return StepTool(
        ctx,
        texts.TOOL_ARC_3P,
        [
            Step("point", texts.P_ARC_START),
            Step("point", texts.P_ARC_MID),
            Step("point", texts.P_ARC_END),
        ],
        lambda v, layer: [c.arc_3p(_pt(v, 0), _pt(v, 1), _pt(v, 2), layer)],
    )


def _arc_tangent(ctx: ToolContext) -> Tool:
    def build(v: Values, layer: str) -> list[Entity]:
        picked = _picked(v, 0)
        start, tangent = c.end_and_tangent(picked.entity, picked.at)
        return [c.arc_tangent(start, tangent, _pt(v, 1), layer)]

    def keep(_v: Values, created: list[Entity]) -> Values:
        arc = created[-1]
        return [Picked(arc, arc.end_point)] if isinstance(arc, Arc) else []

    return StepTool(
        ctx,
        texts.TOOL_ARC_TAN,
        [
            Step(
                "pick",
                texts.P_PICK_END,
                accept=lambda e: not isinstance(e, Circle),
            ),
            Step("point", texts.P_ARC_END),
        ],
        build,
        keep=keep,
    )


# --- Rechteck und Formen ---------------------------------------------------------
def _rect_2p(ctx: ToolContext) -> Tool:
    return StepTool(
        ctx,
        texts.TOOL_RECT_2P,
        [Step("point", texts.P_CORNER_1), Step("point", texts.P_CORNER_2)],
        lambda v, layer: [c.rectangle(_pt(v, 0), _pt(v, 1), layer)],
    )


def _rect_center(ctx: ToolContext) -> Tool:
    return StepTool(
        ctx,
        texts.TOOL_RECT_CENTER,
        [
            Step("point", texts.P_CENTER),
            Step("number", texts.P_WIDTH, from_point=lambda v, p: 2.0 * abs(p.x - _pt(v, 0).x)),
            Step("number", texts.P_HEIGHT, from_point=lambda v, p: 2.0 * abs(p.y - _pt(v, 0).y)),
        ],
        lambda v, layer: [c.rectangle_center(_pt(v, 0), _num(v, 1), _num(v, 2), layer)],
    )


def _rect_radius(ctx: ToolContext) -> Tool:
    return StepTool(
        ctx,
        texts.TOOL_RECT_RADIUS,
        [
            Step("number", texts.P_CORNER_RADIUS),
            Step("point", texts.P_CORNER_1),
            Step("point", texts.P_CORNER_2),
        ],
        lambda v, layer: [c.rectangle(_pt(v, 1), _pt(v, 2), layer, radius=_num(v, 0))],
        keep=lambda v, _created: v[:1],  # gleicher Radius für das nächste Rechteck
    )


def _slot(ctx: ToolContext) -> Tool:
    return StepTool(
        ctx,
        texts.TOOL_SLOT,
        [
            Step("point", texts.P_SLOT_C1),
            Step("point", texts.P_SLOT_C2),
            Step(
                "number",
                texts.P_SLOT_WIDTH,
                from_point=lambda v, p: c.slot_width_from_point(_pt(v, 0), _pt(v, 1), p),
            ),
        ],
        lambda v, layer: [c.slot(_pt(v, 0), _pt(v, 1), _num(v, 2), layer)],
    )


def _polygon(ctx: ToolContext) -> Tool:
    return StepTool(
        ctx,
        texts.TOOL_POLYGON,
        [
            Step("number", texts.P_SIDES, integer=True),
            Step("point", texts.P_CENTER),
            Step("point", texts.P_POLY_CORNER),
        ],
        lambda v, layer: [c.polygon(_pt(v, 1), _pt(v, 2), int(_num(v, 0)), layer)],
        keep=lambda v, _created: v[:1],
    )


TOOLS: tuple[ToolSpec, ...] = (
    ToolSpec("line_2p", texts.GROUP_LINE, texts.TOOL_LINE_2P, _line_2p),
    ToolSpec("polyline", texts.GROUP_LINE, texts.TOOL_POLYLINE,
             lambda ctx: PolylineTool(ctx, texts.TOOL_POLYLINE)),
    ToolSpec("line_len_angle", texts.GROUP_LINE, texts.TOOL_LINE_LEN_ANGLE, _line_len_angle),
    ToolSpec("line_parallel", texts.GROUP_LINE, texts.TOOL_LINE_PARALLEL, _line_parallel),
    ToolSpec("circle_cp", texts.GROUP_CIRCLE, texts.TOOL_CIRCLE_CP, _circle_cp),
    ToolSpec("circle_cr", texts.GROUP_CIRCLE, texts.TOOL_CIRCLE_CR, _circle_cr),
    ToolSpec("circle_2p", texts.GROUP_CIRCLE, texts.TOOL_CIRCLE_2P, _circle_2p),
    ToolSpec("circle_3p", texts.GROUP_CIRCLE, texts.TOOL_CIRCLE_3P, _circle_3p),
    ToolSpec("circle_2pr", texts.GROUP_CIRCLE, texts.TOOL_CIRCLE_2PR, _circle_2pr),
    ToolSpec("circle_conc", texts.GROUP_CIRCLE, texts.TOOL_CIRCLE_CONC, _circle_concentric),
    ToolSpec("arc_cpa", texts.GROUP_ARC, texts.TOOL_ARC_CPA, _arc_cpa),
    ToolSpec("arc_3p", texts.GROUP_ARC, texts.TOOL_ARC_3P, _arc_3p),
    ToolSpec("arc_tan", texts.GROUP_ARC, texts.TOOL_ARC_TAN, _arc_tangent),
    ToolSpec("rect_2p", texts.GROUP_RECT, texts.TOOL_RECT_2P, _rect_2p),
    ToolSpec("rect_center", texts.GROUP_RECT, texts.TOOL_RECT_CENTER, _rect_center),
    ToolSpec("rect_radius", texts.GROUP_RECT, texts.TOOL_RECT_RADIUS, _rect_radius),
    ToolSpec("slot", texts.GROUP_SHAPES, texts.TOOL_SLOT, _slot),
    ToolSpec("polygon", texts.GROUP_SHAPES, texts.TOOL_POLYGON, _polygon),
)
"""Alle Zeichenbefehle in Menü-Reihenfolge."""

GROUPS: tuple[str, ...] = (
    texts.GROUP_LINE,
    texts.GROUP_CIRCLE,
    texts.GROUP_ARC,
    texts.GROUP_RECT,
    texts.GROUP_SHAPES,
)


def tool_by_key(key: str) -> ToolSpec:
    """Befehl über seinen Kurznamen."""
    for spec in TOOLS:
        if spec.key == key:
            return spec
    raise KeyError(key)
