"""M0.1: Platzhaltertest – das Paket lässt sich importieren."""

import importlib


def test_import() -> None:
    mod = importlib.import_module("openmill")
    assert mod.APP_NAME == "OpenMill"
    assert mod.__version__


def test_core_has_no_qt_import() -> None:
    """Der Kern darf Qt nicht importieren (Spezifikation, Qualitätsregeln)."""
    from pathlib import Path

    root = Path(__file__).resolve().parents[1] / "src" / "openmill"
    for package in ("core", "cam", "post", "sim", "io", "image"):
        for path in (root / package).rglob("*.py"):
            text = path.read_text(encoding="utf-8")
            assert "PySide6" not in text, f"Qt-Import in {path}"
            assert "PyQt" not in text, f"Qt-Import in {path}"
