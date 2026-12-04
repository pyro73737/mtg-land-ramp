import pytest

from ramp.calc import Weights, compute
from ramp.draft import draft_card, land_filter, mana_value
from ramp.model import DRAFT, REVIEWED
from ramp.scryfall import CardInfo


def info(name, text, type_line="Sorcery", cmc=3):
    return CardInfo(name=name, cmc=cmc, mana_cost="", color_identity=["G"], type_line=type_line,
                    oracle_text=text, scryfall_uri="", image_small="", image_normal="",
                    set="tst", collector_number="1")


def test_mana_value():
    assert mana_value("{2}{G}") == 3
    assert mana_value("{T}, Sacrifice this") == 0
    assert mana_value("{X}{G}{G}") == 2


@pytest.mark.parametrize("phrase, expected", [
    ("a basic land card", "Basic"),
    ("a land card", "Any"),
    ("up to two Forest cards", "Forest"),
    ("a basic Plains card", "Basic Plains"),
    ("a basic land card or a Gate card", "Basic, Gate"),
    ("a snow land card", "Snow"),
])
def test_land_filter(phrase, expected):
    assert land_filter(phrase) == expected


def test_cultivate():
    c = draft_card(info("Cultivate", "Search your library for up to two basic land cards, reveal "
                        "those cards, put one onto the battlefield tapped and the other into "
                        "your hand, then shuffle."))
    assert (c.lands_to_battlefield, c.enters_tapped, c.lands_to_hand) == (1, True, 1)
    assert c.status == DRAFT and c.scored and not c.repeatable


def test_harrow_sacrifices_a_land():
    c = draft_card(info("Harrow", "As an additional cost to cast this spell, sacrifice a land.\n"
                        "Search your library for up to two basic land cards, put them onto the "
                        "battlefield, then shuffle.", "Instant"))
    assert (c.lands_to_battlefield, c.lands_sacrificed, c.enters_tapped) == (2, 1, False)


def test_activated_ability_with_self_sacrifice():
    c = draft_card(info("Wayfarer's Bauble", "{2}, {T}, Sacrifice this artifact: Search your "
                        "library for a basic land card, put it onto the battlefield tapped, then "
                        "shuffle.", "Artifact", cmc=1))
    assert c.extra_cost == 2 and not c.repeatable


def test_self_sacrificing_land_pays_no_land_drop():
    c = draft_card(info("Myriad Landscape", "{2}, {T}, Sacrifice this land: Search your library "
                        "for up to two basic land cards that share a land type, put them onto the "
                        "battlefield tapped, then shuffle.", "Land", cmc=0))
    assert (c.lands_to_battlefield, c.lands_sacrificed, c.extra_cost) == (2, 1, 2)
    assert c.scored and "land drop" not in c.extra_cost_note


def test_self_sacrificing_land_gets_mana_back_only_for_the_extra_land():
    c = draft_card(info("Open Vista", "{2}, {T}, Sacrifice this land: Search your library for up "
                        "to two basic land cards, put them onto the battlefield, then shuffle.",
                        "Land", cmc=0))
    assert c.enters_tapped is False and c.refund == 1


def test_land_returned_to_hand_pays_a_second_land_drop():
    c = draft_card(info("Thawing Glaciers", "{1}, {T}: Search your library for a basic land card, "
                        "put that card onto the battlefield tapped, then shuffle. Return Thawing "
                        "Glaciers to its owner's hand at the beginning of the next cleanup step.",
                        "Land", cmc=0))
    assert c.extra_cost == 2 and "1 land drop to replay it" in c.extra_cost_note


@pytest.mark.parametrize("name, text, extra, tapped", [
    ("Evolving Wilds", "{T}, Sacrifice this land: Search your library for a basic land card, "
     "put it onto the battlefield tapped, then shuffle.", 0, True),
    ("Polluted Delta", "{T}, Pay 1 life, Sacrifice this land: Search your library for an Island "
     "or Swamp card, put it onto the battlefield, then shuffle.", 0, False),
    ("Urza's Cave", "{T}: Add {C}.\n{3}, {T}, Sacrifice this land: Search your library for a "
     "land card, put it onto the battlefield tapped, then shuffle.", 3, True),
    ("Overlook", "When this land enters, sacrifice it. When you do, search your library for a "
     "basic Swamp, Mountain, or Forest card, put it onto the battlefield tapped, then "
     "shuffle.", 0, True),
    ("Flagstones of Trokair", "{T}: Add {W}.\nWhen Flagstones of Trokair is put into a "
     "graveyard from the battlefield, you may search your library for a Plains card, put it "
     "onto the battlefield tapped, then shuffle.", 0, True),
])
def test_plain_fetch_land_skips_review(name, text, extra, tapped):
    c = draft_card(info(name, text, "Land", cmc=0))
    assert c.status == REVIEWED and c.scored
    assert (c.lands_to_battlefield, c.lands_sacrificed, c.enters_tapped) == (1, 1, tapped)
    assert c.extra_cost == extra and c.refund == 0
    assert compute(c, 0, Weights()).weighted is None


def test_fetch_land_that_gives_someone_else_a_land_stays_a_draft():
    c = draft_card(info("Ghost Quarter", "{T}, Sacrifice this land: Destroy target land. Its "
                        "controller may search their library for a basic land card, put it onto "
                        "the battlefield, then shuffle.", "Land", cmc=0))
    assert c.status == DRAFT and not c.scored


def test_extra_land_drop_skips_review():
    c = draft_card(info("Exploration", "You may play an additional land on each of your turns.",
                        "Enchantment", cmc=1))
    assert c.status == REVIEWED and c.scored and c.lands_fetched == 0


@pytest.mark.parametrize("also", [
    "Whenever Captain Janeway or another creature you control enters, that creature explores.",
    "Whenever you cast an instant or sorcery spell, reveal the top card of your library. If it's "
    "a land card, put it onto the battlefield.",
    "When this creature enters, search your library for a Forest card, reveal it, then shuffle.",
    "At the beginning of your upkeep, return target land card from your graveyard to your hand.",
    "When this creature enters, you take the initiative.",
])
def test_extra_land_drop_that_may_gain_a_land_stays_a_draft(also):
    c = draft_card(info("Digger", "You may play an additional land on each of your turns.\n"
                        + also, "Creature"))
    assert c.status == DRAFT and not c.scored


def test_listed_lands_each_count():
    c = draft_card(info("Shard Convergence", "Search your library for a Plains card, an Island "
                        "card, a Swamp card, and a Mountain card. Reveal those cards, put them "
                        "into your hand, then shuffle."))
    assert c.lands_to_hand == 4


def test_pay_inside_trigger():
    c = draft_card(info("Canoptek Wraith", "When this creature deals combat damage to a player, "
                        "you may pay {3} and sacrifice it. If you do, choose a land you control. "
                        "Then search your library for up to two basic land cards, put them onto "
                        "the battlefield tapped, then shuffle.", "Artifact Creature"))
    assert c.extra_cost == 3 and c.lands_to_battlefield == 2


def test_x_count_is_unscored():
    c = draft_card(info("Traverse", "Search your library for up to X basic land cards, where X is "
                        "the greatest power among creatures you control. Put those cards onto "
                        "the battlefield tapped, then shuffle."))
    assert not c.scored


@pytest.mark.parametrize("text, bf, tapped, hand", [
    ("Reveal cards from the top of your library until you reveal a land card. Put that card "
     "onto the battlefield tapped and the rest on the bottom of your library.", 1, True, 0),
    # A third of 5 cards are lands; it takes one, so 1
    ("When this creature enters, look at the top five cards of your library. You may put a land "
     "card from among them onto the battlefield tapped.", 1, True, 0),
    # A single top card is a land 40% of the time
    ("Whenever this creature attacks, reveal the top card of your library. If it's a land card, "
     "put it onto the battlefield.", 0.4, False, 0),
    # Scry first (Thrasios) roughly doubles it
    ("{4}: Scry 1, then reveal the top card of your library. If it's a land card, put it onto "
     "the battlefield tapped. Otherwise, draw a card.", 0.67, True, 0),
    # Isolated Watchtower wording
    ("{2}, {T}: Scry 1, then you may reveal the top card of your library. If a basic land card "
     "is revealed this way, put it onto the battlefield tapped.", 0.67, True, 0),
])
def test_top_of_library(text, bf, tapped, hand):
    c = draft_card(info("Digger", text, "Creature"))
    assert (c.lands_to_battlefield, c.enters_tapped, c.lands_to_hand) == (bf, tapped, hand)
    assert c.scored and c.land_filter == "Random"


@pytest.mark.parametrize("phrase, expected", [
    ("a basic land card or Town card, put it onto", "Basic, Town"),
    ("up to two basic land cards and/or Town cards with different names", "Basic, Town"),
    ("a basic land card or Cave card", "Basic, Cave"),
    ("a Cave card, put it onto the battlefield", "Cave"),
    ("a Mountain or Cave card", "Mountain, Cave"),
    ("an artifact land card, reveal it", "Artifact"),
    ("a land card", "Any"),
    ("a Locus card", "Locus"),
    ("an Urza's card", "Urza's"),
    ("a basic, Sphere, or Locus land card", "Basic, Locus, Sphere"),
    ("a basic land card or Planet card", "Basic, Planet"),
])
def test_land_filter_land_types(phrase, expected):
    assert land_filter(phrase) == expected


def test_artifact_landcycling():
    c = draft_card(info("Sojourner's Companion", "Affinity for artifacts\nArtifact landcycling {2}",
                        "Artifact Creature", cmc=7))
    assert (c.land_filter, c.cost_override, c.lands_to_hand) == ("Artifact", 2, 1)


def test_dies_trigger_gives_no_mana_back():
    c = draft_card(info("Veteran Explorer", "When this creature dies, each player may search "
                        "their library for up to two basic land cards, put them onto the "
                        "battlefield, then shuffle.", "Creature", cmc=1))
    assert c.mana_refund == 0 and c.lands_to_battlefield == 2


def test_enters_trigger_keeps_default_refund():
    c = draft_card(info("Wood Elves", "When this creature enters, search your library for a "
                        "Forest card, put that card onto the battlefield, then shuffle.",
                        "Creature"))
    assert c.mana_refund is None and c.refund == 1


def test_spree_cost_counts():
    c = draft_card(info("Dance", "Spree\n+ {1} — Search your library for a basic land card or a "
                        "Desert card, put it onto the battlefield, then shuffle.", cmc=2))
    assert c.extra_cost == 1


def test_lands_sacrificed_at_end_step_net_zero():
    c = draft_card(info("Will Riker", "At the beginning of combat on your turn, reveal cards from "
                        "the top of your library until you reveal two land cards. Put those land "
                        "cards onto the battlefield and the rest on the bottom of your library in "
                        "a random order. Sacrifice those lands at the beginning of your next end "
                        "step.", "Legendary Creature"))
    assert c.lands_to_battlefield == 2 and c.lands_temporary == 2 and c.lands_sacrificed == 0
    assert c.net_lands_to_battlefield == 0 and c.scored
    assert c.mana_refund == 0  # combat trigger, not as you pay


def test_battlefield_for_hand_swap_is_unscored():
    c = draft_card(info("Sprouting Goblin", "Kicker—Sacrifice a land.\nWhen this creature "
                        "enters, if it was kicked, search your library for a land card with a "
                        "basic land type, reveal it, put it into your hand, then shuffle.",
                        "Creature"))
    assert not c.scored and c.lands_sacrificed == 0 and "Trades a land" in c.assumption


def test_land_type_cycling_uses_cycling_cost():
    c = draft_card(info("Pale Recluse", "Reach\nForestcycling {2}, plainscycling {2} ({2}, "
                        "Discard this card: Search your library for a Forest or Plains card, "
                        "reveal it, put it into your hand, then shuffle.)", "Creature", cmc=6))
    assert (c.variant, c.cost_override, c.lands_to_hand, c.extra_cost) == ("Landcycled", 2, 1, 0)
    assert c.land_filter == "Forest, Plains" and c.lands_to_battlefield == 0
    from ramp.calc import Weights, compute
    assert compute(c, 6, Weights()).net_cmc == 2


def test_cycle_trigger_uses_cycling_cost():
    c = draft_card(info("Krosan Tusker", "Cycling {2}{G} ({2}{G}, Discard this card: Draw a "
                        "card.)\nWhen you cycle this card, you may search your library for a "
                        "basic land card, reveal it, put it into your hand, then shuffle.",
                        "Creature", cmc=7))
    assert (c.variant, c.cost_override, c.lands_to_hand, c.land_filter) == ("Cycled", 3, 1,
                                                                            "Basic")


@pytest.mark.parametrize("name, text, cmc, override", [
    ("Greater Tanuki", "Trample\nChannel — {2}{G}, Discard this card: Search your library for a "
     "basic land card, put it onto the battlefield tapped, then shuffle.", 6, 3),
    ("Herd Migration", "Domain — Create a token.\n{1}{G}, Discard this card: Search your library "
     "for a basic land card, reveal it, put it into your hand, then shuffle.", 7, 2),
])
def test_ability_from_hand_replaces_cmc(name, text, cmc, override):
    c = draft_card(info(name, text, "Creature", cmc=cmc))
    assert c.cost_override == override and c.extra_cost == 0
    from ramp.calc import Weights, compute
    assert compute(c, cmc, Weights()).net_cmc <= override


def test_reminder_text_cost_not_counted_twice():
    c = draft_card(info("Tolaria West", "This land enters tapped.\n{T}: Add {U}.\nTransmute "
                        "{1}{U}{U} ({1}{U}{U}, Discard this card: Search your library for a card "
                        "with the same mana value as the discarded card, reveal it, put it into "
                        "your hand, then shuffle. Transmute only as a sorcery.)", "Land", cmc=0))
    assert c.cost_override == 3 and c.extra_cost == 0


def test_mutate_trigger_uses_mutate_cost():
    c = draft_card(info("Migratory Greathorn", "Mutate {2}{G}\nWhenever this creature mutates, "
                        "search your library for a basic land card, put it onto the battlefield "
                        "tapped, then shuffle.", "Creature", cmc=4))
    assert c.cost_override == 3 and c.lands_to_battlefield == 1


def test_repeatable_mode_counts_each_time():
    c = draft_card(info("Cosmium Confluence", "Choose three. You may choose the same mode more "
                        "than once.\n• Search your library for a Cave card, put it onto the "
                        "battlefield tapped, then shuffle.\n• Destroy target enchantment.", cmc=5))
    assert c.lands_to_battlefield == 3 and c.land_filter == "Cave"


def test_landcycling():
    c = draft_card(info("Krosan Tusker", "Cycling {2}{G}\nBasic landcycling {1}{G}",
                        "Creature", cmc=7), category="Landcycling (to hand)")
    assert (c.variant, c.cost_override, c.lands_to_hand) == ("Landcycled", 2, 1)
