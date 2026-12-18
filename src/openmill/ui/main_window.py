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
    QDockWidget,
    QFileDialog,
    QLabel,
    QMainWindow,
    QMessageBox,
    QTabWidget,
    QToolBar,
    QVBoxLayout,
    QWidget,
)

from openmill import __version__
from openmill.cam.datafiles import default_data_dir
from openmill.cam.stock import stock_rect
from openmill.core.document import Document, Layer
from openmill.core.entities import with_layer
from openmill.core.units import new_id
from openmill.core.vec import Vec2
from openmill.io.dxf_io import DxfError, export_dxf, read_dxf
from openmill.io.project_file import Project, ProjectFileError, load_project, save_project
from openmill.ui import texts
from openmill.ui.data_store import DataStore
from openmill.ui.dialogs.shortcuts_dialog import ShortcutsDialog
from openmill.ui.draw_page import DrawPage
from openmill.ui.gcode_page import GcodePage
from openmill.ui.icons import icon
from openmill.ui.operations_model import OperationsModel
from openmill.ui.operations_page import OperationsPage
from openmill.ui.panels.layers import LayersPanel
from openmill.ui.panels.operations import OperationsPanel
from openmill.ui.panels.properties import PropertiesPanel
from openmill.ui.project_page import ProjectPage
from openmill.ui.shortcuts import load_keys, save_keys
from openmill.ui.simulation_page import SimulationPage
from openmill.ui.tools_page import ToolsPage
from openmill.ui.vectorize_page import VectorizePage

EXAMPLE_PROJECT = default_data_dir() / "examples" / "Beispiel_Shadowboard.omp"
"""Mitgeliefertes Beispiel (Hilfe → Beispielprojekt öffnen, Selbsttest)."""
_KEY_GEOMETRY = "main_window/geometry"
_KEY_STATE = "main_window/state"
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
"""Index des Reiters „4 Werkzeuge“."""
OPS_TAB = 4
"""Index des Reiters „5 Bearbeitungen“."""
SIM_TAB = 5
"""Index des Reiters „6 Simulation“."""
GCODE_TAB = 6
"""Index des Reiters „7 G-Code ausgeben“."""


def _placeholder_page() -> QWidget:
    """Leere Seite mit Hinweis, solange der Arbeitsschritt noch fehlt."""
    page = QWidget()
    layout = QVBoxLayout(page)
    label = QLabel(texts.TAB_PLACEHOLDER)
    label.setAlignment(Qt.AlignmentFlag.AlignCenter)
    label.setStyleSheet("color: #6b7280;")
    layout.addWidget(label)
    return page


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
        self.operations_page = OperationsPage(self.project.document, self.ops_model)
        self.operations_panel = OperationsPanel(self.ops_model)
        self.gcode_page = GcodePage(
            self.ops_model, self.project_page.machine, lambda: self.project.name, self._last_dir
        )
        self.simulation_page = SimulationPage(
            lambda: self.store.tools, lambda: self.project.stock, self.project_page.machine
        )
        self._extra_modified = False
        """Bild, Rohteil oder Maschine seit dem Speichern geändert (nicht im Undo der Zeichnung)."""

        self.tabs = QTabWidget()
        self.tabs.setObjectName("tabs")
        for i, title in enumerate(texts.TABS):
            pages: dict[int, QWidget] = {
                PROJECT_TAB: self.project_page,
                VECTORIZE_TAB: self.vectorize_page,
                DRAW_TAB: self.draw_page,
                TOOLS_TAB: self.tools_page,
                OPS_TAB: self.operations_page,
                SIM_TAB: self.simulation_page,
                GCODE_TAB: self.gcode_page,
            }
            page = pages.get(i) or _placeholder_page()
            self.tabs.addTab(page, title)
        self.tabs.setCurrentIndex(DRAW_TAB)  # „3 Zeichnen“ ist der Hauptarbeitsplatz
        self.setCentralWidget(self.tabs)

        self.layers_panel = LayersPanel(self.project.document)
        self.properties_panel = PropertiesPanel()
        self.dock_operations = self._add_dock(
            texts.DOCK_OPERATIONS, Qt.DockWidgetArea.LeftDockWidgetArea, self.operations_panel
        )
        self.dock_layers = self._add_dock(
            texts.DOCK_LAYERS, Qt.DockWidgetArea.LeftDockWidgetArea, self.layers_panel
        )
        self.dock_properties = self._add_dock(
            texts.DOCK_PROPERTIES, Qt.DockWidgetArea.RightDockWidgetArea, self.properties_panel
        )

        self._build_menus()
        self._build_toolbars()
        self._build_status_bar()
        self._connect()
        self._restore_settings()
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
        file_menu.addAction(self._action(texts.ACTION_SAVE_AS, self.save_as, sk.SaveAs))
        file_menu.addSeparator()
        file_menu.addAction(self._action(texts.ACTION_IMPORT_DXF, self.import_dxf, None))
        file_menu.addAction(self._action(texts.ACTION_EXPORT_DXF, self.export_dxf, None))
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
        help_menu.addAction(self._action(texts.ACTION_EXAMPLE, self.open_example, None))
        help_menu.addAction(self._action(texts.ACTION_ABOUT, self._show_about, None))

    def _toolbar(self, title: str, name: str) -> QToolBar:
        bar = QToolBar(title, self)
        bar.setObjectName(name)  # nötig, damit saveState die Lage speichert
        bar.setIconSize(QSize(TOOLBAR_ICON, TOOLBAR_ICON))
        return bar

    def _build_toolbars(self) -> None:
        """Verschiebbare Werkzeugleisten, angeordnet wie das alphaCAM-Menüband.

        Oben in drei Reihen: Datei und Zeichnen (Linien, Kreise, Bögen);
        Rechtecke, Formen, Ändern, Trimmen; Kontur und NC. Unten: Fangfunktionen.
        Lage, Sichtbarkeit und Abdocken merkt sich das Programm.
        """
        top = Qt.ToolBarArea.TopToolBarArea
        file_bar = self._toolbar(texts.BAR_FILE, "bar_file")
        for a in (self.new_action, self.open_action, self.save_action, None,
                  self.undo_action, self.redo_action, None, self.zoom_action):
            if a is None:
                file_bar.addSeparator()
            else:
                file_bar.addAction(a)
        self.addToolBar(top, file_bar)
        bars = self.draw_page.toolbars  # Linie, Kreis, Bogen, Rechteck, Formen, Ändern, …
        for i, bar in enumerate(bars):
            bar.setIconSize(QSize(TOOLBAR_ICON, TOOLBAR_ICON))
            if i in (3, 7):  # drei Reihen, passt auch auf 1440 Pixel Breite
                self.addToolBarBreak(top)
            self.addToolBar(top, bar)
        nc_bar = self._toolbar(texts.BAR_NC, "bar_nc")
        self.nc_actions: dict[str, QAction] = {}
        for key, text, tip, slot in (
            ("tools", texts.NC_TOOLS, texts.NC_TOOLS_TIP,
             lambda: self.tabs.setCurrentIndex(TOOLS_TAB)),
            ("pocket", texts.NC_POCKET, texts.NC_POCKET_TIP, lambda: self.new_operation("pocket")),
            ("profile", texts.NC_PROFILE, texts.NC_PROFILE_TIP,
             lambda: self.new_operation("profile")),
            ("compute_all", texts.NC_COMPUTE, texts.NC_COMPUTE_TIP, self.ops_model.compute_stale),
            ("simulation", texts.NC_SIM, texts.NC_SIM_TIP,
             lambda: self.tabs.setCurrentIndex(SIM_TAB)),
            ("gcode", texts.NC_GCODE, texts.NC_GCODE_TIP,
             lambda: self.tabs.setCurrentIndex(GCODE_TAB)),
        ):
            action = QAction(icon(key), text, self)
            action.setObjectName(f"nc_{key}")
            action.setToolTip(tip)
            action.triggered.connect(slot)
            nc_bar.addAction(action)
            self.nc_actions[key] = action
            if key in ("tools", "compute_all"):
                nc_bar.addSeparator()
        self.addToolBar(top, nc_bar)
        snap = self.draw_page.snap_bar
        snap.setIconSize(QSize(TOOLBAR_ICON, TOOLBAR_ICON))
        self.addToolBar(Qt.ToolBarArea.BottomToolBarArea, snap)
        self.toolbars = [file_bar, *bars, nc_bar, snap]
        for bar in self.toolbars:
            self.toolbars_menu.addAction(bar.toggleViewAction())
        self.draw_page.activated.connect(lambda: self.tabs.setCurrentIndex(DRAW_TAB))
        self._default_state = self.saveState()
        text_under = self._settings.value(_KEY_TOOLBAR_TEXT, True)
        self.text_under_action.setChecked(str(text_under).lower() in ("true", "1"))
        self._set_toolbar_text(self.text_under_action.isChecked())

    def _set_toolbar_text(self, on: bool) -> None:
        """Beschriftung unter den Symbolen (wie alphaCAM) oder nur Symbole."""
        style = (Qt.ToolButtonStyle.ToolButtonTextUnderIcon if on
                 else Qt.ToolButtonStyle.ToolButtonIconOnly)
        for bar in getattr(self, "toolbars", []):
            bar.setToolButtonStyle(style)
        self._settings.setValue(_KEY_TOOLBAR_TEXT, on)

    def reset_toolbars(self) -> None:
        """Alle Leisten wieder an ihren Anfangsplatz und einblenden."""
        self.restoreState(self._default_state)
        for bar in self.toolbars:
            bar.setVisible(True)

    def new_operation(self, kind: str) -> None:
        """Tasche/Kontur aus der Leiste: nimmt die Auswahl der Zeichnung mit."""
        if self.tabs.currentIndex() != OPS_TAB:
            self.operations_page.canvas.set_selection(set(self.canvas.selected))
        if self.operations_page.create_op(kind) is not None:
            self.tabs.setCurrentIndex(OPS_TAB)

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
        for page in (self.project_page, self.tools_page, self.operations_page,
                     self.gcode_page, self.simulation_page):
            page.message.connect(lambda text: self.statusBar().showMessage(text, 6000))
        self.project_page.stock_changed.connect(self._stock_changed)
        self.project_page.machine_changed.connect(self._machine_changed)
        self.project_page.name_changed.connect(self._mark_modified)
        self.store.machines_changed.connect(self._show_machine_warning)
        self.ops_model.modified.connect(self._mark_modified)
        self.ops_model.changed.connect(self._show_toolpaths)
        self.ops_model.changed.connect(self._program_changed)
        self.tabs.currentChanged.connect(self._tab_changed)
        self.gcode_page.simulate_requested.connect(self.simulate_gcode)
        self.simulation_page.project_requested.connect(self.simulate_project)
        self.store.tools_changed.connect(self.operations_panel.refresh)
        self.store.tools_changed.connect(self._program_changed)
        self.operations_panel.edit_requested.connect(self.edit_operation)
        self.operations_panel.current_changed.connect(self._operation_chosen)
        self.operations_page.current_changed.connect(self.operations_panel.select)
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
        """Bearbeitung in der Seitenleiste gewählt: Bahn hervorheben, Formular füllen."""
        self.canvas.active_op = op_id
        self.canvas.update()
        self.operations_page.show_op(op_id)

    def edit_operation(self, op_id: str) -> None:
        """Bearbeitung im Reiter „5 Bearbeitungen“ öffnen."""
        self.tabs.setCurrentIndex(OPS_TAB)
        self.operations_page.show_op(op_id)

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
        self.operations_page.set_document(project.document)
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
