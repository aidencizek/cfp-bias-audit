"""Adjust each team's efficiency stats for opponent and home field."""

import numpy as np
import pandas as pd

FCS_TEAM = "FCS"  # every FCS opponent is treated as one team
INDEPENDENTS = "FBS Independents"  # not a conference
MIN_TEAMS = 4  # leaves out the two-team Pac-12 of 2024 and 2025
CONFERENCE_SHRINK = 1  # light, so results between conferences set each one's level

# How strongly to pull each stat toward average, in games. Noisier stats needs more.
# Success rate and explosiveness are set so smaller leagues are not overrated.
SHRINK = {
    "epa": 4,
    "success_rate": 4,
    "explosiveness": 32,
    "rush_epa": 6,
    "pass_epa": 8,
}


def pool_fcs(team_games: pd.DataFrame) -> pd.DataFrame:
    """Rename every FCS team to FCS_TEAM.

    Most FCS teams play one FBS opponent a season, too few games to rate on
    their own.
    """
    is_fcs = team_games["opponent_classification"] != "fbs"
    fcs_teams = team_games.loc[is_fcs, "opponent"].unique()
    pooled = team_games.copy()
    for col in ["team", "opponent"]:
        pooled[col] = pooled[col].mask(pooled[col].isin(fcs_teams), FCS_TEAM)
    return pooled


def team_conferences(games: pd.DataFrame) -> pd.Series:
    """Return the conference of each FBS team that plays in one."""
    sides = []
    for side in ["home", "away"]:
        fbs = games[games[f"{side}_classification"] == "fbs"]
        sides.append(pd.Series(fbs[f"{side}_conference"].to_numpy(), index=fbs[f"{side}_team"]))
    conferences = pd.concat(sides)
    conferences = conferences[~conferences.index.duplicated()]
    sizes = conferences.map(conferences.value_counts())
    return conferences[(conferences != INDEPENDENTS) & (sizes >= MIN_TEAMS)]


def rating_parts(
    teams: pd.Index, conferences: pd.Series | None, shrink: float
) -> tuple[np.ndarray, np.ndarray]:
    """Split each team's rating into its conference's level plus its own difference.

    Teams mostly play inside their conference, so without this split every strong
    league is pulled down toward average and every weak one is pulled up. All
    conferences start equal; only this season's results move them. Returns one row
    per team showing which parts it uses, and how strongly to shrink each part.
    """
    own = np.eye(len(teams))
    if conferences is None:
        return own, np.full(len(teams), shrink)
    level = pd.get_dummies(conferences.reindex(teams), dtype=float).to_numpy()
    shrinks = [np.full(len(teams), shrink), np.full(level.shape[1], CONFERENCE_SHRINK)]
    return np.hstack([own, level]), np.concatenate(shrinks)


def solve_ridge(X: np.ndarray, y: np.ndarray, shrinks: np.ndarray) -> np.ndarray:
    """Fit y from X by least squares, pulling each coefficient toward 0 by its shrink.

    The tiny extra shrink handles a column of zeros, such as the home edge when every
    game is at a neutral site.
    """
    return np.linalg.solve(X.T @ X + np.diag(shrinks + 1e-9), X.T @ y)


def adjust_stat(
    team_games: pd.DataFrame, stat: str, shrink: float, conferences: pd.Series | None = None
) -> pd.DataFrame:
    """Return each team's opponent-adjusted offense and defense for one stat.

    Each offensive performance is modeled as:
        average + team's offense - opponent's defense + home edge + noise

    All teams are fitted at once, so beating a strong defense counts for more.
    Both ratings are measured from the season average, and higher is better for
    both. Games count in proportion to their plays. shrink adds that many average
    games to each rating, pulling every team equally toward 0.
    """
    games = pool_fcs(team_games)
    teams = pd.Index(sorted(set(games["team"]) | set(games["opponent"])))
    parts, shrinks = rating_parts(teams, conferences, shrink)
    n_parts = len(shrinks)

    # Columns: offense parts, defense parts, home edge, average
    offense = parts[teams.get_indexer(games["team"])]
    defense = parts[teams.get_indexer(games["opponent"])]
    venue = np.where(games["neutral_site"], 0, np.where(games["is_home"], 1, -1))
    X = np.column_stack([offense, -defense, venue, np.ones(len(games))])
    y = games[f"off_{stat}"].to_numpy(dtype=float)

    weight = np.sqrt(games["off_plays"] / games["off_plays"].mean()).to_numpy()
    penalties = np.concatenate([shrinks, shrinks, [0, 0]])
    coefs = solve_ridge(X * weight[:, None], y * weight, penalties)

    return pd.DataFrame(
        {
            f"off_{stat}": parts @ coefs[:n_parts],
            f"def_{stat}": parts @ coefs[n_parts : 2 * n_parts],
        },
        index=teams.rename("team"),
    )


def adjust_all(team_games: pd.DataFrame) -> pd.DataFrame:
    """Return one row per team with every stat adjusted, offense and defense."""
    return pd.concat(
        [adjust_stat(team_games, stat, shrink) for stat, shrink in SHRINK.items()], axis=1
    )
