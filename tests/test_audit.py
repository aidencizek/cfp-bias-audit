import numpy as np
import pandas as pd
import pytest

from cfp_audit.audit import COMMITTEE, final_ranking, group_table, league_group, rank_gaps


def make_audit(push):
    """Build 12 fake seasons where the committee adds `push` to league A's scores."""
    rng = np.random.default_rng(1)
    seasons = []
    for season in range(12):
        table = pd.DataFrame({"score": rng.normal(0, 1, 80), "group": ["A", "B"] * 40})
        seen = table["score"] + rng.normal(0, 0.4, 80) + push * (table["group"] == "A")
        table["season"] = season
        table["noise"] = 0.4
        table["resume_rank"] = table["score"].rank(ascending=False)
        table["committee_rank"] = seen.rank(ascending=False).clip(upper=26)
        seasons.append(table)
    return pd.concat(seasons, ignore_index=True)


def test_final_ranking_ignores_postseason_and_other_polls():
    rows = [
        (COMMITTEE, "regular", 14, "Early", 1),
        (COMMITTEE, "regular", 15, "Final", 1),
        (COMMITTEE, "postseason", 1, "Bowl", 1),
        ("AP Top 25", "regular", 16, "Other", 1),
    ]
    polls = pd.DataFrame(rows, columns=["poll", "season_type", "week", "team", "rank"])
    ranking, week = final_ranking(polls)
    assert ranking.to_dict() == {"Final": 1}
    assert week == 15


def test_pac_12_is_a_power_league_only_until_2023():
    assert league_group("Utah", "Pac-12", 2023) == "Pac-12"
    assert league_group("Boise State", "Pac-12", 2026) == "Smaller leagues"


def test_gap_is_positive_when_committee_ranks_team_higher():
    gaps = rank_gaps(pd.Series([10, 40, 50]), pd.Series([4, 20, 26]))
    assert gaps.tolist() == [6, 6, 0]


def test_fair_committee_shows_no_bias():
    table = group_table(make_audit(push=0), draws=200)
    assert table["bias"].abs().max() < 0.7


def test_biased_committee_is_caught():
    table = group_table(make_audit(push=0.5), draws=200)
    assert table.loc["A", "low"] > 0
    assert table.loc["B", "high"] < 0


def test_bias_adds_up_to_zero():
    table = group_table(make_audit(push=0.5), draws=20)
    assert (table["bias"] * table["teams"]).sum() == pytest.approx(0)
