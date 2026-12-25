"""Alle Texte der Oberfläche an einer Stelle.

So bleiben die Texte einheitlich und lassen sich später übersetzen.
Neue Texte bitte hier eintragen, nicht direkt im Oberflächen-Code.
"""

from __future__ import annotations

APP_TITLE = "OpenMill"
WINDOW_TITLE = "OpenMill – CAD/CAM Lehrwerkstatt"
UNTITLED = "Unbenannt"

# Reiter = Arbeitsschritte, in dieser Reihenfolge (wie im UI-Entwurf)

# Seitenleisten
DOCK_OPERATIONS = "Bearbeitungen"
DOCK_LAYERS = "Ebenen"
DOCK_PROPERTIES = "Eigenschaften"

# Menüs
MENU_FILE = "&Datei"
MENU_HELP = "&Hilfe"
ACTION_QUIT = "&Beenden"
ACTION_ABOUT = "Ü&ber OpenMill"
ACTION_EXAMPLE = "&Beispielprojekt öffnen"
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
STATUS_CURSOR_REL = "Abstand {dist}  Winkel {angle}°"
STATUS_CURSOR_REL_NONE = "Abstand –  Winkel –"

# Menüs (ab M2)
MENU_EDIT = "&Bearbeiten"
MENU_VIEW = "&Ansicht"
MENU_TOOLBARS = "&Werkzeugleisten"
ACTION_TOOLBAR_TEXT = "&Beschriftung unter den Symbolen"
ACTION_TOOLBARS_RESET = "Werkzeugleisten &zurücksetzen"
BAR_FILE = "Datei"
BAR_NC = "NC: Arbeitsschritte"
NC_TOOLS = "Werkzeuge"
NC_TOOLS_TIP = "Werkzeugbibliothek und Schnittdaten (nochmal klicken: zurück zur Zeichnung)"
NC_POCKET = "Tasche"
NC_POCKET_TIP = "Neue Tasche aus den ausgewählten Konturen"
NC_PROFILE = "Konturfräsen"
NC_PROFILE_TIP = "Neue Konturbearbeitung aus den ausgewählten Konturen"
NC_COMPUTE = "Berechnen"
NC_COMPUTE_TIP = "Alle veralteten Fräsbahnen neu berechnen"
NC_SIM = "Simulation"
NC_SIM_TIP = "Simulation mit Materialabtrag"
NC_GCODE = "G-Code"
NC_GCODE_TIP = "G-Code erzeugen und speichern"
ACTION_NEW = "&Neu"
ACTION_OPEN = "Ö&ffnen …"
ACTION_SAVE = "&Speichern"
ACTION_SAVE_AS = "Speichern &unter …"
ACTION_IMPORT_DXF = "DXF &importieren …"
ACTION_EXPORT_DXF = "DXF &exportieren …"
ACTION_UNDO = "&Rückgängig"
ACTION_UNDO_NAMED = "&Rückgängig: {name}"
ACTION_REDO = "&Wiederholen"
ACTION_DELETE = "&Löschen"
ACTION_SELECT_ALL = "&Alles auswählen"
ACTION_ZOOM_ALL = "&Zoom Alles"
FILTER_PROJECT = "OpenMill-Projekt (*.omp)"
FILTER_DXF = "DXF-Zeichnung (*.dxf)"
TITLE_OPEN = "Projekt öffnen"
TITLE_SAVE = "Projekt speichern"
TITLE_IMPORT_DXF = "DXF importieren"
TITLE_EXPORT_DXF = "DXF exportieren"
TITLE_ERROR = "Fehler"
TITLE_UNSAVED = "Nicht gespeichert"
ASK_SAVE_CHANGES = "Die Zeichnung wurde geändert. Änderungen speichern?"
MSG_SAVED = "Gespeichert: {path}"
MSG_LOADED = "Geöffnet: {path}"
MSG_DXF_IMPORTED = "{count} Element(e) aus DXF übernommen."
MSG_DXF_EXPORTED = "{count} Element(e) als DXF gespeichert."
MSG_DELETED = "{count} Element(e) gelöscht."
MSG_SELECTED = "{count} Element(e) ausgewählt."
MSG_LAYER_LOCKED = "Die aktuelle Ebene ist gesperrt oder ausgeblendet. Bitte eine andere wählen."
MSG_CREATED = "{what} erstellt."

# Zeichenfläche und Eingabezeile
INPUT_X = "X"
INPUT_Y = "Y"
INPUT_LINE_TIP = (
    "Punkt eingeben und Enter: 30,40 absolut · @10,0 relativ · @50<90 Länge<Winkel · "
    "Rechnen erlaubt (420/3). Leere Eingabe + Enter beendet den Konturzug."
)
INPUT_OK = "OK"
PROMPT_SELECT = (
    "Auswählen: Klick, Umschalt+Klick ergänzt, Fenster ziehen "
    "(links→rechts: ganz innen, rechts→links: berührt), Entf löscht"
)
TOOL_SELECT = "Auswählen"

# Zeichenbefehle: Gruppen (Knöpfe) und Varianten (Aufklappmenü)
GROUP_LINE = "Linie"
GROUP_CIRCLE = "Kreis"
GROUP_ARC = "Bogen"
GROUP_RECT = "Rechteck"
GROUP_SHAPES = "Formen"

TOOL_LINE_2P = "Linie: 2 Punkte"
TOOL_POLYLINE = "Konturzug"
TOOL_LINE_LEN_ANGLE = "Linie: Länge und Winkel"
TOOL_LINE_PARALLEL = "Linie: parallel im Abstand"
TOOL_CIRCLE_CP = "Kreis: Zentrum + Punkt"
TOOL_CIRCLE_CR = "Kreis: Zentrum + Radius"
TOOL_CIRCLE_2P = "Kreis: 2 Punkte (Durchmesser)"
TOOL_CIRCLE_3P = "Kreis: 3 Punkte"
TOOL_CIRCLE_2PR = "Kreis: 2 Punkte + Radius"
TOOL_CIRCLE_CONC = "Kreis: konzentrisch"
TOOL_ARC_CPA = "Bogen: Zentrum + Punkt + Winkel"
TOOL_ARC_3P = "Bogen: 3 Punkte"
TOOL_ARC_TAN = "Bogen: tangential anschließend"
TOOL_RECT_2P = "Rechteck: 2 Ecken"
TOOL_RECT_CENTER = "Rechteck: Mitte + Maße"
TOOL_RECT_RADIUS = "Rechteck: mit Eckenradius"
TOOL_SLOT = "Langloch"
TOOL_POLYGON = "Vieleck"

P_FIRST_POINT = "Ersten Punkt angeben"
P_NEXT_POINT = "Nächsten Punkt angeben (Esc beendet, rechte Maustaste nimmt zurück)"
P_POLY_NEXT = "Nächster Punkt · Enter ohne Eingabe beendet · Klick auf Anfang schließt"
P_START_POINT = "Startpunkt angeben"
P_LENGTH = "Länge eingeben"
P_ANGLE = "Winkel in Grad eingeben (0° = +X, gegen den Uhrzeigersinn)"
P_PICK_LINE = "Linie anklicken"
P_DISTANCE = "Abstand eingeben"
P_SIDE = "Seite anklicken"
P_CENTER = "Zentrum angeben"
P_POINT_ON_CIRCLE = "Punkt auf dem Kreis angeben"
P_RADIUS = "Radius eingeben oder Punkt klicken"
P_POINT_1 = "Ersten Punkt angeben"
P_POINT_2 = "Zweiten Punkt angeben"
P_POINT_3 = "Dritten Punkt angeben"
P_PICK_CIRCLE = "Kreis oder Bogen anklicken"
P_ARC_START = "Startpunkt des Bogens angeben"
P_ARC_MID = "Punkt auf dem Bogen angeben"
P_ARC_END = "Endpunkt des Bogens angeben"
P_ARC_SWEEP = "Öffnungswinkel eingeben (+ GUZ, − UZ) oder Endrichtung klicken"
P_PICK_END = "Element nahe dem Ende anklicken, an das angeschlossen wird"
P_CORNER_1 = "Erste Ecke angeben"
P_CORNER_2 = "Gegenüberliegende Ecke angeben"
P_WIDTH = "Breite (X) eingeben"
P_HEIGHT = "Höhe (Y) eingeben"
P_CORNER_RADIUS = "Eckenradius eingeben"
P_SLOT_C1 = "Anfang: Mitte der ersten Rundung anklicken (oder X,Y eintippen)"
P_SLOT_C2 = ("Ende: Mitte der zweiten Rundung anklicken – oder Länge Mitte bis Mitte "
             "eintippen, z. B. @100<0 (F3 = gerade)")
P_SLOT_WIDTH = "Breite eintippen (z. B. 25) – oder auf den gewünschten Rand klicken"
P_SIDES = "Anzahl der Ecken eingeben"
P_POLY_CORNER = "Eckpunkt angeben"

ERR_NEED_POINT = "Hier wird ein Punkt erwartet."
ERR_NEED_NUMBER = "Hier wird eine Zahl erwartet."
ERR_NEED_PICK = "Bitte ein Element in der Zeichnung anklicken."
ERR_NOTHING_PICKED = "Dort liegt kein passendes Element."
ERR_WHOLE_NUMBER = "Bitte eine ganze Zahl eingeben."

# Ebenen-Panel
LAYER_COL_NAME = "Name"
LAYER_COL_VISIBLE = "Sichtbar"
LAYER_COL_LOCKED = "Gesperrt"
LAYER_COL_CONSTRUCTION = "Hilfslinien"
LAYER_NEW = "Neu"
LAYER_DELETE = "Löschen"
LAYER_NEW_NAME = "Ebene {n}"
LAYER_CURRENT_TIP = "Neue Elemente landen auf der markierten Ebene."
LAYER_COL_TIPS = (
    "Doppelklick zum Umbenennen",
    "Ebene anzeigen oder ausblenden",
    "Gesperrte Elemente lassen sich nicht wählen oder ändern",
    "Hilfslinien werden nie gefräst",
)

# Eigenschaften-Panel
ACT_SNAP_BAR = "Fangleiste"
ACT_SNAP_BAR_TIP = "Leiste mit den Objektfängen unten ein- oder ausblenden"
PAGE_DONE = "Fertig – zurück zur Zeichnung"
PAGE_DONE_TIP = "Geänderte Werte werden vorher gespeichert."
PROP_NONE = "Nichts ausgewählt."
PROP_MANY = "{count} Elemente ausgewählt."
PROP_TYPE = {"Line": "Linie", "Arc": "Bogen", "Circle": "Kreis", "Polyline": "Polylinie"}
PROP_CLOSED_CONTOUR = "Geschlossene Kontur (ein Objekt)"
PROP_LAYER = "Ebene"
PROP_START = "Anfang"
PROP_END = "Ende"
PROP_CENTER = "Zentrum"
PROP_RADIUS = "Radius"
PROP_LENGTH = "Länge"
PROP_ANGLES = "Winkel"
PROP_DIRECTION = "Richtung"
PROP_CCW = "GUZ"
PROP_CW = "UZ"
PROP_POINTS = "Punkte"
PROP_CLOSED = "geschlossen"
PROP_OPEN = "offen"
PROP_SIZE = "Größe"
PROP_START_X = "Anfang X"
PROP_START_Y = "Anfang Y"
PROP_END_X = "Ende X"
PROP_END_Y = "Ende Y"
PROP_ANGLE = "Winkel °"
PROP_CENTER_X = "Mitte X"
PROP_CENTER_Y = "Mitte Y"
PROP_DIAMETER = "Durchmesser"
PROP_START_ANGLE = "Startwinkel °"
PROP_END_ANGLE = "Endwinkel °"
PROP_POS_X = "Lage X (links)"
PROP_POS_Y = "Lage Y (unten)"
PROP_HINT = "Werte eintippen und Enter drücken – Rückgängig geht mit Strg+Z."
MSG_GRIP_IMPOSSIBLE = "Diese Form ist so nicht möglich."

# Fangen (M3)
SNAP_BAR = "Fangen"
SNAP_NAMES = {
    "auto": "Auto",
    "ortho": "Ortho",
    "grid": "Raster",
    "end": "Endpunkt",
    "middle": "Mitte",
    "center": "Zentrum",
    "intersection": "Schnittpunkt",
    "tangent": "Tangente",
    "perpendicular": "Lot",
    "parallel": "Parallel",
    "on_entity": "Auf Element",
    "distance": "Abstand",
}
SNAP_TIPS = {
    "auto": "End-, Mittel-, Zentrums- und Schnittpunkte zugleich",
    "ortho": "Nur waagerecht oder senkrecht zum letzten Punkt",
    "grid": "Auf das sichtbare Raster",
    "end": "Start- oder Endpunkt einer Linie, eines Bogens oder Teilstücks",
    "middle": ("Mittelpunkt einer Linie oder eines Bogens; "
               "mit „Mitte teilen in“ auch Drittel-, Viertelpunkte …"),
    "center": "Zentrum eines Kreises oder beliebigen Bogens (Zeiger auf die Rundung)",
    "intersection": "Schnittpunkt zweier Linien, Bögen oder Kreise",
    "tangent": "Tangential fangen: Berührpunkt vom letzten Punkt an einen Kreis oder Bogen",
    "perpendicular": "Lotfußpunkt vom letzten Punkt auf ein Element",
    "parallel": "Richtung parallel zu einer Linie der Zeichnung",
    "on_entity": "Beliebiger Punkt auf einem Element",
    "distance": "Punkt im eingestellten Abstand vom Ende eines Elements",
}
SNAP_DIVISIONS = "Mitte teilen in"
SNAP_DIVISIONS_TIP = (
    "Gehört zum Fang „Mitte“ (F7): 2 = Mittelpunkt, 3 = Drittelpunkte, 4 = Viertelpunkte …")
SNAP_DISTANCE = "Abstand auf Element"
SNAP_DISTANCE_TIP = (
    "Gehört zum Fang „Abstand“: fängt den Punkt, der so weit vom nächsten Endpunkt\n"
    "des Elements entfernt liegt (z. B. Bohrung 10 mm von der Ecke).")
REL_ZERO_SET = "Rel. Nullpunkt\nsetzen"
REL_ZERO_SET_TIP = (
    "Hilfs-Nullpunkt zum Zeichnen: Nächster Klick legt ihn fest.\n"
    "Eingaben mit @ (z. B. @10,0) zählen dann ab diesem Punkt.\n"
    "Hat nichts mit dem Nullpunkt der Maschine oder des Werkstücks zu tun.")
REL_ZERO_LOCK = "Rel. Nullpunkt\nfesthalten"
REL_ZERO_LOCK_TIP = (
    "Gesperrt: @-Eingaben beziehen sich immer auf den relativen Nullpunkt. "
    "Offen: auf den letzten Punkt."
)
MSG_REL_ZERO = "Relativer Nullpunkt: {x} | {y}"
INPUT_CAPTION = "<b>Eingabe:</b>"
INPUT_PLACEHOLDER_POINT = "Punkt: 30,40  oder  @10,0  oder  @50<90 – dann Enter"
INPUT_PLACEHOLDER_SELECT = "Elemente anklicken oder Rahmen ziehen"
INPUT_EXAMPLE_POINT = "  (klicken oder z. B. 30,40)"
INPUT_EXAMPLE_NUMBER = "  (Zahl, dann Enter)"
INPUT_PLACEHOLDER_NUMBER = "Zahl hier eintippen (z. B. 5) – dann Enter"
P_REL_ZERO = "Punkt für den relativen Nullpunkt anklicken"

# Tastenbelegung
MENU_EXTRAS = "E&xtras"
ACTION_SHORTCUTS = "&Tastenbelegung …"
SHORTCUTS_TITLE = "Tastenbelegung"
SHORTCUTS_COL_ACTION = "Funktion"
SHORTCUTS_COL_KEY = "Taste"
SHORTCUTS_DEFAULTS = "Standard (alphaCAM)"
SHORTCUTS_HINT = "Feld anklicken und neue Taste drücken. Wird beim Beenden gespeichert."
SHORTCUTS_DUPLICATE = "Die Taste {key} ist mehrfach belegt: {names}."

# Bearbeiten (M4)
MSG_DONE = "{what}: erledigt."
MSG_NEED_SELECTION = "Bitte zuerst die Elemente auswählen, dann „{what}“ wählen."
P_GATHER = (
    "Elemente anklicken ({count} gewählt) – <b>rechte Maustaste</b> oder Enter: Auswahl fertig"
)
GROUP_MODIFY = "Ändern"
GROUP_TRIM = "Trimmen"
GROUP_CONTOUR = "Kontur"
BAR_KEYS = {"Linie": "line", "Kreis": "circle", "Bogen": "arc", "Rechteck": "rect",
            "Formen": "shapes", "Ändern": "modify", "Trimmen": "trim", "Kontur": "contour"}
"""Stabile Namen der Leisten (für das Speichern der Lage)."""
BAR_TITLES = {"Linie": "Zeichnen: Linien", "Kreis": "Zeichnen: Kreise",
              "Bogen": "Zeichnen: Bögen", "Rechteck": "Zeichnen: Rechtecke",
              "Formen": "Zeichnen: Formen", "Ändern": "Ändern", "Trimmen": "Trimmen",
              "Kontur": "Kontur (Offset, boolesche Operationen)"}
KEEP_ORIGINALS_SHORT = "Originale"
TOOL_MOVE = "Verschieben"
TOOL_COPY = "Kopieren"
TOOL_ROTATE = "Drehen"
TOOL_MIRROR = "Spiegeln"
TOOL_MIRROR_COPY = "Spiegeln (Kopie)"
TOOL_SCALE = "Skalieren"
TOOL_ARRAY = "Reihe"
TOOL_JOIN = "Verbinden"
TOOL_REVERSE = "Richtung umkehren"
TOOL_TRIM = "Trimmen"
TOOL_TRIM_BOTH = "Beide trimmen"
TOOL_EXTEND = "Kürzen/Verlängern"
TOOL_SPLIT = "Brechen/Teilen"
TOOL_FILLET = "Abrunden"
TOOL_CHAMFER = "Fase"
TOOL_OFFSET = "Offset"
TOOL_UNION = "Vereinigen"
TOOL_DIFFERENCE = "Abziehen"
TOOL_INTERSECTION = "Schnittmenge"
TOOL_XOR = "XOR"
KEEP_ORIGINALS = "Originale behalten"
KEEP_ORIGINALS_TIP = "Boolesche Operationen: Ausgangskonturen stehen lassen"
CORNER_RADIUS = "Ecken r"
CORNER_RADIUS_TIP = "Boolesche Operationen: Ecken des Ergebnisses abrunden (0 = aus)"
P_BASE_POINT = "Basispunkt angeben"
P_TARGET_POINT = "Zielpunkt angeben"
P_ROTATE_CENTER = "Drehpunkt angeben"
P_ROTATE_ANGLE = "Drehwinkel eingeben (+ im Uhrzeigersinn) oder Richtung klicken"
P_MIRROR_1 = "Ersten Punkt der Spiegelachse angeben"
P_MIRROR_2 = "Zweiten Punkt der Spiegelachse angeben"
P_SCALE_FACTOR = "Faktor eingeben (z. B. 2 oder 0,5)"
P_ARRAY_COUNT = "Anzahl Stück insgesamt eingeben"
P_ARRAY_NEXT = "Lage des zweiten Stücks angeben (Abstand zum Basispunkt)"
P_PICK_CUTTER = "Schneidkante anklicken"
P_PICK_TRIM = "Zu entfernendes Stück anklicken"
P_PICK_FIRST = "Erstes Element anklicken (Seite, die bleibt)"
P_PICK_SECOND = "Zweites Element anklicken (Seite, die bleibt)"
P_PICK_BOUNDARY = "Grenze anklicken"
P_PICK_EXTEND = "Element nahe dem Ende anklicken, das kürzer oder länger werden soll"
P_PICK_SPLIT = "Element an der Stelle anklicken, an der es geteilt wird"
P_FILLET_RADIUS = "Radius eingeben"
P_CHAMFER_1 = "Fasenlänge am ersten Element eingeben"
P_CHAMFER_2 = "Fasenlänge am zweiten Element eingeben"
P_OFFSET_DIST = "Abstand eingeben"
P_PICK_CONTOUR = "Geschlossene Kontur anklicken"
P_OFFSET_SIDE = "Seite anklicken (innen oder außen)"
P_PICK_A = "Erste Kontur anklicken"
P_PICK_B = "Zweite Kontur anklicken"
P_PICK_B_DIFF = "Kontur anklicken, die abgezogen wird"

# Bild vektorisieren (M5)
VEC_IMAGE_GROUP = "Bild"
VEC_LOAD = "Bild laden …"
VEC_LOAD_TITLE = "Bild laden"
VEC_FILTER = "Bilder (*.png *.jpg *.jpeg *.bmp *.tif *.tiff);;Alle Dateien (*)"
VEC_NO_IMAGE = "Noch kein Bild geladen."
VEC_IMAGE_INFO = "{name}: {w} × {h} Pixel = {wmm} × {hmm} mm"
VEC_SCALE = "Maßstab"
VEC_SCALE_SUFFIX = " mm/Pixel"
VEC_SCALE_2P = "Maßstab über 2 Punkte …"
VEC_SCALE_2P_TIP = (
    "Zwei Punkte im Bild anklicken, deren echten Abstand du kennst (z. B. ein Lineal)"
)
VEC_ROTATION = "Drehung"
VEC_POS_X = "Lage X"
VEC_POS_Y = "Lage Y"
VEC_VISIBLE = "Bild anzeigen"
VEC_PARAMS_GROUP = "Vektorisieren"
VEC_THRESHOLD = "Schwellwert"
VEC_INVERT = "Invertieren (helles Teil auf dunklem Grund)"
VEC_MIN_AREA = "Mindestfläche"
VEC_SMOOTH = "Glättung"
VEC_SIMPLIFY = "Genauigkeit"

VEC_RESULT = "{count} Kontur(en) gefunden."
VEC_APPLY = "Konturen übernehmen"
VEC_APPLY_TIP = "Die grünen Konturen kommen auf eine neue Ebene in die Zeichnung"
VEC_LAYER_NAME = "Vektorisiert {n}"
VEC_APPLIED = "{count} Kontur(en) auf Ebene „{layer}“ übernommen."
VEC_TOOL_SCALE = "Maßstab über 2 Punkte"
P_SCALE_1 = "Ersten Punkt im Bild anklicken"
P_SCALE_2 = "Zweiten Punkt im Bild anklicken"
P_SCALE_DIST = "Echten Abstand der beiden Punkte in mm eingeben"
VEC_SCALE_SET = "Maßstab: {scale} mm/Pixel"
VEC_IMAGE_MISSING = "Das Hintergrundbild wurde nicht gefunden: {path}"

# --- M6: Werkzeuge, Rohteil, Maschine ---------------------------------------------
TOOL_TYPE_NAMES = {
    "flat": "Schaftfräser (flach)",
    "ball": "Kugelfräser",
    "bull": "Torusfräser (Eckenradius)",
    "drill": "Bohrer",
    "vbit": "V-Fräser (Gravur)",
}
SPINDLE_NAMES = {"cw": "rechts (M03)", "ccw": "links (M04)"}
COOLANT_NAMES = {"none": "aus", "flood": "Kühlmittel", "mist": "Sprühnebel", "air": "Luft"}
FEED_MODE_NAMES = {"calculated": "berechnen aus vc und fz", "fixed": "feste Werte"}
ORIGIN_NAMES = {
    "top_left": "links oben",
    "bottom_left": "links unten",
    "top_right": "rechts oben",
    "bottom_right": "rechts unten",
    "center": "Mitte",
}

TOOLS_LIST = "Werkzeugbibliothek"
TOOLS_COLUMNS = ("Nr.", "Name", "Typ", "Ø mm")
TOOL_NEW = "Neu"
TOOL_COPY = "Kopieren"
TOOL_DELETE = "Löschen"
TOOL_SAVE = "Übernehmen"
TOOL_SAVE_TIP = "Änderungen in der Werkzeugbibliothek speichern"
TOOL_REVERT = "Verwerfen"
TOOL_MATERIALS = "Materialtabelle …"
TOOL_GROUP_GENERAL = "Werkzeug"
TOOL_GROUP_GEOMETRY = "Maße"
TOOL_GROUP_CUTTING = "Schnittdaten"
TOOL_GROUP_RESULT = "Ergebnis"
TOOL_NUMBER = "Nummer (T)"
TOOLLIB_OFFSET = "Korrektur (D)"
TOOL_NAME = "Name"
TOOL_TYPE = "Typ"
TOOL_DIAMETER = "Durchmesser"
TOOL_LENGTH = "Länge"
TOOL_FLUTE_LENGTH = "Schneidenlänge"
TOOL_FLUTES = "Schneiden"
TOOL_CORNER_RADIUS = "Eckenradius"
TOOL_TIP_ANGLE = "Spitzenwinkel"
TOOL_MAX_STEPDOWN = "max. Zustellung"
TOOL_MAX_DEPTH = "max. Tiefe"
TOOL_SPINDLE = "Drehrichtung"
TOOL_COOLANT = "Kühlung"
TOOL_FEED_MODE = "Schnittwerte"
TOOL_FZ = "Zahnvorschub fz"
TOOL_VC = "Schnittgeschw. vc"
TOOL_VC_EMPTY = "aus Material"
TOOL_RPM = "Drehzahl"
TOOL_FEED_XY = "Vorschub"
TOOL_FEED_Z = "Eintauchvorschub"
TOOL_FEED_Z_EMPTY = "aus Material"
TOOL_MATERIAL = "für Material"
TOOL_RESULT = "Drehzahl S{rpm} · Vorschub F{feed} · Eintauchen F{plunge} mm/min"
TOOL_RESULT_LIMITED = (
    "Achtung: Die Drehzahl wurde auf die Höchstdrehzahl der Maschine ({max} 1/min) begrenzt."
)
TOOL_RESULT_ERROR = "Schnittdaten nicht berechenbar: {error}"
TOOL_NUMBER_TAKEN = "Die Nummer T{n} ist schon vergeben ({name})."
TOOL_SAVED = "Werkzeug T{n} „{name}“ gespeichert."
TOOL_DELETED = "Werkzeug T{n} „{name}“ gelöscht."
TOOL_ASK_DELETE = "Werkzeug T{n} „{name}“ wirklich löschen?"
TOOL_UNSAVED = "Das Werkzeug wurde geändert. Änderungen übernehmen?"
TOOL_NO_SELECTION = "Kein Werkzeug gewählt. Mit „Neu“ ein Werkzeug anlegen."
TOOL_FILE_ERRORS = "Einige Werkzeugdateien konnten nicht gelesen werden: {errors}"
TOOL_DATA_DIR = "Gespeichert in: {path}"

MATERIALS_TITLE = "Materialtabelle"
MATERIALS_HINT = (
    "Richtwerte für die Schnittgeschwindigkeit vc. Der Eintauchvorschub ist "
    "Vorschub × Faktor. Werte für das eigene Werkzeug beim Hersteller nachsehen."
)
MATERIALS_COLUMNS = ("Material", "vc m/min", "Eintauchfaktor")
MATERIALS_ADD = "Material hinzufügen"
MATERIALS_REMOVE = "Material löschen"
MATERIALS_NEW_NAME = "Neues Material"
MATERIALS_INVALID = "Zeile {row}: Name fehlt oder Zahl ungültig."

PROJECT_GROUP = "Projekt"
PROJECT_NAME = "Name"
STOCK_GROUP = "Rohteil"
STOCK_LENGTH = "Länge X"
STOCK_WIDTH = "Breite Y"
STOCK_THICKNESS = "Dicke Z"
STOCK_ORIGIN = "Nullpunkt"
STOCK_ORIGIN_TIP = "Lage des Werkstücknullpunkts auf der Oberseite (Z 0 = Oberseite)"
STOCK_MATERIAL = "Material"
STOCK_HINT = (
    "Z 0 = Oberseite, Unterseite Z {bottom} mm. "
    "Das Rohteil erscheint beim Zeichnen als Rahmen."
)
MACHINE_GROUP = "Maschine"
MACHINE_EDIT = "Maschine bearbeiten …"
MACHINE_OK = "Alle Maschinenwerte sind eingetragen."
MACHINE_MISSING = "Noch nicht eingetragen: {fields}"
MACHINE_STATUS_MISSING = "⚠ Maschine „{name}“: Werte fehlen ({fields})"
MACHINE_UNKNOWN = "Maschine „{id}“ nicht gefunden, „{fallback}“ wird benutzt."

MACHINE_DIALOG_TITLE = "Maschine"
MACHINE_NAME = "Name"
MACHINE_ID = "Kennung"
MACHINE_TRAVEL = "Verfahrweg {axis}"
MACHINE_FROM = "von"
MACHINE_TO = "bis"
MACHINE_MAX_RPM = "Höchstdrehzahl"
MACHINE_MAX_FEED = "max. Vorschub"
MACHINE_RAPID = "Eilgang"
MACHINE_SLOTS = "Werkzeugplätze"
MACHINE_TC_COMMAND = "Befehl Werkzeugwechsel"
MACHINE_WORK_OFFSETS = "Nullpunkte"
MACHINE_SAFE_Z = "Sichere Höhe Z"
MACHINE_RETRACT = "Rückzug am Ende"
MACHINE_POST = "Postprozessor"
MACHINE_ARC_MODE = "Bögen"
MACHINE_DECIMALS = "Nachkommastellen"
MACHINE_PROG_DIGITS = "Stellen Programmnummer"
MACHINE_ZERO_HINT = "0 = noch nicht bekannt (OpenMill warnt dann)."
MACHINE_SAVED = "Maschine „{name}“ gespeichert."

# --- M7: Bearbeitungen -----------------------------------------------------------
OP_TYPE_NAMES = {"profile": "Kontur", "pocket": "Tasche"}
SIDE_NAMES = {"outside": "außen (geschlossene Kontur)", "inside": "innen (geschlossene Kontur)",
              "on": "auf der Linie", "left": "links (offene Linie)",
              "right": "rechts (offene Linie)"}
DIRECTION_SENSE = {
    ("outside", "climb"): "im Uhrzeigersinn",
    ("outside", "conventional"): "gegen den Uhrzeigersinn",
    ("inside", "climb"): "gegen den Uhrzeigersinn",
    ("inside", "conventional"): "im Uhrzeigersinn",
    ("left", "climb"): "in Zeichenrichtung",
    ("left", "conventional"): "gegen die Zeichenrichtung",
    ("right", "climb"): "gegen die Zeichenrichtung",
    ("right", "conventional"): "in Zeichenrichtung",
    ("on", "climb"): "in Zeichenrichtung",
    ("on", "conventional"): "gegen die Zeichenrichtung",
}
"""Umlaufsinn je Seite und Fräsrichtung (rechtslaufende Spindel)."""
SIDE_HINTS = {
    "outside": "Fräser fährt außen um die Kontur, z. B. Teil oder Inlay ausschneiden.",
    "inside": "Fräser fährt innen an der Kontur entlang.",
    "on": "Werkzeugmitte genau auf der Linie (z. B. Gravur, Nut).",
    "left": "Offene Linie: Fräser links neben der Linie (in Zeichenrichtung gesehen).",
    "right": "Offene Linie: Fräser rechts neben der Linie (in Zeichenrichtung gesehen).",
}
DIRECTION_NAMES = {"climb": "Gleichlauf", "conventional": "Gegenlauf"}
ENTRY_NAMES = {"helix": "Helix", "ramp": "Rampe", "plunge": "senkrecht"}
LEAD_NAMES = {"arc": "Bogen", "tangent": "tangential", "perpendicular": "senkrecht",
              "none": "ohne"}
OP_NEW_POCKET = "Neue Tasche"
OP_NEW_PROFILE = "Neue Kontur"
OP_DEFAULT_NAME = "{kind} {n}"
OP_EDIT = "Ändern"
OP_UPDATE = "Neu berechnen"
OP_UPDATE_ALL = "Alle neu berechnen"
OP_DELETE = "Löschen"
OP_COPY = "Kopieren"
OP_UP = "▲"
OP_DOWN = "▼"
OP_UP_TIP = "Bearbeitung nach oben schieben"
OP_DOWN_TIP = "Bearbeitung nach unten schieben"
OP_AUTO_ORDER = "Reihenfolge automatisch"
OP_AUTO_ORDER_TIP = "Nach Werkzeug sortieren, Taschen und Innenkonturen vor Außenkonturen"
OP_COPY_NAME = "{name} (Kopie)"
OP_TOOL_GROUP = "T{n} – {name}"
OP_TOOL_MISSING = "{id} (fehlt in der Werkzeugbibliothek)"
OP_STATE_OK = "✓"
OP_STATE_STALE = "veraltet"
OP_STATE_NEW = "nicht berechnet"
OP_STATE_MISSING = "Kontur gelöscht"
OP_STATE_WARN = "⚠"
OP_NO_SELECTION = (
    "Keine Bearbeitung gewählt. Konturen im Bild rechts anklicken und "
    "„Neue Tasche“ oder „Neue Kontur“ wählen."
)
OP_GROUP_GENERAL = "Bearbeitung"
OP_GROUP_DEPTH = "Tiefe"
OP_GROUP_PROFILE = "Kontur"
OP_GROUP_POCKET = "Tasche"
OP_NAME = "Name"
OP_TYPE = "Art"
OP_TOOL = "Werkzeug"
OP_GEOMETRY = "Konturen"
OP_GEOMETRY_COUNT = "{count} Element(e)"
OP_GEOMETRY_TAKE = "Auswahl übernehmen"
OP_GEOMETRY_TAKE_TIP = "Die rechts gewählten Elemente werden die Konturen dieser Bearbeitung"
OP_DEPTH = "Endtiefe Z"
OP_STEPDOWN = "Zustellung"
OP_LEAVE = "Aufmaß"
OP_DIRECTION = "Fräsrichtung"
OP_CLEARANCE = "Annäherung über Oberseite"
OP_SAFE_Z = "Sichere Höhe Z"
OP_SIDE = "Seite"
OP_LEAD = "Anfahren"
OP_LEAD_SIZE = "Anfahrradius/-länge"
OP_TABS = "Haftstellen"
OP_TAB_WIDTH = "Stegbreite"
OP_TAB_HEIGHT = "Steghöhe"
OP_STEPOVER = "Bahnabstand"
OP_ENTRY = "Eintauchen"
OP_ENTRY_RADIUS = "Helix-Radius"
OP_ENTRY_ANGLE = "Eintauchwinkel"
OP_APPLY = "Übernehmen und berechnen"
OP_WARNINGS_NONE = "Keine Hinweise."
OP_NEED_GEOMETRY = "Erst Konturen anklicken (rechts), dann „{kind}“."
OP_COMPUTED = "„{name}“ berechnet: {moves} Bewegungen."
OP_STATUS = "{count} Bearbeitung(en), {stale} veraltet"

# ---------------------------------------------------------------------------
# M8: Simulation und G-Code
# ---------------------------------------------------------------------------
SIM_SOURCE_PROJECT = "Programm aus den Bearbeitungen"
SIM_SOURCE_FILE = "G-Code-Datei: {name}"
SIM_OPEN_FILE = "G-Code-Datei öffnen …"
SIM_OPEN_FILTER = "G-Code (*.anc *.nc *.mpf *.tap *.txt);;Alle Dateien (*)"
SIM_USE_PROJECT = "Bearbeitungen simulieren"
SIM_START = "Start"
SIM_PAUSE = "Pause"
SIM_STEP = "Einzelschritt"
SIM_RESET = "Zum Anfang"
SIM_TO_END = "Bis Ende"
SIM_TOLERANCE = "Toleranz"
SIM_TOLERANCE_TIP = "Rastergröße der Simulation: fein = genauer, aber langsamer."
SIM_TRANSPARENCY = "Transparenz"
SIM_ALPHA_STOCK = "Rohteil"
SIM_ALPHA_PATHS = "Fräsbahnen"
SIM_ALPHA_TOOL = "Werkzeug"
SIM_ALPHA_TIP = "Links deckend, rechts unsichtbar."
SIM_SPEED = "Tempo"
SIM_RUNTIME = "Laufzeit: {time}"
SIM_RUNTIME_ASSUMED = " (Eilgang {rapid} mm/min angenommen)"
SIM_RUNTIME_DETAIL = (
    "Vorschubweg {feed} m, Eilweg {rapid} m, {changes} Werkzeugwechsel à {tc} s"
)
SIM_POSITION = "Satz {index} von {total}"
SIM_LINE = "Zeile {line}: {text}"
SIM_CHECKS = "Prüfungen"
SIM_CHECKS_NONE = "Keine Auffälligkeiten gefunden."
SIM_CHECKS_HINT = "Klick auf eine Meldung zeigt die Stelle."
SIM_EMPTY = (
    "Noch kein Programm. Lege im Reiter „NC-Pfade“ Bearbeitungen an "
    "oder öffne eine G-Code-Datei."
)
SIM_UNKNOWN_TOOLS = (
    "Werkzeug(e) {tools} stehen nicht in der Werkzeugliste; simuliert mit Ø6 mm."
)
SIM_READ_WARNINGS = "Beim Lesen: {count} Hinweis(e) – {first}"
SIM_SAFETY = (
    "Die Simulation ersetzt nicht den Probelauf: Programm an der Maschine zuerst "
    "mit erhöhtem Nullpunkt und reduziertem Eilgang fahren."
)

GC_TITLE = "G-Code"
GC_PROGRAM_NAME = "Programmname"
GC_POST = "Postprozessor"
GC_GENERATE = "G-Code erzeugen"
GC_SAVE = "Speichern unter …"
GC_SIMULATE = "In der Simulation prüfen"
GC_SAVE_FILTER = "G-Code (*{ext});;Alle Dateien (*)"
GC_SAVED = "G-Code gespeichert: {path}"
GC_SAVE_FAILED = "Speichern nicht möglich: {error}"
GC_INFO = "{lines} Zeilen · {ops} Bearbeitung(en) · Laufzeit {time}"
GC_NO_OPS = "Keine eingeschaltete, berechnete Bearbeitung – es gibt nichts auszugeben."
GC_HINTS = "Hinweise vor der Ausgabe"
GC_HINTS_NONE = "Keine Hinweise."
GC_OP_WARNING = "{name}: {text}"
GC_MACHINE_MISSING = "Maschine: Werte fehlen ({fields}) – Verfahrweg und Drehzahl ungeprüft."
GC_POST_ERROR = "Postprozessor: {error}"
GC_STALE = "Bearbeitungen haben sich geändert – „G-Code erzeugen“ drücken."

# --- Fräs-Vorlagen ----------------------------------------------------------------------
DOCK_TEMPLATES = "Vorlagen"
TPL_SEARCH = "Suchen, z. B. D06 T07"
TPL_APPLY = "Auf gewählte Konturen anwenden"
TPL_APPLY_TIP = (
    "Erst Konturen in der Zeichnung anklicken, dann Vorlage doppelklicken oder hier klicken"
)
TPL_SAVE = "Als Vorlage speichern …"
TPL_SAVE_TIP = (
    "Die unter „Bearbeitungen“ gewählte Bearbeitung (mit allen Bearbeitungen derselben "
    "Konturen) als Vorlage merken"
)
TPL_DELETE = "Löschen"
TPL_NEW = "Neu …"
TPL_NEW_TIP = "Neue Vorlage (Style) mit eigenen Schritten anlegen"
TPL_EDIT = "Öffnen / Bearbeiten …"
TPL_EDIT_TIP = "Vorlage öffnen: Name, Ordner und Schritte ändern (auch per Doppelklick)"
TPL_COPY = "Kopieren"
TPL_COPY_SUFFIX = " (Kopie)"
TPLD_TITLE = "Vorlage „{name}“"
TPLD_TITLE_NEW = "Neue Vorlage"
TPLD_NAME = "Name:"
TPLD_GROUP = "Ordner:"
TPLD_STEPS = "Schritte (werden in dieser Reihenfolge angelegt):"
TPLD_STEP = "{n}. {kind} – Fräser Ø{dia} – Tiefe {depth} mm – Aufmaß {leave} mm"
TPLD_KIND_NAMES = {"pocket": "Tasche", "profile": "Schlichten"}
TPLD_KIND = "Art:"
TPLD_DIAMETER = "Fräserdurchmesser:"
TPLD_DEPTH = "Frästiefe:"
TPLD_LEAVE = "Aufmaß:"
TPLD_MORE = "Weitere Einstellungen …"
TPLD_MORE_TIP = "Zustellung, Anfahren, Drehzahl usw. im Bearbeitungsfenster einstellen."
TPLD_ADD_STEP = "+ Schritt"
TPLD_ADD_STEP_TIP = "Weiteren Schritt anhängen (z. B. erst Tasche, dann Schlichten)."
TPLD_REMOVE = "Entfernen"
TPLD_OK = "Speichern"
TPLD_OK_TIP = "Als neue Vorlage speichern – die geöffnete bleibt unverändert."
TPLD_OVERWRITE = "Überschreiben"
TPLD_OVERWRITE_TIP = "Die geöffnete Vorlage durch diese Einstellungen ersetzen."
TPLD_HINT = ("Das Werkzeug wird beim Anwenden über den Durchmesser gesucht. "
             "Konturen wählt man erst beim Anwenden: Kontur anklicken, Vorlage anwenden.")
TPLD_INCOMPLETE = "Bitte einen Namen eingeben und mindestens einen Schritt anlegen."
TPL_GROUP_OTHER = "Sonstige"
TPL_GROUP_OWN = "Eigene"
TPL_NEED_GEOMETRY = (
    "Erst Konturen in der Zeichnung anklicken, dann die Vorlage „{name}“ doppelklicken."
)
TPL_APPLIED = "Vorlage „{name}“ angewendet: {count} Bearbeitung(en) angelegt."
TPL_TOOL_MISSING = "Kein Werkzeug mit Ø{dia} mm in der Werkzeugbibliothek. Schritt ausgelassen."
TPL_NOTHING = "Vorlage „{name}“: kein passendes Werkzeug, nichts angelegt."
TPL_SAVE_TITLE = "Als Vorlage speichern"
TPL_SAVE_LABEL = "Name der Vorlage:"
TPL_SAVE_NEED_OP = "Erst links unter „Bearbeitungen“ eine Bearbeitung anklicken."
TPL_SAVED = "Vorlage „{name}“ gespeichert."
TPL_DELETE_ASK = "Vorlage „{name}“ löschen?"

# --- Fenster „Bearbeitung“ (Reiter mit Erklärbild) ----------------------------------------
OPD_TITLE = "{kind}: {name}"
OPD_TAB_GENERAL = "Allgemein"
OPD_TAB_HEIGHTS = "Ebenen und Schnitte"
OPD_TAB_DATA = "Bearbeitungsdaten"
OPD_TAB_TOOL = "Werkzeug"
OPD_OK = "OK"
OPD_CANCEL = "Abbrechen"
OPD_APPLY = "Übernehmen"
OPD_TAKE_TIP = "Die in der Zeichnung gewählten Elemente werden die Konturen dieser Bearbeitung"
OPD_SAFE_Z = "Freifahrebene (sichere Höhe)"
OPD_CLEARANCE = "Sicherheitsebene über Oberfläche"
OPD_TOP = "Oberfläche bei"
OPD_TOP_VALUE = "Z 0 (Oberseite Rohteil)"
OPD_DEPTH = "Zustellung bis (Endtiefe)"
OPD_STEPDOWN = "Zustellung je Durchgang"
OPD_PASSES = "Anzahl Zustellungen Z"
OPD_STEPOVER = "Bahnabstand"
OPD_LEAVE = "Aufmaß"
OPD_ENTRY = "Eintauchen"
OPD_SIDE = "Seite"
OPD_LEAD = "Anfahren"
OPD_TABS = "Haftstellen"
OPD_TOOL_INFO = (
    "T{number} – {name}\n"
    "Durchmesser {dia} mm, {flutes} Schneiden\n"
    "Drehzahl {rpm} 1/min\n"
    "Vorschub {feed} mm/min, Eintauchen {feed_z} mm/min\n"
    "Größte Zustellung {stepdown} mm\n\n"
    "Werte ändern: Reiter „NC-Pfade“ → „Werkzeug definieren“."
)
OPD_NEW_HINT = "Neue {kind} angelegt. Einstellungen prüfen und mit OK berechnen."

# --- Menüband (wie alphaCAM) --------------------------------------------------------------
DOCK_SIDE = "Projektmanager"
PAGE_PROJECT = "Projekt && Rohteil"
PAGE_IMAGE = "Bild vektorisieren"
PAGE_DRAW = "Zeichnen"
PAGE_TOOLS = "Werkzeuge"
PAGE_SIM = "Simulation"
PAGE_GCODE = "G-Code ausgeben"
RIBBON_FILE = "Datei"
RIBBON_PROJECT = "Projekt"
RIBBON_EDIT = "Bearbeiten"
RIBBON_VIEW = "Ansicht"
RIBBON_GEOMETRY = "Geometrie"
RIBBON_NC = "NC-Pfade"
PAGE_BACKSTAGE = "Datei"
RGROUP_FILE = "Datei"
RGROUP_DXF = "DXF"
RGROUP_HELP = "Hilfe"
RGROUP_IMAGE = "Bild vektorisieren"
RIBBON_IMAGE_TIP = "Foto oder Scan laden (PNG, JPG, BMP)"
RIBBON_IMAGE_APPLY = "Übernehmen"
RIBBON_IMAGE_APPLY_TIP = "Erkannte Konturen in die Zeichnung übernehmen"
RGROUP_TOOLS = "Werkzeuge"
RGROUP_OPS = "Bearbeitungen anlegen"
RGROUP_COMPUTE = "Fräsbahnen"
RGROUP_VIEW = "Ansicht"
RGROUP_DISPLAY = "Darstellung"
RGROUP_SIM = "Simulation"
RGROUP_GCODE = "Ausgabe"
NC_TEMPLATES = "Vorlagen"
NC_TEMPLATES_TIP = "Fräs-Vorlagen links zeigen (Kontur anklicken, Vorlage doppelklicken)"
NC_OPS_LIST = "Bearbeitungen"
NC_OPS_LIST_TIP = "Liste der Bearbeitungen links zeigen"
NC_VIEW3D = "3D-Ansicht"
NC_VIEW3D_TIP = "Rohteil mit allen Taschen in 3D ansehen (rechnet die Simulation)"
NC_BACKGROUND = "Hintergrund"
NC_BACKGROUND_TIP = "Hintergrundfarbe der Zeichnung wählen"
NC_SIM_RUN = "Neu simulieren"
NC_GCODE_MAKE = "G-Code erzeugen"
OPD_PIC_SAFE_Z = "Freifahrebene"
OPD_PIC_CLEARANCE = "Sicherheitsebene"
OPD_PIC_TOP = "Oberfläche Z 0"
OPD_PIC_STEPDOWN = "Zustellung"
OPD_PIC_DEPTH = "Endtiefe"
SIM_VIEW_TOP = "Draufsicht"
SIM_VIEW_SOLID = "3D-Simulation"
SIM_VIEWS = (("Iso", -60.0, 35.0), ("Oben", -90.0, 89.0), ("Vorne", -90.0, 8.0),
             ("Rechts", 0.0, 8.0))
"""Ansichtsknöpfe der 3D-Simulation: Text, Drehwinkel, Höhenwinkel."""
SIM_VIEW_3D = "3D-Ansicht"

# --- 0.9.3: Menüband nach Eriks Liste -------------------------------------------------------
RGROUP_NC = "NC"
RGROUP_IMAGE2 = "Bild"
RGROUP_MACHINE = "Maschine"
RGROUP_SETTINGS = "Einstellungen"
RGROUP_EDIT = "Bearbeiten"
RGROUP_MOVE = "Verschieben/Kopieren"
RGROUP_BREAK = "Bruch/Verbinden"
RGROUP_AREA = "Geometrie-Erzeugung"
RGROUP_CURRENT_VIEW = "Aktuelle Ansicht"
RGROUP_SCREEN = "Bildschirm"
RGROUP_DISPLAY_OPTIONS = "Anzeige-Optionen"
RGROUP_PROJECT_MANAGER = "Projektmanager"
RGROUP_SNAPS = "Fangfunktionen"
RGROUP_SELECT = "Auswahl"
RGROUP_LINES = "Linien"
RGROUP_ARCS = "Bögen"
RGROUP_CIRCLES = "Kreise"
RGROUP_RECTS = "Rechteck"
RGROUP_SPECIAL = "Spezielle 2D-Geometrien"
RGROUP_TOOL = "Werkzeug"
RGROUP_MACHINING = "Bearbeitungen"
RGROUP_OUTPUT = "Ausgabe"
ACT_INSERT_PROJECT = "Einfügen"
ACT_INSERT_PROJECT_TIP = "Zeichnung einer anderen Projektdatei in das offene Projekt einfügen"
ACT_SHOW_NC = "NC-Code anzeigen"
ACT_SHOW_NC_TIP = "G-Code aus den Bearbeitungen erzeugen und anzeigen"
ACT_LOAD_NC = "NC-Code laden"
ACT_LOAD_NC_TIP = "G-Code-Datei öffnen und in der Simulation prüfen"
ACT_SAVE_NC = "G-Code speichern"
ACT_SAVE_NC_TIP = "G-Code erzeugen und als Datei speichern"
ACT_IMAGE_INSERT = "Bild einfügen"
ACT_IMAGE_INSERT_TIP = "Foto oder Scan laden (PNG, JPG, BMP, TIFF)"
ACT_VECTORIZE = "Vektorisieren"
ACT_VECTORIZE_TIP = "Bild in Konturen umwandeln (Farbe anklicken, rote Vorschau)"
ACT_VECTORIZE_APPLY = "Konturen übernehmen"
ACT_MACHINE = "Maschine && Rohteil"
ACT_MACHINE_TIP = "Maschine wählen, Rohteil (Werkstück) festlegen"
ACT_KEYS = "Tastenbelegung"
ACT_ZOOM_IN = "Zoom rein"
ACT_ZOOM_OUT = "Zoom raus"
ACT_GRADIENT = "Farbverlauf"
ACT_GRADIENT_TIP = "Hintergrund der Zeichnung mit Farbverlauf"
ACT_TEXT_UNDER = "Beschriftung"
ACT_TEXT_UNDER_TIP = "Namen unter den großen Symbolen zeigen"
ACT_PROJECT_MANAGER = "Projektmanager"
ACT_PROJECT_MANAGER_TIP = "Linke Leiste (Ebenen, Vorlagen, Bearbeitungen, Simulation) ein/aus"
ACT_TOOL_DEFINE = "Werkzeug definieren"
ACT_STYLES = "Vorlagen"
ACT_PROFILE = "Schruppen/Schlichten"
ACT_PROFILE_TIP = "Kontur schruppen oder schlichten (innen, außen, auf der Linie)"
ACT_POCKET = "Taschen- und Inselfräsen"
ACT_POCKET_TIP = "Tasche mit Inseln aus den ausgewählten geschlossenen Konturen"
ACT_EDIT_OP = "Bearbeitung ändern"
ACT_EDIT_OP_TIP = "Einstellungen der in der Liste gewählten Bearbeitung öffnen"
ACT_EDIT_OP_NONE = "Erst links unter „Bearbeitungen“ eine Bearbeitung wählen."
ACT_SIMULATION = "Simulation"
ACT_SIMULATION_TIP = "Simulation links im Projektmanager öffnen"
VAR_LINES = "Linien"
VAR_CIRCLES = "Kreise"
VAR_ARCS = "Bögen"
VAR_RECTS = "Rechtecke"
DOCK_SIM = "Simulation"
DOCK_MACHINE_TREE = "Maschinenkonfiguration"
MT_STATIC = "Statisch"
MT_TOOL_SIDE = "Werkzeugseite"
MT_WORK_SIDE = "Werkstückseite"
MT_CLAMPS = "Spannmittel"
MT_MACHINE = "Maschine: {name}"
MT_STOCK = "Rohteil {x} × {y} × {z} mm"
MT_TOOLS = "Werkzeuge: {count}"
MT_NONE = "noch keine"
MT_HINT = "Doppelklick öffnet Maschine & Rohteil"
STATUS_SNAP = "RASTER"
STATUS_ORTHO = "ORTHO"
STATUS_AUTO = "AUTO"
MSG_INSERTED = "{count} Elemente aus {name} eingefügt."
TITLE_INSERT_PROJECT = "Projekt einfügen"

# --- Datei-Seite (Backstage) -------------------------------------------------------------
BS_NEW = "Neu"
BS_OPEN = "Öffnen"
BS_SAVE = "Speichern"
BS_SAVE_AS = "Speichern unter"
BS_PRINT = "Drucken"
BS_PREVIEW = "Druckvorschau"
BS_INFO = "Info"
BS_RECENT = "Zuletzt verwendet"
BS_HELP = "Hilfe"
BS_OPTIONS = "Optionen"
BS_QUIT = "Beenden"
BS_RECENT_TITLE = "Zuletzt verwendete Dateien"
BS_RECENT_EMPTY = "Noch keine Dateien. Mit „Öffnen“ eine Projektdatei laden."
BS_PIN_TIP = "Anheften: bleibt oben in der Liste"
BS_MISSING = "(nicht gefunden)"
BS_HOVER_HINT = "Maus über eine Datei: Vorschau. Klick: öffnen."
BS_FILE_INFO = (
    "<b>{name}</b><br>Ordner: {folder}<br>Größe: {size} KB<br>"
    "Schreibgeschützt: {ro}<br>Geändert: {mtime}<br>Erstellt: {ctime}<br>"
    "Elemente: {entities}, Bearbeitungen: {ops}"
)
BS_PROJECT_INFO = (
    "<b>{name}</b><br>Ordner: {folder}<br>Elemente: {entities}<br>Ebenen: {layers}<br>"
    "Bearbeitungen: {ops}<br>Rohteil: {stock}<br>Maschine: {machine}"
)
BS_PROJECT_UNSAVED = "Noch nicht gespeichert"
BS_YES = "ja"
BS_NO = "nein"
BS_HELP_TEXT = (
    "<b>OpenMill {version}</b><br><br>"
    "Zeichnen: Reiter <b>Geometrie</b>. Ändern: Reiter <b>Bearbeiten</b>. "
    "Fräsen: Reiter <b>NC-Pfade</b> (Kontur anklicken, dann Vorlage oder Bearbeitung). "
    "Simulation: links im Projektmanager unten <b>Simulation</b>.<br><br>"
    "Mausrad zoomt am Mauszeiger, mittlere Maustaste verschiebt, Esc bricht ab, "
    "rechte Maustaste nimmt den letzten Punkt zurück."
)
BS_EXAMPLE = "Beispielprojekt öffnen"
BS_BACK = "Zurück zur Zeichnung"

# --- Bild vektorisieren: Farbe, Licht, Rauschen (wie in Aspire) ---------------------------
VEC_MODE = "Material erkennen nach"
VEC_MODE_NAMES = {"brightness": "Helligkeit (Schwellwert)", "color": "Farbe (ins Bild klicken)"}
VEC_EVEN_LIGHT = "Ungleichmäßiges Licht ausgleichen"
VEC_EVEN_LIGHT_TIP = "Hilft, wenn das Foto zum Rand hin dunkler wird (z. B. Leuchttisch)"
VEC_PICK = "Farbe im Bild anklicken …"
VEC_PICK_TIP = (
    "Danach ins Bild auf das Werkzeug klicken. Jeder Klick fügt eine Farbe hinzu, "
    "Esc beendet."
)
VEC_TOOL_PICK = "Farbe anklicken"
P_PICK_COLOR = "Auf das Werkzeug im Bild klicken (mehrmals für mehrere Farben, Esc: fertig)"
VEC_PICK_OUTSIDE = "Der Punkt liegt außerhalb des Bildes."
VEC_PICK_FIRST = "Noch keine Farbe gewählt: „Farbe im Bild anklicken“ und aufs Werkzeug klicken."
VEC_COLOR_ITEM = "RGB {r}, {g}, {b}"
VEC_COLOR_REMOVE = "Farbe entfernen"
VEC_COLOR_CLEAR = "Alle entfernen"
VEC_COLOR_TOL = "Farbtoleranz"
VEC_COLOR_TOL_TIP = "Weiter rechts: auch ähnlichere Farben gehören dazu"
VEC_NOISE = "Rauschfilter"
VEC_NOISE_TIP = "Krümel und kleine Löcher bis zu dieser Größe (in Bildpunkten) entfernen"
VEC_DROP_BORDER = "Flächen am Bildrand weglassen"
VEC_DROP_BORDER_TIP = "Tischkante, Schatten und alles, was den Bildrand berührt, fällt weg"
VEC_PREVIEW = "Vorschau"
VEC_PREVIEW_NAMES = {"tint": "Material rot einfärben", "photo": "Foto", "mask": "Schwarz-Weiß"}

ERR_BOOLEAN_TWO = "Bitte mindestens zwei geschlossene Konturen wählen (dann rechte Maustaste)."
PROP_DEPTH = "Tiefe"
PROP_DEPTH_TIP = ("Z-Ausdehnung der Geometrie nach unten (mm), z. B. Taschentiefe.\n"
                  "Wird in der 3D-Ansicht (Reiter Ansicht → 3D) gezeigt. 0 = keine.")
ACT_3D = "3D"
ACT_3D_TIP = ("Zeichnung räumlich als Drahtmodell zeigen, mit den festgelegten Tiefen.\n"
              "Ziehen dreht, Mausrad zoomt, Doppelklick stellt zurück. Nochmal klicken: 2D.")
ACT_DEPTH = "Tiefe"
ACT_DEPTH_TIP = ("Tiefe (Z-Ausdehnung) für die gewählten Geometrien festlegen,\n"
                 "z. B. Taschentiefe. Zu sehen unter Ansicht → 3D.")
ACT_DEPTH_NONE = "Erst Geometrien anklicken, dann „Tiefe“ wählen."
RGROUP_DEPTH = "Z-Ausdehnung"
DEPTH_TITLE = "Tiefe festlegen"
DEPTH_LABEL = "Tiefe für {count} Geometrie(n) nach unten:"
MSG_CLOSED = "Kontur geschlossen: die Linien sind jetzt ein Element."
VAR_COPY = "Kopieren"
VAR_MIRROR = "Spiegeln"
SCALE_LOCK = "X/Y verriegeln"
SCALE_LOCK_TIP = ("Skalieren: an = ein Faktor für X und Y.\n"
                  "Aus = erst Faktor für X, dann für Y abfragen.")
P_SCALE_BASE = "Basispunkt angeben"
P_SCALE_FACTOR_X = "Faktor für X eingeben (z. B. 2 oder 0,5)"
P_SCALE_FACTOR_Y = "Faktor für Y eingeben (z. B. 2 oder 0,5)"
TSD_TITLE = "Frässeite festlegen"
OP_UPDATE_TIP = "Fräsbahn der gewählten Bearbeitung neu berechnen"
STOCK_COLOR = "Farbe"
STOCK_COLOR_TIP = "Farbe des Werkstücks in Zeichnung und 3D-Ansicht"
OPD_SIDE_FROM_GEOMETRY = ("Seite und Fräsrichtung kommen von der Geometrie "
                          "(NC-Pfade → Frässeite).")
TSD_INFO = ("Einstellen, dann Geometrien in der Zeichnung anklicken: jede bekommt die "
            "Einstellung ihres Bereichs. Rechtsklick oder Esc beendet.")
TSD_SIDE = "Seite:"
TSD_DIRECTION = "Richtung:"
TSD_OPEN = "Offene Geometrien"
TSD_CLOSED = "Geschlossene Konturen"
TSD_SIDE_NAMES = {"left": "links", "on": "Mitte", "right": "rechts",
                  "outside": "außen", "inside": "innen"}
TSD_SENSE_NAMES = {"cw": "im Uhrzeigersinn", "ccw": "gegen den Uhrzeigersinn"}
TSD_TOGGLE = "Wechsel"
TSD_TOGGLE_TIP = ("Angehakt: ein Klick dreht nur die Fräsrichtung der Geometrie um,\n"
                  "die Seite bleibt.")
TSD_APPLY_SELECTION = "Auf Auswahl anwenden"
TSD_CLOSE = "Schließen"
P_TOOL_SIDE = "Geometrie anklicken"
ACT_TOOL_SIDE = "Frässeite"
ACT_TOOL_SIDE_TIP = ("Seite und Richtung festlegen: Fenster öffnen, dann Geometrien anklicken.\n"
                     "Offen: links/Mitte/rechts, geschlossen: außen/innen,\n"
                     "jeweils im oder gegen den Uhrzeigersinn.\n"
                     "Neue Konturbearbeitungen und Vorlagen übernehmen das.")
MSG_TOOL_SIDE_SET = "Frässeite für {count} Geometrie(n) festgelegt."
