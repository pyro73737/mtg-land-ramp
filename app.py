"""Land Ramp & Draw. Run with:  streamlit run app.py"""
import streamlit as st

st.set_page_config(page_title="Land Ramp & Draw", layout="wide")

page = st.navigation(
    [
        st.Page("views/explorer.py", title="Card explorer", icon=":material/table_view:",
                default=True),
        st.Page("views/review.py", title="Review", icon=":material/rate_review:"),
        st.Page("views/scoring_guide.py", title="How scoring works",
                icon=":material/calculate:"),
        st.Page("views/missing.py", title="Missing cards", icon=":material/travel_explore:"),
    ],
    position="top",
)
# Set by the card editor just before it reruns the app.
if "saved_msg" in st.session_state:
    st.toast(st.session_state.pop("saved_msg"), icon=":material/save:")
page.run()
