"""Werkzeugbibliothek, Materialtabelle und Maschinen des Benutzers (M6).

Hält die Daten aus dem Benutzerordner im Speicher und meldet Änderungen per
Signal, damit Reiter und Statuszeile sich anpassen.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QObject, QStandardPaths, Signal

from openmill import APP_NAME
from openmill.cam.datafiles import DataFileError, ensure_user_data
from openmill.cam.machine import Machine, load_machines, save_machine
from openmill.cam.templates import (
    Template,
    load_templates,
    migrate_templates,
    save_templates,
)
from openmill.cam.tools import (
    Material,
    Tool,
    delete_tool,
    find_material,
    load_materials,
    load_tools,
    save_materials,
    save_tool,
)


def default_user_dir() -> Path:
    """Benutzerordner (Windows: %APPDATA%\\OpenMill, Linux: ~/.local/share/OpenMill)."""
    base = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.GenericDataLocation)
    return Path(base) / APP_NAME


class DataStore(QObject):
    """Werkzeuge, Materialien und Maschinen."""

    tools_changed = Signal()
    materials_changed = Signal()
    machines_changed = Signal()
    templates_changed = Signal()

    def __init__(self, user_dir: Path | None = None, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.dir = user_dir or default_user_dir()
        self.tools: dict[str, Tool] = {}
        self.materials: list[Material] = []
        self.machines: dict[str, Machine] = {}
        self.templates: list[Template] = []
        self.errors: list[str] = []
        """Meldungen zu Dateien, die nicht gelesen werden konnten."""
        self.reload()

    @property
    def tools_dir(self) -> Path:
        return self.dir / "tools"

    @property
    def machines_dir(self) -> Path:
        return self.dir / "machines"

    @property
    def materials_path(self) -> Path:
        return self.dir / "materials.json"

    @property
    def templates_path(self) -> Path:
        return self.dir / "templates.json"

    def reload(self) -> None:
        """Alles neu aus dem Benutzerordner lesen (fehlende Vorgaben werden angelegt)."""
        self.errors = []
        try:
            ensure_user_data(self.dir)
        except OSError as exc:
            self.errors.append(str(exc))
        self.tools, errors = load_tools(self.tools_dir)
        self.errors += errors
        try:
            self.materials = load_materials(self.materials_path)
        except (OSError, DataFileError) as exc:
            self.errors.append(str(exc))
            self.materials = []
        self.machines, errors = load_machines(self.machines_dir)
        self.errors += errors
        if not self.machines:
            self.machines = {"haas": Machine()}
        try:
            self.templates = load_templates(self.templates_path)
            migrated = migrate_templates(self.templates)
            if migrated is not None:
                save_templates(self.templates_path, migrated)
                self.templates = migrated
        except (OSError, DataFileError) as exc:
            self.errors.append(str(exc))
            self.templates = []

    # --- Werkzeuge -------------------------------------------------------------
    def put_tool(self, tool: Tool, old_id: str | None = None) -> None:
        """Werkzeug speichern; bei geänderter Nummer wird die alte Datei entfernt."""
        save_tool(self.tools_dir, tool)
        if old_id and old_id != tool.id:
            delete_tool(self.tools_dir, old_id)
            self.tools.pop(old_id, None)
        self.tools[tool.id] = tool
        self.tools = dict(sorted(self.tools.items(), key=lambda kv: (kv[1].number, kv[0])))
        self.tools_changed.emit()

    def remove_tool(self, tool_id: str) -> None:
        """Werkzeug löschen."""
        delete_tool(self.tools_dir, tool_id)
        self.tools.pop(tool_id, None)
        self.tools_changed.emit()

    def free_number(self) -> int:
        """Kleinste freie Werkzeugnummer."""
        used = {t.number for t in self.tools.values()}
        n = 1
        while n in used:
            n += 1
        return n

    # --- Materialien -----------------------------------------------------------
    def set_materials(self, materials: list[Material]) -> None:
        """Materialtabelle ersetzen und speichern."""
        save_materials(self.materials_path, materials)
        self.materials = list(materials)
        self.materials_changed.emit()

    def material(self, name: str) -> Material | None:
        """Material nach Name."""
        return find_material(self.materials, name)

    # --- Maschinen -------------------------------------------------------------
    def machine(self, machine_id: str) -> Machine:
        """Maschine nach Kennung; unbekannt → erste vorhandene."""
        return self.machines.get(machine_id) or next(iter(self.machines.values()))

    def put_machine(self, machine: Machine) -> None:
        """Maschine speichern."""
        save_machine(self.machines_dir, machine)
        self.machines[machine.id] = machine
        self.machines_changed.emit()

    # --- Fräs-Vorlagen ---------------------------------------------------------
    def set_templates(self, templates: list[Template]) -> None:
        """Vorlagen ersetzen und speichern."""
        save_templates(self.templates_path, templates)
        self.templates = list(templates)
        self.templates_changed.emit()

    def put_template(self, template: Template) -> None:
        """Vorlage speichern (gleicher Name wird ersetzt)."""
        rest = [t for t in self.templates if t.name != template.name]
        self.set_templates([*rest, template])

    def replace_template(self, old_name: str, template: Template) -> None:
        """Vorlage ändern (auch umbenennen); bleibt an ihrer Stelle in der Liste."""
        out: list[Template] = []
        placed = False
        for t in self.templates:
            if t.name == old_name and not placed:
                out.append(template)
                placed = True
            elif t.name != template.name:
                out.append(t)
        if not placed:
            out.append(template)
        self.set_templates(out)

    def remove_template(self, name: str) -> None:
        """Vorlage löschen."""
        self.set_templates([t for t in self.templates if t.name != name])
