"""Loading cards.csv and the Scryfall cache, shared by the pages."""
from __future__ import annotations

from pathlib import Path

import streamlit as st

from ..model import load_cards
from ..scryfall import Cache, fetch


def mtime(p: Path) -> float:
    return p.stat().st_mtime if p.exists() else 0.0


@st.cache_data
def _read(csv_path: str, cache_path: str, csv_mtime: float, cache_mtime: float):
    """Reloads whenever cards.csv or the Scryfall cache changes on disk."""
    return load_cards(csv_path), Cache(cache_path).cards


def refresh_scryfall(csv_path: Path, cache_path: Path, *, all_cards: bool) -> None:
    with st.spinner("Fetching card data from Scryfall..."):
        missing = fetch(load_cards(csv_path), Cache(cache_path), refresh=all_cards)
    if missing:
        st.warning("Scryfall couldn't find: " + ", ".join(missing))


def load_data(csv_path: Path, cache_path: Path):
    """(cards, Scryfall info by key), fetching anything not cached yet."""
    def read():
        return _read(str(csv_path), str(cache_path), mtime(csv_path), mtime(cache_path))

    cards, info = read()
    if any(c.scryfall_key not in info for c in cards):
        refresh_scryfall(csv_path, cache_path, all_cards=False)
        cards, info = read()
    return cards, info
