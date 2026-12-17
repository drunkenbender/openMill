"""Koordinaten- und Zahleneingabe über die Tastatur.

Punkte (``parse_point``):

=============  ===============================================================
``30,40``      absolut X=30, Y=40
``30;40``      absolut, Semikolon als Trenner (dann geht Komma als Dezimalzeichen:
               ``12,5;40``)
``@10,0``      relativ zum letzten Punkt (ohne letzten Punkt: zum relativen
               Nullpunkt)
``@50<90``     relativ polar: Länge 50, Winkel 90°
``50<30``      absolut polar vom Nullpunkt (0,0)
``10..20``     Kurzform für ``@10,20``
=============  ===============================================================

Jede Zahl darf ein Rechenausdruck sein (``eval_number``): ``420/3``,
``35-2*0,5``, ``sqrt(2)``, ``2*pi``, ``sin(30)`` (Winkel in Grad).
Komma oder Punkt sind als Dezimalzeichen erlaubt.

Fehler lösen ``ValueError`` mit deutscher Meldung aus.
"""

from __future__ import annotations

import ast
import math
import operator
from collections.abc import Callable

from openmill.core.vec import Vec2


class InputError(ValueError):
    """Ungültige Tastatureingabe; die Meldung ist deutsch und für den Bediener."""


_BIN_OPS: dict[type[ast.operator], Callable[[float, float], float]] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
    ast.Mod: operator.mod,
}

_UNARY_OPS: dict[type[ast.unaryop], Callable[[float], float]] = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}

# Winkelfunktionen arbeiten in Grad, wie überall im Programm.
_FUNCS: dict[str, Callable[[float], float]] = {
    "sqrt": math.sqrt,
    "abs": abs,
    "sin": lambda d: math.sin(math.radians(d)),
    "cos": lambda d: math.cos(math.radians(d)),
    "tan": lambda d: math.tan(math.radians(d)),
    "asin": lambda v: math.degrees(math.asin(v)),
    "acos": lambda v: math.degrees(math.acos(v)),
    "atan": lambda v: math.degrees(math.atan(v)),
}

_CONSTS: dict[str, float] = {"pi": math.pi}


def eval_number(text: str) -> float:
    """Wertet einen Zahlen- oder Rechenausdruck aus.

    Erlaubt sind + - * / ^ (bzw. **), Klammern, ``pi`` und die Funktionen
    sqrt, abs, sin, cos, tan, asin, acos, atan (Winkel in Grad).
    Komma und Punkt gelten beide als Dezimalzeichen.
    """
    source = text.strip().replace(",", ".").replace("^", "**")
    if not source:
        raise InputError("Leere Eingabe: Bitte eine Zahl eingeben.")
    try:
        tree = ast.parse(source, mode="eval")
    except SyntaxError:
        raise InputError(f"„{text.strip()}“ ist keine gültige Zahl oder Rechnung.") from None
    try:
        value = _eval_node(tree.body, text.strip())
    except ZeroDivisionError:
        raise InputError(f"Division durch null in „{text.strip()}“.") from None
    except InputError:
        raise
    except (OverflowError, ValueError):
        # z. B. sqrt(-1) oder 10**1000
        raise InputError(f"„{text.strip()}“ lässt sich nicht berechnen.") from None
    if not math.isfinite(value):
        raise InputError(f"„{text.strip()}“ ergibt keine endliche Zahl.")
    return value


def _eval_node(node: ast.expr, original: str) -> float:
    """Rechnet einen AST-Knoten aus. Nur Zahlen, Rechenzeichen und Funktionen."""
    if isinstance(node, ast.Constant) and isinstance(node.value, int | float):
        if isinstance(node.value, bool):
            raise InputError(f"„{original}“ ist keine gültige Zahl oder Rechnung.")
        return float(node.value)
    if isinstance(node, ast.BinOp) and type(node.op) in _BIN_OPS:
        left = _eval_node(node.left, original)
        right = _eval_node(node.right, original)
        return _BIN_OPS[type(node.op)](left, right)
    if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY_OPS:
        return _UNARY_OPS[type(node.op)](_eval_node(node.operand, original))
    if isinstance(node, ast.Name):
        if node.id in _CONSTS:
            return _CONSTS[node.id]
        raise InputError(f"Unbekannter Name „{node.id}“ in „{original}“.")
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
        func = _FUNCS.get(node.func.id)
        if func is None:
            raise InputError(f"Unbekannte Funktion „{node.func.id}“ in „{original}“.")
        if len(node.args) != 1 or node.keywords:
            raise InputError(f"„{node.func.id}“ erwartet genau eine Zahl.")
        return float(func(_eval_node(node.args[0], original)))
    raise InputError(f"„{original}“ ist keine gültige Zahl oder Rechnung.")


def _split_xy(body: str, original: str) -> tuple[str, str]:
    """Trennt „x,y“ bzw. „x;y“ in zwei Teile."""
    parts = body.split(";") if ";" in body else body.split(",")
    if len(parts) != 2:
        if ";" not in body and body.count(",") > 1:
            raise InputError(
                f"„{original}“ ist mehrdeutig. Bitte X und Y mit Semikolon trennen "
                "(z. B. 12,5;40) oder den Punkt als Dezimalzeichen nehmen (12.5,40)."
            )
        raise InputError(f"„{original}“ ist kein Punkt. Beispiel: 30,40 oder @10,0 oder @50<90.")
    return parts[0], parts[1]


def parse_point(text: str, last: Vec2 | None, rel_zero: Vec2) -> Vec2:
    """Liest einen Punkt aus der Tastatureingabe (Formate siehe Modulbeschreibung).

    ``last`` ist der zuletzt eingegebene Punkt, ``rel_zero`` der relative
    Nullpunkt. Relative Eingaben beziehen sich auf ``last``, wenn es den gibt,
    sonst auf ``rel_zero``.
    """
    original = text.strip()
    body = original.replace(" ", "")
    if not body:
        raise InputError("Leere Eingabe: Bitte einen Punkt eingeben, z. B. 30,40.")

    relative = False
    if body.startswith("@"):
        relative, body = True, body[1:]
    elif ".." in body:
        dx_text, _, dy_text = body.partition("..")
        body, relative = f"{dx_text};{dy_text}", True

    base = (last if last is not None else rel_zero) if relative else Vec2(0.0, 0.0)

    if "<" in body:
        length_text, _, angle_text = body.partition("<")
        if not length_text or not angle_text:
            raise InputError(f"„{original}“: Polar-Eingabe braucht Länge<Winkel, z. B. @50<90.")
        return Vec2.from_polar(eval_number(length_text), eval_number(angle_text), base)

    x_text, y_text = _split_xy(body, original)
    if not x_text or not y_text:
        raise InputError(f"„{original}“: X oder Y fehlt.")
    return Vec2(base.x + eval_number(x_text), base.y + eval_number(y_text))
