import copy
import pytest
from engine.offgrid import size_offgrid
from web.forms import DEFAULT_VALUES, build_offgrid_inputs
from starlette.datastructures import FormData
from web.forms import BLANK_ROW, form_values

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