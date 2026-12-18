"""Gemeinsame Test-Einstellungen."""

import os
from pathlib import Path

# Qt-Tests ohne Bildschirm ausführen (CI, Konsole). Der virtuelle Bildschirm ist
# 1920×1080 groß (Standard wäre 800×600, dann passt das Hauptfenster nicht).
# Wer das Fenster sehen will, setzt QT_QPA_PLATFORM vorher selbst, z. B. "xcb".
# Relativer Pfad, weil Qt den Doppelpunkt eines Windows-Laufwerks als Trenner liest.
_SCREEN = Path(__file__).resolve().parent / "fixtures" / "offscreen_screen.json"
try:
    _screen_arg = os.path.relpath(_SCREEN).replace(os.sep, "/")
except ValueError:  # anderes Laufwerk unter Windows
    _screen_arg = ""
os.environ.setdefault(
    "QT_QPA_PLATFORM", f"offscreen:configfile={_screen_arg}" if _screen_arg else "offscreen"
)

# Benutzerordner (Werkzeugbibliothek, Maschinen) in Tests nicht anfassen:
# Qt legt im Testmodus eigene Ordner unter ~/.qttest an.
from PySide6.QtCore import QStandardPaths  # noqa: E402

QStandardPaths.setTestModeEnabled(True)
