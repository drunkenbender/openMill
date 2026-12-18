"""Reiter „3 Zeichnen“: Werkzeugleiste, Zeichenfläche und Eingabezeile (M2).

Werkzeugleiste: ein Knopf je Gruppe (Linie, Kreis, Bogen, Rechteck, Formen).
Ein Klick auf den Knopf startet die zuletzt benutzte Variante, der Pfeil
daneben öffnet das Aufklappmenü mit allen Varianten.

Eingabezeile: Aufforderung des Befehls, Felder X und Y sowie ein freies Feld
für Punkte (``30,40``, ``@10,0``, ``@50<90``) und Zahlen (Radius, Länge …).
Jeder Punkt lässt sich so auch ohne Maus eingeben.
"""

from __future__ import annotations

from PySide6.QtCore import QSettings, Qt, Signal
from PySide6.QtGui import QAction, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QDoubleSpinBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QPushButton,
    QToolBar,
    QToolButton,
    QVBoxLayout,
    QWidget,
    QWidgetAction,
)

from openmill.core.document import Document
from openmill.core.vec import Vec2
from openmill.ui import texts
from openmill.ui.canvas import Canvas
from openmill.ui.snap_bar import SnapBar
from openmill.ui.tools.base import ToolContext, ToolSpec
from openmill.ui.tools.catalog import GROUPS, TOOLS, tool_by_key
from openmill.ui.tools.edit_catalog import InstantTool


class DrawPage(QWidget):
    """Zeichnen-Arbeitsplatz."""

    message = Signal(str)
    """Meldung für die Statuszeile."""

    def __init__(
        self, doc: Document, settings: QSettings, parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self.layer_id = doc.layers[0].id
        self.canvas = Canvas(doc)
        self.snap_bar = SnapBar(settings)
        self.canvas.snap_source = self.snap_bar
        self.current_spec: ToolSpec | None = None
        self._group_buttons: dict[str, QToolButton] = {}

        self.toolbar = self._build_toolbar()
        input_bar = self._build_input_bar()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.toolbar)
        layout.addWidget(self.snap_bar)
        layout.addWidget(self.canvas, 1)
        layout.addWidget(input_bar)

        self.canvas.tool_state_changed.connect(self._update_prompt)
        self.canvas.tool_finished.connect(self.select_mode)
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
    def _build_toolbar(self) -> QToolBar:
        bar = QToolBar()
        bar.setObjectName("draw_toolbar")
        bar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        self.select_action = QAction(texts.TOOL_SELECT, self)
        self.select_action.setCheckable(True)
        self.select_action.setChecked(True)
        self.select_action.triggered.connect(self.select_mode)
        bar.addAction(self.select_action)
        bar.addSeparator()
        for group in GROUPS:
            specs = [s for s in TOOLS if s.group == group]
            button = QToolButton()
            button.setObjectName(f"group_{group}")
            button.setText(group)
            button.setCheckable(True)
            button.setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup)
            button.setProperty("spec_key", specs[0].key)
            menu = QMenu(button)
            for spec in specs:
                action = menu.addAction(spec.title)
                action.setData(spec.key)
                action.triggered.connect(lambda _=False, k=spec.key: self.start_tool(k))
            button.setMenu(menu)
            button.clicked.connect(
                lambda _=False, b=button: self.start_tool(str(b.property("spec_key")))
            )
            button.setToolTip(", ".join(s.title for s in specs))
            bar.addWidget(button)
            self._group_buttons[group] = button
            if group == texts.GROUP_SHAPES:
                bar.addSeparator()  # danach: Bearbeiten
        # Optionen der booleschen Operationen stehen unten im Menü „Kontur“
        contour_menu = self._group_buttons[texts.GROUP_CONTOUR].menu()
        assert contour_menu is not None
        contour_menu.addSeparator()
        self.keep_originals = QAction(texts.KEEP_ORIGINALS, self)
        self.keep_originals.setCheckable(True)
        self.keep_originals.setToolTip(texts.KEEP_ORIGINALS_TIP)
        contour_menu.addAction(self.keep_originals)
        self.corner_radius = QDoubleSpinBox()
        self.corner_radius.setPrefix(texts.CORNER_RADIUS + " ")
        self.corner_radius.setSuffix(" mm")
        self.corner_radius.setRange(0.0, 1000.0)
        self.corner_radius.setDecimals(2)
        self.corner_radius.setToolTip(texts.CORNER_RADIUS_TIP)
        radius_action = QWidgetAction(contour_menu)
        radius_action.setDefaultWidget(self.corner_radius)
        contour_menu.addAction(radius_action)
        return bar

    def _build_input_bar(self) -> QWidget:
        bar = QWidget()
        bar.setObjectName("input_bar")
        row = QHBoxLayout(bar)
        row.setContentsMargins(6, 4, 6, 4)
        self.prompt_label = QLabel()
        self.prompt_label.setObjectName("prompt_label")
        self.prompt_label.setMinimumWidth(200)
        self.prompt_label.setWordWrap(True)
        self.x_edit = QLineEdit()
        self.x_edit.setObjectName("x_edit")
        self.x_edit.setPlaceholderText(texts.INPUT_X)
        self.x_edit.setMaximumWidth(90)
        self.y_edit = QLineEdit()
        self.y_edit.setObjectName("y_edit")
        self.y_edit.setPlaceholderText(texts.INPUT_Y)
        self.y_edit.setMaximumWidth(90)
        self.input = QLineEdit()
        self.input.setObjectName("command_input")
        self.input.setMinimumWidth(170)
        self.input.setToolTip(texts.INPUT_LINE_TIP)
        self.input.setPlaceholderText("30,40   @10,0   @50<90")
        ok = QPushButton(texts.INPUT_OK)
        ok.clicked.connect(self.submit)
        self.input.returnPressed.connect(self.submit)
        self.x_edit.returnPressed.connect(self.submit_xy)
        self.y_edit.returnPressed.connect(self.submit_xy)
        row.addWidget(self.prompt_label, 1)
        row.addWidget(QLabel(texts.INPUT_X))
        row.addWidget(self.x_edit)
        row.addWidget(QLabel(texts.INPUT_Y))
        row.addWidget(self.y_edit)
        row.addWidget(self.input, 1)
        row.addWidget(ok)
        for action in (self.snap_bar.rel_zero_action, self.snap_bar.rel_lock_action):
            button = QToolButton()
            button.setDefaultAction(action)
            row.addWidget(button)
        return bar

    # --- Befehle ------------------------------------------------------------------
    def context(self) -> ToolContext:
        """Kontext für einen neuen Befehl (Dokument, Ebene, Fangradius, Auswahl)."""
        return ToolContext(
            selection=[e.id for e in self.canvas.doc.entities if e.id in self.canvas.selected],
            keep_originals=self.keep_originals.isChecked(),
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
        if spec.needs_selection and not self.canvas.selected:
            self.message.emit(texts.MSG_NEED_SELECTION.format(what=spec.title))
            return
        tool = spec.make(self.context())
        if isinstance(tool, InstantTool):  # z. B. Verbinden, boolesch mit Auswahl
            tool.execute()
            self.canvas.update()
            return
        self.current_spec = spec
        button = self._group_buttons[spec.group]
        button.setProperty("spec_key", key)  # Knopf merkt sich die letzte Variante
        button.setText(spec.title.split(":")[0] if ":" in spec.title else spec.title)
        for b in self._group_buttons.values():
            b.setChecked(b is button)
        self.select_action.setChecked(False)
        self.canvas.set_tool(tool)
        self.input.setFocus()

    def select_mode(self) -> None:
        """Zurück zum Auswählen."""
        self.current_spec = None
        for b in self._group_buttons.values():
            b.setChecked(False)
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
            self.select_mode()

    def _typed_on_canvas(self, text: str) -> None:
        self.input.setFocus()
        self.input.insert(text)

    def _update_prompt(self) -> None:
        tool = self.canvas.tool
        if tool is None:
            self.prompt_label.setText(texts.PROMPT_SELECT)
        else:
            tool.ctx.pick_tol = self.canvas.pick_tolerance()
            self.prompt_label.setText(f"<b>{tool.title}</b>: {tool.prompt()}")

    def last_point(self) -> Vec2 | None:
        """Letzter Punkt des aktiven Befehls (für Abstand/Winkel in der Statuszeile)."""
        return self.canvas.tool.last_point if self.canvas.tool is not None else None
