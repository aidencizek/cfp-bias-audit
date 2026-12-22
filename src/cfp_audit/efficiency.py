"""Adjust each team's efficiency stats for opponent and home field."""

import numpy as np
import pandas as pd

FCS_TEAM = "FCS"  # every FCS opponent is treated as one team

# How strongly to pull each stat toward average, in games. Chosen by which values
# best predicted held-out games. Noisier stats need more.
SHRINK = {
    "epa": 4,
    "success_rate": 2,
    "explosiveness": 16,
    "rush_epa": 6,
    "pass_epa": 8,
}


def pool_fcs(team_games: pd.DataFrame) -> pd.DataFrame:
    """Rename every FCS team to FCS_TEAM.

    Most FCS teams play one FBS opponent a season, too few games to rate on
    their own.
    """
    is_fcs = team_games["opponent_classification"] != "fbs"
    fcs_teams = team_games.loc[is_fcs, "opponent"].unique()
    pooled = team_games.copy()
    for col in ["team", "opponent"]:
        pooled[col] = pooled[col].mask(pooled[col].isin(fcs_teams), FCS_TEAM)
    return pooled


def adjust_stat(team_games: pd.DataFrame, stat: str, shrink: float) -> pd.DataFrame:
    """Return each team's opponent-adjusted offense and defense for one stat.

    Each offensive performance is modeled as:
        average + team's offense - opponent's defense + home edge + noise

    All teams are fitted at once, so beating a strong defense counts for more.
    Both ratings are measured from the season average, and higher is better for
    both. Games count in proportion to their plays. shrink adds that many average
    games to each rating, pulling every team equally toward 0.
    """
    games = pool_fcs(team_games)
    teams = pd.Index(sorted(set(games["team"]) | set(games["opponent"])))
    n_games, n_teams = len(games), len(teams)
    rows = np.arange(n_games)

    # Columns: one offense per team, one defense per team, home edge, average
    X = np.zeros((n_games, 2 * n_teams + 2))
    X[rows, teams.get_indexer(games["team"])] = 1
    X[rows, n_teams + teams.get_indexer(games["opponent"])] = -1
    X[:, -2] = np.where(games["neutral_site"], 0, np.where(games["is_home"], 1, -1))
    X[:, -1] = 1
    y = games[f"off_{stat}"].to_numpy(dtype=float)

    weight = np.sqrt(games["off_plays"] / games["off_plays"].mean()).to_numpy()
    penalty = np.sqrt(shrink) * np.eye(2 * n_teams, 2 * n_teams + 2)
    coefs = np.linalg.lstsq(
        np.vstack([X * weight[:, None], penalty]),
        np.append(y * weight, np.zeros(2 * n_teams)),
    )[0]

    return pd.DataFrame(
        {f"off_{stat}": coefs[:n_teams], f"def_{stat}": coefs[n_teams : 2 * n_teams]},
        index=teams.rename("team"),
    )


def adjust_all(team_games: pd.DataFrame) -> pd.DataFrame:
    """Return one row per team with every stat adjusted, offense and defense."""
    return pd.concat(
        [adjust_stat(team_games, stat, shrink) for stat, shrink in SHRINK.items()], axis=1
    )
