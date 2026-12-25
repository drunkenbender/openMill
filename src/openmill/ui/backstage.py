"""Reiter „Datei“: eigene Seite über die ganze Breite (wie Eriks Vorlage).

Links die Befehle (Neu, Öffnen, Speichern, Speichern unter, Drucken,
Druckvorschau, Info, Zuletzt verwendet, Hilfe, Optionen, Beenden), in der
Mitte die zuletzt verwendeten Dateien (anheftbar), rechts Vorschau und
Dateiinfo der Datei unter dem Mauszeiger. Ein Klick öffnet die Datei.

Die Liste steht in den Einstellungen (``files/recent``, ``files/pinned``).
"""

from __future__ import annotations

import datetime as dt
import os
from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QEvent, QObject, QSettings, QSize, Qt, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QSizePolicy,
    QStackedWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from openmill.io.project_file import Project, ProjectFileError, load_project
from openmill.ui import texts
from openmill.ui.canvas import Canvas
from openmill.ui.icons import icon

KEY_RECENT = "files/recent"
KEY_PINNED = "files/pinned"
MAX_RECENT = 12
PREVIEW = QSize(360, 260)


def _as_list(value: object) -> list[str]:
    if value is None or value == "":
        return []
    if isinstance(value, str):
        return [value]
    if isinstance(value, (list, tuple)):
        return [str(v) for v in value if v]
    return []


def recent_files(settings: QSettings) -> list[str]:
    """Zuletzt verwendete Dateien, angeheftete zuerst."""
    recent = _as_list(settings.value(KEY_RECENT))
    pins = set(pinned(settings))
    return [p for p in recent if p in pins] + [p for p in recent if p not in pins]


def pinned(settings: QSettings) -> list[str]:
    return _as_list(settings.value(KEY_PINNED))


def add_recent(settings: QSettings, path: Path, limit: int = MAX_RECENT) -> None:
    """Datei vorne in die Liste setzen (angeheftete bleiben immer drin)."""
    name = str(path)
    items = [p for p in _as_list(settings.value(KEY_RECENT)) if p != name]
    items.insert(0, name)
    pins = set(pinned(settings))
    keep: list[str] = []
    for p in items:
        if p in pins or len([k for k in keep if k not in pins]) < limit:
            keep.append(p)
    settings.setValue(KEY_RECENT, keep)


def set_pinned(settings: QSettings, path: str, on: bool) -> None:
    pins = [p for p in pinned(settings) if p != path]
    if on:
        pins.append(path)
    settings.setValue(KEY_PINNED, pins)


def render_preview(project: Project, size: QSize = PREVIEW) -> QPixmap:
    """Kleines Bild der Zeichnung (wie in der Zeichenfläche, ohne Raster)."""
    canvas = Canvas(project.document)
    canvas.resize(size)
    canvas.view.width = float(size.width())
    canvas.view.height = float(size.height())
    canvas.zoom_all()
    return canvas.grab()


class BackstagePage(QWidget):
    """Datei-Seite."""

    open_requested = Signal(str)
    """Datei aus der Liste angeklickt (Pfad)."""
    back_requested = Signal()

    def __init__(self, settings: QSettings, commands: dict[str, Callable[[], object]],
                 info: Callable[[], str], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("backstage")
        self._settings = settings
        self._info = info
        self._cache: dict[tuple[str, float], tuple[QPixmap, str]] = {}
        self._hovered: QListWidgetItem | None = None

        left = QFrame()
        left.setObjectName("backstage_menu")
        left.setFixedWidth(210)
        left.setAutoFillBackground(True)
        lcol = QVBoxLayout(left)
        lcol.setContentsMargins(6, 10, 6, 10)
        lcol.setSpacing(2)
        self.buttons: dict[str, QToolButton] = {}
        entries = [
            ("new", texts.BS_NEW, "new"), ("open", texts.BS_OPEN, "open"),
            ("save", texts.BS_SAVE, "save"), ("save_as", texts.BS_SAVE_AS, "save"),
            None,
            ("print", texts.BS_PRINT, "print"), ("preview", texts.BS_PREVIEW, "print_preview"),
            None,
            ("info", texts.BS_INFO, "info"), ("recent", texts.BS_RECENT, "recent"),
            ("help", texts.BS_HELP, "help"), ("options", texts.BS_OPTIONS, "settings"),
            None,
            ("quit", texts.BS_QUIT, "exit"),
        ]
        for entry in entries:
            if entry is None:
                line = QFrame()
                line.setFrameShape(QFrame.Shape.HLine)
                line.setFrameShadow(QFrame.Shadow.Sunken)
                lcol.addWidget(line)
                continue
            key, title, icon_key = entry
            b = QToolButton()
            b.setObjectName(f"bs_{key}")
            b.setText(title)
            b.setIcon(icon(icon_key))
            b.setIconSize(QSize(28, 28))
            b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            b.setAutoRaise(True)
            b.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            b.setMinimumHeight(40)
            font = b.font()
            font.setPointSizeF(font.pointSizeF() + 1.5)
            b.setFont(font)
            if key in ("info", "recent", "help"):
                b.clicked.connect(lambda _=False, k=key: self.show_panel(k))
            elif key in commands:
                b.clicked.connect(lambda _=False, k=key: commands[k]())
            lcol.addWidget(b)
            self.buttons[key] = b
        lcol.addStretch(1)
        back = QPushButton(texts.BS_BACK)
        back.setObjectName("bs_back")
        back.clicked.connect(self.back_requested.emit)
        lcol.addWidget(back)

        # Mitte: Zuletzt verwendet / Info / Hilfe
        self.stack = QStackedWidget()
        recent_page = QWidget()
        rcol = QVBoxLayout(recent_page)
        heading = QLabel(texts.BS_RECENT_TITLE)
        f = heading.font()
        f.setPointSizeF(f.pointSizeF() + 5)
        heading.setFont(f)
        rcol.addWidget(heading)
        self.recent_list = QListWidget()
        self.recent_list.setObjectName("bs_recent")
        self.recent_list.setMouseTracking(True)
        self.recent_list.setIconSize(QSize(20, 20))
        self.recent_list.itemEntered.connect(self._hover)
        self.recent_list.currentItemChanged.connect(lambda cur, _old: self._hover(cur))
        self.recent_list.itemClicked.connect(self._clicked)
        rcol.addWidget(self.recent_list, 1)
        self.empty_label = QLabel(texts.BS_RECENT_EMPTY)
        rcol.addWidget(self.empty_label)
        self.stack.addWidget(recent_page)
        self.info_label = QLabel()
        self.info_label.setObjectName("bs_info")
        self.info_label.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.info_label.setWordWrap(True)
        self.info_label.setMargin(16)
        self.stack.addWidget(self.info_label)
        help_page = QWidget()
        hcol = QVBoxLayout(help_page)
        self.help_label = QLabel()
        self.help_label.setWordWrap(True)
        self.help_label.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        hcol.addWidget(self.help_label)
        self.example_button = QPushButton(icon("project"), texts.BS_EXAMPLE)
        self.example_button.setObjectName("bs_example")
        if "example" in commands:
            self.example_button.clicked.connect(lambda: commands["example"]())
        hcol.addWidget(self.example_button, 0, Qt.AlignmentFlag.AlignLeft)
        hcol.addStretch(1)
        self.stack.addWidget(help_page)

        # Rechts: Vorschau + Dateiinfo
        right = QWidget()
        right.setFixedWidth(PREVIEW.width() + 24)
        pcol = QVBoxLayout(right)
        self.preview = QLabel(texts.BS_HOVER_HINT)
        self.preview.setObjectName("bs_preview")
        self.preview.setFixedSize(PREVIEW)
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setWordWrap(True)
        self.preview.setFrameShape(QFrame.Shape.StyledPanel)
        self.file_info = QLabel()
        self.file_info.setObjectName("bs_file_info")
        self.file_info.setWordWrap(True)
        self.file_info.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        pcol.addWidget(self.preview)
        pcol.addWidget(self.file_info, 1)

        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(left)
        row.addWidget(self.stack, 1)
        row.addWidget(right)

    # --- Inhalt ------------------------------------------------------------
    def refresh(self) -> None:
        """Liste neu aus den Einstellungen füllen."""
        self._hovered = None
        self.recent_list.clear()
        pins = set(pinned(self._settings))
        files = recent_files(self._settings)
        for path in files:
            p = Path(path)
            text = f"{p.name}    —    {p.parent}"
            if not p.exists():
                text += "  " + texts.BS_MISSING
            item = QListWidgetItem(icon("pin") if path in pins else icon("project"), text)
            item.setData(Qt.ItemDataRole.UserRole, path)
            item.setToolTip(path)
            self.recent_list.addItem(item)
            pin = QToolButton()
            pin.setObjectName("bs_pin")
            pin.setIcon(icon("pin"))
            pin.setCheckable(True)
            pin.setChecked(path in pins)
            pin.setAutoRaise(True)
            pin.setToolTip(texts.BS_PIN_TIP)
            pin.toggled.connect(lambda on, f=path: self.toggle_pin(f, on))
            holder = QWidget()
            # Die Zeile ist ganz von diesem Halter bedeckt: Ohne eigenen Filter
            # bekäme die Liste das Überfahren nur sporadisch mit (Erik 25.12.).
            holder.setMouseTracking(True)
            holder.setProperty("bs_path_row", self.recent_list.count() - 1)
            holder.installEventFilter(self)
            hrow = QHBoxLayout(holder)
            hrow.setContentsMargins(0, 0, 4, 0)
            hrow.addStretch(1)
            hrow.addWidget(pin)
            self.recent_list.setItemWidget(item, holder)
        self.empty_label.setVisible(not files)
        self.help_label.setText(self._help_text())
        if files:  # gleich eine Vorschau zeigen, nicht erst beim Überfahren
            self.recent_list.setCurrentRow(0)
            self._hover(self.recent_list.item(0))

    def _help_text(self) -> str:
        from openmill import __version__

        return texts.BS_HELP_TEXT.format(version=__version__)

    def toggle_pin(self, path: str, on: bool) -> None:
        set_pinned(self._settings, path, on)
        self.refresh()

    def show_panel(self, key: str) -> None:
        if key == "info":
            self.info_label.setText(self._info())
            self.stack.setCurrentIndex(1)
        elif key == "help":
            self.help_label.setText(self._help_text())
            self.stack.setCurrentIndex(2)
        else:
            self.refresh()
            self.stack.setCurrentIndex(0)

    def showEvent(self, event: object) -> None:  # Qt-Methodenname
        super().showEvent(event)  # type: ignore[arg-type]
        self.show_panel("recent")

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # Qt-Methodenname
        row = watched.property("bs_path_row") if isinstance(watched, QWidget) else None
        if row is not None and event.type() in (QEvent.Type.Enter, QEvent.Type.MouseMove):
            item = self.recent_list.item(int(row))
            if item is not None and item is not self._hovered:
                self._hover(item)
        return super().eventFilter(watched, event)

    def _clicked(self, item: QListWidgetItem) -> None:
        path = item.data(Qt.ItemDataRole.UserRole)
        if path:
            self.open_requested.emit(str(path))

    def _hover(self, item: QListWidgetItem | None) -> None:
        if item is None:
            return
        self._hovered = item
        path = str(item.data(Qt.ItemDataRole.UserRole))
        pm, info = self.describe(path)
        if pm.isNull():
            self.preview.setPixmap(QPixmap())
            self.preview.setText(texts.BS_MISSING)
        else:
            self.preview.setPixmap(pm)
        self.file_info.setText(info)

    def describe(self, path: str) -> tuple[QPixmap, str]:
        """Vorschau und Dateiinfo (zwischengespeichert, solange die Datei gleich bleibt)."""
        p = Path(path)
        try:
            st = p.stat()
        except OSError:
            return QPixmap(), f"<b>{p.name}</b><br>{p.parent}<br>{texts.BS_MISSING}"
        key = (path, st.st_mtime)
        if key in self._cache:
            return self._cache[key]
        try:
            project = load_project(p)
            pm = render_preview(project)
            entities, ops = len(project.document.entities), len(project.operations)
        except (OSError, ProjectFileError):
            pm, entities, ops = QPixmap(), 0, 0

        def stamp(t: float) -> str:
            return dt.datetime.fromtimestamp(t).strftime("%d.%m.%Y %H:%M")

        info = texts.BS_FILE_INFO.format(
            name=p.name, folder=p.parent, size=f"{st.st_size / 1024:.1f}".replace(".", ","),
            ro=texts.BS_NO if os.access(p, os.W_OK) else texts.BS_YES,
            mtime=stamp(st.st_mtime), ctime=stamp(st.st_ctime), entities=entities, ops=ops,
        )
        self._cache[key] = (pm, info)
        return pm, info
