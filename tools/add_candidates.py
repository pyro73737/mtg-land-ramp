"""Draft a cards.csv row for every card in data/candidates.csv that isn't there yet.

Usage:  .venv\\Scripts\\python tools\\add_candidates.py
Rows are appended with status=draft so they can be checked on the app's Review
page, except plain fetch lands and extra land drops, which never net a land and
are added as reviewed. Existing rows are never changed.
"""
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from ramp import candidates as cand  # noqa: E402
from ramp.draft import draft_card  # noqa: E402
from ramp.excluded import load_excluded  # noqa: E402
from ramp.model import REVIEWED, append_cards, load_cards  # noqa: E402
from ramp.scryfall import Cache, CardInfo, fetch  # noqa: E402

CARDS = ROOT / "data" / "cards.csv"
existing = load_cards(CARDS)
cache = Cache(ROOT / "data" / "scryfall_cache.json")
# Only cards already in cards.csv count as known (the cache may hold others),
# plus cards you deleted and chose not to see again.
known = cand.known_names(existing, [i for c in existing if (i := cache.get(c))])
known |= set(load_excluded(ROOT / "data" / "excluded.csv"))

drafts = []
for c in cand.load(ROOT / "data" / "candidates.csv"):
    if c.name.lower() in known or c.name.split("//")[0].strip().lower() in known:
        continue
    m = re.match(r"https://scryfall\.com/card/([^/]+)/([^/]+)/", c.scryfall_uri)
    info = CardInfo(name=c.name, cmc=c.cmc, mana_cost=c.mana_cost, color_identity=list(c.identity),
                    type_line=c.type_line, oracle_text=c.oracle_text, scryfall_uri=c.scryfall_uri,
                    image_small="", image_normal=c.image, set=m.group(1) if m else "",
                    collector_number=m.group(2) if m else "")
    drafts.append(draft_card(info, c.category))

append_cards(CARDS, drafts)
skipped = sum(d.status == REVIEWED for d in drafts)
print(f"Appended {len(drafts)} rows: {len(drafts) - skipped} drafts to review "
      f"({sum(not d.scored for d in drafts)} unscored), {skipped} added as reviewed "
      "(fetch lands and extra land drops)")
for cat, n in Counter(d.category for d in drafts).most_common():
    print(f"  {n:4}  {cat}")

# Cache Scryfall data for the new rows now (batched, 75 cards per request).
all_cards = load_cards(CARDS)
missing = fetch(all_cards, Cache(ROOT / "data" / "scryfall_cache.json"))
print("Scryfall couldn't find:", missing or "none")
