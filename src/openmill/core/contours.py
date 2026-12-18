"""Konturen bilden: lose Linien und Bögen zu geschlossenen Polylinien verketten.

Vorgehen (bewusst einfach gehalten, damit es nachvollziehbar bleibt):

1. Geschlossene Elemente (Kreis, geschlossene Polylinie) sind schon Konturen.
2. Offene Elemente werden zu Ketten aus Teilstücken.
3. Eine Kette wächst an ihrem Ende (und danach am Anfang), solange ein freies
   Element mit einem Endpunkt näher als ``tol`` liegt. Bei mehreren Kandidaten
   gewinnt der nächste. Passt ein Element nur verkehrt herum, wird es umgedreht.
4. Treffen sich Anfang und Ende der Kette (Abstand ≤ ``tol``), ist die Kontur
   geschlossen. Sonst wird die Kette als offen gemeldet.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field

from openmill.core.document import Document
from openmill.core.entities import (
    Arc,
    Circle,
    Entity,
    Polyline,
    Segment,
    circle_to_polyline,
    is_closed,
    polyline_from_segments,
    segments_of,
)
from openmill.core.units import fmt_num, new_id
from openmill.core.vec import Vec2


@dataclass
class ContourResult:
    """Ergebnis von :func:`build_contours`."""

    contours: list[Polyline] = field(default_factory=list)
    """Geschlossene Konturen."""
    open_chains: list[Polyline] = field(default_factory=list)
    """Ketten, die sich nicht schließen ließen."""
    messages: list[str] = field(default_factory=list)
    """Deutsche Meldungen zu offenen Ketten."""
    sources: dict[str, list[str]] = field(default_factory=dict)
    """Zu jeder Kontur (ID) die IDs der Elemente, aus denen sie besteht."""


@dataclass
class _Piece:
    """Ein offenes Element als Kette von Teilstücken."""

    source_id: str
    layer: str
    segs: list[Segment]

    @property
    def start(self) -> Vec2:
        return self.segs[0].start

    @property
    def end(self) -> Vec2:
        return self.segs[-1].end

    def reversed(self) -> _Piece:
        return _Piece(self.source_id, self.layer, [s.reversed() for s in reversed(self.segs)])


def _fmt_point(p: Vec2) -> str:
    return f"({fmt_num(p.x)} | {fmt_num(p.y)})"


def _take_nearest(pool: list[_Piece], point: Vec2, tol: float, at_end: bool) -> _Piece | None:
    """Sucht im Vorrat das Element, dessen passender Endpunkt ``point`` am nächsten liegt.

    ``at_end=True``: Die Kette wächst am Ende, das Element muss mit seinem
    Anfang anschließen (oder umgedreht mit seinem Ende). Das gefundene Element
    wird aus dem Vorrat entfernt und richtig herum zurückgegeben.
    """
    best: tuple[float, int, bool] | None = None  # (Abstand, Index, umdrehen?)
    for i, piece in enumerate(pool):
        straight = piece.start if at_end else piece.end
        flipped = piece.end if at_end else piece.start
        candidates = ((point.distance_to(straight), False), (point.distance_to(flipped), True))
        for dist, flip in candidates:
            if dist <= tol and (best is None or dist < best[0]):
                best = (dist, i, flip)
    if best is None:
        return None
    piece = pool.pop(best[1])
    return piece.reversed() if best[2] else piece


def build_contours(entities: list[Entity], tol: float = 0.01) -> ContourResult:
    """Verkettet Elemente zu geschlossenen Konturen und meldet offene Ketten."""
    result = ContourResult()
    pool: list[_Piece] = []

    for e in entities:
        if is_closed(e):
            if isinstance(e, Circle):
                result.contours.append(circle_to_polyline(e))
            elif isinstance(e, Arc):
                result.contours.append(
                    polyline_from_segments(e.id, e.layer, segments_of(e), closed=True)
                )
            elif isinstance(e, Polyline):
                result.contours.append(e)
            result.sources[result.contours[-1].id] = [e.id]
            continue
        segs = [s for s in segments_of(e) if s.length() > 0.0]
        if segs:
            pool.append(_Piece(e.id, e.layer, segs))

    while pool:
        first = pool.pop(0)
        chain = list(first.segs)
        source_ids = [first.source_id]

        # Am Ende anhängen, solange etwas passt
        while (nxt := _take_nearest(pool, chain[-1].end, tol, at_end=True)) is not None:
            chain.extend(nxt.segs)
            source_ids.append(nxt.source_id)

        # Falls noch offen: am Anfang voranstellen
        if chain[-1].end.distance_to(chain[0].start) > tol:
            while (prv := _take_nearest(pool, chain[0].start, tol, at_end=False)) is not None:
                chain[:0] = prv.segs
                source_ids.insert(0, prv.source_id)

        gap = chain[-1].end.distance_to(chain[0].start)
        new = source_ids[0] if len(source_ids) == 1 else new_id()
        closes = gap <= tol and (len(chain) > 1 or chain[0].is_arc)
        if closes:
            result.contours.append(polyline_from_segments(new, first.layer, chain, closed=True))
            result.sources[new] = list(source_ids)
        else:
            result.open_chains.append(polyline_from_segments(new, first.layer, chain, closed=False))
            result.messages.append(
                f"Kontur nicht geschlossen: Lücke {fmt_num(gap)} mm zwischen "
                f"{_fmt_point(chain[-1].end)} und {_fmt_point(chain[0].start)} "
                f"(erlaubt sind {fmt_num(tol)} mm)."
            )
    return result


def cam_contours(doc: Document, tol: float = 0.01) -> ContourResult:
    """Konturen für die Fräsbahnen: wie :func:`build_contours`, aber ohne Hilfslinien.

    Elemente auf Ebenen mit ``construction=True`` werden nie gefräst (M2.7).
    """
    return build_contours(doc.cam_entities(), tol)


def contour_of(entities: Sequence[Entity], entity_id: str, tol: float = 0.01) -> tuple[
    Polyline, list[str]
] | None:
    """Geschlossene Kontur, zu der das Element ``entity_id`` gehört.

    Ein geschlossenes Element (Kreis, geschlossene Polylinie) ist selbst die
    Kontur; Linien und Bögen, die zusammen eine geschlossene Kette bilden,
    zählen als eine Kontur. Liefert (Kontur, IDs der beteiligten Elemente).
    """
    target = next((e for e in entities if e.id == entity_id), None)
    if target is None:
        return None
    pool = [target] if is_closed(target) else [e for e in entities if not is_closed(e)]
    res = build_contours(pool, tol)
    for c in res.contours:
        ids = res.sources.get(c.id, [])
        if entity_id in ids:
            return c, ids
    return None
