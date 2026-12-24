"""Rate how deserving each team's record is, given its schedule."""

import sys

import numpy as np
import pandas as pd
from scipy.stats import norm

from cfp_audit.data import LAST_SEASON, load_season
from cfp_audit.efficiency import FCS_TEAM
from cfp_audit.ratings import power_ratings

# Fitted on backtest predictions: with these, teams given a 75% chance of winning
# won about 75% of the time.
GAME_SD = 15.5  # how far results typically land from the predicted margin
HOME_EDGE = 2.5
BENCHMARK_SIZE = 12  # the benchmark is an average top-12 team


def team_schedules(games: pd.DataFrame) -> pd.DataFrame:
    """Return two rows per game, one from each team's point of view."""
    home = games["home_team"].where(games["home_classification"] == "fbs", FCS_TEAM)
    away = games["away_team"].where(games["away_classification"] == "fbs", FCS_TEAM)
    edge = np.where(games["neutral_site"], 0, HOME_EDGE)
    won = games["home_margin"] > 0
    sides = [
        pd.DataFrame({"team": home, "opponent": away, "edge": edge, "won": won}),
        pd.DataFrame({"team": away, "opponent": home, "edge": -edge, "won": ~won}),
    ]
    schedules = pd.concat(sides, ignore_index=True)
    return schedules[schedules["team"] != FCS_TEAM]


def chance_of_at_least(wins: int, chances: np.ndarray) -> float:
    """Return the chance of winning at least this many games.

    chances holds the chance of winning each game. The list of win totals starts
    at "0 wins, 100%" and is updated one game at a time.
    """
    totals = np.array([1.0])
    for chance in chances:
        totals = np.append(totals * (1 - chance), 0) + np.append(0, totals * chance)
    return float(totals[wins:].sum())


def resume_table(games: pd.DataFrame, ratings: pd.Series) -> pd.DataFrame:
    """Return each team's record and how hard it was to achieve, best first.

    Every team is replaced by the same benchmark: an average top-12 team.
    benchmark_chance is how often that team would do at least as well against the
    same schedule, so lower is more impressive. wins_above is actual wins minus the
    benchmark's expected wins. A win counts the same whatever the score.
    """
    benchmark = ratings.drop(FCS_TEAM, errors="ignore").nlargest(BENCHMARK_SIZE).mean()
    schedules = team_schedules(games)
    gap = benchmark - schedules["opponent"].map(ratings) + schedules["edge"]
    schedules["chance"] = norm.cdf(gap / GAME_SD)

    rows = {}
    for team, played in schedules.groupby("team"):
        wins = int(played["won"].sum())
        rows[team] = {
            "wins": wins,
            "losses": len(played) - wins,
            "benchmark_chance": chance_of_at_least(wins, played["chance"].to_numpy()),
            "wins_above": wins - played["chance"].sum(),
        }
    table = pd.DataFrame.from_dict(rows, orient="index")
    table = table.sort_values(["benchmark_chance", "wins_above"], ascending=[True, False])
    table["resume_rank"] = range(1, len(table) + 1)
    return table


def main() -> None:
    """Print the 15 most deserving regular-season teams for one season."""
    season = int(sys.argv[1]) if len(sys.argv) > 1 else LAST_SEASON
    games, stats = load_season(season)
    games = games[games["season_type"] == "regular"]
    ratings = power_ratings(games, stats[stats["season_type"] == "regular"])
    table = resume_table(games, ratings)
    table["power_rank"] = ratings.drop(FCS_TEAM).rank(ascending=False).astype(int)
    print(f"{season} regular season")
    print(table.head(15).round(3).to_string())


if __name__ == "__main__":
    main()
