"""Erzeugt die DXF-Testdateien neu: ``python tests/fixtures/make_fixtures.py``.

Die erzeugten Dateien liegen im Repository; dieses Skript dokumentiert nur,
wie sie entstanden sind.
"""

from pathlib import Path

import ezdxf

HERE = Path(__file__).resolve().parent

# Stützpunkte des Test-Splines (auch in tests/io/test_dxf_io.py benutzt)
SPLINE_FIT_POINTS = [(0, 0), (20, 15), (40, -5), (60, 10), (80, 0)]


def make_all_entities() -> None:
    """Je ein Element pro unterstütztem Typ, jedes auf eigener Ebene."""
    doc = ezdxf.new("R2010", setup=False)
    doc.header["$INSUNITS"] = 4
    msp = doc.modelspace()
    msp.add_line((0, 0), (100, 0), dxfattribs={"layer": "LINIE"})
    msp.add_arc((100, 20), 20, 270, 90, dxfattribs={"layer": "BOGEN"})
    msp.add_circle((50, 50), 10, dxfattribs={"layer": "KREIS"})
    msp.add_lwpolyline(
        [(0, 0, 0), (40, 0, 0.41421356), (40, 40, 0)],
        format="xyb",
        close=True,
        dxfattribs={"layer": "POLY"},
    )
    msp.add_spline(fit_points=SPLINE_FIT_POINTS, dxfattribs={"layer": "SPLINE"})
    msp.add_text("wird übersprungen", dxfattribs={"layer": "TEXT"})
    doc.saveas(HERE / "alle_elemente.dxf")


if __name__ == "__main__":
    make_all_entities()
