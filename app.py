"""Land Ramp & Draw. Run with:  streamlit run app.py"""
import streamlit as st

st.set_page_config(page_title="Land Ramp & Draw", layout="wide")

page = st.navigation(
    [
        st.Page("views/explorer.py", title="Card explorer", icon=":material/table_view:",
                default=True),
        st.Page("views/scoring_guide.py", title="How scoring works",
                icon=":material/calculate:"),
    ],
    position="top",
)
page.run()
