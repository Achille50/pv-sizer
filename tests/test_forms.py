import copy
import pytest
from engine.offgrid import size_offgrid
from web.forms import DEFAULT_VALUES, build_offgrid_inputs, build_cable_settings
from starlette.datastructures import FormData
from web.forms import BLANK_ROW, form_values, build_losses
from engine.gridtied import size_gridtied
from web.forms import DEFAULT_GRID_VALUES, FORM_DEFAULTS, GRID_FORM_DEFAULTS, grid_form_values, build_gridtied_inputs
from engine.errors import UserError
from engine.losses import default_losses
from engine.cables import default_cable_settings
from web.forms import MAX_FORM_ROWS, parse_number


@pytest.mark.parametrize("text", ["nan", "inf", "-inf", "1e999", "abc", ""])
def test_unusable_numbers_are_rejected_with_a_translatable_error(text):
    with pytest.raises(UserError) as info:
        parse_number(text, "err.psh_nan")
    assert info.value.key == "err.psh_nan"


def test_comma_and_underscore_numbers_still_work():
    assert parse_number("4,5", "err.psh_nan") == 4.5
    assert parse_number("1e2", "err.psh_nan") == 100


def test_the_row_cap_matches_the_project_file_cap():
    from web.projects import MAX_ROWS
    assert MAX_FORM_ROWS == MAX_ROWS
def grid_values(**changes):
    return {**copy.deepcopy(DEFAULT_GRID_VALUES), "export_allowed": "yes", **changes}


def test_default_grid_form_gives_the_hand_calculated_result():
    r = size_gridtied(build_gridtied_inputs(grid_values()))
    assert r["array"]["installed_wp"] == 2800
    assert r["balance"]["annual"]["production_kwh"] == pytest.approx(4088)
    assert r["overall"] == "pass"


def test_export_choice_is_required():
    with pytest.raises(ValueError, match="Choose whether"):
        build_gridtied_inputs(DEFAULT_GRID_VALUES)


def test_self_consumption_percent_becomes_fraction():
    assert build_gridtied_inputs(grid_values())["self_consumption_fraction"] == 0.5


def test_self_consumption_over_100_percent_is_rejected():
    with pytest.raises(ValueError, match="0 and 100"):
        build_gridtied_inputs(grid_values(self_consumption="150"))


def test_missing_month_is_named():
    values = grid_values()
    values["consumption"][2] = ""
    with pytest.raises(ValueError, match="Mar"):
        build_gridtied_inputs(values)


def test_grid_form_values_pads_to_12_months():
    form = FormData([("consumption", "300"), ("consumption", "310")])
    values = grid_form_values(form)
    assert len(values["consumption"]) == 12
    assert values["consumption"][2] == ""
def test_default_form_gives_the_hand_calculated_result():
    r = size_offgrid(build_offgrid_inputs(DEFAULT_VALUES))
    assert r["load"]["daily_wh"] == 1316
    assert r["overall"] == "pass"


def test_decimal_comma_is_accepted():
    values = {**DEFAULT_VALUES, "peak_sun_hours": "4,5"}
    assert build_offgrid_inputs(values)["peak_sun_hours"] == 4.5


def test_depth_of_discharge_percent_becomes_fraction():
    assert build_offgrid_inputs(DEFAULT_VALUES)["depth_of_discharge"] == 0.5


def test_blank_rows_are_ignored():
    assert len(build_offgrid_inputs(DEFAULT_VALUES)["appliances"]) == 3


def test_text_instead_of_number_is_named():
    values = copy.deepcopy(DEFAULT_VALUES)
    values["rows"][0]["watts"] = "abc"
    with pytest.raises(ValueError, match="Row 1: watts"):
        build_offgrid_inputs(values)


def test_fractional_quantity_is_rejected():
    values = copy.deepcopy(DEFAULT_VALUES)
    values["rows"][1]["quantity"] = "1.5"
    with pytest.raises(ValueError, match="whole number"):
        build_offgrid_inputs(values)


def test_no_appliances_is_rejected():
    values = copy.deepcopy(DEFAULT_VALUES)
    values["rows"] = [{f: "" for f in row} for row in values["rows"]]
    with pytest.raises(ValueError, match="at least one appliance"):
        build_offgrid_inputs(values)

def test_form_values_reads_any_number_of_rows():
    form = FormData([("row_name", "Fan"), ("row_watts", "60"),
                     ("row_name", "Lamp"), ("row_watts", "9")])
    values = form_values(form)
    assert len(values["rows"]) == 2
    assert values["rows"][1]["name"] == "Lamp"
    assert values["rows"][1]["hours"] == ""   # missing columns are padded


def test_empty_form_shows_one_blank_row():
    assert len(form_values(FormData([]))["rows"]) == 1


def test_untouched_added_row_is_ignored():
    values = copy.deepcopy(DEFAULT_VALUES)
    values["rows"].append(dict(BLANK_ROW))
    assert len(build_offgrid_inputs(values)["appliances"]) == 3

def test_form_defaults_ask_for_a_location_not_sun_hours():
    assert FORM_DEFAULTS["peak_sun_hours"] == "" and FORM_DEFAULTS["latitude"] == ""
    assert GRID_FORM_DEFAULTS["psh"] == [""] * 12


def test_form_values_reads_the_solar_fields():
    form = FormData([("latitude", "6.37"), ("longitude", "2.43"),
                     ("manual_solar", "on"), ("psh", "4.5"), ("row_name", "Fan")])
    values = form_values(form)
    assert (values["latitude"], values["manual_solar"]) == ("6.37", "on")
    assert len(values["psh"]) == 12 and values["psh"][0] == "4.5"


def test_offgrid_inputs_can_take_the_design_sun_hours():
    values = copy.deepcopy(DEFAULT_VALUES)
    values["peak_sun_hours"] = ""
    assert build_offgrid_inputs(values, peak_sun_hours=4.3)["peak_sun_hours"] == 4.3


def test_grid_inputs_can_take_monthly_sun_hours():
    values = grid_values(psh=[""] * 12)
    assert build_gridtied_inputs(values, monthly_psh=[4.0] * 12)["monthly_psh"] == [4.0] * 12

def test_default_form_values_give_the_default_budgets():
    assert build_losses(DEFAULT_VALUES, "offgrid") == default_losses("offgrid")
    assert build_losses(DEFAULT_GRID_VALUES, "grid") == default_losses("grid")


def test_blank_loss_fields_use_the_defaults():
    assert build_losses({**DEFAULT_VALUES, "loss_soiling": ""}, "offgrid")["soiling"] == 0.03


def test_typed_losses_are_percentages_and_accept_decimal_commas():
    values = {**DEFAULT_VALUES, "loss_soiling": "4,5"}
    assert build_losses(values, "offgrid")["soiling"] == pytest.approx(0.045)


def test_bad_loss_text_names_the_loss():
    with pytest.raises(UserError) as info:
        build_losses({**DEFAULT_VALUES, "loss_soiling": "abc"}, "offgrid")
    assert info.value.key == "err.loss_nan" and info.value.params["loss"] == "soiling"


def test_an_out_of_range_loss_is_rejected():
    with pytest.raises(UserError) as info:
        build_losses({**DEFAULT_VALUES, "loss_inverter": "60"}, "offgrid")
    assert info.value.key == "err.loss_range"

def test_default_form_values_give_the_default_cable_settings():
    assert build_cable_settings(DEFAULT_VALUES, "offgrid") == default_cable_settings("offgrid")
    assert build_cable_settings(DEFAULT_GRID_VALUES, "grid") == default_cable_settings("grid")


def test_blank_cable_fields_use_the_defaults():
    values = {**DEFAULT_VALUES, "cable_length_pv_array": "", "cable_density": ""}
    settings = build_cable_settings(values, "offgrid")
    assert settings["lengths_m"]["pv_array"] == 10 and settings["current_density_a_mm2"] == 4


def test_typed_cable_values_accept_decimal_commas():
    values = {**DEFAULT_VALUES, "cable_length_pv_array": "12,5", "cable_drop_pv_array": "1,5"}
    settings = build_cable_settings(values, "offgrid")
    assert settings["lengths_m"]["pv_array"] == 12.5
    assert settings["max_drop_percent"]["pv_array"] == 1.5


def test_bad_cable_text_names_the_circuit():
    with pytest.raises(UserError) as info:
        build_cable_settings({**DEFAULT_VALUES, "cable_length_ac_output": "abc"}, "offgrid")
    assert info.value.key == "err.cable_length_nan"
    assert info.value.params["circuit"] == "ac_output"


def test_out_of_range_cable_values_are_rejected():
    with pytest.raises(UserError) as info:
        build_cable_settings({**DEFAULT_VALUES, "cable_length_pv_array": "600"}, "offgrid")
    assert info.value.key == "err.cable_length"