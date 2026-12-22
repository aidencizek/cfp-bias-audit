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

    Responses are saved unmodified to cache_dir/<endpoint>_<season>.json. Pass
    refresh=True to download again, which the current season needs each week.
    `fetch` is the download function; tests swap in a fake.
    """
    path = Path(cache_dir) / f"{endpoint}_{season}.json"
    if path.exists() and not refresh:
        return json.loads(path.read_text(encoding="utf-8"))

    params = {"year": season, "seasonType": "both"}
    if endpoint == "games":
        params["classification"] = "fbs"
    records = fetch(endpoint, params)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(records), encoding="utf-8")
    return records


def build_games(records: list[dict]) -> pd.DataFrame:
    """One row per completed game, with the home team's scoring margin.

    The API also supplies Elo ratings and win probabilities. They are left out on
    purpose: they are someone else's model, and this should begin from results.
    """
    games = pd.DataFrame(records, columns=[*GAME_COLUMNS, "completed"])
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


def main() -> None:
    """Download every season and print a summary to check by eye."""
    for season in range(FIRST_SEASON, LAST_SEASON + 1):
        games = build_games(load_raw("games", season))
        polls = build_polls(load_raw("rankings", season))
        print(f"{season}: {len(games)} games, polls: {sorted(polls['poll'].unique())}")


if __name__ == "__main__":
    main()
