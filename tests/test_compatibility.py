from engine.compatibility import check_offgrid, overall_status
from engine.messages import MESSAGES

ARRAY = {"installed_wp": 600, "string_voc_cold_v": 68.97,
         "string_vmp_hot_v": 47.52, "string_vmp_cold_v": 57.24, "array_isc_a": 12, "array_imp_a": 11.1}
CONTROLLER = {"vmax": 100, "vmppt_min": 30, "vmppt_max": 80, "max_pv_isc_a": 30, "max_pv_imp_a": 20,
              "max_pv_power_w": {12: 400, 24: 800}, "battery_voltages": [12, 24], "max_output_a": 40}
INVERTER = {"continuous_w": 500, "surge_w": 1000, "dc_voltage_v": 24, "efficiency": 0.90}
BATTERY = {"max_charge_a": 15, "max_discharge_a": 15}
BATTERY_BANK = {"parallel": 3}
REQUIRED = {"inverter_continuous_w": 245, "inverter_surge_w": 496,
            "controller_current_a": 31.25,
            "controller_available_charge_current_a": 600 * 0.97 / 24}


def run(**changes):
    parts = {"array": ARRAY, "controller": CONTROLLER, "inverter": INVERTER,
             "battery": BATTERY, "battery_bank": BATTERY_BANK,
             "required": {**REQUIRED, "battery_discharge_current_a": 245 / (24 * 0.90)},
             "system_voltage_v": 24}
    parts.update(changes)
    return check_offgrid(**parts)


def status_of(results, name):
    return next(r["status"] for r in results if r["name"] == name)


def test_all_checks_pass():
    results = run()
    assert len(results) == 13
    assert overall_status(results) == "pass"


def test_controller_unsupported_battery_voltage_fails():
    results = run(system_voltage_v=48)
    assert status_of(results, "controller_battery_voltage") == "fail"


def test_missing_controller_battery_voltage_list_warns():
    controller = {k: v for k, v in CONTROLLER.items() if k != "battery_voltages"}
    results = run(controller=controller)
    assert status_of(results, "controller_battery_voltage") == "warn"


def test_voc_too_high_fails():
    results = run(array=dict(ARRAY, string_voc_cold_v=120))
    assert status_of(results, "string_voc_cold") == "fail"
    assert overall_status(results) == "fail"


def test_vmp_too_low_fails():
    results = run(array=dict(ARRAY, string_vmp_hot_v=25))
    assert status_of(results, "string_vmp_hot") == "fail"


def test_string_vmp_above_maximum_mppt_voltage_fails():
    results = run(array=dict(ARRAY, string_vmp_cold_v=81))
    assert status_of(results, "string_vmp_cold") == "fail"


def test_missing_maximum_mppt_voltage_warns():
    controller = {k: v for k, v in CONTROLLER.items() if k != "vmppt_max"}
    results = run(controller=controller)
    assert status_of(results, "string_vmp_cold") == "warn"


def test_isc_too_high_fails():
    results = run(array=dict(ARRAY, array_isc_a=35))
    assert status_of(results, "array_isc") == "fail"


def test_operating_current_over_controller_limit_fails():
    results = run(array=dict(ARRAY, array_imp_a=21))
    assert status_of(results, "array_imp") == "fail"


def test_operating_current_equal_to_controller_limit_passes():
    results = run(array=dict(ARRAY, array_imp_a=20))
    assert status_of(results, "array_imp") == "pass"


def test_missing_operating_current_limit_is_a_warning():
    results = run(controller={k: v for k, v in CONTROLLER.items() if k != "max_pv_imp_a"})
    assert status_of(results, "array_imp") == "warn"
    assert overall_status(results) == "warn"


def test_array_power_over_controller_rating_is_warning():
    results = run(array=dict(ARRAY, installed_wp=900))
    assert status_of(results, "controller_power") == "warn"
    assert overall_status(results) == "warn"


def test_unsupported_battery_voltage_fails():
    results = run(system_voltage_v=48)
    assert status_of(results, "controller_power") == "fail"


def test_inverter_too_small_fails():
    results = run(inverter=dict(INVERTER, continuous_w=200))
    assert status_of(results, "inverter_continuous") == "fail"


def test_inverter_wrong_dc_voltage_fails():
    results = run(inverter=dict(INVERTER, dc_voltage_v=12))
    assert status_of(results, "inverter_dc_voltage") == "fail"

def test_every_result_has_key_params_and_english_message():
    for r in run():
        assert r["key"] in MESSAGES
        assert r["message"] == MESSAGES[r["key"]].format(**r["params"])


def test_failed_check_uses_the_bad_key():
    results = run(array=dict(ARRAY, string_voc_cold_v=120))
    failed = next(r for r in results if r["name"] == "string_voc_cold")
    assert failed["key"] == "check.string_voc_cold.bad"


def test_controller_output_current_shortfall_warns_about_clipping():
    results = run(controller=dict(CONTROLLER, max_output_a=25))
    assert status_of(results, "controller_current") == "warn"
    assert overall_status(results) == "warn"


def test_controller_output_current_at_required_rating_passes():
    results = run(controller=dict(CONTROLLER, max_output_a=31.25))
    assert status_of(results, "controller_current") == "pass"


def test_battery_charge_current_uses_available_current_not_sizing_margin():
    # 25 A bank limit exceeds the estimated 24.25 A output, even though the
    # controller sizing current includes a 1.25 safety factor (31.25 A).
    results = run(battery={"max_charge_a": 25 / 3, "max_discharge_a": 15})
    assert status_of(results, "battery_charge_current") == "pass"


def test_series_batteries_do_not_multiply_charge_current_limit():
    results = run(
        battery={"max_charge_a": 12, "max_discharge_a": 15},
        battery_bank={"series": 3, "parallel": 1},
    )
    assert status_of(results, "battery_charge_current") == "fail"


def test_battery_charge_current_limit_is_checked_per_parallel_string():
    results = run(battery={"max_charge_a": 5, "max_discharge_a": 15})
    assert status_of(results, "battery_charge_current") == "fail"


def test_battery_discharge_current_limit_is_checked_per_parallel_string():
    results = run(battery={"max_charge_a": 15, "max_discharge_a": 2})
    assert status_of(results, "battery_discharge_current") == "fail"


def test_missing_battery_current_limits_are_warnings_not_unlimited_passes():
    results = run(battery={})
    assert status_of(results, "battery_charge_current") == "warn"
    assert status_of(results, "battery_discharge_current") == "warn"
    assert overall_status(results) == "warn"


def test_parallel_batteries_scale_current_limits():
    results = run(battery={"max_charge_a": 11, "max_discharge_a": 11})
    assert status_of(results, "battery_charge_current") == "pass"
    assert status_of(results, "battery_discharge_current") == "pass"
