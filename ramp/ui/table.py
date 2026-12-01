"""The shared card table component (registered once per server process)."""
from pathlib import Path

import streamlit as st

_HERE = Path(__file__).resolve().parent

card_table = st.components.v2.component(
    "land_ramp_table",
    js=(_HERE / "card_table.js").read_text(encoding="utf-8"),
    css=(_HERE / "card_table.css").read_text(encoding="utf-8"),
)
