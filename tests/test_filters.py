import pytest

from ramp.filters import AT_MOST, EXACTLY, INCLUDING, identity_matches, main_types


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


def test_main_types():
    assert main_types("Artifact Creature — Elk") == {"Artifact", "Creature"}
    assert main_types("Legendary Creature — Human Monk") == {"Legendary", "Creature"}
    assert main_types("Creature — Giant // Sorcery — Adventure") == {"Creature", "Sorcery"}
