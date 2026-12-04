import http.client
import json

import pytest

from engine.errors import UserError
from places.nominatim import (APP_NAME, CACHE_DAYS, MAX_RESULTS, MIN_INTERVAL_S, PlaceSearch,
                              parse_places)
from places.nominatim import http_fetch


RAW = [
    {"lat": "6.36536", "lon": "2.41833", "display_name": "Cotonou, Littoral, Benin", "extra": 1},
    {"lat": "6.4", "lon": "2.5", "display_name": " Cotonou Airport, Benin "},
]


class Clock:
    def __init__(self):
        self.now = 1_000_000.0
        self.sleeps = []

    def time(self):
        return self.now

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.now += seconds


class Fetch:
    """A fake network: records the calls, answers with RAW (or raises)."""
    def __init__(self, answer=None, error=None):
        self.answer, self.error, self.calls = RAW if answer is None else answer, error, []

    def __call__(self, url, user_agent):
        self.calls.append((url, user_agent))
        if self.error:
            raise self.error
        return self.answer


def make(tmp_path, fetch, contact=""):
    clock = Clock()
    return PlaceSearch(tmp_path, contact=contact, fetch=fetch, clock=clock.time,
                       sleep=clock.sleep), clock


def error_key(func):
    with pytest.raises(UserError) as info:
        func()
    return info.value.key


# --- cleaning the answer ---
def test_valid_places_are_kept_cleaned_and_rounded():
    assert parse_places(RAW) == [
        {"name": "Cotonou, Littoral, Benin", "latitude": 6.36536, "longitude": 2.41833},
        {"name": "Cotonou Airport, Benin", "latitude": 6.4, "longitude": 2.5}]


def test_rounding_to_five_decimals():
    raw = [{"lat": "6.123456789", "lon": "-2.987654321", "display_name": "x"}]
    assert parse_places(raw) == [{"name": "x", "latitude": 6.12346, "longitude": -2.98765}]


@pytest.mark.parametrize("item", [
    {"lat": "abc", "lon": "2", "display_name": "x"}, {"lat": "6", "lon": "200", "display_name": "x"},
    {"lat": "91", "lon": "2", "display_name": "x"}, {"lat": "nan", "lon": "2", "display_name": "x"},
    {"lat": "inf", "lon": "2", "display_name": "x"}, {"lat": "6", "lon": "2"},
    {"lat": "6", "lon": "2", "display_name": "   "}, {"lon": "2", "display_name": "x"},
    "text", 42, None, [1, 2]])
def test_unusable_items_are_dropped(item):
    assert parse_places([item]) == []


def test_at_most_five_places_and_long_names_are_cut():
    raw = [{"lat": "1", "lon": "1", "display_name": "n" * 500}] * 8
    places = parse_places(raw)
    assert len(places) == MAX_RESULTS and len(places[0]["name"]) == 200


@pytest.mark.parametrize("raw", [{}, "x", 5, None])
def test_an_answer_that_is_not_a_list_is_rejected(raw):
    with pytest.raises(ValueError):
        parse_places(raw)


# --- the typed query ---
@pytest.mark.parametrize("query", ["", " ", "a", "x" * 121, None, 42])
def test_bad_queries_are_refused_before_any_request(tmp_path, query):
    fetch = Fetch()
    search, _ = make(tmp_path, fetch)
    assert error_key(lambda: search.search(query)) == "err.place_query"
    assert fetch.calls == []


def test_the_request_follows_the_service_rules(tmp_path):
    fetch = Fetch()
    search, _ = make(tmp_path, fetch, contact="me@example.org")
    search.search("  Cotonou   Benin ", "fr")
    url, agent = fetch.calls[0]
    assert url.startswith("https://nominatim.openstreetmap.org/search?")
    for part in ("q=Cotonou+Benin", "format=jsonv2", "limit=5", "accept-language=fr"):
        assert part in url
    assert agent.startswith(APP_NAME) and "me@example.org" in agent


def test_an_unknown_language_falls_back_to_english(tmp_path):
    fetch = Fetch()
    search, _ = make(tmp_path, fetch)
    search.search("Cotonou", "xx")
    assert "accept-language=en" in fetch.calls[0][0]


# --- the cache ---
def test_a_repeated_search_does_not_ask_the_service_again(tmp_path):
    fetch = Fetch()
    search, _ = make(tmp_path, fetch)
    first = search.search("Cotonou")
    assert search.search("  COTONOU ") == first
    assert len(fetch.calls) == 1


def test_another_language_is_another_search(tmp_path):
    fetch = Fetch()
    search, _ = make(tmp_path, fetch)
    search.search("Cotonou", "en")
    search.search("Cotonou", "fr")
    assert len(fetch.calls) == 2


def test_the_cache_survives_a_restart_and_expires(tmp_path):
    fetch = Fetch()
    first, clock = make(tmp_path, fetch)
    first.search("Cotonou")
    second = PlaceSearch(tmp_path, fetch=fetch, clock=clock.time, sleep=clock.sleep)
    second.search("Cotonou")
    assert len(fetch.calls) == 1
    clock.now += (CACHE_DAYS + 1) * 86400
    second.search("Cotonou")
    assert len(fetch.calls) == 2


def test_no_result_is_cached_too(tmp_path):
    fetch = Fetch(answer=[])
    search, _ = make(tmp_path, fetch)
    assert search.search("zzzz") == [] and search.search("zzzz") == []
    assert len(fetch.calls) == 1


def test_a_damaged_cache_file_is_ignored(tmp_path):
    fetch = Fetch()
    search, _ = make(tmp_path, fetch)
    search.search("Cotonou")
    for path in tmp_path.glob("*.json"):
        path.write_text("{ not json", encoding="utf-8")
    assert len(search.search("Cotonou")) == 2 and len(fetch.calls) == 2


def test_a_cache_file_with_bad_places_is_ignored(tmp_path):
    fetch = Fetch()
    search, clock = make(tmp_path, fetch)
    search.search("Cotonou")
    for path in tmp_path.glob("*.json"):
        path.write_text(json.dumps({"saved_at": clock.now,
                                    "places": [{"name": "x", "latitude": 999, "longitude": 0}]}),
                        encoding="utf-8")
    search.search("Cotonou")
    assert len(fetch.calls) == 2


def test_an_unusable_cache_folder_does_not_stop_the_search(tmp_path):
    blocked = tmp_path / "blocked"
    blocked.write_text("a file, not a folder", encoding="utf-8")
    search, _ = make(blocked, Fetch())
    assert len(search.search("Cotonou")) == 2


# --- one request per second ---
def test_requests_are_spaced_by_the_minimum_interval(tmp_path):
    search, clock = make(tmp_path, Fetch())
    search.search("Cotonou")
    search.search("Lokossa")
    assert clock.sleeps == [pytest.approx(MIN_INTERVAL_S)]


def test_no_waiting_when_enough_time_has_passed(tmp_path):
    search, clock = make(tmp_path, Fetch())
    search.search("Cotonou")
    clock.now += 5
    search.search("Lokossa")
    assert clock.sleeps == []


# --- failures ---
@pytest.mark.parametrize("error", [OSError("down"), ValueError("bad json"),
                                   http.client.IncompleteRead(b"x")])
def test_network_problems_become_a_clear_message(tmp_path, error):
    search, _ = make(tmp_path, Fetch(error=error))
    assert error_key(lambda: search.search("Cotonou")) == "err.place_unavailable"


@pytest.mark.parametrize("answer", [{}, "oops", 7])
def test_an_unexpected_answer_becomes_a_clear_message(tmp_path, answer):
    search, _ = make(tmp_path, Fetch(answer=answer))
    assert error_key(lambda: search.search("Cotonou")) == "err.place_unavailable"


def test_a_failure_is_not_cached(tmp_path):
    fetch = Fetch(error=OSError("down"))
    search, _ = make(tmp_path, fetch)
    assert error_key(lambda: search.search("Cotonou")) == "err.place_unavailable"
    fetch.error = None
    assert len(search.search("Cotonou")) == 2 and len(fetch.calls) == 2


@pytest.mark.parametrize("url", [
    "file:///C:/Windows/win.ini", "http://nominatim.openstreetmap.org/search?q=x",
    "https://evil.example.org/search?q=x", "https://nominatim.openstreetmap.org.evil.example/search",
    "ftp://nominatim.openstreetmap.org/search", ""])
def test_only_the_nominatim_address_is_ever_requested(url):
    with pytest.raises(ValueError):
        http_fetch(url, "test-agent")