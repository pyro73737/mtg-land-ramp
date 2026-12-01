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
| `app.py` | Streamlit UI |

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
| enters_tapped | `true`/`false`; blank when nothing goes to the battlefield |
| lands_to_hand | Lands put into hand |
| land_filter | What it can fetch: `Basic`, `Forest`, `Any`, `Random`, ... `Any` earns the any-land bonus |
| repeatable | Can the effect happen more than once? |
| scored | `false` for effects that don't fit the model (extra land drops) |
| assumption | What you assumed to get the numbers |
| notes | Your opinion |

CMC, colors, type, rules text, price and images come from Scryfall.

## The math

- **Net CMC** = (`cost_override` or CMC) + `extra_cost` - mana refund.
  Harrow: 3 - 2 untapped lands = 1.
- **Net to BF** = lands to battlefield - lands sacrificed. Harrow: 2 - 1 = 1.
- **Weighted lands** = net lands to battlefield x (1.5, +0.25 if untapped, +0.25 if any land)
  plus lands to hand x (1.0, +0.25 if any land).
- **Weighted score** = Net CMC / weighted lands.

Weights live in `config.toml` and can be tweaked live in the app sidebar.
