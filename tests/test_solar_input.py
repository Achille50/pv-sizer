import pytest

from engine.errors import UserError
from solar.resource import manual_resource
from solar.service import Provider
from web.solar_input import (default_surface, parse_location, parse_manual_psh,
                             resolve_solar, solar_warnings, solar_view)


def resource(name="PVGIS", plane="tilted"):
    return {"source_kind": "retrieved", "provider": name, "plane": plane,
            "monthly_psh_h_per_day": [5.0] * 12}


def provider(name, result, uses_tilt=True):
    calls = []

    def fetch(latitude, longitude, tilt, orientation):
        calls.append((latitude, longitude, tilt, orientation))
        return result

    return Provider(name, fetch, uses_tilt), calls


def values(**changes):
    base = {"latitude": "6.37", "longitude": "2.43", "tilt": "", "orientation": "",
            "manual_solar": "", "psh": [""] * 12}
    base.update(changes)
    return base


def key_of(call):
    with pytest.raises(UserError) as info:
        call()
    return info.value


# --- default surface ---
@pytest.mark.parametrize("latitude, expected", [
    (6.37, (10, 180)), (0, (10, 180)), (35.4, (35, 180)),
    (70, (60, 180)), (-20.2, (20, 0)),
])
def test_default_surface(latitude, expected):
    assert default_surface(latitude) == expected


# --- location ---
def test_location_uses_defaults_for_blank_tilt_and_orientation():
    assert parse_location(values()) == (6.37, 2.43, 10, 180)


def test_location_accepts_decimal_commas_and_explicit_angles():
    v = values(latitude="6,37", longitude="2,43", tilt="15", orientation="170")
    assert parse_location(v) == (6.37, 2.43, 15, 170)


def test_missing_location_is_reported():
    assert key_of(lambda: parse_location(values(latitude=""))).key == "err.location_required"
    assert key_of(lambda: parse_location(values(longitude=""))).key == "err.location_required"


@pytest.mark.parametrize("changes, key", [
    ({"latitude": "abc"}, "err.lat_nan"),
    ({"longitude": "abc"}, "err.lon_nan"),
    ({"tilt": "abc"}, "err.tilt_nan"),
    ({"orientation": "abc"}, "err.orientation_nan"),
])
def test_non_numeric_location_values_are_named(changes, key):
    assert key_of(lambda: parse_location(values(**changes))).key == key


# --- manual monthly values ---
def test_manual_values_are_parsed():
    assert parse_manual_psh(values(psh=["4,5"] * 12)) == [4.5] * 12


def test_incomplete_manual_values_name_the_month():
    error = key_of(lambda: parse_manual_psh(values(psh=["4.5"] * 11 + [""])))
    assert error.key == "err.psh_month_nan" and error.params["month"] == "Dec"


def test_out_of_range_manual_value_names_the_month():
    error = key_of(lambda: parse_manual_psh(values(psh=["4.5"] * 5 + ["13"] + ["4.5"] * 6)))
    assert error.key == "err.psh_month_range" and error.params["month"] == "Jun"


# --- resolving the data source ---
def test_location_triggers_an_automatic_fetch():
    pvgis, calls = provider("PVGIS", resource())
    outcome = resolve_solar(values(), providers=(pvgis,))
    assert calls == [(6.37, 2.43, 10, 180)]
    assert outcome["origin"] == "live"
    assert outcome["resource"]["provider"] == "PVGIS"


def test_manual_override_skips_the_providers_and_is_labelled():
    pvgis, calls = provider("PVGIS", resource())
    outcome = resolve_solar(values(manual_solar="on", psh=["4.5"] * 12), providers=(pvgis,))
    assert calls == []
    assert outcome["origin"] == "manual"
    assert outcome["resource"]["source_kind"] == "manual"
    assert outcome["resource"]["provider"] == "user"
    assert outcome["resource"]["monthly_psh_h_per_day"] == [4.5] * 12


def test_manual_override_takes_precedence_over_a_typed_location():
    pvgis, calls = provider("PVGIS", resource())
    resolve_solar(values(manual_solar="on", psh=["4.5"] * 12), providers=(pvgis,))
    assert calls == []


def test_old_single_value_is_treated_as_manual_data():
    pvgis, calls = provider("PVGIS", resource())
    outcome = resolve_solar({"peak_sun_hours": "5"}, providers=(pvgis,))
    assert calls == [] and outcome["origin"] == "manual"
    assert outcome["resource"]["monthly_psh_h_per_day"] == [5.0] * 12


def test_old_twelve_values_are_treated_as_manual_data():
    outcome = resolve_solar({"psh": ["5"] * 12}, providers=())
    assert outcome["origin"] == "manual"


def test_nothing_to_go_on_asks_for_a_location():
    assert key_of(lambda: resolve_solar(values(latitude="", longitude=""),
                                        providers=())).key == "err.location_required"


def test_out_of_range_coordinates_are_rejected_before_any_request():
    pvgis, calls = provider("PVGIS", resource())
    error = key_of(lambda: resolve_solar(values(latitude="95"), providers=(pvgis,)))
    assert error.key == "err.coordinates_range" and calls == []


# --- warnings ---
def outcome_of(res, origin="live", fallback=False):
    return {"resource": res, "origin": origin, "is_fallback": fallback, "attempts": []}


def test_no_warnings_for_fresh_pvgis_data():
    assert solar_warnings(outcome_of(resource())) == []


def test_fallback_data_warns_about_provider_and_plane():
    nasa = resource("NASA POWER", "horizontal")
    assert solar_warnings(outcome_of(nasa, fallback=True)) == ["fallback", "horizontal_plane"]


def test_stale_data_is_flagged():
    assert solar_warnings(outcome_of(resource(), origin="stale_cache")) == ["stale"]


def test_manual_data_is_flagged():
    assert solar_warnings(outcome_of(manual_resource([5.0] * 12), origin="manual")) == ["manual"]

def test_solar_view_exposes_the_design_month():
    psh = [5.0] * 12
    psh[5] = 3.0
    view = solar_view(outcome_of(manual_resource(psh), origin="manual"))
    assert view["design_month"] == 5 and view["design_psh"] == 3.0
    assert view["warnings"] == ["manual"]