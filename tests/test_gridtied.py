import copy
import pytest
from engine.gridtied import size_gridtied, energy_balance
from engine.errors import UserError
from engine.compatibility import check_gridtied

INPUTS = {
    "monthly_consumption_kwh": [300] * 12,
    "monthly_psh": [5.0] * 12,
    "module": {"wp": 400, "voc": 49.0, "vmp": 41.0, "isc": 10.0, "imp": 9.76,
               "temp_coeff_voc": -0.003},
    "inverter": {"ac_power_w": 3000, "vmax_dc": 600, "mppt_min_v": 120,
                 "mppt_max_v": 500, "max_input_current_a": 15,
                 "max_short_circuit_current_a": 20, "n_mppt": 1},
    "self_consumption_fraction": 0.5,
    "export_allowed": True,
}


def test_energy_balance_export_not_allowed():
    prod = [100.0] * 12
    bal = energy_balance(prod, [300] * 12, 0.5, export_allowed=False)
    assert bal["annual"]["exported_kwh"] == 0
    assert bal["annual"]["not_exported_kwh"] == pytest.approx(600)


def test_self_consumption_is_capped_by_consumption():
    bal = energy_balance([100.0] * 12, [10.0] * 12, 0.5, export_allowed=True)
    assert bal["self_consumed_kwh"][0] == 10   # not 50
    assert bal["imported_kwh"][0] == 0
    assert bal["exported_kwh"][0] == 90


def test_full_gridtied_example():
    r = size_gridtied(INPUTS)
    assert r["consumption"]["annual_kwh"] == 3600
    assert r["specific_yield_kwh_per_kwp"] == pytest.approx(1460)
    assert r["pv"]["required_wp"] == pytest.approx(2465.75, abs=0.01)
    assert r["pv"]["modules_needed"] == 7
    assert (r["array"]["series"], r["array"]["parallel"]) == (7, 1)
    assert r["array"]["installed_wp"] == 2800
    a = r["balance"]["annual"]
    assert a["production_kwh"] == pytest.approx(4088)
    assert a["self_consumed_kwh"] == pytest.approx(2044)
    assert a["imported_kwh"] == pytest.approx(1556)
    assert a["exported_kwh"] == pytest.approx(2044)
    assert a["self_sufficiency"] == pytest.approx(0.5678, abs=0.0001)
    assert r["overall"] == "pass"


def test_missing_export_assumption_is_named():
    incomplete = {k: v for k, v in INPUTS.items() if k != "export_allowed"}
    with pytest.raises(ValueError, match="export_allowed"):
        size_gridtied(incomplete)


def test_no_export_gives_warning():
    r = size_gridtied({**INPUTS, "export_allowed": False})
    assert r["overall"] == "warn"


def test_array_configuration_respects_inverter_mppt_maximum():
    inputs = {**INPUTS, "inverter": {**INPUTS["inverter"], "mppt_max_v": 250}}
    result = size_gridtied(inputs)
    assert result["array"]["string_vmp_cold_v"] <= 250


def test_missing_inverter_mppt_maximum_warns():
    inv = {k: v for k, v in INPUTS["inverter"].items() if k != "mppt_max_v"}
    result = size_gridtied({**INPUTS, "inverter": inv})
    check = next(c for c in result["checks"] if c["name"] == "grid_string_vmp_cold")
    assert check["status"] == "warn"
    assert check["key"] == "check.grid_string_vmp_cold.unknown"


def test_cold_string_vmp_above_inverter_mppt_maximum_fails():
    result = size_gridtied(INPUTS)
    array = {**result["array"], "string_vmp_cold_v": 510}
    check = next(c for c in check_gridtied(array, INPUTS["inverter"], result["balance"])
                 if c["name"] == "grid_string_vmp_cold")
    assert check["status"] == "fail"
    assert check["key"] == "check.grid_string_vmp_cold.bad"


def test_inverter_operating_current_too_low_fails():
    weak = {**INPUTS, "inverter": {**INPUTS["inverter"], "max_input_current_a": 8}}
    r = size_gridtied(weak)
    status = next(c["status"] for c in r["checks"] if c["name"] == "grid_array_imp")
    assert status == "fail"
    assert r["overall"] == "fail"


def test_inverter_short_circuit_current_is_checked_separately():
    weak = {**INPUTS, "inverter": {**INPUTS["inverter"], "max_short_circuit_current_a": 9}}
    r = size_gridtied(weak)
    status = next(c["status"] for c in r["checks"] if c["name"] == "grid_array_isc")
    assert status == "fail"


def test_missing_inverter_short_circuit_rating_warns():
    inv = {k: v for k, v in INPUTS["inverter"].items() if k != "max_short_circuit_current_a"}
    r = size_gridtied({**INPUTS, "inverter": inv})
    check = next(c for c in r["checks"] if c["name"] == "grid_array_isc")
    assert check["status"] == "warn"
    assert check["key"] == "check.grid_array_isc.unknown"


def test_multi_mppt_current_limits_warn_until_strings_are_allocated():
    inv = {**INPUTS["inverter"], "n_mppt": 2}
    r = size_gridtied({**INPUTS, "inverter": inv})
    assert next(c["status"] for c in r["checks"] if c["name"] == "grid_array_imp") == "warn"
    assert next(c["status"] for c in r["checks"] if c["name"] == "grid_array_isc") == "warn"


def test_inputs_are_not_modified():
    before = copy.deepcopy(INPUTS)
    size_gridtied(INPUTS)
    assert INPUTS == before

def test_grid_checks_have_their_own_message_keys():
    keys = {c["key"] for c in size_gridtied(INPUTS)["checks"]}
    assert "check.grid_array_imp.ok" in keys
    assert "check.grid_array_isc.ok" in keys
    assert "check.dc_ac_ratio.ok" in keys

def test_bad_sun_hours_gives_a_translatable_error():
    psh = [5.0] * 12
    psh[5] = 13
    with pytest.raises(UserError) as info:
        size_gridtied({**INPUTS, "monthly_psh": psh})
    assert info.value.key == "err.psh_month_range"