"""Anwendung starten: QApplication anlegen, Hauptfenster zeigen."""

from __future__ import annotations

from PySide6.QtWidgets import QApplication

from openmill import APP_NAME, __version__
from openmill.ui.main_window import MainWindow


def run(argv: list[str]) -> int:
    """Startet die Oberfläche; Rückgabewert = Exit-Code."""
    app = QApplication.instance() or QApplication(argv)
    # Organisation und Name bestimmen, wo QSettings speichert.
    QApplication.setOrganizationName(APP_NAME)
    QApplication.setApplicationName(APP_NAME)
    QApplication.setApplicationVersion(__version__)
    window = MainWindow()
    window.show()
    return int(app.exec())
