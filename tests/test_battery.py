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