from pathlib import Path

import pytest

from ramp.calc import Weights, compute, explain, net_cmc
from ramp.model import Card, load_cards

ROOT = Path(__file__).resolve().parent.parent
W = Weights()


def card(**kw) -> Card:
    return Card(name=kw.pop("name", "Test"), **kw)


# Values taken from the original Google Sheet for cards whose Net CMC
# didn't change under the "don't subtract untapped mana" rule.
@pytest.mark.parametrize("c, cmc, expected", [
    (card(name="Land Tax", lands_to_hand=3), 1, 1 / 3),
    (card(name="Reshape the Earth", lands_to_battlefield=10, enters_tapped=True,
          land_filter="Any"), 9, 0.5142857143),
    (card(name="Khalni Heart Expedition", lands_to_battlefield=2, enters_tapped=True), 2, 2 / 3),
    (card(name="Caravan Vigil", lands_to_battlefield=0.05, enters_tapped=False,
          lands_to_hand=1), 1, 0.9195402299),
    (card(name="Boundless Realms", lands_to_battlefield=5, enters_tapped=True), 7, 0.9333333333),
    (card(name="Cultivate", lands_to_battlefield=1, enters_tapped=True, lands_to_hand=1), 3, 1.2),
    (card(name="Realms Uncharted", lands_to_hand=2, land_filter="Any"), 3, 1.2),
    (card(name="Hour of Promise", lands_to_battlefield=2, enters_tapped=True,
          land_filter="Any"), 5, 1.428571429),
    (card(name="Explorer's Scope", extra_cost=1, lands_to_battlefield=1,
          enters_tapped=True, land_filter="Random"), 1, 1.333333333),
    (card(name="Thawing Glaciers", extra_cost=2, lands_to_battlefield=1,
          enters_tapped=True), 0, 1.333333333),
    (card(name="Weathered Wayfarer", extra_cost=1, lands_to_hand=1, land_filter="Any"), 1, 1.6),
    (card(name="Fertilid 2", extra_cost=4, lands_to_battlefield=2, enters_tapped=True), 3, 2.333333333),
    (card(name="Wood Elves", lands_to_battlefield=1, enters_tapped=False,
          land_filter="Forest"), 3, 1.714285714),
    (card(name="Reap and Sow", lands_to_battlefield=1, enters_tapped=False,
          land_filter="Any"), 4, 2.0),
])
def test_weighted_matches_sheet(c, cmc, expected):
    assert compute(c, cmc, W).weighted == pytest.approx(expected, rel=1e-6)


def test_untapped_mana_is_not_subtracted():
    # Skyshroud Claim used to be Net 2 (4 - 2 untapped); now Net CMC = CMC.
    c = card(name="Skyshroud Claim", lands_to_battlefield=2, enters_tapped=False,
             land_filter="Forest")
    m = compute(c, 4, W)
    assert m.net_cmc == 4
    assert m.weighted == pytest.approx(4 / 3.5)


def test_cost_override_replaces_cmc():
    c = card(cost_override=1, lands_to_battlefield=1, enters_tapped=False)
    assert net_cmc(c, 3) == 1
    assert compute(c, 3, W).weighted == pytest.approx(1 / 1.75)


def test_ratios_are_none_when_no_lands_in_that_zone():
    m = compute(card(lands_to_hand=2), 2, W)
    assert m.per_battlefield is None
    assert m.per_hand == 1
    assert m.per_fetched == 1


def test_unscored_cards_have_no_metrics():
    m = compute(card(scored=False, land_filter="Any"), 3, W)
    assert m.net_cmc == 3
    assert m.weighted is None and m.per_fetched is None


def test_unknown_cmc_gives_no_score():
    assert compute(card(lands_to_hand=1), None, W).weighted is None


def test_weights_from_config_match_defaults():
    assert Weights.load(ROOT / "config.toml") == Weights()


def test_custom_weights_change_score():
    c = card(lands_to_battlefield=1, enters_tapped=True)
    assert compute(c, 3, Weights(battlefield=3.0)).weighted == 1


def test_explain_mentions_extra_cost():
    c = card(extra_cost=1, extra_cost_note="Equip {1}", lands_to_battlefield=1, enters_tapped=True)
    text = "\n".join(explain(c, 1, W))
    assert "CMC 1 + 1 (Equip {1}) = 2" in text
    assert "Weighted score = 2 / 1.5 = 1.333" in text


def test_starter_csv_loads():
    cards = load_cards(ROOT / "data" / "cards.csv")
    assert len(cards) >= 20
    assert len({c.row_id for c in cards}) == len(cards)


def test_csv_requires_tapped_flag_for_battlefield_lands(tmp_path):
    p = tmp_path / "cards.csv"
    p.write_text(
        "name,variant,set,collector_number,cost_override,extra_cost,extra_cost_note,"
        "lands_to_battlefield,enters_tapped,lands_to_hand,land_filter,repeatable,scored,"
        "assumption,notes\nBad,,,,,0,,1,,0,Basic,false,true,,\n", encoding="utf-8")
    with pytest.raises(ValueError, match="enters_tapped"):
        load_cards(p)
