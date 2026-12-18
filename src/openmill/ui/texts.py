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
STATUS_CURSOR_REL = "Abstand {dist}  Winkel {angle}°"
STATUS_CURSOR_REL_NONE = "Abstand –  Winkel –"

# Menüs (ab M2)
MENU_EDIT = "&Bearbeiten"
MENU_VIEW = "&Ansicht"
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
P_SLOT_C1 = "Mittelpunkt der ersten Rundung angeben"
P_SLOT_C2 = "Mittelpunkt der zweiten Rundung angeben"
P_SLOT_WIDTH = "Breite des Langlochs eingeben oder Punkt am Rand klicken"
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
PROP_NONE = "Nichts ausgewählt."
PROP_MANY = "{count} Elemente ausgewählt."
PROP_TYPE = {"Line": "Linie", "Arc": "Bogen", "Circle": "Kreis", "Polyline": "Polylinie"}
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
    "end": "Anfang und Ende jedes Teilstücks",
    "middle": "Mitte; mit „Teilung“ auch Drittel-, Viertelpunkte …",
    "center": "Mittelpunkt von Kreisen und Bögen (Zeiger auf die Rundung)",
    "intersection": "Schnittpunkt zweier Elemente",
    "tangent": "Berührpunkt vom letzten Punkt an einen Kreis oder Bogen",
    "perpendicular": "Lotfußpunkt vom letzten Punkt auf ein Element",
    "parallel": "Richtung parallel zu einer Linie der Zeichnung",
    "on_entity": "Beliebiger Punkt auf einem Element",
    "distance": "Punkt im eingestellten Abstand vom Ende eines Elements",
}
SNAP_DIVISIONS = "Teilung"
SNAP_DISTANCE = "Abstand"
REL_ZERO_SET = "Nullpunkt setzen"
REL_ZERO_SET_TIP = "Nächster Klick setzt den relativen Nullpunkt (Bezug für @-Eingaben)"
REL_ZERO_LOCK = "Nullpunkt sperren"
REL_ZERO_LOCK_TIP = (
    "Gesperrt: @-Eingaben beziehen sich immer auf den relativen Nullpunkt. "
    "Offen: auf den letzten Punkt."
)
MSG_REL_ZERO = "Relativer Nullpunkt: {x} | {y}"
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
GROUP_MODIFY = "Ändern"
GROUP_TRIM = "Trimmen"
GROUP_CONTOUR = "Kontur"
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
P_ROTATE_ANGLE = "Drehwinkel eingeben (+ gegen den Uhrzeigersinn) oder Richtung klicken"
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
VEC_MASK = "Schwarz-Weiß-Bild zeigen"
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
