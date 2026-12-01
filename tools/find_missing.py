"""Search Scryfall for land ramp/draw cards missing from data/cards.csv.

Usage:  .venv\\Scripts\\python tools\\find_missing.py
Writes data/candidates.csv (also viewable on the app's Missing cards page).
"""
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from ramp.candidates import find_missing, save  # noqa: E402
from ramp.excluded import load_excluded  # noqa: E402
from ramp.model import load_cards  # noqa: E402
from ramp.scryfall import Cache  # noqa: E402

cards = load_cards(ROOT / "data" / "cards.csv")
cache = Cache(ROOT / "data" / "scryfall_cache.json")
infos = [i for c in cards if (i := cache.get(c))]  # only cards in cards.csv count as known
found = find_missing(cards, infos, excluded=load_excluded(ROOT / "data" / "excluded.csv"))
save(found, ROOT / "data" / "candidates.csv")
print(f"{len(found)} candidates written to data/candidates.csv")
for cat, n in Counter(c.category for c in found).most_common():
    print(f"  {n:4}  {cat}")
