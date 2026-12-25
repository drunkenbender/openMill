"""Fräs-Vorlagen (wie die alphaCAM-Styles „Wkz-Matten“)."""

from pathlib import Path

import pytest

from openmill.cam.datafiles import DataFileError, default_data_dir
from openmill.cam.operations import Operation
from openmill.cam.templates import (
    Template,
    TemplateStep,
    apply_template,
    find_tool,
    load_templates,
    save_templates,
    template_from_ops,
)
from openmill.cam.tools import Tool


def tools() -> list[Tool]:
    return [
        Tool(id="T01", number=1, name="10mm", diameter=10.0, max_stepdown=50.0),
        Tool(id="T02", number=2, name="6mm", diameter=6.0, max_stepdown=12.0),
        Tool(id="T07", number=7, name="6mm alt", diameter=6.0),
    ]


def ids() -> object:
    n = iter(range(100))
    return lambda: f"id{next(n)}"


def test_default_templates_load() -> None:
    templates = load_templates(default_data_dir() / "templates.json")
    names = {t.name for t in templates}
    assert "Schlichten D06 T07" in names
    assert "Tasche D10 T05 AM0.5" in names
    assert not any(t.group == "Taschen komplett" for t in templates)  # Erik, Video 4
    pocket = next(t for t in templates if t.name == "Tasche D10 T20 AM0.5")
    assert [s.op.type for s in pocket.steps] == ["pocket"]
    assert pocket.steps[0].op.stock_to_leave == 0.5
    finish = next(t for t in templates if t.name == "Schlichten D06 T20")
    assert finish.steps[0].op.side == "inside"


def test_find_tool_by_diameter_prefers_lowest_number() -> None:
    found = find_tool(tools(), 6.0)
    assert found is not None and found.id == "T02"
    assert find_tool(tools(), 8.0) is None


def test_apply_sets_tool_geometry_and_caps_stepdown() -> None:
    step = TemplateStep(6.0, Operation(id="", name="Schlichten", type="profile",
                                       depth=-20.0, stepdown=20.0, side="inside"))
    missing_step = TemplateStep(3.0, Operation(id="", name="fehlt", depth=-5.0))
    ops, missing = apply_template(Template("x", "g", (step, missing_step)), ["a", "b"],
                                  tools(), ids())
    assert missing == [3.0]
    assert len(ops) == 1
    op = ops[0]
    assert op.tool == "T02" and op.geometry == ("a", "b") and op.id == "id0"
    assert op.stepdown == 12.0  # größte Zustellung des Werkzeugs
    assert op.problems() == []


def test_save_and_load_roundtrip(tmp_path: Path) -> None:
    op = Operation(id="x", name="Tasche", type="pocket", tool="T01", geometry=("g",),
                   depth=-7.0, stepdown=7.0, stock_to_leave=0.5)
    t = template_from_ops("Meine", "Eigene", [op], {t.id: t for t in tools()})
    assert t.steps[0].tool_diameter == 10.0 and t.steps[0].op.geometry == ()
    path = tmp_path / "templates.json"
    save_templates(path, [t])
    loaded = load_templates(path)
    assert loaded == [t]


def test_template_from_ops_needs_known_tool() -> None:
    op = Operation(id="x", name="T", tool="T99", geometry=("g",))
    with pytest.raises(DataFileError):
        template_from_ops("x", "g", [op], {})
