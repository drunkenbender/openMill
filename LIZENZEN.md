# Lizenzen der Abhängigkeiten

Stand: 17.12.2026, Versionen wie beim Erstellen getestet. Alle Pakete sind
quelloffen, laufen offline und senden keine Daten.

Prüfen mit: `pip install -e ".[dev]"` und danach `pip show <paket>` bzw.
`pip-licenses` (nicht Teil des Projekts).

## Laufzeit (werden mit dem Programm ausgeliefert)

| Paket | Zweck | Lizenz | Ab |
|---|---|---|---|
| PySide6, shiboken6 | Oberfläche (Qt 6) | LGPL-3.0 (wahlweise GPL-2.0/3.0) | M0 |
| numpy | Zahlenfelder, Bilddaten, Höhenbild | BSD-3-Clause | M0 |
| ezdxf | DXF lesen und schreiben | MIT | M1 |
| ↳ pyparsing | von ezdxf benötigt | MIT | M1 |
| ↳ fonttools | von ezdxf benötigt | MIT | M1 |
| ↳ typing_extensions | von ezdxf benötigt | PSF-2.0 | M1 |
| Jinja2 | Postprozessor-Vorlagen | BSD-3-Clause | M8 |
| ↳ MarkupSafe | von Jinja2 benötigt | BSD-3-Clause | M8 |
| opencv-python-headless | Bild laden, Schwellwert, Filter | Apache-2.0 (enthält weitere Bibliotheken, siehe Paket-Lizenzdateien) | M5 |
| pyclipr (Clipper2) | Offset, boolesche Operationen | Boost Software License 1.0 | M4 |

Optional, nur für die 3D-Ansicht (`pip install -e ".[view3d]"`, ab M8):

| Paket | Zweck | Lizenz |
|---|---|---|
| pyvista (mit VTK) | 3D-Ansicht der Simulation | MIT (VTK: BSD-3-Clause) |
| pyvistaqt | pyvista im Qt-Fenster | MIT |

## Nur zum Entwickeln (werden nicht ausgeliefert)

| Paket | Zweck | Lizenz |
|---|---|---|
| pytest | Tests | MIT |
| pytest-qt | Oberflächentests | MIT |
| ruff | Lint und Formatierung | MIT |
| mypy | Typprüfung | MIT |

## Symbole

| Quelle | Lizenz |
|---|---|
| LibreCAD-Symbole (`data/icons/librecad`) | CC0 (gemeinfrei), siehe `QUELLE.md` |
| Eigene Symbole (`data/icons/openmill`) | wie OpenMill |

## Was das für die Freigabe bedeutet

* **LGPL (PySide6/Qt):** Für interne Nutzung ohne Auflagen. Bei Weitergabe
  muss Qt austauschbar bleiben; das ist bei der geplanten Auslieferung als
  Ordner (PyInstaller, Qt als eigene DLL/.so) erfüllt.
* **Keine GPL-Pakete:** Die Vektorisierung (M5) nutzt nur OpenCV-Konturen
  mit eigener Glättung. Das zunächst geplante `potracer` (GPL) wird nicht
  verwendet; es wäre auch zu langsam für große Fotos gewesen.
* Alle übrigen Lizenzen (MIT, BSD, Apache, Boost, PSF) sind freizügig.
* Für OpenMill selbst ist noch keine Lizenz festgelegt (internes Projekt).
