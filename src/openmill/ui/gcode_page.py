"""Reiter „7 G-Code ausgeben“ (M8.1).

Erzeugt aus allen eingeschalteten Bearbeitungen (in der Reihenfolge der
Seitenleiste) den G-Code mit dem Postprozessor der Maschine, zeigt ihn an und
speichert ihn. Vorher listet die Seite alle Hinweise der Bearbeitungen und
fehlende Maschinenwerte auf.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtGui import QFont, QFontDatabase
from PySide6.QtWidgets import (
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from openmill.cam.machine import Machine
from openmill.post.postprocessor import Post, PostError, generate, load_post, save_gcode
from openmill.sim.checks import format_duration, runtime
from openmill.sim.gcode_reader import read_gcode
from openmill.ui import texts
from openmill.ui.operations_model import OperationsModel


def safe_file_name(name: str) -> str:
    """Projektname → Dateiname ohne Sonderzeichen."""
    keep = "".join(ch if ch.isalnum() or ch in "-_ " else "_" for ch in name).strip()
    return keep.replace(" ", "_") or "programm"


class GcodePage(QWidget):
    """G-Code erzeugen, ansehen, speichern."""

    message = Signal(str)
    simulate_requested = Signal(str)
    """G-Code-Text, der in der Simulation geprüft werden soll."""

    def __init__(
        self,
        model: OperationsModel,
        machine: Callable[[], Machine],
        project_name: Callable[[], str],
        last_dir: Callable[[], str] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.model = model
        self.machine = machine
        self.project_name = project_name
        self.last_dir = last_dir or (lambda: str(Path.home()))
        self.text = ""
        self.post: Post | None = None
        self.stale = True

        self.name_edit = QLineEdit()
        self.name_edit.setObjectName("gc_name")
        self.post_label = QLabel()
        self.post_label.setObjectName("gc_post")
        form = QFormLayout()
        form.addRow(texts.GC_PROGRAM_NAME, self.name_edit)
        form.addRow(texts.GC_POST, self.post_label)

        self.generate_button = QPushButton(texts.GC_GENERATE)
        self.generate_button.setObjectName("gc_generate")
        self.generate_button.clicked.connect(self.generate)
        self.save_button = QPushButton(texts.GC_SAVE)
        self.save_button.setObjectName("gc_save")
        self.save_button.clicked.connect(self.save_as)
        self.sim_button = QPushButton(texts.GC_SIMULATE)
        self.sim_button.setObjectName("gc_simulate")
        self.sim_button.clicked.connect(self._simulate)
        buttons = QHBoxLayout()
        for b in (self.generate_button, self.save_button, self.sim_button):
            buttons.addWidget(b)
        buttons.addStretch(1)

        self.info = QLabel()
        self.info.setObjectName("gc_info")
        self.info.setWordWrap(True)
        self.hints = QListWidget()
        self.hints.setObjectName("gc_hints")
        self.hints.setWordWrap(True)
        hint_box = QGroupBox(texts.GC_HINTS)
        QVBoxLayout(hint_box).addWidget(self.hints)

        left = QVBoxLayout()
        left.addLayout(form)
        left.addLayout(buttons)
        left.addWidget(self.info)
        left.addWidget(hint_box, 1)
        safety = QLabel(texts.SIM_SAFETY)
        safety.setWordWrap(True)
        safety.setStyleSheet("color: #8a5a00;")
        left.addWidget(safety)
        left_widget = QWidget()
        left_widget.setLayout(left)
        left_widget.setMaximumWidth(420)

        self.editor = QPlainTextEdit()
        self.editor.setObjectName("gc_text")
        self.editor.setReadOnly(True)
        font = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
        font.setStyleHint(QFont.StyleHint.Monospace)
        self.editor.setFont(font)
        self.editor.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)

        layout = QHBoxLayout(self)
        layout.addWidget(left_widget)
        layout.addWidget(self.editor, 1)
        self._update_buttons()

    # ------------------------------------------------------------------------
    def mark_stale(self) -> None:
        """Bearbeitungen geändert: beim nächsten Anzeigen neu erzeugen."""
        self.stale = True
        if self.text:
            self.info.setText(texts.GC_STALE)

    def reset(self) -> None:
        """Anderes Projekt: Programmname und G-Code des vorigen vergessen."""
        self.name_edit.clear()
        self.text = ""
        self.editor.clear()
        self.info.clear()
        self.hints.clear()
        self.stale = True
        self._update_buttons()

    def _simulate(self) -> None:
        self.refresh_if_stale()
        if self.text:
            self.simulate_requested.emit(self.text)

    def refresh_if_stale(self) -> None:
        if self.stale:
            self.generate()

    def generate(self) -> str:
        """G-Code neu erzeugen und anzeigen. Liefert den Text ('' wenn nichts da)."""
        if not self.name_edit.text().strip():
            self.name_edit.setText(self.project_name())
        machine = self.machine()
        hints: list[str] = []
        missing = machine.missing()
        if missing:
            hints.append(texts.GC_MACHINE_MISSING.format(fields=", ".join(missing)))
        paths = self.model.program_paths()
        self.stale = False  # erst jetzt: Das Nachrechnen selbst meldet „geändert“
        for op in self.model.ops:
            if op.enabled:
                for w in self.model.warnings(op):
                    hints.append(texts.GC_OP_WARNING.format(name=op.name, text=w))
        self.text = ""
        try:
            self.post = load_post(machine.postprocessor)
            self.post_label.setText(self.post.name)
            if paths:
                tools = dict(self.model.store.tools)
                self.text = generate(self.name_edit.text(), paths, machine, tools)
        except PostError as exc:
            hints.insert(0, texts.GC_POST_ERROR.format(error=exc))
            self.post_label.setText(machine.postprocessor)
        self.editor.setPlainText(self.text)
        if not paths:
            self.info.setText(texts.GC_NO_OPS)
        elif self.text:
            rt = runtime(read_gcode(self.text), machine)
            self.info.setText(texts.GC_INFO.format(
                lines=len(self.text.splitlines()), ops=len(paths), time=format_duration(rt.seconds)
            ))
        self.hints.clear()
        self.hints.addItems(hints or [texts.GC_HINTS_NONE])
        self._update_buttons()
        return self.text

    def _update_buttons(self) -> None:
        self.save_button.setEnabled(bool(self.text))
        self.sim_button.setEnabled(bool(self.text))

    def default_path(self) -> Path:
        ext = self.post.extension if self.post else ".anc"
        return Path(self.last_dir()) / (safe_file_name(self.name_edit.text()) + ext)

    def save_as(self) -> None:
        self.refresh_if_stale()  # nie einen veralteten Stand an die Maschine geben
        if not self.text or self.post is None:
            return
        name, _ = QFileDialog.getSaveFileName(
            self, texts.GC_SAVE, str(self.default_path()),
            texts.GC_SAVE_FILTER.format(ext=self.post.extension),
        )
        if name:
            self.save_to(Path(name))

    def save_to(self, path: Path) -> bool:
        if self.post is None:
            return False
        if not path.suffix:
            path = path.with_suffix(self.post.extension)
        try:
            save_gcode(path, self.text, self.post)
        except OSError as exc:
            self.message.emit(texts.GC_SAVE_FAILED.format(error=exc))
            return False
        self.message.emit(texts.GC_SAVED.format(path=path))
        return True
