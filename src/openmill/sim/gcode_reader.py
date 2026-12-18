"""G-Code lesen (M8.2): Text -> Bewegungsliste für Simulation und Prüfungen.

Verstanden werden G00, G01, G02, G03, G17, G40, G53, G54–G59, G70/G71,
G90/G91, G43/G49, T, D, H, M03/M04/M05, M06, M07/M08/M09, M30/M02, S, F
sowie Satznummern N und Kommentare in Klammern oder nach ``;``.
Alles andere erzeugt eine Warnung mit Zeilennummer – kein Absturz.

Ist am Anfang eine Achse noch unbekannt (z. B. „G00 Z10“ vor dem ersten X/Y),
wird der erste später bekannte Wert eingesetzt.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace

from openmill.cam.toolpath import (
    ArcXY,
    Coolant,
    Linear,
    Move,
    Rapid,
    Spindle,
    ToolChange,
)

_WORD = re.compile(r"([A-Z])\s*([-+]?(?:\d+\.?\d*|\.\d+))")
_IGNORED_G = {17, 40, 49, 54, 55, 56, 57, 58, 59, 64, 80, 94, 97}
START_Z = 50.0
"""Angenommene Z-Höhe, solange das Programm noch keine genannt hat."""


@dataclass(frozen=True)
class ReadWarning:
    line: int
    """Zeilennummer im Text (ab 1)."""
    text: str


@dataclass
class Program:
    """Gelesener G-Code."""

    moves: list[Move] = field(default_factory=list)
    lines: list[int] = field(default_factory=list)
    """Zeilennummer (ab 1) zu jedem Eintrag in ``moves``."""
    warnings: list[ReadWarning] = field(default_factory=list)


def _strip_comments(line: str) -> str:
    line = re.sub(r"\([^)]*\)", " ", line)
    return line.split(";", 1)[0]


def parse(text: str) -> Program:
    """G-Code lesen, mit Zeilennummern und Warnungen."""
    prog = Program()
    pos: list[float | None] = [None, None, None]
    motion = 0
    absolute = True
    feed = 0.0
    rpm = 0.0
    spindle_on = False
    unknown_seen: set[str] = set()

    def warn(n: int, msg: str) -> None:
        prog.warnings.append(ReadWarning(n, msg))

    for n, raw in enumerate(text.splitlines(), start=1):
        line = _strip_comments(raw.upper()).strip()
        if not line or line in ("%",):
            continue
        if line.startswith("O") and line[1:].strip().isdigit():
            continue
        words = _WORD.findall(line)
        rest = _WORD.sub("", line).strip()
        if rest:
            warn(n, f"Unverständlicher Text „{rest}“ wird übersprungen.")
        values: dict[str, float] = {}
        gcodes: list[int] = []
        mcodes: list[int] = []
        for letter, num in words:
            v = float(num)
            if letter == "G":
                gcodes.append(round(v))
            elif letter == "M":
                mcodes.append(round(v))
            elif letter == "N":
                continue
            else:
                values[letter] = v
        machine_coords = False
        for g in gcodes:
            if g in (0, 1, 2, 3):
                motion = g
            elif g == 90:
                absolute = True
            elif g == 91:
                absolute = False
            elif g == 53:
                machine_coords = True
            elif g == 71 or g == 21:
                pass
            elif g == 70 or g == 20:
                warn(n, "Zoll-Angaben (G70/G20) werden nicht unterstützt; Werte gelten als mm.")
            elif g in (43,) or g in _IGNORED_G:
                pass
            else:
                key = f"G{g}"
                if key not in unknown_seen:
                    warn(n, f"Unbekannter Befehl {key} wird übersprungen.")
                    unknown_seen.add(key)
        # Ereignisse vor der Bewegung
        if "F" in values:
            feed = values.pop("F")
        if "S" in values:
            rpm = values.pop("S")
            if spindle_on and not (set(mcodes) & {3, 4, 5}):
                prog.moves.append(Spindle(rpm, "cw"))
                prog.lines.append(n)
        if "T" in values:
            tool = int(values.pop("T"))
            offset = int(values.pop("D", values.pop("H", tool)))
            prog.moves.append(ToolChange(tool, offset))
            prog.lines.append(n)
        else:
            values.pop("D", None)
            values.pop("H", None)
        for m in mcodes:
            event: Move | None = None
            if m in (3, 4):
                event = Spindle(rpm, "cw" if m == 3 else "ccw")
                spindle_on = True
            elif m == 5:
                event = Spindle(0.0, "off")
                spindle_on = False
            elif m in (7, 8):
                event = Coolant(True, "mist" if m == 7 else "flood")
            elif m == 9:
                event = Coolant(False)
            elif m in (0, 1, 2, 6, 30):
                pass
            else:
                key = f"M{m}"
                if key not in unknown_seen:
                    warn(n, f"Unbekannter Befehl {key} wird übersprungen.")
                    unknown_seen.add(key)
            if event is not None:
                prog.moves.append(event)
                prog.lines.append(n)
        # Bewegung
        axes = {k: values.pop(k) for k in ("X", "Y", "Z") if k in values}
        i = values.pop("I", 0.0)
        j = values.pop("J", 0.0)
        for k in sorted(values):
            key = f"Adresse {k}"
            if key not in unknown_seen:
                warn(n, f"Unbekannte {key} wird übersprungen.")
                unknown_seen.add(key)
        if not axes:
            continue
        if machine_coords:
            # G53: Maschinenkoordinaten, meist „ganz nach oben“. Nur Z hochfahren.
            z_now = pos[2] if pos[2] is not None else START_Z
            prog.moves.append(Rapid(pos[0] or 0.0, pos[1] or 0.0, max(z_now, START_Z)))
            prog.lines.append(n)
            pos[2] = max(z_now, START_Z)
            continue
        new = list(pos)
        for idx, k in enumerate("XYZ"):
            if k in axes:
                prev = pos[idx]
                base = prev if (not absolute and prev is not None) else 0.0
                new[idx] = axes[k] + base
        x = new[0] if new[0] is not None else float("nan")
        y = new[1] if new[1] is not None else float("nan")
        z = new[2] if new[2] is not None else float("nan")
        if motion == 0:
            prog.moves.append(Rapid(x, y, z))
        elif motion == 1:
            prog.moves.append(Linear(x, y, z, feed))
        else:
            if pos[0] is None or pos[1] is None:
                warn(n, "Bogen ohne bekannten Startpunkt wird als Gerade gelesen.")
                prog.moves.append(Linear(x, y, z, feed))
            else:
                prog.moves.append(ArcXY(x, y, z, i, j, motion == 2, feed))
        prog.lines.append(n)
        pos = new
    _fill_unknown(prog)
    return prog


def _fill_unknown(prog: Program) -> None:
    """Am Anfang unbekannte Achsen mit dem ersten bekannten Wert füllen."""
    first: dict[str, float] = {}
    for m in prog.moves:
        if isinstance(m, (Rapid, Linear, ArcXY)):
            for k in ("x", "y", "z"):
                v = getattr(m, k)
                if k not in first and v == v:  # nicht NaN
                    first[k] = v
    defaults = {"x": first.get("x", 0.0), "y": first.get("y", 0.0), "z": first.get("z", START_Z)}
    for idx, m in enumerate(prog.moves):
        if isinstance(m, (Rapid, Linear, ArcXY)):
            x = m.x if m.x == m.x else defaults["x"]  # NaN ist ungleich sich selbst
            y = m.y if m.y == m.y else defaults["y"]
            z = m.z if m.z == m.z else defaults["z"]
            if (x, y, z) != (m.x, m.y, m.z):
                prog.moves[idx] = replace(m, x=x, y=y, z=z)


def read_gcode(text: str) -> list[Move]:
    """G-Code -> Bewegungsliste (Schnittstelle der Spezifikation)."""
    return parse(text).moves
