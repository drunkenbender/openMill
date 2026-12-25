"""Hauptfenster: Menüband, Seiten, linke Leiste, Menüs, Statuszeile.

Ab 0.9.3 nach Eriks Liste: oben ein Menüband mit den Reitern Datei, Projekt,
Bearbeiten, Ansicht, Geometrie und NC-Pfade (große Symbole, Gruppen mit
Überschrift). „Datei“ zeigt eine eigene Seite mit den zuletzt verwendeten
Dateien. Links der Projektmanager auf allen Reitern: Ebenen (darunter die
Maschinenkonfiguration), Vorlagen, Bearbeitungen und Simulation. Unten die
Eingabezeile und die Statusleiste mit X/Y und RASTER/ORTHO/AUTO.

Fenstergröße, -position und die Lage der Seitenleisten werden beim Beenden in
den Einstellungen gespeichert (Windows: Registry, Linux: ~/.config/OpenMill)
und beim nächsten Start wiederhergestellt.

Ab M2 ist der Reiter „3 Zeichnen“ belegt (:class:`DrawPage`), dazu Ebenen-
und Eigenschaften-Panel sowie Datei-Menü (Projekt öffnen/speichern, DXF) und
Rückgängig/Wiederholen.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QByteArray, QEvent, QPoint, QSettings, QSize, Qt, QTimer
from PySide6.QtGui import (
    QAction,
    QCloseEvent,
    QColor,
    QGuiApplication,
    QKeySequence,
    QPageLayout,
    QPainter,
)
from PySide6.QtPrintSupport import QPrintDialog, QPrinter, QPrintPreviewDialog
from PySide6.QtWidgets import (
    QApplication,
    QColorDialog,
    QDialog,
    QDialogButtonBox,
    QDockWidget,
    QFileDialog,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSplitter,
    QTabWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from openmill import __version__
from openmill.cam.datafiles import DataFileError, default_data_dir
from openmill.cam.operations import Operation
from openmill.cam.stock import DEFAULT_STOCK_COLOR, stock_rect
from openmill.cam.templates import Template, template_from_ops
from openmill.core.document import Document, Layer
from openmill.core.entities import is_closed, with_layer
from openmill.core.units import new_id
from openmill.core.vec import Vec2
from openmill.io.dxf_io import DxfError, export_dxf, read_dxf
from openmill.io.project_file import Project, ProjectFileError, load_project, save_project
from openmill.ui import texts
from openmill.ui.backstage import BackstagePage, add_recent
from openmill.ui.data_store import DataStore
from openmill.ui.dialogs.depth_dialog import DepthDialog
from openmill.ui.dialogs.operation_dialog import OperationDialog
from openmill.ui.dialogs.shortcuts_dialog import ShortcutsDialog
from openmill.ui.dialogs.template_dialog import TemplateDialog, unique_name
from openmill.ui.dialogs.tool_side_dialog import ToolSideDialog, flipped
from openmill.ui.draw_page import DrawPage
from openmill.ui.gcode_page import GcodePage
from openmill.ui.icons import icon
from openmill.ui.operations_model import OperationsModel
from openmill.ui.panels.layers import LayersPanel
from openmill.ui.panels.machine_tree import MachineTree
from openmill.ui.panels.operations import OperationsPanel
from openmill.ui.panels.properties import PropertiesPanel
from openmill.ui.panels.templates import TemplatesPanel
from openmill.ui.pie_menu import PieMenu
from openmill.ui.project_page import ProjectPage
from openmill.ui.ribbon import Ribbon, Small, Variants
from openmill.ui.shortcuts import load_keys, save_keys
from openmill.ui.simulation_page import SimulationPage
from openmill.ui.tools.base import PickTool
from openmill.ui.tools.catalog import GROUPS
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
"""Platzhalter: „Maschine & Rohteil“ ist seit 0.9.14 ein eigenes Fenster."""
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
BACKSTAGE_TAB = 6
"""Index der Datei-Seite (Reiter „Datei“)."""
PAGE_RIBBON = {PROJECT_TAB: "project", VECTORIZE_TAB: "project", TOOLS_TAB: "nc",
               GCODE_TAB: "project", BACKSTAGE_TAB: "file"}
"""Welcher Reiter des Menübands zu einer Seite gehört (Zeichnung: Reiter bleibt)."""
_KEY_GRADIENT = "view/gradient"


def _scrollable(page: QWidget) -> QScrollArea:
    """Hohe Seiten scrollen statt das Fenster zu vergrößern (kleine Bildschirme)."""
    area = QScrollArea()
    area.setWidget(page)
    area.setWidgetResizable(True)
    area.setFrameShape(QScrollArea.Shape.NoFrame)
    return area


class DonePage(QWidget):
    """Seite mit Leiste oben: „Fertig – zurück zur Zeichnung“.

    Erik (Video 22.12.): aus der Werkzeugbibliothek fand er nicht mehr heraus.
    """

    def __init__(self, inner: QWidget, title: str, done: Callable[[], None]) -> None:
        super().__init__()
        self.inner = inner
        bar = QHBoxLayout()
        bar.setContentsMargins(8, 6, 8, 0)
        caption = QLabel(f"<b style='font-size:13pt'>{title}</b>")
        self.done_button = QPushButton(icon("exit"), texts.PAGE_DONE)
        self.done_button.setObjectName("page_done")
        self.done_button.setToolTip(texts.PAGE_DONE_TIP)
        self.done_button.setMinimumHeight(34)
        self.done_button.setStyleSheet("QPushButton { font-weight: bold; padding: 4px 14px; }")
        self.done_button.clicked.connect(done)
        bar.addWidget(caption)
        bar.addStretch(1)
        bar.addWidget(self.done_button)
        col = QVBoxLayout(self)
        col.setContentsMargins(0, 0, 0, 0)
        col.addLayout(bar)
        col.addWidget(inner, 1)


def page_widget(tabs: QTabWidget, index: int) -> QWidget | None:
    """Seite ohne Fertig-Leiste und Scroll-Hülle."""
    widget = tabs.widget(index)
    if isinstance(widget, DonePage):
        widget = widget.inner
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
        self._dock_before_backstage: list[bool] | None = None
        self._extra_modified = False
        """Bild, Rohteil oder Maschine seit dem Speichern geändert (nicht im Undo der Zeichnung)."""

        # Seiten in der Mitte; gewechselt wird über das Menüband (Reiterleiste verborgen).
        self.tabs = QTabWidget()
        self.tabs.setObjectName("tabs")
        self.tabs.tabBar().hide()
        self.tabs.setDocumentMode(True)
        # Erik (Video 6, 25.12.): Maschine & Rohteil als eigenes Fenster obendrüber,
        # mit Kreuz bzw. „Schließen“. Der Platz in der Seitenleiste bleibt leer.
        self.project_window = QDialog(self)
        self.project_window.setObjectName("project_window")
        self.project_window.setWindowTitle(texts.PAGE_PROJECT)
        self.project_window.setModal(False)
        pw_layout = QVBoxLayout(self.project_window)
        pw_layout.addWidget(self.project_page, 1)
        pw_close = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        pw_close.button(QDialogButtonBox.StandardButton.Close).setText(texts.TSD_CLOSE)
        pw_close.rejected.connect(self.project_window.close)
        pw_layout.addWidget(pw_close)
        self.project_window.resize(900, 560)
        for page, title in (
            (QWidget(), texts.PAGE_PROJECT), (self.vectorize_page, texts.PAGE_IMAGE),
            (self.draw_page, texts.PAGE_DRAW),
            (DonePage(_scrollable(self.tools_page), texts.PAGE_TOOLS, self._tools_done),
             texts.PAGE_TOOLS),
            (_scrollable(self.simulation_page), texts.PAGE_SIM),
            (self.gcode_page, texts.PAGE_GCODE),
        ):
            self.tabs.addTab(page, title)
        self.backstage = BackstagePage(self._settings, {
            "new": self.new_project, "open": self.open_project, "save": self.save,
            "save_as": self.save_as, "print": self.print_drawing,
            "preview": self.print_preview, "options": self.edit_shortcuts,
            "quit": self.close, "example": self.open_example,
        }, self.project_info)
        self.tabs.addTab(_scrollable(self.backstage), texts.PAGE_BACKSTAGE)
        self.tabs.setCurrentIndex(DRAW_TAB)  # Zeichnen ist der Hauptarbeitsplatz
        # Erik (Video 3, 25.12.): Fenster ließ sich nicht verkleinern. Feste
        # Mindestbreiten statt der (unter Windows breiteren) Inhaltsbreiten.
        self.tabs.setMinimumWidth(480)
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
        self.machine_tree = MachineTree()
        layers_split = QSplitter(Qt.Orientation.Vertical)
        layers_split.setObjectName("layers_split")
        layers_split.addWidget(self.layers_panel)
        layers_split.addWidget(self.machine_tree)
        layers_split.setStretchFactor(0, 3)
        layers_split.setStretchFactor(1, 1)
        sim_scroll = _scrollable(self.simulation_page.panel)
        # Unten Symbol und Name (Erik fand „Vorlagen“ ohne Namen nicht).
        self.side_tabs.setIconSize(QSize(18, 18))
        self.side_tabs.tabBar().setExpanding(True)
        self.side_tabs.tabBar().setUsesScrollButtons(True)  # schmales Fenster: blättern
        self.side_tabs.setStyleSheet("QTabBar::tab { padding: 4px 5px; }")
        for widget, key, name in (
            (layers_split, "layers", texts.DOCK_LAYERS),
            (self.templates_panel, "templates", texts.DOCK_TEMPLATES),
            (self.operations_panel, "operations", texts.DOCK_OPERATIONS),
            (sim_scroll, "simulation", texts.DOCK_SIM),
        ):
            i = self.side_tabs.addTab(widget, icon(key), name)
            self.side_tabs.setTabToolTip(i, name)
            self.side_tabs.tabBar().setTabData(i, name)
        self.sim_side = sim_scroll
        self.layers_side = layers_split
        self.dock_side = self._add_dock(
            texts.DOCK_SIDE, Qt.DockWidgetArea.LeftDockWidgetArea, self.side_tabs
        )
        # Startbreite 430 (alle Reiternamen lesbar), schmaler ziehen geht bis 300
        self.dock_side.setMinimumWidth(300)
        self.resizeDocks([self.dock_side], [430], Qt.Orientation.Horizontal)
        self.dock_operations = self.dock_layers = self.dock_side
        self.dock_properties = self._add_dock(
            texts.DOCK_PROPERTIES, Qt.DockWidgetArea.RightDockWidgetArea, self.properties_panel
        )

        # Hell/dunkel: Windows kann im laufenden Betrieb umschalten (Erik, 24.12.)
        self._theme_timer = QTimer(self)
        self._theme_timer.setSingleShot(True)
        self._theme_timer.setInterval(50)
        self._theme_timer.timeout.connect(self.refresh_theme)
        QGuiApplication.styleHints().colorSchemeChanged.connect(
            lambda _s: self._theme_timer.start())
        self._recompute_timer = QTimer(self)
        self._recompute_timer.setSingleShot(True)
        self._recompute_timer.setInterval(300)
        self._recompute_timer.timeout.connect(self._recompute)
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
        dock.setMinimumWidth(180)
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
        self.classic_menu = self.menuBar()
        """Alte Menüleiste: nur noch Halter der Aktionen, ausgeblendet (Erik, 24.12.)."""
        file_menu = self.file_menu = self.menuBar().addMenu(texts.MENU_FILE)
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
        self.select_all_action = self._action(texts.ACTION_SELECT_ALL, self.canvas.select_all,
                                              sk.SelectAll, "select")
        edit_menu.addAction(self.select_all_action)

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
        self.reset_toolbars_action = self._action(texts.ACTION_TOOLBARS_RESET,
                                                  self.reset_toolbars, None, "settings")
        view_menu.addAction(self.reset_toolbars_action)

        extras_menu = self.menuBar().addMenu(texts.MENU_EXTRAS)
        extras_menu.addAction(self._action(texts.ACTION_SHORTCUTS, self.edit_shortcuts, None))

        help_menu = self.menuBar().addMenu(texts.MENU_HELP)
        self.example_action = self._action(texts.ACTION_EXAMPLE, self.open_example, None,
                                           "project")
        help_menu.addAction(self.example_action)
        help_menu.addAction(self._action(texts.ACTION_ABOUT, self._show_about, None))

    def _hide_menu_bar(self) -> None:
        """Klassische Menüleiste ausblenden: alles steht im Menüband (Erik, 24.12.).

        Die Aktionen hängen danach direkt am Fenster, damit ihre Tasten
        (Strg+S, Strg+Z, Entf …) weiter wirken.
        """
        def collect(actions: list[QAction]) -> None:
            for a in actions:
                menu = a.menu()
                if isinstance(menu, QMenu):
                    collect(menu.actions())
                elif not a.isSeparator():
                    self.addAction(a)

        collect(self.classic_menu.actions())
        self.classic_menu.hide()

    def _nc_action(self, key: str, text: str, tip: str, slot: object,
                   icon_key: str | None = None) -> QAction:
        action = QAction(icon(icon_key or key), text, self)
        action.setObjectName(f"nc_{key}")
        action.setToolTip(tip)
        action.triggered.connect(slot)
        self.nc_actions[key] = action
        return action

    def _build_toolbars(self) -> None:
        """Menüband nach Eriks Liste: Datei, Projekt, Bearbeiten, Ansicht, Geometrie, NC-Pfade.

        „Datei“ zeigt die Datei-Seite, alle anderen Reiter arbeiten auf der
        Zeichnung. Unten bleibt die Fangleiste (Objektfänge).
        """
        self.nc_actions: dict[str, QAction] = {}
        nc = self._nc_action
        dp = self.draw_page
        ta = dp.tool_actions
        g = dp.action_groups
        snap = dp.snap_bar.actions_by_name
        r = self.ribbon = Ribbon()
        r.set_quick_actions([self.new_action, self.open_action, self.save_action, None,
                             self.undo_action, self.redo_action])
        r.add_page("file", texts.RIBBON_FILE)

        # Projekt
        page = r.add_page("project", texts.RIBBON_PROJECT)
        page.add_group(texts.RGROUP_FILE, [
            nc("insert_project", texts.ACT_INSERT_PROJECT, texts.ACT_INSERT_PROJECT_TIP,
               self.insert_project),
            Small([self.import_action, self.export_action]),
        ], "grp_file")
        page.add_group(texts.RGROUP_NC, [
            nc("show_nc", texts.ACT_SHOW_NC, texts.ACT_SHOW_NC_TIP, self.show_gcode, "gcode"),
            nc("load_nc", texts.ACT_LOAD_NC, texts.ACT_LOAD_NC_TIP, self.load_nc, "gcode_load"),
            nc("save_nc", texts.ACT_SAVE_NC, texts.ACT_SAVE_NC_TIP, self.save_nc, "gcode_save"),
        ], "grp_nc")
        page.add_group(texts.RGROUP_IMAGE2, [
            nc("image_load", texts.ACT_IMAGE_INSERT, texts.ACT_IMAGE_INSERT_TIP,
               self.insert_image),
            nc("vectorize", texts.ACT_VECTORIZE, texts.ACT_VECTORIZE_TIP, self.show_vectorize),
            nc("image_apply", texts.ACT_VECTORIZE_APPLY, texts.RIBBON_IMAGE_APPLY_TIP,
               self._apply_vectorize, "compute_all"),
        ], "grp_image")
        page.add_group(texts.RGROUP_MACHINE, [
            nc("machine", texts.ACT_MACHINE, texts.ACT_MACHINE_TIP, self.show_machine),
            nc("view3d", texts.NC_VIEW3D, texts.NC_VIEW3D_TIP, self.show_3d),
        ], "grp_machine")
        page.add_group(texts.RGROUP_SETTINGS, [
            nc("keys", texts.ACT_KEYS, texts.ACT_KEYS, self.edit_shortcuts, "keyboard"),
            self.example_action,
        ], "grp_settings")

        # Geometrie
        page = r.add_page("geometry", texts.RIBBON_GEOMETRY)
        # Erik (24.12.): die wichtigen Fangarten als eigene Knöpfe; Hilfsnullpunkt weg
        page.add_group(texts.RGROUP_SNAPS, [
            snap["auto"], snap["ortho"], snap["grid"], snap["end"], snap["middle"],
            snap["center"], snap["tangent"], snap["intersection"],
        ], "grp_snaps")
        page.add_group(texts.RGROUP_LINES, g[texts.GROUP_LINE], "grp_lines")
        page.add_group(texts.RGROUP_ARCS, [Variants(texts.VAR_ARCS, g[texts.GROUP_ARC])],
                       "grp_arcs")
        page.add_group(texts.RGROUP_CIRCLES, [Variants(texts.VAR_CIRCLES,
                                                       g[texts.GROUP_CIRCLE])], "grp_circles")
        page.add_group(texts.RGROUP_RECTS, [Variants(texts.VAR_RECTS, g[texts.GROUP_RECT])],
                       "grp_rects")
        page.add_group(texts.RGROUP_SPECIAL, g[texts.GROUP_SHAPES], "grp_special")
        # Erik (25.12.): Tiefe (Z-Ausdehnung) für Geometrien festlegen
        self.depth_action = nc("depth", texts.ACT_DEPTH, texts.ACT_DEPTH_TIP,
                               self.edit_depth, "view3d")
        page.add_group(texts.RGROUP_DEPTH, [self.depth_action], "grp_depth")

        # Bearbeiten
        page = r.add_page("edit", texts.RIBBON_EDIT)
        self.delete_action.setIcon(icon("delete"))
        page.add_group(texts.RGROUP_EDIT, [self.undo_action, self.redo_action,
                                           self.delete_action, self.select_all_action],
                       "grp_edit")
        # Erik (Video 3, 25.12.): Auswählen gehört hierher; Reihe unter Kopieren,
        # Spiegelkopie unter Spiegeln. Das Achsen-Häkchen fürs
        # Skalieren sitzt in der Eingabeleiste (Video 4).
        page.add_group(texts.RGROUP_SELECT, [dp.select_action], "grp_select")
        page.add_group(texts.RGROUP_MOVE, [
            ta["move"],
            Variants(texts.VAR_COPY, [ta["copy"], ta["array"]]),
            ta["rotate"],
            Variants(texts.VAR_MIRROR, [ta["mirror"], ta["mirror_copy"]]),
            ta["scale"],
        ], "grp_move")
        page.add_group(texts.RGROUP_BREAK, [
            *(ta[k] for k in ("split", "trim", "join", "fillet", "offset")),
            Small([ta[k] for k in ("trim_both", "extend", "chamfer", "reverse")]),
        ], "grp_break")
        page.add_group(texts.RGROUP_AREA, [
            *(ta[k] for k in ("union", "difference", "intersection")),
            Small([ta["xor"], dp.keep_originals]), dp.corner_radius,
        ], "grp_area")

        # Ansicht
        page = r.add_page("view", texts.RIBBON_VIEW)
        page.add_group(texts.RGROUP_CURRENT_VIEW, [
            self.zoom_action,
            nc("zoom_in", texts.ACT_ZOOM_IN, texts.ACT_ZOOM_IN, lambda: self.zoom(1.5)),
            nc("zoom_out", texts.ACT_ZOOM_OUT, texts.ACT_ZOOM_OUT, lambda: self.zoom(1 / 1.5)),
        ], "grp_current_view")
        # Erik (25.12.): „3D“ zeigt die Konstruktion selbst räumlich, nicht die Simulation
        self.view3d_action = nc("drawing3d", texts.ACT_3D, texts.ACT_3D_TIP, self.set_3d)
        self.view3d_action.setCheckable(True)
        page.add_group(texts.RGROUP_SCREEN, [self.view3d_action], "grp_screen")
        self.gradient_action = nc("gradient", texts.ACT_GRADIENT, texts.ACT_GRADIENT_TIP,
                                  self.set_gradient)
        self.gradient_action.setCheckable(True)
        self.text_under_action.setIcon(icon("templates"))
        self.text_under_action.setText(texts.ACT_TEXT_UNDER)
        self.text_under_action.setToolTip(texts.ACT_TEXT_UNDER_TIP)
        page.add_group(texts.RGROUP_DISPLAY_OPTIONS, [
            nc("background", texts.NC_BACKGROUND, texts.NC_BACKGROUND_TIP,
               self.choose_background),
            self.gradient_action, self.text_under_action,
        ], "grp_display")
        pm = self.dock_side.toggleViewAction()
        pm.setIcon(icon("sidebar"))
        pm.setText(texts.ACT_PROJECT_MANAGER)
        pm.setToolTip(texts.ACT_PROJECT_MANAGER_TIP)
        snap_toggle = dp.snap_bar.toggleViewAction()
        snap_toggle.setIcon(icon("snap_end"))
        snap_toggle.setText(texts.ACT_SNAP_BAR)
        snap_toggle.setToolTip(texts.ACT_SNAP_BAR_TIP)
        page.add_group(texts.RGROUP_PROJECT_MANAGER,
                       [pm, snap_toggle, self.reset_toolbars_action], "grp_pm")

        # NC-Pfade
        page = r.add_page("nc", texts.RIBBON_NC)
        page.add_group(texts.RGROUP_TOOL, [
            nc("tools", texts.ACT_TOOL_DEFINE, texts.NC_TOOLS_TIP, self.show_tools),
            # Erik (Video 3, 25.12.): Seite und Richtung der Kontur festlegen
            nc("tool_side", texts.ACT_TOOL_SIDE, texts.ACT_TOOL_SIDE_TIP, self.edit_tool_side),
        ], "grp_tool")
        page.add_group(texts.RGROUP_MACHINING, [
            nc("templates", texts.ACT_STYLES, texts.NC_TEMPLATES_TIP, self.show_templates),
            nc("profile", texts.ACT_PROFILE, texts.ACT_PROFILE_TIP,
               lambda: self.new_operation("profile")),
            nc("pocket", texts.ACT_POCKET, texts.ACT_POCKET_TIP,
               lambda: self.new_operation("pocket")),
            nc("edit_op", texts.ACT_EDIT_OP, texts.ACT_EDIT_OP_TIP, self.edit_current_operation),
        ], "grp_machining")
        page.add_group(texts.RGROUP_COMPUTE, [
            nc("compute_all", texts.NC_COMPUTE, texts.NC_COMPUTE_TIP,
               self.ops_model.compute_stale),
            nc("ops_list", texts.NC_OPS_LIST, texts.NC_OPS_LIST_TIP, self.show_operations,
               "operations"),
        ], "grp_compute")
        page.add_group(texts.RGROUP_OUTPUT, [
            nc("simulation", texts.ACT_SIMULATION, texts.ACT_SIMULATION_TIP,
               self.show_simulation),
            self.nc_actions["show_nc"], self.nc_actions["save_nc"],
        ], "grp_output")
        assert all(a in r.all_actions() for grp in GROUPS for a in g[grp] if grp in (
            texts.GROUP_LINE, texts.GROUP_CIRCLE, texts.GROUP_ARC, texts.GROUP_RECT,
            texts.GROUP_SHAPES))

        r.setCurrentIndex(r.index_of("geometry"))
        r.currentChanged.connect(self._ribbon_changed)
        r.tabBarClicked.connect(lambda i: self._ribbon_changed(i, force=True))
        # Menüleiste und Menüband zusammen über der ganzen Fensterbreite
        top = QWidget()
        col = QVBoxLayout(top)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(0)
        col.addWidget(self.classic_menu)
        col.addWidget(r)
        self.setMenuWidget(top)
        self._hide_menu_bar()

        snap_bar = dp.snap_bar
        snap_bar.setIconSize(QSize(TOOLBAR_ICON, TOOLBAR_ICON))
        self.addToolBar(Qt.ToolBarArea.BottomToolBarArea, snap_bar)
        self.toolbars = [snap_bar]
        self.toolbars_menu.addAction(snap_bar.toggleViewAction())
        self.draw_page.activated.connect(self._drawing_activated)
        self._default_state = self.saveState()
        text_under = self._settings.value(_KEY_TOOLBAR_TEXT, True)
        self.text_under_action.setChecked(str(text_under).lower() in ("true", "1"))
        self._set_toolbar_text(self.text_under_action.isChecked())
        gradient = self._settings.value(_KEY_GRADIENT, True)
        self.gradient_action.setChecked(str(gradient).lower() in ("true", "1"))
        self.set_gradient(self.gradient_action.isChecked())

    def _ribbon_changed(self, index: int, force: bool = False) -> None:
        """Reiter im Menüband gewählt: „Datei“ zeigt die Datei-Seite, sonst die Zeichnung."""
        key = self.ribbon.key_at(index)
        if key == "file":
            self.show_backstage()
            return
        if self.tabs.currentIndex() == BACKSTAGE_TAB or force or key in ("edit", "geometry"):
            self.tabs.setCurrentIndex(DRAW_TAB)
        if key == "nc" and force:
            self.side_tabs.setCurrentWidget(self.templates_panel)
        elif key in ("edit", "geometry") and self.side_tabs.currentWidget() is self.sim_side:
            self.side_tabs.setCurrentWidget(self.layers_side)

    def _page_changed(self, index: int) -> None:
        """Seite gewechselt (z. B. „In Simulation prüfen“): Menüband und Leiste nachziehen."""
        # Die Datei-Seite nutzt die ganze Fläche; danach kommen Leisten und Band wieder.
        hideable: tuple[QWidget, ...] = (self.dock_side, self.dock_properties,
                                         self.draw_page.snap_bar)
        if index == BACKSTAGE_TAB:
            if self._dock_before_backstage is None:
                self._dock_before_backstage = [not w.isHidden() for w in hideable]
            for w in hideable:
                w.hide()
            self.ribbon.setMaximumHeight(self.ribbon.tabBar().sizeHint().height())
        elif self._dock_before_backstage is not None:
            for w, visible in zip(hideable, self._dock_before_backstage, strict=True):
                w.setVisible(visible)
            self._dock_before_backstage = None
            self.ribbon.setMaximumHeight(16777215)
        if index == SIM_TAB and self.side_tabs.currentWidget() is not self.sim_side:
            self.side_tabs.blockSignals(True)
            self.side_tabs.setCurrentWidget(self.sim_side)
            self.side_tabs.blockSignals(False)
        target = PAGE_RIBBON.get(index)
        if target is None or self.ribbon.key_at(self.ribbon.currentIndex()) == target:
            return
        self.ribbon.blockSignals(True)
        self.ribbon.setCurrentIndex(self.ribbon.index_of(target))
        self.ribbon.blockSignals(False)

    def _side_changed(self, index: int) -> None:
        """Projektmanager unten umgeschaltet: Simulation zeigt die Simulationsansicht."""
        if self.side_tabs.widget(index) is self.sim_side:
            if self.tabs.currentIndex() != SIM_TAB:
                self.tabs.setCurrentIndex(SIM_TAB)
        elif self.tabs.currentIndex() == SIM_TAB:
            self.tabs.setCurrentIndex(DRAW_TAB)

    def _drawing_activated(self) -> None:
        """Zeichenbefehl gewählt: Zeichnung zeigen (Reiter bleibt, wenn er schon passt)."""
        if self.tabs.currentIndex() != DRAW_TAB:
            self.tabs.setCurrentIndex(DRAW_TAB)

    def _set_toolbar_text(self, on: bool) -> None:
        """Beschriftung unter den großen Symbolen (wie alphaCAM) oder nur Symbole."""
        if hasattr(self, "ribbon"):
            self.ribbon.set_text_under(on)
        self._settings.setValue(_KEY_TOOLBAR_TEXT, on)

    def reset_toolbars(self) -> None:
        """Seitenleisten und Fangleiste wieder an ihren Anfangsplatz und einblenden."""
        self.restoreState(self._default_state)
        for bar in self.toolbars:
            bar.setVisible(True)

    # --- Fräsen ------------------------------------------------------------
    def show_tools(self) -> None:
        """Werkzeugbibliothek zeigen (nochmal klicken: zurück zur Zeichnung)."""
        self.tabs.setCurrentIndex(DRAW_TAB if self.tabs.currentIndex() == TOOLS_TAB
                                  else TOOLS_TAB)

    def _tools_done(self) -> None:
        """Werkzeugbibliothek verlassen; Änderungen am Werkzeug vorher speichern."""
        if self.tools_page.dirty and not self.tools_page.save():
            return
        self.tabs.setCurrentIndex(DRAW_TAB)

    def show_simulation(self) -> None:
        """Simulation links im Projektmanager öffnen (rechnet, falls veraltet)."""
        self.dock_side.show()
        self.side_tabs.setCurrentWidget(self.sim_side)

    def edit_current_operation(self) -> None:
        op_id = self.operations_panel.current_id()
        if not op_id:
            self.show_operations()
            self.statusBar().showMessage(texts.ACT_EDIT_OP_NONE, 6000)
            return
        self.open_operation_dialog(op_id)

    def show_templates(self) -> None:
        self.dock_side.show()
        self.side_tabs.setCurrentWidget(self.templates_panel)

    def show_operations(self) -> None:
        self.dock_side.show()
        self.side_tabs.setCurrentWidget(self.operations_panel)

    def selected_geometry(self) -> list[str]:
        """Gewählte Elemente der Zeichnung in Zeichnungsreihenfolge."""
        return [e.id for e in self.project.document.entities if e.id in self.canvas.selected]

    def open_pie_menu(self, global_pos: QPoint) -> PieMenu:
        """Kreismenü mit allen Reitern (Strg + rechte Maustaste, Erik Video 5)."""
        file_actions = [a for a in self.file_menu.actions() if not a.isSeparator()]
        menu = PieMenu(self.ribbon, {"file": [(texts.RIBBON_FILE, file_actions)]}, self)
        menu.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.pie_menu = menu
        menu.open_at(global_pos)
        return menu

    def edit_tool_side(self) -> ToolSideDialog:
        """Fenster „Frässeite“ öffnen; angeklickte Geometrien bekommen die Einstellung.

        Erik (Video 4, 25.12.): keine Auswahl vorher nötig, das Fenster bleibt
        offen, „Wechsel“ dreht beim Anklicken nur die Richtung um.
        """
        dialog = getattr(self, "tool_side_dialog", None)
        if dialog is None:
            dialog = ToolSideDialog(self)
            dialog.apply_selection.connect(
                lambda: self.apply_tool_side_dialog(self.selected_geometry()))
            dialog.finished.connect(lambda _r: self._tool_side_closed())
            self.tool_side_dialog = dialog
        self.draw_page.start_custom(PickTool(
            self.draw_page.context(), texts.ACT_TOOL_SIDE, texts.P_TOOL_SIDE,
            self.tool_side_picked, dialog.close))
        dialog.show()
        dialog.raise_()
        return dialog

    def _tool_side_closed(self) -> None:
        if isinstance(self.canvas.tool, PickTool):
            self.draw_page.select_mode()

    def tool_side_picked(self, entity_id: str) -> None:
        """Klick auf eine Geometrie bei offenem Frässeite-Fenster."""
        dialog = self.tool_side_dialog
        doc = self.project.document
        closed = is_closed(doc.find(entity_id))
        side, direction = dialog.choice_for(closed)
        if dialog.toggle.isChecked():
            current = doc.tool_side_of(entity_id)
            if current is not None:
                side, direction = current
            direction = flipped(direction)
        self._set_tool_side([entity_id], side, direction)

    def apply_tool_side_dialog(self, ids: list[str]) -> None:
        """Einstellungen des Fensters auf mehrere Geometrien (offen/geschlossen getrennt)."""
        dialog = self.tool_side_dialog
        doc = self.project.document
        for closed in (True, False):
            part = [i for i in ids if is_closed(doc.find(i)) == closed]
            if part:
                self._set_tool_side(part, *dialog.choice_for(closed))

    def apply_tool_side(self, side: str, direction: str) -> None:
        """Frässeite für die Auswahl übernehmen; passende Konturbearbeitungen ziehen mit."""
        ids = self.selected_geometry()
        if ids:
            self._set_tool_side(ids, side, direction)

    def _set_tool_side(self, ids: list[str], side: str, direction: str) -> None:
        self.project.document.set_tool_side(ids, side, direction)
        for op in list(self.ops_model.ops):
            if op.type == "profile" and set(op.geometry) <= set(ids):
                self.ops_model.update(replace(op, side=side, direction=direction))
        self.canvas.update()
        self.statusBar().showMessage(texts.MSG_TOOL_SIDE_SET.format(count=len(ids)), 6000)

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

    def template_dialog(self, name: str | None) -> TemplateDialog:
        """Fenster zum Bearbeiten (Name) bzw. Neuanlegen (None) einer Vorlage."""
        template = self.templates_panel.template(name) if name else None
        return TemplateDialog(template, self.ops_model, self.templates_panel.groups(), self)

    def edit_template(self, name: str | None) -> Template | None:
        """Vorlage öffnen und nach „Speichern“ übernehmen (Erik, 24.12.)."""
        dialog = self.template_dialog(name)
        if dialog.exec() != TemplateDialog.DialogCode.Accepted or dialog.template is None:
            return None
        return self.store_dialog_result(name, dialog)

    def store_dialog_result(self, name: str | None, dialog: TemplateDialog) -> Template | None:
        """Erik (Video 4): „Speichern“ legt eine neue Vorlage an, die alte bleibt."""
        template = dialog.template
        if template is None:
            return None
        if dialog.as_new or not name:
            taken = {t.name for t in self.store.templates}
            return self.store_template(None, replace(
                template, name=unique_name(template.name, taken)))
        return self.store_template(name, template)

    def store_template(self, old_name: str | None, template: Template) -> Template | None:
        try:
            if old_name:
                self.store.replace_template(old_name, template)
            else:
                self.store.put_template(template)
        except (DataFileError, OSError) as exc:
            QMessageBox.warning(self, texts.TITLE_ERROR, str(exc))
            return None
        self.templates_panel.select(template.name)
        self.statusBar().showMessage(texts.TPL_SAVED.format(name=template.name), 6000)
        return template

    def copy_template(self, name: str) -> Template | None:
        template = self.templates_panel.template(name)
        if template is None:
            return None
        names = {t.name for t in self.store.templates}
        new_name = template.name + texts.TPL_COPY_SUFFIX
        while new_name in names:
            new_name += texts.TPL_COPY_SUFFIX
        return self.store_template(None, replace(template, name=new_name))

    def delete_template(self, name: str) -> None:
        answer = QMessageBox.question(self, texts.TPL_DELETE,
                                      texts.TPL_DELETE_ASK.format(name=name))
        if answer == QMessageBox.StandardButton.Yes:
            self.store.remove_template(name)

    # --- Bild --------------------------------------------------------------
    def _apply_vectorize(self) -> None:
        self.tabs.setCurrentIndex(VECTORIZE_TAB)
        self.vectorize_page.apply()

    def show_vectorize(self) -> None:
        self.tabs.setCurrentIndex(VECTORIZE_TAB)

    def insert_image(self) -> None:
        self.tabs.setCurrentIndex(VECTORIZE_TAB)
        self.vectorize_page.choose_image()

    def show_machine(self) -> None:
        """Fenster „Maschine & Rohteil“ öffnen (nochmal klicken: schließen)."""
        if self.project_window.isVisible():
            self.project_window.close()
            return
        self.project_window.show()
        self.project_window.raise_()
        self.project_window.activateWindow()

    def show_backstage(self) -> None:
        self.backstage.refresh()
        self.tabs.setCurrentIndex(BACKSTAGE_TAB)

    def leave_backstage(self) -> None:
        """Datei-Seite verlassen: zurück zur Zeichnung, Reiter Projekt."""
        self.tabs.setCurrentIndex(DRAW_TAB)
        self.ribbon.blockSignals(True)
        self.ribbon.setCurrentIndex(self.ribbon.index_of("project"))
        self.ribbon.blockSignals(False)

    def _open_recent(self, name: str) -> None:
        path = Path(name)
        if not path.exists():
            QMessageBox.warning(self, texts.TITLE_ERROR, f"{path}\n{texts.BS_MISSING}")
            return
        if self._ask_save() and self.load(path):
            self.leave_backstage()

    def project_info(self) -> str:
        """Text für Datei → Info."""
        doc = self.project.document
        x, y, z = self.project.stock.size
        return texts.BS_PROJECT_INFO.format(
            name=self.path.name if self.path else texts.UNTITLED,
            folder=self.path.parent if self.path else texts.BS_PROJECT_UNSAVED,
            entities=len(doc.entities), layers=len(doc.layers),
            ops=len(self.project.operations), stock=f"{x:g} × {y:g} × {z:g} mm",
            machine=self.project_page.machine().name,
        )

    # --- NC ----------------------------------------------------------------
    def load_nc(self) -> None:
        """G-Code-Datei öffnen und in der Simulation prüfen."""
        self.show_simulation()
        self.simulation_page.open_file()

    def save_nc(self) -> None:
        self.gcode_page.generate()
        self.gcode_page.save_as()

    # --- Drucken -----------------------------------------------------------
    def _printer(self) -> QPrinter:
        printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        printer.setPageOrientation(QPageLayout.Orientation.Landscape)
        return printer

    def _print_to(self, printer: QPrinter) -> None:
        painter = QPainter(printer)
        page = printer.pageRect(QPrinter.Unit.DevicePixel)
        pm = self.canvas.grab()
        scaled = pm.scaled(int(page.width()), int(page.height()),
                           Qt.AspectRatioMode.KeepAspectRatio,
                           Qt.TransformationMode.SmoothTransformation)
        painter.drawPixmap(0, 0, scaled)
        painter.end()

    def print_drawing(self) -> None:
        """Zeichnung drucken (so wie sie gerade zu sehen ist)."""
        printer = self._printer()
        dialog = QPrintDialog(printer, self)
        if dialog.exec():
            self._print_to(printer)

    def print_preview(self) -> None:
        dialog = QPrintPreviewDialog(self._printer(), self)
        dialog.paintRequested.connect(self._print_to)
        dialog.exec()

    # --- Projekt einfügen --------------------------------------------------
    def insert_project(self) -> None:
        name, _ = QFileDialog.getOpenFileName(
            self, texts.TITLE_INSERT_PROJECT, self._last_dir(), texts.FILTER_PROJECT
        )
        if name:
            self.insert_project_file(Path(name))

    def insert_project_file(self, path: Path) -> int:
        """Zeichnung einer anderen Projektdatei einfügen (Ebenen nach Namen, ein Undo-Schritt)."""
        try:
            other = load_project(path)
        except (OSError, ProjectFileError) as exc:
            QMessageBox.critical(self, texts.TITLE_ERROR, str(exc))
            return 0
        doc = self.project.document
        names = {layer.id: layer.name for layer in other.document.layers}
        with doc.transaction(texts.TITLE_INSERT_PROJECT):
            by_name = {layer.name: layer.id for layer in doc.layers}
            sides = {k: (a, b) for k, a, b in other.document.state.tool_sides}
            depths = dict(other.document.state.depths)
            for e in other.document.entities:
                lname = names.get(e.layer, e.layer)
                if lname not in by_name:
                    layer = Layer(new_id(), lname)
                    doc.add_layer(layer)
                    by_name[lname] = layer.id
                new = replace(with_layer(e, by_name[lname]), id=new_id())
                doc.add(new)
                if e.id in depths:
                    doc.set_depth([new.id], depths[e.id])
                if e.id in sides:
                    doc.set_tool_side([new.id], *sides[e.id])
        count = len(other.document.entities)
        self.statusBar().showMessage(texts.MSG_INSERTED.format(count=count, name=path.name), 6000)
        return count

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

    def zoom(self, factor: float) -> None:
        self.canvas.view.zoom_at(factor, self.canvas.width() / 2, self.canvas.height() / 2)
        self.canvas.update()

    def set_gradient(self, on: bool) -> None:
        for canvas in (self.canvas, self.vectorize_page.canvas):
            canvas.gradient = on
            canvas.update()
        self._settings.setValue(_KEY_GRADIENT, on)

    def set_3d(self, on: bool) -> None:
        """Ansicht → 3D: Zeichnung als Drahtmodell mit Tiefen (oder zurück zu 2D)."""
        self.tabs.setCurrentIndex(DRAW_TAB)
        if self.view3d_action.isChecked() != on:
            self.view3d_action.setChecked(on)
        st = self.project.stock
        self.draw_page.wire_view.set_stock(stock_rect(st), st.size[2])
        self.draw_page.wire_view.depth_fallback = self._operation_depth
        self.draw_page.set_3d(on)

    def _operation_depth(self, entity_id: str) -> float | None:
        """Tiefe aus der tiefsten Bearbeitung, die das Element benutzt."""
        best: float | None = None
        for op in self.project.operations:
            if entity_id in op.geometry and op.depth < 0:
                best = max(best or 0.0, -op.depth)
        return best

    def edit_depth(self) -> None:
        """Tiefe für die gewählten Geometrien eingeben."""
        ids = sorted(self.canvas.selected)
        if not ids:
            self.statusBar().showMessage(texts.ACT_DEPTH_NONE, 8000)
            self.draw_page.select_mode()
            return
        doc = self.project.document
        values = {doc.depth_of(i) or 0.0 for i in ids}
        dialog = DepthDialog(values.pop() if len(values) == 1 else 0.0, len(ids), self)
        if dialog.exec():
            self.apply_depth(dialog.value())

    def apply_depth(self, depth: float) -> None:
        """Tiefe für die Auswahl übernehmen (ein Schritt für „Rückgängig“)."""
        ids = sorted(self.canvas.selected)
        if ids:
            self.project.document.set_depth(ids, depth)
            self.properties_panel.show_selection(self.project.document, set(ids))
            self.draw_page.wire_view.update()

    def show_3d(self) -> None:
        """Schnelle 3D-Ansicht: Taschentiefen am Rohteil (Simulation ohne Werkzeugweg)."""
        self.show_simulation()
        if self.simulation_page.stale:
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
        # lange Warnung darf das Fenster nicht breit halten (Erik: ließ sich nicht verkleinern)
        self.machine_warning.setMinimumWidth(80)
        self.machine_warning.setSizePolicy(QSizePolicy.Policy.Preferred,
                                           QSizePolicy.Policy.Preferred)
        bar.addPermanentWidget(self.machine_warning)
        bar.setMinimumWidth(400)
        self.status_buttons: dict[str, QToolButton] = {}
        snaps = self.draw_page.snap_bar.actions_by_name
        for key, text in (("grid", texts.STATUS_SNAP), ("ortho", texts.STATUS_ORTHO),
                          ("auto", texts.STATUS_AUTO)):
            b = QToolButton()
            b.setObjectName(f"status_{key}")
            b.setCheckable(True)
            b.setChecked(snaps[key].isChecked())
            b.setText(text)
            b.setToolTip(snaps[key].toolTip() or snaps[key].text())
            b.setAutoRaise(True)
            b.toggled.connect(snaps[key].setChecked)
            snaps[key].toggled.connect(b.setChecked)
            bar.addPermanentWidget(b)
            self.status_buttons[key] = b
        zoom = QToolButton()
        zoom.setDefaultAction(self.zoom_action)
        zoom.setAutoRaise(True)
        bar.addPermanentWidget(zoom)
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
        self.side_tabs.currentChanged.connect(self._side_changed)
        self.backstage.open_requested.connect(self._open_recent)
        self.backstage.back_requested.connect(self.leave_backstage)
        self.machine_tree.open_requested.connect(self.show_machine)
        self.store.tools_changed.connect(self._show_setup)
        self.canvas.pie_requested.connect(self.open_pie_menu)
        self.templates_panel.apply_requested.connect(self.apply_template)
        self.templates_panel.save_requested.connect(self.save_template)
        self.templates_panel.delete_requested.connect(self.delete_template)
        self.templates_panel.edit_requested.connect(self.edit_template)
        self.templates_panel.new_requested.connect(lambda: self.edit_template(None))
        self.templates_panel.copy_requested.connect(self.copy_template)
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
        # Name des Schritts im Tooltip, damit der große Knopf seine Breite behält
        self.undo_action.setToolTip(
            texts.ACTION_UNDO_NAMED.format(name=doc.undo_name()).replace("&", "")
            if doc.can_undo() else texts.ACTION_UNDO.replace("&", "")
        )
        self.redo_action.setEnabled(doc.can_redo())
        self._selection_changed()
        self.operations_panel.refresh()  # Kontur geändert → Bahn „veraltet“
        # Erik (Video 22.12.): Bahnen sollen von selbst nachziehen, ohne „Alle neu berechnen“
        self._recompute_timer.start()
        self._program_changed()
        self._update_title()

    def _recompute(self) -> None:
        self.ops_model.compute_stale()
        self._show_toolpaths()
        self.operations_panel.refresh()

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

    def _show_setup(self) -> None:
        """Maschinenkonfiguration links unten aktualisieren."""
        self.machine_tree.show_setup(self.project_page.machine(), self.project.stock,
                                     len(self.store.tools))

    def _show_stock(self) -> None:
        self._show_setup()
        rect = stock_rect(self.project.stock)
        self.canvas.stock_color = QColor(self.project.stock.color)
        if not self.canvas.stock_color.isValid():
            self.canvas.stock_color = QColor(DEFAULT_STOCK_COLOR)
        self.draw_page.wire_view.update()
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
        self._show_setup()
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
        tip = self.machine_warning.text() + "\n" if missing else ""
        self.machine_warning.setToolTip(tip + texts.MACHINE_EDIT)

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
        self._recompute_timer.start()  # Bahnen des geladenen Projekts gleich anzeigen
        self._show_stock()
        self._show_machine_warning()
        self._extra_modified = False
        self.gcode_page.reset()
        self.vectorize_page.canvas.zoom_all()
        self.layers_panel.set_document(project.document)
        self.canvas.zoom_all()
        self._doc_changed()
        if self.tabs.currentIndex() == GCODE_TAB:
            self.gcode_page.generate()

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
        add_recent(self._settings, path)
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
        add_recent(self._settings, path)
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

    def changeEvent(self, event: QEvent) -> None:  # Qt-Methodenname
        if event.type() in (QEvent.Type.ThemeChange, QEvent.Type.ApplicationPaletteChange):
            self._theme_timer.start()
        super().changeEvent(event)

    def refresh_theme(self) -> None:
        """Alles neu nach dem aktuellen hellen/dunklen Design zeichnen.

        Bedienelemente mit eigenem Stylesheet (Menüband, Projektmanager-Reiter,
        Eingabefeld …) behalten sonst die Farben vom Programmstart: Erik sah nach
        dem Umschalten auf „hell“ noch dunkle Teile. Stylesheets neu setzen
        zwingt Qt, die Farben neu zu holen; die Symbole malen sich passend neu.
        """
        app = QApplication.instance()
        if not isinstance(app, QApplication):
            return
        for w in app.allWidgets():
            sheet = w.styleSheet()
            if sheet:
                w.setStyleSheet("")
                w.setStyleSheet(sheet)
        for w in app.allWidgets():
            w.update()

    def closeEvent(self, event: QCloseEvent) -> None:  # Qt-Methodenname
        if self.ask_before_close and not self._ask_save():
            event.ignore()
            return
        self.save_settings()
        super().closeEvent(event)
