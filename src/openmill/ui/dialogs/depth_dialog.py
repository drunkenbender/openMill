"""Kleines Fenster: Tiefe (Z-Ausdehnung) für Geometrien eingeben (Erik 25.12.2026)."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from openmill.ui import texts


class DepthDialog(QDialog):
    """Tiefe in mm abfragen (0 = keine Tiefe)."""

    def __init__(self, value: float, count: int, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(texts.DEPTH_TITLE)
        self.spin = QDoubleSpinBox()
        self.spin.setObjectName("depth_value")
        self.spin.setDecimals(2)
        self.spin.setRange(0.0, 1000.0)
        self.spin.setSuffix(" mm")
        self.spin.setValue(value)
        self.spin.selectAll()
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(texts.DEPTH_LABEL.format(count=count)))
        layout.addWidget(self.spin)
        hint = QLabel(texts.PROP_DEPTH_TIP)
        hint.setWordWrap(True)
        hint.setStyleSheet("color: #6b7280")
        layout.addWidget(hint)
        layout.addWidget(buttons)

    def value(self) -> float:
        return self.spin.value()
