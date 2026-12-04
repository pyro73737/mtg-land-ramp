# How scoring works

This project ranks land ramp and land draw cards for Commander by **how much
mana you spend per land you get**. Every score is "mana per land", so
**lower is better**.

The card facts (name, CMC, colors, type, rules text) come from Scryfall. The
judgment calls (how many lands, extra costs, assumptions) are yours and live
in `data/cards.csv`.

## The short version

$$
\text{Weighted score} = \frac{\text{Fetch Cost}}{\text{Weighted lands}}
\qquad
\text{Realistic score} = \frac{\text{Weighted score}}{\text{chance it happens}}
$$

The table sorts by **Realistic** unless you pick another column.

- **Fetch Cost** (formerly "Net CMC"): the mana you've really spent by the
  time the first land arrives.
- **Weighted lands**: how many lands you get, with lands on the battlefield
  worth more than lands in hand.
- **Chance it happens**: from the card's practicality **rating**, 1 to 10.

## Fetch Cost

$$
\text{Fetch Cost} = \text{Base cost} + \text{Extra costs} - \text{Mana back}
$$

### Base cost

The card's CMC (mana value) from Scryfall, unless it's normally cast another
way. In that case `cost_override` replaces it:

| Case | Example | Base cost |
|---|---|---|
| Alternate cost | Search for Tomorrow (Suspend 2 for {G}) | 1 |
| Split card half | Spring // Mind, casting Spring | 3 |
| Adventure | Beanstalk Giant, casting Fertile Footsteps | 3 |
| X spell | Genesis Wave with X = 4 ({X}{G}{G}{G}) | 7 |
| Cycling | Shefet Monitor, cycling for {3}{G} | 4 |
| Landcycling | Pale Recluse, forestcycling {2} (land to hand) | 2 |

The **CMC column always shows the whole card's mana value** (Spring // Mind
shows 9). Scores never use that column directly; they use Fetch Cost.

### Extra costs (`extra_cost`)

Anything else you must pay before the first land arrives:

| Cost | Example | Extra |
|---|---|---|
| Activated ability | Weathered Wayfarer: {1}, {T} | +1 |
| Equip | Explorer's Scope: Equip {1} | +1 |
| Kicker | Grow from the Ashes: Kicker {2} | +2 |
| A second land drop (a land that returns to your hand) | Thawing Glaciers: {1} + replaying it | +2 |
| Losing your own creatures | Settle the Wreckage on your 3 attackers | +1 each |
| Casting another spell | Karametra: assumed 2-mana creature | +2 |

**Playing a land card costs nothing extra.** It uses the land drop you'd
make anyway. A land that sacrifices itself already pays by counting as a lost
land, so charging the drop too would hit it twice. Only a land that returns to
your hand (Thawing Glaciers, Maze's End) charges one, because replaying it
uses another drop.

Only the **first** land counts. Cards that get cheaper per land with more
activations (Explorer's Scope, Weathered Wayfarer) are still scored on their
first activation, because more activations aren't guaranteed. The
**Repeatable** column flags these.

### Mana back (`mana_refund`)

Mana you get back **right away**, so it's available that turn:

- **Untapped lands**: by default, one mana for each land that enters
  untapped. Harrow puts 2 untapped lands in, so you get 2 back.
- **Mana tokens**: Growth Spasm's Eldrazi Spawn gives back {C} (1).
- **Lands that arrive later give nothing back.** Search for Tomorrow
  (Suspend) and Into the Wilds put their land in on a later turn than you
  paid, so the refund is 0. Terramorph's rebound copy is free, so only the
  first land refunds (1).
- **Fetch lands give nothing back.** The untapped land Polluted Delta finds
  only replaces the mana your land drop would have given you, so mana back is
  0. A land that sacrifices itself for two untapped lands gets 1 back, for
  the extra one.

Leave `mana_refund` blank to use the default (one per untapped land); fill it
in only for exceptions like the ones above.

### Fetch Cost examples

| Card | Calculation | Fetch Cost |
|---|---|---|
| Skyshroud Claim | 4 − 2 untapped Forests | 2 |
| Three Visits | 2 − 1 untapped Forest | 1 |
| Search for Tomorrow (hard cast) | 3 − 1 untapped land | 2 |
| Search for Tomorrow (Suspend) | 1 (land comes turns later) | 1 |
| Harrow | 3 − 2 untapped lands | 1 |
| Explorer's Scope | 1 + 1 equip | 2 |
| Thawing Glaciers | 0 + 1 activation + 1 land drop to replay it | 2 |
| Myriad Landscape | 0 + 2 activation (it sacrifices itself) | 2 |
| Weathered Wayfarer | 1 + 1 activation | 2 |
| Growth Spasm | 3 − 1 Spawn token | 2 |
| Cultivate | 3 (battlefield land enters tapped) | 3 |

## Lands

| Column | Meaning |
|---|---|
| **To BF** | Lands that enter the battlefield (BF = battlefield) |
| **Lands sacrificed** | Lands you lose as part of the effect |
| **Temporary** | Lands that enter but leave by end of turn (Will Riker) |
| **Net to BF** | To BF − sacrificed − temporary: what you're left with |
| **To Hand** | Lands put into your hand |
| **Enters** | Whether battlefield lands enter tapped or untapped |
| **Land** | What it can fetch: Basic, Forest, Any, Random, ... |

$$
\text{Net to BF} = \text{To BF} - \text{Lands sacrificed} - \text{Temporary}
$$

Harrow: 2 enter, 1 sacrificed, so Net to BF is 1. Mana back still counts both
untapped lands, because both enter untapped.

**No net land (scored, but no score).** Some cards qualify but don't add a
land: **fetch lands** (Evolving Wilds) get a land and sacrifice themselves,
and **extra land drops** (Exploration, Azusa, "put a land from your hand onto
the battlefield") let you play lands faster without getting you one. They're
marked scored with Net to BF 0, so their Weighted column is blank and they
sort to the bottom. Players call these "fetch lands" and "extra land drop"
(or "Exploration effect") cards.

**Land recursion counts.** Returning a land card from a graveyard to the
battlefield or your hand (Altanak, Splendid Reclamation, Lord Windgrace) is
scored like any other effect, assuming a land card is there to return.
A land you lose when the creature leaves (Alpine Guide) is **temporary**, and
land swaps (Scapeshift) count the lands sacrificed, so they net 0.

**Lands from opponents and land tokens count.** Taking an opponent's land
(Annex, Blatant Thievery), putting a land from their library or graveyard
onto the battlefield under your control (Eternal Dominion, Restore), and land
tokens (Awaken the Woods, Verdant Kraken, Relm's Sketching) all count as lands
to the battlefield. Stolen lands assume **no mana back** (they may already be
tapped), and summoning-sick land creature tokens can't tap that turn either.
Control "until end of turn" (Dominus of Fealty) is a **temporary** land. Removal
that gives the *target's controller* a land (Assassin's Trophy) doesn't count,
since the land isn't yours.

**The initiative counts.** Taking the initiative ventures into the Undercity,
whose first room puts a basic land into your hand, so those cards score
1 basic land to hand (Caves of Chaos Adventurer, Underdark Explorer).

**Blank vs 0:** Net to BF is blank only when no lands enter the battlefield
at all. When lands enter but none stay, it shows **0**. A card that keeps no
lands has no Per Land or Per BF Land, since those divide by lands kept.

**Sacrificed vs Temporary:** a sacrificed land is a cost you pay (Harrow
sacrifices one of yours). A temporary land is a short-lived benefit: Will
Riker puts 2 untapped lands onto the battlefield and sacrifices them at your
next end step, so you get one turn of mana from them. Temporary lands that
enter untapped are worth the small **temporary** weight (below); tapped ones
are worth nothing, because they leave before making mana.

Lands that sacrifice **themselves** (Myriad Landscape, Blighted Woodland)
fetch 2 and sacrifice 1 (net 1). Their only extra cost is the activation.

### Fractional lands

Conditional effects use an expected value:

| Card | Value | Why |
|---|---|---|
| Caravan Vigil | 0.05 to BF + 1 to hand | Rough chance morbid is on |
| Tithe | 1.5 to hand | 1 Plains, or 2 when an opponent has more lands |
| Primal Growth | 1.5 to BF | Unkicked (1) or kicked by sacrificing a creature (2) |
| Thunderherd Migration | +0.5 extra cost | Pay {1} more unless you reveal a Dinosaur |

Cards that depend on board state assume a typical minimum. These are written
in the **Assumption** field, e.g. Boundless Realms assumes you control 5 lands
and Traverse the Outlands assumes 3 power.

### Top of the library: chance of a land

Effects that look at the top of your library only get a land if one is there.
Commander decks run about 33–40% lands. To keep the maths simple:

- a **single** top card is a land **40%** of the time (0.4);
- with **several** cards, **a third** of them are lands (3 cards → 1 land),
  capped at how many lands the effect can take.

| Effect | Lands counted | Example |
|---|---|---|
| Look at / reveal the top card; if it's a land, put it onto the battlefield (or explore) | 0.4 | Explorer's Scope, Coiling Oracle |
| Same, but it scries or surveils first, so you can dig for a land | 0.67 | Thrasios, Isolated Watchtower |
| Look at the top *N* cards, put **a** land from among them | N ÷ 3, at most 1 | top 2: 0.67, top 3 or more: 1 |
| Look at the top *N* cards, put **up to two** lands | N ÷ 3, at most 2 | top 5: 1.67, top 6: 2 |
| Reveal the top *N* / *X* cards, put **all** lands | N ÷ 3 | X = 3: 1, X = 4: 1.33 |
| Reveal cards until you reveal a land | 1 (guaranteed) | Recross the Paths |

$$
\text{Lands} = \min\left(\text{most it can take},\ \frac{N}{3}\right)
$$

The land filter for these is **Random**: you get whatever land is on top.

### Land types

**Land fetched** lists what a card can find. Besides Basic, Any and Random,
it uses every land type: Plains, Island, Swamp, Mountain and Forest (with
"Basic …" when it must be a basic), plus Cave, Cloud, Desert, Gate, Lair,
Locus, Mine, Planet, Power-Plant, Sphere, Tower, Town and Urza's, and
**Artifact** for "artifact land" (Sojourner's Companion). A card that can
find "a basic land card or a Town card" is listed as **Basic, Town**.

## Weighted lands

Lands are worth different amounts depending on where they end up:

| Where the land goes | Weight |
|---|---|
| Into your hand | 1.0 |
| Onto the battlefield (tapped or untapped) | 1.5 |
| Bonus: enters untapped | 0 (see below) |
| Bonus: can fetch **any** land, not just basics | +0.25 |
| Temporary: untapped land gone by end of turn | 0.1 |

So battlefield > hand > temporary, and "Any" effects (which can grab duals,
utility lands and so on) get a bump. A temporary land is nearly
insignificant: it gives one turn of mana and is gone.

**Untapped lands count once.** Their mana already comes back in Fetch Cost
(Untamed Wilds: 3 − 1 = 2), so the untapped bonus is 0. It used to be +0.25,
which rewarded untapped lands twice and ranked Untamed Wilds (1.14) above
Cultivate (1.20), even though Cultivate's second land is worth more in
practice. Now Untamed Wilds is 1.33, level with Rampant Growth and Farseek.

$$
\text{Weighted lands} =
\text{Net to BF} \times w_{\text{BF}} + \text{To Hand} \times w_{\text{hand}}
+ \text{Temporary (untapped)} \times w_{\text{temp}}
$$

$$
w_{\text{BF}} = 1.5 + (\text{untapped bonus, 0}) + (0.25 \text{ if any land})
\qquad
w_{\text{hand}} = 1.0 + (0.25 \text{ if any land})
$$

The weights live in `config.toml`. You can also try different values in the
app's sidebar under **Weights**; that only changes your current session.

## Weighted score examples

| Card | Fetch Cost | Weighted lands | Score |
|---|---|---|---|
| Reshape the Earth | 9 | 10 × (1.5 + 0.25 any) = 17.5 | 0.51 |
| Harrow | 1 | 1 × 1.5 = 1.5 | 0.67 |
| Search for Tomorrow (Suspend) | 1 | 1 × 1.5 = 1.5 | 0.67 |
| Cultivate | 3 | 1 × 1.5 + 1 × 1.0 = 2.5 | 1.20 |
| Realms Uncharted | 3 | 2 × (1.0 + 0.25 any) = 2.5 | 1.20 |
| Untamed Wilds | 2 | 1 × 1.5 = 1.5 | 1.33 |
| Growth Spasm | 2 | 1 × 1.5 = 1.5 | 1.33 |
| Explorer's Scope | 2 | 0.4 × 1.5 = 0.6 | 3.33 |
| Will Riker, First in the Field | 4 | 2 temporary × 0.1 = 0.2 | 20.0 |

### Free cards

A card with a Fetch Cost of 0 would score 0 however many lands it got, so the
Weighted score uses a small cost instead:

$$
\text{Cost used} = \frac{0.25}{1 - \text{Fetch Cost}} \qquad (\text{when Fetch Cost} \le 0)
$$

Free counts as 0.25 mana. A card that gives mana back beyond free counts as
less (−1 counts as 0.125). Any cost between 0 and 0.25 counts as 0.25. Cards
costing 0.25 or more are unaffected, and so are the Fetch Cost column and the
other ratios.

| Card | Fetch Cost | Weighted lands | Score |
|---|---|---|---|
| Flare of Cultivation (alternate cost) | 0 | 2.5 | 0.10 |
| Caravan Vigil (morbid) | 0 | 1.5 | 0.17 |
| Land Grant (alternate cost) | 0 | 1.0 | 0.25 |

## Realistic score

The Weighted score assumes the effect happens. Nissa, Who Shakes the World
gets ten Forests for 5 mana, but only from her ultimate. So each card also has
a **rating** from 1 (it just works) to 10 (almost never), and each rating is a
chance:

| Rating | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 |
|---|---|---|---|---|---|---|---|---|---|---|
| Chance | 100% | 95% | 85% | 70% | 55% | 45% | 35% | 25% | 15% | 5% |

$$
\text{Realistic score} = \frac{\text{Weighted score}}{\text{chance}}
$$

A rating of 1 leaves the score unchanged. The chances are in `config.toml`
under `[practicality]`.

| Card | Weighted | Rating | Realistic |
|---|---|---|---|
| Three Visits | 0.667 | 1 | 0.667 |
| Land Tax | 0.333 | 2 (95%) | 0.351 |
| Veteran Explorer | 0.333 | 3 (85%) | 0.392 |
| Boundless Realms | 0.933 | 4 (70%) | 1.333 |
| Gilt-Leaf Archdruid | 1.388 | 8 (25%) | 5.551 |
| Nissa, Who Shakes the World | 0.333 | 10 (5%) | 6.667 |

### Suggested ratings

Unless you set a rating yourself, one is suggested from the rules text of the
ability that gets the land, and from what the row's variant and assumption say
is needed. It starts at 1 and adds:

| Condition | Add |
|---|---|
| An opponent has more lands than you (with 3 opponents, someone nearly always does) | 0 |
| Depends on an opponent doing something | +1 |
| ...something specific (a color, searching), or attacking or damaging you | +2 |
| Happens on a later turn (upkeep, end step) or a later saga chapter | +1 |
| Lands are set aside and trickle in over later turns | +2 |
| A creature has to attack, deal combat damage or take damage | +2 |
| Something has to die (another creature) | +1 |
| The card itself, or its creature, has to die or leave | +2 |
| A creature has to die that same turn (morbid) | +3 |
| Needs a board built up: a permanent or counters you must have, an amount that depends on your board, another card to set it off | +2 (+3 if it needs 7 or more) |
| Needs a land in a graveyard (not one the same ability just milled) | +2 |
| Needs a particular card: a named planeswalker, or the second half of a meld pair (which also gets +1 for the pair having to trigger) | +5 |
| Tap several untapped permanents | +1 each, up to 7 |
| Costs 7 or 8 mana / 9 or more | +1 / +2 |
| Only from a planeswalker ability of -5 or more | rating 10 |

- Each kind of condition counts once (the biggest). A board and a graveyard
  are the same kind.
- If a card has several ways to get a land, the easiest one counts
  ("enters or attacks" needs no attack).
- Cycled rows ignore the card's other text: cycling is simply something you do.
- Luck that's already in the land count (a 0.4 top-card chance) isn't rated.

Suggestions come from simple text rules, so some will be wrong. To set your
own, pick a rating in the editor, or use **Review → Ratings to check**, which
steps through every card a suggestion above 1 is moving down: **Confirm rating
& next** saves it as yours. A rating you set is stored in the `practicality`
column of `data/cards.csv`; blank means "use the suggestion", so improving a
rule updates every card you haven't set.

## Other ratios

These ignore the weights and the rating:

| Column | Formula |
|---|---|
| **Per Land** | Fetch Cost ÷ (Net to BF + To Hand) |
| **Per BF Land** | Fetch Cost ÷ Net to BF (blank when no lands reach the battlefield) |
| **Per Hand Land** | Fetch Cost ÷ To Hand (blank when no lands go to hand) |

Blank values always sort to the bottom.

## Other fields

- **Repeatable**: the effect can happen more than once under normal
  conditions: activated abilities that don't sacrifice the card, recurring
  triggers (Land Tax, Into the Wilds), flashback (Deep Reconnaissance).
  One-shot spells and enter-the-battlefield effects are not repeatable.
- **Scored**: `false` for cards still waiting on a decision (for example
  planeswalkers whose only land effect is their ultimate; see
  `docs/review_queue.md`). They're shown by default; untick **Show unscored cards** to hide them.
  Fetch lands and extra land drops are *scored* with no net land (above).
- **Variant**: a second row for the same card used a different way, e.g.
  Search for Tomorrow (Suspend) and (Hard cast), or Fertilid (1 land) and
  (2 lands).

## Drafts

Cards found by the Scryfall search were added automatically with
`status = draft` and show a **DRAFT** badge. Their numbers come from reading
the rules text, using the same rules as above:

- "Search your library for…" effects: land count, battlefield or hand,
  tapped or untapped, basic or any.
- Activated abilities and equip: the mana in the cost is an extra cost; a
  land that returns to your hand also counts 1 land drop to replay it.
- "Sacrifice a land" counts as a lost land (Net to BF).
- Lands that arrive from a later trigger (dies, upkeep, attacks) give no
  mana back.
- Dig effects use the chance of a land (see *Top of the library* above):
  0.4 for the top card, 0.67 if it scries first, N ÷ 3 (capped) for the top N,
  and 1 for "reveal until a land". Land = Random.
- **Fetch lands and extra land drops skip review.** They never net a land,
  so there's nothing to judge: they're added as reviewed, with a blank
  Weighted score. An extra-land-drop card whose text may also get you a land
  (it explores, searches, or digs for one) stays a draft, as does a fetch
  land that hands another player a land.
- Cards whose count depends on X or the board, land recursion and removal
  are left **unscored** with a note saying why. Fill them in by hand using
  the rules above (recursion is scored normally; removal that helps an
  opponent gets deleted).

Checked against the hand-reviewed cards, drafts match the reviewed score
about 87% of the time. The misses are judgment calls (expected values,
modal spells, rebound). To approve drafts, use the **Review** page, or turn on **Edit mode** in the
explorer's sidebar, click the card, fix the numbers (the score previews as
you type) and press **Save & mark reviewed**. You can also edit
`data/cards.csv` directly and set `status` to `reviewed`. The
**Review status** filter shows reviewed cards, drafts, or both.

## What isn't listed

Cards that never get you a land of your own are deleted rather than left
unscored. Each one is recorded with a reason in `data/excluded.csv`, so
Scryfall searches don't suggest it again:

- doesn't get you a land at all (Lander and Map tokens aren't lands);
- gives the *target's controller* a land (Assassin's Trophy);
- puts the land on **top of your library** (Treefolk Harbinger);
- **transforms into a land** (the card itself becomes the land);
- adds no new lands (Trench Gorger, Mana Severance);
- the land effect can't work in Commander.

The **Missing cards** page lists hidden cards and can restore one.

## Filters and sorting

- **Color identity** works like Scryfall's commander filter. "Fits commander"
  shows cards whose color identity fits within the colors you pick;
  colorless cards always fit. Pick only **C** for a colorless commander.
  "Exactly" and "Including" match Scryfall's other color comparisons.
- **Cost** sorts by mana value, then by fewest colored symbols ({3} before
  {2}{G} before {G}{G}{G}), then by fewest colors. Lands with no cost count
  as 0.
