import copy
import pytest
from engine.offgrid import size_offgrid
from web.forms import DEFAULT_VALUES, build_offgrid_inputs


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