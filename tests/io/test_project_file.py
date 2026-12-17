"""M1.5: Projektdatei lesen und schreiben."""

import json
from pathlib import Path

import pytest

from openmill.core.entities import Arc, Circle, Line, Polyline
from openmill.core.vec import Vec2
from openmill.io.project_file import (
    BackgroundImage,
    Project,
    ProjectFileError,
    load_project,
    save_project,
)

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "beispiel.omp"


def test_load_example_from_spec() -> None:
    project = load_project(FIXTURE)
    assert project.name == "Shadowboard DDA-Tools"
    assert project.stock.size == (420, 300, 35)
    kinds = [type(e) for e in project.document.entities]
    assert kinds == [Line, Arc, Circle, Polyline]
    assert len(project.operations) == 2
    assert project.document.layer("L2").construction
    assert project.background_image == BackgroundImage("foto.jpg", 0.2, (0, 0), 0, False)


def test_round_trip_is_byte_identical(tmp_path: Path) -> None:
    first = tmp_path / "eins.omp"
    second = tmp_path / "zwei.omp"
    save_project(first, load_project(FIXTURE))
    save_project(second, load_project(first))
    assert first.read_bytes() == second.read_bytes()
    assert b"\r\n" not in first.read_bytes()


def test_round_trip_keeps_geometry_and_operations(tmp_path: Path) -> None:
    original = load_project(FIXTURE)
    path = tmp_path / "p.omp"
    save_project(path, original)
    again = load_project(path)
    assert again.document.entities == original.document.entities
    assert again.document.layers == original.document.layers
    assert again.operations == original.operations
    assert "Gabelschlüssel" in path.read_text(encoding="utf-8")  # Umlaute bleiben lesbar


def test_saved_file_is_readable_json_with_compact_points(tmp_path: Path) -> None:
    project = Project(name="Test")
    project.document.add(Line("a", "L1", Vec2(1.5, -2), Vec2(3, 4)))
    path = tmp_path / "t.omp"
    save_project(path, project)
    text = path.read_text(encoding="utf-8")
    assert '"p1": [1.5, -2]' in text
    assert json.loads(text)["format_version"] == 1


def test_newer_format_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "neu.omp"
    path.write_text('{"format_version": 99}', encoding="utf-8")
    with pytest.raises(ProjectFileError, match="aktualisieren"):
        load_project(path)


def test_broken_json_has_german_message(tmp_path: Path) -> None:
    path = tmp_path / "kaputt.omp"
    path.write_text("{ nicht json", encoding="utf-8")
    with pytest.raises(ProjectFileError, match="kein gültiges JSON"):
        load_project(path)


def test_unknown_layer_rejected(tmp_path: Path) -> None:
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    data["entities"][0]["layer"] = "X9"
    path = tmp_path / "x.omp"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ProjectFileError, match="X9"):
        load_project(path)
