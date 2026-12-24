import numpy as np
import pandas as pd
import pytest

from cfp_audit.efficiency import FCS_TEAM
from cfp_audit.resume import HOME_EDGE, chance_of_at_least, resume_table, team_schedules

RATINGS = pd.Series({"A": 10.0, "B": 10.0, "Strong": 20.0, "Weak": -20.0, FCS_TEAM: -30.0})


def make_games(rows):
    """Build a games table from (home, away, home_margin, neutral) tuples."""
    games = pd.DataFrame(rows, columns=["home_team", "away_team", "home_margin", "neutral_site"])
    games["home_classification"] = "fbs"
    games["away_classification"] = "fbs"
    return games


def test_each_game_appears_from_both_sides():
    schedules = team_schedules(make_games([("A", "B", 7, False)])).set_index("team")
    assert schedules["won"].to_dict() == {"A": True, "B": False}
    assert schedules["edge"].to_dict() == {"A": HOME_EDGE, "B": -HOME_EDGE}


def test_neutral_games_have_no_edge():
    assert (team_schedules(make_games([("A", "B", 7, True)]))["edge"] == 0).all()


def test_fcs_teams_are_only_opponents_only():
    games = make_games([("A", "Tiny", 30, False)])
    games["away_classification"] = "fcs"
    schedules = team_schedules(games)
    assert schedules["team"].tolist() == ["A"]
    assert schedules["opponent"].tolist() == [FCS_TEAM]


def test_chance_of_at_least_matches_coin_flips():
    flips = np.array([0.5, 0.5])
    assert chance_of_at_least(0, flips) == pytest.approx(1)
    assert chance_of_at_least(1, flips) == pytest.approx(0.75)
    assert chance_of_at_least(2, flips) == pytest.approx(0.25)


def test_same_record_against_harder_schedule_ranks_higher():
    games = make_games([("A", "Strong", 1, True), ("B", "Weak", 1, True)])
    table = resume_table(games, RATINGS)
    assert table.loc["A", "resume_rank"] < table.loc["B", "resume_rank"]


def test_margin_of_victory_does_not_matter():
    close = resume_table(make_games([("A", "B", 1, True)]), RATINGS)
    blowout = resume_table(make_games([("A", "B", 50, True)]), RATINGS)
    pd.testing.assert_frame_equal(close, blowout)


def test_road_win_is_worth_more_than_home_win():
    games = make_games([("A", "Strong", 3, False), ("Strong", "B", -3, False)])
    table = resume_table(games, RATINGS)
    assert table.loc["B", "wins_above"] > table.loc["A", "wins_above"]
