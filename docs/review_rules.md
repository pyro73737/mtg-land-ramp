# Card review rules (Land Ramp & Draw, Commander)

You are checking auto-drafted rows. For each card, read the rules text, work
out what it does for **getting lands**, and fill in the fields correctly.
The project ranks cards by **mana spent per land gained** (lower is better).

## Fields

| field | meaning |
|---|---|
| cost_override | Replaces CMC when the land comes from something other than a normal cast: cycling/landcycling cost, Channel or "{X}, Discard this card:" abilities, mutate cost when only the mutate trigger fetches, alternate cost entries. `null` = use the card's CMC. |
| extra_cost | Mana (or equivalent) paid on top before the first land arrives: activation cost, equip cost, kicker, "pay {N}" in a trigger. Losing your own creature/permanent as a cost counts as 1 each. Playing a land card adds nothing; only a land that returns to your hand (Thawing Glaciers, Maze's End) counts +1 to replay it. |
| extra_cost_note | Short label for extra_cost, e.g. "Activation {2}", "Equip {1}", "Kicker {2}". Empty if extra_cost is 0. |
| mana_refund | Mana you get back right away. `null` = default: 1 per land that enters **untapped** (counted by lands_to_battlefield). Set **0** when the land arrives later than you pay (upkeep / attack / combat / dies / end-step triggers, suspend, "at the beginning of..."). Set a number for other refunds (e.g. Eldrazi Spawn / Treasure created = 1). |
| lands_to_battlefield | Lands that ENTER the battlefield for you (before any sacrifice). Can be fractional for chance effects. |
| lands_sacrificed | Lands YOU lose as part of the effect (Harrow sacrifices 1; a land that sacrifices itself as the cost counts 1). |
| lands_temporary | Lands that enter but leave by end of turn (e.g. "sacrifice them at the beginning of the next end step"). |
| enters_tapped | true / false for lands that enter the battlefield; `null` if nothing enters the battlefield. |
| lands_to_hand | Lands put into your hand. |
| land_filter | What it can find. Comma-separated tokens from: `Basic`, `Any` (any land card), `Random` (top-of-library: whatever is there), `Basic Plains`, `Basic Island`, `Basic Swamp`, `Basic Mountain`, `Basic Forest` (must be basic), `Plains`, `Island`, `Swamp`, `Mountain`, `Forest` (any card with that type, incl. nonbasic duals), `Gate`, `Desert`, `Snow`, `Cave`, `Town`, `Locus`, `Sphere`, `Planet`, `Lair`, `Mine`, `Tower`, `Power-Plant`, `Urza's`, `Cloud`, `Artifact` (artifact land). Example: "a basic land card or a Gate card" -> `Basic, Gate`. |
| repeatable | true if the land effect can happen more than once under normal conditions (activated ability without sacrificing the card, recurring trigger like upkeep/attack/landfall, flashback). One-shot spells and ETB effects: false. |
| scored | false if the card doesn't fit the cost-per-land model (see Unscored). |
| assumption | One short sentence stating anything assumed (conditions, X value, chance). Empty if nothing assumed. |

Score maths (for your understanding, you don't compute it):
Fetch Cost = (cost_override or CMC) + extra_cost - mana back.
Net to BF = lands_to_battlefield - lands_sacrificed - lands_temporary.
Weighted lands = Net to BF x 1.5 (+0.25 if Any) + to hand x 1.0 (+0.25 if Any) + temporary (untapped) x 0.1.
Realistic score = Weighted score / chance, from the practicality rating. Leave `practicality` blank:
it is suggested from the rules text, and only a person sets it by hand.

## Conventions (follow these)

- Count only lands **you** get. Lands an opponent gets don't count.
- Lands you **take from an opponent** count (gain control of a land, a land from their library or graveyard put onto the battlefield under your control). Assume 3 opponents and **no mana back** (mana_refund 0, enters_tapped true) unless it's a land card put onto the battlefield untapped. "Until end of turn" control -> lands_temporary.
- **Land recursion counts**: returning a land card from your graveyard (or any graveyard) to the battlefield or hand is scored like any other effect. E.g. Altanak's "{1}{G}, Discard this card: Return target land card from your graveyard to the battlefield tapped" -> cost_override 2, lands_to_battlefield 1, enters_tapped true, land_filter `Any`. Assume one land card is in the graveyard when needed.
- A land you lose when the creature leaves the battlefield (Alpine Guide: "when this creature leaves, sacrifice a land") -> count it in lands_temporary.
- Land swaps (Scapeshift: "sacrifice any number of lands, search for that many") -> lands_to_battlefield N and lands_sacrificed N (assume 3).
- **Land tokens** count (land creature tokens, token copies of a land, Mutavault tokens). Summoning-sick land creature tokens give no mana back (mana_refund 0).
- "Up to N" -> N. "a"/"an" -> 1. A list "a Plains card, an Island card and a Swamp card" -> 3.
- Cultivate pattern ("put one onto the battlefield tapped and the other into your hand") -> 1 BF tapped + 1 hand.
- Top of library:
  - A single top card ("look at/reveal the top card ... if it's a land", explore) -> **0.4**. land_filter `Random`. A non-land that goes to hand is NOT a land.
  - Same but it scries/surveils/otherwise manipulates the top first -> **0.67**.
  - Several cards (top N, X cards, mill N): **a third are lands** -> N / 3, capped at how many lands the effect can take: "put a land" -> at most 1 (top 2: 0.67, top 3+: 1); "up to two" -> at most 2; "all lands" -> N / 3 (X = 3 -> 1, X = 4 -> 1.33).
  - "reveal until you reveal a land" -> 1 (guaranteed).
- Landcycling / Forestcycling / Plainscycling etc.: cost_override = cycling cost, lands_to_hand = 1, mana_refund 0, variant "Landcycled". Basic landcycling -> `Basic`; Forestcycling -> `Forest`; Plainscycling + Islandcycling -> `Plains, Island`.
- Abilities used from hand instead of casting (Channel, "{1}{G}, Discard this card: search..."): cost_override = that ability's mana cost, extra_cost 0.
- Permanents with an activated ability that fetches: CMC + activation mana as extra_cost (first activation only). {T} costs nothing. If it sacrifices itself: repeatable false.
- Equipment: extra_cost = equip cost.
- X spells / board-dependent counts: assume a typical minimum (e.g. "X = number of lands you control" -> assume 5; "creatures you control" -> 2; "greatest power" -> 3) and say so in assumption.
- Conditional upgrades ("if kicked", "threshold", "if you control a ...", "instead"): this row = the BASIC (unconditional) version; put the upgraded version in second_entries.
- Modal "choose three, you may choose the same mode more than once": count the land mode each time.
- Lands (type line Land) that fetch by sacrificing themselves: lands_sacrificed 1 (itself), no extra_cost for the land drop, and mana_refund = untapped lands fetched minus 1 (0 for a single fetch). Fetching just 1 land (Evolving Wilds) nets 0: scored **true**, lands_to_battlefield 1, lands_sacrificed 1, assumption "Fetch land: gets a land and sacrifices itself, so no net land".
- Taking the initiative: the Undercity's first room puts a basic land into your hand -> lands_to_hand 1, land_filter `Basic`.
- "Permanent" effects (copy, return, steal) that can be aimed at a land count as getting that land.

## No net land (scored = true, but no score)

- Extra land drops / "put a land from your hand onto the battlefield" (Exploration, Azusa): scored true, all land counts 0, assumption "Extra land drop / puts a land from your hand: no net land from this card". They sort last.

## Doesn't count (scored = false; the assumption says why, the card will be deleted)

- Removal that gives the target's controller a land (Path to Exile style): assumption "Gives the target's controller a land, not you".
- Tutors that put the land on TOP of your library: assumption "Puts the land on top of your library".
- Cards that transform into a land: assumption "Transforms into a land".
- Anything that adds no new land (moves or untaps lands you already have) or doesn't get you a land at all. Lander/Map tokens are NOT lands; a "Lander token" sacrifices to fetch a basic: treat as an activated ability costing {2} -> extra_cost 2, repeatable false. (Stealing lands, land tokens and land recursion DO count -- see Conventions.)
- Abilities that can't work in Commander.

## Unsure

- Cards you can't make sense of, or that only get lands from a planeswalker ultimate -> scored false, assumption starting "Needs review:", AND add to low_confidence.

## Output

Write ONE JSON file (path given in your task) with exactly this shape:

```json
{
  "updates": [
    {"row_id": "Card Name|Variant", "cost_override": null, "extra_cost": 0, "extra_cost_note": "",
     "mana_refund": null, "lands_to_battlefield": 1, "lands_sacrificed": 0, "lands_temporary": 0,
     "enters_tapped": true, "lands_to_hand": 0, "land_filter": "Basic", "repeatable": false,
     "scored": true, "assumption": "", "confidence": "high", "why": "short reason if you changed anything"}
  ],
  "low_confidence": [{"row_id": "...", "reason": "what is unclear"}],
  "second_entries": [{"row_id": "...", "variant": "Kicked", "fields": {"extra_cost": 2, "extra_cost_note": "Kicker {2}", "lands_to_battlefield": 2}, "reason": "..."}]
}
```

- Include EVERY card from your batch in `updates` with ALL fields (even if unchanged).
- `row_id` must be copied exactly from the batch.
- Rules the data must satisfy: lands_sacrificed + lands_temporary <= lands_to_battlefield; if lands_to_battlefield > 0 then enters_tapped must be true or false; if it is 0 then enters_tapped must be null.
- confidence: "high" (sure), "medium" (reasonable reading), "low" (unsure -> ALSO add to low_confidence).
- second_entries: only when a second way to play the card changes the cost or the lands (kicker, alternate cost, conditional upgrade, flashback/second cast, mutate vs cast). `fields` lists only the fields that differ from the base row.
- Do not edit any other file.
