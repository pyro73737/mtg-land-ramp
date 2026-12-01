import pytest

from ramp.candidates import (BOTH, EXTRA_DROPS, FETCH_LAND, LANDCYCLING, RECURSION, REMOVAL,
                             TO_BATTLEFIELD, TO_HAND, categorize, find_missing)
from ramp.model import Card
from ramp.scryfall import CardInfo


def info(name="X", type_line="Sorcery", text=""):
    return CardInfo(name=name, cmc=2, mana_cost="{1}{G}", color_identity=["G"],
                    type_line=type_line, oracle_text=text, scryfall_uri="", image_small="",
                    image_normal="", set="", collector_number="")


@pytest.mark.parametrize("type_line, text, expected", [
    ("Land", "{T}, Sacrifice Evolving Wilds: Search your library for a basic land card, "
             "put it onto the battlefield tapped, then shuffle.", FETCH_LAND),
    ("Land", "{2}, {T}, Sacrifice Myriad Landscape: Search your library for up to two basic "
             "land cards that share a land type, put them onto the battlefield tapped", TO_BATTLEFIELD),
    ("Creature — Beast", "Basic landcycling {1}", LANDCYCLING),
    ("Instant", "Exile target creature. Its controller may search their library for a basic "
                "land card, put that card onto the battlefield tapped", REMOVAL),
    ("Legendary Land", "Destroy target artifact, enchantment, or nonbasic land an opponent "
                       "controls. That player may search their library for a land card", REMOVAL),
    ("Creature", "You may play an additional land on each of your turns.", EXTRA_DROPS),
    ("Sorcery", "Return up to two target land cards from your graveyard to the battlefield.",
     RECURSION),
    ("Sorcery", "Search your library for a basic land card, reveal it, put it into your hand",
     TO_HAND),
    ("Sorcery", "put one onto the battlefield tapped and the other into your hand", BOTH),
])
def test_categorize(type_line, text, expected):
    assert categorize(info(type_line=type_line, text=text)) == expected


class FakeSession:
    def __init__(self, pages):
        self.headers, self.pages, self.calls = {}, pages, 0

    def get(self, url, params=None, timeout=None):
        self.calls += 1
        page = self.pages[url if params is None else "first"]
        return type("R", (), {"status_code": 200, "json": lambda s: page,
                              "raise_for_status": lambda s: None})()


def card_json(name):
    return {"name": name, "cmc": 2, "type_line": "Sorcery", "oracle_text":
            "Search your library for a basic land card, put it onto the battlefield.",
            "color_identity": ["G"]}


def test_find_missing_follows_pages_and_skips_known():
    pages = {
        "first": {"data": [card_json("Cultivate"), card_json("New Card")], "has_more": True,
                  "next_page": "p2"},
        "p2": {"data": [card_json("Another")], "has_more": False},
    }
    s = FakeSession(pages)
    found = find_missing([Card("Cultivate")], [], session=s, queries={"q": "x"})
    assert [c.name for c in found] == ["Another", "New Card"]
    assert s.calls == 2
    assert found[0].category == TO_BATTLEFIELD
