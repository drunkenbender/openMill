"""M8.2–M8.5: G-Code lesen, Laufzeit, Materialabtrag, Prüfungen."""

import math
import time
from dataclasses import replace

import numpy as np
import pytest

from openmill.cam.machine import Machine
from openmill.cam.operations import Operation
from openmill.cam.pocket import compute_pocket
from openmill.cam.profile import compute_profile
from openmill.cam.stock import Stock
from openmill.cam.toolpath import ArcXY, Linear, Rapid, ToolChange
from openmill.cam.tools import Tool
from openmill.core.construct import rectangle
from openmill.core.vec import Vec2
from openmill.post.postprocessor import generate
from openmill.sim.checks import TOOL_CHANGE_SECONDS, check, format_duration, runtime
from openmill.sim.gcode_reader import parse, read_gcode
from openmill.sim.heightmap import Simulator, simulate

T10 = Tool(id="T01", number=1, offset_number=10, diameter=10.0, flute_length=30.0, flutes=3)
T6 = Tool(id="T02", number=2, offset_number=6, diameter=6.0, flute_length=22.0, flutes=2)
TOOLS = {1: T10, 2: T6}
STOCK = Stock(size=(100.0, 100.0, 20.0), origin="bottom_left")


# --- M8.2 G-Code lesen --------------------------------------------------------
def test_generated_gcode_reads_back_to_same_motions() -> None:
    sq = rectangle(Vec2(25, 25), Vec2(75, 75), "L")
    op = Operation("p", "Tasche", type="pocket", tool="T01", geometry=("x",), depth=-6,
                   stepdown=3)
    tp = compute_pocket(op, [sq], T10, STOCK)
    moves = read_gcode(generate("T", [tp], Machine(), {"T01": T10}))
    want = tp.motions()
    got = [m for m in moves if isinstance(m, (Rapid, Linear, ArcXY))]
    # Eilgänge teilt der Postprozessor in Z und XY; Vorschübe und Bögen bleiben 1:1.
    feeds_w = [(round(m.x, 3), round(m.y, 3), round(m.z, 3)) for m in want
               if not isinstance(m, Rapid)]
    feeds_g = [(round(m.x, 3), round(m.y, 3), round(m.z, 3)) for m in got
               if not isinstance(m, Rapid)]
    assert feeds_w == feeds_g
    arcs_w = [(round(m.i, 3), round(m.j, 3), m.cw) for m in want if isinstance(m, ArcXY)]
    arcs_g = [(round(m.i, 3), round(m.j, 3), m.cw) for m in got if isinstance(m, ArcXY)]
    assert arcs_w == arcs_g


def test_reader_understands_common_words() -> None:
    text = """%
O00001 (TEST)
G00 G17 G40 G49 G80 G90
T3 M06
G00 G90 G54 X10. Y20. S3000 M03
G43 H03 Z50. M08
G01 Z-2. F150.
G91 X5. Y-5.
G90 G02 X20. Y15. I0. J0. R5.
M05 M09
G53 Z0.
M30
%"""
    p = parse(text)
    kinds = [type(m).__name__ for m in p.moves]
    assert kinds[:2] == ["ToolChange", "Spindle"]
    assert p.moves[0] == ToolChange(3, 3)
    lin = [m for m in p.moves if isinstance(m, Linear)]
    assert (lin[0].z, lin[0].feed) == (-2.0, 150.0)
    assert (lin[1].x, lin[1].y) == (15.0, 15.0)  # G91: inkremental
    assert any("R" in w.text for w in p.warnings)  # unbekannte Adresse R → Hinweis


def test_unknown_commands_warn_but_do_not_crash() -> None:
    p = parse("G00 X0 Y0 Z5\nG81 X1 Y1 Z-3 R2\nM99\nfoo bar\nG01 Z-1 F100\n")
    texts_ = " ".join(w.text for w in p.warnings)
    assert "G81" in texts_ and "M99" in texts_
    assert isinstance(p.moves[-1], Linear)
    assert p.lines[-1] == 5


def test_unknown_start_axes_are_filled_from_first_value() -> None:
    p = parse("N10 G00 Z10\nN20 G00 X5 Y6\n")
    assert p.moves[0] == Rapid(5, 6, 10)


# --- M8.3 Laufzeit ------------------------------------------------------------
def test_runtime_of_known_square_by_hand() -> None:
    """Quadrat 100 mm mit F1000, Eilgang 5000, ein Werkzeugwechsel.

    Vorschub: 2 mm Eintauchen mit F500 = 0,004 min; 400 mm mit F1000 = 0,4 min.
    Eilgang: 10 (Z hoch) + 10 + 2 (Z runter bis 0) … wie unten aufgezählt.
    """
    moves = [
        ToolChange(1, 1), Rapid(0, 0, 10), Rapid(0, 0, 0), Linear(0, 0, -2, 500),
        Linear(100, 0, -2, 1000), Linear(100, 100, -2, 1000), Linear(0, 100, -2, 1000),
        Linear(0, 0, -2, 1000), Rapid(0, 0, 10), ToolChange(2, 2), Rapid(0, 0, 10),
    ]
    rt = runtime(moves, Machine(rapid_feed=5000))
    feed_min = 2 / 500 + 400 / 1000
    rapid_min = (10 + 12) / 5000  # 10 nach unten, 12 hoch
    assert rt.feed_length == pytest.approx(402)
    assert rt.rapid_length == pytest.approx(22)
    assert rt.tool_changes == 1
    assert rt.seconds == pytest.approx((feed_min + rapid_min) * 60 + TOOL_CHANGE_SECONDS)
    assert not rt.rapid_assumed
    assert runtime(moves, Machine()).rapid_assumed


def test_runtime_of_arc() -> None:
    moves = [Rapid(10, 0, 0), ArcXY(-10, 0, 0, -10, 0, False, 1000)]
    assert runtime(moves).feed_length == pytest.approx(math.pi * 10)


def test_format_duration() -> None:
    assert format_duration(45) == "45 s"
    assert format_duration(750) == "12 min 30 s"
    assert format_duration(3900) == "1 h 05 min"


# --- M8.4 Materialabtrag -----------------------------------------------------
def test_bore_d10_to_minus_5() -> None:
    """Bohrung d=10 auf −5: Zellen im Kreis auf −5, außerhalb 0."""
    moves = [ToolChange(1, 1), Rapid(50, 50, 5), Linear(50, 50, -5, 300), Rapid(50, 50, 5)]
    hm = simulate(moves, STOCK, TOOLS)
    xs, ys = hm.centers()
    d = np.hypot(xs[None, :] - 50, ys[:, None] - 50)
    assert np.allclose(hm.z[d < 4.8], -5.0)
    assert np.allclose(hm.z[d > 5.2], 0.0)


def test_ball_tool_leaves_round_bottom() -> None:
    ball = replace(T6, type="ball")
    moves = [ToolChange(2, 2), Rapid(50, 50, 5), Linear(50, 50, -3, 300)]
    hm = simulate(moves, STOCK, {2: ball})
    assert hm.height_at(50.1, 50.1) == pytest.approx(-3.0, abs=0.01)
    edge = hm.height_at(52.6, 50.1)  # 2,5 mm neben der Mitte: höher
    assert -3.0 + 0.5 < edge < 0


def test_pocket_with_island_is_deep_everywhere_and_island_stays() -> None:
    """Quadrat 50 mit Insel 10: Tasche überall auf Tiefe, Insel bleibt (aus M7.2)."""
    outer = rectangle(Vec2(25, 25), Vec2(75, 75), "L")
    island = rectangle(Vec2(45, 45), Vec2(55, 55), "L")
    op = Operation("p", "Tasche", type="pocket", tool="T02", geometry=("a", "b"), depth=-6,
                   stepdown=6)
    tp = compute_pocket(op, [outer, island], T6, STOCK)
    hm = simulate(tp.moves, STOCK, TOOLS)
    xs, ys = hm.centers()
    gx, gy = np.meshgrid(xs, ys)
    in_outer = (gx > 25.6) & (gx < 74.4) & (gy > 25.6) & (gy < 74.4)
    in_island = (gx > 44.6) & (gx < 55.4) & (gy > 44.6) & (gy < 55.4)
    # Innenecken (Radius 3) bleiben stehen: nur Punkte mit Abstand zu den Ecken prüfen
    corner_free = np.ones_like(gx, dtype=bool)
    for cx in (25, 75):
        for cy in (25, 75):
            corner_free &= np.hypot(gx - cx, gy - cy) > 4.5
    pocket = in_outer & ~in_island & corner_free
    assert np.allclose(hm.z[pocket], -6.0)
    island_core = (gx > 45.3) & (gx < 54.7) & (gy > 45.3) & (gy < 54.7)
    assert np.allclose(hm.z[island_core], 0.0)
    outside = (gx < 24.6) | (gx > 75.4) | (gy < 24.6) | (gy > 75.4)
    assert np.allclose(hm.z[outside], 0.0)


def test_step_by_step_equals_full_run_and_rewind() -> None:
    moves = [ToolChange(1, 1), Rapid(20, 20, 5), Linear(20, 20, -2, 300),
             Linear(80, 20, -2, 1000), Linear(80, 80, -4, 1000)]
    sim = Simulator(moves, STOCK, TOOLS)
    while not sim.done:
        sim.step(1)
    full = simulate(moves, STOCK, TOOLS)
    assert np.array_equal(sim.hm.z, full.z)
    sim.run_to(3)
    assert sim.hm.z.min() == pytest.approx(-2.0)


def test_shadowboard_size_simulates_fast() -> None:
    """420×300 mit vielen Taschen in unter 30 s (Spezifikation)."""
    stock = Stock(size=(420.0, 300.0, 35.0), origin="bottom_left")
    contours = []
    for i in range(6):
        for j in range(3):
            contours.append(rectangle(Vec2(15 + i * 67, 15 + j * 95), Vec2(70 + i * 67,
                                      95 + j * 95), "L", radius=8))
    op = Operation("p", "Tasche", type="pocket", tool="T01", geometry=("x",), depth=-15,
                   stepdown=7.5)
    tp = compute_pocket(op, contours, T10, stock)
    start = time.perf_counter()
    hm = simulate(tp.moves, stock, TOOLS)
    assert time.perf_counter() - start < 30
    assert hm.z.min() == pytest.approx(-15.0)


# --- M8.5 Prüfungen ----------------------------------------------------------
def kinds(moves: list, machine: Machine | None = None, use_sim: bool = True) -> list[str]:
    sim = Simulator(moves, STOCK, TOOLS) if use_sim else None
    if sim is not None:
        sim.step(len(moves) + 1)
    return [w.kind for w in check(moves, machine or Machine(), TOOLS, STOCK, sim)]


def test_check_travel() -> None:
    moves = [ToolChange(1, 1), Rapid(0, 0, 10), Rapid(900, 0, 10)]
    assert "travel" in kinds(moves, Machine(travel_x=(0, 762)))
    assert "travel" not in kinds(moves, Machine(travel_x=(0, 1000)))
    assert "travel" not in kinds(moves, Machine())  # 0 = nicht eingetragen


def test_check_depth_greater_than_flute() -> None:
    moves = [ToolChange(2, 2), Rapid(50, 50, 5), Linear(50, 50, -25, 100)]
    ws = check(moves, Machine(), TOOLS, STOCK)
    flute = [w for w in ws if w.kind == "flute"]
    assert flute and "22" in flute[0].text and flute[0].index == 2


def test_check_vertical_plunge_only_into_material() -> None:
    plunge = [ToolChange(1, 1), Rapid(50, 50, 5), Linear(50, 50, -5, 300)]
    assert "plunge" in kinds(plunge)
    # zweites Eintauchen an derselben Stelle: dort ist kein Material mehr
    again = [*plunge, Rapid(50, 50, 5), Linear(50, 50, -5, 300)]
    assert kinds(again).count("plunge") == 1
    # Helix statt senkrecht: keine Meldung
    helix = [ToolChange(1, 1), Rapid(53, 50, 1), ArcXY(47, 50, -1, -3, 0, False, 300),
             ArcXY(53, 50, -2, 3, 0, False, 300)]
    assert "plunge" not in kinds(helix)


def test_check_rapid_through_material() -> None:
    bad = [ToolChange(1, 1), Rapid(10, 50, 5), Rapid(10, 50, -3), Rapid(90, 50, -3)]
    ws = kinds(bad)
    assert "rapid" in ws
    good = [ToolChange(1, 1), Rapid(10, 50, 5), Rapid(90, 50, 5)]
    assert "rapid" not in kinds(good)
    # ohne Simulation: jeder Eilgang unter der Oberkante ist verdächtig
    assert "rapid" in kinds(bad, use_sim=False)


def test_check_rpm_and_feed_against_machine() -> None:
    from openmill.cam.toolpath import Spindle
    moves = [ToolChange(1, 1), Spindle(24000), Rapid(0, 0, 5), Linear(10, 0, 5, 9000)]
    ks = kinds(moves, Machine(max_rpm=18000, max_feed=6000))
    assert "rpm" in ks and "feed" in ks


def test_own_pocket_and_profile_have_no_rapid_or_plunge_problems() -> None:
    """Die eigenen Bahnen fahren nie im Eilgang durchs Material."""
    a = rectangle(Vec2(10, 10), Vec2(40, 40), "L")
    b = rectangle(Vec2(55, 55), Vec2(90, 90), "L")
    pk = Operation("p", "Taschen", type="pocket", tool="T01", geometry=("x",), depth=-10,
                   stepdown=4)
    pr = Operation("k", "Kontur", type="profile", tool="T02", geometry=("x",), depth=-12,
                   stepdown=4, side="outside")
    contours = [a, b]
    paths = [compute_pocket(pk, contours, T10, STOCK), compute_profile(pr, [a, b], T6, STOCK)]
    moves = read_gcode(generate("X", paths, Machine(), {"T01": T10, "T02": T6}))
    assert "rapid" not in kinds(moves)
    # Taschen tauchen mit Helix ein; Konturen (wie in alphaCAM) senkrecht – das wird gemeldet.
    pocket_only = read_gcode(generate("X", paths[:1], Machine(), {"T01": T10}))
    assert "plunge" not in kinds(pocket_only)


def test_advance_in_small_steps_equals_full_run() -> None:
    """Langsames Abspielen (mitten in Bewegungen) ergibt dasselbe Ergebnis wie am Stück."""
    tool = Tool(id="T01", number=1, diameter=6.0, flute_length=30.0, max_stepdown=20.0)
    stock = Stock(size=(100, 80, 20))
    from openmill.cam.stock import stock_rect

    lo, _hi = stock_rect(stock)
    sq = rectangle(lo + Vec2(20, 20), lo + Vec2(60, 50), "L1")
    op = Operation("op", "T", type="pocket", geometry=(sq.id,), depth=-5, stepdown=5)
    moves = compute_pocket(op, [sq], tool, stock).moves
    full = Simulator(moves, stock, {1: tool}, 0.5)
    full.step(10**6)
    slow = Simulator(moves, stock, {1: tool}, 0.5)
    ticks = 0
    positions = set()
    while not slow.done:
        slow.advance(3.7)
        positions.add(slow.pos)
        ticks += 1
        assert ticks < 100000
    assert len(positions) > 20  # das Werkzeug fährt sichtbar zwischen den Punkten
    assert np.allclose(full.hm.z, slow.hm.z, atol=1e-4)
    assert int(slow.hm.owner.max()) == 1 and slow.hm.take_dirty() is not None
