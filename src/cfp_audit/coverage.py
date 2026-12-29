"""Test the uncertainty ranges on simulated seasons where the truth is known."""

from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from cfp_audit.conferences import CONFERENCE_WIDEN
from cfp_audit.data import load_season
from cfp_audit.efficiency import FCS_TEAM, SHRINK, adjust_stat, pool_fcs, team_conferences
from cfp_audit.ratings import margin_ratings, power_ratings
from cfp_audit.resume import HOME_EDGE
from cfp_audit.uncertainty import WIDEN, simulate_ratings

SEASON = 2025  # its real schedule is reused in every simulated season
SIMULATIONS = 40
DRAWS = 40
WIDTHS = [1, WIDEN, CONFERENCE_WIDEN, 1.5]
Z_80 = 1.2816  # a normal 80% range reaches this many standard deviations each way

# Margin ratings are pulled toward average, so they understate how far apart teams are.
# Stretching them makes simulated seasons as spread out as the real one.
STRETCH = {"margin": 1.12, "success_rate": 1, "explosiveness": 1}


class TrueSeason:
    """A season whose true ratings are known, build from a real one."""

    def __init__(self, games: pd.DataFrame, stats: pd.DataFrame) -> None:
        both_sides = stats["game_id"].value_counts() == 2
        games = games[games["game_id"].isin(both_sides.index[both_sides])]
        self.games = games.reset_index(drop=True)
        self.stats = stats[stats["game_id"].isin(games["game_id"])].reset_index(drop=True)
        self.conferences = team_conferences(self.games)

        # The truth: real ratings, stretched. Each game's error is what they leave over.
        self.truth = margin_ratings(self.games, cap=99, win_bonus=0) * STRETCH["margin"]
        home = self.games["home_team"].where(self.games["home_classification"] == "fbs", FCS_TEAM)
        away = self.games["away_team"].where(self.games["away_classification"] == "fbs", FCS_TEAM)
        edge = np.where(self.games["neutral_site"], 0, HOME_EDGE)
        self.margin = home.map(self.truth) - away.map(self.truth) + edge
        self.margin_error = (self.games["home_margin"] - self.margin).to_numpy()

        # Where each stats row belogns: its game's position, and home (0) or away (1)
        ids = self.games.set_index("game_id")
        self.row = ids.index.get_indexer(self.stats["game_id"])
        self.side = (self.stats["team"] != self.stats["game_id"].map(ids["home_team"])).astype(int)
        pooled = pool_fcs(self.stats)
        self.expected, self.errors = {}, {}
        for stat in ["success_rate", "explosiveness"]:
            column = f"off_{stat}"
            rated = adjust_stat(self.stats, stat, SHRINK[stat], self.conferences) * STRETCH[stat]
            offense = pooled["team"].map(rated[column])
            defense = pooled["opponent"].map(rated[f"def_{stat}"])
            self.expected[column] = self.stats[column].mean() + offense - defense
            self.errors[column] = np.zeros((len(self.games), 2))
            self.errors[column][self.row, self.side] = self.stats[column] - self.expected[column]

    def replay(self, rng: np.random.Generator) -> tuple[pd.DataFrame, pd.DataFrame]:
        """Play the schedule again, giving each game the errors of a random real game."""
        picked = rng.integers(0, len(self.games), len(self.games))
        games = self.games.assign(home_margin=(self.margin + self.margin_error[picked]).round())
        new_stats = {
            column: self.expected[column] + self.errors[column][picked[self.row], self.side]
            for column in self.expected
        }
        return games, self.stats.assign(**new_stats)


def score_ranges(simulated: pd.DataFrame, truth: pd.Series) -> pd.DataFrame:
    """Return each rating's miss, and its uncertainty before any widening."""
    miss = simulated.mean(axis=1) - truth.reindex(simulated.index)
    return pd.DataFrame({"miss": miss, "sd": simulated.std(axis=1) / WIDEN})


def coverage(scores: pd.DataFrame) -> pd.Series:
    """Return how often 80% ranges hold the truth at each width."""
    reach = Z_80 * scores["sd"]
    return pd.Series({width: (scores["miss"].abs() < width * reach).mean() for width in WIDTHS})


def run_simulation(seed: int) -> tuple[pd.DataFrame, pd.DataFrame, float]:
    """Replay the season once. Score team and conference ranges against the truth."""
    games, stats = load_season(SEASON)
    regular = stats["season_type"] == "regular"
    season = TrueSeason(games[games["season_type"] == "regular"], stats[regular])
    truth = season.truth.drop(FCS_TEAM)
    truth -= truth.mean()

    replayed = season.replay(np.random.default_rng(seed))
    simulated = simulate_ratings(*replayed, draws=DRAWS, seed=seed)
    teams = score_ranges(simulated, truth)
    by_conference = score_ranges(
        simulated.groupby(season.conferences).mean(), truth.groupby(season.conferences).mean()
    )
    return teams, by_conference, simulated.mean(axis=1).std()


def main() -> None:
    """Print how often the ranges held the truth, for teams and conferences."""
    with ProcessPoolExecutor(4) as pool:
        results = list(pool.map(run_simulation, range(SIMULATIONS)))
    teams, conferences, spreads = zip(*results, strict=True)

    games, stats = load_season(SEASON)
    regular = stats["season_type"] == "regular"
    real = power_ratings(games[games["season_type"] == "regular"], stats[regular])
    print(f"{SIMULATIONS} simulated seasons on the {SEASON} schedule")
    print(f"Spread of team ratings: {np.mean(spreads):.1f} simulated, ", end="")
    print(f"{real.drop(FCS_TEAM).std():.1f} real\n")

    scores = {"teams": pd.concat(teams), "conferences": pd.concat(conferences)}
    table = pd.DataFrame({name: coverage(score) for name, score in scores.items()})
    print("How often 80% ranges held the truth, by width")
    print(f"(in use: {WIDEN} for teams, {CONFERENCE_WIDEN} for conferences)")
    print(table.rename_axis("width").round(3).to_string())
    print("\nAverage miss, in points")
    for name, score in scores.items():
        print(f"{name}: {score['miss'].abs().mean():.1f}")


if __name__ == "__main__":
    main()
