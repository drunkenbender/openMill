# Abnahme an der Maschine (M9.3)

Checkliste für die erste Fahrt mit einem Programm aus OpenMill. Ziel: ein
Shadowboard (Werkzeugtafel), das passt, ohne Alarm an der Maschine.

## Am PC

- [ ] OpenMill installiert (Windows: `OpenMill-Setup.exe`, Mint: `.deb`) und startet.
- [ ] Reiter **1 Projekt & Rohteil**: Rohteilgröße und Material stimmen, Nullpunkt
      wie an der Maschine (Vorgabe: oben links, Z0 = Oberseite).
- [ ] **Maschine bearbeiten**: Verfahrwege, Höchstdrehzahl, max. Vorschub und
      Eilgang eingetragen (gelbe Warnung unten ist weg).
- [ ] Reiter **4 Werkzeuge**: T1/T2 = Werkzeuge im Magazin, Durchmesser
      nachgemessen, **Korrektur (D)** wie an der Maschine (Referenz: T1 D10, T2 D6).
- [ ] Foto des Werkzeugs → **2 Bild vektorisieren** → Kontur übernehmen.
- [ ] **3 Zeichnen**: Kontur mit Offset +1 mm aufweiten, Griffmulden (Kreise)
      mit „Vereinigen“ anfügen.
- [ ] **5 Bearbeitungen**: T01 Tasche (Aufmaß 0,5), T02 Kontur innen zum Schlichten.
- [ ] **6 Simulation**: „Bis Ende“, Ergebnis sieht richtig aus; Prüfungen
      gelesen (Eilgang durch Material darf nicht vorkommen).
- [ ] **7 G-Code ausgeben**: speichern (`.anc`), mit dem alphaCAM-Programm
      vergleichen (Aufbau Kopf/Werkzeugwechsel/Ende gleich).

## An der Maschine

- [ ] Programm eingelesen, keine Fehlermeldung beim Laden.
- [ ] Probelauf **in der Luft**: Werkstücknullpunkt Z um z. B. 50 mm höher,
      Eilgang reduziert, Einzelsatz. Bewegungen passen zur Simulation.
- [ ] Werkzeugwechsel T1 → T2 läuft wie beim alphaCAM-Programm.
- [ ] Erster Schnitt mit reduziertem Vorschub, dann 100 %.
- [ ] Gefrästes Tablett: Werkzeuge passen hinein, Tiefe stimmt.

Gefundene Abweichungen bitte mit Zeilennummer aus dem G-Code melden.

> Die Software ersetzt die Prüfung an der Maschine nicht. Jedes neue Programm
> zuerst simulieren und mit erhöhtem Nullpunkt in der Luft fahren.
