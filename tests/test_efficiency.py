import pandas as pd
import pytest

from cfp_audit.efficiency import FCS_TEAM, SHRINK, adjust_all, adjust_stat, pool_fcs


def make_team_games(rows):
    """Build team games from (team, opponent, venue, epa) tuples.

    venue is "home", "away", or "neutral", from the team's point of view.
    """
    games = pd.DataFrame(rows, columns=["team", "opponent", "venue", "off_epa"])
    games["is_home"] = games["venue"] == "home"
    games["neutral_site"] = games["venue"] == "neutral"
    games["opponent_classification"] = "fbs"
    games["off_plays"] = 60
    for stat in SHRINK:
        games[f"off_{stat}"] = games["off_epa"]
    return games


def test_fcs_teams_are_pooled_on_both_sides():
    games = make_team_games([("A", "Tiny", "home", 0.5), ("Tiny", "A", "away", -0.2)])
    games["opponent_classification"] = ["fcs", "fbs"]
    pooled = pool_fcs(games)
    assert pooled["team"].tolist() == ["A", FCS_TEAM]
    assert pooled["opponent"].tolist() == [FCS_TEAM, "A"]


def test_same_output_against_better_defense_rates_higher():
    games = make_team_games(
        [
            ("A", "Tough", "neutral", 0.2),
            ("B", "Weak", "neutral", 0.2),
            ("C", "Tough", "neutral", 0.0),
            ("C", "Weak", "neutral", 0.4),
        ]
    )
    adjusted = adjust_stat(games, "epa", shrink=0.01)
    assert adjusted.loc["A", "off_epa"] > adjusted.loc["B", "off_epa"]


def test_good_defense_is_positive():
    games = make_team_games([("A", "Tough", "neutral", 0.0), ("A", "Weak", "neutral", 0.4)])
    adjusted = adjust_stat(games, "epa", shrink=1)
    assert adjusted.loc["Tough", "def_epa"] > 0 > adjusted.loc["Weak", "def_epa"]


def test_home_edge_is_not_credited_to_teams():
    games = make_team_games([("A", "B", "home", 0.3), ("B", "A", "away", 0.1)])
    games = pd.concat([games, make_team_games([("B", "A", "home", 0.3), ("A", "B", "away", 0.1)])])
    adjusted = adjust_stat(games, "epa", shrink=1)
    assert adjusted.loc["A", "off_epa"] == pytest.approx(adjusted.loc["B", "off_epa"])


def test_games_with_more_plays_count_more():
    games = make_team_games([("A", "C", "neutral", 0.4), ("A", "D", "neutral", 0.0)])
    games = pd.concat([games, make_team_games([("B", "E", "neutral", 0.2)])])
    games["off_plays"] = [90, 30, 60]
    more_good_plays = adjust_stat(games, "epa", shrink=1).loc["A", "off_epa"]
    games["off_plays"] = [30, 90, 60]
    assert more_good_plays > adjust_stat(games, "epa", shrink=1).loc["A", "off_epa"]


def test_shrink_pulls_ratings_toward_zero():
    games = make_team_games([("A", "B", "neutral", 0.4), ("B", "A", "neutral", 0.0)])
    loose = adjust_stat(games, "epa", shrink=0.1).loc["A", "off_epa"]
    tight = adjust_stat(games, "epa", shrink=10).loc["A", "off_epa"]
    assert 0 < tight < loose


def test_all_stats_are_adjusted():
    games = make_team_games([("A", "B", "neutral", 0.4), ("B", "A", "neutral", 0.0)])
    adjusted = adjust_all(games)
    assert len(adjusted.columns) == 2 * len(SHRINK)
    assert adjusted.notna().all().all()
