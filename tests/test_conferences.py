import pandas as pd
import pytest

from cfp_audit.conferences import CONFERENCE_WIDEN, conference_table, nonconference_records
from cfp_audit.uncertainty import WIDEN


def make_games(rows):
    """Build games from (home, home conference, away, away conference, margin) tuples."""
    columns = ["home_team", "home_conference", "away_team", "away_conference", "home_margin"]
    games = pd.DataFrame(rows, columns=columns)
    games["home_classification"] = "fbs"
    games["away_classification"] = "fbs"
    return games


@pytest.fixture
def simulated():
    """Two draws for a deep conference and a top-heavy one."""
    ratings = {"D1": 11, "D2": 10, "D3": 10, "D4": 9, "T1": 25, "T2": 0, "T3": -5, "T4": -10}
    return pd.DataFrame({0: ratings, 1: ratings}, dtype=float)


CONFERENCES = pd.Series(
    {
        **dict.fromkeys(["D1", "D2", "D3", "D4"], "Deep"),
        **dict.fromkeys(["T1", "T2", "T3", "T4"], "Top-heavy"),
    }
)


def test_nonconference_records_skip_conference_games():
    rows = [("A", "X", "B", "X", 5), ("A", "X", "C", "Y", 5), ("D", "Y", "B", "X", 5)]
    records = nonconference_records(make_games(rows))
    assert records.loc["X"].tolist() == [1, 1]
    assert records.loc["Y"].tolist() == [1, 1]


def test_fcs_games_do_not_count_in_records():
    games = make_games([("A", "X", "Tiny", "Z", 40)])
    games["away_classification"] = "fcs"
    assert nonconference_records(games).empty


def test_deep_conference_beats_top_heavy_one_on_average(simulated):
    table = conference_table(simulated, CONFERENCES)
    assert table.index.tolist() == ["Deep", "Top-heavy"]
    assert table.loc["Deep", "average"] == pytest.approx(10)
    assert table.loc["Deep", "bottom"] > table.loc["Top-heavy", "bottom"]


def test_teams_without_a_conference_are_ignored(simulated):
    simulated.loc["Independent"] = 99.0
    assert conference_table(simulated, CONFERENCES)["teams"].sum() == 8


def test_conference_ranges_are_widened_around_the_same_average():
    draws = pd.DataFrame({0: [0.0] * 8, 1: [10.0] * 8}, index=CONFERENCES.index)
    row = conference_table(draws, CONFERENCES).loc["Deep"]
    assert row["average"] == pytest.approx(5)
    assert row["high"] - row["low"] == pytest.approx(8 * CONFERENCE_WIDEN / WIDEN)
