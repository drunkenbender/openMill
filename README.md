# OpenMill

CAD/CAM für die Lehrwerkstatt: **Zeichnen → Bild vektorisieren → Fräsbahnen →
G-Code für Haas** in einem Programm. Läuft offline auf Windows 11 und
Linux Mint 22.3, vollständiger Quellcode in Python.

> Arbeitsname. Die Umsetzung folgt der Umsetzungsspezifikation
> (Meilensteine M0–M9). Stand: **M0 und M1 fertig** (Gerüst, Hauptfenster,
> Geometriekern, Projektdatei, DXF).

## Einrichten

Voraussetzung: Python 3.12 (Linux Mint 22.3 bringt es mit; Windows: von
python.org installieren, Haken bei „Add to PATH“).

Nur unter Linux Mint vorher einmal:

```bash
sudo apt install python3-venv libxcb-cursor0
```

Dann auf beiden Systemen im Projektordner:

```bash
python -m venv .venv
# Windows:  .venv\Scripts\activate
# Linux:    source .venv/bin/activate
pip install -e ".[dev]"
pytest
python -m openmill
```

### Offline installieren (Lehrwerkstatt ohne Internet)

Auf einem Rechner mit Internet die Pakete einmal herunterladen, für jedes
Zielsystem getrennt:

```bash
pip download -d pakete setuptools wheel ".[dev]"
```

Den Ordner `pakete` mitnehmen und dort installieren:

```bash
pip install --no-index --find-links pakete -e ".[dev]"
```

## Prüfen

```bash
pytest            # alle Tests
ruff check src tests
mypy              # Geometriekern strikt typisiert
```

Die GitHub-Actions prüfen jeden Stand auf Windows und Ubuntu 24.04 (Basis von
Linux Mint 22.3).

## Aufbau

```
src/openmill/
  core/      Geometriekern ohne Qt: Elemente, Dokument mit Undo, Koordinaten-
             eingabe, Konturen bilden, Bogen-Annäherung
  cam/       Werkzeuge, Rohteil, Maschine, Fräsbahnen (ab M6)
  post/      Postprozessor Haas (ab M8)
  sim/       Simulation (ab M8)
  io/        Projektdatei (.omp) und DXF
  image/     Bild vektorisieren (ab M5)
  ui/        Oberfläche (PySide6) – nur hier wird Qt importiert
data/        Maschine (haas.json) und Werkzeugbibliothek
tests/       pytest, gegliedert wie src/
```

Regeln: alle Maße in mm, Winkel in Grad, Y nach oben. Alle Texte der
Oberfläche stehen in `src/openmill/ui/texts.py`. Jede Änderung an der
Zeichnung ist rückgängig machbar.

## Eingaben, die schon funktionieren (Kern, ab M2 auch in der Oberfläche)

| Eingabe | Bedeutung |
|---|---|
| `30,40` | absoluter Punkt |
| `@10,0` | relativ zum letzten Punkt |
| `@50<90` | relativ polar: Länge 50, Winkel 90° |
| `12,5;40` | Semikolon als Trenner, dann Komma als Dezimalzeichen |
| `420/3`, `35-2*0,5`, `sqrt(2)` | Rechnen in jedem Zahlenfeld |

## DXF

Import: LINE, ARC, CIRCLE, LWPOLYLINE, POLYLINE, SPLINE und ELLIPSE (als Bögen,
Abweichung ≤ 0,01 mm), Blöcke werden aufgelöst. Export: LINE, ARC, CIRCLE,
LWPOLYLINE in mm.

## Lizenzen

Siehe [LIZENZEN.md](LIZENZEN.md).

## Sicherheit an der Maschine

Jeder erzeugte G-Code wird vor dem ersten Lauf in der Simulation geprüft und
an der Haas zunächst mit erhöhtem Werkstücknullpunkt (Probelauf in der Luft)
und reduziertem Eilgang gefahren. Die Software ersetzt diese Prüfung nicht.
