from engine.compatibility import check_offgrid, overall_status
from engine.messages import MESSAGES

ARRAY = {"installed_wp": 600, "string_voc_cold_v": 68.97,
         "string_vmp_hot_v": 47.52, "array_isc_a": 12}
CONTROLLER = {"vmax": 100, "vmppt_min": 30, "max_pv_isc_a": 30,
              "max_pv_power_w": {12: 400, 24: 800}, "max_output_a": 40}
INVERTER = {"continuous_w": 500, "surge_w": 1000, "dc_voltage_v": 24}
REQUIRED = {"inverter_continuous_w": 245, "inverter_surge_w": 496,
            "controller_current_a": 31.25}


def run(**changes):
    parts = {"array": ARRAY, "controller": CONTROLLER, "inverter": INVERTER,
             "required": REQUIRED, "system_voltage_v": 24}
    parts.update(changes)
    return check_offgrid(**parts)


def status_of(results, name):
    return next(r["status"] for r in results if r["name"] == name)


def test_all_checks_pass():
    results = run()
    assert len(results) == 8
    assert overall_status(results) == "pass"


def test_voc_too_high_fails():
    results = run(array=dict(ARRAY, string_voc_cold_v=120))
    assert status_of(results, "string_voc_cold") == "fail"
    assert overall_status(results) == "fail"


def test_vmp_too_low_fails():
    results = run(array=dict(ARRAY, string_vmp_hot_v=25))
    assert status_of(results, "string_vmp_hot") == "fail"


def test_isc_too_high_fails():
    results = run(array=dict(ARRAY, array_isc_a=35))
    assert status_of(results, "array_isc") == "fail"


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