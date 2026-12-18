"""M8.1: Postprozessor im Format des alphaCAM-Programms der Werkstatt."""

import importlib.util
import os
from pathlib import Path

import pytest

from openmill.cam.machine import Machine
from openmill.cam.toolpath import (
    ArcXY,
    Comment,
    Coolant,
    Linear,
    Rapid,
    Spindle,
    ToolChange,
    Toolpath,
)
from openmill.io.project_file import load_project
from openmill.post.postprocessor import (
    MAX_LINE,
    PostError,
    available_posts,
    fmt,
    generate,
    generate_moves,
    load_post,
    save_gcode,
)
from openmill.sim.gcode_reader import parse

_spec = importlib.util.spec_from_file_location("golden", Path(__file__).with_name("golden.py"))
assert _spec is not None and _spec.loader is not None
golden = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(golden)

REFERENZ = Path(os.environ.get("OPENMILL_REFERENZ", "/mnt/project-files/referenz"))


def lines_of(moves: list, name: str = "P") -> list[str]:
    return generate_moves(name, moves, load_post())


@pytest.mark.parametrize(
    ("value", "text"),
    [(10.0, "10"), (-15.0, "-15"), (822.4813, "822.481"), (0.75, "0.75"),
     (-0.0001, "0"), (1000.0, "1000"), (-1.2996, "-1.3"), (3.0004, "3")],
)
def test_number_format(value: float, text: str) -> None:
    assert fmt(value, 3) == text


def test_start_tool_and_end_like_reference() -> None:
    """Aufbau wie im alphaCAM-Programm: N-Nummern, G53 G71, T D, M03 S, M08, …, M30."""
    moves = [
        Comment("Tasche"), ToolChange(1, 10), Spindle(11000), Coolant(True),
        Rapid(100.5, 40.25, 10), Rapid(100.5, 40.25, 3), Linear(100.5, 40.25, -15, 500),
        ArcXY(102.0, 38.75, -15, 0, -1.5, True, 1000),
        ArcXY(99.0, 38.75, -15, -1.5, 0, True, 1000),
        Linear(120.0, 38.75, -15, 1000), Linear(120.0, 60.0, -15, 1000),
        Rapid(120.0, 60.0, 10),
    ]
    assert lines_of(moves) == [
        "N10 G53 G71",
        "N20 G40 G90",
        "N30 T1 D10",
        "N40 M03 S11000",
        "N50 M08",
        "N60 G00 Z10",
        "N70 G00 X100.5 Y40.25",
        "N80 G00 Z3",
        "N90 G01 Z-15 F500",
        "N100 G02 J-1.5 X102 Y38.75 F1000",
        "N110 G02 I-1.5 X99",
        "N120 G01 X120",
        "N130 G01 Y60",
        "N140 G00 Z10",
        "N150 M05 M09",
        "N160 M30",
    ]


def test_tool_change_between_tools() -> None:
    moves = [
        ToolChange(1, 10), Spindle(11000), Coolant(True), Rapid(0, 0, 10),
        Linear(0, 0, -5, 500), Rapid(0, 0, 10),
        Spindle(0, "off"), Coolant(False),  # vor dem Wechsel: steht schon in „M05 M09“
        ToolChange(2, 6), Spindle(18570), Coolant(True), Rapid(5, 5, 10),
        Linear(5, 5, -2, 560),
    ]
    out = lines_of(moves)
    assert out[8:] == [
        "N90 G00 Z10", "N100 M05 M09", "N110 T2 D6", "N120 M03 S18570", "N130 M08",
        "N140 G00 Z10", "N150 G00 X5 Y5", "N160 G01 Z-2 F560", "N170 M05 M09", "N180 M30",
    ]


def test_same_tool_twice_gives_no_second_change() -> None:
    a = [ToolChange(1, 10), Spindle(11000), Coolant(True), Rapid(0, 0, 10)]
    b = [ToolChange(1, 10), Spindle(11000), Coolant(True), Rapid(5, 0, 10)]
    text = "\n".join(lines_of(a + b))
    assert text.count("T1 D10") == 1
    assert text.count("M03") == 1
    assert text.count("M08") == 1


def test_rapid_up_then_over_down_then_plunge() -> None:
    moves = [ToolChange(1, 1), Rapid(0, 0, 10), Rapid(50, 0, -2), Rapid(80, 0, 20)]
    assert lines_of(moves)[3:7] == [
        "N40 G00 Z10", "N50 G00 X0 Y0", "N60 G00 X50 Y0", "N70 G00 Z-2",
    ]
    assert lines_of(moves)[7:9] == ["N80 G00 Z20", "N90 G00 X80 Y0"]


def test_full_circle_is_split_in_two_halves() -> None:
    moves = [ToolChange(1, 1), Rapid(10, 0, 10), Linear(10, 0, -1, 300),
             ArcXY(10, 0, -1, -10, 0, False, 800)]
    out = lines_of(moves)
    assert out[-4:-2] == ["N70 G03 I-10 X-10 F800", "N80 G03 I10 X10"]


def test_feed_only_when_changed_and_helix_z_on_arc() -> None:
    moves = [ToolChange(1, 1), Rapid(3, 0, 1), Linear(3, 0, 0, 400),
             ArcXY(-3, 0, -0.5, -3, 0, False, 400), ArcXY(3, 0, -1, 3, 0, False, 400),
             Linear(5, 0, -1, 1200)]
    out = lines_of(moves)
    assert out[5:9] == ["N60 G01 Z0 F400", "N70 G03 I-3 X-3 Z-0.5", "N80 G03 I3 X3 Z-1",
                        "N90 G01 X5 F1200"]


def test_golden_file_square_pocket() -> None:
    """Beispielprojekt → exakt der geprüfte G-Code (tests/post/golden.py erzeugt ihn)."""
    expected = golden.GOLDEN.read_bytes().decode("ascii").replace("\r\n", "\n")
    assert golden.program(load_project(golden.PROJECT)) == expected
    assert golden.program(golden.make_project()) == expected
    assert all(len(line) <= MAX_LINE for line in expected.splitlines())


def test_save_uses_crlf_like_alphacam(tmp_path: Path) -> None:
    path = tmp_path / "p.anc"
    save_gcode(path, "N10 G53 G71\nN20 M30\n", load_post())
    assert path.read_bytes() == b"N10 G53 G71\r\nN20 M30\r\n"


def test_unknown_post_and_alias() -> None:
    assert "haas_alphacam.j2" in available_posts()
    assert load_post("haas.j2").name == "haas_alphacam.j2"  # alter Name aus M6
    with pytest.raises(PostError):
        load_post("gibt_es_nicht.j2")


def test_own_template_in_extra_dir(tmp_path: Path) -> None:
    src = Path(__file__).resolve().parents[2] / "src/openmill/post/templates/haas_alphacam.j2"
    text = src.read_text(encoding="utf-8").replace("{% set number_step = 10 %}",
                                                   "{% set number_step = 5 %}")
    (tmp_path / "eigen.j2").write_text(text, encoding="utf-8")
    m = Machine(postprocessor="eigen.j2")
    tp = Toolpath("a", "T01", [ToolChange(1, 1), Rapid(0, 0, 10)])
    out = generate("X", [tp], m, extra_dirs=(tmp_path,))
    assert out.splitlines()[:2] == ["N10 G53 G71", "N15 G40 G90"]


@pytest.mark.skipif(
    not (REFERENZ / "Board_IMC_Schrank_2_Schublade_5_30.anc").exists(),
    reason="Referenzprogramm der Werkstatt nicht vorhanden (liegt nicht im Repository)",
)
def test_reference_program_round_trip() -> None:
    """Echtes alphaCAM-Programm lesen und neu schreiben → Zeile für Zeile gleich.

    Einzige Ausnahme: alphaCAM schreibt einmal „I0“, wo der Wert vor dem Runden
    nicht ganz 0 war; OpenMill lässt I0 weg (gleiche Bedeutung).
    """
    raw = (REFERENZ / "Board_IMC_Schrank_2_Schublade_5_30.anc").read_bytes().decode("ascii")
    ref = raw.replace("\r\n", "\n").splitlines()
    out = generate_moves("REF", parse(raw).moves, load_post())
    assert len(out) == len(ref)
    diff = [(a, b) for a, b in zip(out, ref, strict=True) if a != b.replace(" I0 ", " ")]
    assert diff == []
