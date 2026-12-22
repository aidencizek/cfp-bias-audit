import pytest

from cfp_audit.data import build_games, build_polls, load_raw


@pytest.fixture
def fake_fetch():
    """A stand-in for the API that records each request."""

    def fetch(endpoint, params):
        fetch.calls.append((endpoint, params))
        return [{"id": 1, "season": params["year"]}]

    fetch.calls = []
    return fetch


def test_first_load_downloads_and_saves(tmp_path, fake_fetch):
    records = load_raw("games", 2025, cache_dir=tmp_path, fetch=fake_fetch)
    assert records == [{"id": 1, "season": 2025}]
    assert (tmp_path / "games_2025.json").exists()


def test_second_load_uses_cache(tmp_path, fake_fetch):
    first = load_raw("games", 2025, cache_dir=tmp_path, fetch=fake_fetch)
    second = load_raw("games", 2025, cache_dir=tmp_path, fetch=fake_fetch)
    assert first == second
    assert len(fake_fetch.calls) == 1


def test_refresh_downloads_again(tmp_path, fake_fetch):
    load_raw("games", 2025, cache_dir=tmp_path, fetch=fake_fetch)
    load_raw("games", 2025, cache_dir=tmp_path, fetch=fake_fetch, refresh=True)
    assert len(fake_fetch.calls) == 2


def test_seasons_are_cached_separately(tmp_path, fake_fetch):
    load_raw("games", 2024, cache_dir=tmp_path, fetch=fake_fetch)
    load_raw("games", 2025, cache_dir=tmp_path, fetch=fake_fetch)
    assert [params["year"] for _, params in fake_fetch.calls] == [2024, 2025]


def test_games_are_limited_to_fbs(tmp_path, fake_fetch):
    load_raw("games", 2025, cache_dir=tmp_path, fetch=fake_fetch)
    load_raw("rankings", 2025, cache_dir=tmp_path, fetch=fake_fetch)
    games_params, rankings_params = (params for _, params in fake_fetch.calls)
    assert games_params["classification"] == "fbs"
    assert "classification" not in rankings_params


def make_game(**changes):
    """A fake API game. Pass keyword arguments to override fields."""
    game = {
        "id": 1,
        "season": 2025,
        "week": 1,
        "seasonType": "regular",
        "startDate": "2025-09-06T16:00:00.000Z",
        "completed": True,
        "neutralSite": False,
        "conferenceGame": False,
        "homeTeam": "Home U",
        "homeConference": "League A",
        "homeClassification": "fbs",
        "homePoints": 31,
        "homePregameElo": 1700,
        "awayTeam": "Away State",
        "awayConference": "League B",
        "awayClassification": "fbs",
        "awayPoints": 17,
    }
    return game | changes


def test_margin_is_from_home_side():
    assert build_games([make_game()])["home_margin"].iloc[0] == 14


def test_unplayed_games_are_dropped():
    unplayed = make_game(id=2, completed=False, homePoints=None, awayPoints=None)
    assert build_games([make_game(), unplayed])["game_id"].tolist() == [1]


def test_duplicate_games_are_dropped():
    assert len(build_games([make_game(), make_game()])) == 1


def test_games_are_in_date_order():
    earlier = make_game(id=2, startDate="2025-08-30T16:00:00.000Z")
    assert build_games([make_game(), earlier])["game_id"].tolist() == [2, 1]


def test_outside_ratings_are_not_kept():
    assert not any("elo" in col.lower() for col in build_games([make_game()]).columns)


def test_no_games_gives_empty_table():
    assert build_games([]).empty


def test_every_cleaned_column_has_values():
    """Catches a misspelled name in GAME_COLUMNS, which pandas fills with blanks."""
    games = build_games([make_game()])
    assert games.notna().all().all()


def test_polls_have_one_row_per_ranked_team():
    ranks = [
        {"rank": 1, "school": "Home U", "conference": "League A"},
        {"rank": 2, "school": "Away State", "conference": "League B"},
    ]
    week = {
        "season": 2025,
        "seasonType": "regular",
        "week": 1,
        "polls": [{"poll": "Poll A", "ranks": ranks}, {"poll": "Poll B", "ranks": ranks[:1]}],
    }
    polls = build_polls([week])
    assert len(polls) == 3
    assert polls.loc[polls["poll"] == "Poll A", "team"].tolist() == ["Home U", "Away State"]
