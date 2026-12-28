"""Re-derive the settings chosen by hand, so anyone can check them."""

from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd
from scipy.optimize import minimize_scalar
from scipy.stats import norm

from cfp_audit.audit import (
    FAIR_NOISE,
    SMALLER_LEAGUES,
    UNRANKED,
    audit_all,
    league_group,
    rank_gaps,
)
from cfp_audit.backtest import predict, season_matchups
from cfp_audit.data import FIRST_SEASON, LAST_SEASON, load_season
from cfp_audit.efficiency import SHRINK, adjust_stat, team_conferences
from cfp_audit.ratings import WEIGHTS, power_ratings
from cfp_audit.resume import GAME_SD, HOME_EDGE

STATS = ["success_rate", "explosiveness"]  # the two stats in the power rating
SHRINKS = [1, 2, 4, 8, 16, 32]
NOISE_SCALES = [0.5, 0.75, 1, 1.25, 1.5]  # multiples of the noise in use
FOLDS = 4


def random_folds(size: int, seed: int) -> np.ndarray:
    """Split items into FOLDS random groups of nearly equal size."""
    return np.random.default_rng(seed).permutation(size) % FOLDS


def shrink_errors(games: pd.DataFrame, team_games: pd.DataFrame, seed: int) -> pd.DataFrame:
    """Return the squared error on hidden games for each stat and shrink value."""
    ids = team_games["game_id"].unique()
    fold = team_games["game_id"].map(dict(zip(ids, random_folds(len(ids), seed), strict=True)))
    conferences = team_conferences(games)
    errors = pd.DataFrame(0.0, index=SHRINKS, columns=STATS)
    for k in range(FOLDS):
        known, hidden = team_games[fold != k], team_games[fold == k]
        for stat in STATS:
            average = np.average(known[f"off_{stat}"], weights=known["off_plays"])
            for shrink in SHRINKS:
                rated = adjust_stat(known, stat, shrink, conferences)
                offense = hidden["team"].map(rated[f"off_{stat}"]).fillna(0)
                defense = hidden["opponent"].map(rated[f"def_{stat}"]).fillna(0)
                miss = hidden[f"off_{stat}"] - (average + offense - defense)
                errors.loc[shrink, stat] += np.average(miss**2, weights=hidden["off_plays"])
    return errors / FOLDS


def hidden_league_games(games: pd.DataFrame, team_games: pd.DataFrame, seed: int) -> pd.DataFrame:
    """Hide games between conferences, then predict them from the season's other games."""
    conferences = team_conferences(games)
    home, away = games["home_team"].map(conferences), games["away_team"].map(conferences)
    crossed = games[home.notna() & away.notna() & (home != away)]
    fold = random_folds(len(crossed), seed)
    results = []
    for k in range(FOLDS):
        hidden = crossed[fold == k]
        known = games[~games["game_id"].isin(hidden["game_id"])]
        ratings = power_ratings(known, team_games[team_games["game_id"].isin(known["game_id"])])
        gap = hidden["home_team"].map(ratings) - hidden["away_team"].map(ratings)
        expected = gap + np.where(hidden["neutral_site"], 0, HOME_EDGE)
        smaller = {}
        for side in ["home", "away"]:
            names = zip(hidden[f"{side}_team"], hidden[f"{side}_conference"], strict=True)
            smaller[side] = [league_group(t, c, seed) == SMALLER_LEAGUES for t, c in names]
        results.append(
            pd.DataFrame(
                {
                    "season": seed,
                    "miss": hidden["home_margin"] - expected,
                    # 1 if only the away team is from a smaller league, -1 if only the the home team
                    "side": np.subtract(smaller["away"], smaller["home"], dtype=int),
                }
            )
        )
    return pd.concat(results, ignore_index=True)


def best_game_sd(predicted: pd.Series, won: pd.Series) -> float:
    """Return the spread that makes predicted win chances fit real results best."""

    def surprise(spread: float) -> float:
        return -np.where(
            won, norm.logcdf(predicted / spread), norm.logcdf(-predicted / spread)
        ).sum()

    return float(minimize_scalar(surprise, bounds=(5, 40), method="bounded").x)


def average_gap(audit: pd.DataFrame, committee_rank: pd.Series) -> float:
    """Return how many spots a ranking differs from the resumes, for top-25 teams."""
    counted = (audit["resume_rank"] < UNRANKED) | (committee_rank < UNRANKED)
    return float(rank_gaps(audit["resume_rank"], committee_rank)[counted].abs().mean())


def noise_gaps(audit: pd.DataFrame, draws: int = 50, seed: int = 0) -> pd.Series:
    """Return the average gap a fair committee would have at each multiple of the noise."""
    rng = np.random.default_rng(seed)
    gaps = {}
    for scale in NOISE_SCALES:
        drawn = []
        for _ in range(draws):
            seen = audit["score"] + scale * audit["noise"] * rng.normal(0, 1, len(audit))
            drawn.append(average_gap(audit, seen.groupby(audit["season"]).rank(ascending=False)))
        gaps[scale] = np.mean(drawn)
    return pd.Series(gaps)


def check_season(season: int) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Run every check that needs one season's games."""
    games, stats = load_season(season)
    games = games[games["season_type"] == "regular"]
    stats = stats[stats["season_type"] == "regular"]
    return (
        shrink_errors(games, stats, season),
        hidden_league_games(games, stats, season),
        season_matchups(games, stats),
    )


def main() -> None:
    """Print each setting beside the evidence for it."""
    with ProcessPoolExecutor(4) as pool:
        checks = list(pool.map(check_season, range(FIRST_SEASON, LAST_SEASON + 1)))
    errors, hidden, matchups = zip(*checks, strict=True)

    typical = (sum(errors) / len(errors)) ** 0.5
    print("Error on hidden games, compared with the best shrink value (1 = best)")
    print((typical / typical.min()).round(4).to_string())
    print("In use:", {stat: SHRINK[stat] for stat in STATS})

    matchups = pd.concat(matchups, ignore_index=True)
    spread = best_game_sd(predict(matchups, list(WEIGHTS)), matchups["home_margin"] > 0)
    print(f"\nBest game spread: {spread:.1f} points (in use: {GAME_SD})")

    hidden = pd.concat(hidden, ignore_index=True)
    mixed = hidden[hidden["side"] != 0]
    lean = mixed["miss"] * mixed["side"]
    by_season = lean.groupby(mixed["season"]).mean()
    print(f"\nHidden games between conferences: {len(hidden)}")
    print(f"Average miss: {hidden['miss'].abs().mean():.1f} points")
    print(f"Smaller leagues overrated by {lean.mean():.1f} points in {len(mixed)} games")
    print(f"Seasons where they were overrated: {(by_season > 0).sum()} of {len(by_season)}")

    for method, noise in FAIR_NOISE.items():
        audit = audit_all(method=method)
        real = average_gap(audit, audit["committee_rank"])
        print(f"\nResumes scored by {method}. Real committee's average gap: {real:.2f}")
        print(f"Fair committee's average gap at multiples of the noise in use ({noise})")
        print(noise_gaps(audit).round(2).to_string())


if __name__ == "__main__":
    main()
