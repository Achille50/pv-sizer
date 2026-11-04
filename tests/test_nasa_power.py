import copy
import json
import urllib.error
from pathlib import Path

import pytest

from engine.errors import UserError
from solar.nasa_power import fetch_monthly_resource, http_get_json, parse_climatology
from solar.resource import worst_month

FIXTURES = Path(__file__).parent / "fixtures"
SYNTHETIC = json.loads(
    (FIXTURES / "synthetic_nasa_power_climatology.json").read_text(encoding="utf-8"))
REAL_SAMPLE = FIXTURES / "nasa_power_climatology_sample.json"
IRR = "ALLSKY_SFC_SW_DWN"


def parse(data=SYNTHETIC):
    return parse_climatology(data, latitude=6.37, longitude=2.43,
                             retrieved_at="2026-11-04T09:00:00+00:00")


def test_values_pass_through_as_peak_sun_hours():
    assert parse()["monthly_psh_h_per_day"] == [5.0] * 12


def test_monthly_irradiation_uses_the_days_in_each_month():
    r = parse()
    assert r["monthly_irradiation_kwh_m2"][0] == pytest.approx(155.0)   # January
    assert r["monthly_irradiation_kwh_m2"][3] == pytest.approx(150.0)   # April


def test_provenance_and_plane_are_recorded():
    r = parse()
    assert (r["source_kind"], r["provider"]) == ("retrieved", "NASA POWER")
    assert r["database"] == "MERRA2, SYN1DEG"
    assert (r["plane"], r["surface_tilt_deg"]) == ("horizontal", 0.0)
    assert r["license"] == "CC BY 4.0"
    assert r["api_version"] == "v2.10.1"
    assert r["period"] == {"start_year": 2001, "end_year": 2025}
    assert (r["latitude"], r["longitude"], r["elevation_m"]) == (6.37, 2.43, 30.0)


def test_fill_value_is_rejected():
    data = copy.deepcopy(SYNTHETIC)
    data["properties"]["parameter"][IRR]["JAN"] = -999.0
    with pytest.raises(UserError) as info:
        parse(data)
    assert info.value.key == "err.solar_bad_response"


def test_wrong_unit_is_rejected():
    data = copy.deepcopy(SYNTHETIC)
    data["parameters"][IRR]["units"] = "W/m^2"
    with pytest.raises(UserError):
        parse(data)


def test_inconsistent_annual_value_is_rejected():
    data = copy.deepcopy(SYNTHETIC)
    data["properties"]["parameter"][IRR]["ANN"] = 9.0
    with pytest.raises(UserError):
        parse(data)


def test_missing_section_is_rejected():
    data = copy.deepcopy(SYNTHETIC)
    del data["properties"]
    with pytest.raises(UserError):
        parse(data)


def test_temperature_is_optional():
    data = copy.deepcopy(SYNTHETIC)
    del data["properties"]["parameter"]["T2M"]
    assert parse(data)["monthly_temperature_c"] is None


def test_fetch_requests_the_climatology_endpoint_and_ignores_tilt():
    calls = []

    def fetch_json(path, params):
        calls.append((path, params))
        return SYNTHETIC

    r = fetch_monthly_resource(6.37, 2.43, tilt=10, orientation=180, fetch_json=fetch_json)
    path, params = calls[0]
    assert path == "temporal/climatology/point"
    assert params["parameters"] == "ALLSKY_SFC_SW_DWN,T2M"
    assert (r["plane"], r["surface_tilt_deg"]) == ("horizontal", 0.0)


def test_invalid_coordinates_make_no_request():
    calls = []
    with pytest.raises(UserError) as info:
        fetch_monthly_resource(95, 2.43, fetch_json=lambda p, q: calls.append(1))
    assert info.value.key == "err.coordinates_range" and calls == []


def test_errors_name_this_provider():
    def opener(request, timeout):
        raise urllib.error.URLError("down")

    with pytest.raises(UserError) as info:
        http_get_json("x", {}, attempts=1, opener=opener, sleep=lambda s: None)
    assert info.value.params["provider"] == "NASA POWER"


@pytest.mark.skipif(not REAL_SAMPLE.exists(), reason="real NASA sample not available")
def test_real_sample_matches_the_hand_checked_values():
    r = parse(json.loads(REAL_SAMPLE.read_text(encoding="utf-8")))
    index, psh = worst_month(r)
    assert index == 5                                      # June
    assert psh == pytest.approx(4.0159, abs=0.001)
    assert r["monthly_psh_h_per_day"][0] == pytest.approx(4.8245, abs=0.001)
    assert r["period"] == {"start_year": 2001, "end_year": 2025}