from pathlib import Path

import pytest

from ramp.calc import Weights, compute, explain, net_cmc
from ramp.model import Card, load_cards

ROOT = Path(__file__).resolve().parent.parent
W = Weights()
SHEET_W = Weights(untapped_bonus=0.25)  # the original Google Sheet's weights


def card(**kw) -> Card:
    return Card(name=kw.pop("name", "Test"), **kw)


# Values taken from the original Google Sheet.
@pytest.mark.parametrize("c, cmc, expected", [
    (card(name="Harrow", lands_to_battlefield=2, lands_sacrificed=1, enters_tapped=False), 3,
     0.5714285714),
    (card(name="Skyshroud Claim", lands_to_battlefield=2, enters_tapped=False,
          land_filter="Forest"), 4, 0.5714285714),
    (card(name="Search for Tomorrow (Suspend)", cost_override=1, mana_refund=0,
          lands_to_battlefield=1, enters_tapped=False), 3, 0.5714285714),
    (card(name="Growth Spasm", mana_refund=1, lands_to_battlefield=1, enters_tapped=True), 3,
     1.333333333),
    (card(name="Land Tax", lands_to_hand=3), 1, 1 / 3),
    (card(name="Reshape the Earth", lands_to_battlefield=10, enters_tapped=True,
          land_filter="Any"), 9, 0.5142857143),
    (card(name="Khalni Heart Expedition", lands_to_battlefield=2, enters_tapped=True), 2, 2 / 3),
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
])
def test_weighted_matches_sheet(c, cmc, expected):
    assert compute(c, cmc, SHEET_W).weighted == pytest.approx(expected, rel=1e-6)


def test_untapped_counts_once_by_default():
    # Untamed Wilds: 3 - 1 untapped mana back = 2; 1 land x 1.5 (no untapped bonus)
    wilds = card(lands_to_battlefield=1, enters_tapped=False)
    # Cultivate: 3; 1 tapped land x 1.5 + 1 in hand x 1.0
    cultivate = card(lands_to_battlefield=1, enters_tapped=True, lands_to_hand=1)
    assert compute(wilds, 3, W).weighted == pytest.approx(2 / 1.5)
    assert compute(cultivate, 3, W).weighted == pytest.approx(1.2)
    assert compute(cultivate, 3, W).weighted < compute(wilds, 3, W).weighted


# Cards the old sheet didn't subtract untapped mana for (now fixed).
@pytest.mark.parametrize("c, cmc, net", [
    (card(name="Wood Elves", lands_to_battlefield=1, enters_tapped=False), 3, 2),
    (card(name="Caravan Vigil", lands_to_battlefield=0.05, enters_tapped=False,
          lands_to_hand=1), 1, 0.95),
    (card(name="Reap and Sow", lands_to_battlefield=1, enters_tapped=False,
          land_filter="Any"), 4, 3),
])
def test_untapped_lands_refund_mana(c, cmc, net):
    assert net_cmc(c, cmc) == pytest.approx(net)


def test_harrow_counts_net_lands():
    c = card(name="Harrow", lands_to_battlefield=2, lands_sacrificed=1, enters_tapped=False)
    m = compute(c, 3, W)
    assert c.net_lands_to_battlefield == 1
    assert m.net_cmc == 1          # 3 - 2 untapped lands
    assert m.per_battlefield == 1  # 1 mana per net land
    text = "\n".join(explain(c, 3, W))
    assert "CMC 3 - 2 (untapped lands) = 1" in text
    assert "(2 enter - 1 sacrificed) to battlefield (untapped)" in text


@pytest.mark.parametrize("bf, sac, shown", [
    (0, 0, None),   # nothing enters: blank
    (2, 2, 0),      # enters then sacrificed (Will Riker): 0, not blank
    (2, 1, 1),      # Harrow
])
def test_net_to_bf_shown(bf, sac, shown):
    c = card(lands_to_battlefield=bf, lands_sacrificed=sac, enters_tapped=False if bf else None)
    assert c.net_lands_to_battlefield_shown == shown


def test_explain_shows_lands_that_are_all_sacrificed():
    c = card(lands_to_battlefield=2, lands_sacrificed=2, enters_tapped=False, mana_refund=0)
    text = "\n".join(explain(c, 3, W))
    assert "(2 enter - 2 sacrificed) to battlefield (untapped) x 1.5 = 0" in text
    assert "No score: no lands are kept" in text


def test_temporary_lands_use_temporary_weight():
    # Will Riker: CMC 4, 2 untapped lands sacrificed at end step, no mana back.
    c = card(name="Will Riker", lands_to_battlefield=2, lands_temporary=2,
             enters_tapped=False, mana_refund=0)
    m = compute(c, 4, W)
    assert c.net_lands_to_battlefield_shown == 0
    assert m.weighted_lands == pytest.approx(0.2)
    assert m.weighted == pytest.approx(20)
    assert m.per_battlefield is None and m.per_fetched is None  # no lands kept
    text = "\n".join(explain(c, 4, W))
    assert "(2 enter - 2 temporary) to battlefield (untapped)" in text
    assert "2 temporary (one turn of mana) x 0.1" in text
    assert compute(c, 4, Weights(temporary=0.5)).weighted == pytest.approx(4)


def test_tapped_temporary_lands_are_worth_nothing():
    c = card(lands_to_battlefield=1, lands_temporary=1, enters_tapped=True)
    assert compute(c, 2, W).weighted is None


def test_csv_rejects_more_lost_than_entered(tmp_path):
    from ramp.model import save_cards
    p = tmp_path / "cards.csv"
    save_cards(p, [card(lands_to_battlefield=1, lands_sacrificed=1, lands_temporary=1,
                        enters_tapped=False)])
    with pytest.raises(ValueError, match="more lands than enter"):
        load_cards(p)


def test_tapped_lands_refund_nothing():
    c = card(lands_to_battlefield=2, enters_tapped=True)
    assert net_cmc(c, 4) == 4


def test_cost_override_replaces_cmc():
    c = card(cost_override=1, lands_to_battlefield=1, enters_tapped=True)
    assert net_cmc(c, 3) == 1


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
    from ramp.model import save_cards
    p = tmp_path / "cards.csv"
    save_cards(p, [card(name="Bad", lands_to_battlefield=1)])  # enters_tapped left blank
    with pytest.raises(ValueError, match="enters_tapped"):
        load_cards(p)


# Free cards: a Fetch Cost of 0 must not score 0 however many lands arrive.
@pytest.mark.parametrize("c, cmc, expected", [
    (card(lands_to_hand=1), 0, 0.25),
    (card(lands_to_hand=2), 0, 0.125),            # more lands rank better
    (card(lands_to_hand=1, mana_refund=1), 0, 0.125),  # Fetch Cost -1
    (card(lands_to_hand=1, cost_override=0.1), 3, 0.25),  # never beats free
    (card(lands_to_hand=1, cost_override=0.5), 3, 0.5),   # unaffected
])
def test_free_cards(c, cmc, expected):
    assert compute(c, cmc, W).weighted == pytest.approx(expected)


def test_free_cost_leaves_fetch_cost_and_ratios_alone():
    m = compute(card(lands_to_hand=2), 0, W)
    assert m.net_cmc == 0 and m.per_hand == 0 and m.per_fetched == 0


def test_explain_shows_free_cost():
    lines = explain(card(lands_to_hand=1), 0, W)
    assert "Cost used for the score (free cards) = 0.25 / (1 - Fetch Cost) = 0.25" in lines
    assert lines[-1] == "Weighted score = 0.25 / 1 = 0.250"
    assert not any("free cards" in x for x in explain(card(lands_to_hand=1), 2, W))
