import pytest

from cfp_audit.data import load_raw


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
