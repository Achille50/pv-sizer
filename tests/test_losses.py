import pytest

from engine.errors import UserError
from engine.gridtied import size_gridtied
from engine.losses import (GRID_LOSSES, LOSS_NAMES, MAX_LOSS, default_losses,
                           performance_ratio_from_losses, validate_losses)
from engine.offgrid import size_offgrid

OFFGRID = {
    "appliances": [
        {"name": "Fan", "watts": 60, "hours": 5, "quantity": 1},
        {"name": "LED lamp", "watts": 9, "hours": 6, "quantity": 4},
        {"name": "Fridge", "watts": 100, "hours": 8, "quantity": 1, "surge_factor": 4},
    ],
    "peak_sun_hours": 5.0, "autonomy_days": 2, "depth_of_discharge": 0.5,
    "system_voltage_v": 24,
    "module": {"wp": 100, "voc": 22.0, "vmp": 18.0, "isc": 6.0, "temp_coeff_voc": -0.003},
    "battery": {"voltage_v": 12, "ah": 100},
    "controller": {"vmax": 100, "vmppt_min": 30, "max_pv_isc_a": 30,
                   "max_pv_power_w": {12: 400, 24: 800}, "max_output_a": 40},
    "inverter": {"continuous_w": 500, "surge_w": 1000, "dc_voltage_v": 24},
}
GRID = {
    "monthly_consumption_kwh": [300] * 12, "monthly_psh": [5.0] * 12,
    "module": {"wp": 400, "voc": 49.0, "vmp": 41.0, "isc": 10.0, "temp_coeff_voc": -0.003},
    "inverter": {"ac_power_w": 3000, "vmax_dc": 600, "mppt_min_v": 120,
                 "max_input_current_a": 15},
    "self_consumption_fraction": 0.5, "export_allowed": True,
}


# --- the performance ratio ---
def test_ratio_is_the_product_of_the_kept_fractions():
    assert performance_ratio_from_losses({"a": 0.10, "b": 0.20}) == pytest.approx(0.72)


def test_no_loss_means_a_ratio_of_one():
    assert performance_ratio_from_losses({"a": 0.0}) == 1.0


def test_default_offgrid_budget():
    ratio = performance_ratio_from_losses(default_losses("offgrid"))
    assert ratio == pytest.approx(0.831349, abs=1e-6)


def test_default_grid_budget():
    ratio = performance_ratio_from_losses(default_losses("grid"))
    assert ratio == pytest.approx(0.806409, abs=1e-6)


def test_default_losses_are_copies_and_follow_the_name_lists():
    losses = default_losses("grid")
    losses["soiling"] = 0.5
    assert GRID_LOSSES["soiling"] == 0.03
    assert tuple(default_losses("offgrid")) == LOSS_NAMES["offgrid"]


# --- validation ---
@pytest.mark.parametrize("value", [-0.01, MAX_LOSS + 0.01, "0.1", None, True, float("nan")])
def test_invalid_loss_values_name_the_loss(value):
    with pytest.raises(UserError) as info:
        validate_losses({"soiling": 0.03, "temperature": value})
    assert info.value.key == "err.loss_range"
    assert info.value.params["loss"] == "temperature"


def test_an_empty_budget_is_a_programming_error():
    with pytest.raises(ValueError):
        validate_losses({})


def test_an_unrealistically_low_combined_ratio_is_rejected():
    with pytest.raises(UserError) as info:
        performance_ratio_from_losses({f"l{i}": 0.4 for i in range(6)})   # 0.6 ** 6 = 0.047
    assert info.value.key == "err.loss_total"
    assert info.value.params["ratio"] == 0.047


# --- in the sizing functions ---
def test_offgrid_uses_the_loss_budget():
    r = size_offgrid({**OFFGRID, "losses": default_losses("offgrid")})
    assert r["assumptions"]["performance_ratio"] == pytest.approx(0.831349, abs=1e-6)
    assert "battery" not in r["assumptions"]["losses"]
    assert "inverter" not in r["assumptions"]["losses"]
    assert r["pv"]["required_wp"] == pytest.approx(401.83, abs=0.01)
    assert r["pv"]["modules_needed"] == 5


def test_offgrid_loss_budget_rejects_separately_modeled_stages():
    for stage in ("charge_controller", "controller", "battery", "inverter"):
        with pytest.raises(ValueError, match="array-side only"):
            size_offgrid({**OFFGRID, "losses": {**default_losses("offgrid"), stage: 0.05}})


def test_changing_one_loss_changes_the_sizing():
    losses = {**default_losses("offgrid"), "soiling": 0.10}
    r = size_offgrid({**OFFGRID, "losses": losses})
    assert r["assumptions"]["performance_ratio"] == pytest.approx(0.771355, abs=1e-6)
    assert r["pv"]["required_wp"] == pytest.approx(433.08, abs=0.01)


def test_without_custom_losses_the_default_array_side_ratio_applies():
    r = size_offgrid(OFFGRID)
    assert r["assumptions"]["performance_ratio"] == pytest.approx(0.831349, abs=1e-6)
    assert "losses" not in r["assumptions"]


def test_giving_both_a_ratio_and_losses_is_rejected():
    with pytest.raises(ValueError, match="not both"):
        size_offgrid({**OFFGRID, "losses": default_losses("offgrid"), "performance_ratio": 0.7})
    with pytest.raises(ValueError, match="not both"):
        size_gridtied({**GRID, "losses": default_losses("grid"), "performance_ratio": 0.8})


def test_grid_uses_the_loss_budget_for_yield_and_production():
    r = size_gridtied({**GRID, "losses": default_losses("grid")})
    assert r["assumptions"]["performance_ratio"] == pytest.approx(0.806409, abs=1e-6)
    assert r["specific_yield_kwh_per_kwp"] == pytest.approx(1471.70, abs=0.01)   # 1825 x 0.806409
    assert r["pv"]["required_wp"] == pytest.approx(2446.16, abs=0.01)
    assert r["array"]["installed_wp"] == 2800
    assert r["balance"]["annual"]["production_kwh"] == pytest.approx(4120.75, abs=0.01)
    assert r["assumptions"]["losses"] == default_losses("grid")

def test_offgrid_result_reports_the_system_voltage():
    assert size_offgrid(OFFGRID)["system_voltage_v"] == 24