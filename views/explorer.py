"""Card explorer page: filters, sortable table and card details."""
from __future__ import annotations

import math
from collections import Counter
from pathlib import Path

import streamlit as st

from ramp.calc import Weights, compute
from ramp.filters import (AT_MOST, COLOR_MODES, EXACTLY, INCLUDING, cost_order,
                          identity_matches, land_token_groups, land_tokens, main_types)
from ramp.model import Card
from ramp.rating import suggest
from ramp.scryfall import COLOR_ORDER
from ramp.similar import profile, similar
from ramp.ui.data import load_data, mtime, refresh_scryfall
from ramp.ui.editor import card_editor, card_image
from ramp.ui.table import card_strip, card_table, text_widths

ROOT = Path(__file__).resolve().parent.parent
GUIDE = "views/scoring_guide.py"
CARDS_CSV = ROOT / "data" / "cards.csv"
CACHE_JSON = ROOT / "data" / "scryfall_cache.json"
EXCLUDED_CSV = ROOT / "data" / "excluded.csv"
CONFIG = ROOT / "config.toml"
# Same card types Scryfall's type filter offers.
CARD_TYPES = ["Artifact", "Battle", "Creature", "Enchantment", "Instant", "Kindred", "Land",
              "Planeswalker", "Sorcery"]
COLOR_NAMES = {"W": "White", "U": "Blue", "B": "Black", "R": "Red", "G": "Green", "C": "Colorless"}

# key, label, kind, shown by default, tooltip
COLUMNS = [
    ("name", "Name", "name", True, "Card name from Scryfall. A variant in brackets marks another "
                                   "way to use the same card. ↗ opens the card on Scryfall."),
    ("cost", "Cost", "mana", True, "Mana cost. Sorts by mana value, then easiest to cast: "
                                   "{3} before {2}{G} before {G}{G}{G}. Lands count as 0"),
    ("identity", "Colors", "identity", True, "Color identity (what a commander must cover)"),
    ("type", "Type", "text", True, "Type line"),
    ("cmc", "CMC", "count", True, "Mana value of the whole card. For split and adventure cards "
                                  "this covers both halves; Fetch Cost uses the half you cast"),
    ("net_cmc", "Fetch Cost", "count", True, "Mana spent to get the first land: the casting cost (or "
                                          "alternate cost) plus activations, equip or replaying a land, "
                                          "minus mana you get back right away (untapped lands)"),
    ("to_bf", "To BF", "count", True, "Lands that enter the battlefield (BF = battlefield)"),
    ("net_bf", "Net to BF", "count", True, "Lands you end up with on the battlefield after any "
                                           "you sacrifice. Harrow: 2 enter, 1 sacrificed = 1"),
    ("enters", "Enters", "text", True, "Whether battlefield lands enter tapped or untapped. "
                                       "Blank if no lands go to the battlefield"),
    ("temp_bf", "Temporary", "count", False, "Lands that enter but leave by end of turn "
                                             "(Will Riker). Worth the small temporary weight"),
    ("to_hand", "To Hand", "count", True, "Lands put into your hand"),
    ("land", "Land", "text", True, "Which lands it can fetch. 'Any' (not just basics) earns the "
                                   "any-land bonus"),
    ("repeatable", "Repeatable", "bool", True, "Can the effect happen more than once?"),
    ("realistic", "Realistic", "num", True, "Main score: Weighted / the chance the effect really "
                                            "happens (see Rating). Lower is better"),
    ("rating", "Rating", "count", True, "How practical the effect is: 1 = it just works, 10 = almost "
                                        "never. Suggested from the rules text unless you set it"),
    ("weighted", "Weighted", "num", True, "Fetch Cost / weighted lands, as if the effect always "
                                          "happens. Battlefield lands count more than hand lands, "
                                          "with a bonus for any-land. Free cards count as 0.25 mana "
                                          "or less. Lower is better"),
    ("per_land", "Per Land", "num", True, "Fetch Cost / all lands fetched, unweighted. Lower is better"),
    ("per_bf", "Per BF Land", "num", True, "Fetch Cost / net lands on the battlefield "
                                           "(BF = battlefield). Lower is better"),
    ("per_hand", "Per Hand Land", "num", True, "Fetch Cost / lands put into your hand. Lower is better"),
    ("price", "Price", "price", False, "Cheapest USD price on Scryfall"),
    ("edhrec", "EDHREC", "count", False, "EDHREC popularity rank (1 = most played)"),
    ("notes", "Notes", "text", False, "Your notes on the card"),
    ("category", "Category", "text", False, "For drafts: the kind of land effect, guessed from "
                                            "the rules text"),
    ("assumption", "Assumption", "text", False, "What was assumed to get the numbers"),
]
STATUS_OPTIONS = ["All", "Reviewed", "Drafts"]
SORT_KEYS = {"identity": "identity_order", "cost": "cost_order"}



def clean(x):
    """JSON-safe number (NaN/None -> None)."""
    return None if x is None or (isinstance(x, float) and math.isnan(x)) else x


def join_or(items: list[str]) -> str:
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " or " + items[-1]


cards, info = load_data(CARDS_CSV, CACHE_JSON)

# ---------------------------------------------------------------- sidebar
max_cmc = int(max([i.cmc for i in info.values()] + [1]))
# Each filter's key is also its URL parameter (bind="query-params"), so a filtered
# view can be refreshed, bookmarked or shared. Defaults stay out of the URL.
URL = "query-params"
FILTER_DEFAULTS = {
    "q": "", "colors": [], "match": AT_MOST, "type": [],
    "cmc": (0, max_cmc), "price": None, "to": "Either",
    "repeatable": False, "unscored": True, "status": "All",
}
# One checkbox per land type (Land fetched filter).
LAND_GROUPS = land_token_groups(c.land_filter for c in cards)
LAND_COUNTS = Counter(t for c in cards for t in land_tokens(c.land_filter))
land_key = lambda token: "land_" + token.replace(" ", "_")  # noqa: E731
FILTER_DEFAULTS.update({land_key(t): False for g in LAND_GROUPS.values() for t in g})
st.session_state.setdefault("reset_count", 0)


def clear_filters() -> None:
    """Reset every filter widget and tell the table to go back to its default sort."""
    # Assigning (rather than deleting) the keys makes the widgets redraw.
    for k, v in FILTER_DEFAULTS.items():
        st.session_state[k] = v
    for k in ("sort", "dir"):
        st.query_params.pop(k, None)
    if "table_sort" in st.session_state:  # keep Table / Images as it is
        st.session_state.table_sort = {**st.session_state.table_sort,
                                       "sort": "realistic", "dir": "asc"}
    st.session_state.reset_count += 1


sb = st.sidebar
# Not part of FILTER_DEFAULTS, so Clear filters leaves it alone.
edit_mode = sb.toggle("Edit mode", key="edit_mode",
                      help="When on, clicking a card opens an editor that saves to "
                           "data/cards.csv. Leave it off while browsing.")
sb.button("Clear filters", on_click=clear_filters, icon=":material/filter_alt_off:",
          width="stretch", help="Reset all filters and sort by Realistic, low to high")
sb.header("Search")
query = sb.text_input("Name, rules text or notes", placeholder='e.g. forest, "basic land"',
                      key="q", bind=URL)

sb.subheader("Colors")
picked = sb.pills("Color identity", list(COLOR_ORDER) + ["C"], selection_mode="multi",
                  format_func=lambda c: c, label_visibility="collapsed",
                  key="colors", bind=URL)
color_mode = sb.radio(
    "Color comparison", COLOR_MODES, label_visibility="collapsed", key="match", bind=URL,
    help="**Fits commander**: cards whose color identity fits a commander of these colors "
         "(colorless cards always fit). Pick only **C** for a colorless commander.\n\n"
         "**Exactly**: identity is exactly these colors.\n\n"
         "**Including**: identity has all of these colors, plus possibly others.")

sb.subheader("Card")
types = sb.multiselect("Card type is any of", CARD_TYPES, key="type", bind=URL)
cmc_range = sb.slider("Mana value (CMC)", 0, max_cmc, value=(0, max_cmc), key="cmc", bind=URL)
max_price = sb.number_input("Max price (USD)", min_value=0.0, value=None, step=1.0,
                            placeholder="No limit", key="price", bind=URL)

sb.subheader("Lands")
destination = sb.radio("Lands go to", ["Either", "Battlefield", "Hand"], horizontal=True,
                       key="to", bind=URL)
land_filters = []
# Fixed title so the section stays open while ticking boxes (a changing title
# makes Streamlit treat it as a new, collapsed section).
with sb.expander("Land fetched", icon=":material/landscape:"):
    selected_note = st.empty()  # filled once the boxes below have been read
    st.caption("Shows cards that can fetch **any** of the ticked types. To find everything that "
               "can get a Gate, tick Gate, Any and Random. Numbers are how many cards fetch "
               "that type.")
    for group, tokens in LAND_GROUPS.items():
        st.markdown(f"**{group}**")
        cols = st.columns(2)
        for n, token in enumerate(tokens):
            # The group heading already says "Basic", so "Basic Plains" shows as "Plains".
            shown = token.removeprefix("Basic ") if group == "Basic land types" else token
            if cols[n % 2].checkbox(f"{shown} ({LAND_COUNTS.get(token, 0)})",
                                    key=land_key(token), bind=URL):
                land_filters.append(token)
    if land_filters:
        selected_note.caption("Selected: " + ", ".join(land_filters))
repeatable_only = sb.checkbox("Repeatable only", key="repeatable", bind=URL)
show_unscored = sb.checkbox("Show unscored cards", value=True, key="unscored", bind=URL,
                            help="Cards with no numbers yet because they're still waiting on "
                                 "a decision. Untick to hide them.")
review = sb.radio("Review status", STATUS_OPTIONS, horizontal=True, key="status", bind=URL,
                  help="Drafts were filled in automatically from the rules text and haven't "
                       "been checked yet. To approve one, turn on Edit mode and open it.")

with sb.expander("Columns"):
    labels = {key: label for key, label, *_ in COLUMNS}
    shown = st.multiselect("Show columns", list(labels), format_func=labels.get,
                           default=[k for k, _, _, on, _ in COLUMNS if on])

defaults = Weights.load(CONFIG)
with sb.expander("Weights"):
    st.caption("Value of one fetched land. Defaults come from config.toml.")
    st.page_link(GUIDE, label="What the weights mean", icon=":material/calculate:")
    weights = Weights(
        hand=st.number_input("To hand", value=defaults.hand, step=0.05),
        battlefield=st.number_input("To battlefield (tapped)", value=defaults.battlefield, step=0.05),
        untapped_bonus=st.number_input("+ Untapped bonus", value=defaults.untapped_bonus, step=0.05),
        any_land_bonus=st.number_input("+ Any-land bonus", value=defaults.any_land_bonus, step=0.05),
        temporary=st.number_input("Temporary land", value=defaults.temporary, step=0.05,
                                  help="Untapped land that leaves by end of turn (one turn "
                                       "of mana), e.g. Will Riker"),
        chance=defaults.chance,  # tune in config.toml
    )

with sb.expander("Scryfall data"):
    st.caption(f"{len(info)} cards cached in data/scryfall_cache.json")
    if st.button("Re-fetch all from Scryfall"):
        refresh_scryfall(CARDS_CSV, CACHE_JSON, all_cards=True)
        st.rerun()

# ---------------------------------------------------------------- filter
selected_colors = set(picked or [])
by_id = {c.row_id: c for c in cards}
rows = []
for c in cards:
    i = info.get(c.scryfall_key)
    m = compute(c, i.cmc if i else None, weights, suggest(c, i).rating)
    ident = i.identity if i else "?"
    text = " ".join([c.name, c.variant, i.type_line if i else "", i.oracle_text if i else "",
                     c.notes, c.assumption, c.land_filter]).lower()
    price = float(i.price_usd) if i and i.price_usd else None

    if query and query.lower().strip('"') not in text:
        continue
    if selected_colors and not identity_matches(ident, selected_colors, color_mode):
        continue
    if types and not (i and main_types(i.type_line) & set(types)):
        continue
    if i and not (cmc_range[0] <= i.cmc <= cmc_range[1]):
        continue
    if max_price is not None and (price is None or price > max_price):
        continue
    if destination == "Battlefield" and not c.lands_to_battlefield:
        continue
    if destination == "Hand" and not c.lands_to_hand:
        continue
    if land_filters and not land_tokens(c.land_filter) & set(land_filters):
        continue
    if repeatable_only and not c.repeatable:
        continue
    if not show_unscored and not c.scored:
        continue
    if review == "Reviewed" and c.is_draft or review == "Drafts" and not c.is_draft:
        continue

    name = i.name if i else c.name
    rows.append({
        "id": c.row_id,
        "scored": c.scored,
        "draft": c.is_draft,
        "category": c.category,
        "assumption": c.assumption,
        "uri": i.scryfall_uri if i else None,
        "image": i.image_normal if i else None,
        "name": f"{name} ({c.variant})" if c.variant else name,
        "cost": i.mana_cost if i else "",
        "cost_order": cost_order(i.mana_cost, i.cmc) if i else None,
        "identity": ident,
        "identity_order": f"{0 if ident == 'C' else len(ident)}:"
                          + "".join(str("WUBRGC?".index(x)) for x in ident),
        "type": i.type_line if i else "",
        "cmc": i.cmc if i else None,
        "net_cmc": clean(m.net_cmc),
        "to_bf": c.lands_to_battlefield or None,
        "net_bf": c.net_lands_to_battlefield_shown,
        "temp_bf": c.lands_temporary or None,
        "enters": "" if c.enters_tapped is None else ("Tapped" if c.enters_tapped else "Untapped"),
        "to_hand": c.lands_to_hand or None,
        "land": c.land_filter,
        "repeatable": c.repeatable,
        "realistic": clean(m.realistic),
        "rating": None if m.weighted is None else m.rating,
        "weighted": clean(m.weighted),
        "per_land": clean(m.per_fetched),
        "per_bf": clean(m.per_battlefield),
        "per_hand": clean(m.per_hand),
        "price": price,
        "edhrec": i.edhrec_rank if i else None,
        "notes": c.notes,
    })

# ---------------------------------------------------------------- summary
parts = []
if query:
    parts.append(f"mention “{query}”")
if selected_colors:
    colors = "".join(x for x in COLOR_ORDER if x in selected_colors) or "C"
    pretty = "colorless" if colors == "C" else colors
    parts.append({AT_MOST: f"fit a **{pretty}** commander",
                  EXACTLY: f"are exactly **{pretty}**",
                  INCLUDING: f"include **{pretty}**"}[color_mode])
if types:
    parts.append("are " + join_or([f"**{t}**" for t in types]))
if cmc_range != (0, max_cmc):
    parts.append(f"have mana value **{cmc_range[0]}–{cmc_range[1]}**")
if max_price is not None:
    parts.append(f"cost at most **${max_price:g}**")
if destination != "Either":
    parts.append("put lands " + ("onto the **battlefield**" if destination == "Battlefield"
                                 else "into your **hand**"))
if land_filters:
    parts.append("fetch " + join_or([f"**{x}**" for x in land_filters]) + " lands")
if repeatable_only:
    parts.append("are **repeatable**")
if review != "All":
    parts.append("are **reviewed**" if review == "Reviewed" else "are **drafts**")

summary = f"**{len(rows)}** of {len(cards)} cards"
if parts:
    summary += " that " + (parts[0] if len(parts) == 1
                           else ", ".join(parts[:-1]) + " and " + parts[-1])
drafts_shown = sum(r["draft"] for r in rows)
if drafts_shown and review == "All":
    summary += f" ({drafts_shown} are unreviewed drafts)"

st.title("Land Ramp & Draw")
st.markdown(summary + ".")
st.caption("Scores are mana spent per land, so lower is better. Click a header to sort "
           "(empty values always go last), hover a row to preview the card, click it for details.")
st.page_link(GUIDE, label="How scoring works: criteria and formulas",
             icon=":material/calculate:")
if edit_mode:
    st.info("**Edit mode is on.** Clicking a card opens it for editing. Turn it off in the "
            "sidebar when you're done.", icon=":material/edit:")

# ---------------------------------------------------------------- table
col_defs = [{"key": k, "label": lbl, "kind": kind, "help": hlp, "sort_key": SORT_KEYS.get(k)}
            for k, lbl, kind, _, hlp in COLUMNS]


@st.cache_data
def column_widths(csv_mtime: float, cache_mtime: float) -> dict[str, int]:
    """Median text length per column over every card (not just filtered ones)."""
    sample = []
    for c in cards:
        i = info.get(c.scryfall_key)
        name = i.name if i else c.name
        sample.append({"name": f"{name} ({c.variant})" if c.variant else name,
                       "type": i.type_line if i else "", "land": c.land_filter,
                       "notes": c.notes, "category": c.category, "assumption": c.assumption,
                       "enters": "" if c.enters_tapped is None else "Untapped"})
    return text_widths(sample, col_defs)


DEFAULT_SORT = {"sort": "realistic", "dir": "asc", "view": "table"}
SORT_CHOICES = {"sort": [k for k, *_ in COLUMNS], "dir": ["asc", "desc"],
                "view": ["table", "images"]}


def put_sort_in_url(sort: dict[str, str]) -> None:
    for k, default in DEFAULT_SORT.items():
        if sort[k] == default:
            st.query_params.pop(k, None)
        else:
            st.query_params[k] = sort[k]


def current_sort() -> dict[str, str]:
    """Sort order and view: from the URL, else as last used (switching pages
    drops them from the URL). Unrecognised values are ignored."""
    saved = st.session_state.get("table_sort", DEFAULT_SORT)
    out = {}
    for k, default in DEFAULT_SORT.items():
        v = st.query_params.get(k, saved[k])
        out[k] = v if v in SORT_CHOICES[k] else default
    st.session_state.table_sort = out
    put_sort_in_url(out)
    return out


def sort_changed() -> None:
    """The table was re-sorted in the browser: record it in the URL."""
    new = dict(st.session_state.cards.sorted)
    st.session_state.table_sort = new
    put_sort_in_url(new)


widths = column_widths(mtime(CARDS_CSV), mtime(CACHE_JSON))
for col in col_defs:
    col["width_ch"] = widths.get(col["key"])
result = card_table(
    key="cards",
    data={
        "rows": rows,
        "columns": [c for c in col_defs if c["key"] in (shown or ["name"])],
        "sortable": col_defs,
        "table_id": "explorer",
        "default_sort": DEFAULT_SORT["sort"],  # low to high
        "sort": current_sort(),
        "reset": st.session_state.reset_count,
    },
    on_clicked_change=lambda: None,
    on_sorted_change=sort_changed,
)


# ---------------------------------------------------------------- details
@st.dialog("Card details", width="large")
def show_card(row_id: str) -> None:
    c = by_id[row_id]
    i = info.get(c.scryfall_key)
    if st.session_state.get("edit_mode"):
        edit_tab, details_tab = st.tabs([":material/edit: Edit", "Details"])
        with edit_tab:
            card_editor(c, i, cards=cards, weights=weights, cards_csv=CARDS_CSV,
                        excluded_csv=EXCLUDED_CSV)
        with details_tab:
            card_details(c, i)
    else:
        card_details(c, i)


def similar_cards(c: Card, i) -> None:
    """Cards that do the same thing at the same rate (see ramp/similar.py)."""
    profiles = []
    for x in cards:
        if x.scored:
            xi = info.get(x.scryfall_key)
            profiles.append(profile(x, compute(x, xi.cmc if xi else None, weights),
                                    xi.edhrec_rank if xi else None))
    if not c.scored:
        return
    target = profile(c, compute(c, i.cmc if i else None, weights), i.edhrec_rank if i else None)
    matches = similar(target, profiles, k=12)
    if not matches:
        return

    def remember() -> None:
        # The expander's own state goes away when the popup closes; keep the choice.
        st.session_state.similar_pref = st.session_state.get("similar_open", True)

    with st.expander(f"Similar cards ({len(matches)})", icon=":material/view_carousel:",
                     expanded=st.session_state.get("similar_pref", True),
                     key="similar_open", on_change=remember):
        items = []
        for p, _ in matches:
            x = by_id[p.row_id]
            xi = info.get(x.scryfall_key)
            items.append({
                "id": p.row_id,
                "name": x.name + (f" ({x.variant})" if x.variant else ""),
                "image": xi.image_normal if xi else "",
            })
        picked = card_strip(key=f"strip_{c.row_id}", data={"items": items},
                            on_open_change=lambda: None)
        if picked.open and picked.open in by_id:
            st.session_state.open_card = picked.open
            st.rerun()


def card_details(c: Card, i) -> None:
    left, right = st.columns([2, 3])
    card_image(left, c, i)
    with right:
        title = i.name if i else c.name
        st.subheader(f"{title} ({c.variant})" if c.variant else title)
        if i:
            st.markdown(f"`{i.mana_cost}` · {i.type_line}" if i.mana_cost else i.type_line)
            st.text(i.oracle_text)
        suggestion = suggest(c, i)
        m = compute(c, i.cmc if i else None, weights, suggestion.rating)
        if not c.scored:
            score = realistic = "not scored"
        elif m.weighted is None:
            score = realistic = "no net land"
        else:
            score, realistic = f"{m.weighted:.2f}", f"{m.realistic:.2f}"
        st.markdown(f"**Realistic score:** {realistic}",
                    help="Weighted score divided by the chance the effect really happens. "
                         "Lower is better.")
        st.markdown(f"**Weighted score:** {score}",
                    help="Mana spent per land, weighted by where the land goes. "
                         "Lower is better.")
        if m.weighted is not None:
            chance = weights.chance[m.rating - 1]
            why = ("Set by you. Suggested: " + f"{suggestion.rating} ({suggestion.why()})"
                   if c.practicality is not None else "Suggested: " + suggestion.why())
            st.markdown(f"**Rating:** {m.rating} of 10 ({chance:.0%} chance)", help=why)
        if c.assumption:
            st.markdown(f"**Assumption:** {c.assumption}")
        if c.notes:
            st.markdown(f"**Notes:** {c.notes}")
        if c.is_draft:
            st.warning("**Draft:** filled in automatically from the rules text "
                       f"({c.category or 'uncategorized'}). Check it on the **Review** page, "
                       "or turn on **Edit mode** in the sidebar.",
                       icon=":material/edit_note:")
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
            st.link_button("Open on Scryfall", i.scryfall_uri)
    # Full width, below the card's image and text.
    similar_cards(c, i)


if result.clicked and result.clicked in by_id:
    show_card(result.clicked)
elif st.session_state.get("open_card") in by_id:  # picked from a card's Similar cards
    show_card(st.session_state.pop("open_card"))
