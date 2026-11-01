import pytest

from engine.errors import UserError
from engine.validation import validate_gridtied, validate_offgrid

APPLIANCE = {"name": "Fan", "watts": 60, "hours": 5, "quantity": 1}
OFFGRID = {"appliances": [APPLIANCE], "peak_sun_hours": 5.0, "autonomy_days": 2,
           "depth_of_discharge": 0.5, "system_voltage_v": 24}
GRID = {"monthly_consumption_kwh": [300] * 12, "monthly_psh": [5.0] * 12}


def test_valid_inputs_pass():
    validate_offgrid(OFFGRID)
    validate_gridtied(GRID)


@pytest.mark.parametrize("changes, key", [
    ({"peak_sun_hours": 0}, "err.psh_range"),
    ({"peak_sun_hours": 13}, "err.psh_range"),
    ({"autonomy_days": 0}, "err.autonomy_positive"),
    ({"depth_of_discharge": 0}, "err.dod_range"),
    ({"depth_of_discharge": 1.5}, "err.dod_range"),
    ({"system_voltage_v": 36}, "err.voltage_allowed"),
    ({"appliances": []}, "err.no_appliances"),
    ({"appliances": [{**APPLIANCE, "watts": 0}]}, "err.watts_positive"),
    ({"appliances": [{**APPLIANCE, "hours": 25}]}, "err.hours_range"),
    ({"appliances": [{**APPLIANCE, "quantity": 0}]}, "err.quantity_min"),
    ({"appliances": [{**APPLIANCE, "surge_factor": 0.5}]}, "err.surge_min"),
])
def test_offgrid_errors_carry_a_key(changes, key):
    with pytest.raises(UserError) as info:
        validate_offgrid({**OFFGRID, **changes})
    assert info.value.key == key


def test_grid_negative_consumption_names_the_month():
    consumption = [300] * 12
    consumption[1] = -5
    with pytest.raises(UserError) as info:
        validate_gridtied({**GRID, "monthly_consumption_kwh": consumption})
    assert info.value.key == "err.consumption_negative"
    assert info.value.params["month"] == "Feb"


def test_grid_bad_sun_hours_names_the_month():
    psh = [5.0] * 12
    psh[5] = 0
    with pytest.raises(UserError) as info:
        validate_gridtied({**GRID, "monthly_psh": psh})
    assert info.value.key == "err.psh_month_range"
    assert info.value.params["month"] == "Jun"


def test_grid_zero_total_consumption():
    with pytest.raises(UserError) as info:
        validate_gridtied({**GRID, "monthly_consumption_kwh": [0] * 12})
    assert info.value.key == "err.consumption_zero"


def test_error_text_is_still_english():
    assert str(UserError("err.hours_range", name="Fan")) == \
        "Fan: hours per day must be between 0 and 24"