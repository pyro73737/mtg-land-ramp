from ramp.ui.table import text_widths

COLS = [{"key": "name", "kind": "name"}, {"key": "land", "kind": "text"},
        {"key": "cmc", "kind": "count"}]


def test_width_is_median_length_plus_one():
    rows = [{"name": "Harrow", "land": "Basic"},
            {"name": "Cultivate", "land": "Basic"},
            {"name": "Growth Spasm", "land": "Plains, Island, Swamp, Mountain, Forest"}]
    w = text_widths(rows, COLS)
    assert w["name"] == 10          # median 9 + 1
    assert w["land"] == 6           # median 5 + 1, the long list gets cut off
    assert "cmc" not in w           # numbers aren't sized


def test_minimum_width_and_blank_values_ignored():
    rows = [{"name": "Ox", "land": ""}, {"name": "Elk", "land": ""}]
    w = text_widths(rows, COLS)
    assert w["name"] == 6 and "land" not in w
