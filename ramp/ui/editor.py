"""The card editor and card image, shared by the explorer popup and Review page."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import streamlit as st

from ..calc import Weights, explain
from ..excluded import add_excluded
from ..filters import land_token_groups, land_tokens
from ..model import DRAFT, REVIEWED, Card, delete_card, load_cards, update_card
from ..rating import HIGHEST, LOWEST, suggest


def _flip(face_key: str) -> None:
    st.session_state[face_key] = st.session_state.get(face_key, 0) + 1


def card_image(column, c: Card, i) -> None:
    """The card's art; double-faced cards show one face with a Flip button."""
    if i and len(i.face_images) > 1:
        face_key = f"face_{c.row_id}"
        face = st.session_state.get(face_key, 0) % len(i.face_images)
        column.image(i.face_images[face], width="stretch")
        other = i.face_names[(face + 1) % len(i.face_names)] if i.face_names else "other side"
        column.button(f"Flip to {other}", icon=":material/flip:", width="stretch",
                      key=f"flip_{c.row_id}", on_click=_flip, args=(face_key,))
    elif i and i.image_normal:
        column.image(i.image_normal, width="stretch")


def _forget(row_id: str) -> None:
    """Drop the editor's widget state so it re-reads the saved row."""
    for k in [k for k in st.session_state if k.startswith("ed_") and k.endswith(row_id)]:
        del st.session_state[k]


def card_editor(c: Card, i, *, cards: list[Card], weights: Weights, cards_csv: Path,
                excluded_csv: Path, actions=None,
                approve_label: str = "Save & mark reviewed",
                on_approve: Callable[[], None] | None = None,
                confirm_rating: bool = False) -> None:
    """Edit one row of cards.csv. Changes preview live and only save on a button.

    `actions` is an optional container (placed above the editor) for the Save
    buttons; without it they sit under the preview. With `confirm_rating` the
    main button saves the rating shown (suggested or picked) as yours.
    """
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
        help="Activations, equip, kicker, replaying a returned land, creatures lost (1 each)")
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
    live = [t for g in groups.values() for t in g if ss.get(land_key(t), t in current)]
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
                if cols[n % 3].checkbox(shown, value=token in current, key=land_key(token)):
                    picked_types.append(token)
    land_filter = ", ".join(picked_types)
    a, b = st.columns(2)
    repeatable = a.checkbox("Repeatable", c.repeatable, key=key("repeatable"))
    scored = b.checkbox("Scored", c.scored, key=key("scored"),
                        help="Turn off for effects that don't fit the cost-per-land model")

    st.markdown("###### Notes")
    assumption = st.text_input("Assumption", c.assumption, key=key("assumption"))
    notes = st.text_area("Notes", c.notes, key=key("notes"), height=68)

    st.markdown("###### Rating")
    picked_rating = st.selectbox(
        "How practical is it?", [None, *range(LOWEST, HIGHEST + 1)],
        index=0 if c.practicality is None else c.practicality - LOWEST + 1,
        format_func=lambda r: "Use the suggestion" if r is None else str(r),
        key=key("rating"),
        help="1 = it just works, 10 = almost never. Each rating is a chance the effect "
             "happens: " + ", ".join(f"{n} = {p:.0%}" for n, p in enumerate(weights.chance, 1)))
    rating_note = st.empty()  # filled once the suggestion for these numbers is known

    new = replace(
        c, practicality=picked_rating, cost_override=cost_override, extra_cost=extra_cost or 0.0,
        extra_cost_note=extra_cost_note.strip(), mana_refund=mana_refund,
        lands_to_battlefield=to_bf or 0.0, lands_sacrificed=sacrificed or 0.0,
        lands_temporary=temporary or 0.0,
        enters_tapped=(enters == "Tapped") if to_bf and enters else None,
        lands_to_hand=to_hand or 0.0, land_filter=(land_filter or "Basic").strip(),
        repeatable=repeatable, scored=scored, assumption=assumption.strip(),
        notes=notes.strip())

    suggestion = suggest(new, i)
    rating_note.caption(f"Suggested: **{suggestion.rating}** ({suggestion.why()})")

    st.markdown("###### Preview")
    for line in explain(new, cmc, weights, suggestion.rating):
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
    above = actions is not None
    row = actions if above else st.container(horizontal=True)
    with row:
        approve = confirm = False
        if confirm_rating:
            confirm = st.button("Confirm rating & next", type="primary",
                                disabled=bool(problem), key=key("confirm"),
                                icon=":material/check:")
        elif c.is_draft and above:  # reviewing: approving is the main action
            approve = st.button(approve_label, type="primary", disabled=bool(problem),
                                key=key("approve"), icon=":material/check:")
        save = st.button("Save", type="secondary" if above else "primary",
                         disabled=bool(problem) or not changed, key=key("save"),
                         icon=":material/save:")
        if c.is_draft and not above:
            approve = st.button(approve_label, disabled=bool(problem), key=key("approve"),
                                icon=":material/check:")
        if not c.is_draft and st.button("Mark as draft", key=key("to_draft"),
                                        help="Flag this card for another look"):
            new, save = replace(new, status=DRAFT), True
        if above and problem:
            st.caption(f":red[{problem}]")
    if approve:
        new, save = replace(new, status=REVIEWED), True
    if confirm:
        rating = suggestion.rating if picked_rating is None else picked_rating
        new, save = replace(new, practicality=rating), True
    if save and not problem:
        update_card(cards_csv, c.row_id, new)
        _forget(c.row_id)
        st.session_state.saved_msg = f"Saved {title}" + (
            " as reviewed" if approve else f" with rating {new.practicality}" if confirm else "")
        if (approve or confirm) and on_approve:
            on_approve()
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
            delete_card(cards_csv, c.row_id)
            others = [x for x in load_cards(cards_csv) if x.name == c.name]
            if hide and not others:  # keep suggesting it if another variant remains
                add_excluded(excluded_csv, c.name, reason.strip())
            _forget(c.row_id)
            st.session_state.saved_msg = f"Deleted {title}"
            st.rerun()
