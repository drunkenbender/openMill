"""Hauptfenster: Reiter 1–7, Seitenleisten, Statuszeile.

Fenstergröße, -position und die Lage der Seitenleisten werden beim Beenden in
den Einstellungen gespeichert (Windows: Registry, Linux: ~/.config/OpenMill)
und beim nächsten Start wiederhergestellt.
"""

from __future__ import annotations

from PySide6.QtCore import QByteArray, QSettings, Qt
from PySide6.QtGui import QAction, QCloseEvent, QKeySequence
from PySide6.QtWidgets import (
    QDockWidget,
    QLabel,
    QMainWindow,
    QMessageBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from openmill import __version__
from openmill.ui import texts

_KEY_GEOMETRY = "main_window/geometry"
_KEY_STATE = "main_window/state"


def _placeholder_page() -> QWidget:
    """Leere Seite mit Hinweis, solange der Arbeitsschritt noch fehlt."""
    page = QWidget()
    layout = QVBoxLayout(page)
    label = QLabel(texts.TAB_PLACEHOLDER)
    label.setAlignment(Qt.AlignmentFlag.AlignCenter)
    label.setStyleSheet("color: #6b7280;")
    layout.addWidget(label)
    return page


class MainWindow(QMainWindow):
    """Hauptfenster von OpenMill."""

    def __init__(self, settings: QSettings | None = None) -> None:
        super().__init__()
        # Tests übergeben eigene Einstellungen, damit nichts beim Benutzer landet.
        self._settings = settings if settings is not None else QSettings()
        self.setWindowTitle(texts.WINDOW_TITLE)
        self.resize(1440, 900)

        self.tabs = QTabWidget()
        self.tabs.setObjectName("tabs")
        for title in texts.TABS:
            self.tabs.addTab(_placeholder_page(), title)
        self.tabs.setCurrentIndex(2)  # „3 Zeichnen“ ist der Hauptarbeitsplatz
        self.setCentralWidget(self.tabs)

        self.dock_operations = self._add_dock(
            texts.DOCK_OPERATIONS, Qt.DockWidgetArea.LeftDockWidgetArea
        )
        self.dock_layers = self._add_dock(texts.DOCK_LAYERS, Qt.DockWidgetArea.LeftDockWidgetArea)
        self.dock_properties = self._add_dock(
            texts.DOCK_PROPERTIES, Qt.DockWidgetArea.RightDockWidgetArea
        )

        self._build_menus()
        self._build_status_bar()
        self._restore_settings()

    # --- Aufbau ------------------------------------------------------------
    def _add_dock(self, title: str, area: Qt.DockWidgetArea) -> QDockWidget:
        dock = QDockWidget(title, self)
        dock.setObjectName(f"dock_{title}")  # nötig, damit saveState die Lage speichert
        dock.setWidget(QWidget())
        dock.setMinimumWidth(240)
        self.addDockWidget(area, dock)
        return dock

    def _build_menus(self) -> None:
        file_menu = self.menuBar().addMenu(texts.MENU_FILE)
        quit_action = QAction(texts.ACTION_QUIT, self)
        quit_action.setShortcut(QKeySequence.StandardKey.Quit)
        quit_action.triggered.connect(self.close)
        file_menu.addAction(quit_action)

        help_menu = self.menuBar().addMenu(texts.MENU_HELP)
        about_action = QAction(texts.ACTION_ABOUT, self)
        about_action.triggered.connect(self._show_about)
        help_menu.addAction(about_action)

    def _build_status_bar(self) -> None:
        bar = self.statusBar()
        self.cursor_label = QLabel(texts.STATUS_CURSOR.format(x="–", y="–"))
        self.unit_label = QLabel(texts.STATUS_UNIT)
        bar.addPermanentWidget(self.cursor_label)
        bar.addPermanentWidget(self.unit_label)
        bar.showMessage(texts.STATUS_READY)

    def _show_about(self) -> None:
        QMessageBox.about(
            self, texts.ACTION_ABOUT.replace("&", ""), texts.ABOUT_TEXT.format(version=__version__)
        )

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

    def closeEvent(self, event: QCloseEvent) -> None:  # Qt-Methodenname
        self.save_settings()
        super().closeEvent(event)
