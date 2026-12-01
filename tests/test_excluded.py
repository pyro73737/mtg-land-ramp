from ramp.candidates import find_missing
from ramp.excluded import add_excluded, list_excluded, load_excluded, remove_excluded
from ramp.model import Card, delete_card, load_cards, save_cards


def test_add_list_remove(tmp_path):
    p = tmp_path / "excluded.csv"
    assert load_excluded(p) == {}
    add_excluded(p, "Old-Growth Dryads", "Gives the opponent the land")
    add_excluded(p, "Old-Growth Dryads", "updated reason")  # no duplicates
    add_excluded(p, "Another Card")
    assert load_excluded(p) == {"old-growth dryads": "updated reason", "another card": ""}
    assert [r["name"] for r in list_excluded(p)] == ["Another Card", "Old-Growth Dryads"]
    remove_excluded(p, "old-growth dryads")
    assert set(load_excluded(p)) == {"another card"}


def test_delete_card_removes_only_that_row(tmp_path):
    p = tmp_path / "cards.csv"
    save_cards(p, [Card("A"), Card("B", variant="X"), Card("B", variant="Y")])
    removed = delete_card(p, "B|X")
    assert removed.variant == "X"
    assert [c.row_id for c in load_cards(p)] == ["A|", "B|Y"]


class FakeSession:
    headers = {}

    def get(self, url, params=None, timeout=None):
        page = {"data": [{"name": n, "cmc": 2, "type_line": "Creature", "color_identity": ["G"],
                          "oracle_text": "search your library for a basic land card, put it "
                                         "onto the battlefield"} for n in
                         ["Old-Growth Dryads", "Keeper"]], "has_more": False}
        return type("R", (), {"status_code": 200, "json": lambda s: page,
                              "raise_for_status": lambda s: None})()


def test_find_missing_skips_excluded():
    found = find_missing([], [], session=FakeSession(), queries={"q": "x"},
                         excluded=["old-growth dryads"])
    assert [c.name for c in found] == ["Keeper"]
