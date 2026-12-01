from dataclasses import replace
from pathlib import Path

import pytest

from ramp.model import DRAFT, REVIEWED, Card, load_cards, save_cards, update_card

ROOT = Path(__file__).resolve().parent.parent


def test_real_csv_round_trips(tmp_path):
    cards = load_cards(ROOT / "data" / "cards.csv")
    p = tmp_path / "cards.csv"
    save_cards(p, cards)
    assert load_cards(p) == cards


def test_update_card_replaces_only_that_row(tmp_path):
    p = tmp_path / "cards.csv"
    a = Card("Alpha", lands_to_hand=1, status=DRAFT)
    b = Card("Beta", variant="Kicked", lands_to_battlefield=2, enters_tapped=True)
    save_cards(p, [a, b])
    update_card(p, a.row_id, replace(a, lands_to_hand=2, status=REVIEWED, notes="checked"))
    got = load_cards(p)
    assert got[0].lands_to_hand == 2 and got[0].status == REVIEWED and got[0].notes == "checked"
    assert got[1] == b
    assert not (tmp_path / "cards.csv.tmp").exists()


def test_update_unknown_row_raises(tmp_path):
    p = tmp_path / "cards.csv"
    save_cards(p, [Card("Alpha")])
    with pytest.raises(KeyError):
        update_card(p, "Nope|", Card("Nope"))
