from ramp.model import Card
from ramp.scryfall import Cache, fetch, parse_card

SINGLE = {
    "name": "Cultivate", "cmc": 3.0, "mana_cost": "{2}{G}", "color_identity": ["G"],
    "type_line": "Sorcery", "oracle_text": "Search your library...",
    "scryfall_uri": "https://scryfall.com/card/m21/177", "set": "m21", "collector_number": "177",
    "image_uris": {"small": "s.jpg", "normal": "n.jpg"},
    "prices": {"usd": "0.50"}, "legalities": {"commander": "legal"}, "edhrec_rank": 5,
}

ADVENTURE = {
    "name": "Beanstalk Giant // Fertile Footsteps", "cmc": 7.0, "color_identity": ["G"],
    "type_line": "Creature — Giant // Sorcery — Adventure", "set": "eld", "collector_number": "149",
    "image_uris": {"small": "s.jpg", "normal": "n.jpg"},
    "card_faces": [
        {"name": "Beanstalk Giant", "mana_cost": "{6}{G}", "oracle_text": "Power and toughness..."},
        {"name": "Fertile Footsteps", "mana_cost": "{2}{G}", "oracle_text": "Search your library..."},
    ],
    "legalities": {"commander": "legal"},
}


def test_parse_single_faced():
    info = parse_card(SINGLE)
    assert info.cmc == 3 and info.identity == "G" and info.price_usd == "0.50"
    assert info.commander_legal


def test_parse_multi_faced_joins_text_and_costs():
    info = parse_card(ADVENTURE)
    assert info.mana_cost == "{6}{G} // {2}{G}"
    assert "Fertile Footsteps: Search your library" in info.oracle_text


def test_double_faced_card_keeps_both_images():
    dfc = {**SINGLE, "name": "Front // Back", "image_uris": None, "card_faces": [
        {"name": "Front", "oracle_text": "a", "mana_cost": "{G}",
         "image_uris": {"normal": "front.jpg", "small": "fs.jpg"}},
        {"name": "Back", "oracle_text": "b", "mana_cost": "",
         "image_uris": {"normal": "back.jpg", "small": "bs.jpg"}}]}
    dfc.pop("oracle_text")
    info = parse_card(dfc)
    assert info.face_images == ["front.jpg", "back.jpg"]
    assert info.face_names == ["Front", "Back"]
    assert info.image_normal == "front.jpg"


def test_adventure_has_no_flip_images():
    assert parse_card(ADVENTURE).face_images == []


def test_identity_order_and_colorless():
    assert parse_card({**SINGLE, "color_identity": ["G", "W"]}).identity == "WG"
    assert parse_card({**SINGLE, "color_identity": []}).identity == "C"


class FakeResponse:
    def __init__(self, payload, status=200):
        self.payload, self.status_code = payload, status

    def json(self):
        return self.payload

    def raise_for_status(self):
        pass


class FakeSession:
    def __init__(self):
        self.headers = {}
        self.posts = []

    def post(self, url, json, timeout):
        self.posts.append(json)
        return FakeResponse({"data": [SINGLE], "not_found": [{"name": "Nope"}]})

    def get(self, url, params, timeout):
        return FakeResponse({}, status=404)


def test_fetch_fills_cache_and_reports_missing(tmp_path):
    cache = Cache(tmp_path / "cache.json")
    cards = [Card("Cultivate", set_code="m21", collector_number="177"), Card("Nope")]
    missing = fetch(cards, cache, session=FakeSession())
    assert missing == ["Nope"]
    assert cache.get(cards[0]).name == "Cultivate"
    # Reloads from disk.
    assert Cache(tmp_path / "cache.json").get(cards[0]).cmc == 3


def test_fetch_skips_cached_cards(tmp_path):
    cache = Cache(tmp_path / "cache.json")
    card = Card("Cultivate", set_code="m21", collector_number="177")
    fetch([card], cache, session=FakeSession())
    session = FakeSession()
    fetch([card], cache, session=session)
    assert session.posts == []
