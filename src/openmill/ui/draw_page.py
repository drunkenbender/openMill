"""Reiter „3 Zeichnen“: Werkzeugleiste, Zeichenfläche und Eingabezeile (M2).

Befehle: je Befehl eine Aktion mit Symbol, gruppiert (Linie, Kreis, Bogen,
Rechteck, Formen, Ändern, Trimmen, Kontur). Das Hauptfenster verteilt sie auf
die Reiter des Menübands, die Fangleiste kommt nach unten.

Eingabezeile: Aufforderung des Befehls, Felder X und Y sowie ein freies Feld
für Punkte (``30,40``, ``@10,0``, ``@50<90``) und Zahlen (Radius, Länge …).
Jeder Punkt lässt sich so auch ohne Maus eingeben.
"""

from __future__ import annotations

from PySide6.QtCore import QSettings, Qt, Signal
from PySide6.QtGui import QAction, QActionGroup, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QCheckBox,
    QDoubleSpinBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from openmill.core.document import Document
from openmill.core.vec import Vec2
from openmill.ui import texts
from openmill.ui.canvas import Canvas
from openmill.ui.icons import icon, short_label
from openmill.ui.ruler import Ruler, RulerCorner
from openmill.ui.snap_bar import SnapBar
from openmill.ui.tools.base import GatherTool, Tool, ToolContext, ToolSpec
from openmill.ui.tools.catalog import GROUPS, TOOLS, tool_by_key
from openmill.ui.tools.edit_catalog import InstantTool
from openmill.ui.wire_view import WireView3D

PROMPT_WIDTH = 150
"""Feste Breite der Befehlsanzeige links unten (Pixel)."""


class DrawPage(QWidget):
    """Zeichnen-Arbeitsplatz."""

    message = Signal(str)
    """Meldung für die Statuszeile."""
    activated = Signal()
    """Ein Zeichenbefehl wurde gewählt (Hauptfenster wechselt zu „3 Zeichnen“)."""

    def __init__(
        self, doc: Document, settings: QSettings, parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self.layer_id = doc.layers[0].id
        self.canvas = Canvas(doc)
        self.snap_bar = SnapBar(settings)
        self.canvas.snap_source = self.snap_bar
        self.current_spec: ToolSpec | None = None
        self.tool_actions: dict[str, QAction] = {}

        self.action_groups = self._build_actions()
        input_bar = self._build_input_bar()

        # Lineale oben (X) und links (Y) mit Marker für die Mausposition (Erik 25.12.)
        self.ruler_x = Ruler(self.canvas, horizontal=True)
        self.ruler_y = Ruler(self.canvas, horizontal=False)
        self.canvas.painted.connect(self.ruler_x.update)
        self.canvas.painted.connect(self.ruler_y.update)
        drawing = QWidget()
        grid = QGridLayout(drawing)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(0)
        grid.addWidget(RulerCorner(), 0, 0)
        grid.addWidget(self.ruler_x, 0, 1)
        grid.addWidget(self.ruler_y, 1, 0)
        grid.addWidget(self.canvas, 1, 1)
        # Ansicht → 3D: dieselbe Zeichnung als Drahtmodell
        self.wire_view = WireView3D(self.canvas)
        self.view_stack = QStackedWidget()
        self.view_stack.addWidget(drawing)
        self.view_stack.addWidget(self.wire_view)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.view_stack, 1)
        layout.addWidget(input_bar)

        self.canvas.tool_state_changed.connect(self._update_prompt)
        self.canvas.tool_finished.connect(self.select_mode)
        self.canvas.tool_done.connect(self._repeat)
        self.canvas.text_typed.connect(self._typed_on_canvas)
        self.canvas.message.connect(self.message)
        self.canvas.rel_zero_picked.connect(self._rel_zero_picked)
        self.snap_bar.changed.connect(self.canvas.update)
        self.snap_bar.set_rel_zero_requested.connect(self.pick_rel_zero)
        self.snap_bar.rel_zero_lock_changed.connect(self._rel_zero_lock)

        # Esc bricht ab, Enter ohne Eingabe beendet (z. B. Konturzug)
        esc = QShortcut(QKeySequence(Qt.Key.Key_Escape), self)
        esc.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        esc.activated.connect(self.escape)
        self._update_prompt()

    # --- Aufbau -------------------------------------------------------------------
    def _build_actions(self) -> dict[str, list[QAction]]:
        """Je Befehl eine Aktion mit Symbol, gruppiert (Linie, Kreis, …).

        Das Hauptfenster verteilt sie auf die Reiter des Menübands
        (Geometrie, Bearbeiten).
        """
        self.tool_group = QActionGroup(self)
        self.tool_group.setExclusive(True)
        self.select_action = QAction(icon("select"), texts.TOOL_SELECT, self)
        self.select_action.setObjectName("tool_select")
        self.select_action.setCheckable(True)
        self.select_action.setChecked(True)
        self.select_action.setToolTip(texts.TOOL_SELECT + " (Esc)")
        self.select_action.triggered.connect(self._select_triggered)
        self.tool_group.addAction(self.select_action)
        groups: dict[str, list[QAction]] = {}
        for group in GROUPS:
            actions: list[QAction] = []
            for spec in (s for s in TOOLS if s.group == group):
                action = QAction(icon(spec.key), short_label(spec.key, spec.title), self)
                action.setObjectName(f"tool_{spec.key}")
                action.setToolTip(spec.title)
                action.setData(spec.key)
                if not spec.instant:
                    action.setCheckable(True)
                    self.tool_group.addAction(action)
                action.triggered.connect(lambda _=False, k=spec.key: self.start_tool(k))
                actions.append(action)
                self.tool_actions[spec.key] = action
            groups[group] = actions
        self.keep_originals = QAction(icon("keep_originals"), texts.KEEP_ORIGINALS_SHORT, self)
        self.keep_originals.setObjectName("keep_originals")
        self.keep_originals.setCheckable(True)
        self.keep_originals.setToolTip(texts.KEEP_ORIGINALS_TIP)
        # Erik (Video 4, 25.12.): kein großer Knopf im Menüband, sondern ein
        # Häkchen unten in der Eingabeleiste, nur solange Skalieren läuft.
        self.scale_locked = QCheckBox(texts.SCALE_LOCK)
        self.scale_locked.setObjectName("scale_locked")
        self.scale_locked.setChecked(True)
        self.scale_locked.setToolTip(texts.SCALE_LOCK_TIP)
        self.scale_locked.hide()
        self.scale_locked.toggled.connect(self._scale_lock_toggled)
        self.corner_radius = QDoubleSpinBox()
        self.corner_radius.setObjectName("corner_radius")
        self.corner_radius.setPrefix("R ")
        self.corner_radius.setSuffix(" mm")
        self.corner_radius.setRange(0.0, 1000.0)
        self.corner_radius.setDecimals(2)
        self.corner_radius.setToolTip(texts.CORNER_RADIUS_TIP)
        return groups

    def _select_triggered(self) -> None:
        self.activated.emit()
        self.select_mode()

    def _build_input_bar(self) -> QWidget:
        bar = QWidget()
        bar.setObjectName("input_bar")
        row = QHBoxLayout(bar)
        row.setContentsMargins(6, 4, 6, 4)
        # Erik (Video 3, 25.12.): links nur der Befehl in fester Breite, damit
        # die Leiste nicht springt; was verlangt wird, steht im Eingabefeld.
        self.prompt_label = QLabel()
        self.prompt_label.setObjectName("prompt_label")
        self.prompt_label.setFixedWidth(PROMPT_WIDTH)
        self.prompt_label.setWordWrap(True)
        self.x_edit = QLineEdit()
        self.x_edit.setObjectName("x_edit")
        self.x_edit.setPlaceholderText(texts.INPUT_X)
        self.x_edit.setMaximumWidth(70)
        self.y_edit = QLineEdit()
        self.y_edit.setObjectName("y_edit")
        self.y_edit.setPlaceholderText(texts.INPUT_Y)
        self.y_edit.setMaximumWidth(70)
        self.input = QLineEdit()
        self.input.setObjectName("command_input")
        self.input.setMinimumWidth(150)
        self.input.setToolTip(texts.INPUT_LINE_TIP)
        self.input.setPlaceholderText(texts.INPUT_PLACEHOLDER_POINT)
        # deutlich sichtbar: dicker Rahmen, gelb hinterlegt, wenn eine Zahl erwartet wird
        self.input.setStyleSheet(
            "QLineEdit#command_input { border: 2px solid #1e88e5; border-radius: 3px;"
            " padding: 3px; font-size: 11pt; }"
            "QLineEdit#command_input[wants=\"true\"] { background: #fff59d; color: black;"
            " border-color: #f57c00; }")
        self.input.setMinimumHeight(30)
        ok = QPushButton(texts.INPUT_OK)
        ok.clicked.connect(self.submit)
        self.input.returnPressed.connect(self.submit)
        self.x_edit.returnPressed.connect(self.submit_xy)
        self.y_edit.returnPressed.connect(self.submit_xy)
        row.addWidget(self.prompt_label)
        row.addWidget(self.input, 1)
        row.addWidget(ok)
        row.addWidget(self.scale_locked)
        row.addSpacing(6)
        row.addWidget(QLabel(texts.INPUT_X))
        row.addWidget(self.x_edit)
        row.addWidget(QLabel(texts.INPUT_Y))
        row.addWidget(self.y_edit)
        # Die Nullpunkt-Knöpfe sitzen jetzt im Reiter Geometrie (Fangfunktionen),
        # beschriftet und mit Erklärung (Erik verstand sie in der Eingabezeile nicht).
        return bar

    # --- Befehle ------------------------------------------------------------------
    def context(self) -> ToolContext:
        """Kontext für einen neuen Befehl (Dokument, Ebene, Fangradius, Auswahl)."""
        return ToolContext(
            selection=[e.id for e in self.canvas.doc.entities if e.id in self.canvas.selected],
            keep_originals=self.keep_originals.isChecked(),
            scale_locked=self.scale_locked.isChecked(),
            corner_radius=self.corner_radius.value(),
            doc=self.canvas.doc,
            layer=self.layer_id,
            pick_tol=self.canvas.pick_tolerance(),
            message=self.message.emit,
            rel_zero=self.canvas.rel_zero,
            rel_zero_locked=self.canvas.rel_zero_locked,
        )

    def start_tool(self, key: str) -> None:
        """Zeichenbefehl über seinen Kurznamen starten."""
        spec = tool_by_key(key)
        self.activated.emit()
        if spec.needs_selection and not self.canvas.selected:
            # Wie alphaCAM: erst den Befehl, dann die Elemente anklicken,
            # rechte Maustaste schließt die Auswahl ab.
            self._gather(spec)
            return
        self._run(spec)

    def _gather(self, spec: ToolSpec) -> None:
        canvas = self.canvas

        def toggle(entity_id: str) -> None:
            canvas.set_selection(canvas.selected ^ {entity_id})
            self._update_prompt()

        gather = GatherTool(self.context(), spec.title, lambda: canvas.selected, toggle,
                            lambda: self._run(spec))
        self.current_spec = spec
        self.tool_actions[spec.key].setChecked(True)
        canvas.set_tool(gather)
        self._update_prompt()

    def _run(self, spec: ToolSpec) -> None:
        """Befehl mit der aktuellen Auswahl starten."""
        tool = spec.make(self.context())
        if isinstance(tool, InstantTool):  # z. B. Verbinden, boolesch mit Auswahl
            tool.execute()
            self.canvas.update()
            self.current_spec = spec
            self._repeat()
            return
        self.current_spec = spec
        self.tool_actions[spec.key].setChecked(True)
        self.canvas.set_tool(tool)
        self._update_prompt()
        self.input.setFocus()

    def start_custom(self, tool: Tool) -> None:
        """Eigenen Befehl starten, der nicht im Menüband steht (z. B. Frässeite)."""
        self.activated.emit()
        self.current_spec = None
        self.canvas.set_tool(tool)
        self._update_prompt()

    def set_3d(self, on: bool) -> None:
        """Zeichenbereich als 3D-Drahtmodell zeigen (True) oder wieder 2D."""
        self.wire_view.update()
        self.view_stack.setCurrentIndex(1 if on else 0)

    def is_3d(self) -> bool:
        return self.view_stack.currentIndex() == 1

    def select_mode(self) -> None:
        """Zurück zum Auswählen."""
        self.current_spec = None
        self.select_action.setChecked(True)
        self.canvas.set_tool(None)
        self._update_prompt()

    def escape(self) -> None:
        """Esc: Befehl abbrechen bzw. Auswahl aufheben."""
        if self.canvas.tool is not None:
            self.canvas.tool.cancel()
            self.select_mode()
        else:
            self.canvas.set_selection(set())
        self.input.clear()

    def set_layer(self, layer_id: str) -> None:
        """Aktuelle Ebene für neue Elemente."""
        self.layer_id = layer_id
        if self.canvas.tool is not None:
            self.canvas.tool.ctx.layer = layer_id

    # --- Relativer Nullpunkt -----------------------------------------------------------
    def pick_rel_zero(self) -> None:
        """Nächster Klick auf die Zeichenfläche setzt den relativen Nullpunkt."""
        self.canvas.picking_rel_zero = True
        self.prompt_label.setText(texts.P_REL_ZERO)

    def set_rel_zero(self, p: Vec2) -> None:
        """Relativen Nullpunkt setzen (Bezug für @-Eingaben)."""
        self.canvas.rel_zero = p
        if self.canvas.tool is not None:
            self.canvas.tool.ctx.rel_zero = p
        self.canvas.update()

    def _rel_zero_picked(self, p: Vec2) -> None:
        self.set_rel_zero(p)
        x, y = (f"{v:.3f}".replace(".", ",") for v in (p.x, p.y))
        self.message.emit(texts.MSG_REL_ZERO.format(x=x, y=y))
        self._update_prompt()

    def _rel_zero_lock(self, locked: bool) -> None:
        self.canvas.rel_zero_locked = locked
        if self.canvas.tool is not None:
            self.canvas.tool.ctx.rel_zero_locked = locked
        self.canvas.update()

    # --- Eingabezeile -----------------------------------------------------------------
    def submit(self) -> None:
        """Text der Eingabezeile an den Befehl geben (Enter)."""
        text = self.input.text()
        self.input.clear()
        tool = self.canvas.tool
        if tool is None:
            return
        tool.ctx.pick_tol = self.canvas.pick_tolerance()
        tool.enter_text(text)
        self._finish_if_done()
        self._update_prompt()
        self.canvas.update()

    def submit_xy(self) -> None:
        """Felder X und Y als absoluten Punkt übergeben."""
        x, y = self.x_edit.text().strip(), self.y_edit.text().strip()
        if not x or not y or self.canvas.tool is None:
            (self.y_edit if x else self.x_edit).setFocus()
            return
        self.x_edit.clear()
        self.y_edit.clear()
        self.canvas.tool.enter_text(f"{x};{y}")  # Semikolon: Komma bleibt Dezimalzeichen
        self._finish_if_done()
        self._update_prompt()
        self.canvas.update()
        self.x_edit.setFocus()

    def _finish_if_done(self) -> None:
        if self.canvas.tool is not None and getattr(self.canvas.tool, "done", False):
            self._repeat()

    def _repeat(self) -> None:
        """Befehl wurde ausgeführt: gleich wieder bereit (Erik, 22.12.).

        Wie in alphaCAM bleibt der letzte Befehl aktiv, bis Esc oder die rechte
        Maustaste (ohne gewählte Elemente) ihn beendet. Befehle, die eine
        Auswahl brauchen, sammeln wieder Elemente.
        """
        spec = self.current_spec
        if spec is None:
            self.select_mode()
            return
        if spec.needs_selection:
            self.canvas.set_selection(set())
            self._gather(spec)
        else:
            self._run(spec)

    def _typed_on_canvas(self, text: str) -> None:
        self.input.setFocus()
        self.input.insert(text)

    def _scale_lock_toggled(self, _on: bool) -> None:
        """Häkchen während Skalieren geändert: Befehl mit neuer Abfrage neu starten."""
        spec = self.current_spec
        if spec is not None and spec.key == "scale" and not isinstance(
                self.canvas.tool, GatherTool) and self.canvas.tool is not None:
            self._run(spec)

    def _update_prompt(self) -> None:
        tool = self.canvas.tool
        spec = self.current_spec
        self.scale_locked.setVisible(
            tool is not None and spec is not None and spec.key == "scale")
        if tool is None:
            self.prompt_label.setText(f"<b>{texts.TOOL_SELECT}</b>")
            self.prompt_label.setToolTip(texts.PROMPT_SELECT)
            placeholder = texts.INPUT_PLACEHOLDER_SELECT
        else:
            tool.ctx.pick_tol = self.canvas.pick_tolerance()
            prompt = tool.prompt()
            self.prompt_label.setText(f"<b>{tool.title}</b>")
            self.prompt_label.setToolTip(f"{tool.title}: {prompt}")
            kind = tool.expects()
            example = {"number": texts.INPUT_EXAMPLE_NUMBER,
                       "point": texts.INPUT_EXAMPLE_POINT}.get(str(kind), "")
            placeholder = f"{prompt}{example}"
        # Erik (Video 22.12.): man sah nicht, wo der Eckenradius einzugeben ist.
        # Wartet der Befehl auf eine Zahl oder einen Text, leuchtet das Eingabefeld.
        kind = tool.expects() if tool is not None else None
        wants_typing = kind == "number"
        self.input.setProperty("wants", wants_typing)
        self.input.setPlaceholderText(placeholder)
        self.input.setToolTip(placeholder if tool is not None else texts.INPUT_LINE_TIP)
        self.input.style().unpolish(self.input)
        self.input.style().polish(self.input)
        if wants_typing and self.isVisible():
            self.input.setFocus()

    def last_point(self) -> Vec2 | None:
        """Letzter Punkt des aktiven Befehls (für Abstand/Winkel in der Statuszeile)."""
        return self.canvas.tool.last_point if self.canvas.tool is not None else None
