"""Reiter „6 Simulation“ (M8.3–M8.5).

Simuliert den erzeugten G-Code (oder eine geöffnete G-Code-Datei, z. B. aus
alphaCAM): Das Werkzeug fährt die Bahn ab und trägt Material vom Rohteil ab.
Start/Pause, Einzelschritt, Tempo und ein Schieber für die Position; rechts
Laufzeit und Prüfungen. Ein Klick auf eine Meldung springt an die Stelle.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QFileDialog,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QSlider,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from openmill.cam.machine import Machine
from openmill.cam.stock import Stock
from openmill.cam.toolpath import ArcXY, Linear, Rapid
from openmill.cam.tools import Tool
from openmill.core.vec import Vec2
from openmill.sim.checks import (
    DEFAULT_RAPID,
    TOOL_CHANGE_SECONDS,
    CheckWarning,
    check,
    format_duration,
    move_length,
    runtime,
)
from openmill.sim.gcode_reader import Program, parse
from openmill.sim.heightmap import Simulator
from openmill.ui import texts
from openmill.ui.sim_view import SimView
from openmill.ui.view3d import HeightmapView3D

TICK_MS = 40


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
        self.views.addTab(self.view, texts.SIM_VIEW_TOP)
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
        top = QHBoxLayout()
        top.addWidget(self.source_label, 1)
        top.addWidget(self.project_button)
        top.addWidget(self.open_button)

        self.reset_button = QPushButton(texts.SIM_RESET)
        self.reset_button.setObjectName("sim_reset")
        self.reset_button.clicked.connect(self.rewind)
        self.play_button = QPushButton(texts.SIM_START)
        self.play_button.setObjectName("sim_play")
        self.play_button.clicked.connect(self.toggle_play)
        self.step_button = QPushButton(texts.SIM_STEP)
        self.step_button.setObjectName("sim_step")
        self.step_button.clicked.connect(self.single_step)
        self.end_button = QPushButton(texts.SIM_TO_END)
        self.end_button.setObjectName("sim_end")
        self.end_button.clicked.connect(self.to_end)
        self.speed = QSlider(Qt.Orientation.Horizontal)
        self.speed.setObjectName("sim_speed")
        self.speed.setRange(1, 100)
        self.speed.setValue(40)
        self.speed.setMaximumWidth(160)
        controls = QHBoxLayout()
        for b in (self.reset_button, self.play_button, self.step_button, self.end_button):
            controls.addWidget(b)
        controls.addSpacing(12)
        controls.addWidget(QLabel(texts.SIM_SPEED))
        controls.addWidget(self.speed)
        controls.addStretch(1)

        self.position = QSlider(Qt.Orientation.Horizontal)
        self.position.setObjectName("sim_position")
        self.position.valueChanged.connect(self._seek)
        self.position_label = QLabel()
        self.line_label = QLabel()
        self.line_label.setObjectName("sim_line")
        self.line_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)

        left = QVBoxLayout()
        left.addLayout(top)
        left.addWidget(self.views, 1)
        left.addLayout(controls)
        left.addWidget(self.position)
        row = QHBoxLayout()
        row.addWidget(self.position_label)
        row.addWidget(self.line_label, 1)
        left.addLayout(row)

        self.runtime_label = QLabel()
        self.runtime_label.setObjectName("sim_runtime")
        self.runtime_label.setWordWrap(True)
        self.runtime_detail = QLabel()
        self.runtime_detail.setWordWrap(True)
        self.runtime_detail.setStyleSheet("color: #6b7280;")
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
        hint.setStyleSheet("color: #6b7280;")
        cl.addWidget(hint)
        cl.addWidget(self.checks)
        safety = QLabel(texts.SIM_SAFETY)
        safety.setWordWrap(True)
        safety.setStyleSheet("color: #8a5a00;")
        right = QVBoxLayout()
        right.addWidget(self.runtime_label)
        right.addWidget(self.runtime_detail)
        right.addWidget(self.notes)
        right.addWidget(check_box, 1)
        right.addWidget(safety)
        right_widget = QWidget()
        right_widget.setLayout(right)
        right_widget.setFixedWidth(340)

        layout = QHBoxLayout(self)
        layout.addLayout(left, 1)
        layout.addWidget(right_widget)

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
        self.source_label.setText(source or texts.SIM_SOURCE_PROJECT)
        self.program = parse(text)
        self.gcode_lines = text.splitlines()
        tools = self.tools_by_number()
        stock = self.stock_source()
        machine = self.machine_source()
        self.sim = Simulator(self.program.moves, stock, tools)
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
        self._seeking = True
        self.position.setRange(0, len(self.program.moves))
        self.position.setValue(len(self.program.moves))
        self._seeking = False
        self._show_position()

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

    def show_3d(self) -> None:
        """3D-Ansicht zeigen (Rohteil mit allen Taschen)."""
        self.views.setCurrentWidget(self.view3d)

    def _redraw(self) -> None:
        if self.sim is not None:
            self.view.set_heightmap(self.sim.hm)
            if self.views.currentWidget() is self.view3d:
                self.view3d.set_heightmap(self.sim.hm)
        self._show_position()

    def rewind(self) -> None:
        self.timer.stop()
        self.play_button.setText(texts.SIM_START)
        if self.sim is not None:
            self.sim.reset()
            self.view.mark = None
        self._redraw()

    def toggle_play(self) -> None:
        if self.timer.isActive():
            self.timer.stop()
            self.play_button.setText(texts.SIM_START)
            return
        if self.sim is not None and self.sim.done:
            self.sim.reset()
        self.timer.start()
        self.play_button.setText(texts.SIM_PAUSE)

    def single_step(self) -> None:
        self.timer.stop()
        self.play_button.setText(texts.SIM_START)
        if self.sim is not None:
            self.sim.step(1)
        self._redraw()

    def to_end(self) -> None:
        self.timer.stop()
        self.play_button.setText(texts.SIM_START)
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
            self.play_button.setText(texts.SIM_START)
            return
        budget = self.mm_per_tick()
        while budget > 0 and not sim.done:
            m = sim.moves[sim.index]
            if isinstance(m, (Rapid, Linear, ArcXY)):
                budget -= max(move_length(sim.pos, m), 0.01) * (0.2 if isinstance(m, Rapid) else 1)
            sim.step(1)
        self._redraw()

    def _seek(self, value: int) -> None:
        if self._seeking or self.sim is None:
            return
        self.timer.stop()
        self.play_button.setText(texts.SIM_START)
        self.sim.run_to(value)
        self._redraw()

    def _check_clicked(self, item: QListWidgetItem) -> None:
        w = item.data(Qt.ItemDataRole.UserRole)
        if not isinstance(w, CheckWarning) or self.sim is None:
            return
        self.timer.stop()
        self.play_button.setText(texts.SIM_START)
        if w.index >= 0:
            self.sim.run_to(w.index + 1)
            self.view.mark = Vec2(w.x, w.y)
        self._redraw()
