"""Tastenbelegung (M3.2): Standard wie in alphaCAM, änderbar und gespeichert.

Die Belegung liegt in den Einstellungen unter ``shortcuts/<name>`` als Text
(z. B. ``F6``), damit sie auf Windows und Linux gleich aussieht.
"""

from __future__ import annotations

from PySide6.QtCore import QSettings
from PySide6.QtGui import QAction, QKeySequence

from openmill.ui import texts

DEFAULT_KEYS: dict[str, str] = {
    "auto": "F2",
    "ortho": "F3",
    "grid": "F5",
    "end": "F6",
    "middle": "F7",
    "center": "F8",
    "intersection": "F9",
    "tangent": "F10",
    "perpendicular": "F11",
    "parallel": "F12",
    "on_entity": "",
    "distance": "",
}
"""Standardbelegung der Fangfunktionen (alphaCAM)."""

_PREFIX = "shortcuts/"


def label(name: str) -> str:
    """Anzeigename einer Funktion."""
    return texts.SNAP_NAMES.get(name, name)


def load_keys(settings: QSettings) -> dict[str, str]:
    """Belegung aus den Einstellungen; fehlende Einträge = Standard."""
    keys = dict(DEFAULT_KEYS)
    for name in DEFAULT_KEYS:
        value = settings.value(_PREFIX + name)
        if isinstance(value, str):
            keys[name] = value
    return keys


def save_keys(settings: QSettings, keys: dict[str, str]) -> None:
    """Belegung speichern."""
    for name, key in keys.items():
        settings.setValue(_PREFIX + name, key)
    settings.sync()


def duplicates(keys: dict[str, str]) -> dict[str, list[str]]:
    """Tasten, die mehreren Funktionen zugeordnet sind."""
    used: dict[str, list[str]] = {}
    for name, key in keys.items():
        if key:
            used.setdefault(key, []).append(name)
    return {k: v for k, v in used.items() if len(v) > 1}


def apply_keys(actions: dict[str, QAction], keys: dict[str, str]) -> None:
    """Tasten an die Aktionen hängen und im Tooltip anzeigen."""
    for name, action in actions.items():
        key = keys.get(name, "")
        action.setShortcut(QKeySequence(key))
        tip = texts.SNAP_TIPS.get(name, "")
        action.setToolTip(f"{label(name)} ({key})\n{tip}" if key else f"{label(name)}\n{tip}")
