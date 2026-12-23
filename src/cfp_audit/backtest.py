"""Test the power rating on games it has not seen, and fit its weights."""

import numpy as np
import pandas as pd

from cfp_audit.data import FIRST_SEASON, LAST_SEASON, load_season
from cfp_audit.ratings import WEIGHTS, team_features

FIRST_WEEK = 5  # earlier weeks have too few games to rate teams

VERSIONS = {
    "Home field only": [],
    "Margin only": ["margin"],
    "Efficiency only": ["success_rate", "explosiveness"],
    "Both": list(WEIGHTS),
}


def season_matchups(games: pd.DataFrame, team_games: pd.DataFrame) -> pd.DataFrame:
    """Return one row per FBS game, described only by what was known beforehand.

    Each week's games are paired with ratings built from earlier weeks. Feature
    columns are the home team's rating minus the away team's.
    """
    games = games[games["season_type"] == "regular"]
    team_games = team_games[team_games["season_type"] == "regular"]
    both_fbs = (games["home_classification"] == "fbs") & (games["away_classification"] == "fbs")

    weeks = []
    for week in range(FIRST_WEEK, games["week"].max() + 1):
        upcoming = games[both_fbs & (games["week"] == week)]
        features = team_features(games[games["week"] < week], team_games[team_games["week"] < week])
        home = features.reindex(upcoming["home_team"]).fillna(0).to_numpy()
        away = features.reindex(upcoming["away_team"]).fillna(0).to_numpy()
        matchups = pd.DataFrame(home - away, columns=features.columns)
        matchups["home_edge"] = (~upcoming["neutral_site"]).to_numpy(dtype=float)
        matchups["home_margin"] = upcoming["home_margin"].to_numpy(dtype=float)
        matchups["season"] = upcoming["season"].to_numpy()
        weeks.append(matchups)
    return pd.concat(weeks, ignore_index=True)


def fit_weights(matchups: pd.DataFrame, features: list[str]) -> pd.Series:
    """Return the weights that best predict home margin by least squares."""
    columns = ["home_edge", *features]
    weights = np.linalg.lstsq(matchups[columns].to_numpy(), matchups["home_margin"].to_numpy())[0]
    return pd.Series(weights, index=columns)


def predict(matchups: pd.DataFrame, features: list[str]) -> pd.Series:
    """Predict each season's margins with weights fitted on the other seasons."""
    predictions = pd.Series(0.0, index=matchups.index)
    for season in matchups["season"].unique():
        held_out = matchups["season"] == season
        weights = fit_weights(matchups[~held_out], features)
        predictions[held_out] = matchups.loc[held_out, weights.index] @ weights
    return predictions


def compare_versions(matchups: pd.DataFrame) -> pd.DataFrame:
    """Return average miss, winners picked and seasons where "Both" did better."""
    actual = matchups["home_margin"]
    predictions = {name: predict(matchups, cols) for name, cols in VERSIONS.items()}
    misses = pd.DataFrame({name: (actual - p).abs() for name, p in predictions.items()})
    by_season = misses.groupby(matchups["season"]).mean()
    return pd.DataFrame(
        {
            "avg_miss": misses.mean(),
            "winners": {name: ((p > 0) == (actual > 0)).mean() for name, p in predictions.items()},
            "seasons_both_wins": by_season.gt(by_season["Both"], axis=0).sum(),
        }
    )


def main() -> None:
    """Backtest every season, then print the comparison and the fitted weights."""
    seasons = range(FIRST_SEASON, LAST_SEASON + 1)
    matchups = pd.concat([season_matchups(*load_season(s)) for s in seasons], ignore_index=True)
    print(f"{len(matchups)} games\n")
    print(compare_versions(matchups).round(3), "\n")
    print(fit_weights(matchups, list(WEIGHTS)).round(2).to_string())


if __name__ == "__main__":
    main()
