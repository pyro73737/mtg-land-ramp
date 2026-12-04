from dataclasses import replace
from pathlib import Path

import pytest

from ramp.calc import CHANCE, Weights, compute, explain
from ramp.model import COLUMNS, Card, append_cards, load_cards, save_cards
from ramp.rating import rating_for, suggest
from ramp.review import RATINGS, queue
from ramp.scryfall import CardInfo

ROOT = Path(__file__).resolve().parent.parent
W = Weights()


def info(text, *, cmc=2.0, name="Test", type_line="Sorcery"):
    return CardInfo(name=name, cmc=cmc, mana_cost="", color_identity=["G"], type_line=type_line,
                    oracle_text=text, scryfall_uri="", image_small="", image_normal="",
                    set="tst", collector_number="1")


SEARCH_TWO = "Search your library for up to two basic land cards, put them onto the battlefield tapped."


@pytest.mark.parametrize("text, kw, expected", [
    (SEARCH_TWO, {}, 1),
    # An opponent having more lands is nearly always true with 3 opponents.
    ("When this creature enters, if an opponent controls more lands than you, you may search "
     "your library for a Plains card, put it onto the battlefield.", {}, 1),
    ("At the beginning of your upkeep, if an opponent controls more lands than you, you may "
     "search your library for up to three basic land cards, put them into your hand.", {}, 2),
    ("When this creature dies, each player may search their library for up to two basic land "
     "cards, put them onto the battlefield.", {}, 3),
    ("Whenever this creature attacks, search your library for a basic land card, put it onto "
     "the battlefield tapped.", {}, 3),
    # Entering is the easy way in, so attacking isn't required.
    ("Whenever this creature enters or attacks, search your library for a basic land card, put "
     "it onto the battlefield tapped.", {}, 1),
    ("Whenever an opponent attacks you, search your library for a basic land card, put it into "
     "your hand.", {}, 3),
    ("Search your library for up to X basic land cards, where X is the number of lands you "
     "control, put them onto the battlefield tapped.", {"cmc": 7}, 4),
    (SEARCH_TWO, {"cmc": 7}, 2),
    (SEARCH_TWO, {"cmc": 9}, 3),
    ("Tap seven untapped Druids you control: Gain control of all lands target player "
     "controls.", {}, 8),
    ("When this enchantment enters, search your library for up to five land cards that have "
     "different names, exile them.\nAt the beginning of your end step, choose a card at random "
     "exiled with this enchantment and put it onto the battlefield tapped.", {}, 3),
    ("+1: Untap target land.\n−8: Search your library for any number of Forest cards, "
     "put them onto the battlefield tapped.", {"type_line": "Legendary Planeswalker"}, 10),
    ("+1: Search your library for a basic Mountain card, put it into your hand.\n−7: "
     "Deal damage.", {"type_line": "Legendary Planeswalker"}, 1),
    # Reminder text isn't a condition.
    (SEARCH_TWO + " (At the beginning of your upkeep, if a creature died, nothing.)", {}, 1),
])
def test_suggested_rating(text, kw, expected):
    assert suggest(Card("Test"), info(text, **kw)).rating == expected


def test_variant_decides_whether_an_upgrade_is_needed():
    text = ("Search your library for up to two basic Forest cards. If you control a Nissa "
            "planeswalker, instead search your library for up to three land cards. Put them "
            "into your hand.")
    without = Card("Test", variant="Without Nissa")
    with_her = Card("Test", variant="With Nissa",
                    assumption="If you control a Nissa planeswalker: three lands")
    assert suggest(without, info(text)).rating == 1
    assert suggest(with_her, info(text)).rating == 6  # only a few cards qualify


@pytest.mark.parametrize("text, expected", [
    # A land has to be in a graveyard already.
    ("Put target land card from a graveyard onto the battlefield under your control.", 3),
    ("Return target land card from your graveyard to your hand.", 3),
    # The card mills the land there itself, or never gives it to you.
    ("Mill five cards, then you may put a land card from your graveyard onto the "
     "battlefield tapped.", 1),
    ("Search your library for a basic land card, put it into your hand.\nPut target land card "
     "from your graveyard on top of your library.", 1),
])
def test_lands_from_a_graveyard(text, expected):
    assert suggest(Card("Test"), info(text)).rating == expected


def test_dying_the_same_turn_is_harder():
    text = ("Search your library for a basic land card, put it into your hand.\nMorbid — You "
            "may put that card onto the battlefield instead if a creature died this turn.")
    morbid = Card("Test", variant="Morbid", assumption="Morbid: a creature died this turn")
    assert suggest(morbid, info(text)).rating == 4
    assert suggest(Card("Test", variant="No morbid"), info(text)).rating == 1


def test_needing_a_second_particular_card():
    c = Card("Test", assumption="Assumes 4 lands in graveyard; need two cards to activate")
    s = suggest(c, info("When this creature enters, return all land cards from your graveyard "
                        "to the battlefield tapped."))
    assert s.rating == 9
    assert {r.category for r in s.reasons} == {"board", "pieces", "later"}


def test_cycling_ignores_the_cards_other_text():
    text = ("When this creature dies, search your library for a basic land card.\n"
            "Basic landcycling {2}")
    assert suggest(Card("Test", variant="Landcycled", cost_override=2),
                   info(text, cmc=8)).rating == 1


def test_reasons_are_explained():
    s = suggest(Card("Test"), info(SEARCH_TWO, cmc=9))
    assert s.why() == "+2 costs 9 or more mana"
    assert suggest(Card("Test"), None).why() == "no conditions found"


def test_your_rating_beats_the_suggestion():
    i = info(SEARCH_TWO, cmc=9)
    assert rating_for(Card("Test"), i) == 3
    assert rating_for(Card("Test", practicality=6), i) == 6


def test_realistic_score_divides_by_the_chance():
    c = Card("Test", lands_to_hand=2)
    m = compute(c, 2, W, suggested=4)
    assert (m.weighted, m.rating) == (1.0, 4)
    assert m.realistic == pytest.approx(1 / 0.70)
    assert compute(c, 2, W).realistic == m.weighted  # rating 1 changes nothing
    assert compute(replace(c, practicality=10), 2, W, suggested=4).realistic == pytest.approx(20)
    assert compute(Card("Test", scored=False), 2, W).realistic is None
    assert explain(c, 2, W, 4)[-2:] == ["Rating 4 (suggested) = 70% chance it happens",
                                        "Realistic score = 1.000 / 70% = 1.429"]


def test_chance_table_comes_from_config(tmp_path):
    assert Weights.load(ROOT / "config.toml").chance == pytest.approx(CHANCE)
    p = tmp_path / "config.toml"
    p.write_text("[practicality]\nchance = [100, 90, 80, 70, 60, 50, 40, 30, 20, 10]\n")
    assert Weights.load(p).chance[1] == pytest.approx(0.9)
    p.write_text("[practicality]\nchance = [100, 0]\n")
    with pytest.raises(ValueError):
        Weights.load(p)


def test_rating_is_saved_and_old_files_still_load(tmp_path):
    p = tmp_path / "cards.csv"
    save_cards(p, [Card("Alpha", practicality=7), Card("Beta")])
    assert [c.practicality for c in load_cards(p)] == [7, None]
    old = ",".join(COLUMNS[:-1])  # a file from before ratings
    p.write_text(old + "\nAlpha" + "," * (len(COLUMNS) - 2) + "\n", encoding="utf-8")
    assert load_cards(p)[0].practicality is None
    append_cards(p, [Card("Beta", practicality=3)])
    assert [(c.name, c.practicality) for c in load_cards(p)] == [("Alpha", None), ("Beta", 3)]


@pytest.mark.parametrize("bad", ["0", "11", "2.5", "high"])
def test_rating_must_be_one_to_ten(tmp_path, bad):
    p = tmp_path / "cards.csv"
    save_cards(p, [Card("Alpha", practicality=7)])
    p.write_text(p.read_text(encoding="utf-8").replace(",7\n", f",{bad}\n"), encoding="utf-8")
    with pytest.raises(ValueError, match="practicality"):
        load_cards(p)


def test_ratings_to_check_lists_unconfirmed_suggestions():
    cards = [Card("Late", lands_to_hand=1), Card("Easy", lands_to_hand=1),
             Card("Set", lands_to_hand=1, practicality=3), Card("NoLand")]
    texts = {"Late": "At the beginning of your upkeep, search your library for a basic land card.",
             "Easy": SEARCH_TWO}
    infos = {c.scryfall_key: info(texts.get(c.name, texts["Late"]), name=c.name) for c in cards}
    assert [c.name for c in queue(cards, infos, W, scope=RATINGS)] == ["Late"]
