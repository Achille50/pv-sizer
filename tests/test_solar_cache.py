from datetime import datetime, timedelta, timezone

from solar.cache import SolarCache, cache_key

START = datetime(2026, 11, 3, 12, 0, tzinfo=timezone.utc)
RESOURCE = {"provider": "PVGIS", "monthly_psh_h_per_day": [5.0] * 12}


class Clock:
    def __init__(self):
        self.now = START

    def __call__(self):
        return self.now


def key(provider="PVGIS", lat=6.37):
    return cache_key(provider, lat, 2.43, 10, 180)


def test_stored_result_is_returned_fresh(tmp_path):
    cache = SolarCache(tmp_path, clock=Clock())
    cache.store(key(), RESOURCE)
    assert cache.lookup(key()) == (RESOURCE, True)


def test_old_result_is_returned_but_marked_stale(tmp_path):
    clock = Clock()
    cache = SolarCache(tmp_path, max_age_days=90, clock=clock)
    cache.store(key(), RESOURCE)
    clock.now = START + timedelta(days=91)
    assert cache.lookup(key()) == (RESOURCE, False)


def test_missing_entry_gives_none(tmp_path):
    assert SolarCache(tmp_path).lookup(key()) is None


def test_damaged_file_is_ignored(tmp_path):
    cache = SolarCache(tmp_path, clock=Clock())
    cache.store(key(), RESOURCE)
    for path in tmp_path.glob("*.json"):
        path.write_text("{ not json", encoding="utf-8")
    assert cache.lookup(key()) is None


def test_providers_and_locations_do_not_share_entries(tmp_path):
    cache = SolarCache(tmp_path, clock=Clock())
    cache.store(key("PVGIS"), RESOURCE)
    assert cache.lookup(key("NASA POWER")) is None
    assert cache.lookup(key(lat=7.5)) is None


def test_nearby_coordinates_share_an_entry():
    assert cache_key("PVGIS", 6.371, 2.43, 10, 180) == cache_key("PVGIS", 6.374, 2.43, 10, 180)


def test_unwritable_cache_does_not_raise(tmp_path):
    blocker = tmp_path / "file"
    blocker.write_text("x", encoding="utf-8")
    SolarCache(blocker / "sub", clock=Clock()).store(key(), RESOURCE)   # must not raise