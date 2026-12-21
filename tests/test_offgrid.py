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
    "module": {"wp": 100, "voc": 22.0, "vmp": 18.0, "isc": 6.0,
               "temp_coeff_voc": -0.003},
    "battery": {"voltage_v": 12, "ah": 100},
    "controller": {"vmax": 100, "vmppt_min": 30, "max_pv_isc_a": 30,
                   "max_pv_power_w": {12: 400, 24: 800}, "max_output_a": 40},
    "inverter": {"continuous_w": 500, "surge_w": 1000, "dc_voltage_v": 24},
}


def test_full_offgrid_example():
    r = size_offgrid(INPUTS)
    assert r["load"]["daily_wh"] == 1316
    assert r["pv"]["required_wp"] == pytest.approx(376)
    assert r["pv"]["modules_needed"] == 4
    assert (r["array"]["series"], r["array"]["parallel"]) == (4, 1)
    assert r["array"]["installed_wp"] == 400
    assert r["battery"]["energy_wh"] == pytest.approx(6498.77, abs=0.02)
    assert r["battery"]["capacity_ah"] == pytest.approx(243.70, abs=0.01)
    bank = r["battery"]
    assert (bank["series"], bank["parallel"], bank["total"]) == (2, 3, 6)
    assert r["inverter_required"]["continuous_w"] == pytest.approx(245)
    assert r["controller_required_current_a"] == pytest.approx(20.83, abs=0.01)
    assert r["overall"] == "pass"


def test_default_assumptions_are_reported():
    r = size_offgrid(INPUTS)
    assert r["assumptions"]["performance_ratio"] == 0.70


def test_assumption_can_be_overridden():
    r = size_offgrid({**INPUTS, "performance_ratio": 0.60})
    assert r["assumptions"]["performance_ratio"] == 0.60
    assert r["pv"]["required_wp"] == pytest.approx(1316 / (5.0 * 0.60))


def test_missing_input_is_named():
    incomplete = {k: v for k, v in INPUTS.items() if k != "battery"}
    with pytest.raises(ValueError, match="battery"):
        size_offgrid(incomplete)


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


def test_selected_battery_efficiency_is_used():
    inputs = {**INPUTS, "battery": {**INPUTS["battery"], "efficiency": 0.80}}
    result = size_offgrid(inputs)
    expected = 1316 * 2 / (0.5 * 0.80 * 0.90)
    assert result["battery"]["battery_efficiency"] == 0.80
    assert result["battery"]["energy_wh"] == pytest.approx(expected)


def test_selected_inverter_efficiency_is_used_for_ac_loads():
    inputs = {
        **INPUTS,
        "inverter": {**INPUTS["inverter"], "efficiency": 0.80},
    }
    result = size_offgrid(inputs)
    expected = 1316 / 0.80 * 2 / (0.5 * 0.90)
    assert result["battery"]["inverter_efficiency"] == 0.80
    assert result["battery"]["energy_wh"] == pytest.approx(expected)


def test_efficiency_fallbacks_are_reported_when_catalog_values_are_missing():
    result = size_offgrid(INPUTS)
    assert result["battery"]["battery_efficiency"] == 0.90
    assert result["battery"]["inverter_efficiency"] == 0.90
    assert result["assumptions"]["battery_efficiency"] == 0.90
    assert result["assumptions"]["inverter_efficiency"] == 0.90
