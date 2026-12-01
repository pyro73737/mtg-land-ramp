"""Card records as authored in data/cards.csv.

Only judgment calls live in the CSV. Facts Scryfall knows (CMC, colors,
type line, oracle text, images) come from ramp.scryfall instead.
"""
from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path

COLUMNS = [
    "name", "variant", "set", "collector_number", "cost_override",
    "extra_cost", "extra_cost_note", "mana_refund", "lands_to_battlefield",
    "lands_sacrificed", "enters_tapped", "lands_to_hand", "land_filter",
    "repeatable", "scored", "assumption", "notes",
]


@dataclass(frozen=True)
class Card:
    name: str
    variant: str = ""
    set_code: str = ""
    collector_number: str = ""
    cost_override: float | None = None  # replaces CMC, e.g. Suspend cost
    extra_cost: float = 0.0             # activations, equip, land drops...
    extra_cost_note: str = ""
    mana_refund: float | None = None    # None = one per untapped land that enters
    lands_to_battlefield: float = 0.0   # lands that enter (before any sacrifice)
    lands_sacrificed: float = 0.0       # lands you lose as part of the effect
    enters_tapped: bool | None = None   # None when nothing hits the battlefield
    lands_to_hand: float = 0.0
    land_filter: str = "Basic"          # Basic, Forest, Any, Random, ...
    repeatable: bool = False
    scored: bool = True
    assumption: str = ""
    notes: str = ""

    @property
    def row_id(self) -> str:
        """Unique id for this row (a card can appear once per variant)."""
        return f"{self.name}|{self.variant}"

    @property
    def scryfall_key(self) -> str:
        """Cache key for the card's Scryfall data (shared across variants)."""
        if self.set_code and self.collector_number:
            return f"{self.set_code.lower()}/{self.collector_number}"
        return f"name:{self.name.lower()}"

    @property
    def any_land(self) -> bool:
        return self.land_filter.strip().lower() == "any"

    @property
    def net_lands_to_battlefield(self) -> float:
        """Lands you end up with on the battlefield (e.g. Harrow: 2 enter, 1 sacrificed = 1)."""
        return self.lands_to_battlefield - self.lands_sacrificed

    @property
    def refund(self) -> float:
        """Mana you get back right away: by default one per land that enters untapped."""
        if self.mana_refund is not None:
            return self.mana_refund
        return self.lands_to_battlefield if self.enters_tapped is False else 0.0

    @property
    def lands_fetched(self) -> float:
        return self.net_lands_to_battlefield + self.lands_to_hand


def _bool(value: str, field: str, line: int, *, allow_blank: bool = False) -> bool | None:
    v = value.strip().lower()
    if v in ("true", "yes", "y", "1"):
        return True
    if v in ("false", "no", "n", "0"):
        return False
    if v in ("", "n/a") and allow_blank:
        return None
    raise ValueError(f"cards.csv line {line}: {field} must be true/false, got {value!r}")


def _num(value: str, field: str, line: int, *, default: float | None = 0.0) -> float | None:
    v = value.strip()
    if v == "":
        return default
    try:
        return float(v)
    except ValueError:
        raise ValueError(f"cards.csv line {line}: {field} must be a number, got {value!r}") from None


def load_cards(path: str | Path) -> list[Card]:
    cards: list[Card] = []
    seen: set[str] = set()
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        missing = set(COLUMNS) - set(reader.fieldnames or [])
        if missing:
            raise ValueError(f"cards.csv is missing columns: {sorted(missing)}")
        for line, row in enumerate(reader, start=2):
            if not row["name"].strip():
                continue
            card = Card(
                name=row["name"].strip(),
                variant=row["variant"].strip(),
                set_code=row["set"].strip(),
                collector_number=row["collector_number"].strip(),
                cost_override=_num(row["cost_override"], "cost_override", line, default=None),
                extra_cost=_num(row["extra_cost"], "extra_cost", line),
                extra_cost_note=row["extra_cost_note"].strip(),
                mana_refund=_num(row["mana_refund"], "mana_refund", line, default=None),
                lands_to_battlefield=_num(row["lands_to_battlefield"], "lands_to_battlefield", line),
                lands_sacrificed=_num(row["lands_sacrificed"], "lands_sacrificed", line),
                enters_tapped=_bool(row["enters_tapped"], "enters_tapped", line, allow_blank=True),
                lands_to_hand=_num(row["lands_to_hand"], "lands_to_hand", line),
                land_filter=row["land_filter"].strip() or "Basic",
                repeatable=_bool(row["repeatable"] or "false", "repeatable", line),
                scored=_bool(row["scored"] or "true", "scored", line),
                assumption=row["assumption"].strip(),
                notes=row["notes"].strip(),
            )
            if card.lands_to_battlefield > 0 and card.enters_tapped is None:
                raise ValueError(f"cards.csv line {line}: {card.name} puts lands onto the "
                                 "battlefield, so enters_tapped must be true or false")
            if card.row_id in seen:
                raise ValueError(f"cards.csv line {line}: duplicate row {card.name!r} "
                                 f"variant {card.variant!r}; give each a distinct variant")
            seen.add(card.row_id)
            cards.append(card)
    return cards
