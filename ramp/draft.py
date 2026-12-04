"""Draft a cards.csv row from a card's rules text.

This is a best-effort reader for the common wordings ("Search your library
for up to two basic land cards, put them onto the battlefield tapped").
Rows are marked status=draft so a person can check them. The exception is the
two kinds with nothing to judge, because they never net a land: plain fetch
lands and extra land drops. Those come out reviewed. When it can't read the
effect confidently, the row is unscored and says why.
"""
from __future__ import annotations

import re
from dataclasses import replace

from .candidates import (BOTH, EXTRA_DROPS, FETCH_LAND, LANDCYCLING, OTHER, RECURSION,
                         REMOVAL, TO_BATTLEFIELD, TO_HAND, categorize_text)
from .model import DRAFT, REVIEWED, Card
from .scryfall import CardInfo

NUMBERS = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5}
LAND_TYPES = ["Plains", "Island", "Swamp", "Mountain", "Forest"]
SEARCH = re.compile(r"search(?:es)? (?:your|their|his or her) library for ([^.]*)", re.I)
UNREAD = "Couldn't read the effect automatically; fill in by hand"
FETCH_NO_NET = "Fetch land: gets a land and sacrifices itself, so no net land (fixing, not ramp)"
DROP_NO_NET = "Extra land drop / puts a land from your hand: no net land from this card"
DROP_CHECK = "Extra land drops, but the text may also get you a land; fill in by hand"

# Wordings that get you a land of your own. An extra-land-drop card with any of
# these needs a person to look at it.
GAINS_LAND = [re.compile(p, re.I) for p in (
    r"search(?:es)? (?:your|their) library for [^.]*\b(?:land|plains|island|swamp|mountain|forest"
    r"|gate|desert|cave|town)",
    r"\bexplores?\b",
    r"\btakes? the initiative",
    r"if (?:it'?s|that card is) a land(?: card)?, (?:you may )?put",
    r"\bland cards? (?:from among them|revealed)",
    r"\bland cards?\b[^.]*\binto your hand",
    r"\b(?:return|put)s?\b[^.]*\bland cards?\b[^.]*\bgraveyards?\b",
    r"\bland (?:creature )?tokens?\b",
    r"\bgain control of [^.]*\blands?\b",
)]


def may_gain_land(text: str) -> bool:
    return any(p.search(text) for p in GAINS_LAND)


def _sacrifices_itself_on_a_trigger(info: CardInfo) -> bool:
    """'When this land enters, sacrifice it' or 'When X is put into a graveyard'."""
    me = rf"(?:this land|{re.escape(info.name.split(' //')[0])})"
    return bool(re.search(rf"when {me} (?:enters(?: the battlefield)?, sacrifice it"
                          r"|is put into a graveyard)", info.oracle_text, re.I))


def mana_value(cost: str) -> float:
    """Mana in a cost string: '{2}{G}' -> 3, '{T}' -> 0, '{X}' -> 0."""
    total = 0.0
    for sym in re.findall(r"\{([^}]+)\}", cost):
        if sym.isdigit():
            total += int(sym)
        elif sym.upper() in ("T", "Q", "X", "E"):
            continue
        else:
            total += 1
    return total


# Every nonbasic land type (Scryfall /catalog/land-types), plus "artifact land".
OTHER_LAND_TYPES = ["Cave", "Cloud", "Desert", "Gate", "Lair", "Locus", "Mine", "Planet",
                    "Power-Plant", "Sphere", "Tower", "Town", "Urza's"]


def _has_word(word: str, text: str) -> bool:
    return bool(re.search(r"\b" + re.escape(word.lower()) + r"s?\b", text))


def land_filter(phrase: str) -> str:
    """What a 'search your library for ...' phrase can find.

    'a basic land card or a Town card' -> 'Basic, Town'; 'an artifact land
    card' -> 'Artifact'; 'a Mountain or Cave card' -> 'Mountain, Cave';
    'a land card' -> 'Any'.
    """
    p = phrase.lower()
    types = [t for t in LAND_TYPES if _has_word(t, p)]
    others = [t for t in OTHER_LAND_TYPES if _has_word(t, p)]
    if re.search(r"\bartifact lands?\b", p):
        others.insert(0, "Artifact")
    if "snow" in p and not types and not others:
        return "Snow"
    # "a basic land card", or "a basic, Sphere, or Locus land card" (Monument to Perfection)
    if "basic land" in p or (re.search(r"\bbasic\b", p) and not types):
        return ", ".join(["Basic"] + others)
    if types and "basic" in p:
        return ", ".join([f"Basic {t}" for t in types] + others)
    if types or others:
        return ", ".join(types + others)
    if "land card" in p:
        return "Any"
    return "Basic"


def _count(phrase: str) -> float | None:
    m = re.match(r"\s*(?:up to )?(a|an|one|two|three|four|five|x)\b", phrase, re.I)
    if not m:
        return None
    word = m.group(1).lower()
    if word == "x":
        return None
    # "a Plains card, an Island card, and a Swamp card" lists one land each.
    # "a basic land card or a Gate card" is still one land.
    if word in ("a", "an") and " or " not in phrase.lower():
        listed = len(re.findall(
            r"\ban? (?:basic |snow )*(?:plains|island|swamp|mountain|forest|land|gate|desert"
            r"|cave|town)\b[\w ]*?card\b", phrase, re.I))
        return max(1, listed)
    return NUMBERS[word]


TYPECYCLING = re.compile(r"\b(basic land|artifact land|land|plains|island|swamp|mountain|forest"
                         r"|desert|wastes)cycling ((?:\{[^}]+\})+)", re.I)
CYCLE_TRIGGER = re.compile(r"when you cycle", re.I)


def _landcycling(info: CardInfo) -> Card | None:
    """Landcycling and land-type cycling (Forestcycling {2}, Basic landcycling {1}{G}...).

    You pay the cycling cost instead of casting the card and put a land into
    your hand, so the cycling cost is the whole cost. Cards with several
    (Pale Recluse: forestcycling and plainscycling) list every land type.
    """
    found = TYPECYCLING.findall(info.oracle_text)
    if not found:
        return None
    kinds = []
    for kind, _ in found:
        k = kind.lower()
        name = {"basic land": "Basic", "land": "Any", "artifact land": "Artifact"}.get(
            k, k.title())
        if name not in kinds:
            kinds.append(name)
    cost = min(mana_value(c) for _, c in found)
    costs = ", ".join(f"{k.lower()}cycling {c}" for k, c in found)
    return Card(name=info.name, variant="Landcycled", cost_override=cost, mana_refund=0,
                lands_to_hand=1, land_filter=", ".join(kinds),
                assumption=f"Cycled instead of cast ({costs})")


def _cycle_trigger(info: CardInfo) -> Card | None:
    """'Cycling {2}{G}' plus 'When you cycle this card, search ... into your hand'
    (Krosan Tusker): the cycling cost is the cost; the land comes from the trigger."""
    cyc = re.search(r"\bcycling ((?:\{[^}]+\})+)", info.oracle_text, re.I)
    line = next((ln for ln in info.oracle_text.split("\n") if CYCLE_TRIGGER.search(ln)
                 and SEARCH.search(ln)), None)
    if not cyc or not line:
        return None
    low = line.lower()
    phrase = SEARCH.search(line).group(1)
    count = _count(phrase) or 1
    on_bf = "onto the battlefield" in low
    return Card(name=info.name, variant="Cycled", cost_override=mana_value(cyc.group(1)),
                mana_refund=None if on_bf else 0,
                lands_to_battlefield=count if on_bf else 0,
                enters_tapped=("battlefield tapped" in low) if on_bf else None,
                lands_to_hand=0 if on_bf else count, land_filter=land_filter(phrase),
                assumption=f"Cycled for {cyc.group(1)} instead of cast; cycling also draws "
                           "a card")


# Effects that dig through the top of the library rather than searching it.
# Scored like Explorer's Scope / Elvish Rejuvenator: assume the land shows up.
# Commander decks run ~33-40% lands. Kept simple:
#   a single top card is a land 40% of the time (0.67 if it scries first);
#   with several cards, a third of them are lands (3 cards -> 1 land),
#   capped at how many lands the effect can take.
LAND_CHANCE = 0.4
MANIPULATED_CHANCE = 0.67
LAND_SHARE = 1 / 3
DIG_WORDS = {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
             "nine": 9, "ten": 10}

_DEST = r"(?P<dest>onto the battlefield(?: tapped)?|into your hand)"
UNTIL = re.compile(r"until you reveal (?P<n>a|an|one|two|three) land cards?\. put (?:that card|"
                   r"those (?:land )?cards|them) " + _DEST, re.I)
TOP_N = re.compile(r"(?:look at|reveal) the top (?P<k>\w+) cards of your library[^.]*\. "
                   r"(?:you may )?put (?:a|an|one) land card from among them " + _DEST, re.I)
TOP_ONE = re.compile(r"(?:look at|reveal) the top card of your library\.\s*if (?:it'?s )?an? "
                     r"(?:basic )?land card[^,]*, (?:you may )?put (?:it|that card) " + _DEST, re.I)


def top_card_chance(line: str) -> tuple[float, str] | None:
    """(expected lands, assumption) for dig effects, or None.

    Top card: 0.4 (0.67 if the ability scries/surveils first, e.g. Thrasios).
    Top N cards, take a land: N/3 lands, at most 1.
    Reveal until a land: guaranteed.
    """
    m = UNTIL.search(line)
    if m:
        return NUMBERS[m.group("n").lower()], "Reveals until it finds a land"
    m = TOP_N.search(line)
    if m:
        k = DIG_WORDS.get(m.group("k").lower()) or (int(m.group("k")) if m.group("k").isdigit()
                                                    else None)
        if k:
            lands = round(min(1.0, k * LAND_SHARE), 2)
            return lands, f"About a third of the top {k} cards are lands; takes one"
    m = TOP_ONE.search(line)
    if m:
        if re.search(r"\b(scry|surveil)\b", line[:m.start()], re.I):
            return MANIPULATED_CHANCE, (f"{MANIPULATED_CHANCE:.0%} chance: it scries or "
                                        "surveils first, so you can dig for a land")
        return LAND_CHANCE, f"{LAND_CHANCE:.0%} chance the top card is a land"
    return None


def _top_of_library(info: CardInfo) -> tuple[str, float, str, str] | None:
    """(line, expected lands, destination, assumption) for dig-style effects."""
    for line in info.oracle_text.split("\n"):
        found = top_card_chance(line)
        if found:
            m = UNTIL.search(line) or TOP_N.search(line) or TOP_ONE.search(line)
            return line, found[0], m.group("dest").lower(), found[1]
    return None


def _temporary(low_line: str) -> bool:
    """Lands that only stay until end of turn (Will Riker: 'Sacrifice those lands at the
    beginning of your next end step')."""
    return bool(re.search(r"sacrifice (them|those lands|those cards|it|that land)[^.]*"
                          r"(end step|end of turn)", low_line))


def _delayed_refund(low_line: str) -> float | None:
    """Mana back only when the land arrives as you pay (spells, enters triggers,
    activations). Lands from later triggers (dies, upkeep, attacks) give none."""
    trigger = re.match(r"(when|whenever|at the beginning)\b([^,]*)", low_line)
    if trigger and " enters" not in trigger.group(2):
        return 0.0
    return None


def draft_card(info: CardInfo, category: str | None = None) -> Card:
    """A draft row for one card. Always returns a Card (unscored if unsure)."""
    category = category or categorize_text(info.type_line, info.oracle_text)
    base = Card(name=info.name, set_code=info.set, collector_number=info.collector_number,
                status=DRAFT, category=category)

    # Cycling comes first: these cards are used for their cycling cost, not cast.
    lc = _landcycling(info) or _cycle_trigger(info)
    if lc:
        return replace(lc, set_code=info.set, collector_number=info.collector_number,
                       status=DRAFT, category=LANDCYCLING)
    if category == EXTRA_DROPS:
        if may_gain_land(info.oracle_text):
            return replace(base, scored=False, assumption=DROP_CHECK)
        return replace(base, status=REVIEWED, assumption=DROP_NO_NET)  # nothing to judge
    if category in (RECURSION, REMOVAL, OTHER):
        why = {RECURSION: "Returns lands from the graveyard",
               REMOVAL: "Gives the target's controller a land", OTHER: UNREAD}[category]
        return replace(base, scored=False, assumption=why)

    lines = [ln for ln in info.oracle_text.split("\n") if SEARCH.search(ln)]
    if not lines:
        top = _top_of_library(info)
        if not top:
            return replace(base, scored=False, assumption=UNREAD)
        line, count, dest, why = top
        on_bf = dest.startswith("onto")
        low = line.lower()
        return replace(
            base, lands_to_battlefield=count if on_bf else 0,
            lands_temporary=count if on_bf and _temporary(low) else 0,
            mana_refund=_delayed_refund(low),
            enters_tapped=("tapped" in dest) if on_bf else None,
            lands_to_hand=0 if on_bf else count, land_filter="Random",
            repeatable=low.startswith(("whenever", "at the beginning")) or ":" in line[:40],
            assumption=why)
    line = lines[0]
    found = SEARCH.search(line)
    phrase = found.group(1)
    count = _count(phrase)
    if count is None:
        return replace(base, scored=False,
                       assumption="Land count depends on X or the board; fill in by hand")

    low = line.lower()
    to_bf = to_hand = 0.0
    tapped = None
    if re.search(r"put one (?:of them )?onto the battlefield tapped and the (?:other|rest)", low):
        to_bf, tapped, to_hand = 1, True, count - 1
    elif "onto the battlefield" in low:
        to_bf = count
        tapped = "battlefield tapped" in low or "under your control tapped" in low
    elif "into your hand" in low or "into their hand" in low:
        to_hand = count
    else:
        return replace(base, scored=False, assumption=UNREAD)

    # Costs and whether it can happen again.
    extra, notes, sacrificed = 0.0, [], 0.0
    repeatable = False
    is_land = "Land" in info.type_line.split("—")[0]
    # Activated ability: "<cost>: Search your library ..."
    colon = line.find(":")
    cost_part = line[:colon] if 0 <= colon < found.start() else ""
    if "(" in cost_part:
        # Keyword with reminder text: "Transmute {1}{U}{U} ({1}{U}{U}, Discard this card:"
        # The cost is the part inside the reminder; don't count it twice.
        cost_part = cost_part.rsplit("(", 1)[1]
    override = None
    early_assumptions: list[str] = []
    from_hand = bool(cost_part) and bool(re.search(
        r"discard (this card|it\b|" + re.escape(info.name.split(' //')[0]) + ")", cost_part, re.I))
    if from_hand:
        # Used from your hand instead of casting it (Channel, Herd Migration):
        # like cycling, the ability's cost is the whole cost.
        override = mana_value(cost_part)
        early_assumptions.append("Activated from your hand instead of casting it")
    mutate = re.search(r"mutate ((?:\{[^}]+\})+)", info.oracle_text, re.I)
    if mutate and re.search(r"whenever this creature mutates", low):
        # The land only comes when it mutates, so you pay the mutate cost.
        override = mana_value(mutate.group(1))
        early_assumptions.append(f"Cast for its mutate cost {mutate.group(1)}")
    repeat = re.search(r"choose (two|three|four)\.\s*you may choose the same mode more than once",
                       info.oracle_text, re.I)
    if repeat:
        k = NUMBERS[repeat.group(1).lower()]
        to_bf, to_hand = to_bf * k, to_hand * k
        early_assumptions.append(f"Chooses the land mode all {k} times")
    land_sacrificed_itself = False
    if from_hand:
        pass  # no activation cost on top: it replaces the casting cost
    elif cost_part:
        mv = mana_value(cost_part)
        if mv:
            extra += mv
            notes.append(f"Activation {''.join(re.findall(r'{[^}]+}', cost_part)).replace('{T}', '')}")
        self_sac = re.search(r"sacrifice (this|it\b|" + re.escape(info.name.split(' //')[0])
                             + ")", cost_part, re.I)
        if re.search(r"sacrifice an? (?:untapped )?land", cost_part, re.I):
            sacrificed += 1
        if is_land and self_sac:
            # The land is lost, but playing it was just your normal land drop.
            sacrificed += 1
            land_sacrificed_itself = True
        repeatable = not self_sac
    elif low.startswith(("at the beginning", "whenever")):
        repeatable = True
        if "equipped creature" in low:
            eq = re.search(r"Equip (\{[^}]+\}(?:\{[^}]+\})*)", info.oracle_text)
            if eq:
                extra += mana_value(eq.group(1))
                notes.append(f"Equip {eq.group(1)}")
    if not cost_part:
        # "you may pay {3}" inside a triggered ability (Canoptek Wraith)
        paid = re.search(r"\bpay ((?:\{[^}]+\})+)", line[:found.start()], re.I)
        if paid:
            extra += mana_value(paid.group(1))
            notes.append(f"Pay {paid.group(1)}")
        # Harrow's additional cost, Springbloom Druid's "you may sacrifice a land"
        if re.search(r"sacrifice an? land", info.oracle_text, re.I):
            sacrificed += 1
    if re.search(r"\bflashback\b", info.oracle_text, re.I):
        repeatable = True

    # Spree: "+ {1} — Search your library ..."
    spree = re.match(r"\+ ((?:\{[^}]+\})+)", line)
    if spree:
        extra += mana_value(spree.group(1))
        notes.append(f"Spree {spree.group(1)}")

    assumptions = list(early_assumptions)
    refund = _delayed_refund(low)
    temporary = to_bf if to_bf and _temporary(low) else 0.0
    if sacrificed > to_bf - temporary:
        # e.g. Sprouting Goblin: sacrifice a land, put a land into your hand.
        return replace(base, scored=False, lands_to_hand=to_hand,
                       land_filter=land_filter(phrase),
                       assumption="Trades a land on the battlefield for one in hand; "
                                  "fill in by hand")
    # A land that sacrifices or loses itself to fetch one land just replaces itself.
    if is_land and to_bf + to_hand <= 1 and re.search(
            r"sacrifice (it|this)|is put into a graveyard", info.oracle_text, re.I):
        plain = ((land_sacrificed_itself or _sacrifices_itself_on_a_trigger(info))
                 and to_bf == 1 and not to_hand and not temporary
                 # Ghost Quarter and friends also hand someone else a land.
                 and not re.search(r"controller|each player", low))
        if plain:
            return replace(
                base, category=FETCH_LAND, status=REVIEWED, extra_cost=extra,
                extra_cost_note=" + ".join(notes), mana_refund=None if tapped else 0.0,
                lands_to_battlefield=1.0, lands_sacrificed=1.0, enters_tapped=tapped,
                land_filter=land_filter(phrase), assumption=FETCH_NO_NET)
        return replace(base, category=FETCH_LAND, scored=False,
                       assumption="Replaces itself (no net land)")
    # Only a land that goes back to your hand costs a second land drop (Thawing
    # Glaciers); otherwise playing it was the land drop you'd make anyway.
    name = re.escape(info.name.split(" //")[0])
    if is_land and re.search(rf"return (this land|{name}) to (its owner's|your) hand",
                             info.oracle_text, re.I):
        extra += 1
        notes.append("1 land drop to replay it")
    if land_sacrificed_itself and to_bf and tapped is False and refund is None:
        # One untapped land only replaces the mana your land drop would have given.
        refund = to_bf - temporary - sacrificed
    if re.search(r"opponent controls more lands|controls more lands than you", info.oracle_text,
                 re.I):
        assumptions.append("Only if an opponent controls more lands")
    scored = to_bf - sacrificed - temporary + to_hand > 0 or temporary > 0
    if not scored:
        assumptions.append("Replaces itself (no net land)" if category == FETCH_LAND else UNREAD)
    return replace(
        base, cost_override=override,
        extra_cost=extra, extra_cost_note=" + ".join(notes), mana_refund=refund,
        lands_to_battlefield=to_bf, lands_sacrificed=sacrificed, lands_temporary=temporary,
        enters_tapped=tapped if to_bf else None, lands_to_hand=to_hand,
        land_filter=land_filter(phrase), repeatable=repeatable, scored=scored,
        assumption="; ".join(assumptions))
