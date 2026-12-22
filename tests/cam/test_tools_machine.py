"""M6: Werkzeuge, Schnittdaten, Materialtabelle, Maschine, Rohteil."""

import json
from dataclasses import replace
from pathlib import Path

import pytest

from openmill.cam.datafiles import (
    LEGACY_DEFAULTS,
    DataFileError,
    default_data_dir,
    ensure_user_data,
)
from openmill.cam.machine import Machine, load_machine, load_machines, save_machine
from openmill.cam.stock import Stock, stock_rect
from openmill.cam.tools import (
    Material,
    Tool,
    compute_cutting,
    cutting_data,
    delete_tool,
    find_material,
    load_materials,
    load_tools,
    renumber,
    save_materials,
    save_tool,
    tool_from_dict,
    tool_to_dict,
)
from openmill.core.vec import Vec2

T10 = Tool(diameter=10.0, flutes=3, feed_per_tooth=0.049)
VC100 = Material("Test", cutting_speed=100.0, plunge_factor=0.5)


def test_cutting_data_from_spec() -> None:
    rpm, feed_xy, feed_z = cutting_data(T10, VC100)
    assert rpm == 3183
    assert feed_xy == 468
    assert feed_z == 234


def test_tool_cutting_speed_wins_over_material() -> None:
    rpm, _, _ = cutting_data(replace(T10, cutting_speed=200.0), VC100)
    assert rpm == 6366


def test_rpm_limited_by_machine() -> None:
    mdf = Material("MDF", 350.0, 0.3)
    small = Tool(diameter=3.0, flutes=2, feed_per_tooth=0.03)  # n ≈ 37136
    c = compute_cutting(small, mdf, max_rpm=24000)
    assert c.limited
    assert c.rpm == 24000
    assert c.feed_xy == round(0.03 * 2 * 24000)
    assert not compute_cutting(small, mdf, max_rpm=0).limited  # Maschine unbekannt


def test_fixed_values() -> None:
    fixed = replace(T10, feed_mode="fixed", rpm=11000.0, feed_xy=1640.0, feed_z=500.0)
    assert cutting_data(fixed, VC100) == (11000.0, 1640.0, 500.0)
    c = compute_cutting(fixed, VC100, max_rpm=5500)
    assert (c.rpm, c.feed_xy, c.feed_z, c.limited) == (5500, 820, 250, True)


def test_tool_problems() -> None:
    assert Tool().problems() == []
    assert Tool(diameter=0).problems()
    assert Tool(flute_length=100, length=50).problems()
    assert Tool(type="bull", corner_radius=0).problems()
    assert Tool(feed_mode="fixed").problems()


def test_tool_roundtrip_and_spec_file(tmp_path: Path) -> None:
    spec = json.loads((default_data_dir() / "tools" / "T01.json").read_text("utf-8"))
    t = tool_from_dict(spec)
    assert (t.id, t.diameter, t.flutes, t.feed_per_tooth) == ("T01", 10.0, 3, 0.049)
    assert t.cutting_speed is None
    save_tool(tmp_path, t)
    loaded, errors = load_tools(tmp_path)
    assert errors == [] and loaded == {"T01": t}
    assert tool_from_dict(tool_to_dict(t)) == t
    moved = renumber(t, 7)
    assert moved.id == "T07"
    delete_tool(tmp_path, "T01")
    assert load_tools(tmp_path)[0] == {}


def test_broken_files_are_reported(tmp_path: Path) -> None:
    (tmp_path / "T05.json").write_text("{ kaputt", encoding="utf-8")
    (tmp_path / "T06.json").write_text('{"format_version": 1, "type": "laser"}', "utf-8")
    tools, errors = load_tools(tmp_path)
    assert tools == {} and len(errors) == 2
    with pytest.raises(DataFileError):
        tool_from_dict({"format_version": 99})


def test_materials(tmp_path: Path) -> None:
    materials = load_materials(default_data_dir() / "materials.json")
    mdf = find_material(materials, "mdf")
    assert mdf is not None and mdf.cutting_speed > 0
    path = tmp_path / "materials.json"
    save_materials(path, [*materials, VC100])
    assert load_materials(path)[-1] == VC100


def test_machine_file(tmp_path: Path) -> None:
    m = load_machine(default_data_dir() / "machines" / "haas.json")
    assert m.id == "haas"
    # AL1290 der Werkstatt (Eriks cncGraF-Einstellungen); Drehzahl noch offen
    assert m.name.startswith("HAASE AL1290") and m.travel_x == (0, 1270)
    assert m.travel_z == (-124, 0) and m.max_feed == 6000
    assert m.missing() == ["Höchstdrehzahl"]
    filled = replace(m, travel_x=(0, 1000), travel_y=(0, 500), travel_z=(-300, 0),
                     max_rpm=24000, max_feed=15000, rapid_feed=30000)
    assert filled.missing() == []
    save_machine(tmp_path, filled)
    machines, errors = load_machines(tmp_path)
    assert errors == [] and machines["haas"] == filled
    # gespeicherte Datei hat das Format der Spezifikation
    data = json.loads((tmp_path / "haas.json").read_text("utf-8"))
    assert data["travel"]["x"] == [0, 1000] and data["tool_changer"]["command"] == "T{n} M06"
    assert Machine().missing()


def test_user_data_is_seeded_once(tmp_path: Path) -> None:
    ensure_user_data(tmp_path)
    assert (tmp_path / "tools" / "T01.json").exists()
    assert (tmp_path / "machines" / "haas.json").exists()
    assert (tmp_path / "materials.json").exists()
    (tmp_path / "tools" / "T01.json").unlink()  # Benutzer löscht ein Werkzeug
    ensure_user_data(tmp_path)
    assert not (tmp_path / "tools" / "T01.json").exists()


@pytest.mark.parametrize(
    ("origin", "lo", "hi"),
    [
        ("top_left", Vec2(0, -300), Vec2(420, 0)),
        ("bottom_left", Vec2(0, 0), Vec2(420, 300)),
        ("top_right", Vec2(-420, -300), Vec2(0, 0)),
        ("bottom_right", Vec2(-420, 0), Vec2(0, 300)),
        ("center", Vec2(-210, -150), Vec2(210, 150)),
    ],
)
def test_stock_rect(origin: str, lo: Vec2, hi: Vec2) -> None:
    stock = Stock(size=(420, 300, 35), origin=origin)
    assert stock_rect(stock) == (lo, hi)
    assert stock.bottom_z == -35


def test_untouched_old_defaults_are_updated(tmp_path: Path) -> None:
    """M8: Vorgaben aus M6 (T1 D1, haas.j2), nie geändert → neue Vorgaben (T1 D10)."""
    ensure_user_data(tmp_path)
    for rel, old in LEGACY_DEFAULTS.items():
        data = json.loads((default_data_dir() / rel).read_text(encoding="utf-8"))
        (tmp_path / rel).write_text(json.dumps({**data, **old}), encoding="utf-8")
    changed = json.loads((tmp_path / "tools/T02.json").read_text(encoding="utf-8"))
    changed["name"] = "eigener Name"
    (tmp_path / "tools/T02.json").write_text(json.dumps(changed), encoding="utf-8")
    ensure_user_data(tmp_path)
    t1 = json.loads((tmp_path / "tools/T01.json").read_text(encoding="utf-8"))
    t2 = json.loads((tmp_path / "tools/T02.json").read_text(encoding="utf-8"))
    haas = json.loads((tmp_path / "machines/haas.json").read_text(encoding="utf-8"))
    assert t1["offset_number"] == 10 and t1["coolant"] == "flood"
    assert t2["offset_number"] == 2 and t2["name"] == "eigener Name"  # geändert → bleibt
    assert haas["postprocessor"] == "haas_alphacam.j2"


def test_placeholder_machine_and_materials_are_updated(tmp_path: Path) -> None:
    """Bis 0.9.3 kopierte Platzhalter werden ersetzt, selbst eingetragene Werte bleiben."""
    from openmill.cam.datafiles import LEGACY_FILES

    for key, olds in LEGACY_FILES.items():
        target = tmp_path / key
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(olds[0]), "utf-8")
    own = tmp_path / "machines" / "eigene.json"
    ensure_user_data(tmp_path)
    assert load_machine(tmp_path / "machines" / "haas.json").max_feed == 6000
    assert "Schaumstoff" in load_materials(tmp_path / "materials.json")[0].name
    assert not own.exists()
    changed = dict(LEGACY_FILES["machines/haas.json"][0], max_feed=5000)
    (tmp_path / "machines" / "haas.json").write_text(json.dumps(changed), "utf-8")
    ensure_user_data(tmp_path)
    assert load_machine(tmp_path / "machines" / "haas.json").max_feed == 5000
