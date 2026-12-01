"""Scryfall lookups with a local JSON cache.

Scryfall is the source of truth for card facts (name spelling, CMC, colors,
type line, oracle text). See https://scryfall.com/docs/api — requests must
send a User-Agent and Accept header and stay under ~10 requests/second.
"""
from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

import requests

from .model import Card

API = "https://api.scryfall.com"
HEADERS = {"User-Agent": "mtg-land-ramp/0.1", "Accept": "application/json"}
BATCH = 75          # max identifiers per /cards/collection request
DELAY = 0.1         # seconds between requests
COLOR_ORDER = "WUBRG"


@dataclass
class CardInfo:
    name: str
    cmc: float
    mana_cost: str
    color_identity: list[str]
    type_line: str
    oracle_text: str
    scryfall_uri: str
    image_small: str
    image_normal: str
    set: str
    collector_number: str
    edhrec_rank: int | None = None
    price_usd: str | None = None
    commander_legal: bool = True
    # One image per face for double-faced cards (transform, modal DFC); empty
    # for single-faced, split and adventure cards (one printed face).
    face_images: list[str] = field(default_factory=list)
    face_names: list[str] = field(default_factory=list)
    fetched_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    @property
    def identity(self) -> str:
        """Color identity in WUBRG order, or 'C' for colorless."""
        return "".join(c for c in COLOR_ORDER if c in self.color_identity) or "C"


def parse_card(data: dict) -> CardInfo:
    faces = data.get("card_faces") or []
    images = data.get("image_uris") or (faces[0].get("image_uris", {}) if faces else {})
    oracle = data.get("oracle_text")
    if oracle is None:
        oracle = "\n\n".join(f"{f['name']}: {f.get('oracle_text', '')}" for f in faces)
    mana_cost = data.get("mana_cost")
    if mana_cost is None:
        mana_cost = " // ".join(f.get("mana_cost", "") for f in faces)
    return CardInfo(
        name=data["name"],
        cmc=float(data.get("cmc", 0)),
        mana_cost=mana_cost,
        color_identity=list(data.get("color_identity", [])),
        type_line=data.get("type_line", ""),
        oracle_text=oracle,
        scryfall_uri=data.get("scryfall_uri", ""),
        image_small=images.get("small", ""),
        image_normal=images.get("normal", ""),
        set=data.get("set", ""),
        collector_number=data.get("collector_number", ""),
        edhrec_rank=data.get("edhrec_rank"),
        price_usd=(data.get("prices") or {}).get("usd"),
        commander_legal=(data.get("legalities") or {}).get("commander") == "legal",
        face_images=[f["image_uris"]["normal"] for f in faces if f.get("image_uris")]
        if len([f for f in faces if f.get("image_uris")]) > 1 else [],
        face_names=[f.get("name", "") for f in faces if f.get("image_uris")]
        if len([f for f in faces if f.get("image_uris")]) > 1 else [],
    )


class Cache:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.cards: dict[str, CardInfo] = {}
        if self.path.exists():
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            self.cards = {k: CardInfo(**v) for k, v in raw.items()}

    def get(self, card: Card) -> CardInfo | None:
        return self.cards.get(card.scryfall_key)

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        data = {k: asdict(v) for k, v in sorted(self.cards.items())}
        self.path.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")


def _identifier(card: Card) -> dict:
    if card.set_code and card.collector_number:
        return {"set": card.set_code.lower(), "collector_number": card.collector_number}
    return {"name": card.name}


def _result_keys(info: CardInfo) -> set[str]:
    names = {info.name.lower(), *(n.strip().lower() for n in info.name.split("//"))}
    return {f"{info.set}/{info.collector_number}", *(f"name:{n}" for n in names)}


def fetch(cards: Iterable[Card], cache: Cache, *, refresh: bool = False,
          session: requests.Session | None = None) -> list[str]:
    """Fill the cache for the given cards. Returns names Scryfall couldn't find."""
    s = session or requests.Session()
    s.headers.update(HEADERS)
    pending: dict[str, Card] = {}
    for c in cards:
        if refresh or c.scryfall_key not in cache.cards:
            pending.setdefault(c.scryfall_key, c)
    todo = list(pending.values())
    for i in range(0, len(todo), BATCH):
        if i:
            time.sleep(DELAY)
        batch = todo[i:i + BATCH]
        r = s.post(f"{API}/cards/collection",
                   json={"identifiers": [_identifier(c) for c in batch]}, timeout=30)
        r.raise_for_status()
        for data in r.json().get("data", []):
            info = parse_card(data)
            for key in _result_keys(info) & pending.keys():
                cache.cards[key] = info

    # Retry misses with a fuzzy name search, which tolerates typos.
    missing: list[str] = []
    for key, c in pending.items():
        if key in cache.cards:
            continue
        time.sleep(DELAY)
        r = s.get(f"{API}/cards/named", params={"fuzzy": c.name}, timeout=30)
        if r.status_code == 200:
            cache.cards[key] = parse_card(r.json())
        else:
            missing.append(c.name)
    cache.save()
    return missing
