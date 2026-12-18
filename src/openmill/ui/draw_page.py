"""Reiter „3 Zeichnen“: Werkzeugleiste, Zeichenfläche und Eingabezeile (M2).

Werkzeugleiste: ein Knopf je Gruppe (Linie, Kreis, Bogen, Rechteck, Formen).
Ein Klick auf den Knopf startet die zuletzt benutzte Variante, der Pfeil
daneben öffnet das Aufklappmenü mit allen Varianten.

Eingabezeile: Aufforderung des Befehls, Felder X und Y sowie ein freies Feld
für Punkte (``30,40``, ``@10,0``, ``@50<90``) und Zahlen (Radius, Länge …).
Jeder Punkt lässt sich so auch ohne Maus eingeben.
"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QAction, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QPushButton,
    QToolBar,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from openmill.core.document import Document
from openmill.core.vec import Vec2
from openmill.ui import texts
from openmill.ui.canvas import Canvas
from openmill.ui.tools.base import ToolContext
from openmill.ui.tools.catalog import GROUPS, TOOLS, ToolSpec, tool_by_key


class DrawPage(QWidget):
    """Zeichnen-Arbeitsplatz."""

    message = Signal(str)
    """Meldung für die Statuszeile."""

    def __init__(self, doc: Document, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.layer_id = doc.layers[0].id
        self.canvas = Canvas(doc)
        self.current_spec: ToolSpec | None = None
        self._group_buttons: dict[str, QToolButton] = {}

        self.toolbar = self._build_toolbar()
        input_bar = self._build_input_bar()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.toolbar)
        layout.addWidget(self.canvas, 1)
        layout.addWidget(input_bar)

        self.canvas.tool_state_changed.connect(self._update_prompt)
        self.canvas.tool_finished.connect(self.select_mode)
        self.canvas.text_typed.connect(self._typed_on_canvas)
        self.canvas.message.connect(self.message)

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
        return bar

    def _build_input_bar(self) -> QWidget:
        bar = QWidget()
        bar.setObjectName("input_bar")
        row = QHBoxLayout(bar)
        row.setContentsMargins(6, 4, 6, 4)
        self.prompt_label = QLabel()
        self.prompt_label.setObjectName("prompt_label")
        self.prompt_label.setMinimumWidth(320)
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
        return bar

    # --- Befehle ------------------------------------------------------------------
    def context(self) -> ToolContext:
        """Kontext für einen neuen Befehl (Dokument, Ebene, Fangradius)."""
        return ToolContext(
            doc=self.canvas.doc,
            layer=self.layer_id,
            pick_tol=self.canvas.pick_tolerance(),
            message=self.message.emit,
        )

    def start_tool(self, key: str) -> None:
        """Zeichenbefehl über seinen Kurznamen starten."""
        spec = tool_by_key(key)
        self.current_spec = spec
        button = self._group_buttons[spec.group]
        button.setProperty("spec_key", key)  # Knopf merkt sich die letzte Variante
        button.setText(spec.title.split(":")[0] if ":" in spec.title else spec.title)
        for b in self._group_buttons.values():
            b.setChecked(b is button)
        self.select_action.setChecked(False)
        self.canvas.set_tool(spec.make(self.context()))
        self.input.setFocus()

    def select_mode(self) -> None:
        """Zurück zum Auswählen."""
        self.current_spec = None
        for b in self._group_buttons.values():
            b.setChecked(False)
        self.select_action.setChecked(True)
        self.canvas.set_tool(None)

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
        self._update_prompt()
        self.canvas.update()
        self.x_edit.setFocus()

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
