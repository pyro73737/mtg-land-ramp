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
