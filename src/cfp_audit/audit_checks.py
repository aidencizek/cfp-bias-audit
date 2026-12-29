"""Test whether the audit's findings survive three fair objections."""

import numpy as np
import pandas as pd
from scipy.optimize import minimize

from cfp_audit.audit import FAIR_NOISE, SMALLER_LEAGUES, UNRANKED, audit_all, group_table

HANDICAP = 3  # what if the ratings still overrate smaller leagues by this many points?
FACTORS = ["score", "losses", "power"]


def negative_log_likelihood(weights: np.ndarray, seasons: list[tuple[np.ndarray, int]]) -> float:
    """Return how badly the weights explain the committee's order. Lower is better.

    Each ranking is treated as 25 choices in a row: pick a #1 from every team, then a
    #2 from the teams left, and so on. Teams with higher values are likelier picks.
    """
    total = 0.0
    for factors, ranked in seasons:
        values = factors @ weights
        # Entry i adds up the values of every team still available at pick i
        available = np.logaddexp.accumulate(values[::-1])[::-1]
        total -= (values - available)[:ranked].sum()
    return total + 0.0005 * (weights @ weights)  # tiny penalty keeps the fit stable


def committee_weights(audit: pd.DataFrame, draws: int = 100, seed: int = 0) -> pd.DataFrame:
    """Estimate what moves a team up the committee's ranking.

    Each league's weight is its boost over a smaller-league team with the same resume,
    losses and power rating. in_losses converts that to losses: 2 means the committee
    treats the team as if it had two fewer. low and high are the 95% range of
    in_losses, found by picking seasons at random with repeats.
    """
    leagues = pd.get_dummies(audit["group"], dtype=float).drop(columns=SMALLER_LEAGUES)
    factors = audit[FACTORS].join(leagues)
    factors["power"] /= 10  # similar sizes help the fit; undone below
    factors -= factors.mean()

    seasons = []
    for _, table in audit.sort_values("committee_rank").groupby("season"):
        ranked = int((table["committee_rank"] < UNRANKED).sum())
        seasons.append((factors.loc[table.index].to_numpy(), ranked))

    start = np.zeros(factors.shape[1])
    best = minimize(negative_log_likelihood, start, (seasons,)).x
    rng = np.random.default_rng(seed)
    resampled = []
    for _ in range(draws):
        picked = [seasons[i] for i in rng.integers(0, len(seasons), len(seasons))]
        weights = minimize(negative_log_likelihood, best, (picked,)).x
        resampled.append(weights / -weights[1])

    table = pd.DataFrame({"weight": best, "in_losses": best / -best[1]}, index=factors.columns)
    table["low"], table["high"] = np.quantile(resampled, [0.025, 0.975], axis=0)
    table.loc["power"] /= 10
    return table


def main() -> None:
    """Print every check for both ways of scoring resumes."""
    for method in FAIR_NOISE:
        for handicap in [0, HANDICAP]:
            audit = audit_all(handicap, method)
            print(f"\nResumes scored by {method}, smaller leagues rated {handicap} points lower")
            print(group_table(audit).round(1).to_string())
            print("\nWhat moves a team up, counting losses and power")
            print(committee_weights(audit).round(2).to_string())


if __name__ == "__main__":
    main()
