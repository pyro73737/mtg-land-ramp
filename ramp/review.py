"""Which cards the Review page steps through, and in what order."""
from __future__ import annotations

from .calc import Weights, compute
from .model import Card

DRAFTS, FLAGGED = "Drafts", "Needs review"
SCOPES = [DRAFTS, FLAGGED]
MOST_PLAYED, BEST_SCORE, BY_NAME = "Most played", "Best score", "Name"
ORDERS = [MOST_PLAYED, BEST_SCORE, BY_NAME]


def is_flagged(card: Card) -> bool:
    """Its notes or assumption ask for another look."""
    return "needs review" in f"{card.notes} {card.assumption}".lower()


def queue(cards: list[Card], info: dict, weights: Weights, *, scope: str = DRAFTS,
          order: str = MOST_PLAYED, query: str = "",
          categories: list[str] | None = None) -> list[Card]:
    """Rows to review. `info` maps a card's scryfall_key to its Scryfall data."""
    picked = []
    for c in cards:
        if not (is_flagged(c) if scope == FLAGGED else c.is_draft):
            continue
        if categories and c.category not in categories:
            continue
        i = info.get(c.scryfall_key)
        text = " ".join([c.name, c.variant, i.oracle_text if i else "", c.notes,
                         c.assumption]).lower()
        if query and query.lower() not in text:
            continue
        picked.append(c)

    def sort_key(c: Card):
        i = info.get(c.scryfall_key)
        popularity = (i.edhrec_rank if i else None) or 10**9
        if order == BY_NAME:
            return (c.name, c.variant)
        if order == BEST_SCORE:
            score = compute(c, i.cmc if i else None, weights).weighted
            return (score is None, score or 0.0, popularity, c.name, c.variant)
        return (popularity, c.name, c.variant)

    return sorted(picked, key=sort_key)


def position(ids: list[str], current: str | None, last: int) -> int:
    """Index of the current card. If it has left the queue (reviewed, deleted),
    stay at the same spot, so the next card slides into view."""
    if current in ids:
        return ids.index(current)
    return max(0, min(last, len(ids) - 1))
