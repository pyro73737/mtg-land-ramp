"""Find land ramp / land draw cards on Scryfall that aren't in cards.csv yet.

Uses /cards/search, which returns one result per card (not every printing),
175 per page. Pages are fetched one at a time with a pause between, well
under Scryfall's ~10 requests/second guideline.
"""
from __future__ import annotations

import csv
import re
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable

import requests

from .model import Card
from .scryfall import API, DELAY, HEADERS, CardInfo, parse_card

# Scryfall's community tags plus a rules-text search to catch untagged cards.
QUERIES = {
    "tag: land-ramp": "f:commander otag:land-ramp",
    "tag: tutor-land": "f:commander otag:tutor-land",
    "text: search for land": (
        'f:commander o:search (o:"land card" or o:"forest card" or o:"plains card" '
        'or o:"island card" or o:"swamp card" or o:"mountain card" or o:"gate card" '
        'or o:"desert card")'),
}

FETCH_LAND = "Fetch land (replaces itself)"
LANDCYCLING = "Landcycling (to hand)"
EXTRA_DROPS = "Extra land drops"
RECURSION = "Land recursion"
REMOVAL = "Removal (target's controller gets a land)"
TO_BATTLEFIELD = "Land to battlefield"
TO_HAND = "Land to hand"
BOTH = "Land to battlefield and hand"
OTHER = "Other"
CATEGORIES = [TO_BATTLEFIELD, TO_HAND, BOTH, EXTRA_DROPS, RECURSION, LANDCYCLING,
              REMOVAL, FETCH_LAND, OTHER]
HIDDEN_BY_DEFAULT = [FETCH_LAND, LANDCYCLING, REMOVAL, OTHER]


def categorize(info: CardInfo) -> str:
    """Best guess at what kind of land effect a card has, from its rules text."""
    return categorize_text(info.type_line, info.oracle_text)


def categorize_text(type_line: str, oracle_text: str) -> str:
    text = oracle_text.lower()
    is_land = "Land" in type_line.split("—")[0]
    if is_land and "sacrifice" in text and "search" in text and not re.search(
            r"up to (two|three|x)|two basic", text):
        return FETCH_LAND
    if re.search(r"\b(?:basic land|land|plains|island|swamp|mountain|forest|desert|wastes)"
                 r"cycling\b|when you cycle", text):
        return LANDCYCLING
    if re.search(r"(its|that permanent's|that creature's) controller (may )?search"
                 r"|that player may search", text):
        return REMOVAL
    if re.search(r"additional land|play lands? from|land card from your hand onto", text):
        return EXTRA_DROPS
    if re.search(r"land cards? from your graveyard", text):
        return RECURSION
    bf = bool(re.search(r"onto the battlefield", text))
    hand = bool(re.search(r"into your hand", text))
    if bf and hand:
        return BOTH
    if bf:
        return TO_BATTLEFIELD
    if hand:
        return TO_HAND
    return OTHER


@dataclass
class Candidate:
    name: str
    category: str
    cmc: float
    mana_cost: str
    identity: str
    type_line: str
    edhrec_rank: int | None
    price_usd: str | None
    scryfall_uri: str
    image: str
    matched: str
    oracle_text: str


def search(query: str, session: requests.Session) -> list[dict]:
    """All pages of one Scryfall search (unique cards only)."""
    out: list[dict] = []
    url, params = f"{API}/cards/search", {"q": query, "unique": "cards"}
    while url:
        r = session.get(url, params=params, timeout=30)
        if r.status_code == 404:  # Scryfall's "no cards found"
            break
        r.raise_for_status()
        page = r.json()
        out.extend(page.get("data", []))
        url, params = (page.get("next_page"), None) if page.get("has_more") else (None, None)
        time.sleep(DELAY)
    return out


def known_names(cards: Iterable[Card], infos: Iterable[CardInfo]) -> set[str]:
    """Every name (and face name) already in the project, lowercased."""
    names = {c.name.lower() for c in cards}
    for i in infos:
        names.add(i.name.lower())
        names.update(part.strip().lower() for part in i.name.split("//"))
    return names


def find_missing(cards: Iterable[Card], infos: Iterable[CardInfo], *,
                 session: requests.Session | None = None,
                 queries: dict[str, str] = QUERIES,
                 excluded: Iterable[str] = ()) -> list[Candidate]:
    """Cards Scryfall finds that aren't in cards.csv and aren't in the excluded list."""
    s = session or requests.Session()
    s.headers.update(HEADERS)
    known = known_names(cards, infos) | {n.lower() for n in excluded}
    found: dict[str, tuple[CardInfo, list[str]]] = {}
    for label, q in queries.items():
        for data in search(q, s):
            info = parse_card(data)
            front = info.name.split("//")[0].strip().lower()
            if info.name.lower() in known or front in known:
                continue
            found.setdefault(info.name, (info, []))[1].append(label)
    out = [Candidate(
        name=i.name, category=categorize(i), cmc=i.cmc, mana_cost=i.mana_cost,
        identity=i.identity, type_line=i.type_line, edhrec_rank=i.edhrec_rank,
        price_usd=i.price_usd, scryfall_uri=i.scryfall_uri, image=i.image_normal,
        matched="; ".join(m), oracle_text=i.oracle_text) for i, m in found.values()]
    return sorted(out, key=lambda c: (c.edhrec_rank or 10**9, c.name))


FIELDS = list(Candidate.__dataclass_fields__)


def save(candidates: list[Candidate], path: str | Path) -> None:
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, lineterminator="\n")
        w.writeheader()
        w.writerows(asdict(c) for c in candidates)


def load(path: str | Path) -> list[Candidate]:
    if not Path(path).exists():
        return []
    out = []
    with open(path, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            r["cmc"] = float(r["cmc"] or 0)
            r["edhrec_rank"] = int(r["edhrec_rank"]) if r["edhrec_rank"] else None
            r["price_usd"] = r["price_usd"] or None
            out.append(Candidate(**r))
    return out
