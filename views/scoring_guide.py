"""Scoring guide page: renders docs/scoring.md plus a live breakdown for any card."""
from pathlib import Path

import streamlit as st

from ramp.calc import Weights, compute, explain
from ramp.model import load_cards
from ramp.scryfall import Cache

ROOT = Path(__file__).resolve().parent.parent

st.markdown((ROOT / "docs" / "scoring.md").read_text(encoding="utf-8"))

st.divider()
st.header("Check any card")
st.caption("Uses the default weights from config.toml.")

cards = load_cards(ROOT / "data" / "cards.csv")
info = Cache(ROOT / "data" / "scryfall_cache.json").cards
weights = Weights.load(ROOT / "config.toml")


def label(c) -> str:
    i = info.get(c.scryfall_key)
    name = i.name if i else c.name
    return f"{name} ({c.variant})" if c.variant else name


ordered = sorted(cards, key=lambda c: label(c).lower())
default = next((n for n, c in enumerate(ordered) if c.name == "Harrow"), 0)
card = st.selectbox("Card", ordered, index=default, format_func=label)
i = info.get(card.scryfall_key)
cmc = i.cmc if i else None
m = compute(card, cmc, weights)

cols = st.columns(4)
cols[0].metric("Fetch Cost", "—" if m.net_cmc is None else f"{m.net_cmc:g}")
net_bf = card.net_lands_to_battlefield_shown
cols[1].metric("Net to BF", "—" if net_bf is None else f"{net_bf:g}")
cols[2].metric("To Hand", f"{card.lands_to_hand:g}")
cols[3].metric("Weighted score", "—" if m.weighted is None else f"{m.weighted:.3f}")
for line in explain(card, cmc, weights):
    st.markdown(f"- {line}")
if card.assumption:
    st.markdown(f"**Assumption:** {card.assumption}")
