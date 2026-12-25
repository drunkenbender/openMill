"""Gerüst der Zeichenbefehle (M2.2): jeder Befehl ist eine kleine Zustandsmaschine.

Ein Befehl fragt der Reihe nach Werte ab (``Step``): einen Punkt, eine Zahl
oder ein angeklicktes Element. Jeder Wert kommt entweder per Mausklick oder
über die Eingabezeile. Sind alle Werte da, baut der Befehl das Element und gibt
es an das Dokument (ein Undo-Schritt).

Bedienung, für alle Befehle gleich:

* **Esc** bricht den Befehl ab.
* **Rechte Maustaste** nimmt den letzten Wert zurück; ist nichts mehr
  offen (z. B. nach einem fertigen Kreis), beendet sie den Befehl.
* Befehle, die Elemente brauchen (Verschieben, Drehen …), lassen sich wie in
  alphaCAM **zuerst** wählen: dann die Elemente anklicken und mit der rechten
  Maustaste (oder Enter) die Auswahl abschließen (:class:`GatherTool`).
* Zwischen den Klicks zeigt eine **Gummiband-Vorschau** das Ergebnis.

Diese Datei importiert bewusst kein Qt: Die Befehle lassen sich so ohne
Bildschirm testen. Die Zeichenfläche ruft nur ``click``, ``enter_text``,
``back``, ``cancel`` und ``preview`` auf.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field, replace
from typing import Any, Literal

from openmill.core.construct import polyline
from openmill.core.contours import contour_of
from openmill.core.coords import eval_number, parse_point
from openmill.core.document import Document
from openmill.core.entities import Arc, Entity, Line, Polyline
from openmill.core.selection import pick
from openmill.core.units import EPS, new_id
from openmill.core.vec import ORIGIN, Vec2
from openmill.ui import texts

StepKind = Literal["point", "number", "pick"]
Values = list[Any]
"""Bisherige Eingaben: Vec2 (Punkt), float (Zahl) oder Picked (Element)."""


@dataclass(frozen=True, slots=True)
class Picked:
    """Angeklicktes Element und die Stelle des Klicks."""

    entity: Entity
    at: Vec2


@dataclass
class ToolContext:
    """Was ein Befehl von außen braucht."""

    doc: Document
    layer: str
    """ID der aktuellen Ebene: dort landen neue Elemente."""
    pick_tol: float = 1.0
    """Fangradius beim Anklicken in mm (Zeichenfläche: 10 px umgerechnet)."""
    message: Callable[[str], None] = lambda _text: None
    """Meldung in der Statuszeile anzeigen."""
    rel_zero: Vec2 = ORIGIN
    """Relativer Nullpunkt (M3.2)."""
    rel_zero_locked: bool = False
    selection: list[str] = field(default_factory=list)
    """Beim Start ausgewählte Elemente (für Verschieben, Drehen …)."""
    keep_originals: bool = False
    """Boolesche Operationen: Originale behalten statt ersetzen."""
    corner_radius: float = 0.0
    """Boolesche Operationen: Ecken des Ergebnisses abrunden (0 = aus)."""
    scale_locked: bool = True
    """Skalieren: ein Faktor für beide Achsen (sonst erst X, dann Y)."""
    """Gesperrt: @-Eingaben beziehen sich immer auf ``rel_zero``, sonst auf den letzten Punkt."""


@dataclass(frozen=True, slots=True)
class Step:
    """Eine Eingabe des Befehls."""

    kind: StepKind
    prompt: str
    from_point: Callable[[Values, Vec2], float] | None = None
    """Nur bei Zahlen: Zahl aus einem Mausklick ableiten (z. B. Radius = Abstand)."""
    accept: Callable[[Entity], bool] | None = None
    """Nur bei Elementen: welche Elemente passen (z. B. nur Linien)."""
    integer: bool = False
    """Nur bei Zahlen: ganze Zahl verlangt."""
    rubber: bool = True
    """Gummiband vom letzten Punkt zum Mauszeiger zeigen (Skalieren: nein, Erik 25.12.)."""


@dataclass(frozen=True, slots=True)
class Edit:
    """Ergebnis eines Bearbeitungsbefehls: ``remove`` fällt weg, ``add`` kommt dazu.

    Ein Element in ``add`` darf die ID eines entfernten Elements behalten
    (z. B. nach Verschieben oder Trimmen).
    """

    remove: list[str]
    add: list[Entity]


Builder = Callable[[Values, str], "list[Entity] | Edit"]
"""Baut aus allen Werten und der Ebenen-ID die neuen Elemente (oder eine Änderung)."""


class Tool:
    """Grundklasse aller Befehle (auch Auswahl)."""

    title: str = ""

    def __init__(self, ctx: ToolContext) -> None:
        self.ctx = ctx

    def prompt(self) -> str:
        """Aufforderung für die Eingabezeile."""
        return ""

    def expects(self) -> StepKind | None:
        """Was als Nächstes erwartet wird."""
        return None

    @property
    def last_point(self) -> Vec2 | None:
        """Zuletzt eingegebener Punkt (Bezug für @-Eingaben und die Statuszeile)."""
        return None

    def click(self, p: Vec2) -> None:
        """Linke Maustaste an Weltpunkt ``p``."""

    def enter_text(self, text: str) -> None:
        """Text aus der Eingabezeile (Enter)."""

    def back(self) -> bool:
        """Rechte Maustaste: letzten Wert zurücknehmen. False = nichts mehr da."""
        return False

    def cancel(self) -> None:
        """Esc: alles verwerfen und von vorn beginnen."""

    def finish(self) -> None:
        """Enter ohne Eingabe (z. B. Konturzug beenden)."""

    def preview(self, cursor: Vec2) -> list[Entity]:
        """Gummiband-Vorschau bei Mausposition ``cursor``."""
        return []

    def preview_label(self, cursor: Vec2) -> tuple[Vec2, str] | None:
        """Text an der Vorschau (z. B. Drehwinkel), None = keiner."""
        return None

    # --- gemeinsame Hilfen ---------------------------------------------------
    def _relative_base(self) -> Vec2 | None:
        """Bezugspunkt für @-Eingaben (None = relativer Nullpunkt)."""
        return None if self.ctx.rel_zero_locked else self.last_point

    def _commit(self, new: list[Entity] | Edit) -> None:
        """Neue Elemente bzw. eine Änderung als ein Undo-Schritt ins Dokument."""
        doc = self.ctx.doc
        if isinstance(new, Edit):
            if not new.remove and not new.add:
                return
            with doc.transaction(self.title):
                if new.remove:
                    doc.replace(new.remove, new.add)
                else:
                    for e in new.add:
                        doc.add(e)
            self.ctx.message(texts.MSG_DONE.format(what=self.title))
            return
        if not new:
            return
        layer = doc.layer(self.ctx.layer)
        if layer.locked or not layer.visible:
            raise ValueError(texts.MSG_LAYER_LOCKED)
        with doc.transaction(self.title):
            for e in new:
                doc.add(e)
            closed = _close_chains(doc, [e.id for e in new if isinstance(e, (Line, Arc))])
        self.ctx.message(texts.MSG_CLOSED if closed else texts.MSG_CREATED.format(what=self.title))


def _close_chains(doc: Document, ids: list[str]) -> bool:
    """Schließt eine neue Linie eine Kette aus Linien/Bögen, wird daraus eine
    geschlossene Kontur (ein Element). Erik (25.12.): „Das gehört zusammen.“"""
    done = False
    for eid in ids:
        if eid not in {e.id for e in doc.entities}:
            continue
        found = contour_of(doc.entities, eid)
        if found is None:
            continue
        contour, sources = found
        parts = [doc.find(i) for i in sources]
        if len(parts) < 2 or not all(isinstance(p, (Line, Arc)) for p in parts):
            continue
        if len({p.layer for p in parts}) != 1:
            continue
        doc.replace(sources, [replace(contour, id=new_id(), layer=parts[0].layer)])
        done = True
    return done


class StepTool(Tool):
    """Befehl aus einer festen Folge von Eingaben (die meisten Zeichenbefehle)."""

    def __init__(
        self,
        ctx: ToolContext,
        title: str,
        steps: list[Step],
        build: Builder,
        keep: Callable[[Values, list[Entity]], Values] | None = None,
        finish_after: bool = False,
    ) -> None:
        super().__init__(ctx)
        self.title = title
        self.steps = steps
        self.build = build
        self.keep = keep
        """Welche Werte nach dem Erstellen stehen bleiben (z. B. Linie: Endpunkt)."""
        self.finish_after = finish_after
        """True: nach einmaliger Ausführung ist der Befehl fertig (z. B. Verschieben)."""
        self.done = False
        """Wird True, wenn ein Befehl mit ``finish_after`` ausgeführt wurde."""
        self.values: Values = []
        self._kept = 0
        """So viele Werte sind vom letzten Element stehen geblieben (z. B. Linienende)."""

    # --- Zustand -------------------------------------------------------------
    @property
    def step(self) -> Step:
        return self.steps[len(self.values)]

    def prompt(self) -> str:
        return self.step.prompt

    def expects(self) -> StepKind:
        return self.step.kind

    @property
    def last_point(self) -> Vec2 | None:
        for v in reversed(self.values):
            if isinstance(v, Vec2):
                return v
            if isinstance(v, Picked):
                return v.at
        return None

    # --- Eingaben ------------------------------------------------------------
    def click(self, p: Vec2) -> None:
        step = self.step
        if step.kind == "point":
            self._push(p)
        elif step.kind == "number":
            if step.from_point is None:
                self.ctx.message(texts.ERR_NEED_NUMBER)
                return
            try:
                value = step.from_point(self.values, p)
            except ValueError as exc:
                self.ctx.message(str(exc))
                return
            self._push(value)
        else:
            candidates = self.ctx.doc.selectable_entities()
            if step.accept is not None:
                candidates = [e for e in candidates if step.accept(e)]
            hit = pick(candidates, p, self.ctx.pick_tol)
            if hit is None:
                self.ctx.message(texts.ERR_NOTHING_PICKED)
                return
            self._push(Picked(hit, p))

    def enter_text(self, text: str) -> None:
        text = text.strip()
        if not text:
            self.finish()
            return
        step = self.step
        try:
            if step.kind == "point":
                self._push(parse_point(text, self._relative_base(), self.ctx.rel_zero))
            elif step.kind == "number":
                value = eval_number(text)
                if step.integer:
                    if abs(value - round(value)) > EPS:
                        raise ValueError(texts.ERR_WHOLE_NUMBER)
                    value = float(round(value))
                self._push(value)
            else:
                raise ValueError(texts.ERR_NEED_PICK)
        except ValueError as exc:
            self.ctx.message(str(exc))

    def back(self) -> bool:
        # Nur stehen gebliebene Werte (oder keine): rechte Maustaste beendet den Befehl
        if len(self.values) <= self._kept:
            self.values = []
            self._kept = 0
            return False
        self.values.pop()
        return True

    def cancel(self) -> None:
        self.values.clear()
        self._kept = 0

    # --- Vorschau ------------------------------------------------------------
    def _cursor_value(self, cursor: Vec2) -> Any:
        step = self.step
        if step.kind == "point":
            return cursor
        if step.kind == "number" and step.from_point is not None:
            try:
                return step.from_point(self.values, cursor)
            except (ValueError, ZeroDivisionError):
                return None
        return None

    def preview(self, cursor: Vec2) -> list[Entity]:
        value = self._cursor_value(cursor)
        if value is not None and len(self.values) + 1 == len(self.steps):
            try:
                built = self.build([*self.values, value], self.ctx.layer)
            except (ValueError, ZeroDivisionError, KeyError):
                return []
            return built.add if isinstance(built, Edit) else built
        # Zwischenschritt: Gummiband vom letzten Punkt zum Mauszeiger
        last = self.last_point
        if self.step.rubber and last is not None and last.distance_to(cursor) > EPS:
            return [Line("vorschau", self.ctx.layer, last, cursor)]
        return []

    # --- intern --------------------------------------------------------------
    def _push(self, value: Any) -> None:
        self.values.append(value)
        if len(self.values) < len(self.steps):
            return
        try:
            built = self.build(self.values, self.ctx.layer)
            self._commit(built)
        except (ValueError, KeyError) as exc:
            self.ctx.message(str(exc).strip("'\""))
            self.values.pop()  # letzte Eingabe war unpassend
            return
        created = built.add if isinstance(built, Edit) else built
        if self.finish_after:
            self.done = True
            self.values = []
            return
        self.values = self.keep(self.values, created) if self.keep else []
        self._kept = len(self.values)


class PolylineTool(Tool):
    """Konturzug: beliebig viele Punkte, ein einziges Element.

    Enter ohne Eingabe beendet offen; ein Klick auf den Anfangspunkt schließt.
    """

    def __init__(self, ctx: ToolContext, title: str) -> None:
        super().__init__(ctx)
        self.title = title
        self.points: list[Vec2] = []

    def prompt(self) -> str:
        return texts.P_POLY_NEXT if self.points else texts.P_FIRST_POINT

    def expects(self) -> StepKind:
        return "point"

    @property
    def last_point(self) -> Vec2 | None:
        return self.points[-1] if self.points else None

    def click(self, p: Vec2) -> None:
        self._add(p)

    def enter_text(self, text: str) -> None:
        if not text.strip():
            self.finish()
            return
        try:
            self._add(parse_point(text, self._relative_base(), self.ctx.rel_zero))
        except ValueError as exc:
            self.ctx.message(str(exc))

    def _add(self, p: Vec2) -> None:
        if len(self.points) >= 3 and p.distance_to(self.points[0]) <= self.ctx.pick_tol / 2:
            self._make(closed=True)
            return
        if self.points and p.distance_to(self.points[-1]) <= EPS:
            return  # gleicher Punkt doppelt
        self.points.append(p)

    def finish(self) -> None:
        if len(self.points) >= 2:
            self._make(closed=False)

    def _make(self, closed: bool) -> None:
        try:
            self._commit([polyline(self.points, self.ctx.layer, closed)])
        except ValueError as exc:
            self.ctx.message(str(exc))
            return
        self.points = []

    def back(self) -> bool:
        if not self.points:
            return False
        self.points.pop()
        return True

    def cancel(self) -> None:
        self.points = []

    def preview(self, cursor: Vec2) -> list[Entity]:
        if not self.points:
            return []
        pts = [*self.points, cursor]
        verts = tuple((p, 0.0) for p in pts)
        return [Polyline("vorschau", self.ctx.layer, verts, False)]


class GatherTool(Tool):
    """Elemente für einen Befehl einsammeln (alphaCAM: erst Befehl, dann Auswahl).

    Jeder Klick nimmt ein Element dazu (nochmal klicken: wieder weg). Rechte
    Maustaste oder Enter schließt die Auswahl ab und startet den eigentlichen
    Befehl über ``done``.
    """

    def __init__(self, ctx: ToolContext, title: str, chosen: Callable[[], set[str]],
                 toggle: Callable[[str], None], done: Callable[[], None]) -> None:
        super().__init__(ctx)
        self.title = title
        self.chosen = chosen
        self._toggle = toggle
        self._done = done

    def prompt(self) -> str:
        return texts.P_GATHER.format(count=len(self.chosen()))

    def expects(self) -> StepKind:
        return "pick"

    def click(self, p: Vec2) -> None:
        hit = pick(self.ctx.doc.selectable_entities(), p, self.ctx.pick_tol)
        if hit is None:
            self.ctx.message(texts.ERR_NOTHING_PICKED)
            return
        self._toggle(hit.id)

    def enter_text(self, text: str) -> None:
        if not text.strip():
            self.finish()
        else:
            self.ctx.message(texts.ERR_NEED_PICK)

    def finish(self) -> None:
        if self.chosen():
            self._done()
        else:
            self.ctx.message(texts.P_GATHER.format(count=0))

    def back(self) -> bool:
        if not self.chosen():
            return False  # nichts gewählt: Befehl abbrechen
        self._done()
        return True


class PickTool(Tool):
    """Elemente einzeln anklicken, jeder Klick ruft ``on_pick`` (z. B. Frässeite).

    Rechte Maustaste oder Esc beendet und ruft ``on_end``.
    """

    def __init__(self, ctx: ToolContext, title: str, prompt: str,
                 on_pick: Callable[[str], None], on_end: Callable[[], object]) -> None:
        super().__init__(ctx)
        self.title = title
        self._prompt = prompt
        self._on_pick = on_pick
        self._on_end = on_end

    def prompt(self) -> str:
        return self._prompt

    def expects(self) -> StepKind:
        return "pick"

    def click(self, p: Vec2) -> None:
        hit = pick(self.ctx.doc.selectable_entities(), p, self.ctx.pick_tol)
        if hit is None:
            self.ctx.message(texts.ERR_NOTHING_PICKED)
            return
        self._on_pick(hit.id)

    def enter_text(self, text: str) -> None:
        if text.strip():
            self.ctx.message(texts.ERR_NEED_PICK)

    def back(self) -> bool:
        self._on_end()
        return False

    def cancel(self) -> None:
        self._on_end()


@dataclass(frozen=True, slots=True)
class ToolSpec:
    """Eintrag im Werkzeugmenü."""

    key: str
    """Kurzname, stabil (für Tests und spätere Tastenbelegung)."""
    group: str
    title: str
    make: Callable[[ToolContext], Tool]
    needs_selection: bool = False
    """True: arbeitet mit der vorher getroffenen Auswahl (z. B. Verschieben)."""
    instant: bool = False
    """True: wird sofort ausgeführt, ohne weitere Eingaben (z. B. Verbinden)."""
