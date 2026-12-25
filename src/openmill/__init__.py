"""OpenMill: CAD/CAM für die Lehrwerkstatt.

Aufbau (siehe README.md):

* ``core``  – Geometriekern ohne Qt (Elemente, Dokument, Koordinaten, Konturen)
* ``cam``   – Werkzeuge, Rohteil, Maschine, Fräsbahnen
* ``post``  – Postprozessor (Haas)
* ``sim``   – G-Code lesen, Materialabtrag, Prüfungen
* ``io``    – Projektdatei und DXF
* ``image`` – Bild vektorisieren
* ``ui``    – Oberfläche mit PySide6 (einziges Paket mit Qt-Import)
"""

__version__ = "0.9.11"
APP_NAME = "OpenMill"
