"""Which cards the Review page steps through, and in what order."""
from __future__ import annotations

from .calc import Weights, compute
from .model import Card
from .rating import suggest

DRAFTS, FLAGGED, RATINGS = "Drafts", "Needs review", "Ratings to check"
SCOPES = [DRAFTS, FLAGGED, RATINGS]
MOST_PLAYED, BEST_SCORE, BY_NAME = "Most played", "Best score", "Name"
ORDERS = [MOST_PLAYED, BEST_SCORE, BY_NAME]


def is_flagged(card: Card) -> bool:
    """Its notes or assumption ask for another look."""
    return "needs review" in f"{card.notes} {card.assumption}".lower()


def needs_rating_check(card: Card, info, weights: Weights) -> bool:
    """A suggested rating above 1 is moving this card down, and you haven't set one."""
    if card.practicality is not None or info is None:
        return False
    suggested = suggest(card, info).rating
    return suggested > 1 and compute(card, info.cmc, weights, suggested).weighted is not None


def queue(cards: list[Card], info: dict, weights: Weights, *, scope: str = DRAFTS,
          order: str = MOST_PLAYED, query: str = "",
          categories: list[str] | None = None) -> list[Card]:
    """Rows to review. `info` maps a card's scryfall_key to its Scryfall data."""
    picked = []
    for c in cards:
        if scope == RATINGS:
            wanted = needs_rating_check(c, info.get(c.scryfall_key), weights)
        else:
            wanted = is_flagged(c) if scope == FLAGGED else c.is_draft
        if not wanted:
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
            score = compute(c, i.cmc if i else None, weights, suggest(c, i).rating).realistic
            return (score is None, score or 0.0, popularity, c.name, c.variant)
        return (popularity, c.name, c.variant)

    return sorted(picked, key=sort_key)


def position(ids: list[str], current: str | None, last: int) -> int:
    """Index of the current card. If it has left the queue (reviewed, deleted),
    stay at the same spot, so the next card slides into view."""
    if current in ids:
        return ids.index(current)
    return max(0, min(last, len(ids) - 1))
