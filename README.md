# Land Ramp & Draw

Ranks Magic: The Gathering land ramp and land draw cards for Commander by
how much mana each land costs you, and how likely the effect is to happen.
Lower scores are better.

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
| `data/excluded.csv` | Deleted cards and why, so searches don't suggest them again |
| `data/candidates.csv` | Scryfall search results not yet in `cards.csv` |
| `config.toml` | Land weights and rating chances used by the scores |
| `data/scryfall_cache.json` | Card facts from Scryfall (generated, not committed) |
| `ramp/model.py` | Card rows: load, validate, save, update, delete |
| `ramp/calc.py` | The math |
| `ramp/rating.py` | Suggests a practicality rating from a card's text |
| `ramp/scryfall.py` | Scryfall lookups and the local cache |
| `ramp/filters.py` | Color identity matching (Scryfall-style), cost order, land-type tokens |
| `ramp/draft.py` | Drafts a row from a card's rules text |
| `ramp/candidates.py` | Searches Scryfall for land cards you don't have yet |
| `ramp/excluded.py` | Reads and writes `data/excluded.csv` |
| `ramp/similar.py` | Finds similar cards |
| `ramp/ui/card_table.*` | Custom table/image grid: header sorting with empty values last, mana symbols, hover preview, columns that fill the width |
| `ramp/ui/card_strip.*` | Scrollable strip of card images (Similar cards) |
| `app.py` | Streamlit entry point (page navigation) |
| `views/explorer.py` | Card explorer page and card details popup |
| `views/review.py` | Review page |
| `ramp/review.py` | Which cards Review steps through, in what order |
| `ramp/ui/editor.py` | Card editor and card image, shared by both pages |
| `ramp/ui/data.py` | Cached loading of the card list and Scryfall data |
| `views/scoring_guide.py` | How scoring works page (renders `docs/scoring.md`) |
| `views/missing.py` | Missing cards page: Scryfall candidates and hidden cards |
| `tools/` | Command-line versions of the Scryfall search (below) |
| `docs/scoring.md` | Scoring criteria and formulas |
| `docs/review_rules.md` | Rules used when checking drafted rows |
| `docs/review_queue.md` | Cards still marked Needs review |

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
| scored | `false` for cards still waiting on a decision (shown by default; untick **Show unscored cards** to hide them). Fetch lands and extra land drops are scored with no net land: blank score, sorted last |
| assumption | What you assumed to get the numbers |
| notes | Your opinion |
| status | `reviewed`, or `draft` for rows filled in automatically from rules text |
| category | For drafts: the kind of land effect, guessed from the rules text |
| practicality | Your rating, 1 (just works) to 10 (almost never). Blank = use the suggestion |

## Filters and links

The explorer's filters, sort order and Table / Images view are kept in the
page address, so a refresh keeps them and you can bookmark or share a view,
e.g. `?colors=G&to=Battlefield&sort=price`. **Clear filters** empties it.

## Reviewing drafts

The **Review** page steps through draft rows one at a time, most-played first
(or by score or name). Check the card against its numbers, then **Mark
reviewed & next**. **Skip** leaves it a draft; **Save** keeps your edits
without approving. **Show: Needs review** lists the rows flagged in their notes.
**Show: Ratings to check** lists cards that a suggested rating above 1 is moving
down; **Confirm rating & next** saves the rating as yours.

## Card details

Click a card to open its details: the card image (**Flip** for double-faced
cards), rules text, its **Realistic score**, **Weighted score** and
**Rating** (hover the info icons; on Rating, for the reasons), your assumption
and notes, price and EDHREC rank.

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

The **Missing cards** page lists Scryfall land cards that aren't in
`cards.csv` yet (**Search Scryfall again** refreshes it) and the hidden cards
you've deleted, with **Restore**. From the command line:

```powershell
.venv\Scripts\python tools\find_missing.py     # search Scryfall, writes data/candidates.csv
.venv\Scripts\python tools\add_candidates.py   # add rows for them to data/cards.csv
```

New rows are drafts to check on the **Review** page. Plain fetch lands and
extra land drops never net a land, so they're added as reviewed.

CMC, colors, type, rules text, price and images come from Scryfall.

## The math

See **[docs/scoring.md](docs/scoring.md)** for the full criteria, formulas
and worked examples. The app shows the same guide on its
**How scoring works** page.

In short: Weighted score = Fetch Cost / weighted lands, and Realistic score =
Weighted score / the chance the effect happens (from the card's 1-10 rating).
Lower is better. Free cards count as 0.25 mana or less, so more lands still
ranks better.
