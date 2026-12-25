"""Fehler aus der Code-Durchsicht für 0.9.15 (Eriks Review-Datei, 25.12.2026)."""

from __future__ import annotations

import json
import math
from pathlib import Path

import pytest

from openmill.cam.toolpath import ArcXY, PathBuilder
from openmill.core.edit import Affine2, transform
from openmill.core.entities import (
    Arc,
    Circle,
    Entity,
    Polyline,
    Segment,
    bbox,
    is_closed,
    segments_of,
)
from openmill.core.polygon import area, linearize
from openmill.core.vec import Vec2
from openmill.io.project_file import Project, ProjectFileError, load_project, save_project
from openmill.post.postprocessor import generate_moves, load_post


# --- G-Code: winziger Bogen darf kein Vollkreis werden -----------------------
@pytest.mark.parametrize("cw", [False, True])
def test_tiny_arc_is_not_written_as_full_circle(cw: bool) -> None:
    a = -4e-5 if cw else 4e-5
    b = PathBuilder()
    b.rapid(5, 0, -1)
    b.segment(Segment(Vec2(5, 0), Vec2(5 * math.cos(a), 5 * math.sin(a)), math.tan(a / 4)),
              -1, 500)
    b.feed(5, 20, -1, 500)
    text = "\n".join(generate_moves("X", b.moves, load_post()))
    assert "G02" not in text and "G03" not in text
    assert "G01 Y20" in text


def test_full_circle_is_still_two_halves() -> None:
    b = PathBuilder()
    b.rapid(5, 0, -1)
    b.add(ArcXY(5, 0, -1, -5, 0, False, 500))
    assert sum("G03" in line for line in generate_moves("X", b.moves, load_post())) == 2


# --- X und Y verschieden skalieren -------------------------------------------
def _off_ellipse(e: Entity, rx: float, ry: float) -> float:
    """Größte Abweichung von der Ellipse um 0/0 (ungefähr, in mm)."""
    return max(abs(math.hypot(p.x / rx, p.y / ry) - 1) * min(rx, ry)
               for p in linearize(e, 0.001))


def test_circle_scaled_differently_becomes_ellipse() -> None:
    e = transform(Circle("k", "L1", Vec2(0, 0), 10), Affine2.scale_xy(2, 1))
    assert isinstance(e, Polyline) and e.closed and e.id == "k"
    lo, hi = bbox(e)
    assert (hi.x - lo.x, hi.y - lo.y) == pytest.approx((40, 20), abs=0.03)
    assert area(e) == pytest.approx(math.pi * 20 * 10, rel=1e-3)
    assert _off_ellipse(e, 20, 10) < 0.02
    assert any(s.is_arc for s in segments_of(e))


def test_arc_scaled_differently_keeps_its_ends() -> None:
    m = Affine2.scale_xy(1, 3)
    arc = Arc("b", "L1", Vec2(0, 0), 10, 0, 90)
    e = transform(arc, m)
    assert isinstance(e, Polyline) and not is_closed(e)
    segs = segments_of(e)
    assert segs[0].start.almost_equal(m.apply(arc.start_point))
    assert segs[-1].end.almost_equal(m.apply(arc.end_point))
    assert _off_ellipse(e, 10, 30) < 0.02


@pytest.mark.parametrize("m", [Affine2.scale(2.5), Affine2.scale_xy(2, -2),
                               Affine2.rotate(33.3, Vec2(4, 5)),
                               Affine2.mirror(Vec2(1, 2), Vec2(7, 3))])
def test_circle_stays_circle(m: Affine2) -> None:
    assert isinstance(transform(Circle("k", "L1", Vec2(3, 4), 10), m), Circle)


# --- Projektdatei -------------------------------------------------------------
def test_failed_save_keeps_old_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "a.omp"
    save_project(path, Project(name="alt"))

    def broken(_fd: int) -> None:
        raise OSError("Platte voll")

    monkeypatch.setattr("openmill.io.project_file.os.fsync", broken)
    with pytest.raises(OSError):
        save_project(path, Project(name="neu"))
    assert load_project(path).name == "alt"
    assert [p.name for p in tmp_path.iterdir()] == ["a.omp"]


def test_save_works_when_rename_is_blocked(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "a.omp"

    def blocked(self: Path, _target: Path) -> None:
        raise PermissionError("OneDrive")

    monkeypatch.setattr(Path, "replace", blocked)
    save_project(path, Project(name="neu"))
    assert load_project(path).name == "neu"
    assert [p.name for p in tmp_path.iterdir()] == ["a.omp"]


@pytest.mark.parametrize("raw", [b"\xff\xfe\x00kaputt",
                                 json.dumps({"format_version": 1, "operations": 5}).encode()])
def test_broken_file_gives_german_message(tmp_path: Path, raw: bytes) -> None:
    path = tmp_path / "x.omp"
    path.write_bytes(raw)
    with pytest.raises(ProjectFileError):
        load_project(path)
