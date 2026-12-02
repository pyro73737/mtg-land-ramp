# Land Ramp & Draw

Ranks Magic: The Gathering land ramp and land draw cards for Commander by
how much mana each land costs you. Lower scores are better.

## Run

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\streamlit run app.py
.venv\Scripts\pytest
```

## Files

| file | what it is |
|---|---|
| `data/cards.csv` | Your judgment calls per card (edit this) |
| `config.toml` | Land weights used by the score |
| `data/scryfall_cache.json` | Card facts from Scryfall (generated, not committed) |
| `ramp/calc.py` | The math |
| `ramp/filters.py` | Color identity matching (Scryfall-style) |
| `ramp/ui/card_table.*` | Custom table/image grid: header sorting with empty values last, mana symbols, hover preview |
| `app.py` | Streamlit entry point (page navigation) |
| `views/explorer.py` | Card explorer page |
| `views/scoring_guide.py` | How scoring works page (renders `docs/scoring.md`) |
| `docs/scoring.md` | Scoring criteria and formulas |

## Color filter

Works like Scryfall's commander filter. Pick your commander's colors and
"Fits commander" shows cards whose color identity fits (colorless cards always
fit). Pick only **C** for a colorless commander. "Exactly" and "Including"
match Scryfall's color comparisons.

## cards.csv columns

| column | meaning |
|---|---|
| name | Card name (Scryfall fixes spelling) |
| variant | Distinguishes rows for the same card, e.g. `Suspend` / `Hard cast` |
| set, collector_number | Optional: pins a printing; otherwise looked up by name |
| cost_override | Replaces CMC when the card is cast another way (Suspend, Adventure side, X spells) |
| extra_cost | Mana or land drops spent beyond casting it: activations, equip, replaying a land |
| extra_cost_note | What the extra cost is |
| mana_refund | Mana you get back right away. Blank = one per land that enters untapped; set it for exceptions (Suspend: 0, Eldrazi Spawn: 1) |
| lands_to_battlefield | Lands that enter the battlefield (decimals allowed for conditional effects) |
| lands_sacrificed | Lands you lose as part of the effect (Harrow: 1) |
| lands_temporary | Lands that enter but leave by end of turn (Will Riker: 2) |
| enters_tapped | `true`/`false`; blank when nothing goes to the battlefield |
| lands_to_hand | Lands put into hand |
| land_filter | What it can fetch: `Basic`, `Forest`, `Any`, `Random`, ... `Any` earns the any-land bonus |
| repeatable | Can the effect happen more than once? |
| scored | `false` for effects that don't fit the model (extra land drops) |
| assumption | What you assumed to get the numbers |
| notes | Your opinion |
| status | `reviewed`, or `draft` for rows filled in automatically from rules text |
| category | For drafts: the kind of land effect, guessed from the rules text |

## Similar cards

A card's details popup ends with a collapsible strip of up to twelve
**similar cards** (scroll with the arrows, click one to open it; collapsing
it is remembered): cards that do the same thing at the same rate, whatever
the size. Ties go to the most-played cards (EDHREC rank). Rampant Growth, Migration
Path and Verdant Confluence all match (2 mana per tapped land), because the
comparison uses cost per land, battlefield vs hand, tapped, land type and
repeatable, not the totals (`ramp/similar.py`).

## Editing cards

Turn on **Edit mode** in the explorer's sidebar (it's off by default so you
can't change anything by accident while browsing). Clicking a card then opens
an **Edit** tab with a live score preview. Saving rewrites that row of
`data/cards.csv`; other rows are left as they are on disk.

**Delete this card** (bottom of the Edit tab) removes a row. By default it also
adds the card to `data/excluded.csv`, so Scryfall searches and
`add_candidates.py` won't suggest it again. Restore hidden cards from the
**Missing cards** page.

## Finding new cards

```powershell
.venv\Scripts\python tools\find_missing.py     # search Scryfall, writes data/candidates.csv
.venv\Scripts\python tools\add_candidates.py   # draft rows for them in data/cards.csv
```

CMC, colors, type, rules text, price and images come from Scryfall.

## The math

See **[docs/scoring.md](docs/scoring.md)** for the full criteria, formulas
and worked examples. The app shows the same guide on its
**How scoring works** page.

In short: Weighted score = Fetch Cost / weighted lands, lower is better.
