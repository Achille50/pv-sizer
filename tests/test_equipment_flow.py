import copy

import pytest

from catalog.store import load_catalog
from engine.errors import UserError
from web.equipment import pick_item, rejection_text, run_gridtied, run_offgrid
from web.forms import (DEFAULT_GRID_VALUES, DEFAULT_VALUES,
                       build_gridtied_requirements, build_offgrid_requirements)
from web.i18n import translator
from catalog.custom import build_item, dump_custom
from web.equipment import CATALOG as APP_CATALOG, catalog_for

CATALOG = load_catalog()
t = translator("en")
MANUAL = {"equipment_mode": "manual", "eq_module": "mod-100", "eq_battery": "bat-lead-12-100",
          "eq_controller": "mppt-100-30", "eq_inverter": "inv-off-1500-24"}


def offgrid_values(**changes):
    return {**copy.deepcopy(DEFAULT_VALUES), **changes}


def grid_values(**changes):
    return {**copy.deepcopy(DEFAULT_GRID_VALUES), "export_allowed": "yes", **changes}


def item_ids(selection):
    return [item["id"] for item in selection["items"]]


# --- requirements ---
def test_blank_choices_stay_automatic():
    req = build_offgrid_requirements(offgrid_values(depth_of_discharge="", system_voltage_v=""), 5.0)
    assert req["depth_of_discharge"] is None and req["system_voltage_v"] is None
    assert len(req["appliances"]) == 3 and req["peak_sun_hours"] == 5.0


def test_explicit_choices_are_read():
    req = build_offgrid_requirements(offgrid_values(), 5.0)
    assert req["depth_of_discharge"] == 0.5 and req["system_voltage_v"] == 24


def test_bad_voltage_text_is_named():
    with pytest.raises(UserError) as info:
        build_offgrid_requirements(offgrid_values(system_voltage_v="abc"), 5.0)
    assert info.value.key == "err.voltage_nan"


# --- off-grid: automatic ---
def test_automatic_offgrid_picks_the_best_catalog_combination():
    values = offgrid_values()
    run = run_offgrid(values, build_offgrid_requirements(values, 5.0), CATALOG, t)
    selection = run["selection"]
    assert selection["mode"] == "auto"
    assert item_ids(selection) == ["mod-400", "bat-lfp-24-100", "mppt-100-30", "inv-off-1500-24"]
    assert selection["dod_used"] == 0.5 and selection["system_voltage_v"] == 24
    assert selection["statuses"] == ["illustrative"]
    assert [row["rank"] for row in selection["alternatives"]] == [2, 3, 4, 5]
    assert run["result"]["overall"] == "pass"


def test_blank_depth_of_discharge_uses_each_batterys_own_limit():
    values = offgrid_values(depth_of_discharge="")
    run = run_offgrid(values, build_offgrid_requirements(values, 5.0), CATALOG, t)
    assert item_ids(run["selection"])[1] == "bat-lfp-24-100"
    assert run["selection"]["dod_used"] == 0.8


def test_a_voltage_choice_restricts_the_candidates():
    values = offgrid_values(system_voltage_v="48", depth_of_discharge="")
    run = run_offgrid(values, build_offgrid_requirements(values, 5.0), CATALOG, t)
    assert run["selection"]["system_voltage_v"] == 48
    assert "inv-off-5000-48" in item_ids(run["selection"])


def test_no_fitting_combination_explains_why():
    values = offgrid_values(rows=[{"name": "Big load", "watts": "20000", "hours": "24",
                                   "quantity": "1", "surge": "1"}])
    with pytest.raises(UserError) as info:
        run_offgrid(values, build_offgrid_requirements(values, 5.0), CATALOG, t)
    assert info.value.key == "err.no_recommendation"
    assert info.value.params["reasons"]


# --- off-grid: manual ---
def test_manual_offgrid_uses_the_chosen_items():
    values = offgrid_values(**MANUAL)
    run = run_offgrid(values, build_offgrid_requirements(values, 5.0), CATALOG, t)
    selection, result = run["selection"], run["result"]
    assert selection["mode"] == "manual" and selection["alternatives"] == []
    assert selection["qualifying"] is None
    assert item_ids(selection) == ["mod-100", "bat-lead-12-100", "mppt-100-30", "inv-off-1500-24"]
    assert (result["array"]["series"], result["array"]["parallel"]) == (3, 2)
    assert result["battery"]["total"] == 6 and result["overall"] == "pass"


def test_manual_blank_voltage_comes_from_the_inverter():
    values = offgrid_values(system_voltage_v="", **MANUAL)
    run = run_offgrid(values, build_offgrid_requirements(values, 5.0), CATALOG, t)
    assert run["selection"]["system_voltage_v"] == 24


def test_manual_selection_needs_every_item():
    values = offgrid_values(**{**MANUAL, "eq_battery": ""})
    with pytest.raises(UserError) as info:
        run_offgrid(values, build_offgrid_requirements(values, 5.0), CATALOG, t)
    assert info.value.key == "err.equip_not_selected"
    assert info.value.params["category"] == "Battery"


def test_manual_unknown_or_misplaced_items_are_rejected():
    for wrong in ("nope", "bat-lead-12-100"):
        with pytest.raises(UserError) as info:
            pick_item(CATALOG, "pv_module", wrong, t)
        assert info.value.key == "err.equip_unknown"


def test_manual_battery_voltage_must_fit_the_system():
    values = offgrid_values(system_voltage_v="12",
                            **{**MANUAL, "eq_battery": "bat-lfp-24-100",
                               "eq_inverter": "inv-off-800-12"})
    with pytest.raises(UserError) as info:
        run_offgrid(values, build_offgrid_requirements(values, 5.0), CATALOG, t)
    assert info.value.key == "err.equip_battery_voltage_mismatch"


def test_manual_failed_checks_are_shown_not_hidden():
    values = offgrid_values(system_voltage_v="12",
                            **{**MANUAL, "eq_inverter": "inv-off-800-12"})
    run = run_offgrid(values, build_offgrid_requirements(values, 5.0), CATALOG, t)
    assert run["result"]["overall"] == "fail"       # 400 Wp at 12 V needs more than 30 A


# --- grid-connected ---
def test_automatic_grid_picks_the_best_combination():
    values = grid_values()
    req = build_gridtied_requirements(values, monthly_psh=[5.0] * 12)
    run = run_gridtied(values, req, CATALOG, t)
    assert item_ids(run["selection"]) == ["mod-100", "inv-grid-3k"]
    assert run["result"]["array"]["installed_wp"] == 2500
    assert run["result"]["balance"]["annual"]["production_kwh"] == pytest.approx(3650)
    assert len(run["selection"]["alternatives"]) == 4


def test_manual_grid_reproduces_the_hand_calculated_example():
    values = grid_values(equipment_mode="manual", eq_module="mod-400", eq_inverter="inv-grid-3k")
    req = build_gridtied_requirements(values, monthly_psh=[5.0] * 12)
    run = run_gridtied(values, req, CATALOG, t)
    assert run["result"]["array"]["installed_wp"] == 2800
    assert run["result"]["balance"]["annual"]["production_kwh"] == pytest.approx(4088)
    assert run["result"]["overall"] == "pass"


def test_manual_grid_needs_both_items():
    values = grid_values(equipment_mode="manual", eq_module="mod-400", eq_inverter="")
    req = build_gridtied_requirements(values, monthly_psh=[5.0] * 12)
    with pytest.raises(UserError) as info:
        run_gridtied(values, req, CATALOG, t)
    assert info.value.key == "err.equip_not_selected"


# --- explaining rejections ---
def test_rejection_text_names_the_most_common_reasons():
    rejected = {"check:controller_current": 5, "no_string_layout": 2}
    assert rejection_text(rejected, 7, t) == "controller current too low (5), no valid string layout (2)"
    assert rejection_text({}, 0, t) == "no equipment of the required kind is available"

CUSTOM_100 = {"name": "Test 100 Wp", "spec_wp": "100", "spec_voc": "22", "spec_vmp": "18",
              "spec_isc": "6", "spec_imp": "5.55", "spec_temp_coeff_voc": "-0.3"}


def custom_json():
    return dump_custom([build_item("pv_module", CUSTOM_100, set())])


def test_catalog_for_adds_the_users_equipment():
    assert catalog_for({"custom_equipment": custom_json()}).get("custom-1")["name"] == "Test 100 Wp"
    assert catalog_for({}) is APP_CATALOG


def test_damaged_custom_data_is_ignored_for_display_but_rejected_for_sizing():
    values = {"custom_equipment": "{ broken"}
    assert catalog_for(values) is APP_CATALOG
    with pytest.raises(UserError) as info:
        catalog_for(values, strict=True)
    assert info.value.key == "err.equip_custom_invalid"


def test_manual_sizing_with_a_custom_module():
    values = offgrid_values(**{**MANUAL, "eq_module": "custom-1",
                               "custom_equipment": custom_json()})
    requirements = build_offgrid_requirements(values, 5.0)
    run = run_offgrid(values, requirements, catalog_for(values, strict=True), t)
    assert item_ids(run["selection"])[0] == "custom-1"
    assert run["selection"]["statuses"] == ["illustrative", "user_entered"]
    assert run["result"]["array"]["installed_wp"] == 600
    assert run["result"]["overall"] == "fail"
    controller_current = next(
        check for check in run["result"]["checks"]
        if check["name"] == "controller_current"
    )
    assert controller_current["status"] == "fail"