import pytest

from ramp.filters import (AT_MOST, EXACTLY, INCLUDING, cost_order, identity_matches,
                          land_token_groups, land_tokens, main_types)


@pytest.mark.parametrize("identity, selected, mode, expected", [
    ("G", set(), AT_MOST, True),            # nothing selected: everything
    ("G", {"G", "W"}, AT_MOST, True),
    ("WG", {"G"}, AT_MOST, False),
    ("C", {"G"}, AT_MOST, True),            # colorless fits any commander
    ("C", {"C"}, AT_MOST, True),            # colorless commander...
    ("G", {"C"}, AT_MOST, False),           # ...allows only colorless cards
    ("C", {"C", "G"}, AT_MOST, True),
    ("G", {"C", "G"}, AT_MOST, True),
    ("G", {"G"}, EXACTLY, True),
    ("WG", {"G"}, EXACTLY, False),
    ("C", {"G"}, EXACTLY, False),
    ("C", {"C"}, EXACTLY, True),
    ("WG", {"G"}, INCLUDING, True),
    ("W", {"G"}, INCLUDING, False),
    ("C", {"C"}, INCLUDING, True),
    ("G", {"C"}, INCLUDING, False),
])
def test_identity_matches(identity, selected, mode, expected):
    assert identity_matches(identity, selected, mode) is expected


def test_cost_order_easiest_first():
    costs = [("{G}{G}{G}", 3), ("{6}{G}", 7), ("{2}{G}", 3), ("{3}", 3), ("", 0),
             ("{1}{G}{G}", 3), ("{G}", 1), ("{1}{W}{G}", 3), ("{1}", 1)]
    ordered = [c for c, _ in sorted(costs, key=lambda x: cost_order(*x))]
    assert ordered == ["", "{1}", "{G}", "{3}", "{2}{G}", "{1}{G}{G}", "{1}{W}{G}",
                       "{G}{G}{G}", "{6}{G}"]


def test_cost_order_hybrid_and_split():
    assert cost_order("{G/W}", 1) == cost_order("{G}", 1) + 1  # hybrid: 1 symbol, 2 colors
    assert cost_order("{6}{G} // {2}{G}", 7) == cost_order("{6}{G}", 7)


@pytest.mark.parametrize("value, tokens", [
    ("Basic", {"Basic"}),
    ("Basic, Gate", {"Basic", "Gate"}),
    ("Basic Plains, Basic Forest", {"Basic Plains", "Basic Forest"}),
    ("Plains, Island, Swamp, Mountain", {"Plains", "Island", "Swamp", "Mountain"}),
    ("basic forest", {"Basic Forest"}),
    ("Gates", {"Gate"}),
    ("Basic land", {"Basic"}),
    ("", set()),
])
def test_land_tokens(value, tokens):
    assert land_tokens(value) == tokens


def test_land_token_groups_add_unknown_types_to_other():
    groups = land_token_groups(["Basic, Gate", "Wastes", "Any"])
    assert groups["General"] == ["Any", "Basic", "Random"]
    assert groups["Other"] == ["Gate", "Desert", "Snow", "Wastes"]


def test_main_types():
    assert main_types("Artifact Creature — Elk") == {"Artifact", "Creature"}
    assert main_types("Legendary Creature — Human Monk") == {"Legendary", "Creature"}
    assert main_types("Creature — Giant // Sorcery — Adventure") == {"Creature", "Sorcery"}
