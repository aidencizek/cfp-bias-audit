"""Combine scoring margin and efficiency into one power rating, in points."""

import numpy as np
import pandas as pd

from cfp_audit.efficiency import FCS_TEAM, SHRINK, adjust_stat, rating_parts, team_conferences

MARGIN_CAP = 28  # winning by more than this earns nothing extra
WIN_BONUS = 7  # points added for winning, so a close win beats a close loss
MARGIN_SHRINK = 2

# Points per unit of each rating, fitted to predict games the ratings had not
# seen (2014-2026, week 5 on). EPA is left out because it added no accuracy.
WEIGHTS = {"margin": 0.56, "success_rate": 73, "explosiveness": 15}


def margin_ratings(
    games: pd.DataFrame,
    shrink: float = MARGIN_SHRINK,
    cap: int = MARGIN_CAP,
    win_bonus: float = WIN_BONUS,
) -> pd.Series:
    """Rate teams by scoring margin, adjusted for opponent and home field.

    Each game is modeled as:
        home margin = home rating - away rating + home edge + noise

    The winner first gets win_bonus extra points.
    """
    home = games["home_team"].where(games["home_classification"] == "fbs", FCS_TEAM)
    away = games["away_team"].where(games["away_classification"] == "fbs", FCS_TEAM)
    teams = pd.Index(sorted(set(home) | set(away)), name="team")
    parts, shrinks = rating_parts(teams, team_conferences(games), shrink)

    # Columns: rating parts, then the home edge
    matchups = parts[teams.get_indexer(home)] - parts[teams.get_indexer(away)]
    X = np.column_stack([matchups, ~games["neutral_site"]])
    margin = games["home_margin"].clip(-cap, cap)
    y = margin + win_bonus * np.sign(margin)

    penalty = np.diag(np.sqrt(np.append(shrinks, 0)))
    coefs = np.linalg.lstsq(np.vstack([X, penalty]), np.append(y, np.zeros(len(penalty))))[0]
    return pd.Series(parts @ coefs[:-1], index=teams)


def team_features(games: pd.DataFrame, team_games: pd.DataFrame) -> pd.DataFrame:
    """Return one row per team with every input to the power rating.

    Efficiency columns are offense plus defense, so higher is better.
    """
    features = {"margin": margin_ratings(games)}
    conferences = team_conferences(games)
    for stat in ["success_rate", "explosiveness"]:
        adjusted = adjust_stat(team_games, stat, SHRINK[stat], conferences)
        features[stat] = adjusted[f"off_{stat}"] + adjusted[f"def_{stat}"]
    return pd.DataFrame(features).fillna(0)


def power_ratings(games: pd.DataFrame, team_games: pd.DataFrame) -> pd.Series:
    """Return each team's rating: points better than an average FBS team."""
    features = team_features(games, team_games)
    ratings = (features * pd.Series(WEIGHTS)).sum(axis=1)
    fbs_average = ratings.drop(FCS_TEAM, errors="ignore").mean()
    return (ratings - fbs_average).sort_values(ascending=False).rename("rating")
