"""Symbole für die Werkzeugleisten.

Die Fang- und Zeichensymbole stammen aus LibreCAD (CC0, siehe
``data/icons/librecad/QUELLE.md``); was LibreCAD nicht hat (boolesche
Operationen, Fräsen, Simulation …), ist im gleichen Stil selbst gezeichnet
(``data/icons/openmill``). Die SVG-Dateien werden mit QtSvg in Bilder
gerechnet, damit sie auch im gepackten Programm sicher erscheinen.
"""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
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
    "simulation": "openmill/simulation",
    "gcode": "openmill/gcode",
    # Menüband, Seitenleiste, Ansicht
    "layers": "openmill/layers",
    "templates": "openmill/templates",
    "operations": "openmill/operations",
    "background": "openmill/background",
    "view3d": "openmill/view3d",
    "image_load": "openmill/image_load",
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


def icon(key: str) -> QIcon:
    """Symbol zum Schlüssel (leer, wenn unbekannt)."""
    if key in _cache:
        return _cache[key]
    rel = ICONS.get(key)
    result = QIcon()
    if rel is not None:
        renderer = QSvgRenderer(str(ICON_DIR / f"{rel}.svg"))
        if renderer.isValid():
            for size in (16, 20, 24, 32, 48, 64):
                pm = QPixmap(size, size)
                pm.fill(Qt.GlobalColor.transparent)
                painter = QPainter(pm)
                painter.setRenderHint(QPainter.RenderHint.Antialiasing)
                renderer.render(painter, QRectF(0, 0, size, size))
                painter.end()
                result.addPixmap(pm)
    _cache[key] = result
    return result


def short_label(key: str, title: str) -> str:
    """Kurze Beschriftung für die Leiste."""
    return SHORT.get(key, title)
