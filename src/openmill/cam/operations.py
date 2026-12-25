"""Bearbeitungen (M7): Kontur (profile) und Tasche (pocket) als Daten.

Eine Bearbeitung merkt sich, *welche* Elemente sie fräst (``geometry`` =
Element-IDs), mit welchem Werkzeug und wie. Die Fräsbahn selbst wird daraus
berechnet (:mod:`openmill.cam.profile`, :mod:`openmill.cam.pocket`) und nicht
gespeichert.

Z-Werte sind absolut: Oberseite des Rohteils = 0, ``depth`` ist negativ.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from openmill.cam.datafiles import DataFileError

OP_TYPES = ("profile", "pocket")
SIDES = ("outside", "inside", "on", "left", "right")
DIRECTIONS = ("climb", "conventional")
ENTRY_TYPES = ("plunge", "ramp", "helix")
LEAD_TYPES = ("none", "arc", "tangent", "perpendicular")


@dataclass(frozen=True, slots=True)
class Entry:
    """Eintauchen ins Material: senkrecht, Rampe oder Helix."""

    type: str = "helix"
    radius: float = 3.0
    """Helix-Radius in mm (Bahn der Werkzeugmitte)."""
    angle: float = 3.0
    """Steigungswinkel in Grad (Rampe und Helix)."""


@dataclass(frozen=True, slots=True)
class Lead:
    """Anfahren/Abfahren an die Kontur."""

    type: str = "arc"
    radius: float = 2.0
    """Radius (Bogen) bzw. Länge (gerade) in mm."""


@dataclass(frozen=True, slots=True)
class Tabs:
    """Haftstellen: Stege, die das Teil beim Durchfräsen festhalten."""

    count: int = 0
    width: float = 6.0
    """Breite des Stegs in mm (ohne Werkzeugdurchmesser)."""
    height: float = 2.0
    """Höhe des Stegs über der Endtiefe in mm."""


@dataclass(frozen=True, slots=True)
class Operation:
    """Kontur- oder Taschenbearbeitung."""

    id: str
    name: str
    type: str = "profile"
    tool: str = "T01"
    geometry: tuple[str, ...] = ()
    enabled: bool = True
    depth: float = -5.0
    stepdown: float = 5.0
    stock_to_leave: float = 0.0
    direction: str = "climb"
    # nur Kontur
    side: str = "outside"
    lead_in: Lead = field(default_factory=Lead)
    tabs: Tabs = field(default_factory=Tabs)
    # nur Tasche
    stepover_pct: float = 40.0
    """Bahnabstand in Prozent des Werkzeugdurchmessers."""
    entry: Entry = field(default_factory=Entry)
    # Höhen
    clearance: float = 3.0
    """Annäherungshöhe über der Oberseite (Eilgang bis hier, dann Vorschub)."""
    safe_z: float = 10.0
    """Sichere Höhe für Eilgänge zwischen den Konturen."""

    def problems(self) -> list[str]:
        """Unsinnige Eingaben als deutsche Meldungen."""
        p: list[str] = []
        if self.type not in OP_TYPES:
            p.append(f"Unbekannte Bearbeitungsart „{self.type}“.")
        if not self.geometry:
            p.append("Keine Kontur gewählt.")
        if self.depth >= 0:
            p.append("Die Tiefe muss unter der Oberseite liegen (negativ, z. B. -12).")
        if self.stepdown <= 0:
            p.append("Die Zustellung muss größer als 0 sein.")
        if self.type == "pocket" and not 1 <= self.stepover_pct <= 100:
            p.append("Der Bahnabstand muss zwischen 1 und 100 % liegen.")
        if self.safe_z < self.clearance:
            p.append("Die sichere Höhe muss über der Annäherungshöhe liegen.")
        if self.type == "profile" and self.tabs.count > 0 and self.tabs.height <= 0:
            p.append("Haftstellen brauchen eine Höhe größer als 0.")
        return p


PocketOp = Operation
"""Signaturen der Spezifikation: Tasche und Kontur teilen sich eine Klasse."""
ProfileOp = Operation


# ---------------------------------------------------------------------------
# JSON
# ---------------------------------------------------------------------------
def _n(v: float) -> float | int:
    return int(v) if float(v).is_integer() else v


def op_to_dict(op: Operation) -> dict[str, Any]:
    """Bearbeitung als JSON-Objekt (Feldreihenfolge wie in der Spezifikation)."""
    d: dict[str, Any] = {
        "id": op.id,
        "name": op.name,
        "enabled": op.enabled,
        "type": op.type,
        "tool": op.tool,
        "geometry": list(op.geometry),
    }
    if op.type == "profile":
        d["side"] = op.side
    d["depth"] = op.depth
    d["stepdown"] = op.stepdown
    if op.type == "pocket":
        d["stepover_pct"] = _n(op.stepover_pct)
    d["stock_to_leave"] = op.stock_to_leave
    d["direction"] = op.direction
    if op.type == "pocket":
        d["entry"] = {"type": op.entry.type, "radius": _n(op.entry.radius),
                      "angle": _n(op.entry.angle)}
    else:
        d["lead_in"] = {"type": op.lead_in.type, "radius": _n(op.lead_in.radius)}
        d["tabs"] = {"count": op.tabs.count, "width": _n(op.tabs.width),
                     "height": _n(op.tabs.height)}
    d["clearance"] = _n(op.clearance)
    d["safe_z"] = _n(op.safe_z)
    return d


def op_from_dict(d: dict[str, Any]) -> Operation:
    """Bearbeitung aus JSON-Objekt; fehlende Felder bekommen Standardwerte."""
    base = Operation(id="", name="")
    try:
        entry = d.get("entry") or {}
        lead = d.get("lead_in") or {}
        tabs = d.get("tabs") or {}
        if isinstance(tabs, list):  # Spezifikation: [] = keine Haftstellen
            tabs = {}
        op = Operation(
            id=str(d["id"]),
            name=str(d.get("name", "")),
            type=str(d.get("type", base.type)),
            tool=str(d.get("tool", base.tool)),
            geometry=tuple(str(g) for g in d.get("geometry", [])),
            enabled=bool(d.get("enabled", True)),
            depth=float(d.get("depth", base.depth)),
            stepdown=float(d.get("stepdown", base.stepdown)),
            stock_to_leave=float(d.get("stock_to_leave", 0.0)),
            direction=str(d.get("direction", base.direction)),
            side=str(d.get("side", base.side)),
            lead_in=Lead(str(lead.get("type", base.lead_in.type)),
                         float(lead.get("radius", base.lead_in.radius))),
            tabs=Tabs(int(tabs.get("count", 0)), float(tabs.get("width", base.tabs.width)),
                      float(tabs.get("height", base.tabs.height))),
            stepover_pct=float(d.get("stepover_pct", base.stepover_pct)),
            entry=Entry(str(entry.get("type", base.entry.type)),
                        float(entry.get("radius", base.entry.radius)),
                        float(entry.get("angle", base.entry.angle))),
            clearance=float(d.get("clearance", base.clearance)),
            safe_z=float(d.get("safe_z", base.safe_z)),
        )
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        raise DataFileError(f"Bearbeitung unvollständig oder fehlerhaft ({exc}): {d}") from None
    if op.type not in OP_TYPES:
        raise DataFileError(f"Unbekannte Bearbeitungsart „{op.type}“.")
    return op
