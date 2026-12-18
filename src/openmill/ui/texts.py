"""Alle Texte der Oberfläche an einer Stelle.

So bleiben die Texte einheitlich und lassen sich später übersetzen.
Neue Texte bitte hier eintragen, nicht direkt im Oberflächen-Code.
"""

from __future__ import annotations

APP_TITLE = "OpenMill"
WINDOW_TITLE = "OpenMill – CAD/CAM Lehrwerkstatt"
UNTITLED = "Unbenannt"

# Reiter = Arbeitsschritte, in dieser Reihenfolge (wie im UI-Entwurf)
TABS: tuple[str, ...] = (
    "1 Projekt && Rohteil",  # && wird in Qt als einzelnes & angezeigt
    "2 Bild vektorisieren",
    "3 Zeichnen",
    "4 Werkzeuge",
    "5 Bearbeitungen",
    "6 Simulation",
    "7 G-Code ausgeben",
)
TAB_PLACEHOLDER = "Dieser Arbeitsschritt folgt in einem späteren Meilenstein."

# Seitenleisten
DOCK_OPERATIONS = "Bearbeitungen"
DOCK_LAYERS = "Ebenen"
DOCK_PROPERTIES = "Eigenschaften"

# Menüs
MENU_FILE = "&Datei"
MENU_HELP = "&Hilfe"
ACTION_QUIT = "&Beenden"
ACTION_ABOUT = "Ü&ber OpenMill"
ABOUT_TEXT = (
    "<b>OpenMill</b> {version}<br>"
    "CAD/CAM für die Lehrwerkstatt: Zeichnen, Bild vektorisieren, Fräsbahnen, "
    "G-Code für Haas.<br><br>"
    "Sicherheit: Jeder G-Code wird vor dem ersten Lauf simuliert und an der "
    "Maschine zuerst in der Luft mit reduziertem Eilgang gefahren."
)

# Statuszeile
STATUS_READY = "Bereit"
STATUS_CURSOR = "X {x}  Y {y}"
STATUS_UNIT = "Einheit mm"
