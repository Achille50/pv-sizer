import copy
import json
import urllib.error
from pathlib import Path
import http.client
import pytest

from engine.errors import UserError
from solar.pvgis import fetch_monthly_resource, http_get_json
from solar.resource import (average_days_per_month, manual_resource,
                            parse_pvgis_performance, worst_month)

FIXTURES = Path(__file__).parent / "fixtures"
SYNTHETIC = json.loads(
    (FIXTURES / "synthetic_pvgis_v6_response.json").read_text(encoding="utf-8"))
REAL_SAMPLE = FIXTURES / "pvgis_v6_performance_2014_2024.json"
IRR = "monthly_global_inclined_irradiance_before_reflectivity_summary"
YEARLY = "yearly_average_global_inclined_irradiance_before_reflectivity"
CLEAR_SKY = "CLEAR-SKY [Hofierka et al. (2002)]"


def parse(data=SYNTHETIC):
    return parse_pvgis_performance(
        data, latitude=6.37, longitude=2.43, tilt=10, orientation=180,
        database="SARAH-3", retrieved_at="2026-11-03T20:00:00+00:00")


def fake_fetch(sources=("SARAH-3", "ERA5", CLEAR_SKY), performance=SYNTHETIC):
    calls = []

    def fetch_json(path, params):
        calls.append((path, params))
        if path.startswith("coverage"):
            return {"irradiance_sources": list(sources)}
        return performance

    fetch_json.calls = calls
    return fetch_json


class FakeResponse:
    def __init__(self, body):
        self.body = body

    def read(self):
        return self.body

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


# --- days per month ---
def test_average_days_in_a_normal_year():
    days = average_days_per_month(2021, 2021)
    assert days[1] == 28 and sum(days) == 365


def test_average_days_over_leap_and_normal_years():
    assert average_days_per_month(2020, 2020)[1] == 29
    assert average_days_per_month(2014, 2024)[1] == pytest.approx((8 * 28 + 3 * 29) / 11)


# --- parsing ---
def test_peak_sun_hours_from_monthly_irradiation():
    assert parse()["monthly_psh_h_per_day"] == pytest.approx([5.0] * 12)


def test_provenance_is_recorded():
    r = parse()
    assert (r["source_kind"], r["provider"], r["database"]) == ("retrieved", "PVGIS", "SARAH-3")
    assert r["api_version"] == "v6"
    assert r["period"] == {"start_year": 2021, "end_year": 2021}
    assert r["retrieved_at"] == "2026-11-03T20:00:00+00:00"
    assert (r["latitude"], r["longitude"]) == (6.37, 2.43)
    assert r["monthly_temperature_c"][0] == 26.0


def test_worst_month_is_found():
    data = copy.deepcopy(SYNTHETIC)
    data["statistics"][IRR]["value"][5] = 90.0           # June: 90 / 30 = 3.0 h/day
    data["statistics"][YEARLY]["value"] = 1765.0
    index, psh = worst_month(parse(data))
    assert index == 5 and psh == pytest.approx(3.0)


def test_inconsistent_totals_are_rejected():
    data = copy.deepcopy(SYNTHETIC)
    data["statistics"][YEARLY]["value"] = 2500.0
    with pytest.raises(UserError) as info:
        parse(data)
    assert info.value.key == "err.solar_bad_response"


def test_wrong_unit_is_rejected():
    data = copy.deepcopy(SYNTHETIC)
    data["statistics"][IRR]["units"] = "W/m2"
    with pytest.raises(UserError):
        parse(data)


def test_missing_section_is_rejected():
    data = copy.deepcopy(SYNTHETIC)
    del data["statistics"]
    with pytest.raises(UserError):
        parse(data)


def test_temperature_is_optional_and_accepts_the_unit_key_variant():
    data = copy.deepcopy(SYNTHETIC)
    block = data["statistics"]["average_temperature_per_month"]
    block["unit"] = block.pop("units")
    assert parse(data)["monthly_temperature_c"] is not None
    del data["statistics"]["average_temperature_per_month"]
    assert parse(data)["monthly_temperature_c"] is None


@pytest.mark.skipif(not REAL_SAMPLE.exists(), reason="real PVGIS sample not available")
def test_real_sample_matches_the_hand_checked_values():
    r = parse(json.loads(REAL_SAMPLE.read_text(encoding="utf-8")))
    index, psh = worst_month(r)
    assert index == 5                                   # June
    assert psh == pytest.approx(4.30, abs=0.01)
    assert r["annual_irradiation_kwh_m2"] == pytest.approx(2034.48, abs=0.01)
    assert r["period"] == {"start_year": 2014, "end_year": 2024}


# --- manual data ---
def test_manual_resource_is_marked_as_user_provided():
    r = manual_resource([5.0] * 12)
    assert r["source_kind"] == "manual" and r["provider"] == "user"
    assert r["database"] is None


def test_manual_resource_validates_values():
    with pytest.raises(UserError) as info:
        manual_resource([5.0] * 11)
    assert info.value.key == "err.psh_range"


# --- the fetch flow (no network) ---
def test_sarah3_is_preferred():
    fetch = fake_fetch()
    r = fetch_monthly_resource(6.37, 2.43, fetch_json=fetch)
    assert r["database"] == "SARAH-3"
    assert fetch.calls[1][1]["irradiance_source"] == "SARAH-3"
    assert fetch.calls[1][1]["surface_tilt"] == 10.0


def test_era5_is_used_when_sarah3_is_missing():
    r = fetch_monthly_resource(6.37, 2.43, fetch_json=fake_fetch(sources=("ERA5", CLEAR_SKY)))
    assert r["database"] == "ERA5"


def test_clear_sky_alone_is_never_used():
    fetch = fake_fetch(sources=(CLEAR_SKY,))
    with pytest.raises(UserError) as info:
        fetch_monthly_resource(6.37, 2.43, fetch_json=fetch)
    assert info.value.key == "err.solar_no_coverage"
    assert len(fetch.calls) == 1                        # no performance request was made


def test_invalid_coordinates_make_no_request():
    fetch = fake_fetch()
    with pytest.raises(UserError) as info:
        fetch_monthly_resource(95, 2.43, fetch_json=fetch)
    assert info.value.key == "err.coordinates_range"
    assert fetch.calls == []


def test_invalid_surface_angles_are_rejected():
    with pytest.raises(UserError) as info:
        fetch_monthly_resource(6.37, 2.43, tilt=120, fetch_json=fake_fetch())
    assert info.value.key == "err.surface_range"


def test_malformed_coverage_response_is_reported():
    with pytest.raises(UserError) as info:
        fetch_monthly_resource(6.37, 2.43, fetch_json=lambda path, params: {})
    assert info.value.key == "err.solar_bad_response"


# --- the HTTP layer (fake network) ---
def test_http_retries_then_succeeds():
    attempts = []

    def opener(request, timeout):
        attempts.append(1)
        if len(attempts) < 3:
            raise urllib.error.URLError("handshake timed out")
        return FakeResponse(b'{"ok": true}')

    result = http_get_json("coverage/x", {"a": 1}, opener=opener, sleep=lambda s: None)
    assert result == {"ok": True} and len(attempts) == 3


def test_http_gives_up_with_a_translatable_error():
    def opener(request, timeout):
        raise urllib.error.URLError("handshake timed out")

    with pytest.raises(UserError) as info:
        http_get_json("x", {}, attempts=2, opener=opener, sleep=lambda s: None)
    assert info.value.key == "err.solar_unreachable"
    assert "handshake" in info.value.params["detail"]


def test_http_does_not_retry_a_rejected_request():
    attempts = []

    def opener(request, timeout):
        attempts.append(1)
        raise urllib.error.HTTPError(request.full_url, 422, "Unprocessable", {}, None)

    with pytest.raises(UserError):
        http_get_json("x", {}, opener=opener, sleep=lambda s: None)
    assert len(attempts) == 1

def test_http_retries_when_the_server_drops_the_connection():
    attempts = []

    def opener(request, timeout):
        attempts.append(1)
        if len(attempts) == 1:
            raise http.client.RemoteDisconnected(
                "Remote end closed connection without response")
        return FakeResponse(b'{"ok": true}')

    assert http_get_json("x", {}, opener=opener, sleep=lambda s: None) == {"ok": True}
    assert len(attempts) == 2


def test_http_reports_unreadable_responses():
    def opener(request, timeout):
        return FakeResponse(b"not json")

    with pytest.raises(UserError) as info:
        http_get_json("x", {}, attempts=2, opener=opener, sleep=lambda s: None)
    assert info.value.key == "err.solar_unreachable"


def test_pvgis_data_is_marked_as_tilted_plane():
    assert parse()["plane"] == "tilted"