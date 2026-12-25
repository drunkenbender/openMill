"""Fräs-Vorlagen: gespeicherte Bearbeitungen zum Wiederverwenden.

Wie die „Styles“ in alphaCAM (in der Werkstatt der Ordner „Wkz-Matten“):
Eine Vorlage wie „Schlichten D06 T07“ enthält einen oder mehrere Schritte
(z. B. erst Tasche schruppen, dann Wände schlichten) mit allen Einstellungen
außer den Konturen. Kontur anklicken, Vorlage doppelklicken, fertig.

Das Werkzeug wird über den **Durchmesser** gesucht (so heißen auch die
Vorlagen: D06 = 6 mm), damit eine Vorlage weiter passt, wenn sich die
Werkzeugnummer ändert. Gibt es mehrere passende Werkzeuge, gewinnt das mit
der kleinsten Nummer.

Datei im Benutzerordner: ``templates.json``.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from openmill.cam.datafiles import (
    FORMAT_VERSION,
    DataFileError,
    check_version,
    read_json,
    write_json,
)
from openmill.cam.operations import Operation, op_from_dict, op_to_dict
from openmill.cam.tools import Tool

_DROP = ("id", "geometry", "tool", "enabled")
"""Felder einer Bearbeitung, die nicht in die Vorlage gehören."""


@dataclass(frozen=True, slots=True)
class TemplateStep:
    """Ein Schritt einer Vorlage: Bearbeitung ohne Konturen, Werkzeug per Durchmesser."""

    tool_diameter: float
    op: Operation
    """Einstellungen (``id``, ``geometry`` und ``tool`` werden beim Anwenden gesetzt)."""


@dataclass(frozen=True, slots=True)
class Template:
    """Fräs-Vorlage mit Name, Gruppe (Ordner in der Liste) und Schritten."""

    name: str
    group: str
    steps: tuple[TemplateStep, ...]

    def describe(self) -> str:
        """Kurzbeschreibung für den Tooltip."""
        parts = []
        for s in self.steps:
            kind = "Tasche" if s.op.type == "pocket" else "Kontur"
            parts.append(
                f"{kind} Ø{s.tool_diameter:g}, Tiefe {s.op.depth:g} mm, "
                f"Aufmaß {s.op.stock_to_leave:g} mm"
            )
        return "\n".join(parts)


def find_tool(tools: Iterable[Tool], diameter: float) -> Tool | None:
    """Werkzeug mit passendem Durchmesser (kleinste Nummer), sonst None."""
    hits = [t for t in tools if abs(t.diameter - diameter) < 1e-6]
    return min(hits, key=lambda t: (t.number, t.id)) if hits else None


def apply_template(
    template: Template, geometry: Iterable[str], tools: Iterable[Tool], new_id: Any,
) -> tuple[list[Operation], list[float]]:
    """Bearbeitungen aus der Vorlage für die gegebenen Konturen.

    Gibt die neuen Bearbeitungen und die Durchmesser zurück, für die kein
    Werkzeug gefunden wurde (diese Schritte werden ausgelassen).
    """
    tool_list = list(tools)
    geo = tuple(geometry)
    ops: list[Operation] = []
    missing: list[float] = []
    for step in template.steps:
        tool = find_tool(tool_list, step.tool_diameter)
        if tool is None:
            missing.append(step.tool_diameter)
            continue
        stepdown = min(step.op.stepdown, tool.max_stepdown, abs(step.op.depth))
        ops.append(replace(step.op, id=new_id(), tool=tool.id, geometry=geo,
                           stepdown=stepdown, enabled=True))
    return ops, missing


def template_from_ops(name: str, group: str, ops: Iterable[Operation],
                      tools: dict[str, Tool]) -> Template:
    """Neue Vorlage aus vorhandenen Bearbeitungen (Werkzeug → Durchmesser)."""
    steps = []
    for op in ops:
        tool = tools.get(op.tool)
        if tool is None:
            raise DataFileError(f"Werkzeug {op.tool} fehlt in der Werkzeugbibliothek.")
        steps.append(TemplateStep(tool.diameter, replace(op, id="", geometry=(), tool="")))
    if not steps:
        raise DataFileError("Keine Bearbeitung gewählt.")
    return Template(name, group, tuple(steps))


# ---------------------------------------------------------------------------
# JSON
# ---------------------------------------------------------------------------
def _step_to_dict(step: TemplateStep) -> dict[str, Any]:
    d = {k: v for k, v in op_to_dict(step.op).items() if k not in _DROP}
    return {"tool_diameter": step.tool_diameter, **d}


def _step_from_dict(d: dict[str, Any]) -> TemplateStep:
    try:
        diameter = float(d["tool_diameter"])
    except (KeyError, TypeError, ValueError):
        raise DataFileError(f"Vorlage: Werkzeugdurchmesser fehlt ({d}).") from None
    op = op_from_dict({**d, "id": "", "tool": ""})
    return TemplateStep(diameter, op)


def load_templates(path: Path) -> list[Template]:
    """Vorlagen aus ``templates.json`` (fehlt die Datei: leere Liste)."""
    if not path.exists():
        return []
    data = check_version(read_json(path), path.name)
    out: list[Template] = []
    for t in data.get("templates", []):
        try:
            out.append(Template(
                name=str(t["name"]), group=str(t.get("group", "")),
                steps=tuple(_step_from_dict(s) for s in t.get("steps", [])),
            ))
        except (KeyError, TypeError) as exc:
            raise DataFileError(f"{path.name}: Vorlage fehlerhaft ({exc}).") from None
    return out


def migrate_templates(templates: list[Template]) -> list[Template] | None:
    """Alte Vorgaben auf den Stand von Eriks Video 4 (25.12.) bringen.

    „Taschen komplett“ (Tasche + Schlichten in einem) fällt weg, „Schruppen“
    heißt jetzt „Tasche“. Eigene Vorlagen bleiben unberührt. None = nichts zu tun.
    """
    out: list[Template] = []
    changed = False
    for t in templates:
        if t.group == "Taschen komplett" and t.name.startswith("Tasche D10 + D06 T"):
            changed = True
            continue
        if t.group == "Schruppen":
            name = "Tasche" + t.name[len("Schruppen"):] if t.name.startswith(
                "Schruppen") else t.name
            t = replace(t, name=name, group="Tasche")
            changed = True
        out.append(t)
    if not changed:
        return None
    seen: set[str] = set()
    unique = []
    for t in out:
        if t.name not in seen:
            seen.add(t.name)
            unique.append(t)
    return unique


def save_templates(path: Path, templates: Iterable[Template]) -> None:
    """Vorlagen nach ``templates.json`` schreiben."""
    write_json(path, {
        "format_version": FORMAT_VERSION,
        "templates": [
            {"name": t.name, "group": t.group, "steps": [_step_to_dict(s) for s in t.steps]}
            for t in templates
        ],
    })
