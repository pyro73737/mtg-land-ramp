"""Filter helpers, modelled on Scryfall's advanced search."""
from __future__ import annotations

import re

COLORLESS = "C"
AT_MOST = "Fits commander (at most these)"
EXACTLY = "Exactly these colors"
INCLUDING = "Including these colors"
COLOR_MODES = [AT_MOST, EXACTLY, INCLUDING]


def identity_matches(identity: str, selected: set[str], mode: str = AT_MOST) -> bool:
    """Does a card's color identity (e.g. 'WG', or 'C' for colorless) match?

    `selected` holds W/U/B/R/G and optionally C. As on Scryfall, choosing only
    C means colorless: with AT_MOST that's a colorless commander, so only
    colorless cards fit. C alongside colors adds nothing, since colorless
    cards fit any commander.
    """
    if not selected:
        return True
    card = set(identity) - {COLORLESS}
    wanted = set(selected) - {COLORLESS}
    if mode == AT_MOST:
        return card <= wanted
    if mode == EXACTLY:
        return card == wanted
    if mode == INCLUDING:
        return wanted <= card if wanted else not card
    raise ValueError(f"unknown color mode {mode!r}")


BASIC_TYPES = ["Plains", "Island", "Swamp", "Mountain", "Forest"]
# What the Land fetched filter offers, grouped. Types found in the data that
# aren't listed here are added to "Other" automatically.
LAND_TOKEN_GROUPS = {
    "General": ["Any", "Basic", "Random"],
    "Basic land types": [f"Basic {t}" for t in BASIC_TYPES],
    "Land types (basic or not)": BASIC_TYPES,
    "Other": ["Gate", "Desert", "Snow"],
}


def land_tokens(land_filter: str) -> set[str]:
    """Split a land_filter value into the individual types it can fetch.

    'Basic, Gate' -> {'Basic', 'Gate'}; 'Basic Plains, Basic Forest' ->
    {'Basic Plains', 'Basic Forest'}. Spelling and plurals are normalized.
    """
    out = set()
    for part in land_filter.split(","):
        token = " ".join(w.capitalize() for w in part.split())
        if not token:
            continue
        if token in ("Basic Land", "Basic Lands"):
            token = "Basic"
        elif token.endswith("s") and token[:-1] in ("Gate", "Desert", "Cave", "Town"):
            token = token[:-1]
        out.add(token)
    return out


def land_token_groups(values) -> dict[str, list[str]]:
    """The filter groups, plus any extra types found in `values` under Other."""
    known = {t for group in LAND_TOKEN_GROUPS.values() for t in group}
    extra = sorted({t for v in values for t in land_tokens(v)} - known)
    groups = {k: list(v) for k, v in LAND_TOKEN_GROUPS.items()}
    groups["Other"] += extra
    return groups


def cost_order(mana_cost: str, cmc: float) -> float:
    """Sort key for a mana cost: easiest to cast first.

    Orders by mana value, then by how many symbols need specific mana
    ({3} before {2}{G} before {G}{G}{G}), then by how many different colors
    the cost asks for. Cards with no cost (lands) count as 0.
    Hybrid, Phyrexian and {C} symbols count as needing specific mana.
    """
    front = mana_cost.split("//")[0]
    symbols = re.findall(r"\{([^}]+)\}", front)
    specific = [s for s in symbols if set(s) & set("WUBRGC")]
    colors = set("".join(specific)) & set("WUBRG")
    return cmc * 10_000 + len(specific) * 100 + len(colors)


def main_types(type_line: str) -> set[str]:
    """Card types from a type line, across all faces ('Artifact Creature — Elk')."""
    types = set()
    for face in type_line.split("//"):
        types.update(face.split("—")[0].split())
    return types
