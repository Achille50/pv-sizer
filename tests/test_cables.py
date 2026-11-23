import pytest

from engine.cables import (CIRCUITS, STANDARD_SECTIONS_MM2, cable_notes, copper_resistivity,
                           default_cable_settings, loop_resistance_ohm,
                           min_section_for_drop_mm2, select_section, size_cables,
                           size_circuit, validate_cable_settings, voltage_drop_percent)
from engine.errors import UserError

OFFGRID_RESULT = {"system_voltage_v": 24,
                  "array": {"series": 4, "parallel": 1, "installed_wp": 400, "array_isc_a": 6.0},
                  "controller_required_current_a": 20.8333}
OFFGRID_SPECS = {"module": {"isc": 6.0, "imp": 5.55, "vmp": 18.0},
                 "inverter": {"continuous_w": 1500, "efficiency": 0.9}}
GRID_RESULT = {"array": {"series": 7, "parallel": 1, "installed_wp": 2800, "array_isc_a": 10.0}}
GRID_SPECS = {"module": {"isc": 10.0, "imp": 9.76, "vmp": 41.0},
              "inverter": {"ac_power_w": 3000}}


def offgrid():
    return size_cables("offgrid", OFFGRID_RESULT, OFFGRID_SPECS, default_cable_settings("offgrid"))


def by_name(cables):
    return {c["name"]: c for c in cables["circuits"]}


# --- the physics ---
def test_copper_resistivity():
    assert copper_resistivity(20) == pytest.approx(0.017241)
    assert copper_resistivity(70) == pytest.approx(0.0206289, rel=1e-4)


def test_loop_resistance_counts_both_conductors():
    assert loop_resistance_ohm(10, 4, 20) == pytest.approx(2 * 0.017241 * 10 / 4)   # 0.086205


def test_voltage_drop_percent():
    # 10 A x 0.086205 ohm = 0.86205 V; 0.86205 / 48 V = 1.796 %
    assert voltage_drop_percent(10, 10, 4, 48, temp_c=20) == pytest.approx(1.7959, abs=1e-3)


def test_minimum_section_for_a_drop_limit():
    # 2 x 0.017241 x 10 m x 10 A / (2 % of 48 V) = 3.4482 / 0.96 = 3.592 mm2
    assert min_section_for_drop_mm2(10, 10, 48, 2, temp_c=20) == pytest.approx(3.5919, abs=1e-3)


@pytest.mark.parametrize("required, expected", [
    (0.1, 1.5), (3.59, 4), (4.0, 4), (4.01, 6), (240.0, 240), (240.01, None)])
def test_standard_section_selection(required, expected):
    assert select_section(required) == expected


def test_the_standard_sizes_are_increasing():
    assert list(STANDARD_SECTIONS_MM2) == sorted(STANDARD_SECTIONS_MM2)


# --- one circuit ---
def test_battery_cable_is_set_by_the_voltage_drop():
    c = size_circuit("battery_inverter", "dc", 69.4444, 69.4444, 24, 2, 1, 4)
    assert c["by_drop_mm2"] == pytest.approx(23.876, abs=0.01)
    assert c["by_current_mm2"] == pytest.approx(17.361, abs=0.01)
    assert (c["section_mm2"], c["limited_by"], c["status"]) == (25, "drop", "pass")
    assert c["drop_percent"] == pytest.approx(0.955, abs=0.002)
    assert c["loss_w"] == pytest.approx(15.92, abs=0.05)


def test_an_impossible_run_is_reported_not_hidden():
    c = size_circuit("x", "dc", 1000, 1000, 12, 10, 1, 4)
    assert c["section_mm2"] is None and c["status"] == "fail"
    assert c["drop_percent"] is None and c["loss_w"] is None


def test_non_positive_inputs_are_programming_errors():
    with pytest.raises(ValueError):
        size_circuit("x", "dc", 0, 5, 24, 2, 1, 4)


# --- a whole off-grid system (hand-calculated) ---
def test_offgrid_circuits_and_sections():
    circuits = offgrid()["circuits"]
    assert [c["name"] for c in circuits] == list(CIRCUITS["offgrid"])
    assert [c["section_mm2"] for c in circuits] == [2.5, 6, 25, 2.5]
    assert [c["limited_by"] for c in circuits] == ["current", "drop", "drop", "current"]


def test_array_circuit_uses_1_25_isc_for_ampacity_and_imp_for_the_drop():
    c = by_name(offgrid())["pv_array"]
    assert c["design_current_a"] == pytest.approx(7.5)         # 1.25 x 6 A
    assert c["operating_current_a"] == pytest.approx(5.55)
    assert c["voltage_v"] == 72                                # 4 modules x 18 V
    assert c["drop_percent"] == pytest.approx(1.272, abs=0.002)
    assert c["loss_w"] == pytest.approx(5.083, abs=0.01)


def test_missing_imp_falls_back_to_isc():
    specs = {**OFFGRID_SPECS, "module": {"isc": 6.0, "vmp": 18.0}}
    cables = size_cables("offgrid", OFFGRID_RESULT, specs, default_cable_settings("offgrid"))
    assert by_name(cables)["pv_array"]["operating_current_a"] == 6.0


def test_battery_circuit_current_comes_from_the_inverter():
    c = by_name(offgrid())["battery_inverter"]
    assert c["design_current_a"] == pytest.approx(1500 / (24 * 0.9))   # 69.44 A


def test_controller_circuit_uses_the_required_controller_current():
    c = by_name(offgrid())["controller_battery"]
    assert c["design_current_a"] == pytest.approx(20.8333)
    assert c["operating_current_a"] == pytest.approx(400 / 24)


def test_ac_circuit_is_single_phase():
    c = by_name(offgrid())["ac_output"]
    assert c["design_current_a"] == pytest.approx(1500 / 230)
    assert c["voltage_v"] == 230


def test_total_loss_adds_up_the_circuits():
    assert offgrid()["total_loss_w"] == pytest.approx(35.35, abs=0.05)
    assert offgrid()["overall"] == "pass"


def test_a_longer_run_needs_a_thicker_cable():
    settings = default_cable_settings("offgrid")
    settings["lengths_m"]["battery_inverter"] = 4
    section = by_name(size_cables("offgrid", OFFGRID_RESULT, OFFGRID_SPECS, settings))
    assert section["battery_inverter"]["section_mm2"] == 50       # 47.8 mm2 needed


def test_a_run_beyond_the_largest_size_makes_the_overall_status_fail():
    settings = default_cable_settings("offgrid")
    settings["lengths_m"]["battery_inverter"] = 30
    cables = size_cables("offgrid", OFFGRID_RESULT, OFFGRID_SPECS, settings)
    assert cables["overall"] == "fail"
    assert by_name(cables)["battery_inverter"]["section_mm2"] is None


# --- grid-connected (hand-calculated) ---
def test_grid_circuits():
    cables = size_cables("grid", GRID_RESULT, GRID_SPECS, default_cable_settings("grid"))
    assert [c["name"] for c in cables["circuits"]] == ["pv_array", "ac_output"]
    assert [c["section_mm2"] for c in cables["circuits"]] == [4, 4]
    assert cables["circuits"][0]["design_current_a"] == pytest.approx(12.5)
    assert cables["circuits"][1]["design_current_a"] == pytest.approx(3000 / 230)


# --- settings ---
def settings_with(**changes):
    settings = default_cable_settings("offgrid")
    for key, value in changes.items():
        if key in ("lengths_m", "max_drop_percent"):
            settings[key] = {**settings[key], **value}
        else:
            settings[key] = value
    return settings


@pytest.mark.parametrize("changes, key, circuit", [
    ({"lengths_m": {"pv_array": 0}}, "err.cable_length", "pv_array"),
    ({"lengths_m": {"pv_array": -3}}, "err.cable_length", "pv_array"),
    ({"lengths_m": {"ac_output": 501}}, "err.cable_length", "ac_output"),
    ({"lengths_m": {"ac_output": True}}, "err.cable_length", "ac_output"),
    ({"lengths_m": {"pv_array": float("nan")}}, "err.cable_length", "pv_array"),
    ({"max_drop_percent": {"battery_inverter": 0}}, "err.cable_drop", "battery_inverter"),
    ({"max_drop_percent": {"battery_inverter": 10.5}}, "err.cable_drop", "battery_inverter"),
    ({"current_density_a_mm2": 0.4}, "err.cable_density", None),
    ({"current_density_a_mm2": 10.5}, "err.cable_density", None),
    ({"ac_voltage_v": 50}, "err.cable_ac_voltage", None),
    ({"ac_voltage_v": 500}, "err.cable_ac_voltage", None),
])
def test_invalid_settings_name_the_problem(changes, key, circuit):
    with pytest.raises(UserError) as info:
        validate_cable_settings("offgrid", settings_with(**changes))
    assert info.value.key == key
    if circuit:
        assert info.value.params["circuit"] == circuit


def test_default_settings_follow_the_system_type():
    assert set(default_cable_settings("grid")["lengths_m"]) == {"pv_array", "ac_output"}
    assert set(default_cable_settings("offgrid")["lengths_m"]) == set(CIRCUITS["offgrid"])


# --- the link to the loss budget ---
def test_a_note_appears_when_the_array_cables_lose_more_than_the_budget():
    notes = cable_notes(offgrid(), {"dc_wiring": 0.01})
    assert notes == [{"key": "cable.note.dc_wiring", "params": {"drop": 1.27, "budget": 1.0}}]


def test_no_note_when_the_budget_covers_the_array_cables():
    assert cable_notes(offgrid(), {"dc_wiring": 0.02}) == []
    assert cable_notes(offgrid(), None) == []