"""Compare the playoff committee's final rankings with what teams earned."""

import numpy as np
import pandas as pd
from scipy.stats import norm

from cfp_audit.data import FIRST_SEASON, LAST_SEASON, build_polls, load_raw, load_season
from cfp_audit.ratings import power_ratings
from cfp_audit.resume import resume_table

COMMITTEE = "Playoff Committee Rankings"
SKIPPED_SEASONS = {2020}  # leagues barely played each other, so resumes mean little
INELIGIBLE = {2023: ["James Madison"]}  # new to FBS, so the committee could not rank them
UNRANKED = 26  # the committee ranks 25 teams; everyone else ties for 26th
POWER_LEAGUES = ["SEC", "Big Ten", "Big 12", "ACC"]
SMALLER_LEAGUES = "Smaller leagues"
# Two ways to score a resume. "points" uses this project's own loss rules. "record"
# uses only wins, losses and schedule, so a finding that holds for both does not
# depend on those rules. Each number is the random error that makes a simulated fair
# committee disagree with the resumes as much as the real one does.
FAIR_NOISE = {"points": 1.2, "record": 0.4}


def final_ranking(polls: pd.DataFrame) -> tuple[pd.Series, int]:
    """Return the committee's last ranking before the postseason, and its week."""
    polls = polls[(polls["poll"] == COMMITTEE) & (polls["season_type"] == "regular")]
    week = polls["week"].max()
    return polls[polls["week"] == week].set_index("team")["rank"], week


def league_group(team: str, conference: str, season: int) -> str:
    """Label a team by power league, or as part of the smaller leagues.

    The Pac-12 was a power league until it broke up after 2023.
    """
    if team == "Notre Dame":
        return team
    if conference in POWER_LEAGUES or (conference == "Pac-12" and season < 2024):
        return conference
    return SMALLER_LEAGUES


def conference_names(games: pd.DataFrame) -> pd.Series:
    """Return the conference name of every team in the games table."""
    home = games.set_index("home_team")["home_conference"]
    away = games.set_index("away_team")["away_conference"]
    names = pd.concat([home, away])
    return names[~names.index.duplicated()]


def audit_season(season: int, handicap: float = 0, method: str = "points") -> pd.DataFrame:
    """Return every team's resume beside its final committee rank.

    handicap lowers every smaller-league team's rating by that many points, to test
    whether the results depend on those ratings being exactly right, method picks
    how resumes are scored: "points" or "record".
    """
    games, stats = load_season(season)
    ranking, week = final_ranking(build_polls(load_raw("rankings", season)))

    # Each ranking came out before its own week's games, so use only earlier weeks
    games = games[(games["season_type"] == "regular") & (games["week"] < week)]
    stats = stats[(stats["season_type"] == "regular") & (stats["week"] < week)]

    conferences = conference_names(games)
    groups = pd.Series({t: league_group(t, name, season) for t, name in conferences.items()})
    ratings = power_ratings(games, stats)
    ratings -= handicap * (groups.reindex(ratings.index) == SMALLER_LEAGUES)

    table = resume_table(games, ratings).rename_axis("team").reset_index()
    table = table[~table["team"].isin(INELIGIBLE.get(season, []))].copy()
    if method == "record":
        table["score"] = -norm.ppf(table["benchmark_chance"].clip(1e-9, 1 - 1e-9))
        table["resume_rank"] = table["benchmark_chance"]
    table["resume_rank"] = table["resume_rank"].rank()
    table["noise"] = FAIR_NOISE[method]

    table["group"] = table["team"].map(groups)
    table["power"] = table["team"].map(ratings)
    table["season"] = season
    table["committee_rank"] = table["team"].map(ranking).fillna(UNRANKED)
    return table


def rank_gaps(resume_rank: pd.Series, committee_rank: pd.Series) -> pd.Series:
    """Return how many spots higher the committee had each team than its resume.

    Both ranks stop at 26, so the gaps in one season always add up to zero: moving
    one team up means moving others down.
    """
    return resume_rank.clip(upper=UNRANKED) - committee_rank.clip(upper=UNRANKED)


def fair_gaps(audit: pd.DataFrame, draws: int = 500, seed: int = 0) -> pd.Series:
    """Return the average gap each team would get from a fair but imperfect committee.

    That committee sees every resume with some random error and ignores conference.
    Its gaps are not all zero: the team with the best resume can only be ranked
    lower, so leagues with many top teams look mistreated even when they are not.
    """
    rng = np.random.default_rng(seed)
    total = pd.Series(0.0, index=audit.index)
    for _ in range(draws):
        seen = audit["score"] + audit["noise"] * rng.normal(0, 1, len(audit))
        fair_rank = seen.groupby(audit["season"]).rank(ascending=False)
        total += rank_gaps(audit["resume_rank"], fair_rank)
    return total / draws


def group_table(audit: pd.DataFrame, draws: int = 2000, seed: int = 0) -> pd.DataFrame:
    """Return how far the committee moved each group beyond what a fair one would.

    bias is in ranking spots per team, counting teams in either top 25. Positive
    means ranked higher than earned. low and high are its 95% range, found by
    picking seasons at random with repeats.
    """
    gap = rank_gaps(audit["resume_rank"], audit["committee_rank"])
    counted = (audit["resume_rank"] < UNRANKED) | (audit["committee_rank"] < UNRANKED)
    parts = pd.DataFrame(
        {
            "season": audit["season"],
            "group": audit["group"],
            "teams": counted.astype(int),
            "gap": gap,
            "extra": gap - fair_gaps(audit),
        }
    )
    totals = parts.groupby(["season", "group"]).sum().unstack(fill_value=0)
    picks = np.random.default_rng(seed).integers(0, len(totals), (draws, len(totals)))
    resampled = pd.DataFrame(
        [totals["extra"].iloc[p].sum() / totals["teams"].iloc[p].sum() for p in picks]
    )
    teams = totals["teams"].sum()
    table = pd.DataFrame(
        {
            "teams": teams,
            "raw_gap": totals["gap"].sum() / teams,
            "bias": totals["extra"].sum() / teams,
            "low": resampled.quantile(0.025),
            "high": resampled.quantile(0.975),
        }
    )
    return table.sort_values("bias", ascending=False)


def audit_all(handicap: float = 0, method: str = "points") -> pd.DataFrame:
    """Return the audit of every season in one table."""
    seasons = [s for s in range(FIRST_SEASON, LAST_SEASON + 1) if s not in SKIPPED_SEASONS]
    return pd.concat([audit_season(s, handicap, method) for s in seasons], ignore_index=True)


def main() -> None:
    """Print the audit by league and the largest single disagreements."""
    audit = audit_all()
    print(group_table(audit).round(1).to_string())

    audit["gap"] = rank_gaps(audit["resume_rank"], audit["committee_rank"]).astype(int)
    columns = ["season", "team", "group", "wins", "losses", "resume_rank", "committee_rank", "gap"]
    ordered = audit.sort_values("gap")[columns].astype({"resume_rank": int, "committee_rank": int})
    print("\nRanked lowest compared with resume (26 = unranked)")
    print(ordered.head(8).to_string(index=False))
    print("\nRanked highest compared with resume")
    print(ordered.tail(8).iloc[::-1].to_string(index=False))


if __name__ == "__main__":
    main()
