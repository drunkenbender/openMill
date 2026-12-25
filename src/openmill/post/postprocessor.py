"""Postprozessor (M8.1): Werkzeugweg -> G-Code.

Kopf, Werkzeugwechsel, Spindel, Kühlung und Programmende kommen aus einer
Jinja2-Vorlage (``templates/*.j2``). Die Bewegungssätze (G00/G01/G02/G03)
schreibt dieser Code selbst, nach den Regeln des alphaCAM-Programms der
Lehrwerkstatt (siehe README, Abschnitt „G-Code“):

* jeder Bewegungssatz beginnt mit seinem G-Befehl (G00, G01, G02, G03),
* nur Achsen, die sich ändern, werden geschrieben,
* Eilgänge getrennt: erst hoch (Z), dann seitlich (X Y) – nach unten umgekehrt,
* Bögen mit I/J (Mittelpunkt relativ zum Startpunkt) vor X/Y; I oder J,
  die 0 sind, entfallen; Vollkreise werden in zwei Halbkreise geteilt,
* F nur, wenn sich der Vorschub ändert; F und S als ganze Zahlen,
* Zahlen ohne nachgestellte Nullen (``X822.481``, ``Z10``, ``Z-15``),
* Satznummern N10, N20, … werden zum Schluss vorangestellt.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

import jinja2

from openmill.cam.machine import Machine
from openmill.cam.toolpath import (
    ArcXY,
    Comment,
    Coolant,
    Linear,
    Move,
    Rapid,
    Spindle,
    ToolChange,
    Toolpath,
)
from openmill.cam.tools import Tool
from openmill.core.units import EPS

TEMPLATE_DIR = Path(__file__).with_name("templates")
DEFAULT_POST = "haas_alphacam.j2"
ALIASES = {"haas.j2": DEFAULT_POST}
"""Alte Namen aus früheren Maschinendateien."""
MAX_LINE = 80


class PostError(Exception):
    """Vorlage fehlt oder ist fehlerhaft."""


@dataclass(frozen=True)
class Post:
    """Geladene Postprozessor-Vorlage."""

    name: str
    module: Any
    decimals: int = 3
    number_start: int = 10
    number_step: int = 10
    line_end: str = "\r\n"
    extension: str = ".anc"

    def call(self, macro: str, *args: object) -> list[str]:
        """Makro aufrufen und seine nichtleeren Zeilen liefern."""
        func = getattr(self.module, macro, None)
        if func is None:
            raise PostError(f"In der Vorlage {self.name} fehlt das Makro „{macro}“.")
        text = str(func(*args))
        return [line.strip() for line in text.splitlines() if line.strip()]


def available_posts(extra_dirs: tuple[Path, ...] = ()) -> list[str]:
    """Namen aller Vorlagen (eingebaut und in ``extra_dirs``)."""
    names = {p.name for d in (TEMPLATE_DIR, *extra_dirs) if d.is_dir() for p in d.glob("*.j2")}
    return sorted(names)


def load_post(name: str = DEFAULT_POST, extra_dirs: tuple[Path, ...] = ()) -> Post:
    """Vorlage laden. Eigene Vorlagen in ``extra_dirs`` gehen vor eingebauten."""
    name = ALIASES.get(name, name) or DEFAULT_POST
    env = jinja2.Environment(
        loader=jinja2.FileSystemLoader([str(d) for d in (*extra_dirs, TEMPLATE_DIR)]),
        autoescape=False,
        keep_trailing_newline=False,
    )
    try:
        module = env.get_template(name).module
    except jinja2.TemplateNotFound:
        raise PostError(f"Postprozessor „{name}“ nicht gefunden.") from None
    except jinja2.TemplateError as exc:
        raise PostError(f"Fehler in der Vorlage {name}: {exc}") from None
    return Post(
        name=name,
        module=module,
        decimals=int(getattr(module, "decimals", 3)),
        number_start=int(getattr(module, "number_start", 10)),
        number_step=int(getattr(module, "number_step", 10)),
        line_end="\n" if getattr(module, "line_end", "crlf") == "lf" else "\r\n",
        extension=str(getattr(module, "extension", ".anc")),
    )


def fmt(value: float, decimals: int = 3) -> str:
    """Zahl ohne nachgestellte Nullen: 10 → ``10``, -15.5 → ``-15.5``, -0.0001 → ``0``."""
    r = round(value, decimals)
    if r == 0:
        return "0"
    text = f"{r:.{decimals}f}"
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text


# ---------------------------------------------------------------------------
# Bewegungssätze
# ---------------------------------------------------------------------------
@dataclass
class _State:
    """Was die Steuerung gerade „weiß“ (None = unbekannt)."""

    x: float | None = None
    y: float | None = None
    z: float | None = None
    feed: float | None = None
    tool: int | None = None
    offset: int | None = None
    rpm: float | None = None
    spindle_dir: str = "off"
    coolant: str | None = None
    lines: list[str] = field(default_factory=list)


class _Writer:
    def __init__(self, post: Post) -> None:
        self.post = post
        self.s = _State()
        self.pending_off: list[Move] = []

    def f(self, v: float) -> str:
        return fmt(v, self.post.decimals)

    def _changed(self, old: float | None, new: float) -> bool:
        return old is None or self.f(old) != self.f(new)

    def _axes(self, x: float, y: float, z: float | None) -> list[str]:
        words: list[str] = []
        if self._changed(self.s.x, x):
            words.append("X" + self.f(x))
        if self._changed(self.s.y, y):
            words.append("Y" + self.f(y))
        if z is not None and self._changed(self.s.z, z):
            words.append("Z" + self.f(z))
        return words

    def _feed_word(self, feed: float) -> list[str]:
        if self.s.feed is not None and round(self.s.feed) == round(feed):
            return []
        self.s.feed = feed
        return [f"F{round(feed)}"]

    def _emit(self, words: list[str]) -> None:
        self.s.lines.append(" ".join(words))

    def _set(self, x: float, y: float, z: float) -> None:
        self.s.x, self.s.y, self.s.z = x, y, z

    # -- Bewegungen ------------------------------------------------------------
    def rapid(self, m: Rapid) -> None:
        xy_change = self._changed(self.s.x, m.x) or self._changed(self.s.y, m.y)
        z_change = self._changed(self.s.z, m.z)
        up = self.s.z is None or m.z >= self.s.z
        if z_change and (up or not xy_change):
            self._emit(["G00", "Z" + self.f(m.z)])
            self.s.z = m.z
        if xy_change:
            # Eilgang seitlich: immer X und Y (wie alphaCAM).
            self._emit(["G00", "X" + self.f(m.x), "Y" + self.f(m.y)])
            self.s.x, self.s.y = m.x, m.y
        if self._changed(self.s.z, m.z):
            self._emit(["G00", "Z" + self.f(m.z)])
        self._set(m.x, m.y, m.z)

    def linear(self, m: Linear) -> None:
        axes = self._axes(m.x, m.y, m.z)
        if axes:
            self._emit(["G01", *axes, *self._feed_word(m.feed)])
        self._set(m.x, m.y, m.z)

    def arc(self, m: ArcXY) -> None:
        sx = self.s.x if self.s.x is not None else m.x
        sy = self.s.y if self.s.y is not None else m.y
        sz = self.s.z if self.s.z is not None else m.z
        if self.f(sx) == self.f(m.x) and self.f(sy) == self.f(m.y):
            cx, cy = sx + m.i, sy + m.j
            if _is_tiny_arc(sx, sy, m):
                # Winziges Bogenstück, dessen Enden gerundet zusammenfallen: Als G02/G03
                # geschrieben führe die Maschine einen ganzen Kreis durchs Werkstück.
                self.linear(Linear(m.x, m.y, m.z, m.feed))
                return
            # Vollkreis: in zwei Halbkreise teilen (sonst mehrdeutig).
            mx, my = 2 * cx - sx, 2 * cy - sy
            if math.hypot(m.i, m.j) < 10 ** -self.post.decimals:
                return
            mz = (sz + m.z) / 2
            self._arc(ArcXY(mx, my, mz, m.i, m.j, m.cw, m.feed))
            self._arc(ArcXY(m.x, m.y, m.z, cx - mx, cy - my, m.cw, m.feed))
            return
        self._arc(m)

    def _arc(self, m: ArcXY) -> None:
        words = ["G02" if m.cw else "G03"]
        if self.f(m.i) != "0":
            words.append("I" + self.f(m.i))
        if self.f(m.j) != "0":
            words.append("J" + self.f(m.j))
        words += self._axes(m.x, m.y, m.z)
        words += self._feed_word(m.feed)
        self._emit(words)
        self._set(m.x, m.y, m.z)

    # -- Ereignisse ----------------------------------------------------------------
    def tool_change(self, m: ToolChange) -> None:
        if m.tool == self.s.tool and m.offset == self.s.offset:
            return
        first = self.s.tool is None
        self.s.lines += self.post.call("tool_change", m.tool, m.offset, first)
        # Nach dem Wechsel ist Z unbekannt (wird neu geschrieben), ebenso F.
        self.s.tool, self.s.offset = m.tool, m.offset
        self.s.z = self.s.feed = None
        self.s.rpm, self.s.spindle_dir, self.s.coolant = None, "off", None

    def spindle(self, m: Spindle) -> None:
        if m.dir == "off" or m.rpm <= 0:
            if self.s.spindle_dir != "off":
                self.s.lines.append("M05")
            self.s.spindle_dir, self.s.rpm = "off", None
            return
        if self.s.spindle_dir == m.dir and self.s.rpm is not None and round(self.s.rpm) == round(
            m.rpm
        ):
            return
        self.s.lines += self.post.call("spindle_on", round(m.rpm), m.dir)
        self.s.spindle_dir, self.s.rpm = m.dir, m.rpm

    def coolant(self, m: Coolant) -> None:
        mode = m.mode if m.on else None
        if mode == self.s.coolant:
            return
        if mode is None:
            self.s.lines.append("M09")
        else:
            self.s.lines += self.post.call("coolant_on", mode)
        self.s.coolant = mode

    def move(self, m: Move) -> None:
        # „Spindel aus“ und „Kühlung aus“ erst schreiben, wenn danach noch
        # etwas anderes als ein Werkzeugwechsel oder das Programmende kommt –
        # dort steht ohnehin „M05 M09“ aus der Vorlage.
        is_off = (isinstance(m, Spindle) and (m.dir == "off" or m.rpm <= 0)) or (
            isinstance(m, Coolant) and not m.on
        )
        if is_off:
            self.pending_off.append(m)
            return
        if isinstance(m, Comment):
            return
        if not isinstance(m, ToolChange) or (
            m.tool == self.s.tool and m.offset == self.s.offset
        ):
            self.flush_off()
        else:
            self.pending_off.clear()
        self._move(m)

    def flush_off(self) -> None:
        pending, self.pending_off = self.pending_off, []
        for m in pending:
            self._move(m)

    def _move(self, m: Move) -> None:
        if isinstance(m, Rapid):
            self.rapid(m)
        elif isinstance(m, Linear):
            self.linear(m)
        elif isinstance(m, ArcXY):
            self.arc(m)
        elif isinstance(m, ToolChange):
            self.tool_change(m)
        elif isinstance(m, Spindle):
            self.spindle(m)
        elif isinstance(m, Coolant):
            self.coolant(m)
        elif isinstance(m, Comment):
            pass  # Das Format der Werkstatt hat keine Kommentare.


def _is_tiny_arc(sx: float, sy: float, m: ArcXY) -> bool:
    """Kurzes Bogenstück (kein Vollkreis), obwohl Anfang und Ende fast gleich sind."""
    if math.hypot(m.x - sx, m.y - sy) < EPS / 10:
        return False  # Anfang = Ende: Vollkreis
    cx, cy = sx + m.i, sy + m.j
    turn = math.atan2(m.y - cy, m.x - cx) - math.atan2(sy - cy, sx - cx)
    return (-turn if m.cw else turn) % (2 * math.pi) < math.pi


def number_lines(lines: list[str], post: Post) -> list[str]:
    """Satznummern voranstellen (N10, N20 …)."""
    if post.number_step <= 0:
        return list(lines)
    n = post.number_start
    out: list[str] = []
    for line in lines:
        out.append(f"N{n} {line}")
        n += post.number_step
    return out


def generate_moves(program_name: str, moves: list[Move], post: Post) -> list[str]:
    """Bewegungsliste -> G-Code-Zeilen (mit Satznummern, ohne Zeilenende)."""
    w = _Writer(post)
    w.s.lines += post.call("program_start", program_name)
    for m in moves:
        w.move(m)
    w.pending_off.clear()  # das Programmende schaltet ohnehin alles aus
    w.s.lines += post.call("program_end")
    return number_lines(w.s.lines, post)


def generate(
    program_name: str,
    paths: list[Toolpath],
    machine: Machine,
    tools: dict[str, Tool] | None = None,
    extra_dirs: tuple[Path, ...] = (),
) -> str:
    """G-Code für die Fräsbahnen in der gegebenen Reihenfolge (Zeilen mit ``\\n``).

    ``tools`` wird nur gebraucht, um fehlende Korrekturnummern zu ergänzen.
    """
    post = load_post(machine.postprocessor, extra_dirs)
    moves: list[Move] = []
    for tp in paths:
        tool = (tools or {}).get(tp.tool_id)
        for m in tp.moves:
            if isinstance(m, ToolChange) and m.offset <= 0 and tool is not None:
                m = replace(m, offset=tool.offset_number)
            moves.append(m)
    return "\n".join(generate_moves(program_name, moves, post)) + "\n"


def save_gcode(path: Path, text: str, post: Post) -> None:
    """G-Code mit dem Zeilenende der Vorlage speichern (alphaCAM: CRLF)."""
    data = text.replace("\r\n", "\n").replace("\n", post.line_end)
    path.write_bytes(data.encode("ascii", errors="replace"))
