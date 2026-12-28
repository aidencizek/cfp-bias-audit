"""Download, cache and clean games and polls from CollegeFootballData.com."""

import json
import os
from collections.abc import Callable
from pathlib import Path

import pandas as pd
import requests
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = PROJECT_ROOT / "data" / "raw"
API_URL = "https://api.collegefootballdata.com"
FIRST_SEASON = 2014  # first year of the College Football Playoff
LAST_SEASON = 2026

# Extra query parameters for each endpoint. Garbage time (late blowout snaps,
# often played by backups) is excluded from the per-game efficiency stats.
ENDPOINT_PARAMS = {
    "games": {"seasonType": "both", "classification": "fbs"},
    "rankings": {"seasonType": "both"},
    "stats/game/advanced": {"seasonType": "both", "excludeGarbageTime": "true"},
}

GAME_COLUMNS = {
    "id": "game_id",
    "season": "season",
    "week": "week",
    "seasonType": "season_type",
    "startDate": "start_date",
    "neutralSite": "neutral_site",
    "conferenceGame": "conference_game",
    "homeTeam": "home_team",
    "homeConference": "home_conference",
    "homeClassification": "home_classification",
    "homePoints": "home_points",
    "awayTeam": "away_team",
    "awayConference": "away_conference",
    "awayClassification": "away_classification",
    "awayPoints": "away_points",
}

TEAM_GAME_COLUMNS = {
    "gameId": "game_id",
    "season": "season",
    "week": "week",
    "team": "team",
    "opponent": "opponent",
}
for side, prefix in [("offense", "off"), ("defense", "def")]:
    TEAM_GAME_COLUMNS |= {
        f"{side}.plays": f"{prefix}_plays",
        f"{side}.ppa": f"{prefix}_epa",
        f"{side}.successRate": f"{prefix}_success_rate",
        f"{side}.explosiveness": f"{prefix}_explosiveness",
        f"{side}.rushingPlays.ppa": f"{prefix}_rush_epa",
        f"{side}.passingPlays.ppa": f"{prefix}_pass_epa",
    }


def fetch_json(endpoint: str, params: dict) -> list[dict]:
    """Request one endpoint from the API and return the parsed response."""
    load_dotenv(PROJECT_ROOT / ".env")
    key = os.environ.get("CFBD_API_KEY")
    if not key:
        raise RuntimeError("CFBD_API_KEY is not set. Add it to the .env file.")

    response = requests.get(
        f"{API_URL}/{endpoint}",
        params=params,
        headers={"Authorization": f"Bearer {key}"},
        timeout=30,
    )
    response.raise_for_status()
    return response.json()


def load_raw(
    endpoint: str,
    season: int,
    cache_dir: Path = RAW_DIR,
    refresh: bool = False,
    fetch: Callable[[str, dict], list[dict]] = fetch_json,
) -> list[dict]:
    """Return one season of an endpoint, downloading only when needed.

    Responses are saved unmodified to cache_dir/<endpoint>_<season>.json, with any
    "/" in the endpoint replaced by "_". Pass refresh=True to download again, which
    the current season needs each week. `fetch` is the download function; tests swap in a fake.
    """
    path = Path(cache_dir) / f"{endpoint.replace('/', '_')}_{season}.json"
    if path.exists() and not refresh:
        return json.loads(path.read_text(encoding="utf-8"))

    records = fetch(endpoint, {"year": season, **ENDPOINT_PARAMS[endpoint]})
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(records), encoding="utf-8")
    return records


def build_games(records: list[dict]) -> pd.DataFrame:
    """One row per completed game, with the home team's scoring margin.

    season_type is "regular", "playoff" or "postseason". The last means ordinary
    bowls, which no rating uses because many players opt out of them.

    The API also supplies Elo ratings and win probabilities. They are left out on
    purpose: they are someone else's model, and this should begin from results.
    """
    games = pd.DataFrame(records, columns=[*GAME_COLUMNS, "completed", "playoff"])
    games["seasonType"] = games["seasonType"].mask(games["playoff"].notna(), "playoff")
    played = games["completed"].eq(True) & games["homePoints"].notna() & games["awayPoints"].notna()
    games = games.loc[played, list(GAME_COLUMNS)].rename(columns=GAME_COLUMNS)
    games["start_date"] = pd.to_datetime(games["start_date"], utc=True)
    games = games.astype({"home_points": int, "away_points": int})
    games["home_margin"] = games["home_points"] - games["away_points"]
    return games.drop_duplicates("game_id").sort_values("start_date").reset_index(drop=True)


def build_polls(records: list[dict]) -> pd.DataFrame:
    """One row per ranked team, per poll, per week."""
    rows = [
        {
            "season": week["season"],
            "season_type": week["seasonType"],
            "week": week["week"],
            "poll": poll["poll"],
            "rank": team["rank"],
            "team": team["school"],
            "conference": team["conference"],
        }
        for week in records
        for poll in week["polls"]
        for team in poll["ranks"]
    ]
    columns = ["season", "season_type", "week", "poll", "rank", "team", "conference"]
    return pd.DataFrame(rows, columns=columns)


def build_team_games(records: list[dict]) -> pd.DataFrame:
    """One row per team per game, with offensive and defensive efficiency.

    EPA (expected points added, which the API calls PPA) measures how much each
    play changed a team's expected points, given down, distance and field position.
    Success rate is the share of plays that kept the offense on schedule. Explosiveness
    is the average EPA of successful plays. "def_" columns are what the opponent's
    offense did, so lower is better for those.
    """
    flat = pd.json_normalize(records).reindex(columns=list(TEAM_GAME_COLUMNS))
    team_games = flat.rename(columns=TEAM_GAME_COLUMNS)
    has_plays = (team_games["off_plays"] > 0) & (team_games["def_plays"] > 0)
    return team_games[has_plays].drop_duplicates(["game_id", "team"]).reset_index(drop=True)


def add_game_info(team_games: pd.DataFrame, games: pd.DataFrame) -> pd.DataFrame:
    """Keep team games from the games table and add each game's context.

    The stats endpoint also returns games between two FCS teams, which are not in
    the games table; the inner merge drops them. is_home is False for both teams
    at a neutral site.
    """
    info = games[
        [
            "game_id",
            "season_type",
            "start_date",
            "neutral_site",
            "home_team",
            "home_classification",
            "away_classification",
        ]
    ]
    merged = team_games.merge(info, on="game_id", how="inner")
    team_is_home = merged["team"] == merged["home_team"]
    merged["is_home"] = team_is_home & ~merged["neutral_site"]
    merged["opponent_classification"] = merged["away_classification"].where(
        team_is_home, merged["home_classification"]
    )
    return merged.drop(columns=["home_team", "home_classification", "away_classification"])


def find_title_games(games: pd.DataFrame, season: int) -> pd.Series:
    """Mark conference title games, which the API does not label the same way each year.

    They start the Friday before December's first Saturday. A title game is the only
    game inside its conference that week, or the only one at a neutral site.
    Army-Navy comes later and is never one.
    """
    december = pd.Timestamp(season, 12, 1, tz="America/New_York")
    friday = december + pd.Timedelta(days=(5 - december.weekday()) % 7 - 1)
    academies = ["Army", "Navy"]
    army_navy = games["home_team"].isin(academies) & games["away_team"].isin(academies)
    late = games[
        (games["season_type"] == "regular")
        & (games["start_date"] >= friday)
        & (games["home_conference"] == games["away_conference"])
        & (games["home_conference"] != "FBS Independents")
        & ~army_navy
    ]
    found = []
    for _, played in late.groupby("home_conference"):
        final_week = played[played["week"] == played["week"].max()]
        neutral = final_week[final_week["neutral_site"]]
        for candidates in [final_week, neutral]:
            if len(candidates) == 1:
                found.append(candidates.index[0])
    return pd.Series(games.index.isin(found), index=games.index)


def load_season(season: int) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return one season's games and per-team efficiency stats."""
    games = build_games(load_raw("games", season))
    games["title_game"] = find_title_games(games, season)
    stats = add_game_info(build_team_games(load_raw("stats/game/advanced", season)), games)
    return games, stats


def main() -> None:
    """Download every season and print a summary to check by eye."""
    for season in range(FIRST_SEASON, LAST_SEASON + 1):
        games, stats = load_season(season)
        polls = build_polls(load_raw("rankings", season))
        print(
            f"{season}: {len(games)} games, {len(polls)} poll rows, "
            f"{stats['game_id'].nunique()} games with stats"
        )


if __name__ == "__main__":
    main()
