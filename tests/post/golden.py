"""Golden-File-Test (M8.1): Beispielprojekt → G-Code.

``python tests/post/golden.py`` schreibt ``tests/fixtures/square_pocket.omp``
und ``tests/fixtures/square_pocket.anc`` neu. Danach die Änderung im
G-Code von Hand prüfen, bevor sie eingecheckt wird!
"""

from __future__ import annotations

from pathlib import Path

from openmill.cam.compute import compute_operation
from openmill.cam.datafiles import default_data_dir
from openmill.cam.machine import Machine
from openmill.cam.operations import Operation
from openmill.cam.stock import Stock
from openmill.cam.toolpath import Toolpath
from openmill.cam.tools import Tool, load_tools
from openmill.core.construct import rectangle
from openmill.core.entities import Circle
from openmill.core.vec import Vec2
from openmill.io.project_file import Project, load_project, save_project
from openmill.post.postprocessor import generate

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures"
PROJECT = FIXTURES / "square_pocket.omp"
GOLDEN = FIXTURES / "square_pocket.anc"


def default_tools() -> dict[str, Tool]:
    tools, errors = load_tools(default_data_dir() / "tools")
    assert not errors
    return tools


def make_project() -> Project:
    """Quadrat 50 mm als Tasche (T01), außen als Kontur (T02), Bohrung Ø12 als Tasche."""
    p = Project(name="Quadrat", stock=Stock(size=(100.0, 100.0, 20.0), origin="bottom_left"))
    layer = p.document.layers[0].id
    sq = rectangle(Vec2(25, 25), Vec2(75, 75), layer)
    hole = Circle("kreis", layer, Vec2(12, 88), 6.0)
    p.document.add(sq)
    p.document.add(hole)
    p.operations = [
        Operation("op1", "Tasche", type="pocket", tool="T01", geometry=(sq.id,),
                  depth=-6, stepdown=6),
        Operation("op2", "Bohrung", type="pocket", tool="T02", geometry=(hole.id,),
                  depth=-4, stepdown=4),
        Operation("op3", "Kontur", type="profile", tool="T02", geometry=(sq.id,),
                  depth=-6, stepdown=3, side="inside"),
    ]
    return p


def program(project: Project) -> str:
    tools = default_tools()
    paths: list[Toolpath] = [
        compute_operation(op, project.document, tools[op.tool], project.stock)
        for op in project.operations
    ]
    return generate("QUADRAT", paths, Machine(), tools)


if __name__ == "__main__":
    save_project(PROJECT, make_project())
    GOLDEN.write_text(program(load_project(PROJECT)), encoding="ascii", newline="\r\n")
    print(f"{PROJECT.name} und {GOLDEN.name} geschrieben.")
