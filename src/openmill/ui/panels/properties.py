"""Eigenschaften-Panel: zeigt die Daten des ausgewählten Elements (nur lesen).

Ändern geht vorerst über die Griffe auf der Zeichenfläche; Eingabefelder zum
Ändern folgen mit M4 (Bearbeiten).
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from openmill.core.document import Document
from openmill.core.entities import Arc, Circle, Entity, Line, Polyline, bbox, length
from openmill.core.vec import Vec2
from openmill.ui import texts


def _n(value: float) -> str:
    return f"{value:.3f}".replace(".", ",")


def _p(v: Vec2) -> str:
    return f"{_n(v.x)} | {_n(v.y)}"


def describe(e: Entity, layer_name: str) -> list[tuple[str, str]]:
    """Zeilen (Bezeichnung, Wert) für ein Element."""
    rows = [(texts.PROP_LAYER, layer_name)]
    match e:
        case Line():
            rows += [(texts.PROP_START, _p(e.p1)), (texts.PROP_END, _p(e.p2))]
            rows.append((texts.PROP_ANGLES, _n((e.p2 - e.p1).angle_deg()) + "°"))
        case Circle():
            rows += [(texts.PROP_CENTER, _p(e.center)), (texts.PROP_RADIUS, _n(e.radius))]
        case Arc():
            rows += [
                (texts.PROP_CENTER, _p(e.center)),
                (texts.PROP_RADIUS, _n(e.radius)),
                (texts.PROP_ANGLES, f"{_n(e.start_angle)}° → {_n(e.end_angle)}°"),
                (texts.PROP_DIRECTION, texts.PROP_CCW if e.ccw else texts.PROP_CW),
            ]
        case Polyline():
            lo, hi = bbox(e)
            rows += [
                (texts.PROP_POINTS, f"{len(e.vertices)}, "
                 f"{texts.PROP_CLOSED if e.closed else texts.PROP_OPEN}"),
                (texts.PROP_SIZE, f"{_n(hi.x - lo.x)} × {_n(hi.y - lo.y)}"),
            ]
    rows.append((texts.PROP_LENGTH, _n(length(e))))
    return rows


class PropertiesPanel(QWidget):
    """Zeigt Typ und Maße der Auswahl."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.label = QLabel(texts.PROP_NONE)
        self.label.setObjectName("properties_label")
        self.label.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.label.setWordWrap(True)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.addWidget(self.label)
        layout.addStretch(1)

    def show_selection(self, doc: Document, ids: set[str]) -> None:
        """Auswahl anzeigen."""
        chosen = [e for e in doc.entities if e.id in ids]
        if not chosen:
            self.label.setText(texts.PROP_NONE)
            return
        if len(chosen) > 1:
            self.label.setText(texts.PROP_MANY.format(count=len(chosen)))
            return
        e = chosen[0]
        name = texts.PROP_TYPE.get(type(e).__name__, type(e).__name__)
        if isinstance(e, Polyline) and e.closed:
            name = texts.PROP_CLOSED_CONTOUR  # ein Objekt, auch mit vielen Punkten
        layer = doc.layer(e.layer).name
        rows = "".join(
            f"<tr><td style='color:#6b7280;padding-right:8px'>{k}</td><td>{v}</td></tr>"
            for k, v in describe(e, layer)
        )
        self.label.setText(f"<b>{name}</b><table>{rows}</table>")
