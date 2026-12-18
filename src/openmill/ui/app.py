"""Anwendung starten: QApplication anlegen, Hauptfenster zeigen."""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

from PySide6.QtCore import QSettings
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from openmill import APP_NAME, __version__
from openmill.cam.datafiles import default_data_dir
from openmill.ui.main_window import EXAMPLE_PROJECT, MainWindow

ICON = default_data_dir() / "icons" / "openmill.png"


def _app(argv: list[str]) -> QApplication:
    app = QApplication.instance()
    if not isinstance(app, QApplication):
        app = QApplication(argv)
    # Organisation und Name bestimmen, wo QSettings speichert.
    QApplication.setOrganizationName(APP_NAME)
    QApplication.setApplicationName(APP_NAME)
    QApplication.setApplicationVersion(__version__)
    if ICON.exists():
        app.setWindowIcon(QIcon(str(ICON)))
    return app


def run(argv: list[str]) -> int:
    """Startet die Oberfläche; Rückgabewert = Exit-Code.

    Ein Pfad zu einer ``.omp``-Datei als Argument wird gleich geöffnet
    (Doppelklick im Explorer bzw. Dateimanager).
    """
    app = _app(argv)
    window = MainWindow()
    window.show()
    files = [a for a in argv[1:] if not a.startswith("-") and a.lower().endswith(".omp")]
    if files and Path(files[0]).exists():
        window.load(Path(files[0]))
    return int(app.exec())


def smoke_test(out: str) -> int:
    """Selbsttest für die Pakete (M9): Start, Beispielprojekt öffnen, G-Code ausgeben.

    Läuft ohne Bildschirm (Qt „offscreen“) und ohne die Einstellungen oder
    Werkzeugdateien des Benutzers anzufassen. Exit-Code 0 = alles in Ordnung.
    """
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = _app(["openmill"])
    with tempfile.TemporaryDirectory(prefix="openmill-selbsttest-") as tmp:
        settings = QSettings(str(Path(tmp) / "einstellungen.ini"), QSettings.Format.IniFormat)
        window = MainWindow(settings, data_dir=Path(tmp) / "daten")
        window.ask_before_close = False
        window.show()
        ok = window.load(EXAMPLE_PROJECT)
        text = window.gcode_page.generate() if ok else ""
        ok = ok and text.startswith("N10 ") and window.gcode_page.save_to(Path(out))
        if ok:
            window.simulation_page.load_gcode(text)
            ok = window.simulation_page.sim is not None and window.simulation_page.sim.done
        window.close()
        app.processEvents()
    if sys.stdout is not None:  # Fensterprogramm unter Windows hat keine Konsole
        print(f"OpenMill {__version__} Selbsttest: {'OK' if ok else 'FEHLER'} ({out})")
    return 0 if ok else 1
