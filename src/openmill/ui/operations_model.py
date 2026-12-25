"""Bearbeitungen des Projekts und ihre berechneten Fräsbahnen (M7.4).

Die Bearbeitungen stehen in ``project.operations`` (Reihenfolge = Liste).
Die Fräsbahnen werden nicht gespeichert, sondern bei Bedarf berechnet. Jede
Bahn trägt die Signatur ihrer Eingaben; stimmt sie nicht mehr, ist die Bahn
„veraltet“ und „Update“ rechnet sie neu.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace

from PySide6.QtCore import QObject, Signal

from openmill.cam.compute import compute_operation, signature
from openmill.cam.machine import Machine
from openmill.cam.operations import Operation
from openmill.cam.order import order_operations
from openmill.cam.templates import Template, apply_template
from openmill.cam.toolpath import Toolpath
from openmill.cam.tools import CuttingData, Material, Tool, compute_cutting
from openmill.core.units import new_id
from openmill.io.project_file import Project
from openmill.ui import texts
from openmill.ui.data_store import DataStore

STATE_OK, STATE_STALE, STATE_NEW, STATE_MISSING = "ok", "stale", "new", "missing"


class OperationsModel(QObject):
    """Verwaltet Bearbeitungen und Fräsbahnen."""

    changed = Signal()
    """Liste, Einstellungen oder Bahnen haben sich geändert."""
    modified = Signal()
    """Etwas, das in der Projektdatei steht, hat sich geändert."""

    def __init__(self, project: Project, store: DataStore, machine: Callable[[], Machine],
                 parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.project = project
        self.store = store
        self._machine = machine
        self.paths: dict[str, Toolpath] = {}

    # --- Zugriff ---------------------------------------------------------------------
    @property
    def ops(self) -> list[Operation]:
        return self.project.operations

    def set_project(self, project: Project) -> None:
        self.project = project
        self.paths = {}
        self.changed.emit()

    def find(self, op_id: str) -> Operation | None:
        return next((o for o in self.ops if o.id == op_id), None)

    def tool(self, op: Operation) -> Tool | None:
        return self.store.tools.get(op.tool)

    def machine(self) -> Machine:
        return self._machine()

    def cutting(self, tool: Tool) -> CuttingData:
        material = self.store.material(self.project.stock.material) or Material("MDF", 350, 0.3)
        c = compute_cutting(tool, material, self.machine().max_rpm)
        limit = self.machine().max_feed
        if limit > 0 and c.feed_xy > limit:
            # Erik (Video 22.12.): nicht schneller fahren, als die Maschine kann
            c = replace(c, feed_xy=float(limit), feed_z=min(c.feed_z, float(limit)))
        return c

    def missing(self, op: Operation) -> bool:
        """Alle Konturen der Bearbeitung sind gelöscht (Rückgängig holt sie zurück)."""
        ids = {e.id for e in self.project.document.entities}
        return not any(g in ids for g in op.geometry)

    def state(self, op: Operation) -> str:
        """``ok``, ``stale`` (Eingaben geändert), ``new`` (nie berechnet) oder ``missing``."""
        if self.missing(op):
            return STATE_MISSING
        path = self.paths.get(op.id)
        tool = self.tool(op)
        if path is None or tool is None:
            return STATE_NEW
        sig = signature(op, self.project.document, tool, self.project.stock, self.cutting(tool))
        return STATE_OK if sig == path.signature else STATE_STALE

    def warnings(self, op: Operation) -> list[str]:
        path = self.paths.get(op.id)
        if self.tool(op) is None:
            return [texts.OP_TOOL_MISSING.format(id=op.tool)]
        return list(path.warnings) if path else []

    def next_name(self, kind: str) -> str:
        label = texts.OP_TYPE_NAMES[kind]
        names = {o.name for o in self.ops}
        n = 1
        while texts.OP_DEFAULT_NAME.format(kind=label, n=n) in names:
            n += 1
        return texts.OP_DEFAULT_NAME.format(kind=label, n=n)

    # --- Ändern ----------------------------------------------------------------------
    def add(self, op: Operation) -> Operation:
        self.ops.append(op)
        self.compute(op.id)
        self.modified.emit()
        return op

    def new(self, kind: str, geometry: list[str], tool_id: str | None = None) -> Operation:
        """Neue Bearbeitung mit sinnvollen Vorgaben."""
        tool = tool_id or next(iter(self.store.tools), "T01")
        depth = -min(self.project.stock.size[2], 10.0)
        op = Operation(
            id=new_id(), name=self.next_name(kind), type=kind, tool=tool,
            geometry=tuple(geometry), depth=depth,
            direction="conventional",  # Erik (Video 22.12.): Gegenlauf als Vorgabe
            stepdown=min(abs(depth), self.store.tools[tool].max_stepdown)
            if tool in self.store.tools else abs(depth),
        )
        return self.add(self.with_tool_side(op))

    def with_tool_side(self, op: Operation) -> Operation:
        """Kontur: festgelegte Frässeite der Geometrie übernehmen (NC-Pfade → Frässeite)."""
        if op.type != "profile":
            return op
        doc = self.project.document
        found = {doc.tool_side_of(g) for g in op.geometry}
        if len(found) != 1 or None in found:
            return op
        side, direction = next(iter(found))  # type: ignore[misc]
        return replace(op, side=side, direction=direction)

    def from_template(self, template: Template,
                      geometry: list[str]) -> tuple[list[Operation], list[float]]:
        """Bearbeitungen aus einer Fräs-Vorlage anlegen und berechnen.

        Gibt die neuen Bearbeitungen und die Durchmesser ohne passendes Werkzeug zurück.
        """
        ops, missing = apply_template(template, geometry, self.store.tools.values(), new_id)
        ops = [self.with_tool_side(op) for op in ops]
        for op in ops:
            self.ops.append(op)
            self.compute(op.id)
        if ops:
            self.modified.emit()
        return ops, missing

    def update(self, op: Operation) -> None:
        """Geänderte Bearbeitung übernehmen und neu berechnen."""
        for k, old in enumerate(self.ops):
            if old.id == op.id:
                self.ops[k] = op
        self.compute(op.id)
        self.modified.emit()

    def remove(self, op_id: str) -> None:
        self.project.operations[:] = [o for o in self.ops if o.id != op_id]
        self.paths.pop(op_id, None)
        self.modified.emit()
        self.changed.emit()

    def copy(self, op_id: str) -> Operation | None:
        op = self.find(op_id)
        if op is None:
            return None
        dup = replace(op, id=new_id(), name=texts.OP_COPY_NAME.format(name=op.name))
        index = self.ops.index(op) + 1
        self.ops.insert(index, dup)
        self.compute(dup.id)
        self.modified.emit()
        return dup

    def set_enabled(self, op_id: str, enabled: bool) -> None:
        op = self.find(op_id)
        if op is not None and op.enabled != enabled:
            self.update(replace(op, enabled=enabled))

    def move(self, op_id: str, delta: int) -> None:
        """Um ``delta`` Plätze verschieben (−1 = nach oben)."""
        op = self.find(op_id)
        if op is None:
            return
        k = self.ops.index(op)
        j = max(0, min(len(self.ops) - 1, k + delta))
        if j != k:
            self.ops.insert(j, self.ops.pop(k))
            self.modified.emit()
            self.changed.emit()

    def auto_order(self) -> None:
        """Reihenfolge nach M7.5 (Werkzeug, innen vor außen)."""
        new = order_operations(self.ops)
        if [o.id for o in new] != [o.id for o in self.ops]:
            self.project.operations[:] = new
            self.modified.emit()
            self.changed.emit()

    # --- Rechnen ---------------------------------------------------------------------
    def compute(self, op_id: str) -> Toolpath | None:
        op = self.find(op_id)
        if op is None:
            return None
        tool = self.tool(op)
        if tool is None:
            self.paths.pop(op_id, None)
            self.changed.emit()
            return None
        path = compute_operation(op, self.project.document, tool, self.project.stock,
                                 self.cutting(tool))
        self.paths[op_id] = path
        self.changed.emit()
        return path

    def compute_stale(self) -> None:
        """Alle veralteten und nie berechneten Bahnen neu berechnen."""
        for op in list(self.ops):
            if self.state(op) in (STATE_STALE, STATE_NEW):
                self.compute(op.id)

    def program_paths(self) -> list[Toolpath]:
        """Bahnen aller eingeschalteten Bearbeitungen in Listenreihenfolge (für den G-Code)."""
        self.compute_stale()
        return [self.paths[o.id] for o in self.ops
                if o.enabled and o.id in self.paths and not self.missing(o)]

    def visible_paths(self) -> list[Toolpath]:
        """Bahnen zum Anzeigen (eingeschaltete, berechnete, Kontur noch vorhanden)."""
        return [self.paths[o.id] for o in self.ops
                if o.enabled and o.id in self.paths and not self.missing(o)]
