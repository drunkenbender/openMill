"""Datendateien: Werkzeuge, Materialtabelle, Maschinen (JSON, UTF-8).

Mitgelieferte Vorgaben liegen im Paket unter ``openmill/data``. Beim ersten
Start werden sie in den Benutzerordner kopiert (Windows:
``%APPDATA%\\OpenMill``, Linux: ``~/.local/share/OpenMill``); geändert wird
nur dort. So bleibt die Werkzeugbibliothek bei einem Update erhalten.

Aufbau des Benutzerordners::

    tools/T01.json …     Werkzeugbibliothek
    machines/haas.json   Maschinen
    materials.json       Materialtabelle
"""

from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path
from typing import Any

FORMAT_VERSION = 1


class DataFileError(ValueError):
    """Werkzeug-, Material- oder Maschinendatei ist fehlerhaft (Meldung auf Deutsch)."""


def default_data_dir() -> Path:
    """Ordner mit den mitgelieferten Vorgaben."""
    return Path(__file__).resolve().parent.parent / "data"


def ensure_user_data(user_dir: Path, defaults: Path | None = None) -> None:
    """Fehlende Vorgabedateien in den Benutzerordner kopieren (vorhandene bleiben)."""
    src = defaults or default_data_dir()
    tools_existed = (user_dir / "tools").exists()
    for path in sorted(src.rglob("*.json")):
        target = user_dir / path.relative_to(src)
        if target.exists():
            _update_untouched(path, target, src)
            continue
        # Werkzeuge nur beim allerersten Start anlegen: gelöschte bleiben gelöscht
        if path.parent.name == "tools" and tools_existed:
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, target)


LEGACY_DEFAULTS: dict[str, dict[str, Any]] = {
    # M8: Format des alphaCAM-Programms der Werkstatt (T1 D10, T2 D6, M08)
    "tools/T01.json": {"offset_number": 1, "coolant": "none"},
    "tools/T02.json": {"offset_number": 2, "coolant": "none"},
    "machines/haas.json": {"postprocessor": "haas.j2", "decimals": 4},
}
"""Werte früherer Vorgaben. Steht eine Benutzerdatei noch genau so da (also nie
geändert), wird sie durch die neue Vorgabe ersetzt."""


LEGACY_FILES: dict[str, list[dict[str, Any]]] = {
    # bis 0.9.3: Maschine nur als Platzhalter (alles 0)
    "machines/haas.json": [{
        "format_version": 1, "id": "haas", "name": "Haas (Modell eintragen)",
        "travel": {"x": [0, 0], "y": [0, 0], "z": [0, 0]},
        "max_rpm": 0, "max_feed": 0, "rapid_feed": 0,
        "tool_changer": {"slots": 0, "command": "T{n} M06"},
        "work_offsets": ["G54", "G55", "G56", "G57", "G58", "G59"], "safe_z": 50.0,
        "retract": "G53 G49 Z0.", "postprocessor": "haas_alphacam.j2", "arc_mode": "IJ",
        "decimals": 3, "program_number_digits": 5,
    }],
    # bis 0.9.3: ohne Schaumstoff
    "materials.json": [{"format_version": 1, "materials": [
        {"name": "MDF", "cutting_speed": 350.0, "plunge_factor": 0.3},
        {"name": "Sperrholz", "cutting_speed": 300.0, "plunge_factor": 0.3},
        {"name": "Weichholz", "cutting_speed": 300.0, "plunge_factor": 0.3},
        {"name": "Hartholz", "cutting_speed": 250.0, "plunge_factor": 0.25},
        {"name": "Kunststoff (POM, PE)", "cutting_speed": 250.0, "plunge_factor": 0.3},
        {"name": "Aluminium", "cutting_speed": 150.0, "plunge_factor": 0.2},
    ]}],
}
"""Ganze Inhalte früherer Vorgabedateien: unverändert gebliebene werden ersetzt."""

LEGACY_HASHES: dict[str, list[str]] = {
    # bis 0.9.3: Vorlagen im Gleichlauf (Erik will Gegenlauf, Video 22.12.)
    "templates.json": ["1751ef0bdf8944b56d3fdef3413d546b9743149f8aa335e1aa98c86dac995941"],
}
"""Wie :data:`LEGACY_FILES`, aber als SHA-256 des JSON-Inhalts (für große Dateien)."""


def json_hash(data: Any) -> str:
    """Prüfsumme eines JSON-Inhalts (unabhängig von Formatierung und Reihenfolge)."""
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode("utf-8")).hexdigest()


def _update_untouched(default: Path, target: Path, src: Path) -> None:
    key = default.relative_to(src).as_posix()
    old = LEGACY_DEFAULTS.get(key)
    try:
        new = json.loads(default.read_text(encoding="utf-8"))
        current = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    if (old is not None and current == {**new, **old}) or current in LEGACY_FILES.get(key, []):
        shutil.copyfile(default, target)


def check_version(data: Any, what: str) -> dict[str, Any]:
    """JSON-Objekt mit passender ``format_version``, sonst :class:`DataFileError`."""
    if not isinstance(data, dict) or not isinstance(data.get("format_version"), int):
        raise DataFileError(f"{what}: format_version fehlt.")
    if data["format_version"] > FORMAT_VERSION:
        raise DataFileError(
            f"{what}: Formatversion {data['format_version']} ist zu neu für dieses Programm."
        )
    return data


def read_json(path: Path) -> Any:
    """JSON-Datei lesen; Syntaxfehler als :class:`DataFileError` mit Zeilennummer."""
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise DataFileError(
            f"{path.name}: kein gültiges JSON ({exc.msg}, Zeile {exc.lineno})."
        ) from None


def write_json(path: Path, data: dict[str, Any]) -> None:
    """JSON-Datei sicher schreiben: erst Hilfsdatei, dann umbenennen."""
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)
