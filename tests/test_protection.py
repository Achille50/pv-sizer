import pytest

from engine.cables import default_cable_settings, size_cables
from engine.protection import (AC_BREAKER_RATINGS_A, DC_DEVICE_RATINGS_A, DEVICES,
                               STRING_FUSE_RATINGS_A, size_protection, smallest_rating)

OFFGRID_RESULT = {
    "system_voltage_v": 24,
    "array": {"series": 4, "parallel": 1, "installed_wp": 400, "array_isc_a": 6.0,
              "string_voc_cold_v": 91.96},
    "controller_required_current_a": 20.8333,
}
OFFGRID_SPECS = {"module": {"isc": 6.0, "imp": 5.55, "vmp": 18.0, "max_series_fuse_a": 15},
                 "inverter": {"continuous_w": 1500, "efficiency": 0.9}}
OFFGRID_SETTINGS = default_cable_settings("offgrid")

MULTI_RESULT = {"array": {"series": 7, "parallel": 3, "installed_wp": 8400,
                          "array_isc_a": 30.0, "string_voc_cold_v": 358.4}}
MULTI_SPECS = {"module": {"isc": 10.0, "imp": 9.76, "vmp": 41.0, "max_series_fuse_a": 20},
               "inverter": {"ac_power_w": 8000}}
GRID_SETTINGS = default_cable_settings("grid")


def offgrid():
    return size_protection("offgrid", OFFGRID_RESULT, OFFGRID_SPECS, OFFGRID_SETTINGS)


def multi(module=None, result=MULTI_RESULT):
    specs = {**MULTI_SPECS, "module": {**MULTI_SPECS["module"], **(module or {})}}
    return size_protection("grid", result, specs, GRID_SETTINGS)


def device(protection, name):
    return next(d for d in protection["devices"] if d["name"] == name)


def note_keys(dev):
    return [note["key"] for note in dev["notes"]]


# --- rating lists ---
@pytest.mark.parametrize("minimum, ratings, expected", [
    (7.5, DC_DEVICE_RATINGS_A, 10), (10, DC_DEVICE_RATINGS_A, 10),
    (10.01, DC_DEVICE_RATINGS_A, 16), (400.01, DC_DEVICE_RATINGS_A, None),
    (0.5, STRING_FUSE_RATINGS_A, 1), (6.52, AC_BREAKER_RATINGS_A, 10)])
def test_the_smallest_rating_at_or_above_the_minimum(minimum, ratings, expected):
    assert smallest_rating(minimum, ratings) == expected


def test_rating_lists_are_increasing():
    for ratings in (STRING_FUSE_RATINGS_A, DC_DEVICE_RATINGS_A, AC_BREAKER_RATINGS_A):
        assert list(ratings) == sorted(set(ratings))


# --- an off-grid system (hand-calculated) ---
def test_offgrid_devices_follow_the_system_type():
    assert [d["name"] for d in offgrid()["devices"]] == list(DEVICES["offgrid"])


def test_one_string_needs_no_string_fuse():
    d = device(offgrid(), "pv_strings")
    assert (d["status"], d["suggested_rating_a"], d["count"]) == ("not_required", None, 1)
    assert note_keys(d) == ["prot.note.string_not_required"]


def test_array_device_follows_the_sub_array_rule():
    d = device(offgrid(), "pv_array")
    assert d["min_rating_a"] == pytest.approx(7.5)        # 1.25 x 6 A
    assert d["max_rating_a"] == pytest.approx(14.4)       # 2.4 x 6 A
    assert (d["suggested_rating_a"], d["status"]) == (10, "pass")
    assert d["voltage_min_v"] == 91.96


def test_controller_and_battery_devices_cover_their_design_currents():
    p = offgrid()
    assert device(p, "controller_battery")["suggested_rating_a"] == 25    # 20.83 A
    battery = device(p, "battery_inverter")
    assert battery["suggested_rating_a"] == 80                            # 1500 / (24 x 0.9) = 69.4 A
    assert battery["max_rating_a"] is None and battery["voltage_min_v"] == 24
    assert "prot.note.battery_voltage" in note_keys(battery)


def test_ac_breaker():
    d = device(offgrid(), "ac_output")
    assert (d["suggested_rating_a"], d["voltage_min_v"]) == (10, 230)     # 1500 W / 230 V = 6.5 A


def test_ratings_are_exported_by_circuit():
    p = offgrid()
    assert p["overall"] == "pass"
    assert p["ratings"] == {"pv_array": 10, "controller_battery": 25,
                            "battery_inverter": 80, "ac_output": 10}


# --- several strings (hand-calculated) ---
def test_three_strings_need_string_fuses_limited_by_the_module():
    d = device(multi(), "pv_strings")
    assert (d["status"], d["count"]) == ("pass", 3)
    assert d["min_rating_a"] == pytest.approx(15)         # 1.5 x 10 A
    assert d["max_rating_a"] == 20                        # the module limit is below 2.4 x 10 A
    assert d["suggested_rating_a"] == 15
    assert "prot.note.module_limit_applied" in note_keys(d)
    assert d["voltage_min_v"] == 358.4


def test_two_strings_still_need_none():
    result = {"array": {**MULTI_RESULT["array"], "parallel": 2, "array_isc_a": 20.0}}
    assert device(multi(result=result), "pv_strings")["status"] == "not_required"


def test_array_and_ac_devices_of_the_grid_system():
    p = multi()
    assert [d["name"] for d in p["devices"]] == list(DEVICES["grid"])
    array = device(p, "pv_array")
    assert array["min_rating_a"] == pytest.approx(37.5)
    assert (array["max_rating_a"], array["suggested_rating_a"]) == (72, 40)
    ac = device(p, "ac_output")
    assert ac["min_rating_a"] == pytest.approx(8000 / 230)    # 34.8 A
    assert ac["suggested_rating_a"] == 40


def test_the_upper_limit_without_module_data_is_2_4_times_isc_and_warns():
    specs_module = {"isc": 10.0, "imp": 9.76, "vmp": 41.0}
    specs = {**MULTI_SPECS, "module": specs_module}
    d = device(size_protection("grid", MULTI_RESULT, specs, GRID_SETTINGS), "pv_strings")
    assert d["max_rating_a"] == pytest.approx(24)
    assert "prot.note.module_limit_unknown" in note_keys(d)


def test_a_module_limit_below_the_minimum_rating_fails():
    p = multi(module={"max_series_fuse_a": 12})
    d = device(p, "pv_strings")
    assert d["status"] == "fail" and d["suggested_rating_a"] == 15
    assert "prot.note.no_rating_in_range" in note_keys(d)
    assert p["overall"] == "fail"


def test_a_current_above_the_largest_common_rating_fails():
    result = {"array": {**MULTI_RESULT["array"], "array_isc_a": 150.0}}
    d = device(multi(module={"isc": 50.0}, result=result), "pv_strings")
    assert d["status"] == "fail" and d["suggested_rating_a"] is None
    assert "prot.note.above_range" in note_keys(d)


# --- the link to the cables ---
def sections(cables):
    return [c["section_mm2"] for c in cables["circuits"]]


def test_without_ratings_the_cable_sizing_is_unchanged():
    cables = size_cables("offgrid", OFFGRID_RESULT, OFFGRID_SPECS, OFFGRID_SETTINGS)
    assert sections(cables) == [2.5, 6, 25, 2.5]


def test_a_cable_must_carry_the_rating_of_its_protection():
    cables = size_cables("offgrid", OFFGRID_RESULT, OFFGRID_SPECS, OFFGRID_SETTINGS,
                         device_ratings=offgrid()["ratings"])
    assert sections(cables) == [2.5, 10, 25, 2.5]
    controller = cables["circuits"][1]
    assert controller["design_current_a"] == 25                # was 20.83 A
    assert (controller["limited_by"], controller["by_current_mm2"]) == ("current", 6.25)
    assert cables["circuits"][0]["design_current_a"] == 10     # was 7.5 A


def test_unknown_circuits_in_the_ratings_are_ignored():
    cables = size_cables("offgrid", OFFGRID_RESULT, OFFGRID_SPECS, OFFGRID_SETTINGS,
                         device_ratings={"nonexistent": 400})
    assert sections(cables) == [2.5, 6, 25, 2.5]