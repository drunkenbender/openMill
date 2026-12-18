"""Erzeugt das mitgelieferte Beispielprojekt neu.

``python packaging/make_example.py`` schreibt
``src/openmill/data/examples/Beispiel_Shadowboard.omp``.

Werkzeugtafel (Shadowboard) 420 × 300 × 35 mm, Nullpunkt oben links:
Taschen mit T01 (10 mm, 0,5 mm Aufmaß), danach Schlichten der Wände mit T02
(6 mm) – derselbe Ablauf wie in der Abnahme (M9.3).
"""

from __future__ import annotations

from pathlib import Path

from openmill.cam.operations import Operation
from openmill.cam.stock import Stock
from openmill.core.construct import rectangle
from openmill.core.entities import Circle
from openmill.core.vec import Vec2
from openmill.io.project_file import Project, save_project

TARGET = (
    Path(__file__).resolve().parent.parent
    / "src/openmill/data/examples/Beispiel_Shadowboard.omp"
)


def make() -> Project:
    p = Project(name="Beispiel Shadowboard",
                stock=Stock(size=(420.0, 300.0, 35.0), origin="top_left", material="MDF"))
    layer = p.document.layers[0].id
    shapes = [
        # Schraubenschlüssel, Feile, Hammerstiel als lange abgerundete Schlitze
        rectangle(Vec2(30, -40), Vec2(250, -70), layer, radius=15),
        rectangle(Vec2(30, -95), Vec2(280, -120), layer, radius=12.5),
        rectangle(Vec2(30, -145), Vec2(300, -185), layer, radius=8),
        # Messschieber
        rectangle(Vec2(30, -215), Vec2(270, -265), layer, radius=5),
    ]
    circles = [
        Circle("nuss1", layer, Vec2(345, -60), 22.0),
        Circle("nuss2", layer, Vec2(345, -130), 17.0),
        Circle("nuss3", layer, Vec2(345, -190), 12.0),
        Circle("nuss4", layer, Vec2(345, -245), 15.0),
    ]
    ids: list[str] = []
    for e in [*shapes, *circles]:
        p.document.add(e)
        ids.append(e.id)
    geometry = tuple(ids)
    p.operations = [
        Operation("tasche", "Taschen vorfräsen", type="pocket", tool="T01", geometry=geometry,
                  depth=-15, stepdown=7.5, stock_to_leave=0.5),
        Operation("schlichten", "Wände schlichten", type="profile", tool="T02",
                  geometry=geometry, depth=-15, stepdown=7.5, side="inside"),
    ]
    return p


if __name__ == "__main__":
    save_project(TARGET, make())
    print(f"{TARGET} geschrieben.")
