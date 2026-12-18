"""Reihenfolge der Bearbeitungen (M7.5).

Regeln, in dieser Rangfolge:

1. Nach Werkzeug gruppieren, Werkzeuge in der Reihenfolge ihres ersten
   Auftretens (so wenig Werkzeugwechsel wie möglich).
2. Innerhalb eines Werkzeugs: Taschen, dann Innenkonturen, dann Konturen auf
   der Linie, zuletzt Außenkonturen (das Teil bleibt so lange wie möglich fest).
3. Sonst bleibt die Reihenfolge des Benutzers erhalten (stabil sortiert).
"""

from __future__ import annotations

from openmill.cam.operations import Operation

_RANK = {("pocket", ""): 0, ("profile", "inside"): 1, ("profile", "on"): 2,
         ("profile", "outside"): 3}


def _rank(op: Operation) -> int:
    side = op.side if op.type == "profile" else ""
    return _RANK.get((op.type, side), 2)


def order_operations(ops: list[Operation]) -> list[Operation]:
    """Bearbeitungen in Fräsreihenfolge (siehe Modulbeschreibung)."""
    first: dict[str, int] = {}
    for k, op in enumerate(ops):
        first.setdefault(op.tool, k)
    return sorted(ops, key=lambda op: (first[op.tool], _rank(op)))
