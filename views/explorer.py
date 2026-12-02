"""Card explorer page: filters, sortable table and card details."""
from __future__ import annotations

import math
from collections import Counter
from dataclasses import replace
from pathlib import Path

import streamlit as st

from ramp.calc import Weights, compute, explain
from ramp.filters import (AT_MOST, COLOR_MODES, EXACTLY, INCLUDING, cost_order,
                          identity_matches, land_token_groups, land_tokens, main_types)
from ramp.excluded import add_excluded
from ramp.model import DRAFT, REVIEWED, Card, delete_card, load_cards, update_card
from ramp.scryfall import COLOR_ORDER, Cache, fetch
from ramp.ui.table import card_strip, card_table, text_widths
from ramp.similar import profile, similar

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
                                          "alternate cost) plus activations, equip or land drops, "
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
    ("weighted", "Weighted", "num", True, "Main score: Fetch Cost / weighted lands. Battlefield lands "
                                          "count more than hand lands, with bonuses for untapped "
                                          "and any-land. Lower is better"),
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



@st.cache_data
def load_data(csv_mtime: float, cache_mtime: float):
    """Reloads whenever cards.csv or the Scryfall cache changes on disk."""
    return load_cards(CARDS_CSV), Cache(CACHE_JSON).cards


def refresh_scryfall(all_cards: bool) -> None:
    with st.spinner("Fetching card data from Scryfall..."):
        missing = fetch(load_cards(CARDS_CSV), Cache(CACHE_JSON), refresh=all_cards)
    if missing:
        st.warning("Scryfall couldn't find: " + ", ".join(missing))


def mtime(p: Path) -> float:
    return p.stat().st_mtime if p.exists() else 0.0


def clean(x):
    """JSON-safe number (NaN/None -> None)."""
    return None if x is None or (isinstance(x, float) and math.isnan(x)) else x


def join_or(items: list[str]) -> str:
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " or " + items[-1]


cards, info = load_data(mtime(CARDS_CSV), mtime(CACHE_JSON))
if any(c.scryfall_key not in info for c in cards):
    refresh_scryfall(all_cards=False)
    cards, info = load_data(mtime(CARDS_CSV), mtime(CACHE_JSON))

# ---------------------------------------------------------------- sidebar
max_cmc = int(max([i.cmc for i in info.values()] + [1]))
FILTER_DEFAULTS = {
    "f_query": "", "f_colors": [], "f_color_mode": AT_MOST, "f_types": [],
    "f_cmc": (0, max_cmc), "f_price": None, "f_destination": "Either",
    "f_repeatable": False, "f_unscored": True, "f_status": "All",
}
# One checkbox per land type (Land fetched filter).
LAND_GROUPS = land_token_groups(c.land_filter for c in cards)
LAND_COUNTS = Counter(t for c in cards for t in land_tokens(c.land_filter))
land_key = lambda token: "f_land_" + token.replace(" ", "_")  # noqa: E731
FILTER_DEFAULTS.update({land_key(t): False for g in LAND_GROUPS.values() for t in g})
for _k, _v in FILTER_DEFAULTS.items():
    st.session_state.setdefault(_k, _v)
st.session_state.setdefault("reset_count", 0)


def clear_filters() -> None:
    """Reset every filter widget and tell the table to go back to its default sort."""
    # Assigning (rather than deleting) the keys makes the widgets redraw.
    for k, v in FILTER_DEFAULTS.items():
        st.session_state[k] = v
    st.session_state.reset_count += 1


sb = st.sidebar
# Not part of FILTER_DEFAULTS, so Clear filters leaves it alone.
edit_mode = sb.toggle("Edit mode", key="edit_mode",
                      help="When on, clicking a card opens an editor that saves to "
                           "data/cards.csv. Leave it off while browsing.")
sb.button("Clear filters", on_click=clear_filters, icon=":material/filter_alt_off:",
          width="stretch", help="Reset all filters and sort by Weighted, low to high")
if "saved_msg" in st.session_state:
    st.toast(st.session_state.pop("saved_msg"), icon=":material/save:")
sb.header("Search")
query = sb.text_input("Name, rules text or notes", placeholder='e.g. forest, "basic land"',
                      key="f_query")

sb.subheader("Colors")
picked = sb.pills("Color identity", list(COLOR_ORDER) + ["C"], selection_mode="multi",
                  format_func=lambda c: c, label_visibility="collapsed", key="f_colors")
color_mode = sb.radio(
    "Color comparison", COLOR_MODES, label_visibility="collapsed", key="f_color_mode",
    help="**Fits commander**: cards whose color identity fits a commander of these colors "
         "(colorless cards always fit). Pick only **C** for a colorless commander.\n\n"
         "**Exactly**: identity is exactly these colors.\n\n"
         "**Including**: identity has all of these colors, plus possibly others.")

sb.subheader("Card")
types = sb.multiselect("Card type is any of", CARD_TYPES, key="f_types")
cmc_range = sb.slider("Mana value (CMC)", 0, max_cmc, key="f_cmc")
max_price = sb.number_input("Max price (USD)", min_value=0.0, step=1.0,
                            placeholder="No limit", key="f_price")

sb.subheader("Lands")
destination = sb.radio("Lands go to", ["Either", "Battlefield", "Hand"], horizontal=True,
                       key="f_destination")
land_filters = [t for g in LAND_GROUPS.values() for t in g if st.session_state.get(land_key(t))]
# Fixed title so the section stays open while ticking boxes (a changing title
# makes Streamlit treat it as a new, collapsed section).
with sb.expander("Land fetched", icon=":material/landscape:"):
    if land_filters:
        st.caption("Selected: " + ", ".join(land_filters))
    st.caption("Shows cards that can fetch **any** of the ticked types. To find everything that "
               "can get a Gate, tick Gate, Any and Random. Numbers are how many cards fetch "
               "that type.")
    for group, tokens in LAND_GROUPS.items():
        st.markdown(f"**{group}**")
        cols = st.columns(2)
        for n, token in enumerate(tokens):
            # The group heading already says "Basic", so "Basic Plains" shows as "Plains".
            shown = token.removeprefix("Basic ") if group == "Basic land types" else token
            cols[n % 2].checkbox(f"{shown} ({LAND_COUNTS.get(token, 0)})", key=land_key(token))
repeatable_only = sb.checkbox("Repeatable only", key="f_repeatable")
show_unscored = sb.checkbox("Show unscored cards", key="f_unscored",
                            help="Cards that don't fit the cost-per-land model, like Azusa, "
                                 "and drafts the rules-text reader couldn't work out.")
review = sb.radio("Review status", STATUS_OPTIONS, horizontal=True, key="f_status",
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
    )

with sb.expander("Scryfall data"):
    st.caption(f"{len(info)} cards cached in data/scryfall_cache.json")
    if st.button("Re-fetch all from Scryfall"):
        refresh_scryfall(all_cards=True)
        st.rerun()

# ---------------------------------------------------------------- filter
selected_colors = set(picked or [])
by_id = {c.row_id: c for c in cards}
rows = []
for c in cards:
    i = info.get(c.scryfall_key)
    m = compute(c, i.cmc if i else None, weights)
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
        "default_sort": "weighted",  # low to high
        "reset": st.session_state.reset_count,
    },
    on_clicked_change=lambda: None,
)


# ---------------------------------------------------------------- details
@st.dialog("Card details", width="large")
def show_card(row_id: str) -> None:
    c = by_id[row_id]
    i = info.get(c.scryfall_key)
    if st.session_state.get("edit_mode"):
        edit_tab, details_tab = st.tabs([":material/edit: Edit", "Details"])
        with edit_tab:
            card_editor(c, i)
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
    if i and len(i.face_images) > 1:
        # Double-faced card: show one face at a time with a Flip button.
        face_key = f"face_{c.row_id}"
        face = st.session_state.get(face_key, 0) % len(i.face_images)
        left.image(i.face_images[face], width="stretch")
        other = i.face_names[(face + 1) % len(i.face_names)] if i.face_names else "other side"
        if left.button(f"Flip to {other}", icon=":material/flip:", width="stretch",
                       key=f"flip_{c.row_id}"):
            st.session_state[face_key] = face + 1
            st.rerun(scope="fragment")
    elif i and i.image_normal:
        left.image(i.image_normal, width="stretch")
    with right:
        title = i.name if i else c.name
        st.subheader(f"{title} ({c.variant})" if c.variant else title)
        if i:
            st.markdown(f"`{i.mana_cost}` · {i.type_line}")
            st.text(i.oracle_text)
        m = compute(c, i.cmc if i else None, weights)
        if not c.scored:
            score = "not scored"
        elif m.weighted is None:
            score = "no net land"
        else:
            score = f"{m.weighted:.2f}"
        st.markdown(f"**Weighted score:** {score}",
                    help="Mana spent per land, weighted by where the land goes. "
                         "Lower is better.")
        if c.assumption:
            st.markdown(f"**Assumption:** {c.assumption}")
        if c.notes:
            st.markdown(f"**Notes:** {c.notes}")
        if c.is_draft:
            st.warning("**Draft:** filled in automatically from the rules text "
                       f"({c.category or 'uncategorized'}). Turn on **Edit mode** in the "
                       "sidebar to check the numbers and mark it reviewed.",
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


def card_editor(c: Card, i) -> None:
    """Edit one row of cards.csv. Changes preview live and only save on a button."""
    def key(field: str) -> str:
        return f"ed_{field}_{c.row_id}"

    cmc = i.cmc if i else None
    title = i.name if i else c.name
    st.markdown(f"**{title}**" + (f" ({c.variant})" if c.variant else "")
                + (f" · CMC {cmc:g}" if cmc is not None else ""))

    st.markdown("###### Costs")
    a, b, d = st.columns(3)
    cost_override = a.number_input(
        "Alternate cost", value=c.cost_override, min_value=0.0, step=1.0, format="%g",
        placeholder="Use CMC", key=key("cost_override"),
        help="Replaces CMC when the card is used another way: Suspend, one half of a split "
             "card, an adventure, X spells, cycling. Leave blank to use CMC.")
    extra_cost = b.number_input(
        "Extra cost", value=c.extra_cost, step=0.5, format="%g", key=key("extra_cost"),
        help="Activations, equip, kicker, land drops, creatures lost (1 each)")
    mana_refund = d.number_input(
        "Mana back", value=c.mana_refund, min_value=0.0, step=1.0, format="%g",
        placeholder="Auto", key=key("mana_refund"),
        help="Mana you get back right away. Blank = 1 per land that enters untapped. "
             "Use 0 when the land arrives on a later turn.")
    extra_cost_note = st.text_input("Extra cost note", c.extra_cost_note, key=key("note"),
                                    placeholder="e.g. Activation {2}")

    st.markdown("###### Lands")
    # These stay in sync: Net to BF = To battlefield - Sacrificed - Temporary.
    k_bf, k_sac, k_tmp, k_net = key("to_bf"), key("sac"), key("tmp"), key("net")
    ss = st.session_state
    ss.setdefault(k_bf, c.lands_to_battlefield)
    ss.setdefault(k_sac, c.lands_sacrificed)
    ss.setdefault(k_tmp, c.lands_temporary)
    ss.setdefault(k_net, c.net_lands_to_battlefield)

    def lands_changed() -> None:
        bf = ss[k_bf] or 0.0
        ss[k_tmp] = min(ss[k_tmp] or 0.0, bf)
        ss[k_sac] = min(ss[k_sac] or 0.0, bf - ss[k_tmp])
        ss[k_net] = bf - ss[k_sac] - ss[k_tmp]

    def net_changed() -> None:
        room = (ss[k_bf] or 0.0) - (ss[k_tmp] or 0.0)
        ss[k_net] = min(ss[k_net] or 0.0, room)
        ss[k_sac] = room - ss[k_net]

    a, b, d = st.columns(3)
    to_bf = a.number_input("To battlefield", min_value=0.0, step=1.0, format="%g", key=k_bf,
                           on_change=lands_changed,
                           help="Lands that enter (before any you sacrifice)")
    sacrificed = b.number_input("Sacrificed", min_value=0.0, step=1.0, format="%g",
                                key=k_sac, on_change=lands_changed,
                                help="Lands you lose as part of the effect (Harrow: 1)")
    temporary = d.number_input("Temporary", min_value=0.0, step=1.0, format="%g", key=k_tmp,
                               on_change=lands_changed,
                               help="Lands that enter but leave by end of turn (Will Riker: 2). "
                                    "Worth the small 'temporary' weight if they enter untapped.")
    a, b, d = st.columns(3)
    a.number_input("Net to BF", min_value=0.0, step=1.0, format="%g", key=k_net,
                   on_change=net_changed,
                   help="Lands you keep: To battlefield - Sacrificed - Temporary. Editing "
                        "this updates Sacrificed.")
    to_hand = b.number_input("To hand", value=c.lands_to_hand, min_value=0.0, step=1.0,
                             format="%g", key=key("to_hand"))
    enters = st.segmented_control(
        "Battlefield lands enter", ["Tapped", "Untapped"], key=key("enters"),
        default=None if c.enters_tapped is None else ("Tapped" if c.enters_tapped
                                                       else "Untapped"),
        disabled=not to_bf)
    # Same grouped checkboxes as the sidebar's Land fetched filter.
    current = land_tokens(c.land_filter)
    groups = land_token_groups([c.land_filter] + [x.land_filter for x in cards])
    # Show what's ticked right now (not the saved value). The expander keeps a fixed
    # title so it stays open while you tick boxes.
    land_key = lambda t: key("land_" + t.replace(" ", "_"))  # noqa: E731
    live = [t for g in groups.values() for t in g if st.session_state.get(land_key(t), t in current)]
    st.markdown(f"Land fetched: **{', '.join(live) or 'none ticked'}**")
    with st.expander("Change land types", icon=":material/landscape:"):
        st.caption("Tick everything it can find. 'Any' (not just basics) earns the any-land bonus; "
                   "'Random' is for top-of-library effects.")
        picked_types = []
        for group, tokens in groups.items():
            st.markdown(f"**{group}**")
            cols = st.columns(3)
            for n, token in enumerate(tokens):
                shown = token.removeprefix("Basic ") if group == "Basic land types" else token
                if cols[n % 3].checkbox(shown, value=token in current,
                                        key=key("land_" + token.replace(" ", "_"))):
                    picked_types.append(token)
    land_filter = ", ".join(picked_types)
    a, b = st.columns(2)
    repeatable = a.checkbox("Repeatable", c.repeatable, key=key("repeatable"))
    scored = b.checkbox("Scored", c.scored, key=key("scored"),
                        help="Turn off for effects that don't fit the cost-per-land model")

    st.markdown("###### Notes")
    assumption = st.text_input("Assumption", c.assumption, key=key("assumption"))
    notes = st.text_area("Notes", c.notes, key=key("notes"), height=68)

    new = replace(
        c, cost_override=cost_override, extra_cost=extra_cost or 0.0,
        extra_cost_note=extra_cost_note.strip(), mana_refund=mana_refund,
        lands_to_battlefield=to_bf or 0.0, lands_sacrificed=sacrificed or 0.0,
        lands_temporary=temporary or 0.0,
        enters_tapped=(enters == "Tapped") if to_bf and enters else None,
        lands_to_hand=to_hand or 0.0, land_filter=(land_filter or "Basic").strip(),
        repeatable=repeatable, scored=scored, assumption=assumption.strip(),
        notes=notes.strip())

    st.markdown("###### Preview")
    for line in explain(new, cmc, weights):
        st.markdown(f"- {line}")
    problem = None
    if not land_filter:
        problem = "Tick at least one type under Land fetched."
    elif to_bf and not enters:
        problem = "Choose whether battlefield lands enter tapped or untapped."
    elif (sacrificed or 0) + (temporary or 0) > (to_bf or 0):
        problem = "Sacrificed + Temporary can't be more than the lands that enter."
    if problem:
        st.error(problem)

    changed = new != c
    a, b, _ = st.columns([1, 1.4, 1])
    save = a.button("Save", type="primary", disabled=bool(problem) or not changed,
                    key=key("save"), icon=":material/save:")
    approve = False
    if c.is_draft:
        approve = b.button("Save & mark reviewed", disabled=bool(problem), key=key("approve"),
                           icon=":material/check:")
    else:
        mark_draft = b.button("Mark as draft", key=key("to_draft"),
                              help="Flag this card for another look")
        if mark_draft:
            new, save = replace(new, status=DRAFT), True
    if approve:
        new, save = replace(new, status=REVIEWED), True
    if save and not problem:
        update_card(CARDS_CSV, c.row_id, new)
        for k in [k for k in st.session_state if k.startswith("ed_") and
                  k.endswith(c.row_id)]:
            del st.session_state[k]
        st.session_state.saved_msg = f"Saved {title}" + (" as reviewed" if approve else "")
        st.rerun()

    with st.expander("Delete this card", icon=":material/delete:"):
        st.caption("Removes this row from data/cards.csv. Use it for cards that don't fit, "
                   "e.g. ones that give your opponent a land instead of you.")
        hide = st.checkbox("Don't suggest it again in Scryfall searches", value=True,
                           key=key("hide"),
                           help="Adds the card to data/excluded.csv. Restore it from the "
                                "Missing cards page.")
        reason = st.text_input("Reason (optional)", key=key("reason"),
                               placeholder="e.g. Gives the opponent the land")
        sure = st.checkbox(f"Yes, delete {title}" + (f" ({c.variant})" if c.variant else ""),
                           key=key("sure"))
        if st.button("Delete card", type="primary", disabled=not sure, key=key("delete"),
                     icon=":material/delete_forever:"):
            delete_card(CARDS_CSV, c.row_id)
            others = [x for x in load_cards(CARDS_CSV) if x.name == c.name]
            if hide and not others:  # keep suggesting it if another variant remains
                add_excluded(EXCLUDED_CSV, c.name, reason.strip())
            for k in [k for k in st.session_state if k.startswith("ed_") and
                      k.endswith(c.row_id)]:
                del st.session_state[k]
            st.session_state.saved_msg = f"Deleted {title}"
            st.rerun()


if result.clicked and result.clicked in by_id:
    show_card(result.clicked)
elif st.session_state.get("open_card") in by_id:  # picked from a card's Similar cards
    show_card(st.session_state.pop("open_card"))
