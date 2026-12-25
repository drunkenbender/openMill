# OpenMill

CAD/CAM für die Lehrwerkstatt: **Zeichnen → Bild vektorisieren → Fräsbahnen →
G-Code für Haas** in einem Programm. Läuft offline auf Windows 11 und
Linux Mint 22.3, vollständiger Quellcode in Python.

> Arbeitsname. Die Umsetzung folgt der Umsetzungsspezifikation
> (Meilensteine M0–M9). Stand: **M0 bis M9 fertig**, Abnahme an der Maschine offen (Gerüst, Hauptfenster,
> Geometriekern, Projektdatei, DXF, Zeichenfläche, Zeichnen, Fangen,
> Bearbeiten, boolesche Operationen, Bild vektorisieren, Werkzeuge, Rohteil,
> Maschine, Fräsbahnen, G-Code, Simulation, Installer).

## Installieren (ohne Python)

| System | Datei | So geht's |
|---|---|---|
| Windows 11 | `OpenMill-Setup.exe` | doppelklicken, „Weiter“. Keine Adminrechte nötig. Startmenü-Eintrag, auf Wunsch Desktop-Symbol, `.omp`-Dateien öffnen sich mit OpenMill. |
| Windows 11 | `OpenMill-Windows.zip` | ohne Installation: entpacken, `OpenMill.exe` starten |
| Linux Mint 22.3 | `openmill_<version>_amd64.deb` | doppelklicken → „Paket installieren“ (oder `sudo apt install ./openmill_*.deb`). Eintrag im Menü unter Grafik. |
| Linux Mint 22.3 | `OpenMill-x86_64.AppImage` | ohne Installation: Rechtsklick → Eigenschaften → „Als Programm ausführen“, dann doppelklicken |

Die Pakete baut das CI bei jedem Push und prüft sie: Selbsttest
(`OpenMill --smoke-test datei.anc`: Beispielprojekt öffnen, G-Code schreiben,
simulieren), Windows zusätzlich nach leiser Installation, Linux auf einem
frischen Ubuntu 24.04 (Basis von Mint 22.3). Selbst bauen: siehe
`.github/workflows/tests.yml`, `packaging/windows/openmill.iss` (Inno Setup)
und `packaging/linux/build_linux.sh`.

Zum Ausprobieren: **Hilfe → Beispielprojekt öffnen** (Werkzeugtafel
420 × 300 mm mit Taschen und Schlichten). Abnahme an der Maschine:
[ABNAHME.md](ABNAHME.md).

## Einrichten (Entwicklung)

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
  post/      Postprozessor: Bahnen → G-Code (Vorlagen in post/templates/*.j2)
  sim/       G-Code lesen, Materialabtrag (Höhenbild), Prüfungen, Laufzeit
  io/        Projektdatei (.omp) und DXF
  image/     Bild vektorisieren (ab M5)
  ui/        Oberfläche (PySide6) – nur hier wird Qt importiert
  data/      Vorgaben: Werkzeuge, Materialtabelle, Maschine (haas.json)
tests/       pytest, gegliedert wie src/
```

Regeln: alle Maße in mm, Winkel in Grad, Y nach oben. Alle Texte der
Oberfläche stehen in `src/openmill/ui/texts.py`. Jede Änderung an der
Zeichnung ist rückgängig machbar.

## Aufbau des Fensters (ab 0.9.3, nach Eriks Liste)

Oben ein **Menüband** mit den Reitern **Datei**, **Projekt**, **Geometrie**,
**Bearbeiten**, **Ansicht** und **NC-Pfade** (ab 0.9.4 Geometrie vor Bearbeiten). Große Symbole (32 px) mit dem
Namen darunter, in Gruppen mit Überschrift. Kreise, Bögen und Rechtecke sind
je ein großer Knopf mit Pfeil (Klick = zuletzt benutzte Variante). Links neben
den Reitern stehen immer Neu, Öffnen, Speichern, Rückgängig und Wiederholen.

| Reiter | Gruppen |
|---|---|
| Datei | eigene Seite: Neu, Öffnen, Speichern, Speichern unter, Drucken, Druckvorschau, Info, Zuletzt verwendet (anheftbar, Vorschau beim Darüberfahren), Hilfe, Optionen, Beenden |
| Projekt | Datei (Einfügen, DXF), NC (anzeigen, laden, speichern), Bild (einfügen, vektorisieren), Maschine (Maschine & Rohteil, 3D-Ansicht), Einstellungen |
| Geometrie | Fangfunktionen (mit relativem Nullpunkt), Auswahl, Linien, Bögen, Kreise, Rechteck, Spezielle 2D-Geometrien |
| Bearbeiten | Bearbeiten, Verschieben/Kopieren, Bruch/Verbinden, Geometrie-Erzeugung (boolesche Operationen) |
| Ansicht | Aktuelle Ansicht (Zoom), Bildschirm (3D), Anzeige-Optionen (Hintergrund, Farbverlauf, Beschriftung), Projektmanager |
| NC-Pfade | Werkzeug, Bearbeitungen (Vorlagen, Schruppen/Schlichten, Taschen- und Inselfräsen, ändern), Fräsbahnen, Ausgabe |

Die Symbole sind schwarz gezeichnet und werden im dunklen Windows-Design beim
Malen hell umgerechnet (`ui/icons.py`), also auch sofort beim Umschalten.

Links der **Projektmanager** auf allen Reitern; unten umschalten zwischen
**Ebenen** (darunter die Maschinenkonfiguration), **Vorlagen**,
**Bearbeitungen** und **Simulation** (Start/Pause, Einzelschritt, Tempo,
Toleranz, Transparenz für Rohteil, Bahnen und Werkzeug, Laufzeit, Prüfungen).
Unten Eingabezeile, Fangleiste und Statusleiste mit RASTER/ORTHO/AUTO und X/Y.
Das Element unter dem Mauszeiger leuchtet türkis auf, bevor man klickt.
Wartet ein Befehl auf eine Zahl (z. B. Eckenradius), leuchtet das Eingabefeld gelb.

Ab 0.9.15 (Code-Durchsicht, 25.12.2026): Winzige Bogenstücke werden im G-Code
als Gerade geschrieben (vorher konnte daraus ein Vollkreis werden). Skalieren mit
verschiedenen Werten für X und Y macht aus Kreisen und Bögen echte Ellipsen (aus
Bögen). Projekte werden sicher gespeichert (Hilfsdatei, dann umbenennen). „G-Code
speichern“ nimmt immer den aktuellen Stand, ein anderes Projekt bekommt seinen
eigenen Programmnamen. „Projekt einfügen“ übernimmt Tiefen und Frässeiten.

Ab 0.9.14 (Erik, sechstes Video 25.12.2026): Das Kreismenü legt die Befehle
des gewählten Reiters als Ringe aus Segmenten (Symbol + Kurzname) rund um die
Reiter. Auch die Tasche zeigt keine Fräsrichtung mehr. „Maschine & Rohteil“
öffnet sich als eigenes Fenster (Kreuz/„Schließen“); die Werkstückfarbe ist
wählbar und wird im Projekt gespeichert.

Ab 0.9.13 (Erik, fünftes Video 25.12.2026): Leiste „Bearbeitungen“ hat oben
Symbolknöpfe (hoch, runter, Reihenfolge automatisch, Ändern, Neu berechnen,
Löschen, Alle neu berechnen). Im Konturfenster fehlen Seite und Fräsrichtung;
sie kommen von der Geometrie (NC-Pfade → Frässeite). Konturen werden in der
Luft angefahren (Anfahrbogen auf der Sicherheitsebene), eingetaucht wird erst
am Konturanfang; abgefahren wird nach dem Hochfahren. Strg + rechte Maustaste
öffnet ein Kreismenü mit allen Reitern und ihren Befehlen.

Ab 0.9.12 (Erik, viertes Video 25.12.2026): „X/Y verriegeln“ fürs Skalieren
ist ein Häkchen unten in der Eingabeleiste (nur während Skalieren). Der
Drehwinkel zählt im Uhrzeigersinn, auch bei der Eingabe. „Frässeite“ öffnet
ohne Auswahl ein Fenster mit Bereichen für offene Geometrien (links/Mitte/rechts)
und geschlossene Konturen (außen/innen), jeweils im/gegen den Uhrzeigersinn;
angeklickte Geometrien bekommen die Einstellung, „Wechsel“ dreht nur die
Richtung um. Vorlagen: nur noch „Tasche“ und „Schlichten“, Fräserdurchmesser,
Frästiefe und Aufmaß direkt im Fenster; „Speichern“ legt eine neue Vorlage an,
„Überschreiben“ ersetzt die geöffnete.

Ab 0.9.11 (Erik, drittes Video 25.12.2026): Eingabeleiste mit fester Breite,
links nur der Befehl, im Eingabefeld steht, was verlangt wird. Fenster lässt
sich bis ca. 1130 Pixel verkleinern. Drehen zeigt Bezugslinie, Winkelbogen und
Winkel und rastet sanft alle 45° ein. Kopieren/Reihe und Spiegeln/Spiegelkopie
als Aufklappknöpfe, Auswählen im Reiter Bearbeiten. Skalieren ohne Gummilinie,
mit „Achsen verriegeln“ (aus: Faktor X und Y getrennt). NC-Pfade → „Frässeite“
legt Seite und Richtung je Geometrie fest (Pfeil in der Zeichnung); neue
Konturbearbeitungen und Vorlagen übernehmen sie.

Ab 0.9.10 (Erik, zweites Video 25.12.2026): Ein geschlossener Linienzug aus
Linien wird automatisch ein Element. Neue Rohteile haben den Nullpunkt links
unten (wie an der Maschine). In der 3D-Ansicht lässt sich weiterarbeiten
(wählen, verschieben, zeichnen; mittlere Maustaste dreht). Kontur: Seite außen,
innen, auf der Linie oder bei offenen Linien links/rechts; die Fräsrichtung
zeigt den Umlaufsinn (Uhrzeigersinn) an.

Ab 0.9.9 (Erik, Video 25.12.2026): Lineale oben (X) und links (Y) mit Marker für
die Mausposition. Vereinigen, Differenz, Schnitt und XOR: erst alle Konturen
anklicken, rechte Maustaste rechnet (auch mehr als zwei). Geometrie → „Tiefe“
(oder Eigenschaften → Tiefe) legt die Z-Ausdehnung fest; Ansicht → „3D“ zeigt
die Zeichnung als Drahtmodell mit diesen Tiefen (sonst Tiefe der Bearbeitung).
Die Datei-Seite zeigt die Vorschau sofort und beim Überfahren zuverlässig.

Ab 0.9.8 (Erik, 24.12.2026): Endpunkt, Mitte und Zentrum fangen schon, wenn der
Zeiger den Vektor irgendwo berührt; gefangen wird der Punkt, der entlang des
Vektors am nächsten liegt. Ein Vollkreis hat nur einen Start-/Endpunkt (oben).
Verbundene Vektoren werden beim Zeigen zusammen hervorgehoben.

Ab 0.9.7 (Erik, 24.12.2026): Die Gruppe „Fangfunktionen“ im Reiter Geometrie
zeigt Endpunkt, Mitte, Zentrum, Tangente und Schnittpunkt als eigene Knöpfe;
Hilfsnullpunkt und Sperre sind dort entfernt.

Ab 0.9.6 (Erik, 24.12.2026): keine klassische Menüleiste mehr, alles steht im
Menüband (Tasten wie Strg+S, Strg+Z, Entf wirken weiter). Hell/dunkel wird
beim Umschalten von Windows überall übernommen. **Vorlagen (Styles)** lassen
sich öffnen (Doppelklick), ändern, neu anlegen, kopieren und auf gewählte
Konturen anwenden; jeder Schritt wird im gewohnten Bearbeitungsfenster eingestellt.

Ab 0.9.4 (Eriks Video vom 22.12.2026):

* **Erst der Befehl, dann die Auswahl** wie in alphaCAM: Verschieben, Drehen …
  ohne Auswahl anklicken, dann Elemente anklicken, **rechte Maustaste** beendet
  die Auswahl. Ab 0.9.5 bleibt der Befehl danach aktiv (wie alphaCAM), bis
  Esc oder die rechte Maustaste ohne gewählte Elemente ihn beendet.
* Kreise haben Fangpunkte: Endpunkt oben (und die Quadranten), Mitte unten.
* Rechts das **Eigenschaften**-Feld zum Eintippen (Ebene, Koordinaten,
  Durchmesser, Länge, Winkel; Rückgängig mit Strg+Z).
* Werkzeugbibliothek mit Knopf **„Fertig – zurück zur Zeichnung“**.
* Neue Bearbeitungen und Vorlagen fräsen im **Gegenlauf**.
* Bahnen rechnen nach jeder Änderung von selbst nach; ist die Kontur gelöscht,
  verschwindet die Bahn (Bearbeitung „Kontur gelöscht“).
* **3D-Simulation mit OpenGL**: Rohteil als Körper in voller Auflösung,
  Werkzeug mit Schneide, Schaft und Halter, gefräste Flächen in der Farbe des
  Werkzeugs (T1 cyan, T2 orange, T3 magenta, T4 gelb), drehen/schieben/zoomen,
  Ansichten Iso/Oben/Vorne/Rechts, gleichmäßig langsames Abspielen. Ohne
  OpenGL 3.3 erscheint die einfache 3D-Ansicht (`OPENMILL_NO_GL=1` erzwingt sie).
* Maschine **HAASE AL1290 Profi** eingetragen (Verfahrweg 1270 × 925 × 124 mm,
  6000 mm/min); Vorschübe werden auf den Maschinenwert begrenzt.

## Zeichnen (Reiter „Geometrie“ und „Bearbeiten“)

| Leiste | Befehle |
|---|---|
| Linie | Auswählen, 2 Punkte (geht am Endpunkt weiter), Konturzug, Länge + Winkel, parallel im Abstand |
| Kreis | Zentrum + Punkt, Zentrum + Radius, 2 Punkte, 3 Punkte, 2 Punkte + Radius, konzentrisch |
| Bogen | Zentrum + Punkt + Winkel, 3 Punkte, tangential anschließend |
| Rechteck | 2 Ecken, Mitte + Maße, mit Eckenradius |
| Formen | Langloch, Vieleck |
| Ändern (erst auswählen) | Verschieben, Kopieren, Drehen, Spiegeln, Spiegeln (Kopie), Skalieren, Reihe, Verbinden, Richtung umkehren |
| Trimmen | Trimmen, Beide trimmen, Kürzen/Verlängern, Brechen/Teilen, Abrunden, Fase |
| Kontur | Offset (Seite per Klick), Vereinigen, Abziehen, Schnittmenge, XOR, „Originale behalten“, Eckenradius |

Boolesche Operationen: Sind schon zwei oder mehr geschlossene Konturen
ausgewählt, wirkt der Knopf sofort (Abziehen: größte Kontur minus die
übrigen). Sonst nacheinander zwei Konturen anklicken. Als Kontur zählt auch
ein geschlossener Zug aus einzelnen Linien und Bögen.

Vektorisierte Konturen sind ein einziges Objekt („Geschlossene Kontur“);
bei mehr als 12 Punkten werden keine Punktgriffe angezeigt.

Symbole: Fang- und Zeichensymbole aus LibreCAD (CC0, siehe
`src/openmill/data/icons/librecad/QUELLE.md`), übrige im gleichen Stil selbst
erstellt.

Bedienung für alle Befehle gleich: Die Zeile unten sagt, was als Nächstes
kommt. Jeder Wert geht per Mausklick oder per Tastatur (Eingabezeile bzw.
Felder X/Y, Enter). **Esc** bricht ab, **rechte Maustaste** nimmt den letzten
Punkt zurück. Mausrad zoomt um den Mauszeiger, mittlere Maustaste verschiebt,
**Strg+0** zeigt alles.

Auswählen: Klick, Umschalt+Klick ergänzt; Fenster von links nach rechts wählt
nur, was ganz innen liegt, von rechts nach links alles, was berührt wird.
Blaue Griffe ziehen ändert das Element, **Entf** löscht. Alles ist mit
**Strg+Z** rückgängig zu machen (Strg+Y wiederholt).

Fangen (Leiste unter den Zeichenbefehlen, Tasten wie in alphaCAM):

| Taste | Fang | Taste | Fang |
|---|---|---|---|
| F2 | Auto (End-, Mittel-, Zentrums-, Schnittpunkt) | F8 | Zentrum |
| F3 | Ortho (waagerecht/senkrecht) | F9 | Schnittpunkt |
| F5 | Raster | F10 | Tangente |
| F6 | Endpunkt | F11 | Lot |
| F7 | Mitte (mit „Teilung“ auch Drittel …) | F12 | Parallel |

Dazu „Auf Element“ und „Abstand“ (Punkt im eingestellten Abstand vom Ende).
Das Fangsymbol und sein Name erscheinen am Cursor; Fangradius 10 Pixel.
Die Tasten lassen sich unter **Extras > Tastenbelegung** ändern und werden
gespeichert. „Nullpunkt setzen“ (unten rechts) legt den relativen Nullpunkt
fest; „Nullpunkt sperren“ bezieht `@`-Eingaben dann immer auf ihn statt auf
den letzten Punkt.

Ebenen (linke Seitenleiste): Die markierte Ebene bekommt neue Elemente.
Gesperrte Ebenen lassen sich nicht wählen, Hilfslinien-Ebenen werden nie
gefräst.

Hinweis zur Technik: Die Zeichenfläche ist ein eigenes `QWidget` statt der in
der Spezifikation genannten `QGraphicsView`. So gibt es nur eine Kopie der
Geometrie (im Kern), die direkt gemalt wird.

## Bild vektorisieren (Reiter „Projekt“, Gruppe Bild)

1. **Bild laden …** (PNG, JPG, BMP, TIFF). Die linke obere Bildecke liegt im
   Nullpunkt, wie die linke obere Ecke des Rohteils.
2. **Maßstab** in mm pro Pixel eintragen oder **Maßstab über 2 Punkte …**:
   zwei Punkte im Bild anklicken (z. B. die Enden eines Lineals) und den echten
   Abstand eintippen. Drehung und Lage lassen sich ebenfalls einstellen.
3. Material erkennen nach **Helligkeit** (Schwellwert, auf Wunsch
   „Ungleichmäßiges Licht ausgleichen“ für Leuchttisch-Fotos) oder nach
   **Farbe**: „Farbe im Bild anklicken …“, dann aufs Werkzeug klicken (mehrmals
   für mehrere Farben), Farbtoleranz einstellen. Dazu Rauschfilter,
   „Flächen am Bildrand weglassen“, Mindestfläche, Glättung und Genauigkeit.
   Die Vorschau färbt das erkannte Material **rot** ein (wie Aspire), die
   gefundenen Konturen erscheinen grün.
4. **Konturen übernehmen** legt sie auf eine neue Ebene „Vektorisiert 1“
   (rückgängig machbar). Das Bild bleibt beim Zeichnen im Hintergrund sichtbar.

Das Bild selbst wird nicht in die Projektdatei kopiert, nur sein Pfad, Maßstab
und Lage. Die Vektorisierung nutzt nur OpenCV; das in der Spezifikation
genannte `potracer` entfällt (GPL und für große Fotos zu langsam).

## Werkzeuge, Rohteil und Maschine

* **Reiter „Projekt“ → Maschine & Rohteil**: Rohteil (Länge, Breite, Dicke, Nullpunkt,
  Material) und Maschine. Z 0 ist die Oberseite. Das Rohteil erscheint beim
  Zeichnen als gestrichelter Rahmen. Fehlen Maschinenwerte (0), steht unten
  eine gelbe Warnung.
* **Fräsen → Werkzeuge**: Werkzeugbibliothek mit allen Feldern, Bild des
  Werkzeugs und berechneten Schnittdaten (n = vc·1000/(π·d), F = fz·z·n,
  Eintauchen = F × Faktor des Materials). Die Drehzahl wird auf die
  Höchstdrehzahl der Maschine begrenzt.
* Werkzeuge, Materialtabelle und Maschinen liegen im Benutzerordner
  (Windows `%APPDATA%\OpenMill`, Linux `~/.local/share/OpenMill`) und gelten
  für alle Projekte. Beim ersten Start werden die Vorgaben aus
  `src/openmill/data` dorthin kopiert.

## Fräsbahnen (Reiter „NC-Pfade“)

**Schnell mit Vorlagen** (wie die Styles / „Wkz-Matten“ in alphaCAM): Konturen
anklicken, links unter **Vorlagen** z. B. „Tasche D10 + D06 T20“ doppelklicken.
Die Bearbeitungen werden angelegt und gleich berechnet. Der Name sagt, was
drin ist: D = Werkzeugdurchmesser, T = Tiefe, AM = Aufmaß. Das Werkzeug wird
über den Durchmesser aus der Werkzeugbibliothek genommen. „Als Vorlage
speichern …“ merkt sich die gewählte Bearbeitung (mit allen Bearbeitungen
derselben Konturen) als eigene Vorlage. Die Vorlagen stehen in
`templates.json` im Benutzerordner.

**Von Hand:**

1. Konturen anklicken (Umschalt für mehrere), dann **Tasche** oder
   **Konturfräsen**. Bei der Tasche sind innere Konturen Inseln.
2. Es öffnet sich das Fenster der Bearbeitung mit den Reitern
   **Allgemein** (Werkzeug, Konturen, Gleich-/Gegenlauf, Seite),
   **Ebenen und Schnitte** (Freifahrebene, Sicherheitsebene, Endtiefe,
   Zustellung), **Bearbeitungsdaten** (Aufmaß, Bahnabstand, Eintauchen bzw.
   Anfahren und Haftstellen) und **Werkzeug** (Schnittdaten). Ein Bild daneben
   zeigt, was das Feld mit dem Cursor bedeutet.
3. **OK** berechnet. Die Bahn erscheint blau (Eilgang rot gestrichelt),
   Hinweise (z. B. Restmaterial in Engstellen) stehen unten im Fenster.
4. Seitenleiste „Bearbeitungen“: Gruppen je Werkzeug, Haken = im G-Code,
   Pfeile = Reihenfolge, rechte Maustaste = Ändern/Update/Kopieren/Löschen.
   Wird eine Kontur geändert, steht „veraltet“ dabei.

Gleichlauf bei rechtsdrehender Spindel: außen im Uhrzeigersinn, innen und in
Taschen gegen den Uhrzeigersinn. Die Bahnen werden nicht gespeichert, nur die
Einstellungen; beim Öffnen wird neu gerechnet.

## G-Code (Reiter „Projekt“, Gruppe NC)

Der G-Code hat genau das Format des alphaCAM-Programms, das in der Werkstatt
unverändert auf der Maschine läuft (Vorlage `post/templates/haas_alphacam.j2`):

```
N10 G53 G71
N20 G40 G90
N30 T1 D10
N40 M03 S11000
N50 M08
N60 G00 Z10
N70 G00 X100.5 Y40.25
N80 G00 Z3
N90 G01 Z-15 F500
N100 G02 J-1.5 X102 Y38.75 F1000
…
N2480 M05 M09
N2490 M30
```

Regeln: Satznummern in 10er-Schritten; jeder Bewegungssatz mit G-Befehl;
nur geänderte Achsen; Eilgang erst hoch, dann seitlich (immer X und Y);
Bögen mit I/J vor X/Y, I bzw. J = 0 entfällt, Vollkreise als zwei Halbkreise;
F nur bei Änderung; Zahlen mit höchstens 3 Nachkommastellen ohne Nullen am
Ende; Werkzeugwechsel `T<Nummer> D<Korrektur>` ohne M06; Ende `M05 M09`, `M30`;
Datei mit Windows-Zeilenende (CRLF), Endung `.anc`. Die Korrekturnummer D
steht beim Werkzeug („Korrektur (D)“, Vorgabe T1 → D10, T2 → D6 wie im
Referenzprogramm). Getestet wird das Format mit einem Golden-File
(`tests/fixtures/square_pocket.anc`, neu erzeugen mit
`python tests/post/golden.py`) und – falls vorhanden – mit dem echten
Referenzprogramm (`OPENMILL_REFERENZ=<Ordner>`): Lesen und neu Schreiben ergibt
es Zeile für Zeile wieder.

Eigene Vorlage: `haas_alphacam.j2` kopieren, anpassen und den Dateinamen in der
Maschine unter „Postprozessor“ eintragen.

## Simulation (Projektmanager → Simulation)

Simuliert wird der erzeugte G-Code selbst (oder eine geöffnete G-Code-Datei,
z. B. ein alphaCAM-Programm). Das Rohteil ist ein Höhenbild mit 0,25-mm-Zellen;
Farbe = Tiefe (hell = Oberseite, blau = tief, schwarz = durchgefräst).
Start/Pause, Einzelschritt, Tempo und Positionsschieber; „Bis Ende“ zeigt das
fertige Teil. Rechts: Laufzeit (Weg/Vorschub + Eilweg/Eilgang + 15 s je
Werkzeugwechsel; ohne eingetragenen Eilgang mit 10 000 mm/min gerechnet) und
Prüfungen: Verfahrweg, Tiefe größer als Schneidenlänge, senkrechtes Eintauchen
ins Material, Eilgang durch Material, Drehzahl/Vorschub über Maschinenwert.
Klick auf eine Meldung springt an die Stelle.

Die 3D-Ansicht mit pyvista (Spezifikation M8.4) ist noch nicht eingebaut; die
Draufsicht ist schattiert, damit Stufen und Kanten sichtbar sind.

## Eingaben, die schon funktionieren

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
