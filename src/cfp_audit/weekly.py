"""Rank every team week by week this season, beside the polls at the time."""

import sys

import pandas as pd

from cfp_audit.audit import COMMITTEE
from cfp_audit.backtest import FIRST_WEEK
from cfp_audit.data import LAST_SEASON, build_polls, load_raw, load_season
from cfp_audit.rankings import OUTPUT_DIR, full_rankings
from cfp_audit.ratings import power_ratings
from cfp_audit.resume import resume_table

POLLS = {"AP Top 25": "ap_rank", "Coaches Poll": "coaches_rank", COMMITTEE: "committee_rank"}
COLUMNS = [
    "wins",
    "losses",
    "overall_rank",
    "resume_rank",
    "hindsight_rank",
    "power_rank",
    *POLLS.values(),
]
MIN_WEEKS = 3  # weeks in the AP poll needed to be compared with it


def poll_ranks(polls: pd.DataFrame, poll: str, week: int) -> pd.Series:
    """Return each ranked team's place in one poll that week. Empty if there was no poll."""
    chosen = (polls["poll"] == poll) & (polls["week"] == week) & (polls["season_type"] == "regular")
    return polls[chosen].drop_duplicates("team").set_index("team")["rank"]


def weekly_rankings(games: pd.DataFrame, stats: pd.DataFrame, polls: pd.DataFrame) -> pd.DataFrame:
    """Return one row per team per week, using only games played before that week.

    Polls carry the number of the week they came out before, so both sides of the
    comparison had seen the same games. hindsight_rank is the exception: it is the
    resume rank for the same games, with opponents rated on their whole season.
    """
    games = games[games["season_type"] == "regular"]
    stats = stats[stats["season_type"] == "regular"]
    final_ratings = power_ratings(games, stats)
    weeks = []
    for week in range(2, games["week"].max() + 1):
        played = games[games["week"] < week]
        ratings = power_ratings(played, stats[stats["week"] < week])
        table = full_rankings(played, ratings, poll_ranks(polls, COMMITTEE, week))
        table["hindsight_rank"] = resume_table(played, final_ratings)["resume_rank"]
        for poll, column in POLLS.items():
            table[column] = poll_ranks(polls, poll, week).reindex(table.index).astype("Int64")
        weeks.append(table[COLUMNS].assign(week=week).reset_index())
    return pd.concat(weeks, ignore_index=True)


def compare_with_ap(weekly: pd.DataFrame) -> pd.DataFrame:
    """Return how each AP-ranked team's poll rank compared with its resume, on average.

    Positive gaps mean the AP had the team higher than its resume. gap is the fair
    test of the voters, using what was known at the time; hindsight_gap shows how
    it turned out. Early weeks are left out because a few games say little.
    """
    ranked = weekly[(weekly["week"] >= FIRST_WEEK) & weekly["ap_rank"].notna()]
    ranked = ranked.assign(
        gap=ranked["resume_rank"] - ranked["ap_rank"],
        hindsight_gap=ranked["hindsight_rank"] - ranked["ap_rank"],
        outside=ranked["resume_rank"] > 25,
    )
    table = ranked.groupby("team").agg(
        weeks_ranked=("week", "size"),
        weeks_outside_resume_top_25=("outside", "sum"),
        ap_rank=("ap_rank", "mean"),
        resume_rank=("resume_rank", "mean"),
        hindsight_rank=("hindsight_rank", "mean"),
        gap=("gap", "mean"),
        hindsight_gap=("hindsight_gap", "mean"),
    )
    table = table[table["weeks_ranked"] >= MIN_WEEKS].astype(float).round(1)
    counts = ["weeks_ranked", "weeks_outside_resume_top_25"]
    return table.astype(dict.fromkeys(counts, int)).sort_values("gap", ascending=False)


def main() -> None:
    """Print one team's season, one week's top 25, or a comparison with the AP poll."""
    choice = " ".join(sys.argv[1:])
    polls = build_polls(load_raw("rankings", LAST_SEASON))
    weekly = weekly_rankings(*load_season(LAST_SEASON), polls)
    OUTPUT_DIR.mkdir(exist_ok=True)
    weekly.to_csv(OUTPUT_DIR / f"weekly_{LAST_SEASON}.csv", index=False)

    if choice.isdigit():
        table = weekly[weekly["week"] == int(choice)].head(25).set_index("overall_rank")
        table = table[["team", *[column for column in COLUMNS if column != "overall_rank"]]]
    elif choice:
        table = weekly[weekly["team"].str.lower() == choice.lower()].set_index("week")[COLUMNS]
    else:
        table = compare_with_ap(weekly)
    if table.empty:
        sys.exit(f"No rankings found for {choice!r}")
    print(f"{LAST_SEASON} {choice}")
    print(table.to_string())


if __name__ == "__main__":
    main()
