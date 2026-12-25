"""Symbole für die Werkzeugleisten.

Die Fang- und Zeichensymbole stammen aus LibreCAD (CC0, siehe
``data/icons/librecad/QUELLE.md``); was LibreCAD nicht hat (boolesche
Operationen, Fräsen, Simulation …), ist im gleichen Stil selbst gezeichnet
(``data/icons/openmill``). Die SVG-Dateien werden mit QtSvg in Bilder
gerechnet, damit sie auch im gepackten Programm sicher erscheinen.

Helles und dunkles Windows-Design: Die Symbole sind mit schwarzen Linien
gezeichnet. Ist die Oberfläche dunkel, werden alle grauen und schwarzen
Bildpunkte beim Malen hell umgerechnet (Farben bleiben). Das passiert in
:class:`ThemedSvgEngine` bei jedem Zeichnen, also auch sofort, wenn Windows
während des Betriebs umschaltet.
"""

from __future__ import annotations

import numpy as np
from PySide6.QtCore import QRect, QRectF, QSize, Qt
from PySide6.QtGui import QGuiApplication, QIcon, QIconEngine, QImage, QPainter, QPalette, QPixmap
from PySide6.QtSvg import QSvgRenderer

from openmill.cam.datafiles import default_data_dir

ICON_DIR = default_data_dir() / "icons"

ICONS: dict[str, str] = {
    # Fangfunktionen (Schlüssel wie in snap_bar.ORDER)
    "snap_auto": "librecad/snap_visual",
    "snap_ortho": "librecad/restr_ortho",
    "snap_grid": "librecad/snap_grid",
    "snap_end": "librecad/snap_endpoints",
    "snap_middle": "librecad/snap_middle",
    "snap_center": "librecad/snap_center",
    "snap_intersection": "librecad/snap_intersection",
    "snap_tangent": "librecad/line_tangent_pc",
    "snap_perpendicular": "librecad/line_perpendicular",
    "snap_parallel": "librecad/line_parallel",
    "snap_on_entity": "librecad/snap_entity",
    "snap_distance": "librecad/snap_distance",
    # Zeichnen (Schlüssel wie ToolSpec.key)
    "select": "librecad/select",
    "line_2p": "librecad/line_2p",
    "polyline": "librecad/polylines_polyline",
    "line_len_angle": "librecad/line_angle",
    "line_parallel": "librecad/line_parallel",
    "circle_cp": "librecad/circle_center_point",
    "circle_cr": "librecad/circle_center_radius",
    "circle_2p": "librecad/circle_2_points",
    "circle_3p": "librecad/circle_3_points",
    "circle_2pr": "librecad/circle_2_points_radius",
    "circle_conc": "librecad/circle_concentric",
    "arc_cpa": "librecad/arc_center_point_angle",
    "arc_3p": "librecad/arc_3_points",
    "arc_tan": "librecad/arc_continuation",
    "rect_2p": "librecad/rectangle_2_points",
    "rect_center": "openmill/rect_center",
    "rect_radius": "openmill/rect_radius",
    "slot": "openmill/slot",
    "polygon": "librecad/line_polygon_cen_cor",
    # Ändern, Trimmen, Kontur
    "move": "librecad/move_copy",
    "copy": "librecad/copy",
    "rotate": "librecad/rotate",
    "mirror": "librecad/mirror",
    "mirror_copy": "openmill/mirror_copy",
    "scale": "librecad/scale",
    "array": "openmill/array",
    "join": "librecad/line_join",
    "reverse": "librecad/revert_direction",
    "trim": "librecad/trim",
    "trim_both": "librecad/trim2",
    "extend": "openmill/extend",
    "split": "librecad/divide",
    "fillet": "librecad/fillet",
    "chamfer": "librecad/bevel",
    "offset": "librecad/offset",
    "union": "openmill/union",
    "difference": "openmill/difference",
    "intersection": "openmill/intersection",
    "xor": "openmill/xor",
    "keep_originals": "openmill/keep_originals",
    "corner_radius": "openmill/corner_radius",
    # Datei und Ansicht
    "new": "librecad/new",
    "open": "librecad/open",
    "save": "librecad/save",
    "undo": "librecad/undo",
    "redo": "librecad/redo",
    "zoom_all": "librecad/zoom_auto",
    # Arbeitsschritte / NC
    "project": "openmill/project",
    "vectorize": "openmill/vectorize",
    "tools": "openmill/tools",
    "pocket": "openmill/pocket",
    "profile": "openmill/profile",
    "compute_all": "openmill/compute_all",
    "op_up": "openmill/op_up",
    "op_down": "openmill/op_down",
    "op_auto_order": "openmill/op_auto_order",
    "op_update": "openmill/op_update",
    "simulation": "openmill/simulation",
    "gcode": "openmill/gcode",
    # Menüband, Seitenleiste, Ansicht
    "layers": "openmill/layers",
    "templates": "openmill/templates",
    "operations": "openmill/operations",
    "background": "openmill/background",
    "view3d": "openmill/view3d",
    "drawing3d": "openmill/drawing3d",
    "tool_side": "openmill/tool_side",
    "image_load": "openmill/image_load",
    # 0.9.3: Menüband nach Eriks Liste, Datei-Seite, Simulation
    "delete": "openmill/delete",
    "zoom_in": "openmill/zoom_in",
    "zoom_out": "openmill/zoom_out",
    "gcode_load": "openmill/gcode_load",
    "gcode_save": "openmill/gcode_save",
    "insert_project": "openmill/insert_project",
    "machine": "openmill/machine",
    "keyboard": "openmill/keyboard",
    "gradient": "openmill/gradient",
    "sidebar": "openmill/sidebar",
    "edit_op": "openmill/edit_op",
    "print": "openmill/print",
    "print_preview": "openmill/print_preview",
    "info": "openmill/info",
    "help": "openmill/help",
    "exit": "openmill/exit",
    "recent": "openmill/recent",
    "pin": "openmill/pin",
    "rel_zero": "openmill/rel_zero",
    "rel_lock": "openmill/rel_lock",
    "settings": "openmill/settings",
    "sim_play": "openmill/sim_play",
    "sim_pause": "openmill/sim_pause",
    "sim_step": "openmill/sim_step",
    "sim_rewind": "openmill/sim_rewind",
    "sim_end": "openmill/sim_end",
}

# Kurze Beschriftung unter dem Symbol (der volle Name steht im Tooltip).
SHORT: dict[str, str] = {
    "line_2p": "Linie",
    "polyline": "Konturzug",
    "line_len_angle": "Länge/Winkel",
    "line_parallel": "Parallele",
    "circle_cp": "Kreis",
    "circle_cr": "Kreis R",
    "circle_2p": "Kreis 2P",
    "circle_3p": "Kreis 3P",
    "circle_2pr": "Kreis 2P+R",
    "circle_conc": "Konzentr.",
    "arc_cpa": "Bogen",
    "arc_3p": "Bogen 3P",
    "arc_tan": "Bogen tang.",
    "rect_2p": "Rechteck",
    "rect_center": "Rechteck M",
    "rect_radius": "Rechteck R",
    "slot": "Langloch",
    "polygon": "Vieleck",
    "mirror_copy": "Spiegelkopie",
    "reverse": "Umkehren",
    "trim_both": "Beide trim.",
    "extend": "Verlängern",
    "split": "Brechen",
    "intersection": "Schnitt",
}

_cache: dict[str, QIcon] = {}
_engines: list[QIconEngine] = []
"""Python-Objekte der Engines am Leben halten (QIcon kennt nur den C++-Teil)."""


def is_dark() -> bool:
    """Ist die Oberfläche gerade dunkel (Windows/Linux im dunklen Design)?"""
    app = QGuiApplication.instance()
    if not isinstance(app, QGuiApplication):
        return False
    return QGuiApplication.palette().color(QPalette.ColorRole.Window).lightness() < 128


def for_dark(img: QImage) -> QImage:
    """Graue/schwarze Bildpunkte hell umrechnen, farbige leicht aufhellen."""
    img = img.convertToFormat(QImage.Format.Format_ARGB32)
    w, h = img.width(), img.height()
    ptr = img.bits()
    a = np.frombuffer(ptr, dtype=np.uint8).reshape(h, img.bytesPerLine())[:, : w * 4]
    px = a.reshape(h, w, 4).astype(np.float32)  # B, G, R, A
    rgb = px[..., :3]
    hi = rgb.max(axis=2)
    lo = rgb.min(axis=2)
    sat = np.where(hi > 0, (hi - lo) / np.maximum(hi, 1), 0)
    grey = sat < 0.25
    inv = 235.0 - rgb * 0.75
    lifted = rgb + (255.0 - rgb) * 0.15
    out = np.where(grey[..., None], inv, lifted)
    res = px.copy()
    res[..., :3] = np.clip(out, 0, 255)
    data = np.ascontiguousarray(res.astype(np.uint8))
    out_img = QImage(data.data, w, h, 4 * w, QImage.Format.Format_ARGB32)
    return out_img.copy()  # eigene Daten (numpy-Puffer wird freigegeben)


class ThemedSvgEngine(QIconEngine):
    """Malt eine SVG-Datei passend zum hellen oder dunklen Design."""

    def __init__(self, path: str) -> None:
        super().__init__()
        self.path = path
        self.renderer = QSvgRenderer(path)
        self._pix: dict[tuple[int, int, bool, int], QPixmap] = {}

    def valid(self) -> bool:
        return self.renderer.isValid()

    def _render(self, w: int, h: int, mode: QIcon.Mode) -> QPixmap:
        dark = is_dark()
        key = (w, h, dark, int(mode.value))
        cached = self._pix.get(key)
        if cached is not None:
            return cached
        img = QImage(max(w, 1), max(h, 1), QImage.Format.Format_ARGB32_Premultiplied)
        img.fill(Qt.GlobalColor.transparent)
        painter = QPainter(img)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.renderer.render(painter, QRectF(0, 0, w, h))
        painter.end()
        if dark:
            img = for_dark(img)
        if mode == QIcon.Mode.Disabled:
            grey = img.convertToFormat(QImage.Format.Format_ARGB32)
            faded = QImage(grey.size(), QImage.Format.Format_ARGB32_Premultiplied)
            faded.fill(Qt.GlobalColor.transparent)
            p = QPainter(faded)
            p.setOpacity(0.35)
            p.drawImage(0, 0, grey)
            p.end()
            img = faded
        pm = QPixmap.fromImage(img)
        self._pix[key] = pm
        return pm

    def pixmap(self, size: QSize, mode: QIcon.Mode, state: QIcon.State) -> QPixmap:
        return self._render(size.width(), size.height(), mode)

    def scaledPixmap(self, size: QSize, mode: QIcon.Mode, state: QIcon.State,
                     scale: float) -> QPixmap:
        pm = self._render(round(size.width() * scale), round(size.height() * scale), mode)
        pm = QPixmap(pm)
        pm.setDevicePixelRatio(scale)
        return pm

    def paint(self, painter: QPainter, rect: QRect, mode: QIcon.Mode,
              state: QIcon.State) -> None:
        scale = painter.device().devicePixelRatioF() if painter.device() else 1.0
        pm = self._render(round(rect.width() * scale), round(rect.height() * scale), mode)
        painter.drawPixmap(rect, pm)

    def actualSize(self, size: QSize, mode: QIcon.Mode, state: QIcon.State) -> QSize:
        return size

    def isNull(self) -> bool:
        return not self.renderer.isValid()

    def clone(self) -> QIconEngine:
        engine = ThemedSvgEngine(self.path)
        _engines.append(engine)
        return engine


def icon(key: str) -> QIcon:
    """Symbol zum Schlüssel (leer, wenn unbekannt); passt sich hell/dunkel an."""
    if key in _cache:
        return _cache[key]
    rel = ICONS.get(key)
    result = QIcon()
    if rel is not None:
        engine = ThemedSvgEngine(str(ICON_DIR / f"{rel}.svg"))
        if engine.valid():
            _engines.append(engine)
            result = QIcon(engine)
    _cache[key] = result
    return result


def short_label(key: str, title: str) -> str:
    """Kurze Beschriftung für die Leiste."""
    return SHORT.get(key, title)
