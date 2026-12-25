"""Projektdatei ``*.omp`` lesen und schreiben (UTF-8-JSON).

Aufbau siehe Spezifikation, Abschnitt „Datenmodell und Dateiformate“.
Wichtig für die Versionsverwaltung und den Test „Speichern, Laden, Speichern
ergibt byte-gleiche Datei“:

* feste Reihenfolge der Felder,
* ganze Zahlen ohne „.0“, Kommazahlen auf 9 Stellen gerundet,
* Zahlenlisten wie Punkte ``[x, y]`` in einer Zeile,
* immer ``\\n`` als Zeilenende, auch unter Windows.

Bearbeitungen (``operations``) stehen als :class:`~openmill.cam.operations.Operation`
im Projekt (ab M7).
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from openmill.cam.datafiles import DataFileError
from openmill.cam.operations import Operation, op_from_dict, op_to_dict
from openmill.cam.stock import DEFAULT_STOCK_COLOR, Stock
from openmill.core.document import DocState, Document, Layer
from openmill.core.entities import Arc, Circle, Entity, Line, Polyline
from openmill.core.vec import Vec2

FORMAT_VERSION = 1
"""Aktuelle Version des Dateiformats."""

FILE_SUFFIX = ".omp"
"""Dateiendung für OpenMill-Projekte."""


class ProjectFileError(ValueError):
    """Projektdatei ist fehlerhaft oder zu neu; Meldung auf Deutsch."""


@dataclass(frozen=True, slots=True)
class BackgroundImage:
    """Hintergrundbild zum Abzeichnen bzw. Vektorisieren (M5)."""

    path: str
    scale: float = 1.0
    """mm pro Bildpunkt."""
    offset: tuple[float, float] = (0.0, 0.0)
    rotation: float = 0.0
    visible: bool = True


@dataclass
class Project:
    """Alles, was in einer Projektdatei steht."""

    name: str = "Neues Projekt"
    units: str = "mm"
    machine: str = "haas"
    stock: Stock = field(default_factory=Stock)
    document: Document = field(default_factory=Document)
    background_image: BackgroundImage | None = None
    operations: list[Operation] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Umwandlung Zahl / Punkt
# ---------------------------------------------------------------------------
def _num(value: float) -> float | int:
    """Zahl für JSON: ganze Zahlen ohne Nachkommastellen, sonst 9 Stellen."""
    rounded = round(float(value), 9)
    if rounded == 0.0:
        return 0  # auch -0.0
    if rounded.is_integer() and abs(rounded) < 1e15:
        return int(rounded)
    return rounded


def _pt(p: Vec2) -> list[float | int]:
    return [_num(p.x), _num(p.y)]


def _vec(data: Any, what: str) -> Vec2:
    if not (isinstance(data, list) and len(data) == 2):
        raise ProjectFileError(f"{what}: Punkt muss die Form [x, y] haben.")
    return Vec2(float(data[0]), float(data[1]))


# ---------------------------------------------------------------------------
# Elemente
# ---------------------------------------------------------------------------
def entity_to_dict(e: Entity) -> dict[str, Any]:
    """Element als JSON-Objekt."""
    base: dict[str, Any] = {"id": e.id, "layer": e.layer}
    match e:
        case Line():
            return {**base, "type": "line", "p1": _pt(e.p1), "p2": _pt(e.p2)}
        case Arc():
            return {
                **base,
                "type": "arc",
                "center": _pt(e.center),
                "radius": _num(e.radius),
                "start_angle": _num(e.start_angle),
                "end_angle": _num(e.end_angle),
                "ccw": e.ccw,
            }
        case Circle():
            return {**base, "type": "circle", "center": _pt(e.center), "radius": _num(e.radius)}
        case Polyline():
            return {
                **base,
                "type": "polyline",
                "closed": e.closed,
                "vertices": [{"p": _pt(p), "bulge": _num(b)} for p, b in e.vertices],
            }
    raise TypeError(f"Unbekannter Elementtyp: {type(e).__name__}")


def entity_from_dict(d: dict[str, Any]) -> Entity:
    """Element aus JSON-Objekt."""
    try:
        kind = d["type"]
        id_, layer = str(d["id"]), str(d["layer"])
        what = f"Element {id_}"
        if kind == "line":
            return Line(id_, layer, _vec(d["p1"], what), _vec(d["p2"], what))
        if kind == "arc":
            return Arc(
                id_,
                layer,
                _vec(d["center"], what),
                float(d["radius"]),
                float(d["start_angle"]),
                float(d["end_angle"]),
                bool(d.get("ccw", True)),
            )
        if kind == "circle":
            return Circle(id_, layer, _vec(d["center"], what), float(d["radius"]))
        if kind == "polyline":
            verts = tuple((_vec(v["p"], what), float(v.get("bulge", 0.0))) for v in d["vertices"])
            return Polyline(id_, layer, verts, bool(d.get("closed", False)))
    except KeyError as exc:
        raise ProjectFileError(f"Element unvollständig, Feld {exc} fehlt: {d}") from None
    raise ProjectFileError(f"Unbekannter Elementtyp „{d.get('type')}“.")


# ---------------------------------------------------------------------------
# Projekt
# ---------------------------------------------------------------------------
def project_to_dict(project: Project) -> dict[str, Any]:
    """Projekt als JSON-Objekt (feste Feldreihenfolge)."""
    s = project.stock
    data: dict[str, Any] = {
        "format_version": FORMAT_VERSION,
        "name": project.name,
        "units": project.units,
        "machine": project.machine,
        "stock": {
            "type": s.type,
            "size": [_num(x) for x in s.size],
            "origin": s.origin,
            "material": s.material,
            "color": s.color,
        },
        "layers": [
            {
                "id": layer.id,
                "name": layer.name,
                "visible": layer.visible,
                "locked": layer.locked,
                "construction": layer.construction,
            }
            for layer in project.document.layers
        ],
    }
    bg = project.background_image
    if bg is not None:
        data["background_image"] = {
            "path": bg.path,
            "scale": _num(bg.scale),
            "offset": [_num(bg.offset[0]), _num(bg.offset[1])],
            "rotation": _num(bg.rotation),
            "visible": bg.visible,
        }
    data["entities"] = [entity_to_dict(e) for e in project.document.entities]
    ids = {e.id for e in project.document.entities}
    depths = {k: _num(v) for k, v in project.document.state.depths if k in ids}
    if depths:
        data["depths"] = depths
    sides = {k: [a, b] for k, a, b in project.document.state.tool_sides if k in ids}
    if sides:
        data["tool_sides"] = sides
    data["operations"] = [op_to_dict(op) for op in project.operations]
    return data


def project_from_dict(data: dict[str, Any]) -> Project:
    """Projekt aus JSON-Objekt. Zu neue Dateiversionen werden abgelehnt."""
    version = data.get("format_version")
    if not isinstance(version, int):
        raise ProjectFileError("Das ist keine OpenMill-Projektdatei (format_version fehlt).")
    if version > FORMAT_VERSION:
        raise ProjectFileError(
            f"Die Datei hat Formatversion {version}, dieses Programm kennt nur bis "
            f"{FORMAT_VERSION}. Bitte OpenMill aktualisieren."
        )
    try:
        st = data.get("stock", {})
        size = st.get("size", [420, 300, 35])
        stock = Stock(
            type=str(st.get("type", "box")),
            size=(float(size[0]), float(size[1]), float(size[2])),
            origin=str(st.get("origin", "bottom_left")),
            material=str(st.get("material", "MDF")),
            color=str(st.get("color", DEFAULT_STOCK_COLOR)),
        )
        layers = tuple(
            Layer(
                str(layer["id"]),
                str(layer["name"]),
                bool(layer.get("visible", True)),
                bool(layer.get("locked", False)),
                bool(layer.get("construction", False)),
            )
            for layer in data.get("layers", [])
        )
        entities = tuple(entity_from_dict(e) for e in data.get("entities", []))
        depths = tuple(sorted((str(k), float(v)) for k, v in data.get("depths", {}).items()
                              if float(v) > 0))
        tool_sides = tuple(sorted((str(k), str(v[0]), str(v[1]))
                                  for k, v in data.get("tool_sides", {}).items()))
        bg_data = data.get("background_image")
        bg = None
        if bg_data is not None:
            off = bg_data.get("offset", [0, 0])
            bg = BackgroundImage(
                path=str(bg_data["path"]),
                scale=float(bg_data.get("scale", 1.0)),
                offset=(float(off[0]), float(off[1])),
                rotation=float(bg_data.get("rotation", 0.0)),
                visible=bool(bg_data.get("visible", True)),
            )
    except (KeyError, TypeError, IndexError, ValueError, AttributeError) as exc:
        raise ProjectFileError(f"Projektdatei fehlerhaft: {exc}") from None

    doc = Document(layers) if layers else Document()
    layer_ids = {layer.id for layer in doc.layers}
    unknown = sorted({e.layer for e in entities} - layer_ids)
    if unknown:
        raise ProjectFileError(f"Elemente auf unbekannten Ebenen: {', '.join(unknown)}")
    ids = [e.id for e in entities]
    if len(set(ids)) != len(ids):
        raise ProjectFileError("Element-IDs sind nicht eindeutig.")
    known = set(ids)
    doc.reset(DocState(doc.layers, entities, tuple(d for d in depths if d[0] in known),
                       tuple(t for t in tool_sides if t[0] in known)))
    try:
        operations = [op_from_dict(d) for d in data.get("operations", [])]
    except DataFileError as exc:
        raise ProjectFileError(str(exc)) from None
    except TypeError as exc:
        raise ProjectFileError(f"Projektdatei fehlerhaft: {exc}") from None

    return Project(
        name=str(data.get("name", "")),
        units=str(data.get("units", "mm")),
        machine=str(data.get("machine", "haas")),
        stock=stock,
        document=doc,
        background_image=bg,
        operations=operations,
    )


# Zahlenlisten wie [\n  10,\n  20\n] auf eine Zeile ziehen: [10, 20]
_NUMBER_LIST = re.compile(r"\[\s*(-?[0-9.eE+-]+(?:\s*,\s*-?[0-9.eE+-]+)*)\s*\]")


def dumps(project: Project) -> str:
    """Projekt als Text, genau so, wie er in der Datei steht."""
    text = json.dumps(project_to_dict(project), indent=2, ensure_ascii=False)
    text = _NUMBER_LIST.sub(lambda m: "[" + ", ".join(re.split(r"\s*,\s*", m.group(1))) + "]", text)
    return text + "\n"


def save_project(path: Path, project: Project) -> None:
    """Projekt speichern (UTF-8, Zeilenende ``\\n``).

    Erst eine Hilfsdatei schreiben, dann umbenennen: Bricht das Speichern ab
    (Strom weg, Platte voll), bleibt die bisherige Datei unversehrt.
    """
    text = dumps(project)
    target = path.resolve()  # Verknüpfungen erhalten
    tmp = target.with_name(target.name + ".tmp")
    try:
        with tmp.open("w", encoding="utf-8", newline="\n") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        try:
            tmp.replace(target)
        except PermissionError:
            # Windows: OneDrive oder Virenscanner hält die Datei kurz fest
            target.write_text(text, encoding="utf-8", newline="\n")
    finally:
        tmp.unlink(missing_ok=True)


def load_project(path: Path) -> Project:
    """Projekt laden. Fehler lösen ProjectFileError (ein ValueError) aus."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ProjectFileError(
            f"Projektdatei ist kein gültiges JSON (Zeile {exc.lineno}): {exc.msg}"
        ) from None
    except UnicodeDecodeError:
        raise ProjectFileError("Das ist keine OpenMill-Projektdatei (kein Text).") from None
    if not isinstance(data, dict):
        raise ProjectFileError("Projektdatei hat nicht den erwarteten Aufbau.")
    return project_from_dict(data)
