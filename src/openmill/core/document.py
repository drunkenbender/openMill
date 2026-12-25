"""Dokument: Ebenen, Elemente und Undo/Redo.

Undo/Redo arbeitet mit Zuständen statt mit Befehlsobjekten: Vor jeder Änderung
wird der bisherige Zustand (Ebenen + Elemente) auf den Undo-Stapel gelegt.
Weil alle Elemente unveränderlich sind, ist das billig – es werden nur
Verweise kopiert, keine Geometrie. Dadurch stellt Undo den Ausgangszustand
garantiert *exakt* wieder her.

Mehrere Schritte (z. B. „Verschieben“ vieler Elemente) lassen sich mit
``with doc.transaction("Verschieben"):`` zu einem Undo-Schritt bündeln.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, replace

from openmill.core.entities import Entity
from openmill.core.signal import Signal

MAX_UNDO = 200
"""So viele Schritte lassen sich höchstens rückgängig machen."""


@dataclass(frozen=True, slots=True)
class Layer:
    """Zeichenebene.

    ``construction=True`` kennzeichnet eine Hilfslinien-Ebene: Ihre Elemente
    werden nie gefräst.
    """

    id: str
    name: str
    visible: bool = True
    locked: bool = False
    construction: bool = False


@dataclass(frozen=True, slots=True)
class DocState:
    """Vollständiger, unveränderlicher Inhalt eines Dokuments."""

    layers: tuple[Layer, ...]
    entities: tuple[Entity, ...]
    depths: tuple[tuple[str, float], ...] = ()
    """Tiefe je Element in mm (Z-Ausdehnung für die 3D-Ansicht, Erik 25.12.)."""
    tool_sides: tuple[tuple[str, str, str], ...] = ()
    """Frässeite je Element: (ID, Seite, Fräsrichtung) wie in Bearbeitungen
    (Seite outside/inside/on/left/right, Richtung climb/conventional)."""


@dataclass(frozen=True, slots=True)
class _UndoStep:
    name: str
    before: DocState


DEFAULT_LAYERS: tuple[Layer, ...] = (
    Layer("L1", "Konturen"),
    Layer("L2", "Hilfslinien", construction=True),
)


def _clean(depths: dict[str, float], entities: Iterable[Entity]) -> tuple[tuple[str, float], ...]:
    """Tiefen nur für vorhandene Elemente, in fester Reihenfolge."""
    ids = {e.id for e in entities}
    return tuple(sorted((k, v) for k, v in depths.items() if k in ids))


class Document:
    """Zeichnung mit Ebenen und Elementen.

    Jede Änderung ist rückgängig machbar und löst das Signal ``changed`` aus.
    """

    def __init__(self, layers: tuple[Layer, ...] = DEFAULT_LAYERS) -> None:
        if not layers:
            raise ValueError("Ein Dokument braucht mindestens eine Ebene.")
        self._state = DocState(tuple(layers), ())
        self._undo: list[_UndoStep] = []
        self._redo: list[_UndoStep] = []
        self._tx_depth = 0
        self._tx_before: DocState | None = None
        self._tx_name = ""
        self.changed = Signal()
        """Wird nach jeder Änderung, jedem Undo und Redo ausgelöst."""

    # --- Lesen -------------------------------------------------------------
    @property
    def state(self) -> DocState:
        """Aktueller Inhalt (unveränderlich)."""
        return self._state

    @property
    def entities(self) -> tuple[Entity, ...]:
        """Alle Elemente in Zeichenreihenfolge."""
        return self._state.entities

    @property
    def layers(self) -> tuple[Layer, ...]:
        """Alle Ebenen."""
        return self._state.layers

    def find(self, id: str) -> Entity:
        """Element mit der ID ``id``. Unbekannte ID löst KeyError aus."""
        for e in self._state.entities:
            if e.id == id:
                return e
        raise KeyError(f"Element {id!r} gibt es nicht.")

    def layer(self, id: str) -> Layer:
        """Ebene mit der ID ``id``. Unbekannte ID löst KeyError aus."""
        for layer in self._state.layers:
            if layer.id == id:
                return layer
        raise KeyError(f"Ebene {id!r} gibt es nicht.")

    def entities_on(self, layer_id: str) -> list[Entity]:
        """Alle Elemente einer Ebene."""
        return [e for e in self._state.entities if e.layer == layer_id]

    def selectable_entities(self) -> list[Entity]:
        """Elemente, die man anklicken darf: Ebene sichtbar und nicht gesperrt."""
        ok = {layer.id for layer in self.layers if layer.visible and not layer.locked}
        return [e for e in self._state.entities if e.layer in ok]

    def visible_entities(self) -> list[Entity]:
        """Elemente auf sichtbaren Ebenen (für die Zeichenfläche)."""
        ok = {layer.id for layer in self.layers if layer.visible}
        return [e for e in self._state.entities if e.layer in ok]

    def cam_entities(self) -> list[Entity]:
        """Elemente, die gefräst werden dürfen: alles außer Hilfslinien-Ebenen."""
        ok = {layer.id for layer in self.layers if not layer.construction}
        return [e for e in self._state.entities if e.layer in ok]

    def depth_of(self, id: str) -> float | None:
        """Tiefe des Elements in mm (positiv), None = keine festgelegt."""
        for key, value in self._state.depths:
            if key == id:
                return value
        return None

    def set_depth(self, ids: list[str], depth: float | None) -> None:
        """Tiefe (Z-Ausdehnung) für Elemente festlegen; None oder 0 entfernt sie."""
        self._check_ids(ids)
        depths = dict(self._state.depths)
        for i in ids:
            if depth is None or depth <= 0:
                depths.pop(i, None)
            else:
                depths[i] = float(depth)
        self._commit("Tiefe", replace(self._state, depths=_clean(depths, self.entities)))

    def tool_side_of(self, id: str) -> tuple[str, str] | None:
        """Frässeite und Fräsrichtung des Elements, None = nicht festgelegt."""
        for key, side, direction in self._state.tool_sides:
            if key == id:
                return side, direction
        return None

    def set_tool_side(self, ids: list[str], side: str | None, direction: str = "climb") -> None:
        """Frässeite festlegen (alphaCAM „Werkzeug Orientierung“); None entfernt sie."""
        self._check_ids(ids)
        sides = {k: (a, b) for k, a, b in self._state.tool_sides}
        for i in ids:
            if side is None:
                sides.pop(i, None)
            else:
                sides[i] = (side, direction)
        known = {e.id for e in self.entities}
        self._commit("Frässeite", replace(self._state, tool_sides=tuple(
            sorted((k, a, b) for k, (a, b) in sides.items() if k in known))))

    # --- Elemente ändern ---------------------------------------------------
    def add(self, e: Entity) -> None:
        """Element hinzufügen."""
        self._check_new([e], ignore=set())
        self._commit("Hinzufügen", replace(self._state, entities=(*self.entities, e)))

    def remove(self, ids: list[str]) -> None:
        """Elemente löschen."""
        drop = self._check_ids(ids)
        kept = tuple(e for e in self.entities if e.id not in drop)
        self._commit("Löschen", replace(self._state, entities=kept))

    def replace(self, old_ids: list[str], new: list[Entity]) -> None:
        """Elemente ersetzen (z. B. nach Trimmen oder Verschieben).

        Die neuen Elemente stehen an der Stelle des ersten ersetzten Elements.
        Ein neues Element darf die ID eines ersetzten Elements behalten.
        """
        drop = self._check_ids(old_ids)
        self._check_new(new, ignore=drop)
        result: list[Entity] = []
        inserted = False
        for e in self.entities:
            if e.id in drop:
                if not inserted:
                    result.extend(new)
                    inserted = True
            else:
                result.append(e)
        if not inserted:
            result.extend(new)
        # Tiefe übernehmen: Hatten alle ersetzten Elemente dieselbe Tiefe,
        # bekommen die neuen sie auch (Verschieben, Trimmen, Vereinigen …).
        depths = dict(self._state.depths)
        old = {depths[i] for i in drop if i in depths}
        if len(old) == 1 and len([i for i in drop if i in depths]) == len(drop):
            value = old.pop()
            for e in new:
                depths.setdefault(e.id, value)
        sides = {k: (a, b) for k, a, b in self._state.tool_sides}
        old_sides = {sides[i] for i in drop if i in sides}
        if len(old_sides) == 1 and all(i in sides for i in drop):
            value_s = old_sides.pop()
            for e in new:
                sides.setdefault(e.id, value_s)
        ids = {e.id for e in result}
        self._commit("Ändern", replace(
            self._state, entities=tuple(result), depths=_clean(depths, result),
            tool_sides=tuple(sorted((k, a, b) for k, (a, b) in sides.items() if k in ids))))

    # --- Ebenen ändern -----------------------------------------------------
    def add_layer(self, layer: Layer) -> None:
        """Neue Ebene anlegen."""
        if any(existing.id == layer.id for existing in self.layers):
            raise ValueError(f"Ebene {layer.id!r} gibt es schon.")
        self._commit("Ebene anlegen", replace(self._state, layers=(*self.layers, layer)))

    def update_layer(self, layer: Layer) -> None:
        """Ebene mit gleicher ID ersetzen (Name, sichtbar, gesperrt, Hilfslinien)."""
        self.layer(layer.id)  # prüft, ob es sie gibt
        layers = tuple(layer if old.id == layer.id else old for old in self.layers)
        self._commit("Ebene ändern", replace(self._state, layers=layers))

    def remove_layer(self, id: str) -> None:
        """Leere Ebene löschen. Die letzte Ebene bleibt immer erhalten."""
        self.layer(id)
        if self.entities_on(id):
            raise ValueError("Die Ebene enthält noch Elemente und kann nicht gelöscht werden.")
        if len(self.layers) == 1:
            raise ValueError("Die letzte Ebene kann nicht gelöscht werden.")
        layers = tuple(layer for layer in self.layers if layer.id != id)
        self._commit("Ebene löschen", replace(self._state, layers=layers))

    def rename_layer(self, id: str, name: str) -> None:
        """Ebene umbenennen."""
        self.update_layer(replace(self.layer(id), name=name))

    # --- Undo / Redo -------------------------------------------------------
    def can_undo(self) -> bool:
        """Gibt es einen Schritt zum Rückgängigmachen?"""
        return bool(self._undo)

    def can_redo(self) -> bool:
        """Gibt es einen Schritt zum Wiederholen?"""
        return bool(self._redo)

    def undo_name(self) -> str:
        """Name des nächsten Undo-Schritts, z. B. für das Menü („Rückgängig: Löschen“)."""
        return self._undo[-1].name if self._undo else ""

    def undo(self) -> None:
        """Letzte Änderung zurücknehmen. Ohne Schritt passiert nichts."""
        if self._tx_depth:
            raise RuntimeError("Undo ist während einer Transaktion nicht erlaubt.")
        if not self._undo:
            return
        step = self._undo.pop()
        self._redo.append(_UndoStep(step.name, self._state))
        self._state = step.before
        self.changed.emit()

    def redo(self) -> None:
        """Zurückgenommene Änderung wiederholen. Ohne Schritt passiert nichts."""
        if self._tx_depth:
            raise RuntimeError("Redo ist während einer Transaktion nicht erlaubt.")
        if not self._redo:
            return
        step = self._redo.pop()
        self._undo.append(_UndoStep(step.name, self._state))
        self._state = step.before
        self.changed.emit()

    @contextmanager
    def transaction(self, name: str) -> Iterator[None]:
        """Bündelt alle Änderungen im ``with``-Block zu einem Undo-Schritt.

        Tritt im Block ein Fehler auf, wird der Zustand vor dem Block
        wiederhergestellt und der Fehler weitergereicht.
        """
        if self._tx_depth == 0:
            self._tx_before = self._state
            self._tx_name = name
        self._tx_depth += 1
        try:
            yield
        except BaseException:
            self._tx_depth -= 1
            if self._tx_depth == 0 and self._tx_before is not None:
                self._state = self._tx_before
                self._tx_before = None
                self.changed.emit()
            raise
        self._tx_depth -= 1
        if self._tx_depth == 0 and self._tx_before is not None:
            before, self._tx_before = self._tx_before, None
            if before != self._state:
                self._push_undo(_UndoStep(self._tx_name, before))

    def reset(self, state: DocState) -> None:
        """Inhalt komplett setzen (z. B. nach dem Laden) und Verlauf löschen."""
        if not state.layers:
            raise ValueError("Ein Dokument braucht mindestens eine Ebene.")
        self._state = state
        self._undo.clear()
        self._redo.clear()
        self.changed.emit()

    # --- intern ------------------------------------------------------------
    def _commit(self, name: str, new_state: DocState) -> None:
        before = self._state
        self._state = new_state
        if self._tx_depth == 0:
            self._push_undo(_UndoStep(name, before))
        self.changed.emit()

    def _push_undo(self, step: _UndoStep) -> None:
        self._undo.append(step)
        del self._undo[:-MAX_UNDO]
        self._redo.clear()

    def _check_ids(self, ids: list[str]) -> set[str]:
        known = {e.id for e in self.entities}
        missing = [i for i in ids if i not in known]
        if missing:
            raise KeyError(f"Element(e) nicht gefunden: {', '.join(missing)}")
        return set(ids)

    def _check_new(self, new: list[Entity], ignore: set[str]) -> None:
        taken = {e.id for e in self.entities} - ignore
        layer_ids = {layer.id for layer in self.layers}
        seen: set[str] = set()
        for e in new:
            if e.id in taken or e.id in seen:
                raise ValueError(f"Die Element-ID {e.id!r} ist schon vergeben.")
            if e.layer not in layer_ids:
                raise ValueError(f"Die Ebene {e.layer!r} gibt es nicht.")
            seen.add(e.id)
