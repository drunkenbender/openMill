"""Werkzeuge, Materialtabelle und Schnittdaten (M6.1).

Ein Werkzeug steht in einer JSON-Datei ``<id>.json`` im Ordner der
Werkzeugbibliothek, die Felder entsprechen dem alphaCAM-Werkzeugdialog.

Schnittdaten bei ``feed_mode = "calculated"``:

* Drehzahl ``n = vc · 1000 / (π · d)`` (vc in m/min, d in mm),
* Vorschub ``F = fz · Schneiden · n`` (mm/min),
* Eintauchvorschub ``Fz = F · Eintauchfaktor`` des Materials.

``vc`` kommt vom Werkzeug oder, wenn dort leer, aus der Materialtabelle.
Bei ``feed_mode = "fixed"`` gelten die Werte ``rpm``, ``feed_xy`` und
``feed_z`` des Werkzeugs. Die Drehzahl wird auf die Höchstdrehzahl der
Maschine begrenzt; der Vorschub folgt dann der kleineren Drehzahl.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any

from openmill.cam.datafiles import (
    FORMAT_VERSION,
    DataFileError,
    check_version,
    read_json,
    write_json,
)

TOOL_TYPES = ("flat", "ball", "bull", "drill", "vbit")
"""Schaftfräser, Kugelfräser, Torusfräser, Bohrer, V-Fräser (Gravur)."""
SPINDLE_DIRECTIONS = ("cw", "ccw")
COOLANT_MODES = ("none", "flood", "mist", "air")
FEED_MODES = ("calculated", "fixed")


@dataclass(frozen=True, slots=True)
class Tool:
    """Fräswerkzeug. Längen in mm."""

    id: str = "T01"
    number: int = 1
    """Platznummer, wird als ``T1`` ausgegeben."""
    offset_number: int = 1
    """Nummer der Korrektur (Länge/Radius), wird als ``D1`` bzw. ``H1`` ausgegeben."""
    name: str = "Neues Werkzeug"
    type: str = "flat"
    diameter: float = 10.0
    length: float = 80.0
    """Ausspannlänge (sichtbare Länge ab Halter)."""
    flute_length: float = 30.0
    """Schneidenlänge: tiefer darf das Werkzeug nicht schneiden."""
    flutes: int = 2
    spindle: str = "cw"
    coolant: str = "none"
    max_stepdown: float = 10.0
    """Größte Zustellung je Ebene."""
    max_depth: float = 30.0
    feed_mode: str = "calculated"
    feed_per_tooth: float = 0.05
    """Zahnvorschub fz in mm."""
    cutting_speed: float | None = None
    """Schnittgeschwindigkeit vc in m/min; leer = aus der Materialtabelle."""
    rpm: float | None = None
    feed_xy: float | None = None
    feed_z: float | None = None
    corner_radius: float = 0.0
    """Nur Torusfräser: Eckenradius."""
    tip_angle: float = 90.0
    """Nur V-Fräser und Bohrer: Spitzenwinkel in Grad."""

    @property
    def radius(self) -> float:
        return self.diameter / 2.0

    def problems(self) -> list[str]:
        """Unsinnige Eingaben als deutsche Meldungen (leer = alles gut)."""
        p: list[str] = []
        if self.diameter <= 0:
            p.append("Der Durchmesser muss größer als 0 sein.")
        if self.flutes < 1:
            p.append("Das Werkzeug braucht mindestens eine Schneide.")
        if self.flute_length <= 0 or self.flute_length > self.length:
            p.append("Die Schneidenlänge muss größer als 0 und höchstens so lang "
                     "wie das Werkzeug sein.")
        if self.max_stepdown <= 0:
            p.append("Die Zustellung muss größer als 0 sein.")
        if self.type == "bull" and not 0 < self.corner_radius <= self.radius:
            p.append("Der Eckenradius muss zwischen 0 und dem halben Durchmesser liegen.")
        if self.type in ("vbit", "drill") and not 0 < self.tip_angle < 180:
            p.append("Der Spitzenwinkel muss zwischen 0° und 180° liegen.")
        if self.feed_mode == "fixed" and not (self.rpm and self.feed_xy and self.feed_z):
            p.append("Bei festen Werten müssen Drehzahl und beide Vorschübe eingetragen sein.")
        if self.feed_mode == "calculated" and self.feed_per_tooth <= 0:
            p.append("Der Zahnvorschub muss größer als 0 sein.")
        return p


def tool_id(number: int) -> str:
    """Kennung zur Platznummer: 1 → ``T01``."""
    return f"T{number:02d}"


@dataclass(frozen=True, slots=True)
class Material:
    """Eintrag der Materialtabelle (Richtwerte)."""

    name: str
    cutting_speed: float
    """vc in m/min."""
    plunge_factor: float = 0.3
    """Eintauchvorschub = Vorschub × Faktor."""


@dataclass(frozen=True, slots=True)
class CuttingData:
    """Ergebnis der Schnittdatenberechnung."""

    rpm: float
    feed_xy: float
    feed_z: float
    limited: bool = False
    """True: Drehzahl wurde auf die Höchstdrehzahl der Maschine begrenzt."""


def compute_cutting(tool: Tool, material: Material, max_rpm: float = 0.0) -> CuttingData:
    """Drehzahl und Vorschübe; ``max_rpm`` = 0 heißt „Maschine unbekannt“ (keine Grenze)."""
    if tool.feed_mode == "fixed":
        rpm = float(tool.rpm or 0.0)
        feed_xy = float(tool.feed_xy or 0.0)
        feed_z = float(tool.feed_z or 0.0)
        if max_rpm > 0 and rpm > max_rpm:
            # feste Vorschübe im gleichen Verhältnis kleiner, damit fz gleich bleibt
            factor = max_rpm / rpm
            return CuttingData(
                round(max_rpm), round(feed_xy * factor), round(feed_z * factor), True
            )
        return CuttingData(rpm, feed_xy, feed_z)
    if tool.diameter <= 0:
        raise ValueError("Der Durchmesser muss größer als 0 sein.")
    vc = tool.cutting_speed if tool.cutting_speed else material.cutting_speed
    rpm = vc * 1000.0 / (math.pi * tool.diameter)
    limited = max_rpm > 0 and rpm > max_rpm
    if limited:
        rpm = max_rpm
    rpm = float(round(rpm))
    feed_xy = float(round(tool.feed_per_tooth * tool.flutes * rpm))
    feed_z = float(round(feed_xy * material.plunge_factor))
    if tool.feed_z:  # eigener Eintauchvorschub am Werkzeug geht vor
        feed_z = float(tool.feed_z)
    return CuttingData(rpm, feed_xy, feed_z, limited)


def cutting_data(tool: Tool, material: Material) -> tuple[float, float, float]:
    """Drehzahl, Vorschub XY und Eintauchvorschub (Signatur der Spezifikation)."""
    c = compute_cutting(tool, material)
    return c.rpm, c.feed_xy, c.feed_z


# ---------------------------------------------------------------------------
# Dateien
# ---------------------------------------------------------------------------
_TOOL_FIELDS = (
    "id", "number", "offset_number", "name", "type", "diameter", "length",
    "flute_length", "flutes", "spindle", "coolant", "max_stepdown", "max_depth",
    "feed_mode", "feed_per_tooth", "cutting_speed", "rpm", "feed_xy", "feed_z",
    "corner_radius", "tip_angle",
)


def _opt(value: Any) -> float | None:
    return None if value is None else float(value)


def tool_from_dict(data: dict[str, Any]) -> Tool:
    """Werkzeug aus JSON-Objekt (fehlende Felder bekommen Standardwerte)."""
    d = check_version(data, "Werkzeug")
    base = Tool()
    try:
        tool = Tool(
            id=str(d.get("id", base.id)),
            number=int(d.get("number", base.number)),
            offset_number=int(d.get("offset_number", d.get("number", base.offset_number))),
            name=str(d.get("name", base.name)),
            type=str(d.get("type", base.type)),
            diameter=float(d.get("diameter", base.diameter)),
            length=float(d.get("length", base.length)),
            flute_length=float(d.get("flute_length", base.flute_length)),
            flutes=int(d.get("flutes", base.flutes)),
            spindle=str(d.get("spindle", base.spindle)),
            coolant=str(d.get("coolant", base.coolant)),
            max_stepdown=float(d.get("max_stepdown", base.max_stepdown)),
            max_depth=float(d.get("max_depth", base.max_depth)),
            feed_mode=str(d.get("feed_mode", base.feed_mode)),
            feed_per_tooth=float(d.get("feed_per_tooth", base.feed_per_tooth)),
            cutting_speed=_opt(d.get("cutting_speed")),
            rpm=_opt(d.get("rpm")),
            feed_xy=_opt(d.get("feed_xy")),
            feed_z=_opt(d.get("feed_z")),
            corner_radius=float(d.get("corner_radius", base.corner_radius)),
            tip_angle=float(d.get("tip_angle", base.tip_angle)),
        )
    except (TypeError, ValueError) as exc:
        raise DataFileError(f"Werkzeug {d.get('id', '?')}: ungültiger Wert ({exc}).") from None
    if tool.type not in TOOL_TYPES:
        raise DataFileError(f"Werkzeug {tool.id}: unbekannter Typ „{tool.type}“.")
    return tool


def tool_to_dict(tool: Tool) -> dict[str, Any]:
    """Werkzeug als JSON-Objekt (feste Feldreihenfolge)."""
    values = asdict(tool)
    data: dict[str, Any] = {"format_version": FORMAT_VERSION}
    for key in _TOOL_FIELDS:
        value = values[key]
        if isinstance(value, float) and value.is_integer():
            value = float(value)
        data[key] = value
    return data


def load_tools(folder: Path) -> tuple[dict[str, Tool], list[str]]:
    """Alle Werkzeuge eines Ordners, sortiert nach Nummer, und Meldungen zu kaputten Dateien."""
    tools: list[Tool] = []
    errors: list[str] = []
    for path in sorted(folder.glob("*.json")):
        try:
            tools.append(tool_from_dict(read_json(path)))
        except (OSError, DataFileError) as exc:
            errors.append(str(exc))
    tools.sort(key=lambda t: (t.number, t.id))
    return {t.id: t for t in tools}, errors


def save_tool(folder: Path, tool: Tool) -> Path:
    """Werkzeug als ``<id>.json`` speichern."""
    path = folder / f"{tool.id}.json"
    write_json(path, tool_to_dict(tool))
    return path


def delete_tool(folder: Path, tool_id_: str) -> None:
    """Werkzeugdatei löschen (fehlt sie schon, ist das kein Fehler)."""
    (folder / f"{tool_id_}.json").unlink(missing_ok=True)


def renumber(tool: Tool, number: int) -> Tool:
    """Werkzeug mit neuer Platznummer (Kennung passt sich an)."""
    return replace(tool, number=number, id=tool_id(number))


def load_materials(path: Path) -> list[Material]:
    """Materialtabelle lesen."""
    d = check_version(read_json(path), "Materialtabelle")
    try:
        return [
            Material(str(m["name"]), float(m["cutting_speed"]), float(m.get("plunge_factor", 0.3)))
            for m in d.get("materials", [])
        ]
    except (KeyError, TypeError, ValueError) as exc:
        raise DataFileError(f"Materialtabelle: ungültiger Eintrag ({exc}).") from None


def save_materials(path: Path, materials: list[Material]) -> None:
    """Materialtabelle schreiben."""
    write_json(
        path,
        {
            "format_version": FORMAT_VERSION,
            "materials": [
                {"name": m.name, "cutting_speed": m.cutting_speed, "plunge_factor": m.plunge_factor}
                for m in materials
            ],
        },
    )


def find_material(materials: list[Material], name: str) -> Material | None:
    """Material nach Name (Groß-/Kleinschreibung egal)."""
    key = name.strip().lower()
    return next((m for m in materials if m.name.lower() == key), None)
