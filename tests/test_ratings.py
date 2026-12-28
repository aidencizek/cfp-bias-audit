import pandas as pd
import pytest

from cfp_audit.efficiency import FCS_TEAM
from cfp_audit.ratings import WEIGHTS, margin_ratings, power_ratings, team_features


def make_games(rows):
    """Build a games table from (home, away, home_margin, neutral) tuples."""
    games = pd.DataFrame(rows, columns=["home_team", "away_team", "home_margin", "neutral_site"])
    games["home_classification"] = "fbs"
    games["away_classification"] = "fbs"
    games[["home_conference", "away_conference"]] = "X"
    return games


def make_team_games(rows):
    """Build neutral-site team games from (team, opponent, stat value) tuples."""
    games = pd.DataFrame(rows, columns=["team", "opponent", "off_success_rate"])
    games["off_explosiveness"] = games["off_success_rate"]
    games["off_plays"] = 60
    games["is_home"] = False
    games["neutral_site"] = True
    games["opponent_classification"] = "fbs"
    return games


def test_margin_accounts_for_opponent():
    games = make_games([("A", "B", 7, True), ("B", "C", 7, True), ("D", "C", 7, True)])
    ratings = margin_ratings(games, shrink=0.01)
    assert ratings["A"] > ratings["D"]


def test_home_edge_is_separated_from_team_strength():
    games = make_games([("A", "B", 10, False), ("B", "A", 4, False)])
    ratings = margin_ratings(games, shrink=0.01)
    assert ratings["A"] - ratings["B"] == pytest.approx(3, abs=0.1)


def test_blowouts_are_capped():
    blowout = margin_ratings(make_games([("A", "B", 70, True)]))
    at_cap = margin_ratings(make_games([("A", "B", 28, True)]))
    assert blowout["A"] == pytest.approx(at_cap["A"])


def test_one_point_win_is_worth_much_more_than_one_point_loss():
    games = make_games([("A", "X", 1, True), ("B", "X", -1, True)])
    with_bonus = margin_ratings(games)
    without = margin_ratings(games, win_bonus=0)
    assert with_bonus["A"] - with_bonus["B"] == pytest.approx(8 * (without["A"] - without["B"]))


def test_fcs_teams_are_pooled():
    games = make_games([("A", "Tiny", 30, False), ("B", "Small", 40, False)])
    games["away_classification"] = "fcs"
    assert margin_ratings(games).index.tolist() == ["A", "B", FCS_TEAM]


def test_features_match_the_weights():
    games = make_games([("A", "B", 7, True)])
    features = team_features(games, make_team_games([("A", "B", 0.5), ("B", "A", 0.4)]))
    assert features.columns.tolist() == list(WEIGHTS)


def test_team_without_stats_still_gets_a_rating():
    games = make_games([("A", "B", 7, True), ("A", "C", 7, True)])
    ratings = power_ratings(games, make_team_games([("A", "B", 0.5), ("B", "A", 0.4)]))
    assert ratings.notna().all()
    assert "C" in ratings.index


def test_efficiency_separates_teams_with_equal_margins():
    games = make_games([("A", "B", 0, True)])
    ratings = power_ratings(games, make_team_games([("A", "B", 0.5), ("B", "A", 0.4)]))
    assert ratings["A"] > ratings["B"]


def test_average_fbs_team_is_zero():
    games = make_games([("A", "B", 7, True), ("A", "Tiny", 28, True)])
    games.loc[1, "away_classification"] = "fcs"
    ratings = power_ratings(games, make_team_games([("A", "B", 0.5), ("B", "A", 0.4)]))
    assert ratings.drop(FCS_TEAM).mean() == pytest.approx(0)
