import numpy as np
import pandas as pd
import pytest

from cfp_audit import backtest
from cfp_audit.backtest import compare_versions, fit_weights, predict, season_matchups


def make_matchups(seasons=(2024, 2025), games=200):
    """Fake matchups where home margin is exactly 3 + margin + 50 * success rate."""
    rng = np.random.default_rng(0)
    matchups = pd.DataFrame(
        {
            "margin": rng.normal(0, 10, games),
            "success_rate": rng.normal(0, 0.1, games),
            "explosiveness": rng.normal(0, 0.1, games),
            "home_edge": 1.0,
            "season": np.resize(seasons, games),
        }
    )
    matchups["home_margin"] = 3 + matchups["margin"] + 50 * matchups["success_rate"]
    return matchups


def test_fit_recovers_known_weights():
    weights = fit_weights(make_matchups(), ["margin", "success_rate"])
    assert weights.to_dict() == pytest.approx({"home_edge": 3, "margin": 1, "success_rate": 50})


def test_predictions_ignore_the_season_being_tested():
    matchups = make_matchups()
    changed = matchups.copy()
    changed.loc[changed["season"] == 2025, "home_margin"] = 999
    in_2025 = matchups["season"] == 2025
    before = predict(matchups, ["margin"])[in_2025]
    after = predict(changed, ["margin"])[in_2025]
    pd.testing.assert_series_equal(before, after)


def test_better_inputs_score_better():
    table = compare_versions(make_matchups())
    assert table["avg_miss"].idxmin() == "Both"
    assert table.loc["Margin only", "seasons_both_wins"] == 2


def test_ratings_only_use_earlier_weeks(monkeypatch):
    seen = []

    def fake_features(games, team_games):
        seen.append((games["week"].max(), team_games["week"].max()))
        return pd.DataFrame({"margin": {"A": 5.0, "B": 2.0}})

    monkeypatch.setattr(backtest, "team_features", fake_features)
    weeks = range(1, 7)
    games = pd.DataFrame(
        {
            "week": weeks,
            "season": 2025,
            "season_type": "regular",
            "home_team": "A",
            "away_team": "B",
            "home_classification": "fbs",
            "away_classification": "fbs",
            "neutral_site": False,
            "home_margin": 7,
        }
    )
    matchups = season_matchups(games, pd.DataFrame({"week": weeks, "season_type": "regular"}))
    assert seen == [(4, 4), (5, 5)]
    assert matchups["margin"].tolist() == [3.0, 3.0]
