"""Review page: step through draft rows (or suggested ratings) one at a time."""
from __future__ import annotations

from pathlib import Path

import streamlit as st

from ramp.calc import Weights
from ramp.review import DRAFTS, MOST_PLAYED, ORDERS, RATINGS, SCOPES, position, queue
from ramp.ui.data import load_data
from ramp.ui.editor import card_editor, card_image

ROOT = Path(__file__).resolve().parent.parent
CARDS_CSV = ROOT / "data" / "cards.csv"
CACHE_JSON = ROOT / "data" / "scryfall_cache.json"
EXCLUDED_CSV = ROOT / "data" / "excluded.csv"
URL = "query-params"

cards, info = load_data(CARDS_CSV, CACHE_JSON)
weights = Weights.load(ROOT / "config.toml")
ss = st.session_state
if "review_current" not in ss:  # first visit: a bookmarked or refreshed card
    ss.review_current = st.query_params.get("card")


def restart() -> None:
    """The list changed: begin at its first card."""
    ss.review_current = None
    ss.review_index = 0


sb = st.sidebar
sb.header("Review queue")
scope = sb.radio("Show", SCOPES, key="show", bind=URL, on_change=restart,
                 help=f"**{DRAFTS}**: rows not reviewed yet. **Needs review**: rows whose "
                      "notes or assumption say so, reviewed or not. "
                      f"**{RATINGS}**: cards a suggested rating above 1 is moving down, "
                      "until you confirm or change it.")
order = sb.radio("Order", ORDERS, key="order", bind=URL, on_change=restart,
                 help=f"**{MOST_PLAYED}** uses EDHREC rank, so the cards you're most likely "
                      "to care about come first.")
query = sb.text_input("Name, rules text or notes", key="search", bind=URL,
                      on_change=restart)
categories = sb.multiselect("Category", sorted({c.category for c in cards if c.category}),
                            key="category", bind=URL, on_change=restart,
                            placeholder="All categories")

found = queue(cards, info, weights, scope=scope or DRAFTS, order=order or MOST_PLAYED,
              query=query, categories=categories)

st.title("Review")
drafts = sum(c.is_draft for c in cards)
st.progress((len(cards) - drafts) / max(len(cards), 1),
            text=f"{len(cards) - drafts:,} of {len(cards):,} rows reviewed · "
                 f"{drafts:,} drafts left")
if not found:
    st.query_params.pop("card", None)
    st.success("Nothing to review with these settings.", icon=":material/check_circle:")
    st.stop()

ids = [c.row_id for c in found]
index = position(ids, ss.get("review_current"), ss.get("review_index", 0))
card = found[index]
ss.review_current, ss.review_index = card.row_id, index
st.query_params["card"] = card.row_id
i = info.get(card.scryfall_key)


def go(step: int) -> None:
    ss.review_current = ids[(index + step) % len(ids)]


st.markdown(f"Card **{index + 1}** of {len(ids)}"
            + (f" · {card.category}" if card.category else "")
            + ("" if card.is_draft else " · already reviewed"))
actions = st.container(horizontal=True, vertical_alignment="center")
with actions:
    st.button("Previous", icon=":material/arrow_back:", on_click=go, args=(-1,),
              disabled=len(ids) < 2)
    st.button("Skip", icon=":material/arrow_forward:", on_click=go, args=(1,),
              disabled=len(ids) < 2, help="Leave this card as it is and show the next one")

left, right = st.columns([2, 3])
card_image(left, card, i)
if i:
    left.markdown(f"`{i.mana_cost}` · {i.type_line}" if i.mana_cost else i.type_line)
    left.text(i.oracle_text)
    if i.edhrec_rank:
        left.caption(f"EDHREC rank {i.edhrec_rank:,}")
    left.link_button("Open on Scryfall", i.scryfall_uri)
with right:
    card_editor(card, i, cards=cards, weights=weights, cards_csv=CARDS_CSV,
                excluded_csv=EXCLUDED_CSV, actions=actions,
                approve_label="Mark reviewed & next", on_approve=lambda: go(1),
                confirm_rating=scope == RATINGS)
