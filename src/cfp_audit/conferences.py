"""Rank conferences by the strength of their teams, with uncertainty ranges."""

import sys

import pandas as pd

from cfp_audit.data import LAST_SEASON, load_season
from cfp_audit.efficiency import team_conferences
from cfp_audit.uncertainty import WIDEN, simulate_ratings

GROUP_SIZE = 3  # how many teams count as a conference's top and bottom
# Conference averages are less certain than resampling suggests, because leagues play
# each other so little. In simulated seasons they needed wider ranges than teams do.
CONFERENCE_WIDEN = 1.4


def nonconference_records(games: pd.DataFrame) -> pd.DataFrame:
    """Return each conference's wins and losses against other FBS teams."""
    both_fbs = (games["home_classification"] == "fbs") & (games["away_classification"] == "fbs")
    games = games[both_fbs & (games["home_conference"] != games["away_conference"])]
    home_won = games["home_margin"] > 0
    winners = games["home_conference"].where(home_won, games["away_conference"])
    losers = games["away_conference"].where(home_won, games["home_conference"])
    records = {"nc_wins": winners.value_counts(), "nc_losses": losers.value_counts()}
    return pd.DataFrame(records).fillna(0).astype(int)


def conference_table(simulated: pd.DataFrame, conferences: pd.Series) -> pd.DataFrame:
    """Rank conferences by average team rating.

    low and high are the 80% range for the average. best_rank and worst_rank are
    the 80% range for the conference's rank. top and bottom average the best and
    worst GROUP_SIZE teams, which separates deep conferences from top-heavy ones.
    """
    simulated = simulated.loc[simulated.index.intersection(conferences.index)]
    averages = simulated.groupby(conferences).mean()
    center = averages.mean(axis=1)
    averages = averages.sub(center, axis=0).mul(CONFERENCE_WIDEN / WIDEN).add(center, axis=0)
    ranks = averages.rank(ascending=False)
    by_conference = simulated.mean(axis=1).groupby(conferences)
    table = pd.DataFrame(
        {
            "teams": by_conference.size(),
            "average": center,
            "low": averages.quantile(0.1, axis=1),
            "high": averages.quantile(0.9, axis=1),
            "best_rank": ranks.quantile(0.1, axis=1).round().astype(int),
            "worst_rank": ranks.quantile(0.9, axis=1).round().astype(int),
            "top": by_conference.apply(lambda r: r.nlargest(GROUP_SIZE).mean()),
            "median": by_conference.median(),
            "bottom": by_conference.apply(lambda r: r.nsmallest(GROUP_SIZE).mean()),
        }
    )
    return table.sort_values("average", ascending=False)


def season_conferences(season: int, playoff: bool = False) -> pd.DataFrame:
    """Return one season's conference rankings, counting playoff games if asked."""
    games, stats = load_season(season)
    season_types = ["regular", "playoff"] if playoff else ["regular"]
    games = games[games["season_type"].isin(season_types)]
    simulated = simulate_ratings(games, stats[stats["season_type"].isin(season_types)])
    table = conference_table(simulated, team_conferences(games))
    return table.join(nonconference_records(games)).rename_axis("conference")


def main() -> None:
    """Print one season's conference rankings. Add "playoff" to count playoff games."""
    season = int(sys.argv[1]) if len(sys.argv) > 1 else LAST_SEASON
    playoff = "playoff" in sys.argv[2:]
    print(f"{season}: {'regular + playoff' if playoff else 'regular'}")
    print(season_conferences(season, playoff).round(1).to_string())


if __name__ == "__main__":
    main()
