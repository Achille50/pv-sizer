import copy
import pytest
from engine.offgrid import size_offgrid
from engine.errors import UserError

INPUTS = {
    "appliances": [
        {"name": "Fan", "watts": 60, "hours": 5, "quantity": 1},
        {"name": "LED lamp", "watts": 9, "hours": 6, "quantity": 4},
        {"name": "Fridge", "watts": 100, "hours": 8, "quantity": 1, "surge_factor": 4},
    ],
    "peak_sun_hours": 5.0,
    "autonomy_days": 2,
    "depth_of_discharge": 0.5,
    "system_voltage_v": 24,
    "module": {"wp": 100, "voc": 22.0, "vmp": 18.0, "isc": 6.0, "imp": 5.55,
               "temp_coeff_voc": -0.003},
    "battery": {"voltage_v": 12, "ah": 100, "max_charge_a": 30, "max_discharge_a": 50},
    "controller": {"vmax": 100, "vmppt_min": 30, "vmppt_max": 80, "max_pv_isc_a": 30, "max_pv_imp_a": 20,
                   "max_pv_power_w": {12: 400, 24: 800}, "battery_voltages": [12, 24], "max_output_a": 40},
    "inverter": {"continuous_w": 500, "surge_w": 1000, "dc_voltage_v": 24},
}


def test_full_offgrid_example():
    r = size_offgrid(INPUTS)
    assert r["load"]["daily_wh"] == 1316
    assert r["pv"]["required_wp"] == pytest.approx(401.8287, abs=0.01)
    assert r["pv"]["modules_needed"] == 5
    assert (r["array"]["series"], r["array"]["parallel"]) == (3, 2)
    assert r["array"]["installed_wp"] == 600
    assert r["battery"]["energy_wh"] == pytest.approx(6156.73, abs=0.02)
    assert r["battery"]["capacity_ah"] == pytest.approx(256.53, abs=0.01)
    bank = r["battery"]
    assert (bank["series"], bank["parallel"], bank["total"]) == (2, 3, 6)
    assert r["inverter_required"]["continuous_w"] == pytest.approx(245)
    assert r["controller_required_current_a"] == pytest.approx(31.25, abs=0.01)
    assert r["overall"] == "pass"


def test_default_assumptions_are_reported():
    r = size_offgrid(INPUTS)
    assert r["assumptions"]["performance_ratio"] == pytest.approx(0.831349)


def test_assumption_can_be_overridden():
    r = size_offgrid({**INPUTS, "performance_ratio": 0.60})
    assert r["assumptions"]["performance_ratio"] == 0.60
    assert r["pv"]["required_wp"] == pytest.approx(1316 / (5.0 * 0.60 * 0.97 * 0.95 * 0.95 * 0.90))


def test_missing_input_is_named():
    incomplete = {k: v for k, v in INPUTS.items() if k != "battery"}
    with pytest.raises(ValueError, match="battery"):
        size_offgrid(incomplete)


def test_incompatible_battery_voltage_has_a_translatable_error():
    from engine.errors import UserError
    inputs = {**INPUTS, "battery": {**INPUTS["battery"], "voltage_v": 5}}
    with pytest.raises(UserError) as info:
        size_offgrid(inputs)
    assert info.value.key == "err.equip_battery_voltage_mismatch"



def test_battery_charge_estimate_is_capped_by_controller_output_rating():
    inputs = {
        **INPUTS,
        "controller": {**INPUTS["controller"], "max_output_a": 20},
        "battery": {**INPUTS["battery"], "max_charge_a": 10},
    }
    result = size_offgrid(inputs)
    controller_check = next(
        check for check in result["checks"] if check["name"] == "controller_current"
    )
    battery_check = next(
        check for check in result["checks"] if check["name"] == "battery_charge_current"
    )
    assert controller_check["status"] == "warn"
    assert battery_check["status"] == "pass"
    assert battery_check["params"]["needed"] == pytest.approx(20)

def test_small_inverter_makes_overall_fail():
    small = {**INPUTS, "inverter": {**INPUTS["inverter"], "continuous_w": 200}}
    assert size_offgrid(small)["overall"] == "fail"


def test_inputs_are_not_modified():
    before = copy.deepcopy(INPUTS)
    size_offgrid(INPUTS)
    assert INPUTS == before

def test_bad_hours_gives_a_translatable_error():
    bad = {**INPUTS, "appliances": [{**INPUTS["appliances"][0], "hours": 25}]}
    with pytest.raises(UserError) as info:
        size_offgrid(bad)
    assert info.value.key == "err.hours_range"


def test_battery_charge_and_discharge_efficiencies_are_used_separately():
    inputs = {
        **INPUTS,
        "battery": {
            **INPUTS["battery"],
            "charge_efficiency": 0.90,
            "discharge_efficiency": 0.80,
            "round_trip_efficiency": 0.72,
        },
    }
    result = size_offgrid(inputs)
    expected_pv = 1316 / (5 * 0.831349 * 0.97 * 0.90 * 0.80 * 0.90)
    expected_battery = 1316 * 2 / (0.5 * 0.80 * 0.90)
    assert result["pv"]["required_wp"] == pytest.approx(expected_pv)
    assert result["battery"]["energy_wh"] == pytest.approx(expected_battery)
    assert result["assumptions"]["battery_round_trip_efficiency"] == pytest.approx(0.72)
    assert result["assumptions"]["efficiency_sources"]["battery_charge"] == "equipment_entry"
    assert result["assumptions"]["efficiency_sources"]["battery_discharge"] == "equipment_entry"


def test_round_trip_efficiency_alone_is_not_misused_as_discharge_efficiency():
    inputs = {
        **INPUTS,
        "battery": {**INPUTS["battery"], "round_trip_efficiency": 0.80},
    }
    result = size_offgrid(inputs)
    expected_battery = 1316 * 2 / (0.5 * 0.95 * 0.90)
    assert result["battery"]["energy_wh"] == pytest.approx(expected_battery)
    assert result["pv"]["required_wp"] == pytest.approx(453.3131, abs=0.01)
    assert result["assumptions"]["battery_round_trip_efficiency"] == pytest.approx(0.80)
    assert result["assumptions"]["battery_charge_efficiency"] == pytest.approx(0.80 / 0.95)
    assert result["assumptions"]["efficiency_sources"]["battery_discharge"] == "assumption"
    assert result["assumptions"]["efficiency_sources"]["battery_charge"] == "derived_from_rte"


def test_legacy_battery_efficiency_is_treated_as_rte_not_discharge_efficiency():
    inputs = {
        **INPUTS,
        "battery": {**INPUTS["battery"], "efficiency": 0.80},
    }
    result = size_offgrid(inputs)
    expected_battery = 1316 * 2 / (0.5 * 0.95 * 0.90)
    assert result["battery"]["energy_wh"] == pytest.approx(expected_battery)
    assert result["pv"]["required_wp"] == pytest.approx(453.3131, abs=0.01)
    assert result["assumptions"]["battery_round_trip_efficiency"] == pytest.approx(0.80)
    assert result["assumptions"]["battery_charge_efficiency"] == pytest.approx(0.80 / 0.95)
    assert result["assumptions"]["efficiency_sources"]["battery_discharge"] == "assumption"
    assert result["assumptions"]["efficiency_sources"]["battery_charge"] == "derived_from_rte"


def test_controller_efficiency_is_used_for_pv_sizing():
    inputs = {
        **INPUTS,
        "controller": {**INPUTS["controller"], "efficiency": 0.90},
    }
    result = size_offgrid(inputs)
    expected = 1316 / (5 * 0.831349 * 0.90 * 0.95 * 0.95 * 0.90)
    assert result["pv"]["required_wp"] == pytest.approx(expected)


def test_selected_inverter_efficiency_is_used_for_ac_loads():
    inputs = {
        **INPUTS,
        "inverter": {**INPUTS["inverter"], "efficiency": 0.80},
    }
    result = size_offgrid(inputs)
    expected_pv = 1316 / (5 * 0.831349 * 0.97 * 0.95 * 0.95 * 0.80)
    expected_battery = 1316 * 2 / (0.5 * 0.95 * 0.80)
    assert result["pv"]["required_wp"] == pytest.approx(expected_pv)
    assert result["battery"]["energy_wh"] == pytest.approx(expected_battery)
    assert result["checks"][-1]["params"]["needed"] == pytest.approx(245 / (24 * 0.80))


def test_efficiency_fallbacks_are_reported_when_catalog_values_are_missing():
    result = size_offgrid(INPUTS)
    assert result["assumptions"]["controller_efficiency"] == 0.97
    assert result["assumptions"]["battery_charge_efficiency"] == 0.95
    assert result["assumptions"]["battery_discharge_efficiency"] == 0.95
    assert result["assumptions"]["inverter_efficiency"] == 0.90
    assert result["assumptions"]["battery_round_trip_efficiency"] == pytest.approx(0.95 * 0.95)
    assert set(result["assumptions"]["efficiency_sources"].values()) == {"assumption", "calculated_from_components"}

@pytest.mark.parametrize("field", [
    "controller_efficiency", "battery_charge_efficiency",
    "battery_discharge_efficiency", "inverter_efficiency",
])
@pytest.mark.parametrize("value", [0, -0.1, 1.1, float("nan"), float("inf")])
def test_invalid_efficiency_assumptions_are_rejected(field, value):
    with pytest.raises(ValueError, match=field):
        size_offgrid({**INPUTS, field: value})
