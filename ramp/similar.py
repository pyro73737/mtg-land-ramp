"""Find cards that do the same thing at the same rate.

Cards are compared by their *shape*, not their size: Rampant Growth (2 mana,
1 tapped basic), Into the North (2 mana, 1 tapped snow land), Migration Path
(4 mana, 2 tapped basics) and Verdant Confluence (6 mana, 3 tapped basics)
all spend 2 mana per tapped land onto the battlefield, so they match.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from .calc import Metrics
from .model import Card


@dataclass(frozen=True)
class Profile:
    row_id: str
    name: str
    weighted: float | None   # mana per weighted land (the main score)
    bf_share: float          # 0 = all to hand, 1 = all to battlefield
    tapped: bool
    any_land: bool
    random: bool             # top-of-library chance effects
    repeatable: bool
    category: str
    edhrec_rank: int | None = None  # popularity: lower = more played


def profile(card: Card, m: Metrics, edhrec_rank: int | None = None) -> Profile:
    kept = card.net_lands_to_battlefield + card.lands_to_hand
    return Profile(
        row_id=card.row_id, name=card.name, weighted=m.weighted,
        bf_share=card.net_lands_to_battlefield / kept if kept > 0 else 0.0,
        tapped=bool(card.enters_tapped), any_land=card.any_land,
        random="Random" in card.land_filter, repeatable=card.repeatable,
        category=card.category, edhrec_rank=edhrec_rank,
    )


def distance(a: Profile, b: Profile) -> float:
    """0 = same shape. Score difference is compared on a log scale, so 1.0 vs
    1.2 counts about the same as 2.0 vs 2.4."""
    if a.weighted is None or b.weighted is None:
        # Net-zero cards (fetch lands, extra land drops): match on kind only.
        same_kind = a.weighted is None and b.weighted is None and a.category == b.category
        return 0.5 if same_kind else math.inf
    d = 2.0 * abs(math.log(max(a.weighted, 0.05)) - math.log(max(b.weighted, 0.05)))
    d += abs(a.bf_share - b.bf_share)
    d += 0.3 * (a.tapped != b.tapped) + 0.3 * (a.any_land != b.any_land)
    d += 0.4 * (a.random != b.random) + 0.2 * (a.repeatable != b.repeatable)
    return d


def similar(target: Profile, others: list[Profile], k: int = 6) -> list[tuple[Profile, float]]:
    """The k closest cards to `target` (other cards only, not its own variants).
    Equally close cards are ordered by popularity (EDHREC rank, most played first)."""
    scored = [(p, distance(target, p)) for p in others if p.name != target.name]
    scored = [(p, d) for p, d in scored if d != math.inf]
    return sorted(scored, key=lambda x: (round(x[1], 6), x[0].edhrec_rank or 10**9,
                                         x[0].name))[:k]
