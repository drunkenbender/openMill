"""Prüfungen eines Programms (M8.5) und Laufzeit (M8.3).

:func:`check` meldet

* ``travel`` – Programm größer als der Verfahrweg der Maschine,
* ``flute`` – Schnitt tiefer als die Schneidenlänge des Werkzeugs,
* ``plunge`` – senkrechtes Eintauchen ins Material (ohne Helix/Rampe),
* ``rapid`` – Eilgang ins oder durch das Material,
* ``rpm``/``feed`` – Drehzahl oder Vorschub über dem Maschinenwert.

Jede Meldung kennt die Stelle (Index der Bewegung und X/Y/Z), damit die
Oberfläche sie zeigen kann.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from openmill.cam.machine import Machine
from openmill.cam.stock import Stock
from openmill.cam.toolpath import ArcXY, Linear, Move, Rapid, Spindle, ToolChange
from openmill.cam.tools import Tool
from openmill.sim.heightmap import Simulator

MAX_PER_KIND = 20
"""Mehr gleichartige Meldungen werden zusammengefasst."""
DEFAULT_RAPID = 10000.0
"""Angenommener Eilgang (mm/min), solange er an der Maschine nicht eingetragen ist."""
TOOL_CHANGE_SECONDS = 15.0
"""Angenommene Dauer eines Werkzeugwechsels."""


@dataclass(frozen=True)
class CheckWarning:
    kind: str
    text: str
    index: int = -1
    """Index der Bewegung (−1 = ganzes Programm)."""
    x: float = 0.0
    y: float = 0.0
    z: float = 0.0


def _fmt(v: float) -> str:
    return f"{v:.2f}".rstrip("0").rstrip(".").replace(".", ",")


def _arc_length(start: tuple[float, float, float], m: ArcXY) -> float:
    cx, cy = start[0] + m.i, start[1] + m.j
    r = math.hypot(m.i, m.j)
    a0 = math.atan2(start[1] - cy, start[0] - cx)
    a1 = math.atan2(m.y - cy, m.x - cx)
    sweep = a1 - a0
    if m.cw:
        if sweep >= -1e-9:
            sweep -= 2 * math.pi
    elif sweep <= 1e-9:
        sweep += 2 * math.pi
    return math.hypot(abs(sweep) * r, m.z - start[2])


def move_length(start: tuple[float, float, float] | None, m: Rapid | Linear | ArcXY) -> float:
    if start is None:
        return 0.0
    if isinstance(m, ArcXY):
        return _arc_length(start, m)
    return math.dist(start, (m.x, m.y, m.z))


@dataclass(frozen=True)
class Runtime:
    seconds: float
    feed_length: float
    rapid_length: float
    tool_changes: int
    rapid_assumed: bool
    """True, wenn der Eilgang an der Maschine fehlt (dann DEFAULT_RAPID)."""


def runtime(moves: list[Move], machine: Machine | None = None) -> Runtime:
    """Laufzeit = Σ Weg/Vorschub + Σ Eilweg/Eilgang + Werkzeugwechsel × Wechselzeit."""
    rapid_feed = machine.rapid_feed if machine is not None and machine.rapid_feed > 0 else 0.0
    assumed = rapid_feed <= 0
    rapid_feed = rapid_feed or DEFAULT_RAPID
    minutes = 0.0
    feed_len = rapid_len = 0.0
    changes = 0
    tool: int | None = None
    pos: tuple[float, float, float] | None = None
    for m in moves:
        if isinstance(m, ToolChange):
            if tool is not None and m.tool != tool:
                changes += 1
            tool = m.tool
        elif isinstance(m, (Rapid, Linear, ArcXY)):
            length = move_length(pos, m)
            if isinstance(m, Rapid):
                rapid_len += length
                minutes += length / rapid_feed
            else:
                feed_len += length
                if m.feed > 0:
                    minutes += length / m.feed
            pos = (m.x, m.y, m.z)
    seconds = minutes * 60.0 + changes * TOOL_CHANGE_SECONDS
    return Runtime(seconds, feed_len, rapid_len, changes, assumed)


def format_duration(seconds: float) -> str:
    """``1 h 05 min``, ``12 min 30 s`` oder ``45 s``."""
    s = round(seconds)
    h, rest = divmod(s, 3600)
    m, sec = divmod(rest, 60)
    if h:
        return f"{h} h {m:02d} min"
    if m:
        return f"{m} min {sec:02d} s"
    return f"{sec} s"


def check(
    moves: list[Move],
    machine: Machine,
    tools: dict[int, Tool],
    stock: Stock | None = None,
    sim: Simulator | None = None,
) -> list[CheckWarning]:
    """Programm prüfen (Schnittstelle der Spezifikation).

    ``stock`` liefert die Oberkante (sonst Z0). Mit einer fertig gerechneten
    Simulation ``sim`` werden Eilgänge und Eintauchen genau am Höhenbild
    geprüft (nur wo noch Material ist); ohne sie gilt jeder Eilgang und jedes
    senkrechte Eintauchen unter der Oberkante als verdächtig.
    """
    top = stock.top_z if stock is not None else 0.0
    out: list[CheckWarning] = []
    counts: dict[str, int] = {}

    def add(w: CheckWarning) -> None:
        counts[w.kind] = counts.get(w.kind, 0) + 1
        if counts[w.kind] <= MAX_PER_KIND:
            out.append(w)

    tool: Tool | None = None
    tool_no = 0
    flute_warned: set[int] = set()
    feed_warned: set[int] = set()
    pos: tuple[float, float, float] | None = None
    lo = [math.inf] * 3
    hi = [-math.inf] * 3
    for idx, m in enumerate(moves):
        if isinstance(m, ToolChange):
            tool_no = m.tool
            tool = tools.get(m.tool)
            continue
        if isinstance(m, Spindle):
            if machine.max_rpm > 0 and m.rpm > machine.max_rpm + 0.5:
                add(CheckWarning(
                    "rpm", f"Drehzahl S{round(m.rpm)} ist höher als die Höchstdrehzahl "
                    f"der Maschine ({round(machine.max_rpm)}).", idx,
                    *(pos or (0.0, 0.0, 0.0)),
                ))
            continue
        if not isinstance(m, (Rapid, Linear, ArcXY)):
            continue
        for k, v in enumerate((m.x, m.y, m.z)):
            lo[k] = min(lo[k], v)
            hi[k] = max(hi[k], v)
        if pos is None:
            pos = (m.x, m.y, m.z)
            continue
        moved_xy = math.hypot(m.x - pos[0], m.y - pos[1]) > 1e-6
        if isinstance(m, Rapid):
            if sim is None and m.z < top - 1e-3 and (moved_xy or m.z < pos[2] - 1e-6):
                text = (
                    f"Eilgang im Material (Z{_fmt(m.z)}, Oberkante {_fmt(top)})."
                    if moved_xy else
                    f"Eilgang nach unten ins Material bis Z{_fmt(m.z)}."
                )
                add(CheckWarning("rapid", text, idx, m.x, m.y, m.z))
        else:
            if (machine.max_feed > 0 and m.feed > machine.max_feed + 0.5
                    and round(m.feed) not in feed_warned):
                feed_warned.add(round(m.feed))  # je Vorschubwert nur einmal melden
                add(CheckWarning(
                    "feed", f"Vorschub F{round(m.feed)} ist höher als der größte Vorschub "
                    f"der Maschine ({round(machine.max_feed)}).", idx, m.x, m.y, m.z,
                ))
            if tool is not None and tool_no not in flute_warned:
                depth = top - m.z
                if depth > tool.flute_length + 1e-3 and tool.flute_length > 0:
                    flute_warned.add(tool_no)
                    add(CheckWarning(
                        "flute", f"T{tool_no}: Tiefe {_fmt(depth)} mm ist größer als die "
                        f"Schneidenlänge {_fmt(tool.flute_length)} mm.", idx, m.x, m.y, m.z,
                    ))
            plunging = isinstance(m, Linear) and not moved_xy and m.z < pos[2] - 1e-6
            drill = tool is not None and tool.type == "drill"
            if sim is None and plunging and m.z < top - 1e-3 and not drill:
                add(_plunge(idx, m.x, m.y, m.z, tool_no))
        pos = (m.x, m.y, m.z)
    tool_at = _tool_numbers(moves)
    for c in sim.plunges if sim is not None else []:
        add(_plunge(c.index, c.x, c.y, c.z, tool_at[c.index]))
    for c in sim.collisions if sim is not None else []:
        add(CheckWarning(
            "rapid", f"Eilgang durch Material: {_fmt(c.depth)} mm tief bei "
            f"X{_fmt(c.x)} Y{_fmt(c.y)}.", c.index, c.x, c.y, c.z,
        ))
    # Verfahrweg: Größe des Programms gegen die Größe des Arbeitsraums
    if lo[0] != math.inf:
        for k, (name, rng) in enumerate(
            (("X", machine.travel_x), ("Y", machine.travel_y), ("Z", machine.travel_z))
        ):
            travel = abs(rng[1] - rng[0])
            size = hi[k] - lo[k]
            if travel > 0 and size > travel + 1e-3:
                add(CheckWarning(
                    "travel", f"Das Programm braucht in {name} {_fmt(size)} mm, der "
                    f"Verfahrweg der Maschine ist nur {_fmt(travel)} mm.",
                ))
    out.sort(key=lambda w: w.index)
    for kind, n in counts.items():
        if n > MAX_PER_KIND:
            out.append(CheckWarning(kind, f"… und {n - MAX_PER_KIND} weitere gleiche Meldungen."))
    return out


def _plunge(idx: int, x: float, y: float, z: float, tool_no: int) -> CheckWarning:
    return CheckWarning(
        "plunge", f"Senkrechtes Eintauchen ins Material bis Z{_fmt(z)} (T{tool_no}; "
        "das Werkzeug muss über die Mitte schneiden).", idx, x, y, z,
    )


def _tool_numbers(moves: list[Move]) -> list[int]:
    """Werkzeugnummer, die bei jeder Bewegung aktiv ist."""
    out: list[int] = []
    current = 0
    for m in moves:
        if isinstance(m, ToolChange):
            current = m.tool
        out.append(current)
    return out
