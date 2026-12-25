import pandas as pd
import pytest

from cfp_audit.ratings import power_ratings
from cfp_audit.uncertainty import chance_better, simulate_ratings, summarize


@pytest.fixture
def season():
    """A small season: A beats everyone, and every pair meets three times."""
    games, stats = [], []
    strength = {"A": 14, "B": 3, "C": 0, "D": -10}
    pairs = [(h, a) for h in strength for a in strength if h < a] * 3
    for game_id, (home, away) in enumerate(pairs):
        noise = [-4, 1, 3][game_id % 3]
        games.append((game_id, home, away, strength[home] - strength[away] + noise))
        stats.append((game_id, home, away, 0.42 + strength[home] / 200))
        stats.append((game_id, away, home, 0.42 + strength[away] / 200))
    games = pd.DataFrame(games, columns=["game_id", "home_team", "away_team", "home_margin"])
    stats = pd.DataFrame(stats, columns=["game_id", "team", "opponent", "off_success_rate"])
    games[["home_classification", "away_classification"]] = "fbs"
    games[["home_conference", "away_conference"]] = "X"
    games["neutral_site"] = True
    games["neutral_site"] = True
    stats["off_explosiveness"] = 1.2
    stats["off_plays"] = 60
    stats["opponent_classification"] = "fbs"
    stats["is_home"] = False
    stats["neutral_site"] = True
    return games, stats


def test_draws_are_centered_on_the_actual_rating(season):
    simulated = simulate_ratings(*season, draws=20)
    actual = power_ratings(*season)
    pd.testing.assert_series_equal(
        simulated.mean(axis=1), actual, check_names=False, check_exact=False
    )


def test_same_seed_gives_same_draws(season):
    first = simulate_ratings(*season, draws=5, seed=1)
    pd.testing.assert_frame_equal(first, simulate_ratings(*season, draws=5, seed=1))


def test_draws_differ_from_each_other(season):
    assert simulate_ratings(*season, draws=20).std(axis=1).min() > 0


def test_summary_is_sorted_with_rating_inside_range():
    simulated = pd.DataFrame({0: [1.0, 9.0], 1: [2.0, 10.0], 2: [3.0, 11.0]}, index=["B", "A"])
    table = summarize(simulated)
    assert table.index.tolist() == ["A", "B"]
    assert (table["low"] < table["rating"]).all()
    assert (table["rating"] < table["high"]).all()
    assert table["best_rank"].tolist() == [1, 2]


def test_chance_better_counts_draws():
    simulated = pd.DataFrame([[5, 5, 5, 0], [1, 2, 3, 4]], index=["A", "B"])
    assert chance_better(simulated, "A", "B") == 0.75
    assert chance_better(simulated, "B", "A") == 0.25
