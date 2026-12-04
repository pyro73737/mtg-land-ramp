"""Cost-per-land calculations. Lower numbers are better (less mana per land).

Fetch Cost = (cost_override or the card's CMC) + extra_cost - mana refund.
The refund is mana you get back right away, by default one per land that
enters untapped (Harrow: 3 - 2 = 1). Lands are counted net of any you
sacrifice, so Harrow scores 1 land, not 2.

The weighted score never divides less than FREE_COST: a free card would
otherwise score 0 however many lands it got.

The realistic score divides the weighted score by the chance the effect really
happens, given by the card's practicality rating (see ramp/rating.py).
"""
from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path

from .model import Card

# Lowest cost the weighted score uses. At 0 mana or less it shrinks further
# with mana back: 0.25 / (1 - Fetch Cost), so -1 counts as half of free.
FREE_COST = 0.25

# Chance the land effect happens for ratings 1 to 10 (1 = it just works).
CHANCE = (1.0, 0.95, 0.85, 0.70, 0.55, 0.45, 0.35, 0.25, 0.15, 0.05)


@dataclass(frozen=True)
class Weights:
    hand: float = 1.0
    battlefield: float = 1.5
    untapped_bonus: float = 0.0  # untapped already counts via Fetch Cost (mana back)
    any_land_bonus: float = 0.25
    temporary: float = 0.1  # untapped land that's gone by end of turn
    chance: tuple[float, ...] = CHANCE  # by practicality rating, 1 to 10

    @classmethod
    def load(cls, path: str | Path) -> "Weights":
        with open(path, "rb") as f:
            data = tomllib.load(f)
        values = {k: float(v) for k, v in data.get("weights", {}).items()}
        percent = data.get("practicality", {}).get("chance")
        if percent is not None:
            if len(percent) != len(CHANCE) or not all(0 < p <= 100 for p in percent):
                raise ValueError(f"{path}: [practicality] chance needs {len(CHANCE)} "
                                 "percentages above 0 and at most 100")
            values["chance"] = tuple(p / 100 for p in percent)
        return cls(**values)


@dataclass(frozen=True)
class Metrics:
    net_cmc: float | None
    per_battlefield: float | None  # Fetch Cost / lands to battlefield
    per_hand: float | None         # Fetch Cost / lands to hand
    per_fetched: float | None      # Fetch Cost / all lands fetched
    weighted_lands: float | None   # sum of lands x weight
    weighted: float | None         # score_cost(Fetch Cost) / weighted_lands
    rating: int = 1                # practicality, 1 (just works) to 10
    realistic: float | None = None  # weighted / chance(rating)


def net_cmc(card: Card, cmc: float | None) -> float | None:
    base = card.cost_override if card.cost_override is not None else cmc
    if base is None:
        return None
    return base + card.extra_cost - card.refund


def score_cost(net: float | None) -> float | None:
    """The cost the weighted score divides: Fetch Cost, except for free cards."""
    if net is None:
        return None
    if net <= 0:
        return FREE_COST / (1 - net)
    return max(net, FREE_COST)


def battlefield_weight(card: Card, w: Weights) -> float:
    weight = w.battlefield
    if card.enters_tapped is False:
        weight += w.untapped_bonus
    if card.any_land:
        weight += w.any_land_bonus
    return weight


def hand_weight(card: Card, w: Weights) -> float:
    return w.hand + (w.any_land_bonus if card.any_land else 0.0)


def weighted_lands(card: Card, w: Weights) -> float:
    return (card.net_lands_to_battlefield * battlefield_weight(card, w)
            + card.lands_to_hand * hand_weight(card, w)
            + card.temporary_mana_lands * w.temporary)


def _ratio(num: float | None, den: float) -> float | None:
    if num is None or den <= 0:
        return None
    return num / den


def compute(card: Card, cmc: float | None, w: Weights, suggested: int = 1) -> Metrics:
    """All the numbers for one row. `suggested` is the practicality rating to
    use when the card doesn't set its own."""
    net = net_cmc(card, cmc)
    rating = card.practicality if card.practicality is not None else suggested
    if not card.scored:
        return Metrics(net, None, None, None, None, None, rating)
    wl = weighted_lands(card, w)
    weighted = _ratio(score_cost(net), wl)
    return Metrics(
        net_cmc=net,
        per_battlefield=_ratio(net, card.net_lands_to_battlefield),
        per_hand=_ratio(net, card.lands_to_hand),
        per_fetched=_ratio(net, card.lands_fetched),
        weighted_lands=wl,
        weighted=weighted,
        rating=rating,
        realistic=None if weighted is None else weighted / w.chance[rating - 1],
    )


def _fmt(x: float) -> str:
    return f"{x:g}"


def explain(card: Card, cmc: float | None, w: Weights, suggested: int = 1) -> list[str]:
    """Human-readable breakdown of how the numbers were reached."""
    lines: list[str] = []
    net = net_cmc(card, cmc)
    if card.cost_override is not None:
        base = f"alternate cost {_fmt(card.cost_override)}"
    else:
        base = f"CMC {_fmt(cmc)}" if cmc is not None else "CMC unknown"
    if card.extra_cost:
        extra = f" + {_fmt(card.extra_cost)}"
        if card.extra_cost_note:
            extra += f" ({card.extra_cost_note})"
    else:
        extra = ""
    if card.refund:
        why = ("untapped land" + ("s" if card.lands_to_battlefield != 1 else "")
               if card.mana_refund is None else "mana back")
        extra += f" - {_fmt(card.refund)} ({why})"
    lines.append(f"Fetch Cost = {base}{extra} = {_fmt(net) if net is not None else '?'}")
    if not card.scored:
        lines.append("Not scored: this effect doesn't fit the cost-per-land model.")
        return lines
    parts = []
    if card.lands_to_battlefield:  # show it even when every land is sacrificed
        state = "tapped" if card.enters_tapped else "untapped"
        count = _fmt(card.net_lands_to_battlefield)
        if card.lands_sacrificed or card.lands_temporary:
            count = f"({_fmt(card.lands_to_battlefield)} enter"
            if card.lands_sacrificed:
                count += f" - {_fmt(card.lands_sacrificed)} sacrificed"
            if card.lands_temporary:
                count += f" - {_fmt(card.lands_temporary)} temporary"
            count += ")"
        parts.append(f"{count} to battlefield ({state}) x {_fmt(battlefield_weight(card, w))}")
        if card.lands_temporary:
            if card.temporary_mana_lands:
                parts.append(f"{_fmt(card.lands_temporary)} temporary (one turn of mana) "
                             f"x {_fmt(w.temporary)}")
            else:
                parts.append(f"{_fmt(card.lands_temporary)} temporary (enter tapped, "
                             "no mana) x 0")
    if card.lands_to_hand:
        parts.append(f"{_fmt(card.lands_to_hand)} to hand x {_fmt(hand_weight(card, w))}")
    wl = weighted_lands(card, w)
    lines.append(f"Weighted lands = {' + '.join(parts) or '0'} = {_fmt(wl)}")
    m = compute(card, cmc, w, suggested)
    if m.weighted is not None:
        cost = score_cost(net)
        if cost != net:
            how = (f"{_fmt(FREE_COST)} / (1 - Fetch Cost) = {_fmt(cost)}" if net <= 0
                   else f"the minimum, {_fmt(FREE_COST)}")
            lines.append(f"Cost used for the score (free cards) = {how}")
        lines.append(f"Weighted score = {_fmt(cost)} / {_fmt(wl)} = {m.weighted:.3f}")
        chance = w.chance[m.rating - 1]
        source = "set by you" if card.practicality is not None else "suggested"
        lines.append(f"Rating {m.rating} ({source}) = {_fmt(chance * 100)}% chance it happens")
        lines.append(f"Realistic score = {m.weighted:.3f} / {_fmt(chance * 100)}% "
                     f"= {m.realistic:.3f}")
    elif wl <= 0:
        lines.append("No score: no lands are kept and none make mana before leaving")
    return lines
