"""Combine scoring margin and efficiency into one power rating, in points."""

import numpy as np
import pandas as pd

from cfp_audit.efficiency import FCS_TEAM, SHRINK, adjust_stat

MARGIN_CAP = 28  # winning by more than this earns nothing extra
MARGIN_SHRINK = 2

# Points per unit of each rating, fitted to predict games the ratings had not
# seen (2014-2026, week 5 on). EPA is left out because it added no accuracy.
WEIGHTS = {"margin": 0.77, "success_rate": 71, "explosiveness": 16}


def margin_ratings(
    games: pd.DataFrame, shrink: float = MARGIN_SHRINK, cap: int = MARGIN_CAP
) -> pd.Series:
    """Rate teams by scoring margin, adjusted for opponent and home field.

    Each game is modeled as:
        home margin = home rating - away rating + home edge + noise
    """
    home = games["home_team"].where(games["home_classification"] == "fbs", FCS_TEAM)
    away = games["away_team"].where(games["away_classification"] == "fbs", FCS_TEAM)
    teams = pd.Index(sorted(set(home) | set(away)), name="team")
    rows = np.arange(len(games))

    # Columns: one rating per team, then the home edge
    X = np.zeros((len(games), len(teams) + 1))
    X[rows, teams.get_indexer(home)] = 1
    X[rows, teams.get_indexer(away)] = -1
    X[:, -1] = ~games["neutral_site"]
    y = games["home_margin"].clip(-cap, cap)

    penalty = np.sqrt(shrink) * np.eye(len(teams), len(teams) + 1)
    coefs = np.linalg.lstsq(np.vstack([X, penalty]), np.append(y, np.zeros(len(teams))))[0]
    return pd.Series(coefs[:-1], index=teams)


def team_features(games: pd.DataFrame, team_games: pd.DataFrame) -> pd.DataFrame:
    """Return one row per team with every input to the power rating.

    Efficiency columns are offense plus defense, so higher is better.
    """
    features = {"margin": margin_ratings(games)}
    for stat in ["success_rate", "explosiveness"]:
        adjusted = adjust_stat(team_games, stat, SHRINK[stat])
        features[stat] = adjusted[f"off_{stat}"] + adjusted[f"def_{stat}"]
    return pd.DataFrame(features).fillna(0)


def power_ratings(games: pd.DataFrame, team_games: pd.DataFrame) -> pd.Series:
    """Return each team's rating: points better than an average FBS team."""
    features = team_features(games, team_games)
    ratings = (features * pd.Series(WEIGHTS)).sum(axis=1)
    fbs_average = ratings.drop(FCS_TEAM, errors="ignore").mean()
    return (ratings - fbs_average).sort_values(ascending=False).rename("rating")
