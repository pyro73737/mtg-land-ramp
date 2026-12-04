# Practicality rating: how it was decided

**Built:** option D (divide the Weighted score by a chance for each 1-10
rating), with mana cost as rating points and "an opponent has more lands"
rated as nearly always true. The rules in force are in
[scoring.md](scoring.md), under *Realistic score*. The rest of this page is
the comparison the choice was made from; its sample ratings were guesses.

## The calculation before ratings

```text
Fetch Cost     = CMC (or cost override) + extra cost - mana refund
                 mana refund = 1 per land that enters untapped, unless set by hand

Cost used      = Fetch Cost, but never below 0.25
                 if Fetch Cost is 0 or less: 0.25 / (1 - Fetch Cost)

Weighted lands = net battlefield lands x (1.5 + 0.25 if Any)
               + lands to hand         x (1.0 + 0.25 if Any)
               + untapped temporary lands x 0.1
                 net battlefield = entering - sacrificed - temporary

Weighted score = Cost used / Weighted lands          lower is better
```

The untapped bonus exists in `config.toml` but is 0, because untapped lands
already lower Fetch Cost through the mana refund.

| Card | Fetch Cost | Weighted lands | Score |
|---|---|---|---|
| Three Visits | 2 CMC - 1 untapped = 1 | 1 x 1.5 = 1.5 | 0.667 |
| Harrow | 3 CMC - 2 untapped = 1 | (2 - 1 sacrificed) x 1.5 = 1.5 | 0.667 |
| Cultivate | 3 | 1 x 1.5 + 1 hand x 1.0 = 2.5 | 1.200 |
| Land Tax | 1 | 3 hand x 1.0 = 3 | 0.333 |
| Veteran Explorer | 1 | 2 x 1.5 = 3 | 0.333 |
| Omenpath Journey | 4 | 5 x 1.75 (Any) = 8.75 | 0.457 |
| Boundless Realms | 7 | 5 x 1.5 = 7.5 | 0.933 |
| Reshape the Earth | 9 | 10 x 1.75 (Any) = 17.5 | 0.514 |
| Nissa, Who Shakes the World | 5 | 10 x 1.5 = 15 | 0.333 |
| Gilt-Leaf Archdruid | 5 CMC + 12 extra = 17 | 7 x 1.75 (Any) = 12.25 | 1.388 |

## Putting the rating inside the calculation

The rating becomes a **chance** that shrinks the weighted lands, the same
place the Any bonus lives:

```text
Weighted lands = (battlefield lands x weight + hand lands x weight) x chance(D)
```

Nissa: 10 x 1.5 x 5% = 0.75 weighted lands, so 5 / 0.75 = **6.67**.
Omenpath Journey: 5 x 1.75 x 55% = 4.81, so 4 / 4.81 = **0.83**.

This gives exactly the same numbers as dividing the score by the chance (the
earlier option D). Being inside the lands also leaves room to rate only the
conditional lands of a card later, if one rating per row proves too blunt.

### Choices for chance(D)

| D | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 |
|---|---|---|---|---|---|---|---|---|---|---|
| 1. Table (option D) | 100 | 95 | 85 | 70 | 55 | 45 | 35 | 25 | 15 | 5 |
| 2. Straight line | 100 | 90 | 80 | 70 | 60 | 50 | 40 | 30 | 20 | 10 |
| 3. Smooth curve | 100 | 99 | 95 | 89 | 81 | 71 | 58 | 43 | 25 | 5 |

- **Straight line** is the one that reads like a bonus: each point above 1
  takes 10% off a land's weight (0.15 off a battlefield land, 0.10 off a hand
  land).
- **Smooth curve** is `1 - 0.95 x ((D - 1) / 9)^2`: forgiving until about 6.

### 4. Cost tax (a different shape)

```text
Weighted score = (Cost used + 0.25 x (D - 1)^2) / Weighted lands
```

Works like extra cost. It is diluted by large land counts (Nissa only falls to
#196) and hits cheap one or two land cards hard, so it does **not** behave
like option D.

## Mana cost

"Cast cost" below is the cost override if set, otherwise CMC. Fetch Cost
already counts the mana, but a cost per land doesn't show that a 9-drop is
stuck in hand for much of the game.

- **By rating points** (manual): 7 or more mana +1, 9 or more +2.
- **5. Cast chance** (automatic): each mana above 4 takes 8% off the weighted
  lands, floor 20%. 5 = 92%, 6 = 84%, 7 = 76%, 8 = 68%, 9 = 60%, 10 = 52%.

  ```text
  Weighted lands = lands x weight x chance(D) x cast chance
  ```

- **6. Surcharge** (automatic): add 0.5 to the cost for each mana above 4.
  Gentler than 5 on cards with many lands.
- **7. Cast chance + diminishing lands** (optional extra lever): as 5, and net
  lands after the third count half. Only 11 cards net more than 3 lands.

Automatic choices don't change any card that costs 4 or less (135 of the 719
ranked cards cost more). With one of them, drop the mana points from the
rating so it isn't counted again.

## Where sample cards land

Rank out of 719. Each card is rated on its own; the others stay at 1. Options
5-7 also apply the mana rule to every card, and use the "D auto" rating (no
mana points in it). Ratings are guesses.

| Card | D / D auto | Now | 1 Table | 2 Line | 3 Curve | 4 Cost tax | 5 Cast chance | 6 Surcharge | 7 Cast + diminishing |
|---|---|---|---|---|---|---|---|---|---|
| Three Visits | 1 / 1 | #15 | #15 | #15 | #15 | #15 | #13 | #14 | #13 |
| Cultivate | 1 / 1 | #96 | #96 | #96 | #96 | #96 | #91 | #92 | #89 |
| Land Tax | 2 / 2 | #4 | #6 | #6 | #6 | #6 | #5 | #5 | #5 |
| Veteran Explorer | 4 / 4 | #4 | #7 | #7 | #6 | #79 | #7 | #7 | #5 |
| Boundless Realms | 4 / 3 | #38 | #104 | #104 | #79 | #103 | #161 | #101 | #203 |
| Omenpath Journey | 5 / 5 | #7 | #33 | #29 | #10 | #37 | #31 | #32 | #73 |
| Reshape the Earth | 4 / 2 | #9 | #28 | #28 | #14 | #14 | #35 | #27 | #158 |
| Gilt-Leaf Archdruid | 9 / 9 | #167 | #708 | #697 | #686 | #523 | #709 | #708 | #714 |
| Nissa, Who Shakes the World | 10 / 10 | #4 | #692 | #578 | #692 | #196 | #694 | #696 | #711 |

**Suggestion: 1 + 5.** The rating keeps option D's results, every part reads as
a percentage, and expensive cards are handled without rating them by hand.

## Earlier modifier ideas

Applied to the finished score S, for comparison:

| Option | Formula | Behaviour |
|---|---|---|
| A. Linear multiplier | S x (1 + 0.25 (D - 1)) | Too weak on very low scores |
| B. Compounding multiplier | S x 1.3^(D - 1) | Strong, but bites hard in the middle |
| C. Flat penalty | S + 0.4 (D - 1) | Pushes good cards down fast, even at low D |
| D. Chance it happens | S / chance(D) | Same results as choice 1 above |
| E. Curve | S x (1 + 0.2 (D - 1)) + 0.03 (D - 1)^2 | Between B and D |
