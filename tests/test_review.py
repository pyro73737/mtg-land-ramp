"""Review queue, plus headless runs of the pages against a throwaway copy of the data."""
import shutil
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from ramp.calc import Weights
from ramp.model import DRAFT, REVIEWED, Card, load_cards, save_cards
from ramp.review import BEST_SCORE, BY_NAME, FLAGGED, RATINGS, position, queue
from ramp.scryfall import Cache, CardInfo

ROOT = Path(__file__).resolve().parent.parent


def info(name, rank, cmc=2.0, text=""):
    return CardInfo(name=name, cmc=cmc, mana_cost="{1}{G}", color_identity=["G"],
                    type_line="Sorcery", oracle_text=text, scryfall_uri="https://scryfall.com",
                    image_small="", image_normal="", set="tst", collector_number="1",
                    edhrec_rank=rank)


def row(name, **kw):
    kw.setdefault("status", DRAFT)
    kw.setdefault("lands_to_hand", 1.0)
    return Card(name=name, **kw)


CARDS = [row("Alpha"), row("Bravo", category="Ramp", lands_to_hand=2.0),
         row("Charlie"), row("Done", status=REVIEWED),
         row("Flagged", status=REVIEWED, notes="Needs review: odd")]
INFO = {c.scryfall_key: info(c.name, rank)
        for c, rank in zip(CARDS, [300, 200, None, 1, 50])}


def names(**kw):
    return [c.name for c in queue(CARDS, INFO, Weights(), **kw)]


def test_drafts_most_played_first_unranked_last():
    assert names() == ["Bravo", "Alpha", "Charlie"]


def test_other_orders_and_filters():
    assert names(order=BY_NAME) == ["Alpha", "Bravo", "Charlie"]
    assert names(order=BEST_SCORE)[0] == "Bravo"  # two lands for the same cost
    assert names(categories=["Ramp"]) == ["Bravo"]
    assert names(query="charl") == ["Charlie"]


def test_flagged_includes_reviewed_rows():
    assert names(scope=FLAGGED) == ["Flagged"]


@pytest.mark.parametrize("current, last, expected", [
    ("b", 0, 1),     # still queued: follow it
    ("gone", 1, 1),  # reviewed or deleted: stay at the same spot
    ("gone", 9, 2),  # it was the last one
    (None, 0, 0),
])
def test_position(current, last, expected):
    assert position(["a", "b", "c"], current, last) == expected


@pytest.fixture
def app_copy(tmp_path):
    """The app with a three-card list of its own, so tests never touch real data."""
    shutil.copy(ROOT / "app.py", tmp_path)
    shutil.copy(ROOT / "config.toml", tmp_path)
    for folder in ("views", "docs"):
        shutil.copytree(ROOT / folder, tmp_path / folder)
    data = tmp_path / "data"
    data.mkdir()
    cards = [row("Alpha", set_code="tst", collector_number="1", enters_tapped=None),
             row("Bravo", set_code="tst", collector_number="2")]
    save_cards(data / "cards.csv", cards)
    cache = Cache(data / "scryfall_cache.json")
    for c, rank in zip(cards, [10, 20]):
        cache.cards[c.scryfall_key] = info(c.name, rank)
    cache.save()
    (data / "excluded.csv").write_text("name,reason\n", encoding="utf-8")
    return tmp_path


def run(app_copy, page=None, **params):
    at = AppTest.from_file(str(app_copy / "app.py"), default_timeout=60)
    for k, v in params.items():
        at.query_params[k] = v
    if page:
        at.switch_page(page)
    at.run()
    assert not at.exception
    return at


def test_filters_load_from_the_url(app_copy):
    at = run(app_copy, q="bravo", status="Drafts")
    assert at.text_input(key="q").value == "bravo"
    assert at.radio(key="status").value == "Drafts"
    assert any("**1** of 2 cards" in m.value for m in at.markdown)


def test_clear_filters_empties_the_url(app_copy):
    at = run(app_copy, q="bravo", sort="price", dir="desc")
    next(b for b in at.button if b.label == "Clear filters").click().run()
    assert at.text_input(key="q").value == ""
    assert dict(at.query_params) == {}


def test_sort_survives_losing_the_url(app_copy):
    at = run(app_copy, sort="price", view="images")
    at.query_params.clear()  # what switching pages does
    at.run()
    assert at.query_params["sort"] == "price" and at.query_params["view"] == "images"
    next(b for b in at.button if b.label == "Clear filters").click().run()
    assert dict(at.query_params) == {"view": "images"}


def test_mark_reviewed_saves_and_shows_the_next_draft(app_copy):
    at = run(app_copy, page="views/review.py")
    assert at.session_state.review_current == "Alpha|"
    next(b for b in at.button if b.label == "Mark reviewed & next").click().run()
    assert not at.exception
    assert at.session_state.review_current == "Bravo|"
    saved = {c.name: c.status for c in load_cards(app_copy / "data" / "cards.csv")}
    assert saved == {"Alpha": REVIEWED, "Bravo": DRAFT}


def test_skip_leaves_the_card_a_draft(app_copy):
    at = run(app_copy, page="views/review.py")
    next(b for b in at.button if b.label == "Skip").click().run()
    assert at.session_state.review_current == "Bravo|"
    assert all(c.is_draft for c in load_cards(app_copy / "data" / "cards.csv"))


def test_confirm_rating_saves_the_suggestion_and_leaves_status(app_copy):
    cache = Cache(app_copy / "data" / "scryfall_cache.json")
    cache.cards["tst/2"] = info("Bravo", 20, text="At the beginning of your upkeep, search "
                                "your library for a basic land card, put it into your hand.")
    cache.save()
    at = run(app_copy, page="views/review.py", show=RATINGS)
    assert at.session_state.review_current == "Bravo|"
    next(b for b in at.button if b.label == "Confirm rating & next").click().run()
    assert not at.exception
    saved = {c.name: (c.practicality, c.status) for c in load_cards(app_copy / "data" / "cards.csv")}
    assert saved == {"Alpha": (None, DRAFT), "Bravo": (2, DRAFT)}
    assert any("Nothing to review" in m.value for m in at.success)
