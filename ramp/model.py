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
    "lands_sacrificed", "lands_temporary", "enters_tapped", "lands_to_hand", "land_filter",
    "repeatable", "scored", "assumption", "notes", "status", "category", "practicality",
]
# Columns added later; a CSV without them still loads (as blank).
OPTIONAL_COLUMNS = {"practicality"}
REVIEWED = "reviewed"
DRAFT = "draft"  # auto-drafted from rules text, not checked by a person yet


@dataclass(frozen=True)
class Card:
    name: str
    variant: str = ""
    set_code: str = ""
    collector_number: str = ""
    cost_override: float | None = None  # replaces CMC, e.g. Suspend cost
    extra_cost: float = 0.0             # activations, equip, replaying a land...
    extra_cost_note: str = ""
    mana_refund: float | None = None    # None = one per untapped land that enters
    lands_to_battlefield: float = 0.0   # lands that enter (before any sacrifice)
    lands_sacrificed: float = 0.0       # lands you lose as part of the effect
    lands_temporary: float = 0.0        # lands that enter but leave by end of turn
    enters_tapped: bool | None = None   # None when nothing hits the battlefield
    lands_to_hand: float = 0.0
    land_filter: str = "Basic"          # Basic, Forest, Any, Random, ...
    repeatable: bool = False
    scored: bool = True
    assumption: str = ""
    notes: str = ""
    status: str = REVIEWED
    category: str = ""
    practicality: int | None = None     # 1 (just works) to 10; None = use the suggestion

    @property
    def is_draft(self) -> bool:
        return self.status == DRAFT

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
        """Lands you end up with on the battlefield (e.g. Harrow: 2 enter, 1 sacrificed = 1;
        Will Riker: 2 enter, 2 temporary = 0)."""
        return self.lands_to_battlefield - self.lands_sacrificed - self.lands_temporary

    @property
    def temporary_mana_lands(self) -> float:
        """Temporary lands that make mana before they leave (only if they enter untapped)."""
        return self.lands_temporary if self.enters_tapped is False else 0.0

    @property
    def net_lands_to_battlefield_shown(self) -> float | None:
        """Net to BF for display. Blank (None) only when no lands enter at all;
        lands that enter and are all sacrificed show 0 (Will Riker)."""
        return self.net_lands_to_battlefield if self.lands_to_battlefield else None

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


def _rating(value: str, line: int) -> int | None:
    v = value.strip()
    if not v:
        return None
    if v.isdigit() and 1 <= int(v) <= 10:
        return int(v)
    raise ValueError(f"cards.csv line {line}: practicality must be a whole number from 1 to 10 "
                     f"or blank, got {value!r}")


def _fmt_num(x: float | None) -> str:
    return "" if x is None else f"{x:g}"


def _fmt_bool(x: bool | None) -> str:
    return "" if x is None else str(x).lower()


def to_row(c: Card) -> dict[str, str]:
    """A Card as a cards.csv row."""
    return {
        "name": c.name, "variant": c.variant, "set": c.set_code,
        "collector_number": c.collector_number, "cost_override": _fmt_num(c.cost_override),
        "extra_cost": _fmt_num(c.extra_cost), "extra_cost_note": c.extra_cost_note,
        "mana_refund": _fmt_num(c.mana_refund),
        "lands_to_battlefield": _fmt_num(c.lands_to_battlefield),
        "lands_sacrificed": _fmt_num(c.lands_sacrificed),
        "lands_temporary": _fmt_num(c.lands_temporary),
        "enters_tapped": _fmt_bool(c.enters_tapped), "lands_to_hand": _fmt_num(c.lands_to_hand),
        "land_filter": c.land_filter, "repeatable": _fmt_bool(c.repeatable),
        "scored": _fmt_bool(c.scored), "assumption": c.assumption, "notes": c.notes,
        "status": c.status, "category": c.category,
        "practicality": "" if c.practicality is None else str(c.practicality),
    }


def save_cards(path: str | Path, cards: list[Card]) -> None:
    """Rewrite cards.csv with these rows, in this order.

    Writes to a temporary file first, so a crash can't leave a half-written CSV.
    """
    path = Path(path)
    tmp = path.with_suffix(".csv.tmp")
    with open(tmp, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS, lineterminator="\n")
        w.writeheader()
        w.writerows(to_row(c) for c in cards)
    tmp.replace(path)


def update_card(path: str | Path, row_id: str, new: Card) -> None:
    """Replace one row (matched by name + variant), re-reading the file first so
    edits made elsewhere to other rows are kept."""
    cards = load_cards(path)
    ids = [c.row_id for c in cards]
    if row_id not in ids:
        raise KeyError(f"{row_id!r} is not in {path}")
    cards[ids.index(row_id)] = new
    save_cards(path, cards)


def delete_card(path: str | Path, row_id: str) -> Card:
    """Remove one row (re-reading the file first). Returns the removed card."""
    cards = load_cards(path)
    ids = [c.row_id for c in cards]
    if row_id not in ids:
        raise KeyError(f"{row_id!r} is not in {path}")
    removed = cards.pop(ids.index(row_id))
    save_cards(path, cards)
    return removed


def append_cards(path: str | Path, cards: list[Card]) -> None:
    """Add rows to the end of cards.csv, leaving existing rows untouched."""
    with open(path, newline="", encoding="utf-8") as f:
        header = next(csv.reader(f), [])
    if header != COLUMNS:  # an older file: rewrite it so the new rows line up
        save_cards(path, load_cards(path) + list(cards))
        return
    with open(path, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS, lineterminator="\n")
        w.writerows(to_row(c) for c in cards)


def load_cards(path: str | Path) -> list[Card]:
    cards: list[Card] = []
    seen: set[str] = set()
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        missing = set(COLUMNS) - OPTIONAL_COLUMNS - set(reader.fieldnames or [])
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
                lands_temporary=_num(row["lands_temporary"], "lands_temporary", line),
                enters_tapped=_bool(row["enters_tapped"], "enters_tapped", line, allow_blank=True),
                lands_to_hand=_num(row["lands_to_hand"], "lands_to_hand", line),
                land_filter=row["land_filter"].strip() or "Basic",
                repeatable=_bool(row["repeatable"] or "false", "repeatable", line),
                scored=_bool(row["scored"] or "true", "scored", line),
                assumption=row["assumption"].strip(),
                notes=row["notes"].strip(),
                status=row["status"].strip().lower() or REVIEWED,
                category=row["category"].strip(),
                practicality=_rating(row.get("practicality") or "", line),
            )
            if card.status not in (REVIEWED, DRAFT):
                raise ValueError(f"cards.csv line {line}: status must be "
                                 f"{REVIEWED!r} or {DRAFT!r}, got {card.status!r}")
            if card.lands_sacrificed + card.lands_temporary > card.lands_to_battlefield:
                raise ValueError(f"cards.csv line {line}: {card.name} sacrifices or loses more "
                                 "lands than enter the battlefield")
            if card.lands_to_battlefield > 0 and card.enters_tapped is None:
                raise ValueError(f"cards.csv line {line}: {card.name} puts lands onto the "
                                 "battlefield, so enters_tapped must be true or false")
            if card.row_id in seen:
                raise ValueError(f"cards.csv line {line}: duplicate row {card.name!r} "
                                 f"variant {card.variant!r}; give each a distinct variant")
            seen.add(card.row_id)
            cards.append(card)
    return cards
