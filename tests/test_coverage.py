from itertools import permutations

import numpy as np
import pandas as pd
import pytest

from cfp_audit.coverage import TrueSeason, coverage


class SameOrder:
    """Stands in for a random generator, but picks every game once, in order."""

    def integers(self, low, high, size):
        return np.arange(size)


@pytest.fixture
def season():
    """Five teams in one conference, each pair meeting home and away."""
    rng = np.random.default_rng(0)
    games = pd.DataFrame(permutations("ABCDS", 2), columns=["home_team", "away_team"])
    games["game_id"] = range(len(games))
    games[["home_classification", "away_classification"]] = "fbs"
    games[["home_conference", "away_conference"]] = "X"
    games["neutral_site"] = False
    games["home_margin"] = rng.integers(-20, 21, len(games))

    home = games.rename(columns={"home_team": "team", "away_team": "opponent"})
    away = games.rename(columns={"away_team": "team", "home_team": "opponent"})
    stats = pd.concat([home.assign(is_home=True), away.assign(is_home=False)])
    stats = stats[["game_id", "team", "opponent", "is_home", "neutral_site"]]
    stats = stats.assign(opponent_classification="fbs", off_plays=60)
    stats["off_success_rate"] = rng.normal(0.4, 0.05, len(stats))
    stats["off_explosiveness"] = rng.normal(1.2, 0.1, len(stats))
    return TrueSeason(games, stats.sample(frac=1, random_state=0))


def test_giving_each_game_its_own_error_recreates_the_real_season(season):
    games, stats = season.replay(SameOrder())
    assert games["home_margin"].tolist() == season.games["home_margin"].tolist()
    for column in ["off_success_rate", "off_explosiveness"]:
        assert stats[column].to_numpy() == pytest.approx(season.stats[column].to_numpy())


def test_random_replays_differ_but_keep_the_schedule(season):
    games, _ = season.replay(np.random.default_rng(1))
    assert games["home_team"].to_list() == season.games["home_team"].tolist()
    assert games["home_margin"].tolist() != season.games["home_margin"].tolist()


def test_correct_uncertainty_gives_80_percent_coverage():
    miss = np.random.default_rng(0).normal(0, 3, 20_000)
    held = coverage(pd.DataFrame({"miss": miss, "sd": 3.0}))
    assert held[1] == pytest.approx(0.8, abs=0.01)
    assert held.is_monotonic_increasing
