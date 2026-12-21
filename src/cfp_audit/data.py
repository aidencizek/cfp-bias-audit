"""Download and cache games and polls from CollegeFootballData.com."""

import json
import os
from collections.abc import Callable
from pathlib import Path

import requests
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = PROJECT_ROOT / "data" / "raw"
API_URL = "https://api.collegefootballdata.com"
FIRST_SEASON = 2014  # first year of the College Football Playoff
LAST_SEASON = 2026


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
