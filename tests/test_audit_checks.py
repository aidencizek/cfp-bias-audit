import numpy as np
import pandas as pd
import pytest

from cfp_audit.audit import SMALLER_LEAGUES, UNRANKED
from cfp_audit.audit_checks import committee_weights


def make_audit(boost):
    """Build 12 fake seasons where league A is treated as having `boost` fewer
    losses."""
    rng = np.random.default_rng(3)
    seasons = []
    for season in range(12):
        table = pd.DataFrame({"score": rng.normal(0, 1, 80), "group": ["A", SMALLER_LEAGUES] * 40})
        table["losses"] = rng.integers(0, 8, 80)
        table["power"] = rng.normal(0, 10, 80)
        league = table["group"] == "A"
        value = 2 * table["score"] - table["losses"] + 0.1 * table["power"] + boost * league
        seen = value + rng.gumbel(0, 1, 80)
        table["committee_rank"] = seen.rank(ascending=False).clip(upper=UNRANKED)
        table["season"] = season
        seasons.append(table)
    return pd.concat(seasons, ignore_index=True)


def test_known_weights_are_recovered():

    weights = committee_weights(make_audit(boost=2), draws=2)["weight"]
    assert weights["score"] == pytest.approx(2, abs=0.4)
    assert weights["losses"] == pytest.approx(-1, abs=0.2)
    assert weights["power"] == pytest.approx(0.1, abs=0.03)


def test_favored_league_is_caught():
    table = committee_weights(make_audit(boost=2), draws=20)
    assert table.loc["A", "low"] > 1


def test_fair_committee_gives_no_league_boost():
    table = committee_weights(make_audit(boost=0), draws=20)
    assert table.loc["A", "low"] < 0 < table.loc["A", "high"]
