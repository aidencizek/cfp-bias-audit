import numpy as np
import pandas as pd
import pytest

from cfp_audit.validation import FOLDS, average_gap, best_game_sd, noise_gaps, random_folds


def test_folds_are_nearly_equal_in_size():
    sizes = np.bincount(random_folds(42, seed=0))
    assert len(sizes) == FOLDS
    assert sizes.max() - sizes.min() <= 1


def test_known_game_spread_is_recovered():
    rng = np.random.default_rng(0)
    predicted = pd.Series(rng.normal(0, 15, 20_000))
    won = predicted + rng.normal(0, 16, len(predicted)) > 0
    assert best_game_sd(predicted, won) == pytest.approx(16, abs=1)


def test_average_gap_ignores_teams_outside_both_top_25s():
    audit = pd.DataFrame({"resume_rank": [1, 2, 80]})
    assert average_gap(audit, pd.Series([2, 1, 26])) == 1


def test_noisier_committees_disagree_more():
    audit = pd.DataFrame({"score": np.random.default_rng(0).normal(0, 1, 130), "season": 2025})
    audit["resume_rank"] = audit["score"].rank(ascending=False)
    audit["noise"] = 0.4
    assert noise_gaps(audit, draws=20).is_monotonic_increasing
