from ramp.calc import Weights, compute
from ramp.model import Card
from ramp.similar import distance, profile, similar

W = Weights()


def prof(card, cmc):
    return profile(card, compute(card, cmc, W))


RAMPANT = Card("Rampant Growth", lands_to_battlefield=1, enters_tapped=True)
NORTH = Card("Into the North", lands_to_battlefield=1, enters_tapped=True, land_filter="Snow")
MIGRATION = Card("Migration Path", lands_to_battlefield=2, enters_tapped=True)
CONFLUENCE = Card("Verdant Confluence", lands_to_battlefield=3, enters_tapped=True)
CULTIVATE = Card("Cultivate", lands_to_battlefield=1, enters_tapped=True, lands_to_hand=1)
LAND_TAX = Card("Land Tax", lands_to_hand=3, repeatable=True)


def test_same_rate_at_any_size_is_identical():
    r = prof(RAMPANT, 2)
    assert distance(r, prof(NORTH, 2)) == 0
    assert distance(r, prof(MIGRATION, 4)) == 0
    assert distance(r, prof(CONFLUENCE, 6)) == 0


def test_closest_first():
    r = prof(RAMPANT, 2)
    others = [prof(LAND_TAX, 1), prof(CULTIVATE, 3), prof(MIGRATION, 4), prof(NORTH, 2)]
    names = [p.name for p, _ in similar(r, others, k=3)]
    assert names[:2] == ["Into the North", "Migration Path"]
    assert names[2] == "Cultivate"   # tapped land + land to hand: closer than Land Tax


def test_ties_go_to_the_most_played():
    r = prof(RAMPANT, 2)
    c = compute(NORTH, 2, W)
    rare = profile(Card("Obscure Ramp", lands_to_battlefield=1, enters_tapped=True), c, 9000)
    popular = profile(Card("Popular Ramp", lands_to_battlefield=1, enters_tapped=True), c, 5)
    unranked = profile(Card("A Unranked Ramp", lands_to_battlefield=1, enters_tapped=True), c)
    assert [p.name for p, _ in similar(r, [unranked, rare, popular])] == \
        ["Popular Ramp", "Obscure Ramp", "A Unranked Ramp"]


def test_own_variants_excluded_and_net_zero_matches_kind():
    fetch = Card("Evolving Wilds", lands_to_battlefield=1, lands_sacrificed=1, enters_tapped=True,
                 category="Fetch land (replaces itself)")
    other_fetch = Card("Terramorphic Expanse", lands_to_battlefield=1, lands_sacrificed=1,
                       enters_tapped=True, category="Fetch land (replaces itself)")
    a, b = prof(fetch, 0), prof(other_fetch, 0)
    assert a.weighted is None and distance(a, b) == 0.5
    assert similar(a, [a, b, prof(RAMPANT, 2)]) == [(b, 0.5)]
