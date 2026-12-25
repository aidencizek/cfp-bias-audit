import pandas as pd
import pytest

from cfp_audit.efficiency import (
    FCS_TEAM,
    INDEPENDENTS,
    SHRINK,
    adjust_all,
    adjust_stat,
    pool_fcs,
    team_conferences,
)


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


def make_conference_games(rows):
    """Build games from (home, home conference, away, away conference) tuples."""
    columns = ["home_team", "home_conference", "away_team", "away_conference"]
    games = pd.DataFrame(rows, columns=columns)
    games[["home_classification", "away_classification"]] = "fbs"
    return games


def test_teams_are_mapped_to_their_conference():
    games = make_conference_games([("A", "X", "B", "X"), ("C", "X", "D", "X")])
    assert team_conferences(games).to_dict() == dict.fromkeys("ABCD", "X")


def test_independents_and_tiny_conferences_are_left_out():
    rows = [("A", "X", "B", "X"), ("C", "X", "D", "X"), ("E", "Tiny", "A", "X")]
    rows += [(team, INDEPENDENTS, "A", "X") for team in ["I1", "I2", "I3", "I4"]]
    assert set(team_conferences(make_conference_games(rows))) == {"X"}


def test_conference_levels_keep_the_gap_between_leagues():
    """One cross-league win should lift the whole league, not just the winner."""
    strong, weak = ["S1", "S2", "S3", "S4"], ["W1", "W2", "W3", "W4"]
    rows = [(a, b, "neutral", 0.1) for league in (strong, weak) for a in league for b in league]
    rows = [row for row in rows if row[0] != row[1]]
    rows += [("S1", "W1", "neutral", 0.5), ("W1", "S1", "neutral", -0.3)]
    games = make_team_games(rows)
    conferences = pd.Series({**dict.fromkeys(strong, "S"), **dict.fromkeys(weak, "W")})

    def gap(ratings):
        return ratings.loc["S4", "off_epa"] - ratings.loc["W4", "off_epa"]

    without = adjust_stat(games, "epa", shrink=4)
    with_levels = adjust_stat(games, "epa", shrink=4, conferences=conferences)
    assert gap(with_levels) > 2 * gap(without) > 0
