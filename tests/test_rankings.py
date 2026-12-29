import pandas as pd
import pytest

from cfp_audit.efficiency import FCS_TEAM
from cfp_audit.rankings import full_rankings, overall_scores

RATINGS = pd.Series({"A": 10.0, "B": 20.0, "C": -10.0, FCS_TEAM: -30.0})


@pytest.fixture
def table():
    """A beats B and C, and B beats C. The committee ranks only B."""
    rows = [("A", "X", "B", "Y", 1), ("A", "X", "C", "Y", 1), ("B", "Y", "C", "Y", 1)]
    columns = ["home_team", "home_conference", "away_team", "away_conference", "home_margin"]
    games = pd.DataFrame(rows, columns=columns)
    games[["home_classification", "away_classification"]] = "fbs"
    games["neutral_site"] = True
    games["title_game"] = False
    return full_rankings(games, RATINGS, pd.Series({"B": 1}))


def test_every_fbs_team_is_ranked_once(table):
    assert sorted(table.index) == ["A", "B", "C"]
    assert sorted(table["overall_rank"]) == [1, 2, 3]
    assert sorted(table["resume_rank"]) == [1, 2, 3]
    assert sorted(table["power_rank"]) == [1, 2, 3]


def test_resume_and_power_ranks_can_disagree(table):
    assert table.loc["A", "resume_rank"] == 1
    assert table.loc["B", "power_rank"] == 1


def test_teams_the_committee_skipped_are_blank(table):
    assert table.loc["B", "committee_rank"] == 1
    assert table["committee_rank"].isna().sum() == 2


def test_conference_is_included(table):
    assert table["conference"].to_dict() == {"A": "X", "B": "Y", "C": "Y"}


def test_losses_past_the_second_cost_more_and_more():
    resumes = pd.DataFrame({"score": 0.0, "counted_losses": [0, 2, 3, 4, 5]})
    scores = overall_scores(pd.Series(0.0, index=resumes.index), resumes)
    assert scores.tolist() == [0, 0, -2.5, -10, -22.5]


def test_a_better_resume_can_beat_a_stronger_team():
    resumes = pd.DataFrame({"score": [1.0, -5.0], "counted_losses": 1}, index=["A", "B"])
    scores = overall_scores(pd.Series({"A": 10.0, "B": 20.0}), resumes)
    assert scores.to_dict() == {"A": 12, "B": 10}
