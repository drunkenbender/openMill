"""M1.6: DXF-Import und -Export."""

import math
from pathlib import Path

import ezdxf
import pytest

from openmill.core.entities import (
    Arc,
    Circle,
    Entity,
    Line,
    Polyline,
    distance_to,
    length,
    point_at,
)
from openmill.core.vec import Vec2
from openmill.io.dxf_io import DxfError, export_dxf, import_dxf, read_dxf

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
ALL = FIXTURES / "alle_elemente.dxf"


def by_layer(entities: list[Entity]) -> dict[str, Entity]:
    return {e.layer: e for e in entities}


def test_import_each_type() -> None:
    result = read_dxf(ALL)
    ents = by_layer(result.entities)
    assert set(ents) == {"LINIE", "BOGEN", "KREIS", "POLY", "SPLINE"}

    line = ents["LINIE"]
    assert isinstance(line, Line)
    assert line.p1 == Vec2(0, 0) and line.p2 == Vec2(100, 0)

    arc = ents["BOGEN"]
    assert isinstance(arc, Arc)
    assert arc.center == Vec2(100, 20) and arc.radius == 20
    assert arc.sweep == pytest.approx(180)

    circle = ents["KREIS"]
    assert isinstance(circle, Circle) and circle.radius == 10

    poly = ents["POLY"]
    assert isinstance(poly, Polyline) and poly.closed
    assert poly.vertices[1][1] == pytest.approx(0.41421356)

    # Text wird übersprungen und gemeldet
    assert any("TEXT" in w for w in result.warnings)


def test_spline_becomes_arcs_within_tolerance() -> None:
    spline = by_layer(import_dxf(ALL))["SPLINE"]
    assert isinstance(spline, Polyline)
    # Vergleich gegen die echte Kurve: 2000 Punkte, Abweichung ≤ 0,01 mm
    doc = ezdxf.readfile(ALL)
    curve = next(e for e in doc.modelspace() if e.dxftype() == "SPLINE").construction_tool()
    params = [curve.max_t * i / 2000 for i in range(2001)]
    worst = max(distance_to(spline, Vec2(p.x, p.y)) for p in curve.points(params))
    assert worst <= 0.01
    # und umgekehrt: Punkte der Polylinie liegen auf der Kurve
    flat = [(Vec2(p.x, p.y), 0.0) for p in curve.flattening(0.0005)]
    reference = Polyline("ref", "0", tuple(flat), closed=False)
    worst_back = max(distance_to(reference, point_at(spline, i / 1000)) for i in range(1001))
    assert worst_back <= 0.01 + 0.0005
    # wenige Bögen statt vieler kleiner Linien
    assert len(spline.vertices) < 40
    assert any(abs(b) > 1e-6 for _, b in spline.vertices)


def test_export_and_reimport_same_geometry(tmp_path: Path) -> None:
    original = import_dxf(ALL)
    out = tmp_path / "export.dxf"
    export_dxf(out, original)
    again = import_dxf(out)
    assert len(again) == len(original)
    for a, b in zip(original, again, strict=True):
        assert type(a) is type(b)
        assert a.layer == b.layer
        assert length(a) == pytest.approx(length(b), abs=0.001)
        for t in (0.0, 0.25, 0.5, 0.75, 1.0):
            assert point_at(a, t).almost_equal(point_at(b, t), 0.001)


def test_clockwise_arc_export(tmp_path: Path) -> None:
    arc = Arc("a", "0", Vec2(0, 0), 10, 90, 0, ccw=False)
    out = tmp_path / "uz.dxf"
    export_dxf(out, [arc])
    (back,) = import_dxf(out)
    assert isinstance(back, Arc)
    assert back.sweep == pytest.approx(90)
    assert point_at(back, 0.5).almost_equal(point_at(arc, 0.5))


def test_mirrored_arc_extrusion(tmp_path: Path) -> None:
    doc = ezdxf.new("R2010")
    # Bogen in gespiegeltem Koordinatensystem: OCS-Mitte (10,0) liegt in Weltkoordinaten bei (-10,0)
    doc.modelspace().add_arc((10, 0), 5, 0, 90, dxfattribs={"extrusion": (0, 0, -1)})
    path = tmp_path / "spiegel.dxf"
    doc.saveas(path)
    (arc,) = import_dxf(path)
    assert isinstance(arc, Arc)
    assert arc.center.almost_equal(Vec2(-10, 0))
    # OCS-Punkt bei 0° = (15,0) -> Welt (-15,0); bei 90° = (10,5) -> Welt (-10,5)
    ends = {arc.start_point, arc.end_point}
    assert any(p.almost_equal(Vec2(-15, 0)) for p in ends)
    assert any(p.almost_equal(Vec2(-10, 5)) for p in ends)
    assert point_at(arc, 0.5).almost_equal(
        Vec2(-10 - 5 * math.cos(math.radians(45)), 5 * 0.7071067811865476)
    )


def test_insert_blocks_are_exploded(tmp_path: Path) -> None:
    doc = ezdxf.new("R2010")
    block = doc.blocks.new("LOCH")
    block.add_circle((0, 0), 3)
    doc.modelspace().add_blockref("LOCH", (50, 20))
    path = tmp_path / "block.dxf"
    doc.saveas(path)
    (circle,) = import_dxf(path)
    assert isinstance(circle, Circle)
    assert circle.center.almost_equal(Vec2(50, 20))


def test_inch_drawing_is_converted(tmp_path: Path) -> None:
    doc = ezdxf.new("R2010")
    doc.header["$INSUNITS"] = 1
    doc.modelspace().add_line((0, 0), (1, 0))
    path = tmp_path / "zoll.dxf"
    doc.saveas(path)
    result = read_dxf(path)
    assert length(result.entities[0]) == pytest.approx(25.4)
    assert any("Zoll" in w for w in result.warnings)


def test_not_a_dxf(tmp_path: Path) -> None:
    path = tmp_path / "kaputt.dxf"
    path.write_text("das ist kein dxf", encoding="utf-8")
    with pytest.raises(DxfError):
        import_dxf(path)
