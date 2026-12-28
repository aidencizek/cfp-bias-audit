"""CFP Bias Audit: an interactive view of the rankings.

Run locally with: streamlit run streamlit_app.py
"""

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from cfp_audit.data import FIRST_SEASON, LAST_SEASON, build_polls, load_raw, load_season
from cfp_audit.rankings import season_rankings
from cfp_audit.weekly import compare_with_ap, weekly_rankings

NAMES = {
    "week": "Week",
    "team": "Team",
    "conference": "Conference",
    "wins": "Wins",
    "losses": "Losses",
    "resume_rank": "Résumé rank",
    "power_rank": "Power rank",
    "ap_rank": "AP rank",
    "coaches_rank": "Coaches rank",
    "committee_rank": "Committee rank",
    "power_rating": "Power rating",
    "weeks_ranked": "Weeks ranked",
    "weeks_outside_resume_top_25": "Weeks outside résumé top 25",
    "gap": "Gap",
}
LINES = {"resume_rank": "#257de0", "ap_rank": "#f47230", "committee_rank": "#00b894"}

st.set_page_config(page_title="CFP Bias Audit", page_icon="🏈", layout="wide")


@st.cache_data(show_spinner="Rating every team...")
def load_rankings(season: int) -> pd.DataFrame:
    return season_rankings(season).reset_index()


@st.cache_data(show_spinner="Rating every team, week by week...")
def load_weekly() -> pd.DataFrame:
    polls = build_polls(load_raw("rankings", LAST_SEASON))
    return weekly_rankings(*load_season(LAST_SEASON), polls)


def show_table(table: pd.DataFrame, columns: list[str]) -> None:
    """Show the chosen columns with readable names."""
    st.dataframe(table[columns].rename(columns=NAMES), hide_index=True, width="stretch")


def rank_chart(season: pd.DataFrame) -> go.Figure:
    """Plot one team's resume, AP and committee ranks by week, with #1 at the top."""
    figure = go.Figure()
    for column, color in LINES.items():
        ranks = season[column].astype(float)
        figure.add_scatter(
            x=season["week"],
            y=ranks,
            name=NAMES[column],
            mode="lines+markers",
            line={"color": color, "width": 2},
            marker={"size": 8},
            hovertemplate="%{y:.0f}",
        )
    figure.add_hline(y=25.5, line_dash="dot", line_color="gray", annotation_text="Top 25")
    figure.update_yaxes(title="Rank", autorange="reversed", rangemode="tozero")
    figure.update_xaxes(title="Going into week", dtick=1)
    figure.update_layout(hovermode="x unified", legend={"orientation": "h", "y": 1.12})
    return figure


st.title("CFP Bias Audit")
st.markdown(
    "Ranks every FBS team using only statistics, then compares those ranks with the polls "
    "and the playoff committee."
)
st.caption(
    "**Résumé rank** is what a team earned: its record, given its schedule. "
    "**Power rank** is how strong it looks, whatever its record."
)

full, weekly = st.tabs(["Full rankings", f"Week by week, {LAST_SEASON}"])

with full:
    left, right = st.columns(2)
    season = left.selectbox("Season", range(LAST_SEASON, FIRST_SEASON - 1, -1))
    rankings = load_rankings(season)
    conferences = sorted(rankings["conference"].unique())
    chosen = right.multiselect("Conference", conferences, placeholder="All conferences")
    if chosen:
        rankings = rankings[rankings["conference"].isin(chosen)]
    show_table(
        rankings,
        [
            "resume_rank",
            "power_rank",
            "committee_rank",
            "team",
            "conference",
            "wins",
            "losses",
            "power_rating",
        ],
    )
    st.caption("Regular season only. A committee rank of None means outside its top 25.")
    if season == 2020:
        st.warning("Leagues barely played each other in 2020, so these ranks mean little.")

with weekly:
    weeks = load_weekly()
    teams = sorted(weeks["team"].unique())
    team = st.selectbox("Team", teams, index=teams.index("Missouri"))
    season = weeks[weeks["team"] == team]
    st.plotly_chart(rank_chart(season), width="stretch")
    st.caption("Uses only games played before each week. Ranks before week 5 are unreliable.")
    ranks = ["resume_rank", "power_rank", "ap_rank", "coaches_rank", "committee_rank"]
    show_table(season, ["week", "wins", "losses", *ranks])

    st.subheader("Top 25 by week")
    week = st.select_slider("Going into week", sorted(weeks["week"].unique()), value=10)
    show_table(weeks[weeks["week"] == week].head(25), ["team", "wins", "losses", *ranks])

    st.subheader("Who did the AP rank higher than they earned?")
    st.caption(
        "Averages from week 5 on, for teams in the AP poll at least 3 weeks. A positive gap "
        "means the AP had the team higher than its résumé."
    )
    show_table(
        compare_with_ap(weeks).reset_index(),
        ["team", "weeks_ranked", "weeks_outside_resume_top_25", "ap_rank", "resume_rank", "gap"],
    )
