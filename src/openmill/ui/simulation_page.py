"""Reiter „6 Simulation“ (M8.3–M8.5).

Simuliert den erzeugten G-Code (oder eine geöffnete G-Code-Datei, z. B. aus
alphaCAM): Das Werkzeug fährt die Bahn ab und trägt Material vom Rohteil ab.

Ab 0.9.3 (Eriks Wunsch): In der Mitte nur die Ansicht mit dem Schieber für die
Position. Alle Bedienelemente – Anfang, Start/Pause, Einzelschritt, Bis Ende,
Tempo, Toleranz, Transparenz für Rohteil/Bahnen/Werkzeug, Laufzeit und
Prüfungen – stehen in :attr:`SimulationPage.panel`, das das Hauptfenster in
die linke Leiste (Projektmanager → Simulation) setzt. Ein Klick auf eine
Meldung springt an die Stelle.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtGui import QPalette
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QSlider,
    QTabWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from openmill.cam.machine import Machine
from openmill.cam.stock import Stock
from openmill.cam.tools import Tool
from openmill.core.vec import Vec2
from openmill.sim.checks import (
    DEFAULT_RAPID,
    TOOL_CHANGE_SECONDS,
    CheckWarning,
    check,
    format_duration,
    runtime,
)
from openmill.sim.gcode_reader import Program, parse
from openmill.sim.heightmap import Simulator
from openmill.ui import texts
from openmill.ui.icons import icon
from openmill.ui.sim_view import SimView
from openmill.ui.solid_view import SolidSimView, gl_available
from openmill.ui.view3d import HeightmapView3D

TICK_MS = 40
TOLERANCES = (0.1, 0.25, 0.5, 1.0)
"""Rastergröße der Simulation in mm (fein = genauer, aber langsamer)."""


def _m(v: float) -> str:
    return f"{v / 1000:.1f}".replace(".", ",")


class SimulationPage(QWidget):
    """Simulation mit Materialabtrag."""

    message = Signal(str)
    project_requested = Signal()
    """„Bearbeitungen simulieren“ gedrückt: Hauptfenster liefert den G-Code."""

    def __init__(
        self,
        tools: Callable[[], dict[str, Tool]],
        stock: Callable[[], Stock],
        machine: Callable[[], Machine],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.tools_source = tools
        self.stock_source = stock
        self.machine_source = machine
        self.program = Program()
        self.gcode_lines: list[str] = []
        self.sim: Simulator | None = None
        self.from_project = True
        self.stale = True
        self.warnings: list[CheckWarning] = []
        self._seeking = False

        self.view = SimView()
        self.view3d = HeightmapView3D()
        self.views = QTabWidget()
        self.views.setObjectName("sim_views")
        # Volumen-Simulation mit OpenGL (wie alphaCAM); ohne OpenGL die einfache Ansicht
        self.solid: SolidSimView | None = SolidSimView() if gl_available() else None
        if self.solid is not None:
            self.views.addTab(self.solid, texts.SIM_VIEW_SOLID)
            self.solid.failed.connect(self._solid_failed)
        self.views.addTab(self.view, texts.SIM_VIEW_TOP)
        if self.solid is None:
            self.views.addTab(self.view3d, texts.SIM_VIEW_3D)
        self.views.currentChanged.connect(lambda _i: self._redraw())
        self.source_label = QLabel(texts.SIM_SOURCE_PROJECT)
        self.source_label.setObjectName("sim_source")
        self.project_button = QPushButton(texts.SIM_USE_PROJECT)
        self.project_button.setObjectName("sim_project")
        self.project_button.clicked.connect(self.project_requested.emit)
        self.open_button = QPushButton(texts.SIM_OPEN_FILE)
        self.open_button.setObjectName("sim_open")
        self.open_button.clicked.connect(self.open_file)
        self.source_label.setWordWrap(True)

        def transport(name: str, key: str, text: str, slot: object) -> QToolButton:
            b = QToolButton()
            b.setObjectName(name)
            b.setIcon(icon(key))
            b.setIconSize(QSize(26, 26))
            b.setToolTip(text)
            b.setText(text)
            b.setAutoRaise(True)
            b.clicked.connect(slot)
            return b

        self.reset_button = transport("sim_reset", "sim_rewind", texts.SIM_RESET, self.rewind)
        self.play_button = transport("sim_play", "sim_play", texts.SIM_START, self.toggle_play)
        self.step_button = transport("sim_step", "sim_step", texts.SIM_STEP, self.single_step)
        self.end_button = transport("sim_end", "sim_end", texts.SIM_TO_END, self.to_end)
        self.speed = QSlider(Qt.Orientation.Horizontal)
        self.speed.setObjectName("sim_speed")
        self.speed.setRange(1, 100)
        self.speed.setValue(40)
        controls = QHBoxLayout()
        for b in (self.reset_button, self.play_button, self.step_button, self.end_button):
            controls.addWidget(b)
        controls.addStretch(1)

        self.position = QSlider(Qt.Orientation.Horizontal)
        self.position.setObjectName("sim_position")
        self.position.valueChanged.connect(self._seek)
        self.position_label = QLabel()
        self.line_label = QLabel()
        self.line_label.setObjectName("sim_line")
        self.line_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)

        # Mitte: nur die Ansicht mit Positionsschieber
        left = QVBoxLayout(self)
        left.setContentsMargins(4, 4, 4, 4)
        left.addWidget(self.views, 1)
        if self.solid is not None:
            solid = self.solid
            # Ansichtsknöpfe für die 3D-Simulation (Maus: drehen/schieben/zoomen)
            corner = QWidget()
            views_row = QHBoxLayout(corner)
            views_row.setContentsMargins(0, 0, 4, 0)
            for text, az, el in texts.SIM_VIEWS:
                view_button = QPushButton(text)
                view_button.setFlat(True)
                view_button.clicked.connect(
                    lambda _=False, a=az, e=el: solid.set_view(a, e))
                views_row.addWidget(view_button)
            self.views.setCornerWidget(corner)
        left.addWidget(self.position)
        row = QHBoxLayout()
        row.addWidget(self.position_label)
        row.addWidget(self.line_label, 1)
        left.addLayout(row)

        self.tolerance = QComboBox()
        self.tolerance.setObjectName("sim_tolerance")
        for cell in TOLERANCES:
            self.tolerance.addItem(f"{cell:g} mm".replace(".", ","), cell)
        self.tolerance.setCurrentIndex(TOLERANCES.index(0.25))
        self.tolerance.setToolTip(texts.SIM_TOLERANCE_TIP)
        self.tolerance.currentIndexChanged.connect(lambda _i: self._reload())
        self.alpha: dict[str, QSlider] = {}
        alpha_box = QGroupBox(texts.SIM_TRANSPARENCY)
        form = QFormLayout(alpha_box)
        for key, label in (("stock", texts.SIM_ALPHA_STOCK), ("paths", texts.SIM_ALPHA_PATHS),
                           ("tool", texts.SIM_ALPHA_TOOL)):
            slider = QSlider(Qt.Orientation.Horizontal)
            slider.setObjectName(f"sim_alpha_{key}")
            slider.setRange(0, 100)
            slider.setValue(0)
            slider.setToolTip(texts.SIM_ALPHA_TIP)
            slider.valueChanged.connect(self._apply_alpha)
            form.addRow(label, slider)
            self.alpha[key] = slider

        self.runtime_label = QLabel()
        self.runtime_label.setObjectName("sim_runtime")
        self.runtime_label.setWordWrap(True)
        self.runtime_detail = QLabel()
        self.runtime_detail.setWordWrap(True)
        self.runtime_detail.setForegroundRole(QPalette.ColorRole.PlaceholderText)
        self.notes = QLabel()
        self.notes.setObjectName("sim_notes")
        self.notes.setWordWrap(True)
        self.checks = QListWidget()
        self.checks.setObjectName("sim_checks")
        self.checks.setWordWrap(True)
        self.checks.itemClicked.connect(self._check_clicked)
        check_box = QGroupBox(texts.SIM_CHECKS)
        cl = QVBoxLayout(check_box)
        hint = QLabel(texts.SIM_CHECKS_HINT)
        hint.setWordWrap(True)
        hint.setForegroundRole(QPalette.ColorRole.PlaceholderText)
        cl.addWidget(hint)
        cl.addWidget(self.checks)
        safety = QLabel(texts.SIM_SAFETY)
        safety.setWordWrap(True)
        safety.setStyleSheet("color: #b07400;")

        # Linke Leiste (Projektmanager → Simulation): alle Bedienelemente
        self.panel = QWidget()
        self.panel.setObjectName("sim_panel")
        side = QVBoxLayout(self.panel)
        side.setContentsMargins(6, 6, 6, 6)
        side.addWidget(self.source_label)
        side.addWidget(self.project_button)
        side.addWidget(self.open_button)
        side.addLayout(controls)
        speed_form = QFormLayout()
        speed_form.addRow(texts.SIM_SPEED, self.speed)
        speed_form.addRow(texts.SIM_TOLERANCE, self.tolerance)
        side.addLayout(speed_form)
        side.addWidget(alpha_box)
        side.addWidget(self.runtime_label)
        side.addWidget(self.runtime_detail)
        side.addWidget(self.notes)
        side.addWidget(check_box, 1)
        side.addWidget(safety)

        self._last: tuple[str, str | None] | None = None
        self.timer = QTimer(self)
        self.timer.setInterval(TICK_MS)
        self.timer.timeout.connect(self._tick)
        self._update_controls()

    # --- Laden -------------------------------------------------------------------
    def tools_by_number(self) -> dict[int, Tool]:
        out: dict[int, Tool] = {}
        for t in self.tools_source().values():
            out.setdefault(t.number, t)
        return out

    def load_gcode(self, text: str, source: str | None = None) -> None:
        """G-Code lesen, ganz durchrechnen (Prüfungen) und das Ergebnis zeigen."""
        self.timer.stop()
        self.from_project = source is None
        self.stale = False
        self._last = (text, source)
        self.source_label.setText(source or texts.SIM_SOURCE_PROJECT)
        self.program = parse(text)
        self.gcode_lines = text.splitlines()
        tools = self.tools_by_number()
        stock = self.stock_source()
        machine = self.machine_source()
        self.sim = Simulator(self.program.moves, stock, tools, self.cell())
        self.sim.step(len(self.program.moves) + 1)
        self.warnings = check(self.program.moves, machine, tools, stock, self.sim)
        self._show_runtime(machine)
        notes: list[str] = []
        if self.sim.unknown_tools:
            notes.append(texts.SIM_UNKNOWN_TOOLS.format(
                tools=", ".join(f"T{n}" for n in sorted(self.sim.unknown_tools))
            ))
        if self.program.warnings:
            w = self.program.warnings[0]
            notes.append(texts.SIM_READ_WARNINGS.format(
                count=len(self.program.warnings), first=f"Zeile {w.line}: {w.text}"
            ))
        if not self.program.moves:
            notes.append(texts.SIM_EMPTY)
        self.notes.setText("\n".join(notes))
        self.notes.setVisible(bool(notes))
        self._fill_checks()
        self.view.set_moves(self.program.moves)
        self.view.mark = None
        self.view._fitted = False
        self.view.set_heightmap(self.sim.hm)
        self.view3d.set_heightmap(self.sim.hm)
        if self.solid is not None:
            self.solid.set_moves(self.program.moves)
            self.solid.set_heightmap(self.sim.hm)
        self._seeking = True
        self.position.setRange(0, len(self.program.moves))
        self.position.setValue(len(self.program.moves))
        self._seeking = False
        self._show_position()

    def cell(self) -> float:
        """Gewählte Toleranz = Rastergröße der Simulation in mm."""
        return float(self.tolerance.currentData() or 0.25)

    def _reload(self) -> None:
        if self._last is not None:
            self.load_gcode(*self._last)

    def _apply_alpha(self) -> None:
        """Transparenz-Schieber: 0 = deckend, 100 = unsichtbar."""
        self.view.alpha = {k: 1.0 - s.value() / 100.0 for k, s in self.alpha.items()}
        self.view.update()
        if self.solid is not None:
            self.solid.alpha = dict(self.view.alpha, paths=self.view.alpha["paths"] * 0.3)
            self.solid.update()

    def mark_stale(self) -> None:
        if self.from_project:
            self.stale = True

    def open_file(self) -> None:
        name, _ = QFileDialog.getOpenFileName(
            self, texts.SIM_OPEN_FILE, str(Path.home()), texts.SIM_OPEN_FILTER
        )
        if name:
            self.load_file(Path(name))

    def load_file(self, path: Path) -> None:
        text = path.read_bytes().decode("latin-1")
        self.load_gcode(text, texts.SIM_SOURCE_FILE.format(name=path.name))

    def _show_runtime(self, machine: Machine) -> None:
        rt = runtime(self.program.moves, machine)
        text = texts.SIM_RUNTIME.format(time=format_duration(rt.seconds))
        if rt.rapid_assumed:
            text += texts.SIM_RUNTIME_ASSUMED.format(rapid=int(DEFAULT_RAPID))
        self.runtime_label.setText(text)
        self.runtime_detail.setText(texts.SIM_RUNTIME_DETAIL.format(
            feed=_m(rt.feed_length), rapid=_m(rt.rapid_length), changes=rt.tool_changes,
            tc=int(TOOL_CHANGE_SECONDS),
        ))

    def _fill_checks(self) -> None:
        self.checks.clear()
        if not self.warnings:
            self.checks.addItem(texts.SIM_CHECKS_NONE)
            return
        for w in self.warnings:
            prefix = ""
            if 0 <= w.index < len(self.program.lines):
                prefix = f"Zeile {self.program.lines[w.index]}: "
            item = QListWidgetItem(prefix + w.text)
            item.setData(Qt.ItemDataRole.UserRole, w)
            self.checks.addItem(item)

    # --- Abspielen -----------------------------------------------------------
    def _update_controls(self) -> None:
        has = self.sim is not None and bool(self.program.moves)
        for b in (self.reset_button, self.play_button, self.step_button, self.end_button):
            b.setEnabled(has)
        self.position.setEnabled(has)

    def _show_position(self) -> None:
        self._update_controls()
        if self.sim is None:
            return
        idx = self.sim.index
        total = len(self.program.moves)
        self.position_label.setText(texts.SIM_POSITION.format(index=idx, total=total))
        last = idx - 1
        if 0 <= last < len(self.program.lines):
            n = self.program.lines[last]
            text = self.gcode_lines[n - 1] if 0 < n <= len(self.gcode_lines) else ""
            self.line_label.setText(texts.SIM_LINE.format(line=n, text=text.strip()))
        else:
            self.line_label.setText("")
        self.view.set_position(idx, self.sim.pos, self.sim.tool.diameter / 2)
        if not self._seeking:
            self._seeking = True
            self.position.setValue(idx)
            self._seeking = False

    def _set_playing(self, on: bool) -> None:
        self.play_button.setIcon(icon("sim_pause" if on else "sim_play"))
        self.play_button.setText(texts.SIM_PAUSE if on else texts.SIM_START)
        self.play_button.setToolTip(self.play_button.text())

    def _solid_failed(self) -> None:
        """OpenGL ging doch nicht: einfache 3D-Ansicht statt der Volumensimulation."""
        if self.solid is None:
            return
        self.views.removeTab(self.views.indexOf(self.solid))
        corner = self.views.cornerWidget()
        if corner is not None:
            corner.hide()
        self.solid.deleteLater()
        self.solid = None
        self.views.addTab(self.view3d, texts.SIM_VIEW_3D)
        self.views.setCurrentWidget(self.view3d)
        self._redraw()

    def show_3d(self) -> None:
        """3D-Ansicht zeigen (Rohteil mit allen Taschen)."""
        self.views.setCurrentWidget(self.solid if self.solid is not None else self.view3d)

    def _redraw(self) -> None:
        if self.sim is not None:
            self.view.set_heightmap(self.sim.hm)
            if self.views.currentWidget() is self.view3d:
                self.view3d.set_heightmap(self.sim.hm)
            if self.solid is not None:
                self.solid.set_heightmap(self.sim.hm)
                self.solid.set_tool(self.sim.tool, self.sim.pos)
        self._show_position()

    def rewind(self) -> None:
        self.timer.stop()
        self._set_playing(False)
        if self.sim is not None:
            self.sim.reset()
            self.view.mark = None
        self._redraw()

    def toggle_play(self) -> None:
        if self.timer.isActive():
            self.timer.stop()
            self._set_playing(False)
            return
        if self.sim is not None and self.sim.done:
            self.sim.reset()
        self.timer.start()
        self._set_playing(True)

    def single_step(self) -> None:
        self.timer.stop()
        self._set_playing(False)
        if self.sim is not None:
            self.sim.step(1)
        self._redraw()

    def to_end(self) -> None:
        self.timer.stop()
        self._set_playing(False)
        if self.sim is not None:
            self.sim.step(len(self.program.moves) + 1)
        self._redraw()

    def mm_per_tick(self) -> float:
        """Weglänge je Takt: Tempo 1 → 0,5 mm, Tempo 100 → etwa 2 m."""
        v = self.speed.value()
        return float(0.5 * 1.087 ** v)

    def _tick(self) -> None:
        sim = self.sim
        if sim is None or sim.done:
            self.timer.stop()
            self._set_playing(False)
            return
        sim.advance(self.mm_per_tick())
        self._redraw()

    def _seek(self, value: int) -> None:
        if self._seeking or self.sim is None:
            return
        self.timer.stop()
        self._set_playing(False)
        self.sim.run_to(value)
        self._redraw()

    def _check_clicked(self, item: QListWidgetItem) -> None:
        w = item.data(Qt.ItemDataRole.UserRole)
        if not isinstance(w, CheckWarning) or self.sim is None:
            return
        self.timer.stop()
        self._set_playing(False)
        if w.index >= 0:
            self.sim.run_to(w.index + 1)
            self.view.mark = Vec2(w.x, w.y)
        self._redraw()
