"""Suggest a practicality rating: how often a card's land effect really happens.

1 = it just works, 10 = almost never. A suggestion starts at 1 and adds points
for each condition on the ability that gets the land (and on what the row's
assumption or variant says was needed). A rating set by hand on the card
(`practicality` in cards.csv) always wins over the suggestion.

The rules are listed in docs/scoring.md, "Realistic score".
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from .draft import GAINS_LAND
from .model import Card
from .scryfall import CardInfo

LOWEST, HIGHEST = 1, 10

NUMBERS = {w: n for n, w in enumerate(
    "one two three four five six seven eight nine ten eleven twelve".split(), start=1)}
_NUM = r"(\d+|" + "|".join(NUMBERS) + r")"

LAND_WORD = r"(?:lands?|plains|islands?|swamps?|mountains?|forests?|gates?|deserts?|caves?|towns?)"
GETS_LAND = GAINS_LAND + [re.compile(p, re.I) for p in (
    rf"search(?:es)? [^.]*\blibrar(?:y|ies) for [^.]*\b{LAND_WORD}\b",
    rf"\b{LAND_WORD} cards?\b[^.]*\b(?:onto the battlefield|into your hand)",
    rf"\b(?:onto the battlefield|into your hand)\b[^.]*\b{LAND_WORD} cards?\b",
    rf"\breturns? [^.]*\b{LAND_WORD}\b[^.]*\bfrom [^.]*graveyard",
    # Ways a land can arrive that don't name one.
    r"\bpermanent cards?\b[^.]*\b(?:onto the battlefield|to your hand|into your hand)",
    r"\breturns? [^.]*\bpermanent card",
    r"\buntil you (?:reveal|exile) [^.]*\bland card",
    r"\blander tokens?\b",
    r"\bit's a (?:forest )?land\b",
)]

# A land taken out of any graveyard ("put target land card from a graveyard onto
# the battlefield", "return a land card from your graveyard to your hand").
_WHOSE = (r"(?:your |a |an opponent's |target (?:player|opponent)'s |that player's |their |all "
          r"|each player's )")
FROM_GRAVEYARD = re.compile(rf"\b(?:returns?|puts?) [^.]*\b{LAND_WORD}\b[^.]*\b(?:from|in) "
                            rf"{_WHOSE}graveyards?\b[^.]*\b(?:onto the battlefield|hand)\b")
PARTICULAR_PLANESWALKER = r"(?:a|an) \w+ planeswalker"  # "a Nissa planeswalker"


@dataclass(frozen=True)
class Reason:
    category: str  # opponent, later, attack, death, board, pieces, mana, ultimate
    points: int
    text: str


@dataclass(frozen=True)
class Suggestion:
    rating: int
    reasons: tuple[Reason, ...] = ()

    def why(self) -> str:
        """'+1 happens on a later turn, +2 needs a board you build'."""
        if not self.reasons:
            return "no conditions found"
        return ", ".join(r.text if r.category == "ultimate" else f"+{r.points} {r.text}"
                         for r in self.reasons)


def _number(word: str) -> int:
    return int(word) if word.isdigit() else NUMBERS.get(word, 0)


def _gets_land(text: str) -> bool:
    return any(p.search(text) for p in GETS_LAND)


def _land_abilities(info: CardInfo) -> list[list[str]]:
    """The abilities (lines of rules text) that get you a land. Each entry is
    the line plus any lines it depends on: the heading above a modal bullet, or
    a later line that delivers cards the first one exiled."""
    text = re.sub(r"\([^)]*\)", "", info.oracle_text).lower()  # drop reminder text
    lines = [ln.strip() for ln in text.split("\n") if ln.strip()]
    found = []
    heading = ""
    for n, line in enumerate(lines):
        if not line.startswith("•"):
            heading = line
        if not _gets_land(line):
            continue
        unit = [line.lstrip("• ")]
        if line.startswith("•"):
            unit.insert(0, heading)
        if re.search(r"\bexile (?:them|those cards|it)\b", line):
            unit += [later for later in lines[n + 1:] if "exiled" in later]
        found.append(unit)
    return found


def _without_upgrades(line: str) -> str:
    """Drop 'if ..., instead ...' sentences: they improve the effect, they aren't
    needed for it (Nissa's Triumph works without Nissa)."""
    kept = " ".join(s for s in re.split(r"(?<=\.)\s+", line)
                    if not (s.startswith("if ") and "instead" in s))
    return kept if _gets_land(kept) or not _gets_land(line) else line


def _body(line: str) -> str:
    """The line without its ability word or saga chapter ('morbid — ...')."""
    return re.sub(r"^[a-z' ]+ — |^[ivx, ]+ — ", "", line)


def _line_reasons(line: str, info: CardInfo, delivery: bool = False) -> list[Reason]:
    """Conditions on one line. `delivery` marks a line that hands over cards an
    earlier line set aside."""
    out: list[Reason] = []

    def add(category: str, points: int, text: str) -> None:
        out.append(Reason(category, points, text))

    body = _body(line)
    trigger = body.split(", ")[0] if re.match(r"(when|whenever|at the beginning)\b", body) else ""
    names = {info.name.split(" //")[0].lower(), info.name.split(",")[0].lower()}

    chapter = re.match(r"([ivx]+)[, ].*?— |([ivx]+) — ", line)
    if chapter and (chapter.group(1) or chapter.group(2)) != "i":
        add("later", 1, "a later saga chapter")
    if trigger.startswith("at the beginning"):
        if delivery:
            add("later", 2, "the lands trickle in over later turns")
        else:
            add("later", 1, "happens on a later turn")

    # Opponents. "More lands than you" is nearly always true with 3 opponents.
    if re.search(r"controls more lands", line):
        add("opponent", 0, "an opponent has more lands (nearly always, with 3 opponents)")
    if re.search(r"attacks? you\b|deals? (?:combat )?damage to you\b", trigger) \
            or "attacking you" in line:
        add("opponent", 2, "an opponent has to attack or damage you")
    elif "opponent" in trigger.replace("damage to an opponent", ""):  # that's your attack
        if re.search(r"\b(?:white|blue|black|red|green)\b|searches", trigger):
            add("opponent", 2, "needs an opponent to do something specific")
        else:
            add("opponent", 1, "depends on an opponent doing something")
    elif re.search(r"if (?:an|target|that) opponent (?!controls more lands)", line):
        add("opponent", 1, "depends on opponents")

    if re.search(r"\battacks?\b|deals? (?:combat )?damage", trigger) \
            and not re.search(r"enters(?: the battlefield)? or attacks|attacks? you\b", trigger):
        add("attack", 2, "a creature has to attack or connect")
    if "is dealt damage" in trigger:
        add("attack", 2, "a creature has to take damage")

    if re.search(r"\bdies\b|leaves the battlefield|is put into a graveyard from the battlefield",
                 trigger) \
            and not re.search(r"enters(?: the battlefield)? or (?:dies|leaves)", trigger):
        itself = (re.search(r"this (?:creature|artifact|enchantment|permanent)|(?:enchanted|equipped)"
                            r" creature", trigger) or any(n in trigger for n in names))
        add("death", 2 if itself else 1,
            "this card (or its creature) has to die" if itself else "something has to die")
    if re.search(r"a creature died (?:under your control )?this turn", line):
        add("death", 3, "a creature has to die that same turn")

    tapped = re.search(rf"tap {_NUM} untapped", line)
    if tapped and _number(tapped.group(1)) >= 2:
        n = _number(tapped.group(1))
        add("board", min(n, 7), f"needs {n} untapped permanents to tap")
    threshold = re.search(rf"(?:you control|you have|there are|it has|remove) {_NUM} or more"
                          rf"|{_NUM} or more [\w' ]*(?:counters|cards in your graveyard)"
                          rf"|remove {_NUM} [\w ]*counters", line)
    if threshold:
        n = _number(next(g for g in threshold.groups() if g))
        if n >= 2:
            add("board", 3 if n >= 7 else 2, "needs a board or counters built up first")
    if trigger.startswith("when you sacrifice this"):
        add("board", 2, "needs a board or counters built up first")
    if re.search(r"face-down|you sacrifice a food|you commit a crime|you scry", trigger):
        add("board", 2, "needs another card to set it off")
    if re.search(rf"(?:if|as long as) you control {PARTICULAR_PLANESWALKER}", line):
        add("pieces", 5, "needs a particular card in play")
    if re.search(r"(?:if|as long as) you control (?:a|an|another) (?!commander|\w+ planeswalker)",
                 line):
        add("board", 2, "needs something else on your battlefield")
    if re.search(r"where x is [^.]*you control|equal to the [^.]*you control"
                 r"|for each [^.]*you control", line):
        add("board", 2, "the amount depends on your board")
    # A card that just milled the land supplies its own graveyard.
    if re.search(rf"returns? [^.]*\b{LAND_WORD}\b[^.]*\bfrom (?:your|a) graveyard", line) \
            or FROM_GRAVEYARD.search(line) and not re.search(r"\bmills? ", line):
        add("board", 2, "needs lands in a graveyard")
    return out


def _ultimate(info: CardInfo, abilities: list[list[str]]) -> bool:
    """Every way to get a land is a planeswalker ability of -5 or more."""
    if "Planeswalker" not in info.type_line or not abilities:
        return False
    costs = [re.match(r"[−-](\d+):", unit[0]) for unit in abilities]
    return all(m and int(m.group(1)) >= 5 for m in costs)


def _row_reasons(card: Card) -> list[Reason]:
    """Conditions this row assumes, from its variant name and assumption."""
    text = f"{card.variant}. {card.assumption}".lower()
    out = []

    def add(pattern: str, category: str, points: int, why: str) -> None:
        if re.search(pattern, text):
            out.append(Reason(category, points, why))

    add(r"more lands|behind on lands", "opponent", 0,
        "an opponent has more lands (nearly always, with 3 opponents)")
    add(r"combat damage|needs to attack|attack trigger", "attack", 2,
        "a creature has to attack or connect")
    add(r"needs to die|must die", "death", 2, "this card (or its creature) has to die")
    add(r"(?<!no )\bmorbid\b|creature died", "death", 3, "a creature has to die that same turn")
    add(r"creature to die", "death", 1, "something has to die")
    add(rf"you control {PARTICULAR_PLANESWALKER}", "pieces", 5, "needs a particular card in play")
    # Two specific cards that combine (meld), then something has to set them off.
    pair = r"needs? two cards to |\bmeld"
    add(pair, "pieces", 5, "needs a second particular card")
    add(pair, "later", 1, "the pair then has to trigger")
    add(r"(?:^|[.;] |\bif )you control an? (?!\w+ planeswalker)|needs a commander"
        r"|needs \w+ untapped|\bcoven\b|\bdelirium\b|\brevolt\b|spell mastery|threshold:"
        r"|or more cards in your graveyard",
        "board", 2, "needs a board or graveyard set up first")
    add(rf"\b{LAND_WORD}(?: card)?s? (?:is )?(?:the target )?in (?:your |the |a |both )?graveyard",
        "board", 2, "needs lands in a graveyard")
    return out


def _mana_reasons(card: Card, info: CardInfo) -> list[Reason]:
    cast = card.cost_override if card.cost_override is not None else info.cmc
    if cast >= 9:
        return [Reason("mana", 2, "costs 9 or more mana")]
    if cast >= 7:
        return [Reason("mana", 1, "costs 7 or more mana")]
    return []


def suggest(card: Card, info: CardInfo | None) -> Suggestion:
    """The suggested rating for one row, with the reasons for it."""
    if info is None:
        return Suggestion(LOWEST)
    # Cycling is something you simply do: the card's other text doesn't apply.
    cycled = "cycled" in card.variant.lower() or card.assumption.lower().startswith("cycled")
    abilities = [] if cycled else _land_abilities(info)
    if _ultimate(info, abilities):
        return Suggestion(HIGHEST, (Reason("ultimate", HIGHEST - LOWEST,
                                           "only a planeswalker ultimate gets the lands"),))
    options = []
    for unit in abilities:
        options.append([r for n, line in enumerate(unit)
                        for r in _line_reasons(_without_upgrades(line), info,
                                               delivery=n > 0 and "exiled" in line)])
    # With several ways to get a land, the easiest one counts.
    easiest = min(options, key=lambda rs: sum(r.points for r in _strongest(rs)), default=[])
    reasons = _strongest(easiest + _row_reasons(card) + _mana_reasons(card, info))
    total = LOWEST + sum(r.points for r in reasons)
    return Suggestion(min(total, HIGHEST), tuple(reasons))


def _strongest(reasons: list[Reason]) -> list[Reason]:
    """One reason per category (the biggest), so nothing is counted twice."""
    best: dict[str, Reason] = {}
    for r in reasons:
        if r.category not in best or r.points > best[r.category].points:
            best[r.category] = r
    return list(best.values())


def rating_for(card: Card, info: CardInfo | None) -> int:
    """The rating in force: the one set on the card, else the suggestion."""
    return card.practicality if card.practicality is not None else suggest(card, info).rating
