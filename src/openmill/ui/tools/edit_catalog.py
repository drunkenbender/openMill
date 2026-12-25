"""Bearbeitungsbefehle (M4): Ändern, Trimmen, Kontur.

Wie die Zeichenbefehle: jede Variante beschreibt ihre Eingaben und ruft eine
Funktion aus ``openmill.core.edit``, ``core.offset`` oder ``core.boolean``.
Das Ergebnis ist eine :class:`Edit` (entfernen + hinzufügen) und damit genau
ein Undo-Schritt.

* **Ändern** (Verschieben, Kopieren, Drehen, Spiegeln, Skalieren, Reihe,
  Verbinden, Richtung umkehren) arbeitet mit der Auswahl: erst Elemente
  wählen, dann den Befehl.
* **Trimmen** und **Kontur** arbeiten mit angeklickten Elementen.

Kein Qt-Import.
"""

from __future__ import annotations

from dataclasses import replace

from openmill.core import boolean, edit
from openmill.core.contours import build_contours, contour_of
from openmill.core.edit import Affine2
from openmill.core.entities import Arc, Circle, Entity, Line, Polyline, is_closed
from openmill.core.offset import offset
from openmill.core.polygon import closed_polyline, contains, signed_area
from openmill.core.units import EPS, new_id
from openmill.core.vec import Vec2
from openmill.ui import texts
from openmill.ui.tools.base import (
    Edit,
    Picked,
    Step,
    StepTool,
    Tool,
    ToolContext,
    ToolSpec,
    Values,
)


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


def _selected(ctx: ToolContext) -> list[Entity]:
    """Die beim Start ausgewählten Elemente (in Zeichenreihenfolge, nur noch vorhandene)."""
    chosen = set(ctx.selection)
    return [e for e in ctx.doc.entities if e.id in chosen]


def _current(ctx: ToolContext, e: Entity) -> Entity:
    """Aktueller Stand eines angeklickten Elements (es kann sich inzwischen geändert haben)."""
    return ctx.doc.find(e.id)


# ---------------------------------------------------------------------------
# Ändern (mit Auswahl)
# ---------------------------------------------------------------------------
def _transform_tool(
    ctx: ToolContext,
    title: str,
    steps: list[Step],
    matrix: object,
    copy: bool = False,
) -> Tool:
    make_matrix = matrix  # Callable[[Values], Affine2]

    def build(v: Values, _layer: str) -> Edit:
        m = make_matrix(v)  # type: ignore[operator]
        src = _selected(ctx)
        if copy:
            return Edit([], [replace(edit.transform(e, m), id=new_id()) for e in src])
        return Edit([e.id for e in src], [edit.transform(e, m) for e in src])

    keep = (lambda v, _c: v[:1]) if copy else None
    return StepTool(ctx, title, steps, build, keep=keep, finish_after=not copy)


def _move(ctx: ToolContext) -> Tool:
    return _transform_tool(
        ctx,
        texts.TOOL_MOVE,
        [Step("point", texts.P_BASE_POINT), Step("point", texts.P_TARGET_POINT)],
        lambda v: Affine2.translate(*(_pt(v, 1) - _pt(v, 0)).as_list()),
    )


def _copy(ctx: ToolContext) -> Tool:
    return _transform_tool(
        ctx,
        texts.TOOL_COPY,
        [Step("point", texts.P_BASE_POINT), Step("point", texts.P_TARGET_POINT)],
        lambda v: Affine2.translate(*(_pt(v, 1) - _pt(v, 0)).as_list()),
        copy=True,
    )


ANGLE_SNAP_STEP = 45.0
ANGLE_SNAP_DEG = 4.0
"""Drehen: im Abstand von höchstens so vielen Grad rastet der Winkel sanft auf 45°-Schritte."""


def soft_snap_angle(deg: float) -> float:
    """Winkel 0 … 360°, nahe an Vielfachen von 45° wird eingerastet (Erik 25.12.)."""
    deg %= 360.0
    nearest = round(deg / ANGLE_SNAP_STEP) * ANGLE_SNAP_STEP
    if abs(deg - nearest) <= ANGLE_SNAP_DEG:
        deg = nearest % 360.0
    return deg


def clockwise_deg(c: Vec2, p: Vec2) -> float:
    """Winkel von c nach p, 0° = rechts, im Uhrzeigersinn steigend (Erik, Video 4)."""
    return soft_snap_angle(-(p - c).angle_deg())


class RotateTool(StepTool):
    """Drehen mit Hilfslinien: waagerechte Bezugslinie, Linie zum Zeiger, Winkelbogen
    und Winkelanzeige; der Winkel rastet sanft alle 45° ein (Erik, Video 25.12.).

    Erik (Video 4, 25.12.): der Winkel steigt im Uhrzeigersinn, auch bei der Eingabe.
    """

    def _angle(self, cursor: Vec2) -> float | None:
        if len(self.values) != 1:
            return None
        c = _pt(self.values, 0)
        if c.distance_to(cursor) < EPS:
            return None
        return clockwise_deg(c, cursor)

    def preview(self, cursor: Vec2) -> list[Entity]:
        shapes = super().preview(cursor)
        ang = self._angle(cursor)
        if ang is None:
            return shapes
        c = _pt(self.values, 0)
        r = c.distance_to(cursor)
        layer = self.ctx.layer
        guides: list[Entity] = [
            Line("hilfe_0", layer, c, Vec2(c.x + r, c.y)),
            Line("hilfe_w", layer, c, Vec2.from_polar(r, -ang, c)),
        ]
        if 0.5 < ang < 359.5:
            guides.append(Arc("hilfe_b", layer, c, r * 0.35, 360.0 - ang, 360.0))
        return shapes + guides

    def preview_label(self, cursor: Vec2) -> tuple[Vec2, str] | None:
        ang = self._angle(cursor)
        if ang is None:
            return None
        text = f"{ang:.1f}°".replace(".", ",").replace(",0°", "°")
        return cursor, text


def _rotate(ctx: ToolContext) -> Tool:
    def build(v: Values, _layer: str) -> Edit:
        m = Affine2.rotate(-_num(v, 1), _pt(v, 0))
        src = _selected(ctx)
        return Edit([e.id for e in src], [edit.transform(e, m) for e in src])

    return RotateTool(
        ctx,
        texts.TOOL_ROTATE,
        [
            Step("point", texts.P_ROTATE_CENTER),
            Step("number", texts.P_ROTATE_ANGLE,
                 from_point=lambda v, p: clockwise_deg(_pt(v, 0), p)),
        ],
        build,
        finish_after=True,
    )


def _mirror(ctx: ToolContext, copy: bool) -> Tool:
    return _transform_tool(
        ctx,
        texts.TOOL_MIRROR_COPY if copy else texts.TOOL_MIRROR,
        [Step("point", texts.P_MIRROR_1), Step("point", texts.P_MIRROR_2)],
        lambda v: Affine2.mirror(_pt(v, 0), _pt(v, 1)),
        copy=copy,
    )


def _scale(ctx: ToolContext) -> Tool:
    # Erik (Video 3, 25.12.): keine Gummilinie zum Zeiger; Schloss offen → X und Y getrennt
    if ctx.scale_locked:
        return _transform_tool(
            ctx,
            texts.TOOL_SCALE,
            [Step("point", texts.P_SCALE_BASE),
             Step("number", texts.P_SCALE_FACTOR, rubber=False)],
            lambda v: Affine2.scale(_num(v, 1), _pt(v, 0)),
        )
    return _transform_tool(
        ctx,
        texts.TOOL_SCALE,
        [Step("point", texts.P_SCALE_BASE),
         Step("number", texts.P_SCALE_FACTOR_X, rubber=False),
         Step("number", texts.P_SCALE_FACTOR_Y, rubber=False)],
        lambda v: Affine2.scale_xy(_num(v, 1), _num(v, 2), _pt(v, 0)),
    )


def _array(ctx: ToolContext) -> Tool:
    def build(v: Values, _layer: str) -> Edit:
        d = _pt(v, 2) - _pt(v, 1)
        return Edit([], edit.array(_selected(ctx), int(_num(v, 0)), d.x, d.y))

    return StepTool(
        ctx,
        texts.TOOL_ARRAY,
        [
            Step("number", texts.P_ARRAY_COUNT, integer=True),
            Step("point", texts.P_BASE_POINT),
            Step("point", texts.P_ARRAY_NEXT),
        ],
        build,
        finish_after=True,
    )


class InstantTool(Tool):
    """Befehl ohne Eingaben: wird beim Start sofort ausgeführt."""

    def __init__(self, ctx: ToolContext, title: str, run: object) -> None:
        super().__init__(ctx)
        self.title = title
        self._run = run  # Callable[[list[Entity]], Edit]

    def execute(self) -> bool:
        """Ausführen. False = Fehler (Meldung wurde gezeigt)."""
        try:
            self._commit(self._run(_selected(self.ctx)))  # type: ignore[operator]
        except ValueError as exc:
            self.ctx.message(str(exc))
            return False
        return True


def _join(ctx: ToolContext) -> Tool:
    def run(src: list[Entity]) -> Edit:
        joined = edit.join(src)
        return Edit([e.id for e in src], [joined])

    return InstantTool(ctx, texts.TOOL_JOIN, run)


def _reverse(ctx: ToolContext) -> Tool:
    def run(src: list[Entity]) -> Edit:
        return Edit([e.id for e in src], [edit.reverse(e) for e in src])

    return InstantTool(ctx, texts.TOOL_REVERSE, run)


# ---------------------------------------------------------------------------
# Trimmen (mit Anklicken)
# ---------------------------------------------------------------------------
def _trim(ctx: ToolContext) -> Tool:
    def build(v: Values, _layer: str) -> Edit:
        cutter = _current(ctx, _picked(v, 0).entity)
        target = _picked(v, 1)
        current = _current(ctx, target.entity)
        return Edit([current.id], edit.trim(current, cutter, target.at))

    return StepTool(
        ctx,
        texts.TOOL_TRIM,
        [Step("pick", texts.P_PICK_CUTTER), Step("pick", texts.P_PICK_TRIM)],
        build,
        keep=lambda v, _c: v[:1],  # gleiche Schneidkante für das nächste Stück
    )


def _trim_both(ctx: ToolContext) -> Tool:
    def build(v: Values, _layer: str) -> Edit:
        a, b = _picked(v, 0), _picked(v, 1)
        ea, eb = _current(ctx, a.entity), _current(ctx, b.entity)
        if ea.id == eb.id:
            raise ValueError("Bitte zwei verschiedene Elemente anklicken.")
        na, nb = edit.trim_both(ea, eb, a.at, b.at)
        return Edit([ea.id, eb.id], [na, nb])

    return StepTool(
        ctx,
        texts.TOOL_TRIM_BOTH,
        [Step("pick", texts.P_PICK_FIRST), Step("pick", texts.P_PICK_SECOND)],
        build,
    )


def _extend(ctx: ToolContext) -> Tool:
    def build(v: Values, _layer: str) -> Edit:
        boundary = _current(ctx, _picked(v, 0).entity)
        target = _picked(v, 1)
        current = _current(ctx, target.entity)
        return Edit([current.id], [edit.extend(current, boundary, target.at)])

    return StepTool(
        ctx,
        texts.TOOL_EXTEND,
        [
            Step("pick", texts.P_PICK_BOUNDARY),
            Step("pick", texts.P_PICK_EXTEND, accept=lambda e: isinstance(e, Line | Arc)),
        ],
        build,
        keep=lambda v, _c: v[:1],
    )


def _split(ctx: ToolContext) -> Tool:
    def build(v: Values, _layer: str) -> Edit:
        picked = _picked(v, 0)
        current = _current(ctx, picked.entity)
        return Edit([current.id], edit.split(current, picked.at))

    return StepTool(ctx, texts.TOOL_SPLIT, [Step("pick", texts.P_PICK_SPLIT)], build)


def _line_or_arc(e: Entity) -> bool:
    return isinstance(e, Line | Arc)


def _fillet(ctx: ToolContext) -> Tool:
    def build(v: Values, _layer: str) -> Edit:
        a = _current(ctx, _picked(v, 1).entity)
        b = _current(ctx, _picked(v, 2).entity)
        if a.id == b.id:
            raise ValueError("Bitte zwei verschiedene Elemente anklicken.")
        na, arc, nb = edit.fillet(a, b, _num(v, 0))
        return Edit([a.id, b.id], [na, arc, nb])

    return StepTool(
        ctx,
        texts.TOOL_FILLET,
        [
            Step("number", texts.P_FILLET_RADIUS),
            Step("pick", texts.P_PICK_FIRST, accept=_line_or_arc),
            Step("pick", texts.P_PICK_SECOND, accept=_line_or_arc),
        ],
        build,
        keep=lambda v, _c: v[:1],  # gleicher Radius für die nächste Ecke
    )


def _chamfer(ctx: ToolContext) -> Tool:
    def build(v: Values, _layer: str) -> Edit:
        a = _current(ctx, _picked(v, 2).entity)
        b = _current(ctx, _picked(v, 3).entity)
        if a.id == b.id:
            raise ValueError("Bitte zwei verschiedene Elemente anklicken.")
        na, cut, nb = edit.chamfer(a, b, _num(v, 0), _num(v, 1))
        return Edit([a.id, b.id], [na, cut, nb])

    return StepTool(
        ctx,
        texts.TOOL_CHAMFER,
        [
            Step("number", texts.P_CHAMFER_1),
            Step("number", texts.P_CHAMFER_2),
            Step("pick", texts.P_PICK_FIRST, accept=_line_or_arc),
            Step("pick", texts.P_PICK_SECOND, accept=_line_or_arc),
        ],
        build,
        keep=lambda v, _c: v[:2],
    )


# ---------------------------------------------------------------------------
# Kontur: Offset und boolesche Operationen
# ---------------------------------------------------------------------------
def _closed_entity(e: Entity) -> bool:
    return is_closed(e)


def _offset(ctx: ToolContext) -> Tool:
    def build(v: Values, _layer: str) -> Edit:
        contour = closed_polyline(_current(ctx, _picked(v, 1).entity))
        dist = abs(_num(v, 0))
        sign = -1.0 if contains(contour, _pt(v, 2)) else 1.0
        result = offset([contour], sign * dist)
        if not result:
            raise ValueError("Bei diesem Abstand bleibt innen nichts übrig.")
        return Edit([], [replace(p, id=new_id()) for p in result])

    return StepTool(
        ctx,
        texts.TOOL_OFFSET,
        [
            Step("number", texts.P_OFFSET_DIST),
            Step("pick", texts.P_PICK_CONTOUR, accept=_closed_entity),
            Step("point", texts.P_OFFSET_SIDE),
        ],
        build,
        keep=lambda v, _c: v[:1],
    )


def _round_corners(polys: list, r: float) -> list:  # type: ignore[type-arg]
    """Ecken abrunden: erst nach außen und zurück (Innenecken), dann umgekehrt (Außenecken)."""
    if r <= 0:
        return polys
    result = []
    for p in polys:
        step = offset(offset([p], r), -r)
        step = offset(offset(step, -r), r)
        result.extend(step)
    return result


def _contour_at(ctx: ToolContext, e: Entity) -> tuple[Polyline, list[str]] | None:
    """Geschlossene Kontur des angeklickten Elements (auch Kette aus Linien/Bögen)."""
    return contour_of(ctx.doc.entities, e.id)


def _fold(op: object) -> object:
    """Mehrere Konturen nacheinander verrechnen (Differenz: a minus alle b auf einmal)."""
    if op is boolean.difference:
        return op

    def run(a: list[Polyline], b: list[Polyline]) -> list[Polyline]:
        acc = a
        for c in b:
            acc = op(acc, [c])  # type: ignore[operator]
        return acc

    return run


def _run_boolean(
    ctx: ToolContext, op: object, a: list[Polyline], b: list[Polyline], remove: list[str],
    layer: str,
) -> Edit:
    result: list[Polyline] = op(a, b)  # type: ignore[operator]
    result = _round_corners(result, ctx.corner_radius)
    if not result:
        raise ValueError("Das Ergebnis ist leer.")
    new: list[Entity] = [replace(p, id=new_id(), layer=layer) for p in result]
    return Edit([] if ctx.keep_originals else remove, new)


def _boolean(ctx: ToolContext, title: str, op: object, second_prompt: str) -> Tool:
    """Boolesche Operation.

    Sind beim Start schon mindestens zwei geschlossene Konturen ausgewählt, wird
    sofort gerechnet (Differenz: größte Kontur minus alle anderen). Sonst nach
    zwei Konturen fragen. Als Kontur zählt auch eine geschlossene Kette aus
    einzelnen Linien und Bögen.
    """
    selected = _selected(ctx)
    if selected:
        # Erik (25.12.): erst alle Konturen wählen, rechte Maustaste rechnet –
        # auch mit mehr als zwei Konturen.
        found = build_contours(selected)
        if len(found.contours) < 2:
            def refuse(_src: list[Entity]) -> Edit:
                raise ValueError(texts.ERR_BOOLEAN_TWO)

            return InstantTool(ctx, title, refuse)
        if len(found.contours) >= 2:
            contours = sorted(found.contours, key=lambda c: -abs(signed_area(c)))

            def run(_src: list[Entity]) -> Edit:
                remove = [i for c in contours for i in found.sources.get(c.id, [])]
                return _run_boolean(ctx, _fold(op), contours[:1], contours[1:], remove,
                                    selected[0].layer)

            return InstantTool(ctx, title, run)

    def build(v: Values, _layer: str) -> Edit:
        ea = _current(ctx, _picked(v, 0).entity)
        eb = _current(ctx, _picked(v, 1).entity)
        ca, cb = _contour_at(ctx, ea), _contour_at(ctx, eb)
        if ca is None or cb is None:
            raise ValueError("Bitte zwei geschlossene Konturen anklicken.")
        if set(ca[1]) & set(cb[1]):
            raise ValueError("Bitte zwei verschiedene Konturen anklicken.")
        return _run_boolean(ctx, op, [ca[0]], [cb[0]], ca[1] + cb[1], ea.layer)

    def accept(e: Entity) -> bool:
        return is_closed(e) or _contour_at(ctx, e) is not None

    return StepTool(
        ctx,
        title,
        [
            Step("pick", texts.P_PICK_A, accept=accept),
            Step("pick", second_prompt, accept=accept),
        ],
        build,
    )


def _union(ctx: ToolContext) -> Tool:
    return _boolean(ctx, texts.TOOL_UNION, boolean.union, texts.P_PICK_B)


def _difference(ctx: ToolContext) -> Tool:
    return _boolean(ctx, texts.TOOL_DIFFERENCE, boolean.difference, texts.P_PICK_B_DIFF)


def _intersection(ctx: ToolContext) -> Tool:
    return _boolean(ctx, texts.TOOL_INTERSECTION, boolean.intersection, texts.P_PICK_B)


def _xor(ctx: ToolContext) -> Tool:
    return _boolean(ctx, texts.TOOL_XOR, boolean.xor, texts.P_PICK_B)


_M, _T, _K = texts.GROUP_MODIFY, texts.GROUP_TRIM, texts.GROUP_CONTOUR

EDIT_TOOLS: tuple[ToolSpec, ...] = (
    ToolSpec("move", _M, texts.TOOL_MOVE, _move, needs_selection=True),
    ToolSpec("copy", _M, texts.TOOL_COPY, _copy, needs_selection=True),
    ToolSpec("rotate", _M, texts.TOOL_ROTATE, _rotate, needs_selection=True),
    ToolSpec("mirror", _M, texts.TOOL_MIRROR, lambda c: _mirror(c, False), needs_selection=True),
    ToolSpec("mirror_copy", _M, texts.TOOL_MIRROR_COPY, lambda c: _mirror(c, True),
             needs_selection=True),
    ToolSpec("scale", _M, texts.TOOL_SCALE, _scale, needs_selection=True),
    ToolSpec("array", _M, texts.TOOL_ARRAY, _array, needs_selection=True),
    ToolSpec("join", _M, texts.TOOL_JOIN, _join, needs_selection=True, instant=True),
    ToolSpec("reverse", _M, texts.TOOL_REVERSE, _reverse, needs_selection=True, instant=True),
    ToolSpec("trim", _T, texts.TOOL_TRIM, _trim),
    ToolSpec("trim_both", _T, texts.TOOL_TRIM_BOTH, _trim_both),
    ToolSpec("extend", _T, texts.TOOL_EXTEND, _extend),
    ToolSpec("split", _T, texts.TOOL_SPLIT, _split),
    ToolSpec("fillet", _T, texts.TOOL_FILLET, _fillet),
    ToolSpec("chamfer", _T, texts.TOOL_CHAMFER, _chamfer),
    ToolSpec("offset", _K, texts.TOOL_OFFSET, _offset),
    ToolSpec("union", _K, texts.TOOL_UNION, _union, needs_selection=True),
    ToolSpec("difference", _K, texts.TOOL_DIFFERENCE, _difference, needs_selection=True),
    ToolSpec("intersection", _K, texts.TOOL_INTERSECTION, _intersection,
             needs_selection=True),
    ToolSpec("xor", _K, texts.TOOL_XOR, _xor, needs_selection=True),
)
"""Alle Bearbeitungsbefehle in Menü-Reihenfolge."""

_ = Circle  # Kreis wird über is_closed/closed_polyline unterstützt
