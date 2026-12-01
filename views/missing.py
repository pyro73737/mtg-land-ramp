"""Missing cards page: Scryfall results that aren't in cards.csv yet."""
from __future__ import annotations

from collections import Counter
from pathlib import Path

import streamlit as st

from ramp import candidates as cand
from ramp.excluded import list_excluded, load_excluded, remove_excluded
from ramp.filters import AT_MOST, COLOR_MODES, cost_order, identity_matches
from ramp.model import load_cards
from ramp.scryfall import COLOR_ORDER, Cache
from ramp.ui.table import card_table, text_widths

ROOT = Path(__file__).resolve().parent.parent
CANDIDATES = ROOT / "data" / "candidates.csv"
EXCLUDED = ROOT / "data" / "excluded.csv"

COLUMNS = [
    ("name", "Name", "name", "Card name. ↗ opens it on Scryfall"),
    ("cost", "Cost", "mana", "Mana cost"),
    ("identity", "Colors", "identity", "Color identity"),
    ("type", "Type", "text", "Type line"),
    ("category", "Category", "text", "Best guess at the land effect, from the rules text. "
                                     "Check the card before adding it"),
    ("cmc", "CMC", "count", "Mana value"),
    ("edhrec", "EDHREC", "count", "EDHREC popularity rank (1 = most played)"),
    ("price", "Price", "price", "Cheapest USD price on Scryfall"),
    ("matched", "Found by", "text", "Which Scryfall search found it"),
]
SORT_KEYS = {"cost": "cost_order", "identity": "identity_order"}


def run_search() -> None:
    cards = load_cards(ROOT / "data" / "cards.csv")
    cache = Cache(ROOT / "data" / "scryfall_cache.json")
    infos = [i for c in cards if (i := cache.get(c))]  # only cards in cards.csv count as known
    with st.spinner("Searching Scryfall (about 15 requests)..."):
        cand.save(cand.find_missing(cards, infos, excluded=load_excluded(EXCLUDED)), CANDIDATES)


all_found = cand.load(CANDIDATES)
known = cand.known_names(load_cards(ROOT / "data" / "cards.csv"), [])
hidden = load_excluded(EXCLUDED)
# Drop cards added since the last search, and cards you deleted and hid.
found = [c for c in all_found if c.name.lower() not in known and c.name.lower() not in hidden]

sb = st.sidebar
sb.header("Search")
query = sb.text_input("Name or rules text", key="m_query")
sb.subheader("Colors")
picked = sb.pills("Color identity", list(COLOR_ORDER) + ["C"], selection_mode="multi",
                  label_visibility="collapsed", key="m_colors")
color_mode = sb.radio("Color comparison", COLOR_MODES, label_visibility="collapsed",
                      key="m_color_mode")
sb.subheader("Category")
counts = Counter(c.category for c in found)
categories = sb.multiselect(
    "Show categories", cand.CATEGORIES, format_func=lambda c: f"{c} ({counts.get(c, 0)})",
    default=[c for c in cand.CATEGORIES if c not in cand.HIDDEN_BY_DEFAULT], key="m_categories",
    help="Fetch lands, landcycling, removal and Other are hidden by default: they usually "
         "aren't land ramp, but some are worth a look.")
with sb.expander("Scryfall search"):
    st.caption("Searches Scryfall's land-ramp and land-tutor tags plus a rules-text search, "
               "Commander-legal only, one result per card.")
    st.code("\n".join(cand.QUERIES.values()), language=None, wrap_lines=True)
    if st.button("Search Scryfall again", icon=":material/travel_explore:"):
        run_search()
        st.rerun()
with sb.expander(f"Hidden cards ({len(hidden)})"):
    st.caption("Cards you deleted and chose not to see again. Scryfall searches and "
               "add_candidates.py skip them. Restore one to have it suggested again.")
    for h in list_excluded(EXCLUDED):
        a, b = st.columns([3, 1])
        a.markdown(f"**{h['name']}**" + (f"  \n{h['reason']}" if h.get("reason") else ""))
        if b.button("Restore", key=f"restore_{h['name']}"):
            remove_excluded(EXCLUDED, h["name"])
            st.rerun()

st.title("Missing cards")
if not found:
    if all_found:
        st.success(f"Every card from the last search is in your list or hidden. New "
                   "ones show up in the Card explorer with a **draft** badge. Search again "
                   "after new sets release.", icon=":material/check_circle:")
    else:
        st.info("No search results yet. Use **Search Scryfall again** in the sidebar, or run "
                "`.venv\\Scripts\\python tools\\find_missing.py`.")
    st.caption("To draft rows for new results: `.venv\\Scripts\\python tools\\add_candidates.py`")
    st.stop()

rows = []
for c in found:
    text = f"{c.name} {c.type_line} {c.oracle_text}".lower()
    if query and query.lower() not in text:
        continue
    if picked and not identity_matches(c.identity, set(picked), color_mode or AT_MOST):
        continue
    if c.category not in categories:
        continue
    rows.append({
        "id": c.name, "scored": True, "uri": c.scryfall_uri, "image": c.image,
        "name": c.name, "cost": c.mana_cost, "identity": c.identity,
        "identity_order": f"{0 if c.identity == 'C' else len(c.identity)}:"
                          + "".join(str("WUBRGC".index(x)) for x in c.identity if x in "WUBRGC"),
        "cost_order": cost_order(c.mana_cost, c.cmc),
        "type": c.type_line, "category": c.category, "cmc": c.cmc, "edhrec": c.edhrec_rank,
        "price": float(c.price_usd) if c.price_usd else None, "matched": c.matched,
    })

st.markdown(f"**{len(rows)}** of {len(found)} Commander-legal cards on Scryfall that aren't "
            "in your list yet. Sorted by EDHREC rank, so the most-played come first.")
st.caption("Categories are guesses from the rules text. Click a card to read it. To add one, "
           "give it a row in data/cards.csv.")

col_defs = [{"key": k, "label": lbl, "kind": kind, "help": hlp, "sort_key": SORT_KEYS.get(k)}
            for k, lbl, kind, hlp in COLUMNS]
widths = text_widths([{"name": c.name, "type": c.type_line, "category": c.category,
                       "matched": c.matched} for c in found], col_defs)
for col in col_defs:
    col["width_ch"] = widths.get(col["key"])

result = card_table(
    key="missing",
    data={
        "table_id": "missing",
        "rows": rows,
        "columns": col_defs,
        "sortable": col_defs,
        "default_sort": "edhrec",
        "reset": 0,
    },
    on_clicked_change=lambda: None,
)

by_name = {c.name: c for c in found}


@st.dialog("Card", width="large")
def show(name: str) -> None:
    c = by_name[name]
    left, right = st.columns([2, 3])
    if c.image:
        left.image(c.image, width="stretch")
    with right:
        st.subheader(c.name)
        st.markdown(f"`{c.mana_cost}` · {c.type_line}")
        st.text(c.oracle_text)
        st.markdown(f"**Category guess:** {c.category}")
        st.caption(f"Found by: {c.matched}")
        st.link_button("Open on Scryfall", c.scryfall_uri)


if result.clicked and result.clicked in by_name:
    show(result.clicked)
