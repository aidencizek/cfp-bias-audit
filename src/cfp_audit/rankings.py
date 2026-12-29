"""Rank every FBS team overall, by resume and strength."""

import sys

import pandas as pd

from cfp_audit.audit import conference_names, final_ranking
from cfp_audit.data import LAST_SEASON, PROJECT_ROOT, build_polls, load_raw, load_season
from cfp_audit.efficiency import FCS_TEAM
from cfp_audit.ratings import power_ratings
from cfp_audit.resume import resume_table

OUTPUT_DIR = PROJECT_ROOT / "rankings"

# How the overall rank is built. These are judgements about fairness, not fitted to data.
RESUME_WEIGHT = 2  # points of power rating that one point of resume score is worth
FREE_LOSSES = 2  # losses before the extra penalty starts
EXTRA_LOSS_COST = 2.5  # points for the third loss, 4 times that by the fourth, 9 by the fifth


def overall_scores(power: pd.Series, resumes: pd.DataFrame) -> pd.Series:
    """Return each team's strength plus what it earned, minus a penalty for piling up losses.

    The penalty grows with the square of the losses past FREE_LOSSES, so a strong team cannot
    outrun a bad record. It is the same for every team and league.
    """
    extra = (resumes["counted_losses"] - FREE_LOSSES).clip(lower=0)
    penalty = EXTRA_LOSS_COST * extra**2
    return power.reindex(resumes.index) + RESUME_WEIGHT * resumes["score"] - penalty


def full_rankings(games: pd.DataFrame, ratings: pd.Series, committee: pd.Series) -> pd.DataFrame:
    """Return one row per team, best overall first.

    resume_rank is what a team earned: its record, given its schedule. power_rank is
    how strong it looks: margin and efficiency, whatever its record. committee_rank is
    shown only for comparison and is blank for teams outside the committee's top 25.
    """
    resumes = resume_table(games, ratings)
    power = ratings.drop(FCS_TEAM, errors="ignore")
    overall = overall_scores(power, resumes)
    table = pd.DataFrame(
        {
            "overall_rank": overall.rank(ascending=False, method="first").astype(int),
            "resume_rank": resumes["resume_rank"],
            "power_rank": power.rank(ascending=False, method="first").astype(int),
            "committee_rank": committee.reindex(resumes.index).astype("Int64"),
            "conference": conference_names(games).reindex(resumes.index),
            "wins": resumes["wins"],
            "losses": resumes["losses"],
            "score": resumes["score"].round(2),
            "power_rating": power.round(1),
        }
    )
    return table.rename_axis("team").sort_values("overall_rank")


def season_rankings(season: int) -> pd.DataFrame:
    """Return the full rankings for one regular season."""
    games, stats = load_season(season)
    games = games[games["season_type"] == "regular"]
    ratings = power_ratings(games, stats[stats["season_type"] == "regular"])
    committee, _ = final_ranking(build_polls(load_raw("rankings", season)))
    return full_rankings(games, ratings, committee)


def main() -> None:
    """Print and save every team's ranking for one regular season."""
    season = int(sys.argv[1]) if len(sys.argv) > 1 else LAST_SEASON
    table = season_rankings(season)
    print(table.to_string())

    OUTPUT_DIR.mkdir(exist_ok=True)
    path = OUTPUT_DIR / f"rankings_{season}.csv"
    table.to_csv(path)
    print(f"\n{len(table)} teams saved to {path.relative_to(PROJECT_ROOT)}")


if __name__ == "__main__":
    main()
