import pandas as pd

from cfp_audit.audit import COMMITTEE
from cfp_audit.weekly import compare_with_ap, poll_ranks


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
    weekly["ap_rank"] = pd.array([1, 1, 1, 20, 20, 20, 20, None], dtype="Int64")
    row = compare_with_ap(weekly).loc["A"]
    assert row["weeks_ranked"] == 4
    assert row["weeks_outside_resume_top_25"] == 3
    assert row["gap"] == 6


def test_teams_ranked_only_briefly_are_left_out():
    weekly = pd.DataFrame({"team": "A", "week": [5, 6], "resume_rank": [9, 9]})
    weekly["ap_rank"] = pd.array([9, 9], dtype="Int64")
    assert compare_with_ap(weekly).empty
