"""Hauptfenster: Reiter 1–7, Seitenleisten, Menüs, Statuszeile.

Fenstergröße, -position und die Lage der Seitenleisten werden beim Beenden in
den Einstellungen gespeichert (Windows: Registry, Linux: ~/.config/OpenMill)
und beim nächsten Start wiederhergestellt.

Ab M2 ist der Reiter „3 Zeichnen“ belegt (:class:`DrawPage`), dazu Ebenen-
und Eigenschaften-Panel sowie Datei-Menü (Projekt öffnen/speichern, DXF) und
Rückgängig/Wiederholen.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QByteArray, QSettings, QSize, Qt
from PySide6.QtGui import QAction, QCloseEvent, QKeySequence
from PySide6.QtWidgets import (
    QColorDialog,
    QDockWidget,
    QFileDialog,
    QInputDialog,
    QLabel,
    QMainWindow,
    QMessageBox,
    QScrollArea,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from openmill import __version__
from openmill.cam.datafiles import DataFileError, default_data_dir
from openmill.cam.operations import Operation
from openmill.cam.stock import stock_rect
from openmill.cam.templates import Template, template_from_ops
from openmill.core.document import Document, Layer
from openmill.core.entities import with_layer
from openmill.core.units import new_id
from openmill.core.vec import Vec2
from openmill.io.dxf_io import DxfError, export_dxf, read_dxf
from openmill.io.project_file import Project, ProjectFileError, load_project, save_project
from openmill.ui import texts
from openmill.ui.data_store import DataStore
from openmill.ui.dialogs.operation_dialog import OperationDialog
from openmill.ui.dialogs.shortcuts_dialog import ShortcutsDialog
from openmill.ui.draw_page import DrawPage
from openmill.ui.gcode_page import GcodePage
from openmill.ui.icons import icon
from openmill.ui.operations_model import OperationsModel
from openmill.ui.panels.layers import LayersPanel
from openmill.ui.panels.operations import OperationsPanel
from openmill.ui.panels.properties import PropertiesPanel
from openmill.ui.panels.templates import TemplatesPanel
from openmill.ui.project_page import ProjectPage
from openmill.ui.ribbon import Ribbon
from openmill.ui.shortcuts import load_keys, save_keys
from openmill.ui.simulation_page import SimulationPage
from openmill.ui.tools_page import ToolsPage
from openmill.ui.vectorize_page import VectorizePage

EXAMPLE_PROJECT = default_data_dir() / "examples" / "Beispiel_Shadowboard.omp"
"""Mitgeliefertes Beispiel (Hilfe → Beispielprojekt öffnen, Selbsttest)."""
_KEY_GEOMETRY = "main_window/geometry"
_KEY_STATE = "main_window/state_v2"
"""Ab 0.9.2 (Menüband statt Werkzeugleisten) unter neuem Namen, alte Lage passt nicht mehr."""
_KEY_BG = "view/background"
_KEY_LAST_DIR = "files/last_dir"
_KEY_TOOLBAR_TEXT = "main_window/toolbar_text"
TOOLBAR_ICON = 28
"""Symbolgröße der Werkzeugleisten in Pixel."""
PROJECT_TAB = 0
"""Index des Reiters „1 Projekt & Rohteil“."""
VECTORIZE_TAB = 1
"""Index des Reiters „2 Bild vektorisieren“."""
DRAW_TAB = 2
"""Index des Reiters „3 Zeichnen“."""
TOOLS_TAB = 3
"""Index der Seite „Werkzeuge“ (aus dem Menüband „Fräsen“)."""
SIM_TAB = 4
"""Index der Seite „Simulation“."""
GCODE_TAB = 5
"""Index der Seite „G-Code ausgeben“."""
RIBBON_PAGES = {
    "project": PROJECT_TAB, "image": VECTORIZE_TAB, "draw": DRAW_TAB, "modify": DRAW_TAB,
    "mill": DRAW_TAB, "view": DRAW_TAB, "sim": SIM_TAB, "gcode": GCODE_TAB,
}
"""Welche Seite zu welchem Reiter des Menübands gehört."""


def _placeholder_page() -> QWidget:
    """Leere Seite mit Hinweis, solange der Arbeitsschritt noch fehlt."""
    page = QWidget()
    layout = QVBoxLayout(page)
    label = QLabel(texts.TAB_PLACEHOLDER)
    label.setAlignment(Qt.AlignmentFlag.AlignCenter)
    label.setStyleSheet("color: #6b7280;")
    layout.addWidget(label)
    return page


def _scrollable(page: QWidget) -> QScrollArea:
    """Hohe Seiten scrollen statt das Fenster zu vergrößern (kleine Bildschirme)."""
    area = QScrollArea()
    area.setWidget(page)
    area.setWidgetResizable(True)
    area.setFrameShape(QScrollArea.Shape.NoFrame)
    return area


def page_widget(tabs: QTabWidget, index: int) -> QWidget | None:
    """Seite ohne die Scroll-Hülle."""
    widget = tabs.widget(index)
    return widget.widget() if isinstance(widget, QScrollArea) else widget


def _fmt(value: float) -> str:
    return f"{value:.3f}".replace(".", ",")


class MainWindow(QMainWindow):
    """Hauptfenster von OpenMill."""

    def __init__(self, settings: QSettings | None = None, data_dir: Path | None = None) -> None:
        super().__init__()
        # Tests übergeben eigene Einstellungen, damit nichts beim Benutzer landet.
        self._settings = settings if settings is not None else QSettings()
        self.project = Project()
        self.path: Path | None = None
        self._saved_state = self.project.document.state
        self.ask_before_close = True
        """Bei ungespeicherten Änderungen fragen (Tests schalten das ab)."""
        self.resize(1440, 900)

        self.draw_page = DrawPage(self.project.document, self._settings)
        self.canvas = self.draw_page.canvas
        self.vectorize_page = VectorizePage(self.project.document)
        self.store = DataStore(data_dir)
        """Werkzeuge, Materialien, Maschinen aus dem Benutzerordner (M6)."""
        self.project_page = ProjectPage(self.store)
        self.project_page.set_project(self.project)
        self.tools_page = ToolsPage(
            self.store, self.project_page.machine, lambda: self.project.stock.material
        )
        self.ops_model = OperationsModel(self.project, self.store, self.project_page.machine)
        self.operations_panel = OperationsPanel(self.ops_model)
        self.gcode_page = GcodePage(
            self.ops_model, self.project_page.machine, lambda: self.project.name, self._last_dir
        )
        self.simulation_page = SimulationPage(
            lambda: self.store.tools, lambda: self.project.stock, self.project_page.machine
        )
        self._extra_modified = False
        """Bild, Rohteil oder Maschine seit dem Speichern geändert (nicht im Undo der Zeichnung)."""

        # Seiten in der Mitte; gewechselt wird über das Menüband (Reiterleiste verborgen).
        self.tabs = QTabWidget()
        self.tabs.setObjectName("tabs")
        self.tabs.tabBar().hide()
        self.tabs.setDocumentMode(True)
        for page, title in (
            (self.project_page, texts.PAGE_PROJECT), (self.vectorize_page, texts.PAGE_IMAGE),
            (self.draw_page, texts.PAGE_DRAW), (_scrollable(self.tools_page), texts.PAGE_TOOLS),
            (_scrollable(self.simulation_page), texts.PAGE_SIM),
            (self.gcode_page, texts.PAGE_GCODE),
        ):
            self.tabs.addTab(page, title)
        self.tabs.setCurrentIndex(DRAW_TAB)  # Zeichnen ist der Hauptarbeitsplatz
        self.setCentralWidget(self.tabs)

        self.layers_panel = LayersPanel(self.project.document)
        self.properties_panel = PropertiesPanel()
        self.templates_panel = TemplatesPanel(self.store)
        # Linke Seitenleiste wie in alphaCAM: unten umschalten zwischen Ebenen,
        # Vorlagen und Bearbeitungen.
        self.side_tabs = QTabWidget()
        self.side_tabs.setObjectName("side_tabs")
        self.side_tabs.setTabPosition(QTabWidget.TabPosition.South)
        self.side_tabs.setDocumentMode(True)
        self.side_tabs.addTab(self.layers_panel, icon("layers"), texts.DOCK_LAYERS)
        self.side_tabs.addTab(self.templates_panel, icon("templates"), texts.DOCK_TEMPLATES)
        self.side_tabs.addTab(self.operations_panel, icon("operations"), texts.DOCK_OPERATIONS)
        self.dock_side = self._add_dock(
            texts.DOCK_SIDE, Qt.DockWidgetArea.LeftDockWidgetArea, self.side_tabs
        )
        self.dock_side.setMinimumWidth(330)
        self.dock_operations = self.dock_layers = self.dock_side
        self.dock_properties = self._add_dock(
            texts.DOCK_PROPERTIES, Qt.DockWidgetArea.RightDockWidgetArea, self.properties_panel
        )

        self._build_menus()
        self._build_toolbars()
        self._build_status_bar()
        self._connect()
        self._restore_settings()
        bg = self._settings.value(_KEY_BG)
        if bg:
            self.set_background_color(str(bg))
        self._doc_changed()

    # --- Aufbau ------------------------------------------------------------
    def _add_dock(self, title: str, area: Qt.DockWidgetArea, widget: QWidget) -> QDockWidget:
        dock = QDockWidget(title, self)
        dock.setObjectName(f"dock_{title}")  # nötig, damit saveState die Lage speichert
        dock.setWidget(widget)
        dock.setMinimumWidth(240)
        self.addDockWidget(area, dock)
        return dock

    def _action(
        self, text: str, slot: object, shortcut: QKeySequence | QKeySequence.StandardKey | None,
        icon_key: str = "",
    ) -> QAction:
        action = QAction(icon(icon_key), text, self) if icon_key else QAction(text, self)
        if shortcut is not None:
            action.setShortcut(shortcut)
        action.triggered.connect(slot)
        return action

    def _build_menus(self) -> None:
        sk = QKeySequence.StandardKey
        file_menu = self.menuBar().addMenu(texts.MENU_FILE)
        self.new_action = self._action(texts.ACTION_NEW, self.new_project, sk.New, "new")
        self.open_action = self._action(texts.ACTION_OPEN, self.open_project, sk.Open, "open")
        self.save_action = self._action(texts.ACTION_SAVE, self.save, sk.Save, "save")
        file_menu.addAction(self.new_action)
        file_menu.addAction(self.open_action)
        file_menu.addAction(self.save_action)
        self.save_as_action = self._action(texts.ACTION_SAVE_AS, self.save_as, sk.SaveAs, "save")
        file_menu.addAction(self.save_as_action)
        file_menu.addSeparator()
        self.import_action = self._action(texts.ACTION_IMPORT_DXF, self.import_dxf, None, "open")
        self.export_action = self._action(texts.ACTION_EXPORT_DXF, self.export_dxf, None, "save")
        file_menu.addAction(self.import_action)
        file_menu.addAction(self.export_action)
        file_menu.addSeparator()
        file_menu.addAction(self._action(texts.ACTION_QUIT, self.close, sk.Quit))

        edit_menu = self.menuBar().addMenu(texts.MENU_EDIT)
        self.undo_action = self._action(texts.ACTION_UNDO, self.undo, sk.Undo, "undo")
        self.redo_action = self._action(texts.ACTION_REDO, self.redo, None, "redo")
        # Strg+Y ist unter Windows üblich, Strg+Umschalt+Z unter Linux: beide gehen.
        self.redo_action.setShortcuts([QKeySequence("Ctrl+Y"), QKeySequence("Ctrl+Shift+Z")])
        edit_menu.addAction(self.undo_action)
        edit_menu.addAction(self.redo_action)
        edit_menu.addSeparator()
        self.delete_action = self._action(
            texts.ACTION_DELETE, self.delete_selected, QKeySequence(Qt.Key.Key_Delete)
        )
        edit_menu.addAction(self.delete_action)
        edit_menu.addAction(self._action(texts.ACTION_SELECT_ALL, self.canvas.select_all,
                                         sk.SelectAll))

        view_menu = self.menuBar().addMenu(texts.MENU_VIEW)
        self.zoom_action = self._action(texts.ACTION_ZOOM_ALL, self.canvas.zoom_all,
                                        QKeySequence("Ctrl+0"), "zoom_all")
        view_menu.addAction(self.zoom_action)
        view_menu.addSeparator()
        self.toolbars_menu = view_menu.addMenu(texts.MENU_TOOLBARS)
        self.text_under_action = QAction(texts.ACTION_TOOLBAR_TEXT, self)
        self.text_under_action.setCheckable(True)
        self.text_under_action.toggled.connect(self._set_toolbar_text)
        view_menu.addAction(self.text_under_action)
        view_menu.addAction(self._action(texts.ACTION_TOOLBARS_RESET, self.reset_toolbars, None))

        extras_menu = self.menuBar().addMenu(texts.MENU_EXTRAS)
        extras_menu.addAction(self._action(texts.ACTION_SHORTCUTS, self.edit_shortcuts, None))

        help_menu = self.menuBar().addMenu(texts.MENU_HELP)
        self.example_action = self._action(texts.ACTION_EXAMPLE, self.open_example, None,
                                           "project")
        help_menu.addAction(self.example_action)
        help_menu.addAction(self._action(texts.ACTION_ABOUT, self._show_about, None))

    def _nc_action(self, key: str, text: str, tip: str, slot: object,
                   icon_key: str | None = None) -> QAction:
        action = QAction(icon(icon_key or key), text, self)
        action.setObjectName(f"nc_{key}")
        action.setToolTip(tip)
        action.triggered.connect(slot)
        self.nc_actions[key] = action
        return action

    def _build_toolbars(self) -> None:
        """Menüband wie in alphaCAM: Reiter mit Knopfgruppen statt drei Leistenreihen.

        Projekt, Bild, Zeichnen, Ändern, Fräsen, Ansicht, Simulation, G-Code.
        Der Reiter bestimmt auch die Seite in der Mitte: Zeichnen, Ändern,
        Fräsen und Ansicht arbeiten alle auf derselben Zeichnung. Unten bleibt
        die Fangleiste.
        """
        self.nc_actions: dict[str, QAction] = {}
        r = self.ribbon = Ribbon()
        r.set_quick_actions([self.new_action, self.open_action, self.save_action, None,
                             self.undo_action, self.redo_action])
        # Projekt
        page = r.add_page("project", texts.RIBBON_PROJECT)
        page.add_group(texts.RGROUP_FILE, [self.new_action, self.open_action, self.save_action,
                                           self.save_as_action], "bar_file")
        page.add_group(texts.RGROUP_DXF, [self.import_action, self.export_action], "bar_dxf")
        page.add_group(texts.RGROUP_HELP, [self.example_action], "bar_help")
        # Bild
        page = r.add_page("image", texts.RIBBON_IMAGE)
        page.add_group(texts.RGROUP_IMAGE, [
            self._nc_action("image_load", texts.VEC_LOAD.replace(" …", ""), texts.RIBBON_IMAGE_TIP,
                            self.vectorize_page.choose_image),
            self._nc_action("image_apply", texts.RIBBON_IMAGE_APPLY, texts.RIBBON_IMAGE_APPLY_TIP,
                            self._apply_vectorize, "vectorize"),
        ], "bar_image")
        # Zeichnen und Ändern: die Leisten der Zeichenseite
        bars = self.draw_page.toolbars  # Linie, Kreis, Bogen, Rechteck, Formen, Ändern, …
        page = r.add_page("draw", texts.RIBBON_DRAW)
        for bar in bars[:5]:
            page.add_group(bar.windowTitle().replace("Zeichnen: ", ""), bar)
        page = r.add_page("modify", texts.RIBBON_MODIFY)
        for bar in bars[5:]:
            page.add_group(bar.windowTitle().split(" (")[0], bar)
        # Fräsen
        page = r.add_page("mill", texts.RIBBON_MILL)
        page.add_group(texts.RGROUP_TOOLS, [
            self._nc_action("tools", texts.NC_TOOLS, texts.NC_TOOLS_TIP, self.show_tools),
        ], "bar_tools")
        page.add_group(texts.RGROUP_OPS, [
            self._nc_action("templates", texts.NC_TEMPLATES, texts.NC_TEMPLATES_TIP,
                            self.show_templates),
            self._nc_action("pocket", texts.NC_POCKET, texts.NC_POCKET_TIP,
                            lambda: self.new_operation("pocket")),
            self._nc_action("profile", texts.NC_PROFILE, texts.NC_PROFILE_TIP,
                            lambda: self.new_operation("profile")),
        ], "bar_nc")
        page.add_group(texts.RGROUP_COMPUTE, [
            self._nc_action("compute_all", texts.NC_COMPUTE, texts.NC_COMPUTE_TIP,
                            self.ops_model.compute_stale),
            self._nc_action("ops_list", texts.NC_OPS_LIST, texts.NC_OPS_LIST_TIP,
                            self.show_operations, "operations"),
        ], "bar_compute")
        # Ansicht
        page = r.add_page("view", texts.RIBBON_VIEW)
        page.add_group(texts.RGROUP_VIEW, [
            self.zoom_action,
            self._nc_action("view3d", texts.NC_VIEW3D, texts.NC_VIEW3D_TIP, self.show_3d),
        ], "bar_view")
        page.add_group(texts.RGROUP_DISPLAY, [
            self._nc_action("background", texts.NC_BACKGROUND, texts.NC_BACKGROUND_TIP,
                            self.choose_background),
            self.text_under_action,
        ], "bar_display")
        # Simulation und G-Code
        page = r.add_page("sim", texts.RIBBON_SIM)
        page.add_group(texts.RGROUP_SIM, [
            self._nc_action("simulation", texts.NC_SIM_RUN, texts.NC_SIM_TIP,
                            self.simulate_project),
        ], "bar_sim")
        page = r.add_page("gcode", texts.RIBBON_GCODE)
        page.add_group(texts.RGROUP_GCODE, [
            self._nc_action("gcode", texts.NC_GCODE_MAKE, texts.NC_GCODE_TIP,
                            self.show_gcode),
        ], "bar_gcode")

        r.setCurrentIndex(r.index_of("draw"))
        r.currentChanged.connect(self._ribbon_changed)
        r.tabBarClicked.connect(lambda i: self._ribbon_changed(i, force=True))
        # Menüleiste und Menüband zusammen über der ganzen Fensterbreite
        top = QWidget()
        col = QVBoxLayout(top)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(0)
        col.addWidget(self.menuBar())
        col.addWidget(r)
        self.setMenuWidget(top)

        snap = self.draw_page.snap_bar
        snap.setIconSize(QSize(TOOLBAR_ICON, TOOLBAR_ICON))
        self.addToolBar(Qt.ToolBarArea.BottomToolBarArea, snap)
        self.toolbars = [*r.all_toolbars(), snap]
        self.toolbars_menu.addAction(snap.toggleViewAction())
        self.draw_page.activated.connect(self._drawing_activated)
        self._default_state = self.saveState()
        text_under = self._settings.value(_KEY_TOOLBAR_TEXT, True)
        self.text_under_action.setChecked(str(text_under).lower() in ("true", "1"))
        self._set_toolbar_text(self.text_under_action.isChecked())

    def _ribbon_changed(self, index: int, force: bool = False) -> None:
        """Reiter im Menüband gewählt: passende Seite und Seitenleiste zeigen."""
        key = self.ribbon.key_at(index)
        page = RIBBON_PAGES.get(key, DRAW_TAB)
        if force or self.tabs.currentIndex() != TOOLS_TAB or key != "mill":
            self.tabs.setCurrentIndex(page)
        side = {"draw": self.layers_panel, "modify": self.layers_panel,
                "mill": self.templates_panel}.get(key)
        if side is not None:
            self.side_tabs.setCurrentWidget(side)

    def _page_changed(self, index: int) -> None:
        """Seite von außen gewechselt (z. B. „In Simulation prüfen“): Menüband nachziehen."""
        key = self.ribbon.key_at(self.ribbon.currentIndex())
        if RIBBON_PAGES.get(key) == index or (index == TOOLS_TAB and key == "mill"):
            return
        target = {PROJECT_TAB: "project", VECTORIZE_TAB: "image", DRAW_TAB: "draw",
                  TOOLS_TAB: "mill", SIM_TAB: "sim", GCODE_TAB: "gcode"}[index]
        self.ribbon.blockSignals(True)
        self.ribbon.setCurrentIndex(self.ribbon.index_of(target))
        self.ribbon.blockSignals(False)

    def _drawing_activated(self) -> None:
        """Zeichenbefehl gewählt: Zeichnung zeigen (Reiter bleibt, wenn er schon passt)."""
        if self.tabs.currentIndex() != DRAW_TAB:
            self.tabs.setCurrentIndex(DRAW_TAB)

    def _set_toolbar_text(self, on: bool) -> None:
        """Beschriftung unter den Symbolen (wie alphaCAM) oder nur Symbole."""
        style = (Qt.ToolButtonStyle.ToolButtonTextUnderIcon if on
                 else Qt.ToolButtonStyle.ToolButtonIconOnly)
        for bar in getattr(self, "toolbars", []):
            bar.setToolButtonStyle(style)
        self._settings.setValue(_KEY_TOOLBAR_TEXT, on)

    def reset_toolbars(self) -> None:
        """Seitenleisten und Fangleiste wieder an ihren Anfangsplatz und einblenden."""
        self.restoreState(self._default_state)
        for bar in self.toolbars:
            bar.setVisible(True)

    # --- Fräsen ------------------------------------------------------------
    def show_tools(self) -> None:
        """Werkzeugbibliothek zeigen (nochmal klicken: zurück zur Zeichnung)."""
        if self.tabs.currentIndex() == TOOLS_TAB:
            self.tabs.setCurrentIndex(DRAW_TAB)
        else:
            self.ribbon.setCurrentIndex(self.ribbon.index_of("mill"))
            self.tabs.setCurrentIndex(TOOLS_TAB)

    def show_templates(self) -> None:
        self.dock_side.show()
        self.side_tabs.setCurrentWidget(self.templates_panel)

    def show_operations(self) -> None:
        self.dock_side.show()
        self.side_tabs.setCurrentWidget(self.operations_panel)

    def selected_geometry(self) -> list[str]:
        """Gewählte Elemente der Zeichnung in Zeichnungsreihenfolge."""
        return [e.id for e in self.project.document.entities if e.id in self.canvas.selected]

    def new_operation(self, kind: str) -> Operation | None:
        """Tasche/Kontur aus den gewählten Konturen anlegen und das Einstellfenster öffnen."""
        ids = self.selected_geometry()
        if not ids:
            self.statusBar().showMessage(
                texts.OP_NEED_GEOMETRY.format(kind=texts.OP_TYPE_NAMES[kind]), 6000)
            return None
        op = self.ops_model.new(kind, ids)
        self.operations_panel.select(op.id)
        self.show_operations()
        self.statusBar().showMessage(
            texts.OPD_NEW_HINT.format(kind=texts.OP_TYPE_NAMES[kind]), 6000)
        self.open_operation_dialog(op.id)
        return op

    def open_operation_dialog(self, op_id: str) -> OperationDialog | None:
        """Einstellfenster einer Bearbeitung öffnen (nicht blockierend)."""
        op = self.ops_model.find(op_id)
        if op is None:
            return None
        dialog = OperationDialog(op, self.ops_model, self.selected_geometry, self)
        dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        dialog.accepted.connect(lambda: self._report_op(dialog.op))
        self.operation_dialog = dialog
        dialog.show()
        return dialog

    def _report_op(self, op: Operation) -> None:
        path = self.ops_model.paths.get(op.id)
        if path is not None:
            self.statusBar().showMessage(
                texts.OP_COMPUTED.format(name=op.name, moves=len(path.motions())), 6000)

    def apply_template(self, template: Template) -> list[Operation]:
        """Fräs-Vorlage auf die gewählten Konturen anwenden."""
        ids = self.selected_geometry()
        if not ids:
            self.statusBar().showMessage(texts.TPL_NEED_GEOMETRY.format(name=template.name), 8000)
            return []
        ops, missing = self.ops_model.from_template(template, ids)
        notes = [texts.TPL_TOOL_MISSING.format(dia=f"{d:g}") for d in missing]
        if ops:
            notes.insert(0, texts.TPL_APPLIED.format(name=template.name, count=len(ops)))
            self.operations_panel.select(ops[-1].id)
        else:
            notes.insert(0, texts.TPL_NOTHING.format(name=template.name))
        self.statusBar().showMessage(" ".join(notes), 10000)
        return ops

    def save_template(self, name: str | None = None) -> Template | None:
        """Gewählte Bearbeitung (bzw. alle mit derselben Kontur) als Vorlage speichern."""
        op = self.ops_model.find(self.operations_panel.current_id() or "")
        if op is None:
            self.statusBar().showMessage(texts.TPL_SAVE_NEED_OP, 6000)
            return None
        ops = [o for o in self.ops_model.ops if o.geometry == op.geometry] or [op]
        if name is None:
            tool = self.store.tools.get(op.tool)
            suggestion = f"{op.name} D{tool.diameter:02g} T{abs(op.depth):02g}" if tool else op.name
            name, ok = QInputDialog.getText(self, texts.TPL_SAVE_TITLE, texts.TPL_SAVE_LABEL,
                                            text=suggestion)
            if not ok or not name.strip():
                return None
        try:
            template = template_from_ops(name.strip(), texts.TPL_GROUP_OWN, ops, self.store.tools)
            self.store.put_template(template)
        except (DataFileError, OSError) as exc:
            QMessageBox.warning(self, texts.TITLE_ERROR, str(exc))
            return None
        self.templates_panel.select(template.name)
        self.statusBar().showMessage(texts.TPL_SAVED.format(name=template.name), 6000)
        return template

    def delete_template(self, name: str) -> None:
        answer = QMessageBox.question(self, texts.TPL_DELETE,
                                      texts.TPL_DELETE_ASK.format(name=name))
        if answer == QMessageBox.StandardButton.Yes:
            self.store.remove_template(name)

    # --- Bild --------------------------------------------------------------
    def _apply_vectorize(self) -> None:
        self.tabs.setCurrentIndex(VECTORIZE_TAB)
        self.vectorize_page.apply()

    # --- Ansicht -----------------------------------------------------------
    def choose_background(self) -> None:
        """Hintergrundfarbe der Zeichnung wählen (wird gespeichert)."""
        color = QColorDialog.getColor(self.canvas.bg_color, self, texts.NC_BACKGROUND)
        if color.isValid():
            self.set_background_color(color.name())

    def set_background_color(self, name: str) -> None:
        for canvas in (self.canvas, self.vectorize_page.canvas):
            canvas.set_bg_color(name)
        self._settings.setValue(_KEY_BG, name)

    def show_3d(self) -> None:
        """Schnelle 3D-Ansicht: Taschentiefen am Rohteil (Simulation ohne Werkzeugweg)."""
        self.ribbon.setCurrentIndex(self.ribbon.index_of("sim"))
        self.simulate_project()
        self.simulation_page.show_3d()

    def _build_status_bar(self) -> None:
        bar = self.statusBar()
        self.cursor_label = QLabel(texts.STATUS_CURSOR.format(x="–", y="–"))
        self.cursor_label.setObjectName("cursor_label")
        self.cursor_label.setMinimumWidth(170)
        self.rel_label = QLabel(texts.STATUS_CURSOR_REL_NONE)
        self.rel_label.setObjectName("rel_label")
        self.rel_label.setMinimumWidth(200)
        self.unit_label = QLabel(texts.STATUS_UNIT)
        self.machine_warning = QLabel()
        self.machine_warning.setObjectName("machine_warning")
        self.machine_warning.setStyleSheet(
            "background: #fff3b0; color: #5c4400; padding: 1px 6px; border-radius: 3px;"
        )
        bar.addPermanentWidget(self.machine_warning)
        bar.addPermanentWidget(self.cursor_label)
        bar.addPermanentWidget(self.rel_label)
        bar.addPermanentWidget(self.unit_label)
        bar.showMessage(texts.STATUS_READY)

    def _connect(self) -> None:
        self.canvas.cursor_moved.connect(self.show_cursor)
        self.canvas.selection_changed.connect(self._selection_changed)
        self.draw_page.message.connect(lambda text: self.statusBar().showMessage(text, 6000))
        self.vectorize_page.message.connect(lambda text: self.statusBar().showMessage(text, 6000))
        self.vectorize_page.background_changed.connect(self._background_changed)
        for page in (self.project_page, self.tools_page, self.gcode_page, self.simulation_page):
            page.message.connect(lambda text: self.statusBar().showMessage(text, 6000))
        self.project_page.stock_changed.connect(self._stock_changed)
        self.project_page.machine_changed.connect(self._machine_changed)
        self.project_page.name_changed.connect(self._mark_modified)
        self.store.machines_changed.connect(self._show_machine_warning)
        self.ops_model.modified.connect(self._mark_modified)
        self.ops_model.changed.connect(self._show_toolpaths)
        self.ops_model.changed.connect(self._program_changed)
        self.tabs.currentChanged.connect(self._tab_changed)
        self.tabs.currentChanged.connect(self._page_changed)
        self.templates_panel.apply_requested.connect(self.apply_template)
        self.templates_panel.save_requested.connect(self.save_template)
        self.templates_panel.delete_requested.connect(self.delete_template)
        self.gcode_page.simulate_requested.connect(self.simulate_gcode)
        self.simulation_page.project_requested.connect(self.simulate_project)
        self.store.tools_changed.connect(self.operations_panel.refresh)
        self.store.tools_changed.connect(self._program_changed)
        self.operations_panel.edit_requested.connect(self.edit_operation)
        self.operations_panel.current_changed.connect(self._operation_chosen)
        self._show_stock()
        self._show_machine_warning()
        if self.store.errors:
            self.statusBar().showMessage(
                texts.TOOL_FILE_ERRORS.format(errors=" ".join(self.store.errors)), 15000
            )
        self.layers_panel.current_changed.connect(self.draw_page.set_layer)
        self.project.document.changed.connect(self._doc_changed)

    def _show_about(self) -> None:
        QMessageBox.about(
            self, texts.ACTION_ABOUT.replace("&", ""), texts.ABOUT_TEXT.format(version=__version__)
        )

    # --- Anzeige -----------------------------------------------------------
    def show_cursor(self, world: Vec2) -> None:
        """Statuszeile: Cursor X/Y mit 3 Nachkommastellen, Abstand und Winkel zum letzten Punkt."""
        self.cursor_label.setText(texts.STATUS_CURSOR.format(x=_fmt(world.x), y=_fmt(world.y)))
        last = self.draw_page.last_point()
        if last is None:
            self.rel_label.setText(texts.STATUS_CURSOR_REL_NONE)
            return
        d = world - last
        angle = d.angle_deg() if d.length() > 0 else 0.0
        self.rel_label.setText(
            texts.STATUS_CURSOR_REL.format(dist=_fmt(d.length()), angle=_fmt(angle))
        )

    def _selection_changed(self) -> None:
        self.properties_panel.show_selection(self.project.document, self.canvas.selected)

    def _doc_changed(self) -> None:
        doc = self.project.document
        self.undo_action.setEnabled(doc.can_undo())
        self.undo_action.setText(
            texts.ACTION_UNDO_NAMED.format(name=doc.undo_name()) if doc.can_undo()
            else texts.ACTION_UNDO
        )
        self.redo_action.setEnabled(doc.can_redo())
        self._selection_changed()
        self.operations_panel.refresh()  # Kontur geändert → Bahn „veraltet“
        self._program_changed()
        self._update_title()

    def is_modified(self) -> bool:
        """Wurde die Zeichnung (oder das Hintergrundbild) seit dem Speichern geändert?"""
        return self._extra_modified or self.project.document.state != self._saved_state

    def _show_toolpaths(self) -> None:
        self.canvas.toolpaths = self.ops_model.visible_paths()
        self.canvas.update()

    def _program_changed(self) -> None:
        """Bearbeitungen, Rohteil oder Maschine geändert: G-Code und Simulation veraltet."""
        self.gcode_page.mark_stale()
        self.simulation_page.mark_stale()

    def _tab_changed(self, index: int) -> None:
        if index == GCODE_TAB:
            self.gcode_page.refresh_if_stale()
        elif index == SIM_TAB and self.simulation_page.stale:
            self.simulate_project()

    def simulate_project(self) -> None:
        """G-Code aus den Bearbeitungen erzeugen und simulieren."""
        text = self.gcode_page.generate()
        self.simulation_page.load_gcode(text)

    def simulate_gcode(self, text: str) -> None:
        """Erzeugten G-Code im Reiter „6 Simulation“ prüfen."""
        self.simulation_page.load_gcode(text)
        self.tabs.setCurrentIndex(SIM_TAB)

    def _operation_chosen(self, op_id: str) -> None:
        """Bearbeitung in der Seitenleiste gewählt: Bahn und Konturen hervorheben."""
        self.canvas.active_op = op_id
        op = self.ops_model.find(op_id)
        if op is not None:
            self.canvas.set_selection(set(op.geometry)
                                      & {e.id for e in self.project.document.entities})
        self.canvas.update()

    def edit_operation(self, op_id: str) -> None:
        """Einstellfenster der Bearbeitung öffnen (Doppelklick oder „Ändern“)."""
        self.open_operation_dialog(op_id)

    def show_gcode(self) -> None:
        """G-Code erzeugen und zeigen."""
        self.tabs.setCurrentIndex(GCODE_TAB)
        self.gcode_page.generate()

    def _mark_modified(self) -> None:
        self._extra_modified = True
        self._update_title()

    def _show_stock(self) -> None:
        rect = stock_rect(self.project.stock)
        self.canvas.set_stock_rect(rect)
        self.vectorize_page.canvas.set_stock_rect(rect)

    def _stock_changed(self) -> None:
        """Rohteil geändert: Rahmen neu zeichnen, Material für die Schnittdaten vorwählen."""
        self._show_stock()
        self.tools_page.set_material(self.project.stock.material)
        self.operations_panel.refresh()
        self._program_changed()
        self._mark_modified()

    def _machine_changed(self) -> None:
        self._show_machine_warning()
        self._program_changed()
        self.operations_panel.refresh()
        self.tools_page.update_result()
        self._mark_modified()

    def _show_machine_warning(self) -> None:
        """Gelbe Warnung in der Statuszeile, solange Maschinenwerte fehlen."""
        machine = self.project_page.machine()
        missing = machine.missing()
        self.machine_warning.setVisible(bool(missing))
        if missing:
            self.machine_warning.setText(
                texts.MACHINE_STATUS_MISSING.format(name=machine.name, fields=", ".join(missing))
            )
        self.machine_warning.setToolTip(texts.MACHINE_EDIT)

    def _background_changed(self) -> None:
        """Bild oder Lage geändert: ins Projekt übernehmen und auch beim Zeichnen zeigen."""
        self.project.background_image = self.vectorize_page.bg
        self.canvas.background = self.vectorize_page.drawable_background()
        self.canvas.update()
        self._extra_modified = True
        self._update_title()

    def _update_title(self) -> None:
        name = self.path.name if self.path else texts.UNTITLED
        star = "*" if self.is_modified() else ""
        self.setWindowTitle(f"{name}{star} – {texts.WINDOW_TITLE}")

    # --- Bearbeiten --------------------------------------------------------
    def undo(self) -> None:
        """Letzte Änderung zurücknehmen."""
        self.project.document.undo()

    def redo(self) -> None:
        """Zurückgenommene Änderung wiederholen."""
        self.project.document.redo()

    def delete_selected(self) -> None:
        """Ausgewählte Elemente löschen."""
        count = self.canvas.delete_selected()
        if count:
            self.statusBar().showMessage(texts.MSG_DELETED.format(count=count), 4000)

    def edit_shortcuts(self) -> None:
        """Dialog Tastenbelegung; Änderungen gelten sofort und werden gespeichert."""
        dialog = ShortcutsDialog(load_keys(self._settings), self)
        if dialog.exec():
            self.set_shortcuts(dialog.keys())

    def set_shortcuts(self, keys: dict[str, str]) -> None:
        """Neue Tastenbelegung übernehmen und speichern."""
        save_keys(self._settings, keys)
        self.draw_page.snap_bar.apply_keys(keys)

    # --- Dateien -----------------------------------------------------------
    def _set_project(self, project: Project, path: Path | None) -> None:
        self.project.document.changed.disconnect(self._doc_changed)
        self.project = project
        self.path = path
        self._saved_state = project.document.state
        project.document.changed.connect(self._doc_changed)
        self.draw_page.select_mode()
        self.canvas.set_document(project.document)
        self.vectorize_page.set_document(project.document)
        bg = project.background_image
        if bg is not None and path is not None and not Path(bg.path).is_absolute():
            # relativer Bildpfad: bezogen auf den Ordner der Projektdatei
            bg = replace(bg, path=str(path.parent / bg.path))
            project.background_image = bg
        self.vectorize_page.set_background(bg)
        self.canvas.background = self.vectorize_page.drawable_background()
        self.project_page.set_project(project)
        self.tools_page.set_material(project.stock.material)
        self.ops_model.set_project(project)
        self._show_stock()
        self._show_machine_warning()
        self._extra_modified = False
        self.vectorize_page.canvas.zoom_all()
        self.layers_panel.set_document(project.document)
        self.canvas.zoom_all()
        self._doc_changed()

    def _ask_save(self) -> bool:
        """Bei Änderungen fragen. False = Vorgang abbrechen."""
        if not self.is_modified():
            return True
        answer = QMessageBox.question(
            self,
            texts.TITLE_UNSAVED,
            texts.ASK_SAVE_CHANGES,
            QMessageBox.StandardButton.Save
            | QMessageBox.StandardButton.Discard
            | QMessageBox.StandardButton.Cancel,
        )
        if answer == QMessageBox.StandardButton.Save:
            return self.save()
        return answer == QMessageBox.StandardButton.Discard

    def _last_dir(self) -> str:
        value = self._settings.value(_KEY_LAST_DIR)
        return str(value) if value else str(Path.home())

    def _remember_dir(self, path: Path) -> None:
        self._settings.setValue(_KEY_LAST_DIR, str(path.parent))

    def new_project(self) -> None:
        """Neues, leeres Projekt."""
        if self._ask_save():
            self._set_project(Project(), None)

    def open_project(self) -> None:
        """Projektdatei wählen und öffnen."""
        if not self._ask_save():
            return
        name, _ = QFileDialog.getOpenFileName(
            self, texts.TITLE_OPEN, self._last_dir(), texts.FILTER_PROJECT
        )
        if name:
            self.load(Path(name))

    def open_example(self) -> bool:
        """Mitgeliefertes Beispielprojekt öffnen (als neues, ungespeichertes Projekt)."""
        if not self._ask_save():
            return False
        if not self.load(EXAMPLE_PROJECT):
            return False
        self.path = None  # nicht in den Programmordner zurückspeichern
        self._extra_modified = True
        self._update_title()
        return True

    def load(self, path: Path) -> bool:
        """Projektdatei laden. Fehler werden angezeigt."""
        try:
            project = load_project(path)
        except (OSError, ProjectFileError) as exc:
            QMessageBox.critical(self, texts.TITLE_ERROR, str(exc))
            return False
        self._remember_dir(path)
        self._set_project(project, path)
        self.statusBar().showMessage(texts.MSG_LOADED.format(path=path), 5000)
        return True

    def save(self) -> bool:
        """Speichern; ohne Dateinamen wie „Speichern unter“."""
        if self.path is None:
            return self.save_as()
        return self.save_to(self.path)

    def save_as(self) -> bool:
        """Dateinamen wählen und speichern."""
        name, _ = QFileDialog.getSaveFileName(
            self, texts.TITLE_SAVE, self._last_dir(), texts.FILTER_PROJECT
        )
        if not name:
            return False
        path = Path(name)
        if path.suffix.lower() != ".omp":
            path = path.with_suffix(".omp")
        return self.save_to(path)

    def save_to(self, path: Path) -> bool:
        """Projekt in ``path`` speichern."""
        try:
            save_project(path, self.project)
        except OSError as exc:
            QMessageBox.critical(self, texts.TITLE_ERROR, str(exc))
            return False
        self.path = path
        self._saved_state = self.project.document.state
        self._extra_modified = False
        self._remember_dir(path)
        self._update_title()
        self.statusBar().showMessage(texts.MSG_SAVED.format(path=path), 5000)
        return True

    def import_dxf(self) -> None:
        """DXF-Datei wählen und in die Zeichnung übernehmen."""
        name, _ = QFileDialog.getOpenFileName(
            self, texts.TITLE_IMPORT_DXF, self._last_dir(), texts.FILTER_DXF
        )
        if name:
            self.import_dxf_file(Path(name))

    def import_dxf_file(self, path: Path) -> int:
        """DXF lesen; jede DXF-Ebene wird zu einer Ebene (gleichnamige werden benutzt)."""
        try:
            result = read_dxf(path)
        except DxfError as exc:
            QMessageBox.critical(self, texts.TITLE_ERROR, str(exc))
            return 0
        doc: Document = self.project.document
        with doc.transaction(texts.ACTION_IMPORT_DXF.replace("&", "").rstrip(" …")):
            by_name = {layer.name: layer.id for layer in doc.layers}
            for e in result.entities:
                if e.layer not in by_name:
                    layer = Layer(new_id(), e.layer)
                    doc.add_layer(layer)
                    by_name[e.layer] = layer.id
                doc.add(with_layer(e, by_name[e.layer]))
        self._remember_dir(path)
        self.canvas.zoom_all()
        text = texts.MSG_DXF_IMPORTED.format(count=len(result.entities))
        if result.warnings:
            text += " " + " ".join(result.warnings)
        self.statusBar().showMessage(text, 8000)
        return len(result.entities)

    def export_dxf(self) -> None:
        """Sichtbare Zeichnung als DXF speichern (DXF-Ebenen = Ebenennamen)."""
        name, _ = QFileDialog.getSaveFileName(
            self, texts.TITLE_EXPORT_DXF, self._last_dir(), texts.FILTER_DXF
        )
        if not name:
            return
        path = Path(name)
        if path.suffix.lower() != ".dxf":
            path = path.with_suffix(".dxf")
        doc = self.project.document
        names = {layer.id: layer.name for layer in doc.layers}
        entities = [with_layer(e, names[e.layer]) for e in doc.visible_entities()]
        try:
            export_dxf(path, entities)
        except OSError as exc:
            QMessageBox.critical(self, texts.TITLE_ERROR, str(exc))
            return
        self._remember_dir(path)
        self.statusBar().showMessage(texts.MSG_DXF_EXPORTED.format(count=len(entities)), 5000)

    # --- Einstellungen -----------------------------------------------------
    def _restore_settings(self) -> None:
        # Erst die Seitenleisten, dann die Fenstergröße – sonst verschiebt
        # restoreState die Breite wieder.
        state = self._settings.value(_KEY_STATE)
        if isinstance(state, QByteArray):
            self.restoreState(state)
        geometry = self._settings.value(_KEY_GEOMETRY)
        if isinstance(geometry, QByteArray):
            self.restoreGeometry(geometry)

    def save_settings(self) -> None:
        """Fenstergröße, -position und Lage der Seitenleisten speichern."""
        self._settings.setValue(_KEY_GEOMETRY, self.saveGeometry())
        self._settings.setValue(_KEY_STATE, self.saveState())
        self._settings.sync()

    def showEvent(self, event: object) -> None:  # Qt-Methodenname
        super().showEvent(event)  # type: ignore[arg-type]
        if not getattr(self, "_shown_once", False):
            self._shown_once = True
            self.canvas.zoom_all()

    def closeEvent(self, event: QCloseEvent) -> None:  # Qt-Methodenname
        if self.ask_before_close and not self._ask_save():
            event.ignore()
            return
        self.save_settings()
        super().closeEvent(event)
