import pytest
from engine.battery import (battery_bank_energy_wh, battery_bank_capacity_ah,
                            battery_configuration)


def test_energy_example():
    # 516 * 2 / (0.5 * 0.90) = 2293.33 Wh
    assert battery_bank_energy_wh(516, 2, 0.5, 0.90) == pytest.approx(2293.33, abs=0.01)


def test_capacity_12v():
    assert battery_bank_capacity_ah(2293.33, 12) == pytest.approx(191.11, abs=0.01)


def test_config_12v_system():
    cfg = battery_configuration(191.11, 12, 12, 100)
    assert cfg == {"series": 1, "parallel": 2, "total": 2}


def test_config_24v_system_uses_series():
    cfg = battery_configuration(95.56, 24, 12, 100)
    assert cfg == {"series": 2, "parallel": 1, "total": 2}


def test_rejects_zero_dod():
    with pytest.raises(ValueError):
        battery_bank_energy_wh(516, 2, 0, 0.90)


def test_rejects_incompatible_voltages():
    with pytest.raises(ValueError):
        battery_configuration(100, 12, 5, 100)


def test_config_exact_capacity_boundary_does_not_add_extra_string():
    cfg = battery_configuration(200, 24, 12, 100)
    assert cfg == {"series": 2, "parallel": 2, "total": 4}


def test_config_capacity_just_above_boundary_adds_string():
    cfg = battery_configuration(200.00004, 24, 12, 100)
    assert cfg == {"series": 2, "parallel": 3, "total": 6}


def test_config_rejects_unsupported_system_voltage():
    with pytest.raises(ValueError, match="System voltage"):
        battery_configuration(100, 13, 12, 100)


@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
def test_config_rejects_non_finite_values(value):
    with pytest.raises(ValueError, match="finite"):
        battery_configuration(value, 24, 12, 100)
