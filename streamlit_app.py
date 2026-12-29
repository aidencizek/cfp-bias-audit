"""CFP Bias Audit: an interactive view of the rankings.

Run locally with: streamlit run streamlit_app.py
"""

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from cfp_audit.audit import SKIPPED_SEASONS, audit_all, group_table, rank_gaps
from cfp_audit.audit_checks import HANDICAP
from cfp_audit.conferences import season_conferences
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
    "group": "League",
    "teams": "Teams",
    "average": "Average rating",
    "low": "Low",
    "high": "High",
    "best_rank": "Best rank",
    "worst_rank": "Worst rank",
    "nc_wins": "Non-conference wins",
    "nc_losses": "Non-conference losses",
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


@st.cache_data(show_spinner="Ranking conferences...")
def load_conferences(season: int, playoff: bool) -> pd.DataFrame:
    return season_conferences(season, playoff).round(1).reset_index()


@st.cache_data(show_spinner="Auditing 12 seasons...")
def load_audit(method: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    audit = audit_all(HANDICAP, method)
    audit["gap"] = rank_gaps(audit["resume_rank"], audit["committee_rank"])
    return audit, group_table(audit).round(1).reset_index()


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


def range_chart(table: pd.DataFrame, label: str, value: str, title: str) -> go.Figure:
    """Plot each row's value as a dot, with a line for its low to high range."""
    figure = go.Figure()
    figure.add_scatter(
        x=table[value],
        y=table[label],
        mode="markers",
        marker={"size": 10, "color": "#257de0"},
        error_x={
            "array": table["high"] - table[value],
            "arrayminus": table[value] - table["low"],
            "color": "#257de0",
        },
        customdata=table[["low", "high"]],
        hovertemplate="%{y}: %{x} (%{customdata[0]} to %{customdata[1]})<extra></extra>",
    )
    figure.add_vline(x=0, line_dash="dot", line_color="gray")
    figure.update_yaxes(autorange="reversed")
    figure.update_xaxes(title=title)
    figure.update_layout(margin={"t": 20})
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

full, weekly, leagues, committee = st.tabs(
    ["Full rankings", f"Week by week, {LAST_SEASON}", "Conferences", "Committee audit"]
)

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


with leagues:
    left, right = st.columns(2, vertical_alignment="bottom")
    season = left.selectbox("Season", range(LAST_SEASON, FIRST_SEASON - 1, -1), key="leagues")
    table = load_conferences(season, right.checkbox("Count playoff games"))
    title = "Average power rating, in points better than an average FBS team"
    st.plotly_chart(range_chart(table, "conference", "average", title), width="stretch")
    st.caption(
        "Lines are 80% ranges. Where two overlap, the order of those conferences is uncertain. "
        "Best and worst rank are the 80% range for each conference's rank."
    )
    columns = ["average", "low", "high", "best_rank", "worst_rank", "nc_wins", "nc_losses"]
    show_table(table, ["conference", "teams", *columns])

with committee:
    st.markdown(
        "**Does the committee rank some leagues higher than they earned?** Teams from smaller "
        "leagues are ranked lower than their résumés, whichever way résumés are scored."
    )
    methods = {
        "Points: this project's loss rules": "points",
        "Record: only wins, losses and schedule": "record",
    }
    audit, groups = load_audit(methods[st.radio("How to score résumés", methods)])
    title = "Spots ranked higher (+) or lower (-) than earned"
    st.plotly_chart(range_chart(groups, "group", "bias", title), width="stretch")
    st.caption(
        "Lines are 95% ranges. Smaller leagues are rated 3 points lower here, because the "
        "ratings overrate them by about that much. These are patterns, not motives."
    )

    st.subheader("Biggest disagreements")
    seasons = [s for s in range(LAST_SEASON, FIRST_SEASON - 1, -1) if s not in SKIPPED_SEASONS]
    season = st.selectbox("Season", seasons, key="audit")
    st.caption(
        "A positive gap means ranked higher than earned. Rank 26 means outside the top 25. "
        "Résumé ranks can differ from the first tab because of the 3-point correction."
    )
    gaps = audit[audit["season"] == season].sort_values("gap")
    ranks = ["resume_rank", "committee_rank"]
    gaps[ranks] = gaps[ranks].clip(upper=26)
    columns = ["team", "group", *ranks, "gap"]
    left, right = st.columns(2)
    with left:
        st.markdown("**Ranked lower than earned**")
        show_table(gaps.head(8), columns)
    with right:
        st.markdown("**Ranked higher than earned**")
        show_table(gaps.tail(8).iloc[::-1], columns)
