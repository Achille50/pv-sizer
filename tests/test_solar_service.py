from datetime import datetime, timedelta, timezone

import pytest

from engine.errors import UserError
from solar.cache import SolarCache, cache_key
from solar.service import Provider, SolarUnavailable, get_solar_resource

START = datetime(2026, 11, 5, 12, 0, tzinfo=timezone.utc)
PVGIS_KEY = cache_key("PVGIS", 6.37, 2.43, 10, 180)
NASA_KEY = cache_key("NASA POWER", 6.37, 2.43, 0, None)   # NASA ignores tilt


class Clock:
    def __init__(self):
        self.now = START

    def __call__(self):
        return self.now


def resource(name, plane="tilted"):
    return {"provider": name, "plane": plane,
            "retrieved_at": "2026-11-05T12:00:00+00:00",
            "monthly_psh_h_per_day": [5.0] * 12}


def provider(name, result, uses_tilt=True):
    """A fake provider that returns `result`, or raises it when it is an exception."""
    calls = []

    def fetch(latitude, longitude, tilt, orientation):
        calls.append((latitude, longitude, tilt, orientation))
        if isinstance(result, Exception):
            raise result
        return result

    return Provider(name, fetch, uses_tilt), calls


def down(name="PVGIS"):
    return UserError("err.solar_unreachable", provider=name, detail="timed out")


def test_first_provider_is_used_and_cached(tmp_path):
    cache = SolarCache(tmp_path, clock=Clock())
    pvgis, calls = provider("PVGIS", resource("PVGIS"))
    outcome = get_solar_resource(6.37, 2.43, 10, 180, providers=(pvgis,), cache=cache)
    assert outcome["resource"]["provider"] == "PVGIS"
    assert (outcome["origin"], outcome["is_fallback"]) == ("live", False)
    assert calls == [(6.37, 2.43, 10, 180)]
    assert cache.lookup(PVGIS_KEY)[1] is True


def test_fresh_cache_avoids_the_network(tmp_path):
    cache = SolarCache(tmp_path, clock=Clock())
    cache.store(PVGIS_KEY, resource("PVGIS"))
    pvgis, calls = provider("PVGIS", resource("PVGIS"))
    outcome = get_solar_resource(6.37, 2.43, 10, 180, providers=(pvgis,), cache=cache)
    assert outcome["origin"] == "cache" and calls == []


def test_falls_back_when_the_first_provider_fails(tmp_path):
    pvgis, _ = provider("PVGIS", down())
    nasa, _ = provider("NASA POWER", resource("NASA POWER", "horizontal"), uses_tilt=False)
    outcome = get_solar_resource(6.37, 2.43, 10, 180, providers=(pvgis, nasa),
                                 cache=SolarCache(tmp_path, clock=Clock()))
    assert outcome["resource"]["provider"] == "NASA POWER"
    assert outcome["resource"]["plane"] == "horizontal"
    assert outcome["is_fallback"] is True
    assert outcome["attempts"][0] == {
        "provider": "PVGIS", "outcome": "failed", "key": "err.solar_unreachable",
        "params": {"provider": "PVGIS", "detail": "timed out"}}
    assert outcome["attempts"][1] == {"provider": "NASA POWER", "outcome": "live"}


def test_missing_coverage_also_triggers_the_fallback():
    pvgis, _ = provider("PVGIS", UserError("err.solar_no_coverage", provider="PVGIS"))
    nasa, _ = provider("NASA POWER", resource("NASA POWER", "horizontal"), uses_tilt=False)
    outcome = get_solar_resource(6.37, 2.43, providers=(pvgis, nasa))
    assert outcome["resource"]["provider"] == "NASA POWER"


def test_fresh_fallback_cache_is_not_used_while_the_first_provider_works(tmp_path):
    cache = SolarCache(tmp_path, clock=Clock())
    cache.store(NASA_KEY, resource("NASA POWER", "horizontal"))
    pvgis, _ = provider("PVGIS", resource("PVGIS"))
    nasa, nasa_calls = provider("NASA POWER", resource("NASA POWER", "horizontal"), False)
    outcome = get_solar_resource(6.37, 2.43, 10, 180, providers=(pvgis, nasa), cache=cache)
    assert outcome["resource"]["provider"] == "PVGIS"
    assert nasa_calls == []


def test_horizontal_provider_ignores_tilt_in_its_cache_key(tmp_path):
    cache = SolarCache(tmp_path, clock=Clock())
    pvgis, _ = provider("PVGIS", down())
    nasa, nasa_calls = provider("NASA POWER", resource("NASA POWER", "horizontal"), False)
    chain = (pvgis, nasa)
    get_solar_resource(6.37, 2.43, 10, 180, providers=chain, cache=cache)
    outcome = get_solar_resource(6.37, 2.43, 20, 90, providers=chain, cache=cache)
    assert len(nasa_calls) == 1                    # the second call reused the cache
    assert outcome["origin"] == "cache" and outcome["is_fallback"] is True


def test_stale_cache_is_used_when_every_provider_fails(tmp_path):
    clock = Clock()
    cache = SolarCache(tmp_path, max_age_days=90, clock=clock)
    cache.store(PVGIS_KEY, resource("PVGIS"))
    clock.now = START + timedelta(days=100)
    chain = (provider("PVGIS", down())[0],
             provider("NASA POWER", down("NASA POWER"), False)[0])
    outcome = get_solar_resource(6.37, 2.43, 10, 180, providers=chain, cache=cache)
    assert outcome["origin"] == "stale_cache"
    assert outcome["resource"]["provider"] == "PVGIS"
    assert outcome["is_fallback"] is False


def test_everything_failing_without_a_cache_raises_a_clear_error():
    chain = (provider("PVGIS", down())[0],
             provider("NASA POWER", down("NASA POWER"), False)[0])
    with pytest.raises(SolarUnavailable) as info:
        get_solar_resource(6.37, 2.43, providers=chain)
    assert info.value.key == "err.solar_unavailable"
    assert [a["outcome"] for a in info.value.attempts] == ["failed", "failed"]
    assert info.value.attempts[1]["params"]["provider"] == "NASA POWER"


def test_programming_errors_are_not_hidden_by_the_fallback():
    pvgis, _ = provider("PVGIS", KeyError("bug"))
    nasa, nasa_calls = provider("NASA POWER", resource("NASA POWER"), False)
    with pytest.raises(KeyError):
        get_solar_resource(6.37, 2.43, providers=(pvgis, nasa))
    assert nasa_calls == []


def test_invalid_input_is_rejected_before_any_request():
    pvgis, calls = provider("PVGIS", resource("PVGIS"))
    with pytest.raises(UserError) as info:
        get_solar_resource(95, 2.43, providers=(pvgis,))
    assert info.value.key == "err.coordinates_range"
    with pytest.raises(UserError) as info:
        get_solar_resource(6.37, 2.43, tilt=120, providers=(pvgis,))
    assert info.value.key == "err.surface_range"
    assert calls == []