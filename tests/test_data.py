import pytest

from cfp_audit.data import (
    add_game_info,
    build_games,
    build_polls,
    build_team_games,
    find_title_games,
    load_raw,
)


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


def test_playoff_games_are_kept_apart_from_bowls():
    playoff = make_game(id=1, seasonType="postseason", playoff={"round": "semifinal"})
    bowl = make_game(id=2, seasonType="postseason", playoff=None)
    season_types = build_games([playoff, bowl]).set_index("game_id")["season_type"]
    assert season_types.to_dict() == {1: "playoff", 2: "postseason"}


def test_title_games_are_found():
    """The only conference game that weekend counts, unless it is Army-Navy."""
    late = {"awayConference": "League A", "startDate": "2025-12-06T20:00:00.000Z", "week": 15}
    title = make_game(id=1, **late)
    earlier = make_game(id=2, awayConference="League A")
    academies = {"homeTeam": "Army", "awayTeam": "Navy", "homeConference": "League A"}
    army_navy = make_game(id=3, **{**late, **academies, "week": 16})
    games = build_games([title, earlier, army_navy])
    assert games.loc[find_title_games(games, 2025), "game_id"].tolist() == [1]


def test_neutral_site_picks_the_title_game():
    late = {"awayConference": "League A", "startDate": "2025-12-06T20:00:00.000Z"}
    games = build_games([make_game(id=1, **late), make_game(id=2, neutralSite=True, **late)])
    assert games.loc[find_title_games(games, 2025), "game_id"].tolist() == [2]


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


def test_endpoint_with_slash_is_cached_as_one_file(tmp_path, fake_fetch):
    load_raw("stats/game/advanced", 2025, cache_dir=tmp_path, fetch=fake_fetch)
    assert (tmp_path / "stats_game_advanced_2025.json").exists()


def test_advanced_stats_exclude_garbage_time(tmp_path, fake_fetch):
    load_raw("stats/game/advanced", 2025, cache_dir=tmp_path, fetch=fake_fetch)
    _, params = fake_fetch.calls[0]
    assert params["excludeGarbageTime"] == "true"


def make_team_game(**changes):
    """A fake API advanced-stats row. Pass keyword arguments to override fields."""
    side = {
        "plays": 60,
        "ppa": 0.25,
        "successRate": 0.48,
        "explosiveness": 1.2,
        "rushingPlays": {"ppa": 0.15},
        "passingPlays": {"ppa": 0.35},
    }
    row = {
        "gameId": 1,
        "season": 2025,
        "week": 1,
        "team": "Home U",
        "opponent": "Away State",
        "offense": side,
        "defense": side | {"ppa": -0.05},
    }
    return row | changes


def test_team_game_stats_are_flattened():
    row = build_team_games([make_team_game()]).iloc[0]
    assert row["off_epa"] == 0.25
    assert row["def_epa"] == -0.05
    assert row["off_pass_epa"] == 0.35


def test_every_team_game_column_has_values():
    """Catches a misspelled name in TEAM_GAME_COLUMNS."""
    assert build_team_games([make_team_game()]).notna().all().all()


def test_team_games_without_plays_are_dropped():
    empty = make_team_game(gameId=2, offense=make_team_game()["offense"] | {"plays": 0})
    assert build_team_games([make_team_game(), empty])["game_id"].tolist() == [1]


def test_no_team_games_gives_empty_table():
    assert build_team_games([]).empty


def make_both_sides():
    """Advanced stats for both teams in the fake game from make_game()."""
    return build_team_games(
        [
            make_team_game(team="Home U", opponent="Away State"),
            make_team_game(team="Away State", opponent="Home U"),
        ]
    )


def test_games_not_in_games_table_are_dropped():
    fcs_only = build_team_games([make_team_game(gameId=99, team="Small College")])
    assert add_game_info(fcs_only, build_games([make_game()])).empty


def test_home_team_is_marked():
    merged = add_game_info(make_both_sides(), build_games([make_game()])).set_index("team")
    assert merged.loc["Home U", "is_home"]
    assert not merged.loc["Away State", "is_home"]


def test_nobody_is_home_at_neutral_site():
    games = build_games([make_game(neutralSite=True)])
    assert not add_game_info(make_both_sides(), games)["is_home"].any()


def test_opponent_classification_is_added():
    games = build_games([make_game(awayClassification="fcs")])
    merged = add_game_info(make_both_sides(), games).set_index("team")
    assert merged.loc["Home U", "opponent_classification"] == "fcs"
    assert merged.loc["Away State", "opponent_classification"] == "fbs"
