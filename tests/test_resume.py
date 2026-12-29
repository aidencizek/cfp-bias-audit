import numpy as np
import pandas as pd
import pytest

from cfp_audit.efficiency import FCS_TEAM
from cfp_audit.resume import (
    HOME_EDGE,
    break_ties,
    chance_of_at_least,
    loss_penalty,
    resume_table,
    team_schedules,
    win_chance,
)

RATINGS = pd.Series({"A": 10.0, "B": 10.0, "Strong": 20.0, "Weak": -20.0, FCS_TEAM: -30.0})


def make_games(rows):
    """Build a games table from (home, away, home_margin, neutral) tuples."""
    games = pd.DataFrame(rows, columns=["home_team", "away_team", "home_margin", "neutral_site"])
    games["home_classification"] = "fbs"
    games["away_classification"] = "fbs"
    games["title_game"] = False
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


def penalty(*losses):
    """Return the cost of (benchmark chance, margin) losses."""
    chances, margins = zip(*losses, strict=True)
    return loss_penalty(pd.Series(chances), pd.Series(margins))


def test_losing_to_a_weak_team_costs_more():
    assert penalty((0.9, -7)) > 3 * penalty((0.5, -7))


def test_blowout_losses_cost_more_up_to_a_limit():
    assert penalty((0.5, -28)) > penalty((0.5, -1))
    assert penalty((0.5, -50)) == penalty((0.5, -28))


def test_easy_wins_never_hurt():
    one = resume_table(make_games([("A", "Strong", 1, True)]), RATINGS)
    two = resume_table(make_games([("A", "Strong", 1, True), ("A", "Weak", 1, True)]), RATINGS)
    assert two.loc["A", "score"] >= one.loc["A", "score"]


def test_same_record_against_harder_schedule_ranks_higher():
    games = make_games([("A", "Strong", 1, True), ("B", "Weak", 1, True)])
    table = resume_table(games, RATINGS)
    assert table.loc["A", "resume_rank"] < table.loc["B", "resume_rank"]


def test_margin_of_victory_does_not_matter():
    close = resume_table(make_games([("A", "B", 1, True)]), RATINGS)
    blowout = resume_table(make_games([("A", "B", 50, True)]), RATINGS)
    assert close.loc["A", "score"] == blowout.loc["A", "score"]


def test_road_win_is_worth_more_than_home_win():
    games = make_games([("A", "Strong", 3, False), ("Strong", "B", -3, False)])
    table = resume_table(games, RATINGS)
    assert table.loc["B", "score"] > table.loc["A", "score"]


def test_each_loss_costs_more_than_the_last():
    one, two, three = (penalty(*[(0.5, -7)] * losses) for losses in [1, 2, 3])
    assert three - two > two - one > one


def test_title_game_loss_costs_half():
    games = make_games([("A", "Strong", -7, True)])
    full = resume_table(games, RATINGS).loc["A", "score"]
    half = resume_table(games.assign(title_game=True), RATINGS).loc["A", "score"]
    assert half == pytest.approx(full / 2)


def tied_table(gap):
    """B beat A, but A's score is higher by gap."""
    table = pd.DataFrame({"score": [gap, 0.0]}, index=["A", "B"])
    return break_ties(table, team_schedules(make_games([("B", "A", 3, True)])))


def test_head_to_head_only_settles_near_ties():
    assert tied_table(0.1).index.tolist() == ["B", "A"]
    assert tied_table(1.0).index.tolist() == ["A", "B"]


def test_win_chances_are_even_for_equals_and_add_to_one():
    assert win_chance(10, 10) == 0.5
    assert win_chance(20, 10) > 0.7
    assert win_chance(20, 10) + win_chance(10, 20) == pytest.approx(1)
