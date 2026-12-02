"""The shared card table component (registered once per server process)."""
import math
import statistics
from pathlib import Path

import streamlit as st

_HERE = Path(__file__).resolve().parent

TEXT_KINDS = ("name", "text")


def text_widths(rows: list[dict], columns: list[dict], *, minimum: int = 6) -> dict[str, int]:
    """Width (in characters) for each text column: the median length of its values,
    so typical entries fit and long ones are cut off with '…' (full text on hover).
    Pass every row, not just the filtered ones, so widths don't jump around."""
    widths = {}
    for col in columns:
        if col["kind"] not in TEXT_KINDS:
            continue
        lengths = [len(str(r[col["key"]])) for r in rows if r.get(col["key"])]
        if lengths:
            widths[col["key"]] = max(minimum, math.ceil(statistics.median(lengths)) + 1)
    return widths


card_strip = st.components.v2.component(
    "land_ramp_strip",
    js=(_HERE / "card_strip.js").read_text(encoding="utf-8"),
    css=(_HERE / "card_strip.css").read_text(encoding="utf-8"),
)

card_table = st.components.v2.component(
    "land_ramp_table",
    js=(_HERE / "card_table.js").read_text(encoding="utf-8"),
    css=(_HERE / "card_table.css").read_text(encoding="utf-8"),
)
