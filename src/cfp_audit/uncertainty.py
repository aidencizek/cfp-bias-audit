"""Measure how sure we can be about each team's power rating."""

import sys

import numpy as np
import pandas as pd

from cfp_audit.data import LAST_SEASON, load_season
from cfp_audit.efficiency import FCS_TEAM
from cfp_audit.ratings import power_ratings

# Resampling alone gives ranges that are too narrow, partly because ratings are
# pulled toward average. In simulated seasons with known true ratings, widening
# them by this much made 80% ranges contain the truth about 80% of the time.
WIDEN = 1.25


def simulate_ratings(
    games: pd.DataFrame, team_games: pd.DataFrame, draws: int = 300, seed: int = 0
) -> pd.DataFrame:
    """Return plausible ratings: one row per FBS team, one column per draw.

    Each draw rebuilds the season by picking games at random with repeats, then
    rates every team again. Teams whose rating swings a lot are less certain. Each
    team's draws are centered on its actual rating.
    """
    rng = np.random.default_rng(seed)
    actual = power_ratings(games, team_games)
    games_by_id = games.set_index("game_id")
    stats_by_id = team_games[team_games["game_id"].isin(games["game_id"])].set_index("game_id")

    results = {}
    for draw in range(draws):
        picked = pd.Index(rng.choice(games_by_id.index, len(games_by_id)), name="game_id")
        picked_stats = stats_by_id.join(picked.value_counts().rename("times"), how="inner")
        picked_stats = picked_stats.loc[picked_stats.index.repeat(picked_stats.pop("times"))]
        results[draw] = power_ratings(games_by_id.loc[picked], picked_stats)

    drawn = pd.DataFrame(results).reindex(actual.index)
    swings = drawn.sub(drawn.mean(axis=1), axis=0).fillna(0)
    return swings.mul(WIDEN).add(actual, axis=0).drop(FCS_TEAM, errors="ignore")


def summarize(simulated: pd.DataFrame) -> pd.DataFrame:
    """Return each team's rating with 80% ranges for its rating and its rank."""
    ranks = simulated.rank(ascending=False)
    table = pd.DataFrame(
        {
            "rating": simulated.mean(axis=1),
            "low": simulated.quantile(0.1, axis=1),
            "high": simulated.quantile(0.9, axis=1),
            "best_rank": ranks.quantile(0.1, axis=1).round().astype(int),
            "worst_rank": ranks.quantile(0.9, axis=1).round().astype(int),
        }
    )
    return table.sort_values("rating", ascending=False)


def chance_better(simulated: pd.DataFrame, team: str, other: str) -> float:
    """Return the chance that team is truly stronger than other."""
    return float((simulated.loc[team] > simulated.loc[other]).mean())


def main() -> None:
    """Print the top 15 regular-season ratings, with ranges, for one season."""
    season = int(sys.argv[1]) if len(sys.argv) > 1 else LAST_SEASON
    games, stats = load_season(season)
    simulated = simulate_ratings(
        games[games["season_type"] == "regular"], stats[stats["season_type"] == "regular"]
    )
    table = summarize(simulated).head(15)
    leader = table.index[0]
    table["leader_better"] = [chance_better(simulated, leader, team) for team in table.index]
    print(f"{season} regular season (leader: {leader})")
    print(table.round(2).to_string())


if __name__ == "__main__":
    main()
