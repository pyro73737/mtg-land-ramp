"""Land Ramp & Draw explorer. Run with:  streamlit run app.py"""
from __future__ import annotations

from pathlib import Path

import pandas as pd
import streamlit as st

from ramp.calc import Weights, compute, explain
from ramp.model import load_cards
from ramp.scryfall import COLOR_ORDER, Cache, fetch

ROOT = Path(__file__).resolve().parent
CARDS_CSV = ROOT / "data" / "cards.csv"
CACHE_JSON = ROOT / "data" / "scryfall_cache.json"
CONFIG = ROOT / "config.toml"
CARD_TYPES = ["Artifact", "Creature", "Enchantment", "Instant", "Land", "Planeswalker", "Sorcery"]

st.set_page_config(page_title="Land Ramp & Draw", layout="wide")


@st.cache_data
def load_data(csv_mtime: float, cache_mtime: float):
    """Reloads whenever cards.csv or the Scryfall cache changes on disk."""
    cards = load_cards(CARDS_CSV)
    cache = Cache(CACHE_JSON)
    return cards, cache.cards


def refresh_scryfall(all_cards: bool) -> None:
    cards = load_cards(CARDS_CSV)
    with st.spinner("Fetching card data from Scryfall..."):
        missing = fetch(cards, Cache(CACHE_JSON), refresh=all_cards)
    if missing:
        st.warning("Scryfall couldn't find: " + ", ".join(missing))


def mtime(p: Path) -> float:
    return p.stat().st_mtime if p.exists() else 0.0


# Fetch anything not cached yet before loading.
cards, info = load_data(mtime(CARDS_CSV), mtime(CACHE_JSON))
if any(c.scryfall_key not in info for c in cards):
    refresh_scryfall(all_cards=False)
    cards, info = load_data(mtime(CARDS_CSV), mtime(CACHE_JSON))

# ---------------------------------------------------------------- sidebar
sb = st.sidebar
sb.header("Sort")
SORT_COLUMNS = ["Weighted", "Per Land", "Per BF Land", "Per Hand Land", "Net CMC", "CMC", "Name"]
sort_by = sb.selectbox("Sort by", SORT_COLUMNS,
                       help="Lowest first is most efficient for the score columns.")
descending = sb.toggle("Highest first")
hide_empty = sb.checkbox("Hide cards with no value for this column", value=True,
                         help="E.g. when sorting by Per BF Land, hide cards that only "
                              "put lands into your hand.")

sb.header("Filters")
query = sb.text_input("Search", placeholder="name, rules text, notes...")
colors = sb.pills("Commander colors", list(COLOR_ORDER), selection_mode="multi",
                  help="Show only cards whose color identity fits these colors. "
                       "Leave empty to show everything.")
types = sb.multiselect("Card type", CARD_TYPES)
destination = sb.radio("Lands go to", ["Either", "Battlefield", "Hand"], horizontal=True)
filters = sorted({c.land_filter for c in cards})
land_filters = sb.multiselect("Land fetched", filters)
repeatable_only = sb.checkbox("Repeatable only")
show_unscored = sb.checkbox("Show unscored cards", value=True)

defaults = Weights.load(CONFIG)
with sb.expander("Weights"):
    st.caption("Value of one fetched land. Defaults come from config.toml.")
    weights = Weights(
        hand=st.number_input("To hand", value=defaults.hand, step=0.05),
        battlefield=st.number_input("To battlefield (tapped)", value=defaults.battlefield, step=0.05),
        untapped_bonus=st.number_input("+ Untapped bonus", value=defaults.untapped_bonus, step=0.05),
        any_land_bonus=st.number_input("+ Any-land bonus", value=defaults.any_land_bonus, step=0.05),
    )

with sb.expander("Scryfall data"):
    st.caption(f"{len(info)} cards cached in data/scryfall_cache.json")
    if st.button("Re-fetch all from Scryfall"):
        refresh_scryfall(all_cards=True)
        st.rerun()

# ---------------------------------------------------------------- table
rows = []
for c in cards:
    i = info.get(c.scryfall_key)
    m = compute(c, i.cmc if i else None, weights)
    name = i.name if i else c.name
    rows.append({
        "_card": c,
        "Name": f"{name} ({c.variant})" if c.variant else name,
        "Scryfall": i.scryfall_uri if i else None,
        "Colors": i.identity if i else "?",
        "Type": i.type_line if i else "",
        "CMC": i.cmc if i else None,
        "Net CMC": m.net_cmc,
        "To BF": c.lands_to_battlefield or None,
        "Enters": "" if c.enters_tapped is None else ("Tapped" if c.enters_tapped else "Untapped"),
        "To Hand": c.lands_to_hand or None,
        "Land": c.land_filter,
        "Repeatable": c.repeatable,
        "Weighted": m.weighted,
        "Per Land": m.per_fetched,
        "Per BF Land": m.per_battlefield,
        "Per Hand Land": m.per_hand,
        "Notes": c.notes,
        "_search": " ".join([name, c.variant, i.type_line if i else "", i.oracle_text if i else "",
                             c.notes, c.assumption, c.land_filter]).lower(),
        "_scored": c.scored,
    })
df = pd.DataFrame(rows)

if query:
    df = df[df["_search"].str.contains(query.lower(), regex=False)]
if colors:
    allowed = set(colors)
    df = df[df["Colors"].map(lambda s: s == "C" or set(s) <= allowed)]
if types:
    df = df[df["Type"].map(lambda t: any(x in t for x in types))]
if destination == "Battlefield":
    df = df[df["To BF"].notna()]
elif destination == "Hand":
    df = df[df["To Hand"].notna()]
if land_filters:
    df = df[df["Land"].isin(land_filters)]
if repeatable_only:
    df = df[df["Repeatable"]]
if not show_unscored:
    df = df[df["_scored"]]
if hide_empty:
    df = df[df[sort_by].notna()]
df = df.sort_values(sort_by, ascending=not descending, na_position="last",
                    key=(lambda s: s.str.lower()) if sort_by == "Name" else None)
df = df.reset_index(drop=True)

st.title("Land Ramp & Draw")
st.caption(f"{len(df)} of {len(cards)} cards. Scores are mana spent per land, so "
           "**lower is better**. Use **Sort by** in the sidebar (clicking a header also sorts, "
           "but puts empty cells first). Select a row for details.")

num = lambda label, help: st.column_config.NumberColumn(label, format="%.2f", help=help)
count = lambda label, help: st.column_config.NumberColumn(label, format="%g", help=help)
text = lambda label, help, **kw: st.column_config.TextColumn(label, help=help, **kw)
event = st.dataframe(
    df.drop(columns=["_card", "_search", "_scored"]),
    hide_index=True,
    width="stretch",
    height=min(38 + 35 * len(df), 640),
    on_select="rerun",
    selection_mode="single-row",
    column_config={
        "Name": text("Name", "Card name from Scryfall; a variant in brackets marks "
                             "another way to use the same card"),
        "Scryfall": st.column_config.LinkColumn("Scryfall", display_text="open",
                                                help="Open the card on Scryfall"),
        "Colors": text("Colors", "Color identity (W U B R G); C = colorless"),
        "Type": text("Type", "Type line from Scryfall"),
        "CMC": count("CMC", "Mana value printed on the card"),
        "Net CMC": count("Net CMC", "Mana spent to get the first land: the casting cost "
                                    "(or alternate cost) plus activations, equip or land drops"),
        "To BF": count("To BF", "Lands put onto the battlefield (BF = battlefield)"),
        "Enters": text("Enters", "Whether battlefield lands enter tapped or untapped. "
                                 "Blank if no lands go to the battlefield"),
        "To Hand": count("To Hand", "Lands put into your hand"),
        "Land": text("Land", "Which lands it can fetch. 'Any' (not just basics) earns "
                             "the any-land bonus"),
        "Repeatable": st.column_config.CheckboxColumn(
            "Repeatable", help="Can the effect happen more than once (activated or "
                               "recurring abilities)?"),
        "Weighted": num("Weighted", "Main score: Net CMC / weighted lands. Lands to the "
                                    "battlefield count more than lands to hand, with bonuses "
                                    "for untapped and any-land. Lower is better"),
        "Per Land": num("Per Land", "Net CMC / all lands fetched, unweighted. Lower is better"),
        "Per BF Land": num("Per BF Land", "Net CMC / lands put onto the battlefield "
                                          "(BF = battlefield). Lower is better"),
        "Per Hand Land": num("Per Hand Land", "Net CMC / lands put into your hand. "
                                              "Lower is better"),
        "Notes": text("Notes", "Your notes on the card", width="medium"),
    },
)

# ---------------------------------------------------------------- details
selected = event.selection.rows
if selected:
    row = df.iloc[selected[0]]
    c = row["_card"]
    i = info.get(c.scryfall_key)
    st.divider()
    left, right = st.columns([1, 2])
    if i and i.image_normal:
        left.image(i.image_normal, width="stretch")
    with right:
        st.subheader(row["Name"])
        if i:
            st.markdown(f"**{i.mana_cost}** · {i.type_line}")
            st.text(i.oracle_text)
        st.markdown("**How it scores**")
        for line in explain(c, i.cmc if i else None, weights):
            st.markdown(f"- {line}")
        if c.assumption:
            st.markdown(f"**Assumption:** {c.assumption}")
        if c.notes:
            st.markdown(f"**Notes:** {c.notes}")
        if i:
            bits = []
            if i.price_usd:
                bits.append(f"${i.price_usd}")
            if i.edhrec_rank:
                bits.append(f"EDHREC rank {i.edhrec_rank:,}")
            if not i.commander_legal:
                bits.append("**not Commander legal**")
            if bits:
                st.caption(" · ".join(bits))
