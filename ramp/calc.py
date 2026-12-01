"""Cost-per-land calculations. Lower numbers are better (less mana per land).

Net CMC = (cost_override or the card's CMC) + extra_cost.
Mana from lands that enter untapped is NOT subtracted; untapped lands are
rewarded through the weight bonus instead.
"""
from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path

from .model import Card


@dataclass(frozen=True)
class Weights:
    hand: float = 1.0
    battlefield: float = 1.5
    untapped_bonus: float = 0.25
    any_land_bonus: float = 0.25

    @classmethod
    def load(cls, path: str | Path) -> "Weights":
        with open(path, "rb") as f:
            data = tomllib.load(f).get("weights", {})
        return cls(**{k: float(v) for k, v in data.items()})


@dataclass(frozen=True)
class Metrics:
    net_cmc: float | None
    per_battlefield: float | None  # Net CMC / lands to battlefield
    per_hand: float | None         # Net CMC / lands to hand
    per_fetched: float | None      # Net CMC / all lands fetched
    weighted_lands: float | None   # sum of lands x weight
    weighted: float | None         # Net CMC / weighted_lands


def net_cmc(card: Card, cmc: float | None) -> float | None:
    base = card.cost_override if card.cost_override is not None else cmc
    if base is None:
        return None
    return base + card.extra_cost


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
    return (card.lands_to_battlefield * battlefield_weight(card, w)
            + card.lands_to_hand * hand_weight(card, w))


def _ratio(num: float | None, den: float) -> float | None:
    if num is None or den <= 0:
        return None
    return num / den


def compute(card: Card, cmc: float | None, w: Weights) -> Metrics:
    net = net_cmc(card, cmc)
    if not card.scored:
        return Metrics(net, None, None, None, None, None)
    wl = weighted_lands(card, w)
    return Metrics(
        net_cmc=net,
        per_battlefield=_ratio(net, card.lands_to_battlefield),
        per_hand=_ratio(net, card.lands_to_hand),
        per_fetched=_ratio(net, card.lands_fetched),
        weighted_lands=wl,
        weighted=_ratio(net, wl),
    )


def _fmt(x: float) -> str:
    return f"{x:g}"


def explain(card: Card, cmc: float | None, w: Weights) -> list[str]:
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
    lines.append(f"Net CMC = {base}{extra} = {_fmt(net) if net is not None else '?'}")
    if not card.scored:
        lines.append("Not scored: this effect doesn't fit the cost-per-land model.")
        return lines
    parts = []
    if card.lands_to_battlefield:
        state = "tapped" if card.enters_tapped else "untapped"
        parts.append(f"{_fmt(card.lands_to_battlefield)} to battlefield ({state}) "
                     f"x {_fmt(battlefield_weight(card, w))}")
    if card.lands_to_hand:
        parts.append(f"{_fmt(card.lands_to_hand)} to hand x {_fmt(hand_weight(card, w))}")
    wl = weighted_lands(card, w)
    lines.append(f"Weighted lands = {' + '.join(parts) or '0'} = {_fmt(wl)}")
    m = compute(card, cmc, w)
    if m.weighted is not None:
        lines.append(f"Weighted score = {_fmt(net)} / {_fmt(wl)} = {m.weighted:.3f}")
    return lines
