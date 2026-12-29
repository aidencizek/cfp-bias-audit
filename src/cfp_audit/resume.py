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
# How much losses hurt. These are judgements about fairness, not fitted to data.
BLOWOUT_LOSS = 28  # losing by this much or more gets the full extra penalty
BLOWOUT_EXTRA = 0.5  # that penalty: 50% more
EXTRA_PER_LOSS = 0.25  # added to the second loss, twice that to the third, and so on
TITLE_LOSS = 0.5  # losing a conference title game counts as half a loss
NEARLY_TIED = 0.25  # scores this close are settled by who won the game between them


def win_chance(rating: float, opponent: float) -> float:
    """Return a team's chance of beating an opponent at a neutral site."""
    return float(norm.cdf((rating - opponent) / GAME_SD))


def team_schedules(games: pd.DataFrame) -> pd.DataFrame:
    """Return two rows per game, one from each team's point of view."""
    home = games["home_team"].where(games["home_classification"] == "fbs", FCS_TEAM)
    away = games["away_team"].where(games["away_classification"] == "fbs", FCS_TEAM)
    edge = np.where(games["neutral_site"], 0, HOME_EDGE)
    margin = games["home_margin"]
    sides = [
        pd.DataFrame({"team": home, "opponent": away, "edge": edge, "margin": margin}),
        pd.DataFrame({"team": away, "opponent": home, "edge": -edge, "margin": -margin}),
    ]
    schedules = pd.concat(
        [side.assign(title_game=games["title_game"]) for side in sides], ignore_index=True
    )
    schedules["won"] = schedules["margin"] > 0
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


def loss_penalty(chances: pd.Series, margins: pd.Series) -> float:
    """Return the total cost of a team's losses.

    chances holds the benchmark's chance of winning each lost game. Squaring it
    makes losing to a weak team far worse than losing to a strong one. Bigger
    losses cost more. Each loss after the first also adds a growing flat amount,
    whoever it was to, so losses add up even against great teams.
    """
    blowout = (-margins).clip(upper=BLOWOUT_LOSS) / BLOWOUT_LOSS
    costs = 2 * chances**2 * (1 + BLOWOUT_EXTRA * blowout)
    return float(costs.sum() + EXTRA_PER_LOSS * np.arange(len(costs)).sum())


def total_penalty(losses: pd.DataFrame) -> float:
    """Return the cost of a team's losses, counting a title game loss as TITLE_LOSS of one.

    Only good teams reach a title game, and those that stay home risk nothing.
    """
    others = losses[~losses["title_game"]]
    without = loss_penalty(others["chance"], others["margin"])
    return without + TITLE_LOSS * (loss_penalty(losses["chance"], losses["margin"]) - without)


def break_ties(table: pd.DataFrame, schedules: pd.DataFrame) -> pd.DataFrame:
    """Move a team above the one just ahead if it beat them and they are nearly tied."""
    wins = schedules[schedules["won"]].groupby(["team", "opponent"]).size()
    order = list(table.index)
    for i in range(len(order) - 1):
        ahead, behind = order[i], order[i + 1]
        beat_them = wins.get((behind, ahead), 0) > wins.get((ahead, behind), 0)
        if beat_them and table.loc[ahead, "score"] - table.loc[behind, "score"] <= NEARLY_TIED:
            order[i], order[i + 1] = behind, ahead
    return table.loc[order]


def resume_table(games: pd.DataFrame, ratings: pd.Series) -> pd.DataFrame:
    """Return each team's record and what it earned, best first.

    Every game is judged by the chance that a benchmark, an average top-12 team,
    would have won it. A win earns more the lower that chance, and never costs anything,
    whatever the score. Losses cost total_penalty, and break_ties settles near ties.
    benchmark_chance is how often the benchmark would do at least as well overall, a
    second opinion for the audit.
    """
    benchmark = ratings.drop(FCS_TEAM, errors="ignore").nlargest(BENCHMARK_SIZE).mean()
    schedules = team_schedules(games)
    gap = benchmark - schedules["opponent"].map(ratings) + schedules["edge"]
    schedules["chance"] = norm.cdf(gap / GAME_SD)

    rows = {}
    for team, played in schedules.groupby("team"):
        wins, losses = played[played["won"]], played[~played["won"]]
        earned = float((1 - wins["chance"]).sum())
        rows[team] = {
            "wins": len(wins),
            "losses": len(losses),
            "counted_losses": len(losses) - (1 - TITLE_LOSS) * losses["title_game"].sum(),
            "benchmark_chance": chance_of_at_least(len(wins), played["chance"].to_numpy()),
            "score": earned - total_penalty(losses),
        }
    table = pd.DataFrame.from_dict(rows, orient="index").sort_values("score", ascending=False)
    table = break_ties(table, schedules)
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
