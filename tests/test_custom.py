import json

import pytest

from catalog.custom import (MAX_ITEMS, MAX_JSON, build_item, dump_custom, load_custom)
from engine.errors import UserError

MODULE = {"name": "Panel 250", "spec_wp": "250", "spec_voc": "37,8", "spec_vmp": "31",
          "spec_isc": "8,9", "spec_imp": "8,1", "spec_temp_coeff_voc": "-0.29"}
BATTERY = {"name": "LFP 12", "spec_voltage_v": "12", "spec_ah": "100", "spec_max_dod": "80",
           "spec_round_trip_efficiency": "95", "spec_chemistry": "lifepo4"}
CONTROLLER = {"name": "MPPT 100/30", "spec_vmax": "100", "spec_vmppt_min": "30", "spec_vmppt_max": "80",
              "spec_max_pv_isc_a": "25", "spec_max_pv_imp_a": "20", "spec_max_output_a": "30",
              "spec_voltage_12": "on", "spec_voltage_24": "on",
              "spec_pvpower_12": "400", "spec_pvpower_24": "800"}
INV_OFF = {"name": "1 kW", "spec_continuous_w": "1000", "spec_surge_w": "2000",
           "spec_dc_voltage_v": "24"}
INV_GRID = {"name": "3 kW", "spec_ac_power_w": "3000", "spec_vmax_dc": "600",
            "spec_mppt_min_v": "120", "spec_mppt_max_v": "500", "spec_max_input_current_a": "15",
            "spec_max_short_circuit_current_a": "20", "spec_n_mppt": "1"}


def error_of(call):
    with pytest.raises(UserError) as info:
        call()
    return info.value


def sample_items():
    return [build_item("pv_module", MODULE, set()),
            build_item("charge_controller", CONTROLLER, {"custom-1"})]


# --- building an item from the form ---
def test_module_values_are_converted():
    item = build_item("pv_module", MODULE, set())
    assert item["id"] == "custom-1" and item["data_status"] == "user_entered"
    specs = item["specs"]
    assert specs["voc"] == 37.8 and specs["isc"] == 8.9              # decimal commas
    assert specs["temp_coeff_voc"] == pytest.approx(-0.0029)         # %/degC -> fraction
    assert "efficiency" not in specs                                 # optional, left blank


def test_optional_vmp_temperature_coefficient_is_scaled_when_given():
    item = build_item("pv_module", {**MODULE, "spec_temp_coeff_vmp": "-0.40"}, set())
    assert item["specs"]["temp_coeff_vmp"] == pytest.approx(-0.004)


def test_optional_efficiency_is_scaled_when_given():
    item = build_item("pv_module", {**MODULE, "spec_efficiency": "20,5"}, set())
    assert item["specs"]["efficiency"] == pytest.approx(0.205)


def test_battery_percentages_become_fractions():
    specs = build_item("battery", BATTERY, set())["specs"]
    assert (specs["max_dod"], specs["round_trip_efficiency"], specs["chemistry"]) == (0.8, 0.95, "lifepo4")


def test_controller_voltage_table():
    specs = build_item("charge_controller", CONTROLLER, set())["specs"]
    assert specs["battery_voltages"] == [12, 24]
    assert specs["max_pv_power_w"] == {12: 400.0, 24: 800.0}
    assert specs["max_pv_imp_a"] == 20
    assert specs["vmppt_max"] == 80


def test_inverters():
    assert build_item("inverter_offgrid", INV_OFF, set())["specs"]["dc_voltage_v"] == 24
    specs = build_item("inverter_grid", INV_GRID, set())["specs"]
    assert specs["ac_power_w"] == 3000 and specs["mppt_max_v"] == 500
    assert specs["max_input_current_a"] == 15
    assert specs["max_short_circuit_current_a"] == 20
    assert specs["n_mppt"] == 1


def test_reference_fields_are_kept_but_status_stays_user_entered():
    item = build_item("pv_module", {**MODULE, "manufacturer": "Maker", "model": "M-1",
                                    "datasheet": "Datasheet rev 2"}, set())
    assert (item["manufacturer"], item["model"], item["datasheet"]) == (
        "Maker", "M-1", "Datasheet rev 2")
    assert item["data_status"] == "user_entered"


def test_ids_are_unique_and_reuse_gaps():
    assert build_item("pv_module", MODULE, {"custom-1", "custom-2"})["id"] == "custom-3"
    assert build_item("pv_module", MODULE, {"custom-2"})["id"] == "custom-1"


@pytest.mark.parametrize("category, fields, key, field", [
    ("", MODULE, "err.equip_choose_category", None),
    ("toaster", MODULE, "err.equip_choose_category", None),
    ("pv_module", {**MODULE, "name": " "}, "err.equip_field_missing", "name"),
    ("pv_module", {**MODULE, "spec_voc": ""}, "err.equip_field_missing", "voc"),
    ("pv_module", {**MODULE, "spec_wp": "abc"}, "err.equip_field_not_number", "wp"),
    ("pv_module", {**MODULE, "spec_vmp": "40"}, "err.equip_vmp_voc", None),
    ("battery", {**BATTERY, "spec_chemistry": ""}, "err.equip_chemistry", None),
    ("charge_controller", {**CONTROLLER, "spec_voltage_12": "", "spec_voltage_24": ""},
     "err.equip_voltage_list", None),
    ("charge_controller", {**CONTROLLER, "spec_vmppt_max": "25"},
     "err.equip_mppt_window", None),
    ("charge_controller", {**CONTROLLER, "spec_pvpower_24": ""}, "err.equip_power_table", None),
    ("inverter_offgrid", {**INV_OFF, "spec_surge_w": "500"},
     "err.equip_surge_below_continuous", None),
    ("inverter_grid", {**INV_GRID, "spec_mppt_max_v": "100"}, "err.equip_mppt_window", None),
    ("inverter_grid", {**INV_GRID, "spec_mppt_max_v": "700"}, "err.equip_mppt_window", None),
])
def test_invalid_form_values_give_translatable_errors(category, fields, key, field):
    error = error_of(lambda: build_item(category, fields, set()))
    assert error.key == key
    if field:
        assert error.params["field"] == field


def test_range_errors_on_percentages_use_percent_bounds():
    error = error_of(lambda: build_item("battery", {**BATTERY, "spec_max_dod": "150"}, set()))
    assert error.key == "err.equip_field_range"
    assert error.params["low"] == 10 and error.params["high"] == 100


# --- the text kept in forms and project files ---
def test_round_trip_keeps_everything_including_integer_voltage_keys():
    items = sample_items()
    again = load_custom(dump_custom(items))
    assert again == items
    assert 24 in again[1]["specs"]["max_pv_power_w"]


def test_empty_text_means_no_custom_equipment():
    assert load_custom("") == [] and load_custom(None) == [] and load_custom("  ") == []


def test_a_claimed_verified_status_is_replaced():
    raw = json.loads(dump_custom([build_item("pv_module", MODULE, set())]))
    raw[0].update(data_status="verified", datasheet="forged")
    assert load_custom(json.dumps(raw))[0]["data_status"] == "user_entered"


def test_ids_must_use_the_custom_prefix():
    raw = json.loads(dump_custom([build_item("pv_module", MODULE, set())]))
    raw[0]["id"] = "mod-100"
    assert error_of(lambda: load_custom(json.dumps(raw))).key == "err.equip_custom_invalid"


def test_duplicate_ids_are_rejected():
    item = build_item("pv_module", MODULE, set())
    assert error_of(lambda: load_custom(dump_custom([item, item]))).key == "err.equip_custom_invalid"


def test_too_many_items_are_rejected():
    items, ids = [], set()
    for _ in range(MAX_ITEMS + 1):
        item = build_item("pv_module", MODULE, ids)
        ids.add(item["id"])
        items.append(item)
    assert error_of(lambda: load_custom(dump_custom(items))).key == "err.equip_custom_invalid"


@pytest.mark.parametrize("text", ["{ not json", "{}", "[1, 2]"])
def test_malformed_text_is_rejected(text):
    assert error_of(lambda: load_custom(text)).key == "err.equip_custom_invalid"


def test_oversized_text_is_rejected():
    # built inside the test: a huge value in a test name breaks pytest on Windows
    assert error_of(lambda: load_custom("x" * (MAX_JSON + 1))).key == "err.equip_custom_invalid"


def test_tampered_values_fail_the_normal_validation():
    raw = json.loads(dump_custom([build_item("pv_module", MODULE, set())]))
    raw[0]["specs"]["voc"] = 5000
    assert error_of(lambda: load_custom(json.dumps(raw))).key == "err.equip_field_range"

def test_the_series_fuse_rating_is_an_optional_module_specification():
    item = build_item("pv_module", {**MODULE, "spec_max_series_fuse_a": "15"}, set())
    assert item["specs"]["max_series_fuse_a"] == 15
    assert "max_series_fuse_a" not in build_item("pv_module", MODULE, set())["specs"]
    error = error_of(lambda: build_item("pv_module", {**MODULE, "spec_max_series_fuse_a": "100"}, set()))
    assert error.key == "err.equip_field_range"