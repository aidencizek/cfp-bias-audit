import pandas as pd

from cfp_audit.audit import COMMITTEE
from cfp_audit.weekly import compare_with_ap, poll_ranks, weekly_rankings


def test_poll_ranks_use_only_the_chosen_poll_and_week():
    rows = [
        ("AP Top 25", "regular", 5, "A", 1),
        ("AP Top 25", "regular", 6, "B", 1),
        ("AP Top 25", "postseason", 5, "C", 1),
        (COMMITTEE, "regular", 5, "D", 1),
    ]
    polls = pd.DataFrame(rows, columns=["poll", "season_type", "week", "team", "rank"])
    assert poll_ranks(polls, "AP Top 25", 5).to_dict() == {"A": 1}
    assert poll_ranks(polls, "AP Top 25", 9).empty


def test_ap_comparison_skips_early_and_unranked_weeks():
    weekly = pd.DataFrame({"team": "A", "week": range(2, 10)})
    weekly["resume_rank"] = [90, 90, 90, 30, 28, 26, 20, 40]
    weekly["hindsight_rank"] = weekly["resume_rank"] + 10
    weekly["ap_rank"] = pd.array([1, 1, 1, 20, 20, 20, 20, None], dtype="Int64")
    row = compare_with_ap(weekly).loc["A"]
    assert row["weeks_ranked"] == 4
    assert row["weeks_outside_resume_top_25"] == 3
    assert row["gap"] == 6
    assert row["hindsight_gap"] == 16


def test_teams_ranked_only_briefly_are_left_out():
    weekly = pd.DataFrame({"team": "A", "week": [5, 6], "resume_rank": 9, "hindsight_rank": 9})
    weekly["ap_rank"] = pd.array([9, 9], dtype="Int64")
    assert compare_with_ap(weekly).empty


def test_hindsight_judges_early_wins_by_how_opponents_finished(monkeypatch):
    """A and B each win in week 1. A's opponent looks better then, but B's finishes better."""
    early = pd.Series({"A": 0.0, "B": 0.0, "C": 20.0, "D": -20.0})
    final = pd.Series({"A": 0.0, "B": 0.0, "C": -20.0, "D": 20.0})
    monkeypatch.setattr(
        "cfp_audit.weekly.power_ratings",
        lambda games, stats: early if games["week"].max() == 1 else final,
    )
    rows = [("A", "C", 1), ("B", "D", 1), ("C", "D", 2)]
    games = pd.DataFrame(rows, columns=["home_team", "away_team", "week"])
    games = games.assign(home_margin=7, neutral_site=True, title_game=False, season_type="regular")
    games[["home_classification", "away_classification"]] = "fbs"
    games[["home_conference", "away_conference"]] = "X"
    stats = games[["week", "season_type"]]
    polls = pd.DataFrame(columns=["poll", "season_type", "week", "team", "rank"])
    table = weekly_rankings(games, stats, polls).set_index("team")
    assert table.loc["A", "resume_rank"] < table.loc["B", "resume_rank"]
    assert table.loc["B", "hindsight_rank"] < table.loc["A", "hindsight_rank"]
